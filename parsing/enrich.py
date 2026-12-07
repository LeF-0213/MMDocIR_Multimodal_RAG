"""끝난 파싱 실행의 저장된 원시 결과로 파생 블록·대체 내용을 계산하는 후처리 단계다. 모델을 다시 돌리지 않는다.

전체 위치: PDF → 파싱(outputs/parsing_*) → 보강〔현재〕(outputs/enrichment_*) → 청킹
입력: configs/enrichment.json(입력 실행·규칙별 설정), 입력 실행의 selection.json·페이지 JSON(parsing.raw·native·images),
      표 후보 B를 만들 때 documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본, sha256 확인).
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
- icon_ocr_tokens(P-24, Structure): region_ocr·dropped_layout이 묶는 그림 속 OCR 줄 중, 글자 수가 기준 이하이고 점수가 기준 미만이며
  텍스트층 단어가 없는 자리에 있고 문자 체계가 문서 텍스트층에도 같은 그림의 점수 높은 줄에도 없는 줄(아이콘을 한자로 읽은 글자)을 뺀다.
  뺀 글자와 점수는 근거에 남긴다.
  문서 텍스트층에 글자가 없으면(스캔 문서) 비교할 근거가 없어 거르지 않는다.
- ocr_agreement(P-24, Structure, icon_ocr_tokens 대신 쓰는 규칙): 인식기 일치 기록(parsing/ocr_agreement.py)에서 원래 OCR 줄을
  min_similarity 이상으로 다시 읽은 인식기가 min_support개 미만인 줄을 region_ocr·dropped_layout이 묶는 줄에서 뺀다.
  줄 자리에 텍스트층 단어가 있으면 원문이 있다는 뜻이라 빼지 않는다. 뺀 글자와 인식기별 유사도는 근거에 남긴다.
  두 규칙을 함께 켜면 어느 쪽이 뺐는지 나눌 수 없어 멈춘다.
표 처리 순서(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 2.4절): table_text_layer는 모델 표 검사에서 문제가 있으면
  후보 A(텍스트층으로 다시 만든 표) → 후보 B(선 기준 표 추출, 원본 PDF의 벡터 그래픽) 순서로 같은 채택 검사를 하고, 통과한 후보가
  없거나 문제가 없으면 칸 글자 교정(단어열 정렬)과 기호 칸·빈 아이콘 칸·빈 머리글 채우기를 한다.
  표 재분할이 더한 조각 표(add 행)에도 같은 순서를 적용하고, 결과는 조각 표의 파생 요소 ID에 대한 replace 행이다.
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
# vector_graphics는 원본 사본을 열어(sha256 확인) 선 기준 표 후보를 만든다.
import common
from common.files import digest, file_hash, read_json, write_json
from .pdf_source import load_selection
from .quality_checks import (LIMITS, LIMITS_RECORD, TEXT_BLOCK_LABELS, TableGrid, missing_visual_lines, text_block_recall,
                             visual_lines)
from .result_store import SELECTION_FILE, document_id, document_path, page_stem
from . import table_text_layer, text_layer, vector_graphics

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "enrichment.json"
CONFIG_SCHEMA = "project.enrichment.v2"
CONFIG_FIELDS = frozenset({"schema_version", "input_run", "base_runs", "output_root", "rules", "regroup", "dropped_layout",
                           "uncovered_text_layer", "table_text_layer", "ocr_agreement"})
RULES = ("region_ocr", "dropped_layout", "table_text_layer", "table_unplaced_ocr", "table_pdf_images",
         "uncovered_text_layer", "visual_text_layer_lines", "text_layer_text", "icon_ocr_tokens", "ocr_agreement")
# 인식기 일치 판정 설정이다. run은 ocr_agreement 실행 폴더(규칙을 쓰지 않으면 null), min_similarity는 인식기 하나가 원래 줄을
# 같은 글자로 읽었다고 볼 유사도(0~1), min_support는 그런 인식기가 몇 개 있어야 줄을 믿을지다.
OCR_AGREEMENT_FIELDS = frozenset({"run", "min_similarity", "min_support"})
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
# 인식기 일치 기록(parsing/ocr_agreement.py)의 줄 파일 이름이다.
AGREEMENT_LINES_FILE = "lines.jsonl"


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
    agreement = config["ocr_agreement"]
    if not isinstance(agreement, dict) or set(agreement) != OCR_AGREEMENT_FIELDS:
        raise ValueError(f"ocr_agreement 필드를 확인하세요: {sorted(OCR_AGREEMENT_FIELDS)}")
    if not isinstance(agreement["min_similarity"], (int, float)) or not 0 <= agreement["min_similarity"] <= 1:
        raise ValueError("ocr_agreement.min_similarity는 0 이상 1 이하의 수여야 합니다.")
    if type(agreement["min_support"]) is not int or agreement["min_support"] < 1:
        raise ValueError("ocr_agreement.min_support는 1 이상의 정수여야 합니다.")
    if "ocr_agreement" in config["rules"]:
        if not isinstance(agreement["run"], str):
            raise ValueError("ocr_agreement 규칙에는 인식기 일치 실행 폴더(ocr_agreement.run)가 필요합니다.")
        if "icon_ocr_tokens" in config["rules"]:
            raise ValueError("icon_ocr_tokens와 ocr_agreement는 함께 켤 수 없습니다(어느 규칙이 뺐는지 나눌 수 없음).")
    base = path.parent
    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve(),
             "base_runs": [(base / item).resolve() for item in config["base_runs"]],
             "ocr_agreement_run": (base / agreement["run"]).resolve() if isinstance(agreement["run"], str) else None}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def load_base(input_run: Path, folders: list[Path]) -> tuple[dict, list]:
    """앞 단계(재인식·표 재분할)가 바꾼 블록 내용이다. 입력 실행 run.json 해시가 같은 실행만 쓴다.

    반환: ({element_id: {"content", "content_sha256", "stage", "run", "bbox_pdf_points", "pieces"}}, 쓴 실행 기록 목록).
    bbox_pdf_points는 내용이 다루는 영역이다. 표 재분할의 표 분할은 원래 상자 중 첫 조각만 바꾸므로 그 조각 영역이고,
    나머지 조각 표(파생 블록)는 pieces에 둔다. 표에 못 들어간 글자를 셀 때 다른 조각에 들어간 글자를 빼고,
    조각 표에도 표 처리 순서를 적용하기 위해서다. pieces: [{"element_id", "content", "bbox_pdf_points"}].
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
                pieces.setdefault(row["block"]["table_element_id"], []).append(
                    {key: row["block"][key] for key in ("element_id", "content", "bbox_pdf_points")}
                    | {"stage": stage, "run": folder.name})
                continue
            accepted = row.get("status") == REREC_ACCEPTED if stage == "rerecognition" else row.get("kind") == "replace"
            if not accepted:
                continue
            if row["element_id"] in contents:
                raise ValueError(f"앞 단계 결과 둘이 같은 블록을 바꿉니다: {row['element_id']}")
            contents[row["element_id"]] = {"content": row["content"], "content_sha256": row["content_sha256"],
                                           "stage": stage, "run": folder.name,
                                           "bbox_pdf_points": row.get("content_bbox_pdf_points"), "pieces": []}
    for element_id, found in pieces.items():
        if element_id in contents:
            contents[element_id]["pieces"] = found
    return contents, used


