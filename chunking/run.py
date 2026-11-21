"""파싱 실행 폴더를 읽어 구조 기반 청크를 만들고 새 청킹 실행 폴더에 저장하는 진입점이다.

전체 위치: PDF → 파싱(outputs/parsing_*) → 청킹〔현재〕(outputs/chunking_*) → 임베딩
입력: configs/chunking.json(입력 파싱 실행·재인식 결과·선정 목록·토크나이저·크기·라벨 역할), 페이지 JSON.
      재인식 결과(outputs/rerecognition_vl_*)는 입력 실행의 run.json 해시가 일치할 때만 적용한다.
      채택된 블록은 재인식 글자로 청크를 만들고, 복구하지 못한 블록은 청크에서 빼고 사유를 남긴다.
      파생 보정 결과(outputs/enrichment_*)도 같은 조건으로 적용한다. 블록 내용 대체(replace), 파생 블록 추가(add),
      참조 정보(annotate)이며, 같은 블록을 두 단계가 함께 바꾸면 뒤 단계 행의 original_content_sha256이 앞 단계가 바꾼
      내용의 해시와 같을 때만 이어서 적용한다(파생 보정이 재인식 결과를 기준으로 계산한 경우). 아니면 어느 쪽을 쓸지 정할 수 없어 멈춘다.
출력: 입력 실행마다 새 폴더 outputs/chunking_<파서>_<UTC 시각>/
  run.json        설정 내용·해시, 입력 실행·페이지 JSON 해시, 토크나이저 출처, 코드 해시, 환경
  chunks.jsonl    청크 한 줄에 하나. 텍스트·토큰 수·원래 블록 ID·좌표·검사 신호
  excluded.jsonl  청크에 넣지 않은 블록과 사유
  summary.json    페이지·블록·청크·토큰 통계와 누락·미배정 확인

실행 부작용: 처음 실행하면 토크나이저·설정 JSON을 Hugging Face 캐시에 내려받는다(가중치 제외).
입력 파싱 결과는 읽기만 하고, 출력 폴더는 새로 만들며 기존 폴더를 덮어쓰지 않는다.
--check는 설정·입력 경로·페이지 파일 존재만 확인하고 다운로드·파일 생성을 하지 않는다.
"""

# 표준 라이브러리: argparse는 CLI, json은 JSONL 직렬화·콘솔 출력, platform·sys는 실행 환경,
# statistics는 토큰 분포, Counter는 사유·라벨 집계, datetime은 UTC 실행 이름,
# importlib.metadata는 설치 버전 조회, Path는 경로, perf_counter는 경과 시간이다.
import argparse
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import platform
import statistics
import sys
from time import perf_counter

# 내부 공통 모듈: 엄격한 JSON 읽기·배타적 저장·해시를 parsing·experiments와 같은 규칙으로 쓴다.
import common
from common.files import file_hash, read_json, write_json

# 내부 파싱 모듈: load_selection은 선정 목록 검증, quality_checks는 반복·병합·표 격자 신호를 만든다.
# 청킹은 신호 규칙을 따로 두지 않고 파싱 검사(inspect_page)를 청크에 들어갈 글자 기준으로 다시 불러 표시한다.
# result_store는 파싱 실행 폴더의 문서 ID·페이지 파일 이름 규칙이다. 파싱이 저장한 규칙 그대로 읽는다.
from parsing.pdf_source import load_selection
from parsing.quality_checks import LIMITS_RECORD, RULE_VERSION, inspect_page
from parsing.result_store import document_id, document_path, page_stem

# 내부 청킹 모듈: structure는 페이지별 청크 생성, tokens는 토크나이저 로딩, margins는 여러 페이지 여백에 반복되는 블록 찾기를 맡는다.
from .margins import repeated_margin_blocks
from .structure import build_page_chunks, label_roles
from .tables import HEADER_RULES

# 기본 설정 위치다. --config로 바꿀 수 있고 실제 경로·해시는 run.json에 남긴다.
DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "chunking.json"
# 아래는 설정·출력 형식의 정의다.
CONFIG_SCHEMA = "project.chunking.v1"
CONFIG_FIELDS = frozenset({"schema_version", "input_runs", "rerecognition_runs", "enrichment_runs", "selection", "output_root",
                           "tokenizer", "max_tokens", "overlap_tokens", "caption_max_gap_points",
                           "table_header_rows_without_th", "table_header_rules", "caption_min_horizontal_overlap",
                           "title_rules", "kind_markers", "labels", "flag_rules", "repeated_margin"})
