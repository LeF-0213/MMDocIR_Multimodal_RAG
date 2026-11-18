"""끝난 파싱 실행의 저장된 원시 결과로 파생 블록·대체 내용을 계산하는 후처리 단계다. 모델을 다시 돌리지 않는다.

전체 위치: PDF → 파싱(outputs/parsing_*) → 파생 보정〔현재〕(outputs/enrichment_*) → 청킹
입력: configs/enrichment.json(입력 실행·규칙별 설정), 입력 실행의 selection.json·페이지 JSON(parsing.raw·native·images).
출력: 새 폴더 outputs/enrichment_<파서>_<UTC 시각>/
  run.json      설정 내용·해시, 입력 실행 run.json 해시, 코드 해시
  blocks.jsonl  한 줄에 처리 하나. kind가 replace(블록 내용 대체), add(파생 블록 추가), annotate(참조 정보 추가)다.
  summary.json  규칙별 처리 수와 경과 시간

규칙(원인과 근거는 docs/parsing/log/2026-11-13_structure.md, 2026-11-13_vl.md)
- region_ocr(P-08·P-16, Structure): image·chart 블록 안의 원시 OCR 줄을 가로 간격 제한을 둔 규칙으로 다시 묶어 내용을 대체한다.
  라이브러리는 같은 높이의 줄을 가로 간격과 관계없이 한 줄로 이어 붙여 그림 속 다른 상자의 글이 섞였다(P-08).
  chart 블록은 차트→표 모델이 검증 없이 만든 표 대신 실제로 보이는 글자(OCR 줄)를 쓴다(P-16).
- dropped_layout(P-03, Structure): 레이아웃 검출은 했지만 겹침 제거 규칙이 지운 image·chart 상자 안의, 어느 블록에도 없는
  OCR 줄로 파생 블록을 만든다.
- table_unplaced_ocr(P-02·P-14, Structure): 표 영역 OCR 줄 중 표 HTML에 없는 글자를 표 바로 뒤 파생 블록으로 보존한다.
  표 구조는 고치지 못하지만 글자는 잃지 않는다.
- table_pdf_images(P-09, Structure·VL): 표 영역 안에 놓인 PDF 래스터 이미지(아이콘 등)의 참조를 표에 붙인다.
- uncovered_text_layer(P-03, 두 파서): 어느 블록에도 들지 않은 텍스트층 줄이 설정 수 이상인 페이지에서 그 줄을 묶어
  파생 블록으로 만든다. 텍스트층은 원문 글자이며, 파생 블록에는 출처를 표시한다.
원래 페이지 JSON은 읽기만 한다. 파생 값은 모두 id_origin=project_generated와 content_origin으로 출처를 남긴다.
"""

# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, json은 JSONL, re는 글자 정규화, Path는 경로,
# perf_counter는 경과 시간이다.
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from time import perf_counter

# 내부 모듈: common은 엄격한 JSON·배타적 저장·해시, pdf_source는 선정 목록 검증, result_store는 실행 폴더의 파일 규칙,
# text_layer는 텍스트층 단어·줄과 사각형 계산을 맡는다.
import common
from common.files import digest, file_hash, read_json, write_json
from .pdf_source import load_selection
from .result_store import SELECTION_FILE, document_id, document_path, page_stem
from . import text_layer

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "enrichment.json"
CONFIG_SCHEMA = "project.enrichment.v1"
CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "rules", "regroup", "dropped_layout",
                           "uncovered_text_layer"})
RULES = ("region_ocr", "dropped_layout", "table_unplaced_ocr", "table_pdf_images", "uncovered_text_layer")
REGROUP_FIELDS = frozenset({"line_overlap_ratio", "same_line_gap_ratio", "paragraph_gap_ratio"})
DROPPED_FIELDS = frozenset({"labels", "min_score", "match_iou"})
UNCOVERED_FIELDS = frozenset({"min_lines"})
# 원시 OCR 줄을 쓰는 규칙은 PP-StructureV3 결과에만 있다. VL은 생성 글자만 남아 OCR 줄이 없다.
STRUCTURE_SOURCE = "pp_structure_v3"
OCR_RULES = frozenset({"region_ocr", "dropped_layout", "table_unplaced_ocr"})
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, BLOCKS_FILE, SUMMARY_FILE = "run.json", "blocks.jsonl", "summary.json"