def load_agreement(input_run: Path, folder: Path) -> tuple[dict, dict]:
    """인식기 일치 기록(ocr_agreement 실행)을 페이지별로 읽는다. 입력 실행 run.json 해시가 다르면 다른 파싱 결과라 멈춘다.

    반환: ({page_json: {"sha256": 페이지 JSON 해시, "lines": {OCR 줄 index: 기록 행}}}, 쓴 실행 기록).
    """
    record = read_json(folder / RUN_FILE)
    if record.get("input_run_json_sha256") != file_hash(input_run / RUN_FILE):
        raise ValueError(f"인식기 일치 기록의 입력 실행이 보강 입력 실행과 다릅니다: {folder}")
    # 중간에 멈춘 실행은 lines.jsonl이 일부 페이지만 담아, 빠진 페이지의 줄을 모두 남기게 된다. 끝까지 간 실행만 받는다.
    summary_path = folder / SUMMARY_FILE
    if not summary_path.is_file() or read_json(summary_path).get("status") != "completed":
        raise ValueError(f"끝나지 않은 인식기 일치 기록입니다(summary.json 없음): {folder}")
    if read_json(summary_path).get("lines_jsonl_sha256") != file_hash(folder / AGREEMENT_LINES_FILE):
        raise ValueError(f"인식기 일치 기록의 lines.jsonl 해시가 요약과 다릅니다: {folder}")
    pages = {}
    for line in (folder / AGREEMENT_LINES_FILE).read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        page = pages.setdefault(row["page_json"], {"sha256": row["page_json_sha256"], "lines": {}})
        page["lines"][row["index"]] = row
    return pages, {"path": str(folder), "run_json_sha256": file_hash(folder / RUN_FILE),
                   "lines_jsonl_sha256": file_hash(folder / AGREEMENT_LINES_FILE)}


