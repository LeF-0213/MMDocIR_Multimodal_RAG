"""끝난 파싱 실행의 저장된 원시 결과로 파생 블록·대체 내용을 계산하는 후처리 단계다. 모델을 다시 돌리지 않는다.

전체 위치: PDF → 파싱(outputs/parsing_*) → 보강〔현재〕(outputs/enrichment_*) → 청킹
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
- table_text_layer(P-10·P-11·P-13·P-14·P-09, 두 파서): 표를 텍스트층으로 다시 만든 표와 대조한다(table_text_layer.py).
  열 수·빠진 숫자·행 정렬 중 하나가 틀리고 텍스트층으로 다시 만든 표가 clean_grid 검사를 통과하면 표를 그 표로 바꾼다. 아니면 칸 단위로만 고친다.
  기호 칸(칸 상자 안 텍스트층 한 글자), 빈 머리글 칸(모델 표에 없는 텍스트층 머리글), 빈 아이콘 칸(PDF 이미지)이다.
- visual_text_layer_lines(P-06, 두 파서): 그림 블록 출력에 없는 텍스트층 줄이 있으면, 그 줄이 든 문단을 그림 바로 뒤
  파생 블록으로 넣는다. 원래 그림 내용은 바꾸지 않는다.
- text_layer_text(P-23, 두 파서): 평문 블록의 텍스트층 단어 재현율이 기준 미만이면(OCR이 작은 글씨를 깨뜨림) 블록 내용을
  블록 안 텍스트층 줄을 다시 묶은 글로 바꾼다. 대상 선정은 규칙 검사의 text_block_text_layer_recall 신호와 같은 함수다.
줄 묶음 순서(P-03): regroup은 다시 묶은 문단을 XY-cut 순서로 놓는다. 나란히 놓인 도식의 글이 위→아래 순서로 섞이지 않게 한다.
앞 단계 결과(base_runs): 재인식·표 재분할이 바꾼 블록은 바뀐 내용을 기준으로 규칙을 계산하고, 행에 그 기준을 남긴다.
청킹은 original_content_sha256이 앞 단계 내용의 해시와 같을 때만 이어서 적용한다.
원래 페이지 JSON은 읽기만 한다. 파생 값은 모두 id_origin=project_generated와 content_origin으로 출처를 남긴다.
"""

# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, html은 표 칸 글자 이스케이프·복원, json은 JSONL,
# re는 글자 정규화, statistics는 줄 높이 중앙값, Path는 경로, perf_counter는 경과 시간이다.
import argparse
from datetime import datetime, timezone
from html import escape, unescape
import json
from pathlib import Path
import re
import statistics
from time import perf_counter

# 내부 모듈: common은 엄격한 JSON·배타적 저장·해시, pdf_source는 선정 목록 검증, result_store는 실행 폴더의 파일 규칙,
# text_layer는 텍스트층 단어·줄과 사각형 계산을 맡는다. quality_checks는 표 열 수(TableGrid)·기준값(LIMITS)·
# 그림 속 빠진 줄(missing_visual_lines)과 읽을 수 있는 크기의 그림 속 줄(visual_lines)을 규칙 검사와 같은 함수로 계산하고, table_text_layer는 표 격자 대조를 맡는다.
import common
from common.files import digest, file_hash, read_json, write_json
from .pdf_source import load_selection
from .quality_checks import (LIMITS, LIMITS_RECORD, TEXT_BLOCK_LABELS, TableGrid, missing_visual_lines, text_block_recall,
                             visual_lines)
from .result_store import SELECTION_FILE, document_id, document_path, page_stem
from . import table_text_layer, text_layer

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "enrichment.json"
CONFIG_SCHEMA = "project.enrichment.v2"
CONFIG_FIELDS = frozenset({"schema_version", "input_run", "base_runs", "output_root", "rules", "regroup", "dropped_layout",
                           "uncovered_text_layer", "table_text_layer"})
RULES = ("region_ocr", "dropped_layout", "table_text_layer", "table_unplaced_ocr", "table_pdf_images",
         "uncovered_text_layer", "visual_text_layer_lines", "text_layer_text")
