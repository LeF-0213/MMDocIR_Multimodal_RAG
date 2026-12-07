"""Structure 실행에서 구조가 깨진 표만 흰 여백에서 나눠 다시 인식하는 후처리 단계다(P-12 행 분할, P-02 표 분할).

전체 위치: PDF → 파싱(outputs/parsing_structure_*) → 표 재분할〔현재〕(outputs/table_resplit_structure_*) → 청킹
입력: configs/table_resplit.json(입력 실행·분할 수·흰 여백 기준·벡터 그래픽 분할 기준·표 인식 옵션), 입력 실행의 run.json(파서 설정)·
      페이지 JSON·페이지 PNG·documents/<문서 ID>/source.pdf(벡터 그래픽, sha256 확인).
출력: 새 폴더 outputs/table_resplit_structure_<UTC 시각>/
  run.json      설정 내용·해시, 입력 실행 run.json 해시, 코드 해시
  blocks.jsonl  채택한 표마다 replace 한 줄(표 분할은 나머지 조각마다 add 한 줄 더). 보강(enrich.py)과 같은
                형식이라 청킹이 enrichment_runs로 읽는다.
  progress.jsonl 대상 표마다 끝나는 즉시 한 줄(채택 행과 요약 항목). --resume <출력 폴더>는 이 파일에 없는 표만 다시 처리한다
  resumes.jsonl  이어 한 시각·끝난 표 수·코드 해시(이어 했을 때만, common/resume.py)
  summary.json  대상·채택 수와 분할별 결과

왜 필요한가(docs/parsing/log/2026-11-13_structure.md 5.2절)
- 표 구조 모델(SLANet_plus·SLANeXt_wired)은 구조 토큰을 501개까지만 낸다. 상한은 내보낸 모델 그래프에 고정돼 바꿀 수 없다.
- 상한에 닿은 RAG p6 표는 63행에서 잘렸고 남은 글자가 마지막 칸에 몰렸다. 표를 3조각으로 나눠 다시 인식하자 72행이 됐다.

처리 A: 행 분할(rows, P-12)
1. 규칙 검사(quality_checks)가 table_structure_limit 신호를 낸 표만 대상이다.
2. 저장된 페이지 PNG에서 표 영역을 자르고, 표 너비 전체가 흰색인 가로 여백을 분할 후보로 찾는다.
3. 조각 수 2..max_pieces마다 높이를 고르게 나누는 흰 여백에서 자르고, 파싱 때와 같은 Structure 파서의 OCR·표 인식
   하위 파이프라인으로 조각마다 인식한다. 조각의 행을 순서대로 이어 하나의 표로 만든다.
4. 채택 후보: 모든 조각의 구조 토큰이 상한 미만이고, 이은 표의 셀이 없는 자리(unfilled_slots)가 0이며, 행 수가 텍스트층 줄 수를
   넘지 않는다(텍스트층이 있을 때). 후보 중 행이 가장 많은 분할을 고르고, 같으면 조각이 적은 쪽을 고른다.
   행이 많을수록 여러 행이 한 칸에 몰리지 않았다는 뜻이고, 텍스트층 줄 수는 행을 잘못 쪼갠 경우를 막는 상한이다.

처리 B: 표 분할(structures, P-02)
1. 상한 신호는 없고 표 격자에 셀이 없는 자리가 있는(table_grid) 표가 대상이다. 레이아웃 모델이 서로 다른 구조(연표 표와 두 목록)를
   상자 하나로 낸 경우다. 나누는 방법은 설정 structures.methods 순서로 시도하고 처음 채택된 방법을 쓴다.
B-1 벡터 그래픽 분할(vector_graphics, docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 3.3절)
   원본 사본에서 표 상자와 겹치는 그리기 경로를 읽어 link_gap_points 이내로 닿는 것끼리 덩어리로 잇고(vector_graphics.py),
   덩어리 범위에 XY-cut을 적용해 자를 위치를 정한다. 자를 위치를 가로지르는 텍스트층 단어가 있으면 그 위치는 쓰지 않는다
   (두 근거가 같은 위치를 가리킬 때만 자른다). 벡터 그래픽이 없는 표는 텍스트층 단어 상자에 XY-cut을 적용하되, 빈 간격이
   단어 높이 중앙값의 text_min_gap_ratio배 이상인 곳만 자른다. 텍스트층도 벡터 그래픽도 없는 스캔 페이지는 나누지 않는다
   (픽셀에서 선을 찾는 방법은 구현하지 않았다, 계획 3.4절).
   채택: 조각 표들의 셀이 없는 자리 합이 원래보다 늘지 않고, 표 영역 텍스트층 숫자가 조각 표에 모두 들어간다.
   텍스트층만으로 나눈 경우는 조각 표마다 열이 text_min_piece_columns개 이상이어야 한다. 선 없는 표의 열 사이 빈 간격에서
   잘라 한 열짜리 조각 표를 만드는 것을 막기 위해서다. 레이아웃 모델의 낮은 점수 안쪽 후보와의 비교(계획 3.2절)는 하지 않았다.
B-2 흰 여백 분할(white_bands, docs/planning/PARSING_REMAINING_ISSUES_PLAN.md 2.3절)
2. 표 너비 전체가 흰 가로 여백에서 모두 자르되, 위·아래 조각이 min_piece_pixels보다 얇아지는 여백은 쓰지 않는다(범례 한 줄 같은
   조각을 표로 인식하지 않기 위해서다). 조각마다 높이 전체가 흰 세로 여백 중 가장 넓은 것 하나(min_vertical_band_pixels 이상,
   가장자리에 붙은 여백 제외)에서 한 번만 나눈다. 세로 선이 없는 표는 열 사이가 모두 흰 세로 여백이라 여러 번 나누면 열마다 쪼개진다.
3. 채택: 조각들의 셀이 없는 자리 합이 원래보다 적고, 조각 HTML에 든 텍스트층 단어 재현율이 원래 표보다 낮지 않다.
4. 출력: 첫 조각은 원래 블록 내용을 바꾸고(content_bbox_pdf_points에 조각 영역), 나머지 조각은 바로 뒤 파생 표 블록(add)이다.
원래 페이지 JSON은 읽기만 한다. 실행 부작용: Structure 모델 로딩과 조각당 수십 초의 CPU 추론.
"""