def load_config(path: Path) -> tuple[dict, dict]:
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"파생 보정 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    if not isinstance(config["rules"], list) or not set(config["rules"]) <= set(RULES):
        raise ValueError(f"rules는 {RULES} 중에서 고른 목록이어야 합니다.")
    for key, fields in (("regroup", REGROUP_FIELDS), ("dropped_layout", DROPPED_FIELDS),
                        ("uncovered_text_layer", UNCOVERED_FIELDS)):
        if not isinstance(config[key], dict) or set(config[key]) != fields:
            raise ValueError(f"{key} 필드를 확인하세요: {sorted(fields)}")
    base = path.parent
    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def to_pdf(box: list, matrix: list) -> list:
    """이미지 픽셀 사각형을 페이지의 pixel_to_pdf 행렬로 PDF point 사각형으로 바꾼다(네 꼭짓점의 외접 사각형)."""
    a, b, c, d, e, f = matrix
    points = [(a * x + c * y + e, b * x + d * y + f) for x, y in ((box[0], box[1]), (box[2], box[1]),
                                                                  (box[2], box[3]), (box[0], box[3]))]
    return [min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)]


def iou(a, b) -> float:
    inter = text_layer.intersection(a, b)
    union = text_layer.area(a) + text_layer.area(b) - inter
    return inter / union if union else 0.0


def ocr_lines(raw: dict) -> list[dict]:
    """원시 결과의 페이지 OCR 줄이다. 좌표는 렌더링 이미지 픽셀. 반환: [{"text", "box"}]."""
    ocr = raw.get("overall_ocr_res") or {}
    return [{"text": text, "box": list(map(float, box))}
            for text, box in zip(ocr.get("rec_texts", []), ocr.get("rec_boxes", [])) if text.strip()]


def regroup(lines: list[dict], settings: dict) -> list[dict]:
    """OCR 줄을 같은 줄 → 문단 순서로 다시 묶는다. 반환: [{"text", "box"}] 위→아래, 왼쪽→오른쪽 순서.

    같은 줄: 세로 겹침이 낮은 쪽 높이의 line_overlap_ratio 이상이고 가로 간격이 줄 높이의 same_line_gap_ratio배 이하.
    라이브러리 규칙(layout_objects.py group_boxes_into_lines)에서 가로 간격 조건만 더한 것이다.
    문단: 세로 간격이 줄 높이의 paragraph_gap_ratio배 이하이고 가로 투영이 겹치는 줄을 잇는다.
    """
    def height(box):
        return max(box[3] - box[1], 1.0)

    rows: list[dict] = []
    for line in sorted(lines, key=lambda item: (item["box"][1], item["box"][0])):
        box = line["box"]
        target = None
        for row in rows:
            rb = row["box"]
            overlap = min(rb[3], box[3]) - max(rb[1], box[1])
            gap = max(box[0] - rb[2], rb[0] - box[2])
            if (overlap >= settings["line_overlap_ratio"] * min(height(rb), height(box))
                    and gap <= settings["same_line_gap_ratio"] * min(height(rb), height(box))):
                target = row
                break
        if target is None:
            rows.append({"parts": [line], "box": list(box)})
        else:
            target["parts"].append(line)
            target["box"] = [min(target["box"][0], box[0]), min(target["box"][1], box[1]),
                             max(target["box"][2], box[2]), max(target["box"][3], box[3])]
    for row in rows:
        row["text"] = " ".join(p["text"].strip() for p in sorted(row["parts"], key=lambda p: p["box"][0]))

    groups: list[dict] = []
    for row in sorted(rows, key=lambda r: (r["box"][1], r["box"][0])):
        box = row["box"]
        target = None
        for group in groups:
            gb = group["box"]
            vertical = box[1] - group["last"][3]
            horizontal = min(gb[2], box[2]) - max(gb[0], box[0])
            if 0 <= vertical + height(box) and vertical <= settings["paragraph_gap_ratio"] * height(box) and horizontal > 0:
                target = group
                break
        if target is None:
            groups.append({"rows": [row], "box": list(box), "last": box})
        else:
            target["rows"].append(row)
            target["last"] = box
            target["box"] = [min(target["box"][0], box[0]), min(target["box"][1], box[1]),
                             max(target["box"][2], box[2]), max(target["box"][3], box[3])]
    return [{"text": " ".join(r["text"] for r in g["rows"]), "box": g["box"]}
            for g in sorted(groups, key=lambda g: (g["box"][1], g["box"][0]))]


def placed(text: str, table_tokens: list[str]) -> bool:
    """OCR 줄의 단어들이 표 HTML 단어 흐름 안에 순서대로 붙어 나오는지 본다.

    단어 단위로 비교해 Age가 Manager 안에서 찾히는 식의 부분 문자열 일치를 막는다. 칸 경계를 넘어 이어진 줄도
    단어 흐름에서는 붙어 있으므로 찾는다.
    """
    words = text_layer.word_tokens(text)
    if not words:
        return True
    size = len(words)
    return any(table_tokens[i:i + size] == words for i in range(len(table_tokens) - size + 1))