REGROUP_FIELDS = frozenset({"line_overlap_ratio", "same_line_gap_ratio", "paragraph_gap_ratio", "xycut_gap_ratio"})
DROPPED_FIELDS = frozenset({"labels", "min_score", "match_iou"})
UNCOVERED_FIELDS = frozenset({"min_lines"})
# 텍스트층 줄·칸 묶음 기준(table_row_y_tolerance·table_cell_gap)은 규칙 검사의 표 열 수·행 정렬 신호와 같은 값이어야 해서
# 여기 두지 않고 기준값 설정(configs/quality_checks.json)에서 읽는다.
TABLE_TEXT_LAYER_FIELDS = frozenset({"cell_image_min_coverage"})
# 그림 라벨이다. visual_text_layer_lines는 규칙 검사의 그림 단어 재현율과 같은 라벨을 본다.
VISUAL_LABELS = frozenset({"image", "chart"})
# 표 안 아이콘 칸에 넣는 그림 표시다. 청킹(chunking/tables.py)은 <img>를 [image] 표시로 바꾼다.
CELL_IMAGE_TAG = '<img alt="pdf_image_xref_{xref}" />'
# 앞 단계 실행의 결과 형식이다. 재인식(rerecognize.py)은 status, 표 재분할(table_resplit.py)은 kind를 쓴다.
REREC_ACCEPTED = "accepted"
# 원시 OCR 줄을 쓰는 규칙은 PP-StructureV3 결과에만 있다. VL은 생성 글자만 남아 OCR 줄이 없다.
STRUCTURE_SOURCE = "pp_structure_v3"
OCR_RULES = frozenset({"region_ocr", "dropped_layout", "table_unplaced_ocr"})
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, BLOCKS_FILE, SUMMARY_FILE = "run.json", "blocks.jsonl", "summary.json"


def load_config(path: Path) -> tuple[dict, dict]:
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"보강 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    if not isinstance(config["rules"], list) or not set(config["rules"]) <= set(RULES):
        raise ValueError(f"rules는 {RULES} 중에서 고른 목록이어야 합니다.")
    for key, fields in (("regroup", REGROUP_FIELDS), ("dropped_layout", DROPPED_FIELDS),
                        ("uncovered_text_layer", UNCOVERED_FIELDS), ("table_text_layer", TABLE_TEXT_LAYER_FIELDS)):
        if not isinstance(config[key], dict) or set(config[key]) != fields:
            raise ValueError(f"{key} 필드를 확인하세요: {sorted(fields)}")
    if not isinstance(config["base_runs"], list) or not all(isinstance(item, str) for item in config["base_runs"]):
        raise ValueError("base_runs는 실행 폴더 경로 문자열 목록이어야 합니다.")
    base = path.parent
    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve(),
             "base_runs": [(base / item).resolve() for item in config["base_runs"]]}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def load_base(input_run: Path, folders: list[Path]) -> tuple[dict, list]:
    """앞 단계(재인식·표 재분할)가 바꾼 블록 내용이다. 입력 실행 run.json 해시가 같은 실행만 쓴다.

    반환: ({element_id: {"content", "content_sha256", "stage", "run", "bbox_pdf_points", "extra"}}, 쓴 실행 기록 목록).
    bbox_pdf_points는 내용이 다루는 영역이다. 표 재분할의 표 분할은 원래 상자 중 첫 조각만 바꾸므로 그 조각 영역이고,
    나머지 조각 표의 내용은 extra에 둔다(표에 못 들어간 글자를 셀 때 다른 조각에 들어간 글자를 빼기 위해서다).
    같은 블록을 두 실행이 바꾸면 어느 쪽이 기준인지 정할 수 없어 멈춘다.
    """
    run_hash = file_hash(input_run / RUN_FILE)
    contents, used, pieces = {}, [], {}
    for folder in folders:
        record = read_json(folder / RUN_FILE)
        if record.get("input_run_json_sha256") != run_hash:
            continue
        stage = "rerecognition" if folder.name.startswith("rerecognition_") else "table_resplit"
        used.append({"path": str(folder), "stage": stage, "run_json_sha256": file_hash(folder / RUN_FILE),
                     "blocks_jsonl_sha256": file_hash(folder / BLOCKS_FILE)})
        for line in (folder / BLOCKS_FILE).read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if stage == "table_resplit" and row.get("kind") == "add":
                pieces.setdefault(row["block"]["table_element_id"], []).append(row["block"]["content"])
                continue
            accepted = row.get("status") == REREC_ACCEPTED if stage == "rerecognition" else row.get("kind") == "replace"
            if not accepted:
                continue
            if row["element_id"] in contents:
                raise ValueError(f"앞 단계 결과 둘이 같은 블록을 바꿉니다: {row['element_id']}")
            contents[row["element_id"]] = {"content": row["content"], "content_sha256": row["content_sha256"],
                                           "stage": stage, "run": folder.name,
                                           "bbox_pdf_points": row.get("content_bbox_pdf_points"), "extra": []}
    for element_id, extra in pieces.items():
        if element_id in contents:
            contents[element_id]["extra"] = extra
    return contents, used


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
    paragraphs = [{"text": " ".join(r["text"] for r in g["rows"]), "box": g["box"]} for g in groups]
    gap = settings["xycut_gap_ratio"] * statistics.median(height(line["box"]) for line in lines) if lines else 0.0
    return xycut(paragraphs, gap)