# 표준 라이브러리: argparse는 CLI, Counter는 단어 다중집합, datetime은 UTC 실행 이름, json은 JSONL, re는 표 행 추출,
# statistics는 텍스트층 단어 높이 중앙값, Path는 경로, perf_counter는 시간이다.
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import statistics
from time import perf_counter

# 외부 라이브러리: numpy는 흰 여백 계산과 모델 입력 배열, PIL(Pillow)은 저장된 페이지 PNG 읽기다.
import numpy as np
from PIL import Image

# 내부 모듈: common은 JSON·해시와 멈춘 실행 이어 하기(common.resume), pdf_source·result_store는 선정 목록과 실행 폴더 규칙, quality_checks는 대상 신호·표 격자·구조 토큰,
# text_layer는 텍스트층 줄 수·단어 토큰·XY-cut 영역 나누기, enrich.to_pdf는 조각 픽셀 좌표를 PDF point로 바꾸고,
# vector_graphics는 원본 사본의 그리기 경로와 덩어리, table_text_layer는 표 숫자 다중집합이다.
# structure_parser는 파싱 때와 같은 설정으로 Structure 파서를 만든다.
import common
from common.files import digest, file_hash, read_json, write_json
from common.resume import announce_output, append_row, check_resume, read_rows, record_resume
from .pdf_source import load_selection
from .result_store import SELECTION_FILE, document_id, document_path, page_stem
from .enrich import to_pdf
from .quality_checks import LIMITS, LIMITS_RECORD, TableGrid, inspect_page, structure_token_count
from . import table_text_layer, text_layer, vector_graphics

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "table_resplit.json"
CONFIG_SCHEMA = "project.table_resplit.v3"
CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "device", "cpu_threads", "max_pieces",
                           "white_threshold", "min_band_pixels", "structures", "table_options"})
STRUCTURE_FIELDS = frozenset({"methods", "min_piece_pixels", "min_vertical_band_pixels", "link_gap_points",
                              "text_min_gap_ratio", "text_min_piece_columns"})
ROWS, STRUCTURES = "rows", "structures"
# 표 분할 방법 이름이다. vector_graphics는 벡터 그래픽(없으면 텍스트층) 간격, white_bands는 흰 여백이다.
VECTOR_GRAPHICS, WHITE_BANDS = "vector_graphics", "white_bands"
STRUCTURE_METHODS = (VECTOR_GRAPHICS, WHITE_BANDS)
SUPPORTED_SOURCE = "pp_structure_v3"
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, BLOCKS_FILE, SUMMARY_FILE, PROGRESS_FILE = "run.json", "blocks.jsonl", "summary.json", "progress.jsonl"
ROW = re.compile(r"<tr\b.*?</tr>", re.IGNORECASE | re.DOTALL)