TITLE_RULE_FIELDS = frozenset({"stack_unused_same_level", "reanchor", "column_overlap_ratio", "vertical_margin_points"})
# 반복 여백 제외(margins.py) 설정 필드다. margin_ratio·min_line_share는 0~1 비율, min_pages는 다른 페이지 수다.
MARGIN_FIELDS = frozenset({"margin_ratio", "min_pages", "min_line_share"})
# 반복 여백으로 뺀 블록의 제외 사유다(excluded.jsonl의 reason).
MARGIN_REASON = "repeated_margin"
# 재인식 결과 폴더의 파일 이름과 상태 값이다(parsing/rerecognize.py의 출력 형식).
REREC_RUN_FILE, REREC_BLOCKS_FILE = "run.json", "blocks.jsonl"
# 파생 보정 결과 폴더의 파일 이름이다(parsing/enrich.py의 출력 형식).
ENRICH_RUN_FILE, ENRICH_BLOCKS_FILE = "run.json", "blocks.jsonl"
# 재인식 상태별 청킹 처리다. 채택은 글자 대체, 나머지는 반복 출력이 그대로이므로 청크에서 뺀다.
REREC_ACCEPTED = "accepted"
REREC_EXCLUSION_REASONS = {"unresolved": "generation_limit_unrecovered",
                           "skipped_unsupported_label": "generation_limit_not_rerecognized"}
# 생성 한도가 아닌 대상(잘린 단어·한중일 문자)에서 채택하지 못한 블록은 원래 출력을 그대로 쓴다.
REREC_KEPT = "kept_original"
TOKENIZER_FIELDS = frozenset({"repo_id", "revision", "tokenizer_file", "model_config_file", "add_special_tokens"})
LABEL_FIELDS = frozenset({"title_levels", "text", "table", "chart", "visual", "caption", "excluded"})
MARKER_FIELDS = frozenset({"table", "chart", "visual", "caption"})
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
PARSING_RUN_FILE = "run.json"
RUN_FILE, CHUNKS_FILE, EXCLUDED_FILE, SUMMARY_FILE = "run.json", "chunks.jsonl", "excluded.jsonl", "summary.json"
# 토큰 분포 요약에 쓰는 분위수 개수다. 10등분의 마지막 경계가 상위 10% 경계(p90)다.
QUANTILE_PARTS = 10
# 버전을 기록할 패키지다. 토큰 수에 영향을 주는 토크나이저 관련 패키지만 남긴다.
RECORDED_PACKAGES = ("tokenizers", "huggingface_hub")