def xycut(items: list[dict], min_gap: float) -> list[dict]:
    """문단 상자를 XY-cut 순서로 놓는다(P-03).

    가로 투영에 min_gap 이상의 빈 틈이 있으면 그 틈에서 열로 나눠 왼쪽 열부터, 없으면 세로 투영의 틈에서 행으로 나눠
    위쪽부터 놓고, 나뉜 조각 안에서 되풀이한다. 틈이 없는 묶음은 위→아래, 왼쪽→오른쪽이다.
    나란히 놓인 두 도식의 글이 높이 순서로 번갈아 나오지 않게 한다.
    """
    if len(items) <= 1:
        return list(items)
    for low, high in ((0, 2), (1, 3)):
        ordered = sorted(items, key=lambda item: item["box"][low])
        parts, current, end = [], [ordered[0]], ordered[0]["box"][high]
        for item in ordered[1:]:
            if item["box"][low] - end >= min_gap:
                parts.append(current)
                current = []
            current.append(item)
            end = max(end, item["box"][high])
        parts.append(current)
        if len(parts) > 1:
            return [item for part in parts for item in xycut(part, min_gap)]
    return sorted(items, key=lambda item: (item["box"][1], item["box"][0]))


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


def read_into_table(box_pdf: list, words: list[dict], content: str) -> bool:
    """OCR 항목 자리의 텍스트층 글자가 이미 표에 들어 있는지 본다. 그렇다면 그 OCR 항목은 같은 글자를 잘못 읽은 것이다.

    텍스트층 대조(table_text_layer)가 표 칸을 고치면(J→✓, 一→-, s→$) 원래 OCR 글자는 표에서 사라진다. 이 항목을
    "표에 못 들어간 글자"로 남기면 틀린 글자가 파생 블록으로 되살아난다. 텍스트층이 없거나 그 자리에 단어가 없으면 False다.
    """
    layer = [w for w in words if text_layer.center_inside(w["bbox"], box_pdf)]
    if not layer:
        return False
    tokens = set(text_layer.word_tokens(re.sub(r"<[^>]*>", " ", content)))
    plain = unescape(re.sub(r"<[^>]*>", " ", content))
    for word in layer:
        word_tokens = text_layer.word_tokens(word["text"])
        # 글자 토큰이 없는 기호(✓, $, -)는 표 글자 안에 그대로 있는지 본다.
        if not (set(word_tokens) <= tokens if word_tokens else word["text"].strip() in plain):
            return False
    return True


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


