"""Structure 실행에서 표 구조 토큰 상한에 닿은 표만 가로로 나눠 다시 인식하고 행을 이어 붙이는 후처리 단계다(P-12).

전체 위치: PDF → 파싱(outputs/parsing_structure_*) → 표 재분할〔현재〕(outputs/table_resplit_structure_*) → 청킹
입력: configs/table_resplit.json(입력 실행·분할 수·흰 띠 기준·표 인식 옵션), 입력 실행의 run.json(파서 설정)·
      페이지 JSON·페이지 PNG.
출력: 새 폴더 outputs/table_resplit_structure_<UTC 시각>/
  run.json      설정 내용·해시, 입력 실행 run.json 해시, 코드 해시
  blocks.jsonl  대상 표마다 한 줄. 파생 보정(enrich.py)과 같은 replace 형식이라 청킹이 enrichment_runs로 읽는다.
  summary.json  대상·채택 수와 분할별 결과

왜 필요한가(docs/parsing/log/2026-11-13_structure.md 5.2절)
- 표 구조 모델(SLANet_plus·SLANeXt_wired)은 구조 토큰을 501개까지만 낸다. 상한은 내보낸 모델 그래프에 고정돼 바꿀 수 없다.
- 상한에 닿은 RAG p6 표는 63행에서 잘렸고 남은 글자가 마지막 칸에 몰렸다. 표를 3조각으로 나눠 다시 인식하자 72행이 됐다.

처리
1. 규칙 검사(quality_checks)가 table_structure_limit 신호를 낸 표만 대상이다.
2. 저장된 페이지 PNG에서 표 영역을 자르고, 표 너비 전체가 흰색인 가로 띠를 분할 후보로 찾는다.
3. 조각 수 2..max_pieces마다 높이를 고르게 나누는 띠에서 자르고, 파싱 때와 같은 Structure 파서의 OCR·표 인식
   하위 파이프라인으로 조각마다 인식한다. 조각의 행을 순서대로 이어 하나의 표로 만든다.
4. 채택 후보: 모든 조각의 구조 토큰이 상한 미만이고, 이은 표의 빈 자리(unfilled_slots)가 0이며, 행 수가 텍스트층 줄 수를
   넘지 않는다(텍스트층이 있을 때). 후보 중 행이 가장 많은 분할을 고르고, 같으면 조각이 적은 쪽을 고른다.
   행이 많을수록 여러 행이 한 칸에 몰리지 않았다는 뜻이고, 텍스트층 줄 수는 행을 잘못 쪼갠 경우를 막는 상한이다.
원래 페이지 JSON은 읽기만 한다. 실행 부작용: Structure 모델 로딩과 조각당 수십 초의 CPU 추론.
"""

# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, json은 JSONL, re는 표 행 추출, Path는 경로, perf_counter는 시간이다.
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from time import perf_counter

# 외부 라이브러리: numpy는 흰 띠 계산과 모델 입력 배열, PIL(Pillow)은 저장된 페이지 PNG 읽기다.
import numpy as np
from PIL import Image

# 내부 모듈: common은 JSON·해시, pdf_source·result_store는 선정 목록과 실행 폴더 규칙, quality_checks는 대상 신호·표 격자·구조 토큰,
# text_layer는 텍스트층 줄 수, structure_parser는 파싱 때와 같은 설정으로 Structure 파서를 만든다.
import common
from common.files import digest, file_hash, read_json, write_json
from .pdf_source import load_selection
from .result_store import SELECTION_FILE, document_id, document_path, page_stem
from .quality_checks import LIMITS, TableGrid, inspect_page, structure_token_count
from . import text_layer

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "table_resplit.json"
CONFIG_SCHEMA = "project.table_resplit.v1"
CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "device", "cpu_threads", "max_pieces",
                           "white_threshold", "min_band_pixels", "table_options"})
SUPPORTED_SOURCE = "pp_structure_v3"
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, BLOCKS_FILE, SUMMARY_FILE = "run.json", "blocks.jsonl", "summary.json"
ROW = re.compile(r"<tr\b.*?</tr>", re.IGNORECASE | re.DOTALL)