def insert_position(blocks: list[dict], box_pdf: list) -> dict:
    """파생 블록을 넣을 위치다. 같은 열(가로 겹침)에서 위쪽이 파생 블록보다 아래인 첫 블록 앞, 없으면 페이지 끝이다."""
    for block in blocks:
        other = block.get("bbox_pdf_points")
        if not other:
            continue
        overlap = min(other[2], box_pdf[2]) - max(other[0], box_pdf[0])
        if overlap > 0 and other[1] >= box_pdf[1]:
            return {"before_element_id": block["element_id"]}
    return {"before_element_id": None}


def page_rows(record: dict, page_json: str, page_hash: str, config: dict) -> list[dict]:
    """페이지 하나의 처리 목록이다. 모든 행에 페이지 JSON 경로·해시를 붙여 청킹이 같은 입력인지 확인하게 한다."""
    parsing = record.get("parsing") or {}
    blocks = parsing.get("blocks") or []
    raw = (parsing.get("raw") or {}).get("res") or {}
    matrix = record["render"]["pixel_to_pdf_matrix"]
    rules = set(config["rules"])
    structure = parsing.get("source") == STRUCTURE_SOURCE
    common_fields = {"page_id": record["page_id"], "page_json": page_json, "page_json_sha256": page_hash,
                     "id_origin": "project_generated"}
    rows = []
    added = 0

    def derived_id(rule):
        nonlocal added
        added += 1
        return f"{record['page_id']}:{parsing.get('source')}:derived:{rule}:{added - 1}"

    lines = ocr_lines(raw) if structure else []
    block_boxes = [b["bbox_image_pixels"] for b in blocks if b.get("bbox_image_pixels")]

    if structure and "region_ocr" in rules:
        for block in blocks:
            if block["label"] not in ("image", "chart") or not block.get("bbox_image_pixels"):
                continue
            inside = [l for l in lines if text_layer.center_inside(l["box"], block["bbox_image_pixels"])]
            if not inside:
                continue
            groups = regroup(inside, config["regroup"])
            content = "\n".join(g["text"] for g in groups)
            origin = "region_ocr_regrouped"
            rows.append({**common_fields, "kind": "replace", "rule": "region_ocr", "element_id": block["element_id"],
                         "label": block["label"], "content": content, "content_sha256": digest(content.encode("utf-8")),
                         "content_origin": origin, "original_content_sha256": digest(block["content"].encode("utf-8")),
                         "evidence": {"ocr_lines": len(inside), "groups": len(groups),
                                      # chart의 원래 내용은 차트→표 모델이 만든 표다. 지우지 않고 출처만 남긴다.
                                      "replaced_origin": "chart_to_table_model_generated" if block["label"] == "chart"
                                      else "library_line_grouping"}})

    if structure and "dropped_layout" in rules:
        settings = config["dropped_layout"]
        kept = [b["bbox_image_pixels"] for b in blocks if b.get("bbox_image_pixels")]
        for box in (raw.get("layout_det_res") or {}).get("boxes", []):
            if box["label"] not in settings["labels"] or box["score"] < settings["min_score"]:
                continue
            coordinate = list(map(float, box["coordinate"]))
            if any(iou(coordinate, k) >= settings["match_iou"] for k in kept):
                continue
            orphan = [l for l in lines if text_layer.center_inside(l["box"], coordinate)
                      and not any(text_layer.center_inside(l["box"], k) for k in kept)]
            if not orphan:
                continue
            groups = regroup(orphan, config["regroup"])
            box_pdf = to_pdf(coordinate, matrix)
            rows.append({**common_fields, "kind": "add", "rule": "dropped_layout", **insert_position(blocks, box_pdf),
                         "block": {"element_id": derived_id("dropped_layout"), "label": box["label"],
                                   "content": "\n".join(g["text"] for g in groups), "bbox_image_pixels": coordinate,
                                   "bbox_pdf_points": box_pdf, "content_origin": "dropped_layout_region_ocr"},
                         "evidence": {"layout_score": box["score"], "ocr_lines": len(orphan)}})
            block_boxes.append(coordinate)

    if structure and "table_unplaced_ocr" in rules:
        tables = [b for b in blocks if b["label"] == "table"]
        for result in raw.get("table_res_list", []):
            block = next((b for b in tables if b["content"] == result.get("pred_html")), None)
            prediction = result.get("table_ocr_pred") or {}
            if block is None:
                continue
            table_tokens = text_layer.word_tokens(re.sub(r"<[^>]*>", " ", block["content"]))
            missing = [{"text": t, "box": list(map(float, b))}
                       for t, b in zip(prediction.get("rec_texts", []), prediction.get("rec_boxes", []))
                       if t.strip() and not placed(t, table_tokens)]
            if not missing:
                continue
            rows.append({**common_fields, "kind": "add", "rule": "table_unplaced_ocr",
                         "after_element_id": block["element_id"],
                         "block": {"element_id": derived_id("table_unplaced_ocr"), "label": "text",
                                   "content": "\n".join(m["text"] for m in sorted(missing, key=lambda m: (m["box"][1], m["box"][0]))),
                                   "bbox_image_pixels": block.get("bbox_image_pixels"),
                                   "bbox_pdf_points": block.get("bbox_pdf_points"),
                                   "content_origin": "table_unplaced_ocr", "table_element_id": block["element_id"]},
                         "evidence": {"table_ocr_items": len(prediction.get("rec_texts", [])), "unplaced": len(missing)}})

    if "table_pdf_images" in rules:
        items = (record.get("images") or {}).get("items") or []
        for block in blocks:
            if block["label"] != "table" or not block.get("bbox_pdf_points"):
                continue
            inside = [{"xref": item.get("xref"), "bbox": item["bbox"], "width": item.get("width"), "height": item.get("height")}
                      for item in items if text_layer.center_inside(item["bbox"], block["bbox_pdf_points"])]
            if inside:
                rows.append({**common_fields, "kind": "annotate", "rule": "table_pdf_images",
                             "element_id": block["element_id"], "label": "table", "pdf_images": inside})

    if "uncovered_text_layer" in rules and text_layer.has_text_layer(record):
        regions = [b["bbox_pdf_points"] for b in blocks if b.get("bbox_pdf_points")]
        regions += [r["block"]["bbox_pdf_points"] for r in rows if r["kind"] == "add" and r["rule"] == "dropped_layout"]
        uncovered = [line for line in text_layer.text_lines(record)
                     if not any(text_layer.center_inside(line["bbox"], region) for region in regions)]
        if len(uncovered) >= config["uncovered_text_layer"]["min_lines"]:
            # 텍스트층 줄은 PDF point라 같은 묶기 규칙을 쓰려고 box 키로 넘긴다. 글자 높이 기준이라 단위와 무관하다.
            groups = regroup([{"text": l["text"], "box": l["bbox"]} for l in uncovered], config["regroup"])
            for group in groups:
                rows.append({**common_fields, "kind": "add", "rule": "uncovered_text_layer",
                             **insert_position(blocks, group["box"]),
                             "block": {"element_id": derived_id("uncovered_text_layer"), "label": "text",
                                       "content": group["text"], "bbox_image_pixels": None,
                                       "bbox_pdf_points": group["box"], "content_origin": "pdf_text_layer_uncovered"},
                             "evidence": {"page_uncovered_lines": len(uncovered)}})
    return rows