def load_config(path: Path) -> tuple[dict, dict]:
    """설정 오타·잘못된 타입을 처리 전에 거부하고 상대 경로를 설정 파일 기준으로 푼다."""
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"청킹 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    if set(config["tokenizer"]) != TOKENIZER_FIELDS or type(config["tokenizer"]["add_special_tokens"]) is not bool:
        raise ValueError(f"tokenizer 필드를 확인하세요: {sorted(TOKENIZER_FIELDS)}")
    if set(config["labels"]) != LABEL_FIELDS or set(config["kind_markers"]) != MARKER_FIELDS:
        raise ValueError("labels·kind_markers 필드를 확인하세요.")
    label_roles(config["labels"])
    for key in ("max_tokens", "table_header_rows_without_th"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
    if type(config["overlap_tokens"]) is not int or not 0 <= config["overlap_tokens"] < config["max_tokens"]:
        raise ValueError("overlap_tokens는 0 이상 max_tokens 미만의 정수여야 합니다.")
    if type(config["caption_max_gap_points"]) not in (int, float) or config["caption_max_gap_points"] < 0:
        raise ValueError("caption_max_gap_points는 0 이상의 숫자여야 합니다.")
    if (not isinstance(config["table_header_rules"], list)
            or not set(config["table_header_rules"]) <= set(HEADER_RULES)):
        raise ValueError(f"table_header_rules는 {HEADER_RULES} 중에서 고른 목록이어야 합니다.")
    overlap = config["caption_min_horizontal_overlap"]
    if type(overlap) not in (int, float) or not 0 <= overlap <= 1:
        raise ValueError("caption_min_horizontal_overlap은 0~1 사이 숫자여야 합니다.")
    rules = config["title_rules"]
    if (not isinstance(rules, dict) or set(rules) != TITLE_RULE_FIELDS
            or any(type(rules[k]) is not bool for k in ("stack_unused_same_level", "reanchor"))
            or type(rules["column_overlap_ratio"]) not in (int, float) or not 0 <= rules["column_overlap_ratio"] <= 1
            or type(rules["vertical_margin_points"]) not in (int, float) or rules["vertical_margin_points"] < 0):
        raise ValueError(f"title_rules 필드와 값을 확인하세요: {sorted(TITLE_RULE_FIELDS)}")
    margin = config["repeated_margin"]
    if (not isinstance(margin, dict) or set(margin) != MARGIN_FIELDS
            or any(type(margin[k]) not in (int, float) or not 0 <= margin[k] <= 1 for k in ("margin_ratio", "min_line_share"))
            or type(margin["min_pages"]) is not int or margin["min_pages"] < 1):
        raise ValueError(f"repeated_margin 필드와 값을 확인하세요: {sorted(MARGIN_FIELDS)}")
    if not isinstance(config["input_runs"], list) or not config["input_runs"]:
        raise ValueError("input_runs에는 파싱 실행 폴더가 하나 이상 필요합니다.")
    for key in ("rerecognition_runs", "enrichment_runs"):
        if not isinstance(config[key], list):
            raise ValueError(f"{key}는 결과 폴더 목록이어야 합니다(없으면 빈 목록).")
    base = path.parent
    paths = {"input_runs": [(base / item).resolve() for item in config["input_runs"]],
             "rerecognition_runs": [(base / item).resolve() for item in config["rerecognition_runs"]],
             "enrichment_runs": [(base / item).resolve() for item in config["enrichment_runs"]],
             "selection": (base / config["selection"]).resolve(),
             "output_root": (base / config["output_root"]).resolve()}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def page_flags(record: dict, rules: set, overrides: dict | None = None) -> tuple[dict, str]:
    """파싱 규칙 검사의 의심 신호를 요소별 집합으로 바꾼다. 검사 실패는 숨기지 않고 상태로 돌려준다.

    overrides에 대체 글자가 있는 블록은 그 글자를 넣은 페이지 사본으로 검사한다. 반복·길이 신호뿐 아니라 표 구조 상한,
    텍스트층 대조, 등차 숫자 신호도 청크에 들어갈 글자를 기준으로 계산하기 위해서다. 원래 출력과 원시 결과가 달라져 생기는
    확정 오류(raw_mapping)는 suspected가 아니므로 아래에서 걸러진다. 원래 기록은 바꾸지 않는다.
    """
    replaced = {eid: item for eid, item in (overrides or {}).items() if "content" in item}
    if replaced:
        # content_origin은 그 글자가 모델 한 번의 출력이 아니라는 표시다(재인식은 단계 이름을 쓴다).
        blocks = [{**block, "content": replaced[block["element_id"]]["content"],
                   "content_origin": replaced[block["element_id"]]["source"].get("content_origin")
                   or replaced[block["element_id"]]["source"]["stage"]}
                  if block.get("element_id") in replaced else block
                  for block in (record.get("parsing") or {}).get("blocks", [])]
        record = {**record, "parsing": {**record["parsing"], "blocks": blocks}}
    try:
        result = inspect_page(record)
    except (ValueError, TypeError, KeyError) as exc:
        return {}, f"unavailable: {type(exc).__name__}"
    flags: dict[str, set] = {}
    for finding in result["findings"]:
        if finding["rule"] not in rules or finding["status"] != "suspected":
            continue
        # 병합 그룹 신호는 요소 하나가 아니라 그룹 구성원 목록에 붙는다.
        members = finding["evidence"].get("members") or [finding["element_id"]]
        for element_id in members:
            if element_id:
                flags.setdefault(element_id, set()).add(finding["rule"])
    return flags, "inspected"


def load_rerecognition(input_run: Path, candidates: list[Path]) -> tuple[dict | None, dict]:
    """입력 실행에 해당하는 재인식 결과를 찾아 {element_id: 처리} 사전으로 바꾼다.

    재인식 기록의 input_run_json_sha256이 입력 실행 run.json의 해시와 같아야 같은 실행으로 본다.
    경로 이름만 같고 내용이 다른 실행에 다른 결과를 덮어쓰지 않기 위해서다. 둘 이상 맞으면 거부한다.
    반환값의 처리에는 페이지 JSON 해시를 함께 담아, 적용할 때 그 페이지가 바뀌지 않았는지 확인한다.
    """
    run_hash = file_hash(input_run / PARSING_RUN_FILE)
    matches = []
    for folder in candidates:
        record = read_json(folder / REREC_RUN_FILE)
        if record.get("input_run_json_sha256") == run_hash:
            matches.append((folder, record))
    if not matches:
        return None, {}
    if len(matches) > 1:
        raise ValueError(f"한 입력 실행에 재인식 결과가 여럿입니다: {[str(f) for f, _ in matches]}")
    folder, record = matches[0]
    blocks_path = folder / REREC_BLOCKS_FILE
    overrides = {}
    for line in blocks_path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        source = {"run": folder.name, "status": row["status"],
                  "dpi": next((a["dpi"] for a in row["attempts"] if a["accepted"]), None),
                  "original_content_sha256": row["original"]["content_sha256"],
                  # v2 재인식 기록의 대상 규칙·채택 방식·프롬프트다. v1 기록에는 없어 생성 한도 대상으로 본다.
                  "targets": row.get("targets", ["generation_limit"]), "mode": row.get("mode"),
                  "prompt": row.get("accepted_prompt")}
        if row["status"] == REREC_KEPT:
            continue
        if row["status"] == REREC_ACCEPTED:
            item = {"content": row["content"], "source": {**source, "content_sha256": row["content_sha256"]}}
        elif row["status"] in REREC_EXCLUSION_REASONS:
            item = {"exclude": REREC_EXCLUSION_REASONS[row["status"]], "source": source}
        else:
            raise ValueError(f"알 수 없는 재인식 상태입니다: {row['status']!r}")
        item["source"]["stage"] = "rerecognition"
        overrides[row["element_id"]] = {**item, "label": row["label"], "page_json": row["page_json"],
                                        "page_json_sha256": row["page_json_sha256"]}
    info = {"path": str(folder), "run_json_sha256": file_hash(folder / REREC_RUN_FILE),
            "blocks_jsonl_sha256": file_hash(blocks_path), "blocks": len(overrides)}
    return info, overrides


def load_enrichment(input_run: Path, candidates: list[Path]) -> tuple[dict | None, dict, list, dict]:
    """입력 실행에 해당하는 파생 보정 결과를 찾아 (요약, 대체, 추가 목록, 참조)로 나눈다.

    대체는 재인식과 같은 형식({element_id: {"content", "source", ...}})이라 청킹이 같은 경로로 적용한다.
    추가 행은 페이지 JSON 경로와 끼워 넣을 위치(before_element_id·after_element_id)를 담는다.
    """
    run_hash = file_hash(input_run / PARSING_RUN_FILE)
    matches = [(folder, read_json(folder / ENRICH_RUN_FILE)) for folder in candidates]
    matches = [(folder, record) for folder, record in matches if record.get("input_run_json_sha256") == run_hash]
    if not matches:
        return None, {}, [], {}
    # 파생 보정(enrich)과 표 재분할(table_resplit)처럼 한 입력에 여러 결과를 함께 쓸 수 있다.
    # 같은 블록을 둘 이상이 바꾸면 어느 쪽을 쓸지 정할 수 없어 멈춘다.
    replaced, added, annotations, runs = {}, [], {}, []
    for folder, _ in matches:
        blocks_path = folder / ENRICH_BLOCKS_FILE
        runs.append({"path": str(folder), "run_json_sha256": file_hash(folder / ENRICH_RUN_FILE),
                     "blocks_jsonl_sha256": file_hash(blocks_path)})
        for line in blocks_path.read_text(encoding="utf-8").splitlines():
            add_enrichment_row(json.loads(line), folder, replaced, added, annotations)
    info = {"runs": runs, "replace": len(replaced), "add": len(added), "annotate": len(annotations)}
    return info, replaced, added, annotations


def add_enrichment_row(row: dict, folder: Path, replaced: dict, added: list, annotations: dict) -> None:
    """파생 보정 결과 한 줄을 종류별 사전·목록에 넣는다. 같은 블록의 내용을 두 결과가 바꾸면 이어진 경우만 받는다.

    내용 대체(replace)와 참조 정보(annotate)는 서로 다른 필드라 같은 블록에 함께 붙을 수 있다.
    표 재분할이 바꾼 표를 파생 보정이 다시 바꾼 경우처럼, 한쪽의 원래 내용 해시가 다른 쪽이 바꾼 내용의 해시와 같으면
    뒤 단계 내용을 쓰고 앞 단계 출처를 base로 남긴다(chain_replacement).
    """
    source = {"stage": "enrichment", "run": folder.name, "rule": row["rule"]}
    if row["kind"] == "replace":
        item = {"content": row["content"], "label": row["label"], "page_json": row["page_json"],
                "page_json_sha256": row["page_json_sha256"],
                "source": {**source, "content_origin": row["content_origin"], "content_sha256": row["content_sha256"],
                           "original_content_sha256": row["original_content_sha256"]}}
        existing = replaced.get(row["element_id"])
        replaced[row["element_id"]] = item if existing is None else chain_replacement(row["element_id"], existing, item)
    elif row["kind"] == "add":
        added.append({**row, "source": {**source, "content_origin": row["block"]["content_origin"]}})
    elif row["kind"] == "annotate":
        if row["element_id"] in annotations:
            raise ValueError(f"여러 파생 보정 결과가 같은 블록에 참조를 붙입니다: {row['element_id']}")
        annotations[row["element_id"]] = {"page_json": row["page_json"], "page_json_sha256": row["page_json_sha256"],
                                          "pdf_images": row["pdf_images"]}
    else:
        raise ValueError(f"알 수 없는 파생 보정 종류입니다: {row['kind']!r}")


def chain_replacement(element_id: str, first: dict, second: dict) -> dict:
    """같은 블록의 두 대체 중 다른 쪽 결과 위에서 계산된 것을 고르고 앞 단계 출처를 base로 남긴다. 이어지지 않으면 멈춘다."""
    if second["source"].get("original_content_sha256") == first["source"].get("content_sha256"):
        return {**second, "source": {**second["source"], "base": first["source"]}}
    if first["source"].get("original_content_sha256") == second["source"].get("content_sha256"):
        return {**first, "source": {**first["source"], "base": second["source"]}}
    raise ValueError(f"두 단계가 같은 블록 내용을 서로 다른 기준에서 바꿉니다: {element_id}")


def distribution(values: list[int]) -> dict:
    """토큰 수 분포 요약이다. 값이 하나뿐이면 분위수 대신 그 값을 쓴다."""
    if not values:
        return {"count": 0}
    p90 = statistics.quantiles(values, n=QUANTILE_PARTS)[-1] if len(values) > 1 else values[0]
    return {"count": len(values), "min": min(values), "median": statistics.median(values),
            "p90": p90, "max": max(values), "total": sum(values)}


def code_hashes() -> dict:
    """청크 결과에 영향을 주는 코드의 해시다. 청킹 전체와 사용한 파싱 검사·공통 모듈을 포함한다."""
    root = Path(__file__).resolve().parents[1]
    files = sorted(Path(__file__).parent.glob("*.py")) + sorted(Path(common.__file__).parent.glob("*.py"))
    # quality_checks가 쓰는 텍스트층·표 격자 모듈도 신호 결과를 바꾸므로 함께 남긴다(margins.py도 text_layer를 쓴다).
    files += [root / "parsing" / name for name in ("quality_checks.py", "pdf_source.py", "text_layer.py", "table_text_layer.py")]
    return {path.relative_to(root).as_posix(): file_hash(path) for path in files}


def environment() -> dict:
    packages = {}
    for name in RECORDED_PACKAGES:
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    return {"python": sys.version, "platform": platform.platform(), "packages": packages}


def margin_exclusions(input_run: Path, selection: dict, settings: dict) -> dict:
    """문서마다 여러 페이지 여백에 반복되는 블록을 찾아 청킹 제외 항목({요소 ID: override})으로 만든다(P-22).

    판정은 margins.repeated_margin_blocks가 한다. 선정 목록의 페이지끼리만 비교하므로 선정 페이지가 적은 문서는 반복을 덜 찾는다.
    """
    exclusions = {}
    for item in selection["documents"]:
        doc_id = document_id(item["document_name"])
        paths = [input_run / document_path(doc_id, f"{page_stem(n)}.json") for n in sorted(item["page_numbers"])]
        records = {path: read_json(path) for path in paths if path.is_file()}
        found = repeated_margin_blocks(list(records.values()), settings)
        for path, record in records.items():
            for block in (record.get("parsing") or {}).get("blocks", []):
                if block["element_id"] in found:
                    exclusions[block["element_id"]] = {
                        "exclude": MARGIN_REASON, "label": block["label"],
                        "source": {"stage": MARGIN_REASON, **found[block["element_id"]]},
                        "page_json": path.relative_to(input_run).as_posix(), "page_json_sha256": file_hash(path)}
    return exclusions


def selected_pages(input_run: Path, selection: dict):
    """선정 목록 순서대로 (문서명, 페이지 번호, 페이지 JSON 경로)를 낸다. 파일 존재는 호출부가 확인한다."""
    for item in selection["documents"]:
        doc_id = document_id(item["document_name"])
        for number in sorted(item["page_numbers"]):
            yield item["document_name"], number, input_run / document_path(doc_id, f"{page_stem(number)}.json")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    """한 줄에 객체 하나씩 새 파일로 저장한다. NaN을 거부하고 기존 파일은 덮어쓰지 않는다."""
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def chunk_run(input_run: Path, config: dict, context: dict, selection: dict, counter) -> dict:
    """파싱 실행 하나를 청킹해 새 출력 폴더에 저장하고 요약을 반환한다."""
    started = perf_counter()
    parsing_run = read_json(input_run / PARSING_RUN_FILE)
    parser = parsing_run["parser"]
    rerecognition, overrides = load_rerecognition(input_run, context["paths"]["rerecognition_runs"])
    enrichment, enriched, additions, annotations = load_enrichment(input_run, context["paths"]["enrichment_runs"])
    # 재인식이 바꾼 블록을 파생 보정이 다시 바꿨으면 이어서 적용한다. 재인식이 청킹에서 뺀 블록(exclude)은 내용이 없어 잇지 않는다.
    for element_id in set(overrides) & set(enriched):
        if "content" not in overrides[element_id]:
            raise ValueError(f"재인식이 제외한 블록을 파생 보정이 바꿉니다: {element_id}")
        enriched[element_id] = chain_replacement(element_id, overrides[element_id], enriched[element_id])
    overrides = {**overrides, **enriched}
    # 반복 여백 블록은 청크에서 뺀다. 앞 단계가 내용을 바꾼 블록이어도 빼고, 바꾼 단계를 출처에 남긴다.
    for element_id, item in margin_exclusions(input_run, selection, config["repeated_margin"]).items():
        if element_id in overrides:
            item["source"]["replaced_by"] = overrides[element_id]["source"].get("stage")
        overrides[element_id] = item
    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
    output = context["paths"]["output_root"] / f"chunking_{parser}_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / RUN_FILE, {
        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "strategy": "layout_structure",
        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
        "input_run": str(input_run), "input_parser": parser,
        "input_run_json_sha256": file_hash(input_run / PARSING_RUN_FILE),
        "selection_path": str(context["paths"]["selection"]),
        "selection_sha256": file_hash(context["paths"]["selection"]),
        "rerecognition": rerecognition,
        "enrichment": enrichment,
        "tokenizer": counter.record, "quality_rule_version": RULE_VERSION, "quality_checks": LIMITS_RECORD,
        "code_sha256": code_hashes(), "environment": environment()})

    rules = set(config["flag_rules"])
    chunks, excluded, pages = [], [], []
    missing, unreadable, unassigned = [], [], []
    totals = Counter()
    unmapped = Counter()
    applied_overrides: dict = {}
    blocks_total = blocks_in_chunks = blocks_heading_only = 0
    for name, number, path in selected_pages(input_run, selection):
        if not path.is_file():
            missing.append({"document_name": name, "page_number": number})
            continue
        try:
            record = read_json(path)
        except (OSError, UnicodeError, ValueError) as exc:
            unreadable.append({"document_name": name, "page_number": number, "reason": type(exc).__name__})
            continue
        page_json = path.relative_to(input_run).as_posix()
        page_overrides = {eid: item for eid, item in overrides.items() if item["page_json"] == page_json}
        page_additions = [row for row in additions if row["page_json"] == page_json]
        page_annotations = {eid: item for eid, item in annotations.items() if item["page_json"] == page_json}
        for item in list(page_overrides.values()) + page_additions + list(page_annotations.values()):
            # 재인식 이후 페이지 JSON이 바뀌었다면 대상 블록의 원래 출력이 달라졌을 수 있어 적용하지 않는다.
            if item["page_json_sha256"] != file_hash(path):
                raise ValueError(f"재인식·파생 보정 이후 페이지 JSON이 바뀌었습니다: {page_json}")
        applied_overrides.update(page_overrides)
        flags, flag_status = page_flags(record, rules, page_overrides)
        page_chunks, page_excluded, stats = build_page_chunks(record, config, counter, flags, parser,
                                                              page_overrides, page_additions, page_annotations)
        source = {"page_json": path.relative_to(input_run).as_posix(), "page_json_sha256": file_hash(path),
                  "page_status": record.get("status"), "quality_flags": flag_status}
        for chunk in page_chunks:
            chunk["source"] = source
        for item in page_excluded:
            item.update(page_id=record.get("page_id"), page_json=source["page_json"])
        chunks += page_chunks
        excluded += page_excluded
        pages.append({"page_id": record.get("page_id"), "chunks": len(page_chunks),
                      "excluded": len(page_excluded), "quality_flags": flag_status,
                      # 제목 위치를 옮긴 기록(C-09). 바뀐 청크를 페이지 이미지와 대조할 때 쓴다.
                      "titles_reanchored": stats.get("titles_reanchored", [])})
        for key in ("captions_attached", "captions_as_text", "title_only_chunks", "hard_splits",
                    "table_parse_failures", "titles_stacked", "derived_blocks"):
            totals[key] += stats.get(key, 0)
        unmapped.update(stats.get("unmapped_labels", {}))
        # 모든 블록이 청크 내용·제목 문맥·제외 기록 중 한 곳에 있어야 한다. 빠진 블록은 숨기지 않는다.
        content_ids = {e for c in page_chunks for e in c["element_ids"]}
        heading_ids = {e for c in page_chunks for e in c["heading_element_ids"]}
        excluded_ids = {e["element_id"] for e in page_excluded}
        # 파싱 실패 페이지는 페이지 단위 제외 기록(element_id=None) 하나로 남기므로 블록 대조에서 뺀다.
        page_not_parsed = None in excluded_ids
        for block in (record.get("parsing") or {}).get("blocks", []):
            blocks_total += 1
            element_id = block["element_id"]
            if element_id in content_ids:
                blocks_in_chunks += 1
            elif element_id in heading_ids:
                blocks_heading_only += 1
            elif element_id not in excluded_ids and not page_not_parsed:
                unassigned.append(element_id)

    write_jsonl(output / CHUNKS_FILE, chunks)
    write_jsonl(output / EXCLUDED_FILE, excluded)
    tokens = [c["token_count"] for c in chunks]
    limit = counter.model_position_limit
    summary = {
        "schema_version": CONFIG_SCHEMA,
        "status": "completed" if not (missing or unreadable or unassigned) else "completed_with_problems",
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": perf_counter() - started,
        "input_run": str(input_run), "input_parser": parser, "output_dir": str(output),
        "pages": {"selected": sum(len(d["page_numbers"]) for d in selection["documents"]),
                  "chunked": len(pages), "missing": missing, "unreadable": unreadable,
                  "quality_flags_unavailable": sum(p["quality_flags"] != "inspected" for p in pages)},
        "blocks": {"total": blocks_total, "in_chunks": blocks_in_chunks, "heading_only": blocks_heading_only,
                   "excluded": len([e for e in excluded if e["element_id"]]), "unassigned": unassigned},
        "chunks": {"total": len(chunks), "by_kind": dict(Counter(c["kind"] for c in chunks)),
                   "flagged": sum(bool(c["flags"]) for c in chunks),
                   "by_flag": dict(Counter(f for c in chunks for f in c["flags"])),
                   "split_groups": sum(c["split"]["index"] == 0 and c["split"]["count"] > 1 for c in chunks)},
        "tokens": {"all": distribution(tokens),
                   "unflagged": distribution([c["token_count"] for c in chunks if not c["flags"]]),
                   "max_tokens": config["max_tokens"],
                   "over_max_tokens": sum(t > config["max_tokens"] for t in tokens),
                   "model_position_limit": limit,
                   "over_model_limit": sum(t > limit for t in tokens) if limit else None},
        "excluded_by_reason": dict(Counter(e["reason"] for e in excluded)),
        # 선정 범위 밖 페이지의 재인식 결과는 적용하지 않으므로 적용 수와 기록 수를 따로 센다.
        "rerecognition": None if rerecognition is None else {
            **rerecognition, "applied": sum(i["source"].get("stage") == "rerecognition" for i in applied_overrides.values()),
            "replaced": sum("content" in i and i["source"].get("stage") == "rerecognition" for i in applied_overrides.values()),
            "excluded": sum("exclude" in item for item in applied_overrides.values())},
        "enrichment": None if enrichment is None else {
            **enrichment, "replaced_applied": sum(i["source"].get("stage") == "enrichment" for i in applied_overrides.values()),
            "added_in_chunks": totals["derived_blocks"]},
        "unmapped_labels": dict(unmapped),
        **{key: totals[key] for key in ("captions_attached", "captions_as_text", "title_only_chunks",
                                         "hard_splits", "table_parse_failures", "titles_stacked")},
        "titles_reanchored": sum(len(p["titles_reanchored"]) for p in pages),
        "per_page": pages,
    }
    write_json(output / SUMMARY_FILE, summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="파싱 결과의 구조 기반 청킹")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="청킹 설정 JSON")
    cli.add_argument("--input-run", type=Path, action="append",
                     help="설정의 input_runs 대신 처리할 파싱 실행 폴더. 여러 번 지정 가능")
    cli.add_argument("--check", action="store_true", help="설정·입력 확인만. 다운로드·파일 생성 없음")
    options = cli.parse_args(argv)
    try:
        config, context = load_config(options.config)
        if options.input_run:
            context["paths"]["input_runs"] = [path.resolve() for path in options.input_run]
            config = {**config, "input_runs": [str(path) for path in context["paths"]["input_runs"]]}
        selection = load_selection(context["paths"]["selection"])
        inputs = []
        for run in context["paths"]["input_runs"]:
            if not (run / PARSING_RUN_FILE).is_file():
                raise ValueError(f"파싱 실행 폴더가 아닙니다: {run}")
            found = sum(path.is_file() for _, _, path in selected_pages(run, selection))
            rerecognition, _ = load_rerecognition(run, context["paths"]["rerecognition_runs"])
            enrichment = load_enrichment(run, context["paths"]["enrichment_runs"])[0]
            inputs.append({"input_run": str(run), "parser": read_json(run / PARSING_RUN_FILE).get("parser"),
                           "selected_pages_found": found, "rerecognition": rerecognition, "enrichment": enrichment})
        if options.check:
            print(json.dumps({"status": "configuration_valid", "config": context["path"],
                              "inputs": inputs, "output_root": str(context["paths"]["output_root"])},
                             ensure_ascii=False, indent=2))
            return 0
        from .tokens import TokenCounter
        counter = TokenCounter(config["tokenizer"])
        results = []
        for run in context["paths"]["input_runs"]:
            summary = chunk_run(run, config, context, selection, counter)
            results.append({key: summary[key] for key in ("status", "input_parser", "output_dir")}
                           | {"chunks": summary["chunks"]["total"], "tokens": summary["tokens"]["all"]})
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0 if all(r["status"] == "completed" for r in results) else 1
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.exit(2, f"청킹 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