def load_config(path: Path) -> tuple[dict, dict]:
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"표 재분할 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    for key in ("cpu_threads", "max_pieces", "min_band_pixels"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
    if config["max_pieces"] < 2:
        raise ValueError("max_pieces는 2 이상이어야 합니다.")
    base = path.parent
    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def white_bands(gray: np.ndarray, threshold: int, min_height: int) -> list[int]:
    """표 너비 전체가 threshold 이상(흰색)인 가로 띠의 가운데 행 번호다. 위·아래 끝에 붙은 띠는 뺀다."""
    white = (gray >= threshold).all(axis=1)
    centers, start = [], None
    for y, is_white in enumerate(list(white) + [False]):
        if is_white and start is None:
            start = y
        elif not is_white and start is not None:
            if y - start >= min_height and start > 0 and y < len(white):
                centers.append((start + y - 1) // 2)
            start = None
    return centers


def choose_cuts(bands: list[int], height: int, pieces: int) -> list[int] | None:
    """높이를 pieces 등분하는 위치에 가장 가까운 흰 띠를 고른다. 서로 다른 띠가 모자라면 None이다."""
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


def find_targets(input_run: Path) -> list[tuple[Path, dict, dict]]:
    """table_structure_limit 신호가 난 Structure 표 블록이다. 반환: [(페이지 경로, 페이지 기록, 블록)]."""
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
            limited = {f["element_id"] for f in inspect_page(record)["findings"] if f["rule"] == "table_structure_limit"}
            targets += [(path, record, b) for b in record["parsing"]["blocks"] if b["element_id"] in limited]
    return targets


def resplit(input_run: Path, config: dict, context: dict, pipeline) -> dict:
    started = perf_counter()
    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
    output = context["paths"]["output_root"] / f"table_resplit_structure_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]
    code = [Path(__file__), Path(__file__).parent / "quality_checks.py", Path(__file__).parent / "text_layer.py",
            Path(__file__).parent / "structure_parser.py"] + sorted(Path(common.__file__).parent.glob("*.py"))
    write_json(output / RUN_FILE, {
        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
        "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE),
        "code_sha256": {p.relative_to(root).as_posix(): file_hash(p) for p in code}})
    rows, attempts_summary = [], []
    for path, record, block in find_targets(input_run):
        image = np.array(Image.open(input_run / record["page_image"]["path"]).convert("RGB"))
        x0, y0, x1, y1 = (int(round(v)) for v in block["bbox_image_pixels"])
        # 파싱 단계는 BGR 배열을 넘긴다(pdf_parser.prepare_page). 같은 입력을 만들려고 채널을 뒤집는다.
        crop = image[y0:y1, x0:x1][..., ::-1].copy()
        gray = crop.mean(axis=2)
        bands = white_bands(gray, config["white_threshold"], config["min_band_pixels"])
        layer_rows = None
        if text_layer.has_text_layer(record):
            words = [w for w in text_layer.text_words(record) if text_layer.center_inside(w["bbox"], block["bbox_pdf_points"])]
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
        attempts_summary.append({"element_id": block["element_id"], "text_layer_rows": layer_rows,
                                 "original_grid": TableGrid().measure(block["content"]),
                                 "tried": [{k: v for k, v in t.items() if k != "content"} for t in tried],
                                 "chosen_pieces": best["pieces"] if best else None})
        if best is None:
            continue
        rows.append({"page_id": record["page_id"], "page_json": path.relative_to(input_run).as_posix(),
                     "page_json_sha256": file_hash(path), "id_origin": "project_generated", "kind": "replace",
                     "rule": "table_resplit", "element_id": block["element_id"], "label": "table",
                     "content": best["content"], "content_sha256": digest(best["content"].encode("utf-8")),
                     "content_origin": "table_resplit_rerecognized",
                     "original_content_sha256": digest(block["content"].encode("utf-8")),
                     "evidence": {"pieces": best["pieces"], "cuts_pixels": best["cuts"],
                                  "structure_tokens": best["structure_tokens"], "grid": best["grid"],
                                  "text_layer_rows": layer_rows}})
    with (output / BLOCKS_FILE).open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
               "output_dir": str(output), "targets": len(attempts_summary), "accepted": len(rows),
               "tables": attempts_summary, "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
    write_json(output / SUMMARY_FILE, summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="구조 토큰 상한에 닿은 Structure 표의 분할 재인식")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="표 재분할 설정 JSON")
    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 Structure 파싱 실행 폴더")
    cli.add_argument("--check", action="store_true", help="대상 표만 출력. 모델 로딩·파일 생성 없음")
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
                              "targets": [b["element_id"] for _, _, b in find_targets(input_run)]}, ensure_ascii=False))
            return 0
        # 파싱 실행에 기록된 생성자 설정 그대로 파서를 만든다. 프로젝트 보정(project_*)도 같이 적용된다.
        from .structure_parser import build_parser
        recorded = run["parser_options"]
        parser = build_parser(config["device"], recorded["formula_recognition_model_name"], config["cpu_threads"],
                              overrides={k: v for k, v in recorded.items() if k not in ("device", "cpu_threads")})
        summary = resplit(input_run, config, context, parser.paddlex_pipeline._pipeline)
        print(json.dumps({k: summary[k] for k in ("output_dir", "targets", "accepted")}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.exit(2, f"표 재분할 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