def page_rows(record: dict, page_json: str, page_hash: str, config: dict, base: dict | None = None) -> list[dict]:
    """페이지 하나의 처리 목록이다. 모든 행에 페이지 JSON 경로·해시를 붙여 청킹이 같은 입력인지 확인하게 한다.

    base: load_base()의 {element_id: 앞 단계 내용}. 그 블록은 앞 단계 내용을 기준으로 규칙을 계산한다.
    """
    parsing = record.get("parsing") or {}
    blocks = parsing.get("blocks") or []
    raw = (parsing.get("raw") or {}).get("res") or {}
    matrix = record["render"]["pixel_to_pdf_matrix"]
    rules = set(config["rules"])
    structure = parsing.get("source") == STRUCTURE_SOURCE
    has_layer = text_layer.has_text_layer(record)
    words = text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if has_layer else []
    images = (record.get("images") or {}).get("items") or []
    common_fields = {"page_id": record["page_id"], "page_json": page_json, "page_json_sha256": page_hash,
                     "id_origin": "project_generated"}
    base = base or {}
    # 블록별 지금 내용이다. 앞 단계가 바꾼 블록은 그 내용에서 시작하고, 이 단계의 대체도 차례로 반영한다.
    current = {b["element_id"]: base[b["element_id"]]["content"] if b["element_id"] in base else b["content"]
               for b in blocks}
    rows, replaced = [], set()
    added = 0

    def derived_id(rule):
        nonlocal added
        added += 1
        return f"{record['page_id']}:{parsing.get('source')}:derived:{rule}:{added - 1}"

    def replace(block, rule, content, origin, evidence):
        """블록 내용을 바꾸는 행이다. 한 실행에서 한 블록은 한 번만 바꾼다(청킹이 대체 하나만 적용)."""
        eid = block["element_id"]
        if eid in replaced:
            raise ValueError(f"한 보강 실행에서 같은 블록을 두 규칙이 바꿉니다: {eid}")
        replaced.add(eid)
        row = {**common_fields, "kind": "replace", "rule": rule, "element_id": eid, "label": block["label"],
               "content": content, "content_sha256": digest(content.encode("utf-8")), "content_origin": origin,
               "original_content_sha256": digest(current[eid].encode("utf-8")), "evidence": evidence}
        if eid in base:
            row["base"] = {k: base[eid][k] for k in ("stage", "run", "content_sha256")}
        current[eid] = content
        rows.append(row)

    lines = ocr_lines(raw) if structure else []
    block_boxes = [b["bbox_image_pixels"] for b in blocks if b.get("bbox_image_pixels")]

    if structure and "region_ocr" in rules:
        for block in blocks:
            if block["label"] not in VISUAL_LABELS or not block.get("bbox_image_pixels"):
                continue
            inside = [l for l in lines if text_layer.center_inside(l["box"], block["bbox_image_pixels"])]
            if not inside:
                continue
            groups = regroup(inside, config["regroup"])
            replace(block, "region_ocr", "\n".join(g["text"] for g in groups), "region_ocr_regrouped",
                    {"ocr_lines": len(inside), "groups": len(groups),
                     # chart의 원래 내용은 차트→표 모델이 만든 표다. 지우지 않고 출처만 남긴다.
                     "replaced_origin": "chart_to_table_model_generated" if block["label"] == "chart"
                     else "library_line_grouping"})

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

    if "table_text_layer" in rules:
        for block in blocks:
            if block["label"] != "table" or not block.get("bbox_pdf_points"):
                continue
            region = (base.get(block["element_id"]) or {}).get("bbox_pdf_points") or block["bbox_pdf_points"]
            row = table_text_layer_row(region, current[block["element_id"]], raw if structure else {}, matrix,
                                       words, images, config["table_text_layer"])
            if row is not None:
                replace(block, "table_text_layer", *row)

    if structure and "table_unplaced_ocr" in rules:
        tables = [b for b in blocks if b["label"] == "table"]
        for result in raw.get("table_res_list", []):
            block = next((b for b in tables if b["content"] == result.get("pred_html")), None)
            prediction = result.get("table_ocr_pred") or {}
            if block is None:
                continue
            # 이 단계나 앞 단계가 표를 바꿨으면 바뀐 표에 없는 글자만 남긴다. 표 분할의 다른 조각 표도 같은 표로 본다.
            content = " ".join([current[block["element_id"]], *(base.get(block["element_id"]) or {}).get("extra", [])])
            table_tokens = text_layer.word_tokens(re.sub(r"<[^>]*>", " ", content))
            missing = [{"text": t, "box": list(map(float, b))}
                       for t, b in zip(prediction.get("rec_texts", []), prediction.get("rec_boxes", []))
                       if t.strip() and not placed(t, table_tokens)
                       and not read_into_table(to_pdf(list(map(float, b)), matrix), words, content)]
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
        for block in blocks:
            if block["label"] != "table" or not block.get("bbox_pdf_points"):
                continue
            inside = [{"xref": item.get("xref"), "bbox": item["bbox"], "width": item.get("width"), "height": item.get("height")}
                      for item in images if text_layer.center_inside(item["bbox"], block["bbox_pdf_points"])]
            if inside:
                rows.append({**common_fields, "kind": "annotate", "rule": "table_pdf_images",
                             "element_id": block["element_id"], "label": "table", "pdf_images": inside})

    if "uncovered_text_layer" in rules and has_layer:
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

    if "text_layer_text" in rules and has_layer:
        for block in blocks:
            box = block.get("bbox_pdf_points")
            if block["label"] not in TEXT_BLOCK_LABELS or not box or block["element_id"] in replaced:
                continue
            inside = [w for w in words if text_layer.center_inside(w["bbox"], box)]
            measured = text_block_recall(inside, current[block["element_id"]])
            if measured is None or measured["recall"] >= LIMITS["text_block_text_layer_recall"]:
                continue
            # 텍스트층 줄을 같은 규칙으로 다시 묶는다. 줄 높이 기준이라 단위(PDF point)와 무관하다.
            layer_lines = [{"text": l["text"], "box": l["bbox"]} for l in text_layer.text_lines(record)
                           if text_layer.center_inside(l["bbox"], box)]
            groups = regroup(layer_lines, config["regroup"])
            replace(block, "text_layer_text", "\n".join(g["text"] for g in groups), "pdf_text_layer_text",
                    {**measured, "lines": len(layer_lines)})

    if "visual_text_layer_lines" in rules and has_layer:
        for block in blocks:
            box = block.get("bbox_pdf_points")
            if block["label"] not in VISUAL_LABELS or not box:
                continue
            # 규칙 검사의 빠진 줄 신호와 같은 대상이다. 단어 재현율처럼 최소 단어 수를 두면 작은 그림의 오인식
            # (Toyota p7 Kiichiro→Kichiro)에 신호만 남고 보충이 없다.
            missing = missing_visual_lines(record, box, current[block["element_id"]])
            if not missing:
                continue
            # 빠진 줄만 넣으면 "Primary Major"처럼 문맥 없는 조각이 되므로, 그림 안 줄을 다시 묶은 문단 중
            # 빠진 줄이 든 문단을 넣는다.
            inside = [{"text": l["text"], "box": l["bbox"]} for l in visual_lines(record, box)]
            absent = [l for l in inside if l["text"].strip() in set(missing)]
            groups = [g for g in regroup(inside, config["regroup"])
                      if any(text_layer.center_inside(l["box"], g["box"]) for l in absent)]
            rows.append({**common_fields, "kind": "add", "rule": "visual_text_layer_lines",
                         "after_element_id": block["element_id"],
                         "block": {"element_id": derived_id("visual_text_layer_lines"), "label": "text",
                                   "content": "\n".join(g["text"] for g in groups), "bbox_image_pixels": None,
                                   "bbox_pdf_points": box, "content_origin": "pdf_text_layer_missing_lines",
                                   "visual_element_id": block["element_id"]},
                         "evidence": {"missing_lines": missing, "paragraphs": len(groups),
                                      **({"base": {k: base[block["element_id"]][k] for k in ("stage", "run")}}
                                         if block["element_id"] in base else {})}})
    return rows