def agreement_support(row: dict, min_similarity: float) -> int:
    """원래 OCR 줄을 min_similarity 이상으로 다시 읽은 인식기 수다. 판정하지 못한 인식기(유사도 None)는 세지 않는다."""
    return sum(found["similarity"] is not None and found["similarity"] >= min_similarity
               for found in row["readers"].values())


def agreement_judged(row: dict, min_similarity: float) -> bool:
    """판정한 인식기가 하나라도 있는지다. 모든 인식기가 판정하지 못한 줄(예: VLM 출력이 잘리고 PP-OCR이 없음)은 남긴다.

    잘렸거나 반복으로 멈춘 출력(partial)은 지지할 때만 판정한 것으로 본다. 그 출력에서 못 찾은 줄은 잘린 뒤쪽에 있었을 수 있다.
    """
    return any(found["similarity"] is not None and (not found.get("partial") or found["similarity"] >= min_similarity)
               for found in row["readers"].values())


def agreement_tokens(lines: list[dict], agreement: dict, words: list[dict], matrix: list,
                     settings: dict) -> tuple[list, list]:
    """그림 속 OCR 줄을 (남길 줄, 인식기가 지지하지 않아 뺄 줄)로 나눈다(규칙 ocr_agreement).

    지지한 인식기가 min_support개 미만이고 줄 자리에 텍스트층 단어 중심이 없으면 뺀다. 기록이 없는 줄과 판정한 인식기가
    없는 줄은 근거가 없어 남기고, 그 수를 dropped 대신 unjudged로 센다(호출부가 근거에 남긴다).
    """
    kept, dropped = [], []
    for line in lines:
        row = agreement.get(line["index"])
        if row is None or not agreement_judged(row, settings["min_similarity"]):
            kept.append({**line, "unjudged": True})
            continue
        if agreement_support(row, settings["min_similarity"]) >= settings["min_support"]:
            kept.append(line)
            continue
        box_pdf = to_pdf(line["box"], matrix)
        if any(text_layer.center_inside(w["bbox"], box_pdf) for w in words):
            kept.append(line)
            continue
        dropped.append({"text": line["text"], "score": line["score"], "box": line["box"],
                        "similarity": {name: found["similarity"] for name, found in row["readers"].items()}})
    return kept, dropped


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
    """원시 결과의 페이지 OCR 줄이다. 좌표는 렌더링 이미지 픽셀. 반환: [{"index", "text", "box", "score"}].

    점수(rec_scores)가 없는 기록은 score가 None이다. index는 rec_texts 안 원래 위치다. 빈 줄을 빼도 바뀌지 않아
    인식기 일치 기록(ocr_agreement)과 같은 줄을 가리키는 열쇠로 쓴다.
    """
    ocr = raw.get("overall_ocr_res") or {}
    texts, boxes = ocr.get("rec_texts", []), ocr.get("rec_boxes", [])
    scores = ocr.get("rec_scores") or [None] * len(texts)
    return [{"index": index, "text": text, "box": list(map(float, box)), "score": None if score is None else float(score)}
            for index, (text, box, score) in enumerate(zip(texts, boxes, scores)) if text.strip()]