def code_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__), Path(__file__).parent / "text_layer.py", Path(__file__).parent / "pdf_source.py"]
    files += sorted(Path(common.__file__).parent.glob("*.py"))
    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}


def enrich(input_run: Path, config: dict, context: dict) -> dict:
    started = perf_counter()
    parser = read_json(input_run / RUN_FILE)["parser"]
    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
    output = context["paths"]["output_root"] / f"enrichment_{parser}_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / RUN_FILE, {
        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
        "input_run": str(input_run), "input_parser": parser, "input_run_json_sha256": file_hash(input_run / RUN_FILE),
        "code_sha256": code_hashes()})
    selection = load_selection(input_run / SELECTION_FILE)
    rows, missing = [], []
    for item in selection["documents"]:
        doc_id = document_id(item["document_name"])
        for number in sorted(item["page_numbers"]):
            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
            if not path.is_file():
                missing.append({"document_name": item["document_name"], "page_number": number})
                continue
            rows += page_rows(read_json(path), path.relative_to(input_run).as_posix(), file_hash(path), config)
    with (output / BLOCKS_FILE).open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    counts = {}
    for row in rows:
        counts.setdefault(row["rule"], {}).setdefault(row["kind"], 0)
        counts[row["rule"]][row["kind"]] += 1
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
               "input_parser": parser, "output_dir": str(output), "rows": len(rows), "by_rule": counts,
               "missing_pages": missing, "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
    write_json(output / SUMMARY_FILE, summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="저장된 원시 결과로 파생 블록·대체 내용 계산")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="파생 보정 설정 JSON")
    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 파싱 실행 폴더")
    options = cli.parse_args(argv)
    try:
        config, context = load_config(options.config)
        if options.input_run:
            context["paths"]["input_run"] = options.input_run.resolve()
            config = {**config, "input_run": str(context["paths"]["input_run"])}
        summary = enrich(context["paths"]["input_run"], config, context)
        print(json.dumps({k: summary[k] for k in ("output_dir", "rows", "by_rule")}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.exit(2, f"파생 보정 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