def table_text_layer_row(region: list, content: str, raw: dict, matrix: list, words: list[dict], images: list[dict],
                         settings: dict) -> tuple | None:
    """표 하나(내용이 다루는 영역 region, PDF point)를 텍스트층과 대조해 (새 내용, 출처, 근거)를 돌려준다. 바꿀 것이 없으면 None.

    텍스트층으로 다시 만든 표로 바꿀 조건(table_text_layer.assess)이면 그 표, 아니면 칸 단위 수정(기호 칸·빈 아이콘 칸·빈 머리글)이다.
    칸 상자는 Structure 원시 결과에서 파싱 때 표 내용과 같은 표를 찾아 쓴다. 앞 단계가 표를 바꿨으면 상자와 칸이 맞지 않아 쓰지 않는다.
    """
    inside = [w for w in words if text_layer.center_inside(w["bbox"], region)]
    try:
        columns = TableGrid().measure(content)["columns"]
    except (ValueError, TypeError):
        columns = None
    grid_settings = {"row_y_tolerance": LIMITS["table_row_y_tolerance"], "cell_gap": LIMITS["table_cell_gap"]}
    assessed = (table_text_layer.assess(content, columns, inside, grid_settings, LIMITS["year_range"])
                if inside else {"grid": None, "replace": False})
    if assessed["replace"]:
        return assessed["grid_html"], "pdf_text_layer_grid", {"action": "grid", "reasons": assessed["reasons"],
                                                              **assessed["evidence"]}
    result = next((t for t in raw.get("table_res_list", []) if t.get("pred_html") == content), None)
    boxes = [to_pdf(list(map(float, c)), matrix) for c in result.get("cell_box_list", [])] if result else []
    glyphs = table_text_layer.cell_glyphs(content, boxes, inside) if boxes else {}
    icons = table_text_layer.cell_images(content, boxes, images, settings["cell_image_min_coverage"]) if boxes else {}
    fills = (table_text_layer.header_fills(content, assessed["grid"], columns, LIMITS["year_range"])
             if assessed["grid"] else {})
    # 칸에 넣는 글자는 이스케이프해 <, >, &가 태그로 읽히지 않게 한다.
    changes = {i: escape(v["text_layer"], quote=False) for i, v in glyphs.items()}
    changes.update({i: CELL_IMAGE_TAG.format(xref=v["xref"]) for i, v in icons.items() if i not in changes})
    # prepend는 칸의 원래 내용(HTML) 앞에 텍스트층 머리글 글자를 붙인다.
    inner = table_text_layer.CELL.findall(content)
    changes.update({i: escape(v["text"], quote=False) + (f" {inner[i]}" if v["mode"] == "prepend" else "")
                    for i, v in fills.items() if i not in changes})
    if not changes:
        return None
    return (table_text_layer.replace_cells(content, changes), "pdf_text_layer_cells",
            {"action": "cells", "glyphs": [{"cell": i, **v} for i, v in sorted(glyphs.items())],
             "icons": [{"cell": i, **v} for i, v in sorted(icons.items())],
             "header_fills": [{"cell": i, **v} for i, v in sorted(fills.items())]})