def icon_tokens(lines: list[dict], words: list[dict], matrix: list, document_scripts: set) -> tuple[list, list]:
    """그림 속 OCR 줄을 (남길 줄, 아이콘으로 보고 뺄 줄)로 나눈다(P-24, 계획 4.2절).

    lines는 그림 하나 안의 OCR 줄이다. 다섯 조건을 모두 만족해야 뺀다. 줄 자리(PDF point로 바꾼 줄 상자)에 텍스트층 단어 중심이 없고,
    글자 수가 icon_token_max_chars 이하, 점수가 icon_token_max_score 미만이며, 문자 체계(text_layer.scripts)가 문서 텍스트층에도,
    같은 그림의 점수 기준 이상 OCR 줄에도 없다.
    마지막 조건은 계획(4.2절)에 없던 것으로, 27쪽에 적용해 보고 더했다. Toyota p7 피라미드 그림의 일본어 손글씨 조각(段是 0.40,
    关丘 0.37, 股 0.46)은 아이콘이 아니라 실제 글자를 잘못 읽은 것이고, 같은 그림에 점수 0.5 이상인 일본어 줄(需要者の支持 0.87)이 있다.
    숫자·기호만 있는 줄(✓)은 문자 체계가 없어 빼지 않는다. document_scripts가 비면(텍스트층 없는 문서) 아무것도 빼지 않는다.
    """
    confident = {name for line in lines if line["score"] is not None and line["score"] >= LIMITS["icon_token_max_score"]
                 for name in text_layer.scripts(line["text"])}
    kept, dropped = [], []
    for line in lines:
        text = line["text"].strip()
        found = text_layer.scripts(text)
        box_pdf = to_pdf(line["box"], matrix)
        if (document_scripts and found and not found & (document_scripts | confident)
                and len(text) <= LIMITS["icon_token_max_chars"]
                and line["score"] is not None and line["score"] < LIMITS["icon_token_max_score"]
                and not any(text_layer.center_inside(w["bbox"], box_pdf) for w in words)):
            dropped.append({"text": line["text"], "score": line["score"], "box": line["box"]})
        else:
            kept.append(line)
    return kept, dropped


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
    나누기는 표 재분할과 같은 text_layer.xycut_regions이고, 여기서는 나뉜 조각의 순서만 쓴다.
    """
    if not items:
        return []
    region = [min(i["box"][0] for i in items), min(i["box"][1] for i in items),
              max(i["box"][2] for i in items), max(i["box"][3] for i in items)]
    return [item for _, part in text_layer.xycut_regions(items, region, min_gap)
            for item in sorted(part, key=lambda item: (item["box"][1], item["box"][0]))]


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
    layer = []
    for word in (w for w in words if text_layer.center_inside(w["bbox"], box_pdf)):
        # 가짜 굵게(같은 글자를 조금 비켜 두 번 그림)는 같은 단어가 겹쳐 두 번 나온다. 중심이 앞 단어 상자 안이면 하나로 본다.
        if not any(w["text"] == word["text"] and text_layer.center_inside(word["bbox"], w["bbox"]) for w in layer):
            layer.append(word)
    if not layer:
        return False
    plain = unescape(re.sub(r"<[^>]*>", " ", content))
    # 글자 토큰이 없는 기호(✓, $, -)는 표 글자 안에 그대로 있는지 본다.
    if not all(w["text"].strip() in plain for w in layer if not text_layer.word_tokens(w["text"])):
        return False
    # 글자 단어는 칸마다 표 단어 흐름 안에 순서대로 붙어 있어야 한다(placed와 같은 판정). 2026-11-23까지는 단어마다 표 어디에든
    # 있으면 된다고 봐서, 표 재분할 조각이 놓친 칸 "2018: Sustainability Meeting"(Toyota p32)이 다른 칸의 2018·
    # Sustainability·Meeting 때문에 표에 있다고 판정돼 보존되지 않았다. 텍스트층 단어는 PDF 스트림 순서라, 텍스트층으로 표를
    # 다시 만들 때와 같은 기준으로 줄(위→아래)·칸(왼쪽→오른쪽, 가로 간격 table_cell_gap)으로 나눠 칸마다 본다.
    # OCR 상자 하나가 두 칸에 걸치거나 칸 글이 여러 줄로 감겨도 칸 조각마다 표 안에서 찾는다.
    tokens = text_layer.word_tokens(plain)
    settings = {"row_y_tolerance": LIMITS["table_row_y_tolerance"], "cell_gap": LIMITS["table_cell_gap"]}
    return all(placed(cell["text"], tokens)
               for row in text_layer.group_rows(layer, LIMITS["table_row_y_tolerance"])
               for cell in table_text_layer.row_cells(row, settings))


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


def page_rows(record: dict, page_json: str, page_hash: str, config: dict, base: dict | None = None,
              document_scripts: set | None = None, pdf_page=None, agreement: dict | None = None) -> list[dict]:
    """페이지 하나의 처리 목록이다. 모든 행에 페이지 JSON 경로·해시를 붙여 청킹이 같은 입력인지 확인하게 한다.

    base: load_base()의 {element_id: 앞 단계 내용}. 그 블록은 앞 단계 내용을 기준으로 규칙을 계산한다.
    document_scripts: 같은 문서 텍스트층의 문자 체계 집합(icon_ocr_tokens). None이면 그 규칙을 적용하지 않는다.
    pdf_page: 원본 사본의 이 페이지(pymupdf.Page). 있으면 표 후보 B(선 기준 표 추출)를 만든다.
    agreement: 이 페이지의 인식기 일치 기록 {OCR 줄 index: 행}(ocr_agreement). None이면 그 규칙을 적용하지 않는다.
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
        elif "base" in block:
            # 표 재분할 조각 표(파생 블록): 그 조각을 만든 실행과 원래 내용 해시다.
            row["base"] = {"stage": block["base"]["stage"], "run": block["base"]["run"],
                           "content_sha256": digest(block["base"]["content"].encode("utf-8"))}
        current[eid] = content
        rows.append(row)

    lines = ocr_lines(raw) if structure else []
    block_boxes = [b["bbox_image_pixels"] for b in blocks if b.get("bbox_image_pixels")]
    filter_icons = "icon_ocr_tokens" in rules and document_scripts is not None
    filter_agreement = "ocr_agreement" in rules and agreement is not None

    def picture_lines(found):
        """그림 영역 OCR 줄에 아이콘 글자 거르기나 인식기 일치 판정을 적용한다. 반환: (남길 줄, 근거에 넣을 사전)."""
        if filter_agreement:
            kept, dropped = agreement_tokens(found, agreement, words, matrix, config["ocr_agreement"])
            unjudged = sum(bool(l.get("unjudged")) for l in kept)
            return kept, ({"ocr_agreement": dropped} if dropped else {}) | (
                {"ocr_agreement_unjudged": unjudged} if unjudged else {})
        if not filter_icons:
            return found, {}
        kept, dropped = icon_tokens(found, words, matrix, document_scripts)
        return kept, ({"icon_ocr_tokens": dropped} if dropped else {})

    if structure and "region_ocr" in rules:
        for block in blocks:
            if block["label"] not in VISUAL_LABELS or not block.get("bbox_image_pixels"):
                continue
            inside = [l for l in lines if text_layer.center_inside(l["box"], block["bbox_image_pixels"])]
            if not inside:
                continue
            # 거른 뒤 남은 줄이 없으면(그림 속 글자가 모두 아이콘 글자) 빈 내용으로 바꾼다. 원래 내용은 같은 쓰레기 글자를 담은
            # 라이브러리 줄 묶음이나 검증 없는 차트 표라 되살리지 않는다. 뺀 글자는 근거에 남고, 청킹은 빈 그림 블록을 제외 기록으로 남긴다.
            inside, filtered = picture_lines(inside)
            groups = regroup(inside, config["regroup"])
            replace(block, "region_ocr", "\n".join(g["text"] for g in groups), "region_ocr_regrouped",
                    {"ocr_lines": len(inside), "groups": len(groups), **filtered,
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
            orphan, filtered = picture_lines(orphan)
            if not orphan:
                continue
            groups = regroup(orphan, config["regroup"])
            box_pdf = to_pdf(coordinate, matrix)
            rows.append({**common_fields, "kind": "add", "rule": "dropped_layout", **insert_position(blocks, box_pdf),
                         "block": {"element_id": derived_id("dropped_layout"), "label": box["label"],
                                   "content": "\n".join(g["text"] for g in groups), "bbox_image_pixels": coordinate,
                                   "bbox_pdf_points": box_pdf, "content_origin": "dropped_layout_region_ocr"},
                         "evidence": {"layout_score": box["score"], "ocr_lines": len(orphan), **filtered}})
            block_boxes.append(coordinate)

    # 표 재분할이 더한 조각 표다. 원래 표 블록의 base에 딸려 있고, 이 단계의 대체도 차례로 반영한다.
    pieces = {block["element_id"]: (base.get(block["element_id"]) or {}).get("pieces", []) for block in blocks}
    for found in pieces.values():
        for piece in found:
            current[piece["element_id"]] = piece["content"]
    if "table_text_layer" in rules:
        targets = [(block, (base.get(block["element_id"]) or {}).get("bbox_pdf_points") or block["bbox_pdf_points"],
                    raw if structure else {})
                   for block in blocks if block["label"] == "table" and block.get("bbox_pdf_points")]
        # 조각 표는 칸 상자(원시 결과)가 없으므로 raw 없이 대조한다. 파생 블록이라 base 출처를 행에 직접 남긴다.
        targets += [({"element_id": piece["element_id"], "label": "table", "base": piece}, piece["bbox_pdf_points"], {})
                    for found in pieces.values() for piece in found]
        for block, region, table_raw in targets:
            row = table_text_layer_row(region, current[block["element_id"]], table_raw, matrix,
                                       words, images, config["table_text_layer"], pdf_page)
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
            content = " ".join([current[block["element_id"]], *(current[p["element_id"]] for p in pieces[block["element_id"]])])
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
                         settings: dict, pdf_page=None) -> tuple | None:
    """표 하나(내용이 다루는 영역 region, PDF point)를 텍스트층과 대조해 (새 내용, 출처, 근거)를 돌려준다. 바꿀 것이 없으면 None.

    표 처리 순서(계획 2.4절)
    1. 모델 표 검사(table_text_layer.assess): 열 수·빠진 숫자·행 어긋남.
    2. 문제가 있으면 후보 A(텍스트층으로 다시 만든 표)와 후보 B(선 기준 표 추출, pdf_page가 있을 때)에 같은 채택 검사를 한다.
       A가 통과하면 A, 아니면 B가 통과하면 B로 표 전체를 바꾼다. B는 영역 안에서 표 하나만 잡혔을 때만 후보로 본다.
    3. 통과한 후보가 없거나 1에 문제가 없으면 칸 단위로 고친다. 기호 칸·빈 아이콘 칸(칸 상자 안 텍스트층·PDF 이미지),
       칸 글자 교정(단어열 정렬), 빈 머리글 채우기 순서이고, 앞의 수정이 있는 칸은 뒤 수정을 하지 않는다.
    칸 상자는 Structure 원시 결과에서 파싱 때 표 내용과 같은 표를 찾아 쓴다. 앞 단계가 표를 바꿨으면 상자와 칸이 맞지 않아 쓰지 않는다.
    """
    inside = [w for w in words if text_layer.center_inside(w["bbox"], region)]
    try:
        columns = TableGrid().measure(content)["columns"]
    except (ValueError, TypeError):
        columns = None
    grid_settings = {"row_y_tolerance": LIMITS["table_row_y_tolerance"], "cell_gap": LIMITS["table_cell_gap"]}
    coverage = LIMITS["table_candidate_min_word_coverage"]
    assessed = (table_text_layer.assess(content, columns, inside, grid_settings, LIMITS["year_range"], coverage)
                if inside else {"grid": None, "reasons": [], "replace": False})
    if assessed["replace"]:
        return assessed["grid_html"], "pdf_text_layer_grid", {"action": "grid", "reasons": assessed["reasons"],
                                                              **assessed["evidence"]}
    candidates = []
    if assessed["reasons"] and pdf_page is not None:
        tables = vector_graphics.line_tables(pdf_page, region)
        candidate = {"candidate": "vector_lines", "tables_found": len(tables)}
        if len(tables) == 1:
            built = table_text_layer.rows_html(tables[0])
            check = table_text_layer.candidate_check(built, inside, assessed["grid"], coverage)
            candidate.update(check)
            if check["accepted"]:
                return built, "pdf_vector_lines_grid", {"action": "lines_grid", "reasons": assessed["reasons"],
                                                        **assessed["evidence"], "lines_candidate": candidate}
        candidates.append(candidate)
    result = next((t for t in raw.get("table_res_list", []) if t.get("pred_html") == content), None)
    boxes = [to_pdf(list(map(float, c)), matrix) for c in result.get("cell_box_list", [])] if result else []
    glyphs = table_text_layer.cell_glyphs(content, boxes, inside) if boxes else {}
    icons = table_text_layer.cell_images(content, boxes, images, settings["cell_image_min_coverage"]) if boxes else {}
    fixes = (table_text_layer.cell_text_fixes(content, boxes, inside, LIMITS["table_row_y_tolerance"],
                                              LIMITS["table_cell_fix_min_match_tokens"],
                                              LIMITS["table_cell_fix_min_edge_similarity"]) if boxes else {})
    fills = (table_text_layer.header_fills(content, assessed["grid"], columns, LIMITS["year_range"])
             if assessed["grid"] else {})
    # 칸에 넣는 글자는 이스케이프해 <, >, &가 태그로 읽히지 않게 한다.
    changes = {i: escape(v["text_layer"], quote=False) for i, v in glyphs.items()}
    changes.update({i: CELL_IMAGE_TAG.format(xref=v["xref"]) for i, v in icons.items() if i not in changes})
    fixes = {i: v for i, v in fixes.items() if i not in changes}
    changes.update({i: escape(v["text"], quote=False) for i, v in fixes.items()})
    # prepend는 칸의 원래 내용(HTML) 앞에 텍스트층 머리글 글자를 붙인다.
    inner = table_text_layer.CELL.findall(content)
    fills = {i: v for i, v in fills.items() if i not in changes}
    changes.update({i: escape(v["text"], quote=False) + (f" {inner[i]}" if v["mode"] == "prepend" else "")
                    for i, v in fills.items()})
    if not changes:
        return None
    return (table_text_layer.replace_cells(content, changes), "pdf_text_layer_cells",
            {"action": "cells", "reasons": assessed["reasons"], "candidates": candidates,
             "glyphs": [{"cell": i, **v} for i, v in sorted(glyphs.items())],
             "icons": [{"cell": i, **v} for i, v in sorted(icons.items())],
             "text_fixes": [{"cell": i, **v} for i, v in sorted(fixes.items())],
             "header_fills": [{"cell": i, **v} for i, v in sorted(fills.items())]})


def code_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__).parent / name for name in ("enrich.py", "text_layer.py", "pdf_source.py", "quality_checks.py",
                                                         "table_text_layer.py", "vector_graphics.py", "result_store.py")]
    files += sorted(Path(common.__file__).parent.glob("*.py"))
    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}