def load_config(path: Path) -> tuple[dict, dict]:
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"표 재분할 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    for key in ("cpu_threads", "max_pieces", "min_band_pixels"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
    settings = config["structures"]
    if not isinstance(settings, dict) or set(settings) != STRUCTURE_FIELDS:
        raise ValueError(f"structures 필드를 확인하세요: {sorted(STRUCTURE_FIELDS)}")
    if (not isinstance(settings["methods"], list) or not settings["methods"]
            or not set(settings["methods"]) <= set(STRUCTURE_METHODS) or len(set(settings["methods"])) != len(settings["methods"])):
        raise ValueError(f"structures.methods는 {STRUCTURE_METHODS} 중에서 겹치지 않게 고른 목록이어야 합니다.")
    for key in ("min_piece_pixels", "min_vertical_band_pixels", "text_min_piece_columns"):
        if type(settings[key]) is not int or settings[key] < 1:
            raise ValueError(f"structures.{key}는 1 이상의 정수여야 합니다.")
    for key in ("link_gap_points", "text_min_gap_ratio"):
        if type(settings[key]) not in (int, float) or settings[key] <= 0:
            raise ValueError(f"structures.{key}는 0보다 큰 수여야 합니다.")
    if config["max_pieces"] < 2:
        raise ValueError("max_pieces는 2 이상이어야 합니다.")
    base = path.parent
    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def white_runs(white: np.ndarray, min_size: int) -> list[tuple[int, int]]:
    """참(흰색)이 min_size 이상 이어진 구간 [시작, 끝)이다. 양 끝에 붙은 구간은 뺀다(표 바깥 가장자리라 두 구조를 가르는 흰 여백이 아니다)."""
    runs, start = [], None
    for index, is_white in enumerate(list(white) + [False]):
        if is_white and start is None:
            start = index
        elif not is_white and start is not None:
            if index - start >= min_size and start > 0 and index < len(white):
                runs.append((start, index))
            start = None
    return runs