def code_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__), Path(__file__).parent / "text_layer.py", Path(__file__).parent / "pdf_source.py",
             Path(__file__).parent / "quality_checks.py", Path(__file__).parent / "table_text_layer.py"]
    files += sorted(Path(common.__file__).parent.glob("*.py"))
    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}


def enrich(input_run: Path, config: dict, context: dict) -> dict:
    started = perf_counter()
    parser = read_json(input_run / RUN_FILE)["parser"]
    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
    output = context["paths"]["output_root"] / f"enrichment_{parser}_{stamp}"
    base, base_runs = load_base(input_run, context["paths"]["base_runs"])
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / RUN_FILE, {
        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
        "input_run": str(input_run), "input_parser": parser, "input_run_json_sha256": file_hash(input_run / RUN_FILE),
        # 이 입력 실행에 맞는 앞 단계 결과만 남는다. 목록에 있어도 다른 입력의 결과는 쓰지 않는다.
        "base_runs": base_runs, "quality_checks": LIMITS_RECORD, "code_sha256": code_hashes()})
    selection = load_selection(input_run / SELECTION_FILE)
    rows, missing = [], []
    for item in selection["documents"]:
        doc_id = document_id(item["document_name"])
        for number in sorted(item["page_numbers"]):
            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
            if not path.is_file():
                missing.append({"document_name": item["document_name"], "page_number": number})
                continue
            rows += page_rows(read_json(path), path.relative_to(input_run).as_posix(), file_hash(path), config, base)
    with (output / BLOCKS_FILE).open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    counts = {}
    for row in rows:
        counts.setdefault(row["rule"], {}).setdefault(row["kind"], 0)
        counts[row["rule"]][row["kind"]] += 1
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
               "input_parser": parser, "output_dir": str(output), "rows": len(rows), "by_rule": counts,
               "base_blocks": len(base), "replaced_on_base": sum("base" in r for r in rows if r["kind"] == "replace"),
               "missing_pages": missing, "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
    write_json(output / SUMMARY_FILE, summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="저장된 원시 결과로 파생 블록·대체 내용 계산")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="보강 설정 JSON")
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
        cli.exit(2, f"보강 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