def agreement_check(pages: list[tuple[dict, dict]], scripts: set, settings: dict) -> dict:
    """인식기 일치 판정을 텍스트층 단어가 있는 줄로 채점한다(404쪽 파싱 기준 B3). 판정에는 쓰지 않는다.

    pages: [(페이지 기록, 그 페이지의 인식기 일치 기록 {index: 행})]. 텍스트층 단어가 있는 줄은 실제 글자라는 정답이다.
    텍스트층 없는 그림 페이지에서는 텍스트층 조건이 없으므로, 그 조건을 뺀 판정이 실제 글자를 몇 줄 빼는지 센다.
    같은 줄에 이전 규칙(icon_tokens)을 텍스트층 단어 없이 적용한 결과도 함께 센다. 아이콘 쪽 정답은 PDF 구조에서 거의
    얻을 수 없어(27쪽 조사) 세지 않는다.
    """
    counts = {"judged_lines": 0, "unsupported": 0, "text_layer_lines": 0, "text_layer_unsupported": 0,
              "text_layer_icon_rule_dropped": 0}
    for record, agreement in pages:
        matrix = record["render"]["pixel_to_pdf_matrix"]
        regions = {}
        for row in agreement.values():
            if not agreement_judged(row, settings["min_similarity"]):
                continue
            counts["judged_lines"] += 1
            unsupported = agreement_support(row, settings["min_similarity"]) < settings["min_support"]
            counts["unsupported"] += unsupported
            if row["text_layer_words"]:
                counts["text_layer_lines"] += 1
                counts["text_layer_unsupported"] += unsupported
            regions.setdefault(row["region"], []).append(row)
        for found in regions.values():
            _, dropped = icon_tokens(found, [], matrix, scripts)
            counts["text_layer_icon_rule_dropped"] += sum(
                any(d["box"] == row["box"] for d in dropped) for row in found if row["text_layer_words"])
    return counts