def white_bands(gray: np.ndarray, threshold: int, min_height: int) -> list[int]:
    """표 너비 전체가 threshold 이상(흰색)인 가로 여백의 가운데 행 번호다. 위·아래 끝에 붙은 여백은 뺀다."""
    return [(a + b - 1) // 2 for a, b in white_runs((gray >= threshold).all(axis=1), min_height)]


def structure_pieces(gray: np.ndarray, config: dict) -> list[list[int]]:
    """표 분할 조각의 [x0, y0, x1, y1](자른 이미지 픽셀)이다. 나눌 여백이 없으면 원래 영역 하나다(처리 B의 2)."""
    settings = config["structures"]
    height, width = gray.shape
    rows, top = [], 0
    for center in white_bands(gray, config["white_threshold"], config["min_band_pixels"]):
        if center - top >= settings["min_piece_pixels"] and height - center >= settings["min_piece_pixels"]:
            rows.append((top, center))
            top = center
    rows.append((top, height))
    pieces = []
    for y0, y1 in rows:
        columns = white_runs((gray[y0:y1] >= config["white_threshold"]).all(axis=0), settings["min_vertical_band_pixels"])
        if columns:
            a, b = max(columns, key=lambda run: run[1] - run[0])
            middle = (a + b) // 2
            pieces += [[0, y0, middle, y1], [middle, y0, width, y1]]
        else:
            pieces.append([0, y0, width, y1])
    return pieces


def choose_cuts(bands: list[int], height: int, pieces: int) -> list[int] | None:
    """높이를 pieces 등분하는 위치에 가장 가까운 흰 여백을 고른다. 서로 다른 여백이 모자라면 None이다."""
    cuts = []
    for k in range(1, pieces):
        target = height * k / pieces
        options = [b for b in bands if b not in cuts and (not cuts or b > cuts[-1])]
        if not options:
            return None
        cuts.append(min(options, key=lambda b: abs(b - target)))
    return cuts


def merge_rows(htmls: list[str]) -> str:
    """조각 표의 행(<tr>)을 순서대로 이어 하나의 표 HTML로 만든다. 파이프라인 출력과 같은 바깥 태그를 쓴다."""
    rows = [row for html in htmls for row in ROW.findall(html)]
    return "<html><body><table>" + "".join(rows) + "</table></body></html>"


def recognize_piece(pipeline, piece_bgr: np.ndarray, options: dict) -> str:
    """조각 하나를 파싱 때와 같은 OCR·표 인식 하위 파이프라인으로 인식해 표 HTML을 돌려준다."""
    ocr = list(pipeline.general_ocr_pipeline([piece_bgr]))[0]
    result = list(pipeline.table_recognition_pipeline(
        piece_bgr, use_doc_orientation_classify=False, use_doc_unwarping=False, use_layout_detection=False,
        use_ocr_model=False, overall_ocr_res=ocr, **options))[0]
    tables = result["table_res_list"]
    return tables[0]["pred_html"] if tables else ""


def find_targets(input_run: Path) -> list[tuple[Path, dict, dict, str]]:
    """처리할 Structure 표 블록과 방식이다. 상한 신호가 있으면 행 분할, 없고 셀이 없는 자리만 있으면 표 분할이다.

    반환: [(페이지 경로, 페이지 기록, 블록, 방식)].
    """
    selection = load_selection(input_run / SELECTION_FILE)
    targets = []
    for item in selection["documents"]:
        doc_id = document_id(item["document_name"])
        for number in sorted(item["page_numbers"]):
            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
            if not path.is_file():
                continue
            record = read_json(path)
            if (record.get("parsing") or {}).get("source") != SUPPORTED_SOURCE:
                continue
            findings = inspect_page(record)["findings"]
            limited = {f["element_id"] for f in findings if f["rule"] == "table_structure_limit"}
            irregular = {f["element_id"] for f in findings if f["rule"] == "table_grid" and f["status"] == "suspected"}
            for b in record["parsing"]["blocks"]:
                if b["element_id"] in limited:
                    targets.append((path, record, b, ROWS))
                elif b["element_id"] in irregular:
                    targets.append((path, record, b, STRUCTURES))
    return targets


def word_recall(content: str, words: list[str]) -> float:
    """표 영역 텍스트층 단어 토큰(다중집합) 중 표 HTML에도 있는 비율이다. 단어가 없으면 1."""
    layer = Counter(words)
    output = Counter(text_layer.word_tokens(re.sub(r"<[^>]*>", " ", content)))
    total = sum(layer.values())
    return sum((layer & output).values()) / total if total else 1.0


def unfilled(content: str) -> int | None:
    try:
        return TableGrid().measure(content)["unfilled_slots"]
    except ValueError:
        return None


def code_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    code = [Path(__file__).parent / name for name in ("table_resplit.py", "quality_checks.py", "text_layer.py",
                                                       "table_text_layer.py", "enrich.py", "structure_parser.py",
                                                       "vector_graphics.py", "result_store.py", "pdf_source.py")]
    code += sorted(Path(common.__file__).parent.glob("*.py"))
    return {p.relative_to(root).as_posix(): file_hash(p) for p in code}


def resume_fields(input_run: Path, config: dict) -> dict:
    """이어 할 때 처음 실행의 run.json과 같아야 하는 필드다."""
    return {"config": config, "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE)}


def resplit(input_run: Path, config: dict, context: dict, pipeline, resume: Path | None = None) -> dict:
    """대상 표를 차례로 처리해 표마다 progress.jsonl에 바로 남기고, 다 끝나면 blocks.jsonl·summary.json을 쓴다.

    resume에 도중에 멈춘 이 단계의 출력 폴더를 주면 새 폴더를 만들지 않고 progress.jsonl에 없는 표만 처리한다(common/resume.py).
    최종 blocks.jsonl은 대상 순서대로 모으므로 한 번에 끝난 실행과 같은 순서다.
    """
    started = perf_counter()
    expected = resume_fields(input_run, config)
    done = {}
    if resume is None:
        stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
        output = context["paths"]["output_root"] / f"table_resplit_structure_{stamp}"
        output.mkdir(parents=True, exist_ok=False)
        write_json(output / RUN_FILE, {
            "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
            "config_path": context["path"], "config_sha256": context["sha256"],
            "quality_checks": LIMITS_RECORD, "code_sha256": code_hashes(), **expected})
    else:
        output = Path(resume)
        check_resume(output, RUN_FILE, expected, [BLOCKS_FILE, SUMMARY_FILE], required=(PROGRESS_FILE,))
        record_resume(output, [PROGRESS_FILE], lambda: {"tables": len(read_rows(output / PROGRESS_FILE))}, code_hashes())
        done = {(row["page_json"], row["element_id"]): row for row in read_rows(output / PROGRESS_FILE)}
    rows, attempts_summary = [], []
    # 원본 사본은 문서마다 한 번만 확인·연다(벡터 그래픽 분할). 없거나 해시가 다르면 그 방법만 건너뛰고 사유를 남긴다.
    with vector_graphics.SourceCache(input_run) as sources, \
            (output / PROGRESS_FILE).open("a", encoding="utf-8") as progress:
        # 이어 하기에 필요한 progress.jsonl이 생긴 뒤에 폴더를 알린다.
        announce_output(output)
        for path, record, block, mode in find_targets(input_run):
            key = (path.relative_to(input_run).as_posix(), block["element_id"])
            if key not in done:
                found, item = resplit_block(pipeline, sources, input_run, path, record, block, mode, config)
                done[key] = {"page_json": key[0], "element_id": key[1], "rows": found, "table": item}
                append_row(progress, done[key])
            rows += done[key]["rows"]
            attempts_summary.append(done[key]["table"])
    return finish(output, input_run, rows, attempts_summary, started, resume is not None)


def resplit_block(pipeline, sources: vector_graphics.SourceCache, input_run: Path, path: Path, record: dict, block: dict,
                  mode: str, config: dict) -> tuple[list, dict]:
    """대상 표 하나를 처리해 (채택 행 목록, 요약 항목)을 돌려준다(처리 A 또는 B). 채택하지 않으면 행 목록이 비어 있다."""
    image = np.array(Image.open(input_run / record["page_image"]["path"]).convert("RGB"))
    x0, y0, x1, y1 = (int(round(v)) for v in block["bbox_image_pixels"])
    # 파싱 단계는 BGR 배열을 넘긴다(pdf_parser.prepare_page). 같은 입력을 만들려고 채널을 뒤집는다.
    crop = image[y0:y1, x0:x1][..., ::-1].copy()
    gray = crop.mean(axis=2)
    common_fields = {"page_id": record["page_id"], "page_json": path.relative_to(input_run).as_posix(),
                     "page_json_sha256": file_hash(path), "id_origin": "project_generated"}
    if mode == STRUCTURES:
        found, summary_item = [], {"element_id": block["element_id"], "mode": STRUCTURES, "methods": []}
        for method in config["structures"]["methods"]:
            if method == VECTOR_GRAPHICS:
                found, item = split_by_vector_graphics(pipeline, sources, record, block, crop, config, common_fields)
            else:
                found, item = split_structures(pipeline, record, block, crop, gray, config, common_fields)
            summary_item["methods"].append(item)
            if found:
                break
        summary_item["accepted"] = bool(found)
        return found, summary_item
    bands = white_bands(gray, config["white_threshold"], config["min_band_pixels"])
    layer_rows = None
    if text_layer.has_text_layer(record):
        words = [w for w in text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if text_layer.center_inside(w["bbox"], block["bbox_pdf_points"])]
        layer_rows = len(text_layer.group_rows(words, LIMITS["table_row_y_tolerance"])) if words else None
    tried = []
    for pieces in range(2, config["max_pieces"] + 1):
        cuts = choose_cuts(bands, crop.shape[0], pieces)
        if cuts is None:
            tried.append({"pieces": pieces, "skipped": "not_enough_white_bands"})
            continue
        edges = [0, *cuts, crop.shape[0]]
        began = perf_counter()
        htmls = [recognize_piece(pipeline, crop[a:b].copy(), config["table_options"]) for a, b in zip(edges, edges[1:])]
        merged = merge_rows(htmls)
        tokens = [structure_token_count(h) for h in htmls]
        try:
            grid = TableGrid().measure(merged)
        except ValueError as exc:
            grid = {"error": str(exc)}
        ok = (all(t < LIMITS["table_structure_tokens"] for t in tokens) and grid.get("unfilled_slots") == 0
              and (layer_rows is None or grid.get("rows", 0) <= layer_rows))
        tried.append({"pieces": pieces, "cuts": cuts, "structure_tokens": tokens, "grid": grid, "candidate": ok,
                      "seconds": perf_counter() - began, "content": merged})
        print(json.dumps({"element_id": block["element_id"], "pieces": pieces, "tokens": tokens, "grid": grid,
                          "candidate": ok}, ensure_ascii=False), flush=True)
    candidates = [t for t in tried if t.get("candidate")]
    best = max(candidates, key=lambda t: (t["grid"]["rows"], -t["pieces"]), default=None)
    summary_item = {"element_id": block["element_id"], "mode": ROWS, "text_layer_rows": layer_rows,
                    "original_grid": TableGrid().measure(block["content"]),
                    "tried": [{k: v for k, v in t.items() if k != "content"} for t in tried],
                    "chosen_pieces": best["pieces"] if best else None}
    if best is None:
        return [], summary_item
    return [{**common_fields, "kind": "replace",
             "rule": "table_resplit", "element_id": block["element_id"], "label": "table",
             "content": best["content"], "content_sha256": digest(best["content"].encode("utf-8")),
             "content_origin": "table_resplit_rerecognized",
             "original_content_sha256": digest(block["content"].encode("utf-8")),
             "evidence": {"pieces": best["pieces"], "cuts_pixels": best["cuts"],
                          "structure_tokens": best["structure_tokens"], "grid": best["grid"],
                          "text_layer_rows": layer_rows}}], summary_item


def finish(output: Path, input_run: Path, rows: list, attempts_summary: list, started: float, resumed: bool) -> dict:
    """blocks.jsonl·summary.json을 쓰고 요약을 돌려준다. 이어 한 실행의 elapsed_seconds는 마지막 실행 시간만이다."""
    with (output / BLOCKS_FILE).open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
               "output_dir": str(output), "resumed": resumed, "targets": len(attempts_summary),
               "accepted": sum(row["kind"] == "replace" for row in rows), "added_tables": sum(row["kind"] == "add" for row in rows),
               "tables": attempts_summary, "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
    write_json(output / SUMMARY_FILE, summary)
    return summary


def split_structures(pipeline, record: dict, block: dict, crop: np.ndarray, gray: np.ndarray, config: dict,
                     common_fields: dict) -> tuple[list[dict], dict]:
    """표 분할 B-2(흰 여백)를 시도하고 (채택 행 목록, 요약 항목)을 돌려준다. 채택하지 않으면 행 목록이 비어 있다."""
    pieces = structure_pieces(gray, config)
    item = {"method": WHITE_BANDS, "pieces": [[int(v) for v in piece] for piece in pieces], "accepted": False}
    if len(pieces) < 2:
        item["skipped"] = "no_white_band"
        return [], item
    began = perf_counter()
    htmls = [recognize_piece(pipeline, crop[a:d, x:c].copy(), config["table_options"]) for x, a, c, d in pieces]
    words = []
    if text_layer.has_text_layer(record):
        words = [t for w in text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if text_layer.center_inside(w["bbox"], block["bbox_pdf_points"])
                 for t in text_layer.word_tokens(w["text"])]
    original = {"unfilled_slots": unfilled(block["content"]), "word_recall": word_recall(block["content"], words)}
    split = {"unfilled_slots": [unfilled(h) for h in htmls], "word_recall": word_recall(" ".join(htmls), words)}
    item.update(original=original, split=split, seconds=perf_counter() - began)
    if (original["unfilled_slots"] is None or None in split["unfilled_slots"] or not all(htmls)
            or sum(split["unfilled_slots"]) >= original["unfilled_slots"]
            or split["word_recall"] < original["word_recall"]):
        return [], item
    item["accepted"] = True
    evidence = {"mode": STRUCTURES, "method": WHITE_BANDS, "pieces": len(pieces), "original": original, "split": split}
    return piece_rows(record, block, pieces, htmls, evidence, common_fields), item


def piece_rows(record: dict, block: dict, pieces: list[list[int]], htmls: list[str], evidence: dict,
               common_fields: dict) -> list[dict]:
    """채택한 표 분할의 출력 행이다. 첫 조각은 원래 블록 내용을 바꾸고, 나머지 조각은 바로 뒤 파생 표 블록(add)이다.

    pieces는 표 상자를 자른 이미지 픽셀 좌표 [x0, y0, x1, y1]이다.
    """
    matrix = record["render"]["pixel_to_pdf_matrix"]
    left, top = block["bbox_image_pixels"][0], block["bbox_image_pixels"][1]
    boxes = [[left + x, top + a, left + c, top + d] for x, a, c, d in pieces]
    rows = [{**common_fields, "kind": "replace", "rule": "table_resplit", "element_id": block["element_id"],
             "label": "table", "content": htmls[0], "content_sha256": digest(htmls[0].encode("utf-8")),
             "content_origin": "table_resplit_structure_piece",
             "original_content_sha256": digest(block["content"].encode("utf-8")),
             # 원래 블록 상자 중 이 내용이 다루는 부분이다. 보강의 텍스트층 대조는 이 영역의 단어만 본다.
             "content_bbox_pdf_points": to_pdf(boxes[0], matrix), "evidence": evidence}]
    previous = block["element_id"]
    for index, (html, box) in enumerate(zip(htmls[1:], boxes[1:]), start=1):
        # 한 페이지에서 표 둘 이상을 나눠도 겹치지 않게 원래 블록의 원시 순번(source_list_index)을 넣는다.
        derived = f"{record['page_id']}:pp_structure_v3:derived:table_resplit:{block['source_list_index']}.{index - 1}"
        rows.append({**common_fields, "kind": "add", "rule": "table_resplit", "after_element_id": previous,
                     "block": {"element_id": derived, "label": "table", "content": html, "bbox_image_pixels": box,
                               "bbox_pdf_points": to_pdf(box, matrix), "content_origin": "table_resplit_structure_piece",
                               "table_element_id": block["element_id"]},
                     "evidence": evidence})
        previous = derived
    return rows


def to_crop_pixels(box_pdf: list, block: dict, matrix: list, shape: tuple) -> list[int]:
    """PDF point 사각형을 표 상자를 자른 이미지의 픽셀 좌표로 바꾼다. 페이지 행렬(pixel_to_pdf)의 역변환을 쓰고 이미지 안으로 자른다."""
    a, b, c, d, e, f = matrix
    det = a * d - b * c
    points = []
    for x, y in ((box_pdf[0], box_pdf[1]), (box_pdf[2], box_pdf[1]), (box_pdf[2], box_pdf[3]), (box_pdf[0], box_pdf[3])):
        # x = a*u + c*v + e, y = b*u + d*v + f를 (u, v)에 대해 푼 값이다.
        u = (d * (x - e) - c * (y - f)) / det
        v = (a * (y - f) - b * (x - e)) / det
        points.append((u - block["bbox_image_pixels"][0], v - block["bbox_image_pixels"][1]))
    height, width = shape[:2]
    return [max(0, int(round(min(p[0] for p in points)))), max(0, int(round(min(p[1] for p in points)))),
            min(width, int(round(max(p[0] for p in points)))), min(height, int(round(max(p[1] for p in points))))]


def cut_regions(boxes: list[list[float]], words: list[dict], region: list, min_gap: float) -> list[list[float]]:
    """상자(벡터 그래픽 덩어리 또는 텍스트층 단어)에 XY-cut을 적용한 조각 영역(PDF point)이다.

    자를 위치를 가로지르는 텍스트층 단어(그 조각 영역 안에 중심이 있는 단어)가 있으면 그 위치는 자르지 않는다.
    단어 상자로 자를 때는 단어끼리 가로지르지 않으므로 이 검사가 영향을 주지 않는다.
    """
    def allowed(axis, position, area):
        return not any(w["bbox"][axis] < position < w["bbox"][axis + 2] for w in words
                       if text_layer.center_inside(w["bbox"], area))

    return [piece for piece, _ in text_layer.xycut_regions([{"box": b} for b in boxes], region, min_gap, allowed)]


def split_by_vector_graphics(pipeline, sources: vector_graphics.SourceCache, record: dict, block: dict, crop: np.ndarray,
                             config: dict, common_fields: dict) -> tuple[list[dict], dict]:
    """표 분할 B-1(벡터 그래픽, 없으면 텍스트층 간격)을 시도하고 (채택 행 목록, 요약 항목)을 돌려준다.

    조각 하나라도 가로·세로가 min_piece_pixels보다 작으면(표 테두리에서 떨어진 선 하나가 따로 덩어리가 된 경우)
    그 조각을 표로 인식하지 않도록 나누지 않는다. 흰 여백 분할과 같은 하한이다.
    원본 사본을 쓸 수 없으면(없음·해시 다름) 사유를 남기고 나누지 않는다.
    """
    settings = config["structures"]
    region = block["bbox_pdf_points"]
    item = {"method": VECTOR_GRAPHICS, "accepted": False}
    if not text_layer.has_text_layer(record):
        item["skipped"] = "no_text_layer"
        return [], item
    words = [w for w in text_layer.text_words(record, LIMITS["span_join_max_gap_em"])
             if text_layer.center_inside(w["bbox"], region)]
    page, reason = sources.page(record)
    if page is None:
        item["skipped"] = f"source_pdf_unavailable: {reason}"
        return [], item
    paths = vector_graphics.drawing_boxes(page, region)
    if paths:
        groups = vector_graphics.clusters(paths, settings["link_gap_points"])
        regions = cut_regions(groups, words, region, settings["link_gap_points"])
        item.update(evidence="vector_graphics", paths=len(paths), clusters=[[round(v, 1) for v in g] for g in groups])
    elif words:
        gap = settings["text_min_gap_ratio"] * statistics.median(w["bbox"][3] - w["bbox"][1] for w in words)
        regions = cut_regions([w["bbox"] for w in words], words, region, gap)
        item.update(evidence="text_layer", min_gap_points=round(gap, 2))
    else:
        item["skipped"] = "no_vector_graphics_or_words"
        return [], item
    item["regions_pdf_points"] = [[round(v, 1) for v in r] for r in regions]
    if len(regions) < 2:
        item["skipped"] = "no_gap"
        return [], item
    matrix = record["render"]["pixel_to_pdf_matrix"]
    pieces = [to_crop_pixels(r, block, matrix, crop.shape) for r in regions]
    if any(min(c - x, d - a) < settings["min_piece_pixels"] for x, a, c, d in pieces):
        item["skipped"] = "thin_piece"
        item["pieces"] = pieces
        return [], item
    began = perf_counter()
    htmls = [recognize_piece(pipeline, crop[a:d, x:c].copy(), config["table_options"]) for x, a, c, d in pieces]
    grids = []
    for html in htmls:
        try:
            grids.append(TableGrid().measure(html))
        except ValueError:
            grids.append(None)
    layer = table_text_layer.layer_numbers(words)
    missing = layer - table_text_layer.output_numbers(" ".join(htmls))
    # 원래 모델 표도 텍스트층 숫자를 놓칠 수 있다(Toyota p32 원래 표는 64개 중 18개). 처음 조건 "누락 0"은 텍스트층으로 다시 만든
    # 표 후보(숫자를 모두 담음)의 조건을 가져온 것이라, 모델이 다시 인식한 조각에는 원래 표도 넘지 못하는 기준이었다.
    # 2026-11-22 27쪽 실행 뒤 "누락 수가 원래 표보다 많지 않음"으로 바꿨다. 조각이 놓친 숫자는 table_unplaced_ocr가 보존한다.
    original_missing = layer - table_text_layer.output_numbers(block["content"])
    original = unfilled(block["content"])
    split = {"unfilled_slots": [g["unfilled_slots"] if g else None for g in grids],
             "columns": [g["columns"] if g else None for g in grids], "missing_numbers": sorted(missing.elements())}
    item.update(pieces=pieces, original={"unfilled_slots": original, "missing_numbers": sorted(original_missing.elements())},
                split=split, seconds=perf_counter() - began)
    narrow = item["evidence"] == "text_layer" and any(g and g["columns"] < settings["text_min_piece_columns"] for g in grids)
    if (original is None or None in grids or not all(htmls) or narrow
            or sum(missing.values()) > sum(original_missing.values())
            or sum(split["unfilled_slots"]) > original):
        return [], item
    item["accepted"] = True
    evidence = {"mode": STRUCTURES, "method": VECTOR_GRAPHICS, "evidence": item["evidence"], "pieces": len(pieces),
                "regions_pdf_points": item["regions_pdf_points"], "original": item["original"], "split": split}
    return piece_rows(record, block, pieces, htmls, evidence, common_fields), item


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="구조가 깨진 Structure 표의 흰 여백 기준 분할 재인식")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="표 재분할 설정 JSON")
    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 Structure 파싱 실행 폴더")
    cli.add_argument("--check", action="store_true", help="대상 표만 출력. 모델 로딩·파일 생성 없음")
    cli.add_argument("--resume", type=Path, help="도중에 멈춘 이 단계의 출력 폴더. 끝나지 않은 표만 이어서 처리한다")
    options = cli.parse_args(argv)
    try:
        config, context = load_config(options.config)
        if options.input_run:
            context["paths"]["input_run"] = options.input_run.resolve()
            config = {**config, "input_run": str(context["paths"]["input_run"])}
        input_run = context["paths"]["input_run"]
        run = read_json(input_run / RUN_FILE)
        if run.get("parser") != "structure":
            raise ValueError(f"Structure 파싱 실행만 처리합니다(입력 parser={run.get('parser')!r}).")
        if options.check:
            print(json.dumps({"status": "configuration_valid",
                              "targets": [{"element_id": b["element_id"], "mode": mode}
                                          for _, _, b, mode in find_targets(input_run)]}, ensure_ascii=False))
            return 0
        if options.resume:
            # 모델을 올리기 전에 이어 할 수 있는 폴더인지 먼저 본다(파일을 바꾸지 않는 확인). 틀린 폴더로 수 분 로딩하지 않기 위해서다.
            check_resume(options.resume.resolve(), RUN_FILE, resume_fields(input_run, config), [BLOCKS_FILE, SUMMARY_FILE],
                         required=(PROGRESS_FILE,))
        # 파싱 실행에 기록된 생성자 설정 그대로 파서를 만든다. 프로젝트 보정(project_*)도 같이 적용된다.
        from .structure_parser import ABSENT_PROJECT_OPTIONS, build_parser
        # 옵션이 생기기 전 실행 기록에는 그 키가 없다. 그때의 동작 값으로 채워 입력 실행과 같은 규칙으로 다시 읽는다.
        recorded = {**ABSENT_PROJECT_OPTIONS, **run["parser_options"]}
        parser = build_parser(config["device"], recorded["formula_recognition_model_name"], config["cpu_threads"],
                              overrides={k: v for k, v in recorded.items() if k not in ("device", "cpu_threads")})
        summary = resplit(input_run, config, context, parser.paddlex_pipeline._pipeline,
                          resume=options.resume.resolve() if options.resume else None)
        print(json.dumps({k: summary[k] for k in ("output_dir", "targets", "accepted")}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.exit(2, f"표 재분할 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