def enrich_documents(input_run: Path, selection: dict, config: dict, base: dict,
                     sources: vector_graphics.SourceCache, scripts_by_document: dict,
                     agreement: dict | None = None, checks: dict | None = None) -> tuple[list, list]:
    """선정 문서의 페이지마다 page_rows를 계산한다. 반환: (행 목록, 없는 페이지 목록). scripts_by_document는 여기서 채운다.

    agreement: load_agreement()의 페이지별 인식기 일치 기록. checks: 문서별 agreement_check 결과를 채울 사전.
    """
    rows, missing = [], []
    rules = set(config["rules"])
    for item in selection["documents"]:
        doc_id = document_id(item["document_name"])
        pages = []
        for number in sorted(item["page_numbers"]):
            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
            if not path.is_file():
                missing.append({"document_name": item["document_name"], "page_number": number})
                continue
            pages.append((path, read_json(path)))
        # 아이콘 글자 거르기의 문서 텍스트층 문자 체계다. 선정 페이지만 훑으므로 선정 페이지가 적은 문서는 덜 모인다(계획 4.2절).
        scripts = None
        if rules & {"icon_ocr_tokens", "ocr_agreement"}:
            scripts = {name for _, record in pages if text_layer.has_text_layer(record)
                       for line in text_layer.text_lines(record) for name in text_layer.scripts(line["text"])}
            scripts_by_document[item["document_name"]] = sorted(scripts)
        judged = []
        for path, record in pages:
            # 벡터 그래픽은 텍스트층이 있는 페이지에서만 쓴다(스캔 페이지에는 그리기 명령이 없다).
            pdf_page = (sources.page(record)[0] if "table_text_layer" in rules and text_layer.has_text_layer(record)
                        else None)
            page_json, page_hash = path.relative_to(input_run).as_posix(), file_hash(path)
            found = None
            if "ocr_agreement" in rules:
                entry = agreement.get(page_json)
                if entry is not None and entry["sha256"] != page_hash:
                    raise ValueError(f"인식기 일치 기록의 페이지 JSON 해시가 다릅니다: {page_json}")
                # 기록이 없는 페이지는 대상 그림 영역이 없던 페이지다. 빈 기록으로 판정해 모든 줄을 남긴다.
                found = entry["lines"] if entry is not None else {}
                judged.append((record, found))
            rows += page_rows(record, page_json, page_hash, config, base,
                              scripts if "icon_ocr_tokens" in rules else None, pdf_page, found)
        if "ocr_agreement" in rules:
            checks[item["document_name"]] = agreement_check(judged, scripts, config["ocr_agreement"])
    return rows, missing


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
    scripts_by_document, checks = {}, {}
    agreement, agreement_used = (load_agreement(input_run, context["paths"]["ocr_agreement_run"])
                                 if "ocr_agreement" in config["rules"] else (None, None))
    # 선 기준 표 후보(B)는 원본 사본의 벡터 그래픽을 읽는다. 원본 사본이 없거나 해시가 다르면 후보 B만 빼고 계속하며,
    # 사유는 요약의 vector_source_failures에 남는다.
    with vector_graphics.SourceCache(input_run) as sources:
        rows, missing = enrich_documents(input_run, selection, config, base, sources, scripts_by_document,
                                         agreement, checks)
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
               "missing_pages": missing, "document_scripts": scripts_by_document,
               "ocr_agreement_run": agreement_used,
               "ocr_agreement_dropped": sum(len(r["evidence"].get("ocr_agreement", [])) for r in rows
                                            if isinstance(r.get("evidence"), dict)),
               "ocr_agreement_unjudged": sum(r["evidence"].get("ocr_agreement_unjudged", 0) for r in rows
                                             if isinstance(r.get("evidence"), dict)),
               "ocr_agreement_check": {key: sum(c[key] for c in checks.values())
                                       for key in next(iter(checks.values()), {})} if checks else None,
               "vector_source_failures": sources.failures(),
               "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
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
