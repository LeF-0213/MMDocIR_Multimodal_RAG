"""끝난 VL 파싱 실행에서 문제 신호가 있는 블록만 조건을 바꿔 다시 인식하는 후처리 단계다.

전체 위치: PDF → 파싱(outputs/parsing_vl_*) → 재인식〔현재〕(outputs/rerecognition_vl_*) → 청킹
입력: configs/rerecognition.json(입력 실행·모델·대상 규칙·시도 목록·채택 규칙), 입력 실행의
      selection.json·페이지 JSON·documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본).
출력: 새 폴더 outputs/rerecognition_vl_<UTC 시각>/
  run.json      설정 내용·해시, 입력 실행 run.json 해시, 모델 파일 해시, 코드 해시, 환경
  blocks.jsonl  대상 블록마다 한 줄. 대상 규칙, 원래 출력 해시·토큰 수, 시도별 영역·DPI·입력 크기·신호, 채택 결과
  crops/        시도마다 모델에 넣은 영역 이미지(RGB PNG). 원본과 눈으로 대조하는 용도
  summary.json  대상 규칙·상태별 수와 경과 시간

대상 규칙(원인 조사: docs/parsing/log/2026-11-13_vl.md)
- generation_limit(P-04·C-02): 출력이 최대 생성 길이에 닿은 블록. 라벨별 (프롬프트, DPI) 시도 목록을 차례로 쓴다.
  chart는 차트 프롬프트가 숫자를 이어 세며 한도에 닿으므로 다음 시도로 "OCR:"를 쓴다. 채택한 OCR 글자는 차트 값이 아니라
  라벨 글자이므로 프롬프트를 기록한다.
- truncated_text_layer_word(P-06): 레이아웃 상자가 텍스트층 단어를 잘라 반쪽 글자가 입력된 블록. 잘린 단어까지 덮도록
  영역을 넓혀 파싱과 같은 DPI·프롬프트로 다시 인식한다. 잘린 단어가 출력에 나와야 채택한다.
- cjk_in_latin_block(P-07): 영문 블록에 한중일 문자가 소수 섞인 블록(낮은 대비 글자를 판독하지 못한 흔적). 블록 아래 원본
  래스터의 해상도가 파싱 DPI보다 높을 때만 원본 해상도로 다시 렌더링해 인식한다. 한중일 문자가 사라져야 채택한다.
- table_number_recall(P-05 후속): PDF 텍스트층 숫자 중 표 출력에 남은 비율(다중집합 재현율)이 설정 기준보다 낮은 표.
  RGB 입력에서 Toyota p32 표가 빈 표로 나온 것처럼 표 구조 생성이 무너진 경우다. 파싱과 같은 DPI·프롬프트로 다시 인식한다.
- 타일(C-01): generation_limit 대상 중 설정한 라벨이고 모델이 입력을 줄여 넣는 큰 영역이면, 겹치는 작은 타일로 나눠 따로
  인식해 잇는다. 큰 혼합 그림을 한 번에 넣으면 크고 깨끗한 글자만 옮기고 끝냈다. 통과하지 못한 타일(빽빽한 글자에서 반복)은
  max_split_depth까지 4등분해 다시 인식한다. 같은 원인(한 입력에 글자가 너무 많음)을 한 단계 더 작게 나눠 다룬다.
  나눈 조각까지 모두 통과해야 채택한다.
- arithmetic_sequence_rows(P-15): 값 라벨이 없는 차트에서 VLM이 같은 차로 늘어나는 수치표를 지어낸 블록. 설정한 라벨만 대상이고,
  PP-OCR로 인쇄된 글자만 다시 읽는다. 등차 수치 신호가 사라져야 해소다.
- PP-OCR 시도(P-04·P-15): 시도 목록 항목에 prompt 대신 engine("text_ocr")을 쓰면 VLM 대신 문자 검출·인식 모델
  (PP-OCRv6, Structure 파서와 같은 모델)로 읽고, 줄을 보강과 같은 regroup(XY-cut 순서)으로 묶는다. 생성 모델이 아니라
  반복·지어낸 값이 생기지 않는다. 대신 차트 값이 아니라 인쇄된 글자(축·범례·라벨)만 나오므로 accepted_engine으로 남긴다.
  근거: docs/planning/PARSING_REMAINING_ISSUES_PLAN.md 2.6절(슬라이드 p6·p15 시험).
채택 판정: 한도 전에 끝나고 반복·길이 신호가 없어야 한다. 그리고 대상 신호마다 "해소(resolved)", "원래 출력보다 나쁘지 않음
(not_worse)", "나빠짐(worse)"을 매겨, 모두 해소이거나 나쁘지 않고 하나 이상 해소일 때 채택한다. 신호 하나가 원래 출력에서도
풀리지 않은 채로 남았다고(예: 원래 출력에도 없던 경계 단어) 다른 신호를 해소한 출력을 버리지 않기 위해서다.
공통: 모델 입력 크기(smart_resize 결과)가 이전 같은 프롬프트 시도와 같거나, 모델이 보는 해상도가 원본 래스터의 설정 배수를
넘는 시도는 건너뛰고 사유를 남긴다(같은 입력에 수십 분을 쓰지 않기 위해서다).
표는 파이프라인처럼 OTSL 출력을 HTML로 바꾼다. 표 안 그림 토큰화는 재현하지 않으므로 PDF 이미지가 든 표는 건너뛴다.
원래 출력을 고치거나 지우지 않는다. 채택하지 못하면 generation_limit 대상은 unresolved(청킹에서 제외),
다른 대상은 kept_original(원래 출력 유지)로 남긴다.

실행 부작용: 모델 가중치 로딩(약 2GB)과 블록당 수 분~수십 분의 CPU 추론. 입력 실행 폴더는 읽기만 하고,
출력 폴더는 새로 만들며 덮어쓰지 않는다. --check는 설정·입력·대상 목록만 출력하고 모델 로딩·파일 생성을 하지 않는다.
cpu_threads 설정은 PaddleX 정적 그래프 실행기에만 적용되고 VL 인식 모델(동적 그래프)에는 전달되지 않아 받지 않는다.
"""

# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, importlib.metadata는 설치 버전,
# json은 JSONL 직렬화·콘솔 출력, math는 타일 개수 계산, Counter는 숫자 다중집합, Path는 경로, platform·sys는 실행 환경, perf_counter는 경과 시간이다.
import argparse
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
import json
import math
from collections import Counter
from pathlib import Path
import platform
import sys
from time import perf_counter

# 외부 라이브러리: numpy는 모델 입력 배열, pymupdf(PyMuPDF)는 블록 영역을 지정 DPI로 다시 렌더링,
# PIL(Pillow)은 시도 이미지 저장, tokenizers는 모델의 tokenizer.json으로 출력 토큰 수를 센다.
import numpy as np
from PIL import Image
import pymupdf
from tokenizers import Tokenizer

# 내부 모듈: common은 엄격한 JSON 읽기·배타적 저장·해시, pdf_source는 선정 목록 검증, result_store는 실행 폴더 규칙,
# quality_checks는 원래 출력과 재인식 출력을 같은 반복·길이 규칙으로 판정하고 대상 신호를 만든다,
# text_layer는 단어 토큰·한중일 문자·사각형 계산을 맡는다.
# enrich의 regroup은 PP-OCR 줄을 보강과 같은 규칙으로 문단·XY-cut 순서로 묶는다.
# structure_parser의 apply_textline_orientation은 PP-OCR 줄 방향 판정을 Structure 파서와 같은 규칙으로 바꾼다.
import common
from common.files import digest, file_hash, read_json, write_json
from .enrich import regroup
from .pdf_source import load_selection
from .result_store import SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path, page_stem
from .structure_parser import apply_textline_orientation
from .quality_checks import (LIMITS, LIMITS_RECORD, RULE_VERSION, arithmetic_columns, arithmetic_rows, content_findings, inspect_page,
                             table_output_numbers)
from . import text_layer

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "rerecognition.json"
CONFIG_SCHEMA = "project.rerecognition.v3"
CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "model", "generation_limit_tokens",
                           "limit_margin_tokens", "max_new_tokens", "min_pixels", "max_pixels", "channel_order",
                           "targets", "attempts", "prompts", "expand", "raster", "tiles", "unsupported_labels",
                           "rejection_rules", "table_number_recall", "arithmetic_sequence_rows", "text_ocr"})
MODEL_FIELDS = frozenset({"model_name", "model_dir", "device"})
TARGETS = ("generation_limit", "truncated_text_layer_word", "cjk_in_latin_block", "table_number_recall",
           "arithmetic_sequence_rows")
TABLE_NUMBER_RECALL_FIELDS = frozenset({"min_recall"})
ARITHMETIC_FIELDS = frozenset({"labels", "attempts"})
TEXT_OCR_FIELDS = frozenset({"model_root", "text_detection_model_name", "text_recognition_model_name",
                             "use_textline_orientation", "textline_orientation_model_name", "textline_orientation_rule",
                             "cpu_threads", "regroup"})
# 시도 목록 항목에 쓸 수 있는 VLM 밖 인식기다. text_ocr은 문자 검출·인식 모델이다.
ENGINES = ("text_ocr",)
RESOLVED, NOT_WORSE, WORSE = "resolved", "not_worse", "worse"
EXPAND_FIELDS = frozenset({"margin_points"})
RASTER_FIELDS = frozenset({"min_ratio", "max_render_dpi", "max_effective_ratio", "min_coverage"})
TILE_FIELDS = frozenset({"labels", "size_points", "overlap_ratio", "dpi", "min_ink_ratio", "ink_threshold",
                         "max_split_depth"})
CHANNEL_ORDERS = ("bgr", "rgb")
SUPPORTED_PARSER = "vl"
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, BLOCKS_FILE, SUMMARY_FILE, CROPS_DIRECTORY = "run.json", "blocks.jsonl", "summary.json", "crops"
TOKENIZER_FILE, PREPROCESSOR_FILE = "tokenizer.json", "preprocessor_config.json"
# PDF 1 point = 1/72 inch. DPI를 렌더링 배율로 바꾸는 정의값이다.
POINTS_PER_INCH = 72
RECORDED_PACKAGES = ("paddlex", "paddleocr", "paddlepaddle", "pymupdf", "tokenizers", "numpy", "pillow")
ACCEPTED, UNRESOLVED, SKIPPED, KEPT = "accepted", "unresolved", "skipped_unsupported_label", "kept_original"
TABLE_LABEL = "table"


def load_config(path: Path) -> tuple[dict, dict]:
    """설정 오타·잘못된 값을 모델 로딩 전에 거부하고 상대 경로를 설정 파일 기준으로 푼다."""
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"재인식 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    if not isinstance(config["model"], dict) or set(config["model"]) != MODEL_FIELDS:
        raise ValueError(f"model 필드를 확인하세요: {sorted(MODEL_FIELDS)}")
    for key in ("generation_limit_tokens", "max_new_tokens", "min_pixels", "max_pixels"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
    if type(config["limit_margin_tokens"]) is not int or not 0 <= config["limit_margin_tokens"] < config["generation_limit_tokens"]:
        raise ValueError("limit_margin_tokens는 0 이상 generation_limit_tokens 미만의 정수여야 합니다.")
    if config["min_pixels"] > config["max_pixels"]:
        raise ValueError("min_pixels는 max_pixels보다 클 수 없습니다.")
    if config["channel_order"] not in CHANNEL_ORDERS:
        raise ValueError(f"channel_order는 {CHANNEL_ORDERS} 중 하나여야 합니다.")
    if not isinstance(config["targets"], list) or not set(config["targets"]) <= set(TARGETS):
        raise ValueError(f"targets는 {TARGETS} 중에서 고른 목록이어야 합니다.")
    attempts = config["attempts"]
    if not isinstance(attempts, dict) or set(attempts) != {"default", "by_label"}:
        raise ValueError("attempts에는 default 목록과 by_label 객체가 필요합니다.")
    arithmetic = config["arithmetic_sequence_rows"]
    if not isinstance(arithmetic, dict) or set(arithmetic) != ARITHMETIC_FIELDS or not isinstance(arithmetic["labels"], list):
        raise ValueError(f"arithmetic_sequence_rows 필드를 확인하세요: {sorted(ARITHMETIC_FIELDS)}")
    for plan in [attempts["default"], *attempts["by_label"].values(), arithmetic["attempts"]]:
        if not isinstance(plan, list) or not plan or any(not valid_step(a) for a in plan):
            raise ValueError("시도 목록의 항목은 prompt 문자열 또는 engine 이름과 1 이상의 정수 dpi여야 합니다.")
    if not isinstance(config["text_ocr"], dict) or set(config["text_ocr"]) != TEXT_OCR_FIELDS:
        raise ValueError(f"text_ocr 필드를 확인하세요: {sorted(TEXT_OCR_FIELDS)}")
    prompts = config["prompts"]
    if (not isinstance(prompts, dict) or set(prompts) != {"default", "by_label"}
            or not isinstance(prompts["default"], str) or not isinstance(prompts["by_label"], dict)):
        raise ValueError("prompts에는 default 문자열과 by_label 객체가 필요합니다.")
    for key, fields in (("expand", EXPAND_FIELDS), ("raster", RASTER_FIELDS), ("tiles", TILE_FIELDS)):
        if not isinstance(config[key], dict) or set(config[key]) != fields:
            raise ValueError(f"{key} 필드를 확인하세요: {sorted(fields)}")
    if type(config["tiles"]["max_split_depth"]) is not int or config["tiles"]["max_split_depth"] < 0:
        raise ValueError("tiles.max_split_depth는 0 이상의 정수여야 합니다(0이면 나누지 않음).")
    for key in ("unsupported_labels", "rejection_rules"):
        if not isinstance(config[key], list) or not all(isinstance(v, str) for v in config[key]):
            raise ValueError(f"{key}는 문자열 목록이어야 합니다.")
    recall = config["table_number_recall"]
    if (not isinstance(recall, dict) or set(recall) != TABLE_NUMBER_RECALL_FIELDS
            or not isinstance(recall["min_recall"], (int, float)) or not 0 < recall["min_recall"] <= 1):
        raise ValueError("table_number_recall.min_recall은 0 초과 1 이하의 수여야 합니다.")
    base = path.parent
    paths = {"input_run": (base / config["input_run"]).resolve(),
             "output_root": (base / config["output_root"]).resolve(),
             "model_dir": Path(config["model"]["model_dir"]).expanduser().resolve(),
             "text_ocr_root": Path(config["text_ocr"]["model_root"]).expanduser().resolve()}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def valid_step(step) -> bool:
    """시도 항목 하나: {"prompt", "dpi"}(VLM) 또는 {"engine", "dpi"}(VLM 밖 인식기)."""
    if not isinstance(step, dict) or type(step.get("dpi")) is not int or step["dpi"] < 1:
        return False
    if set(step) == {"prompt", "dpi"}:
        return isinstance(step["prompt"], str)
    return set(step) == {"engine", "dpi"} and step["engine"] in ENGINES


class TokenCounter:
    """모델의 tokenizer.json으로 출력 글자를 다시 인코딩해 토큰 수를 센다. 특수 토큰은 넣지 않는다."""

    def __init__(self, tokenizer_path: Path):
        self.path = Path(tokenizer_path)
        self.tokenizer = Tokenizer.from_file(str(self.path))
        self.record = {"path": str(self.path), "sha256": file_hash(self.path)}

    def count(self, text: str) -> int:
        return len(self.tokenizer.encode(text, add_special_tokens=False).ids)


def resize_factor(model_dir: Path) -> int | None:
    """모델 입력 크기를 맞추는 배수(patch_size × merge_size)다. 전처리 설정이 없으면 None(크기 비교를 하지 않음)."""
    path = model_dir / PREPROCESSOR_FILE
    if not path.is_file():
        return None
    settings = read_json(path)
    return settings["patch_size"] * settings["merge_size"]


def model_input_size(height: int, width: int, factor: int | None, config: dict) -> list | None:
    """모델이 실제로 보는 [너비, 높이]다. 라이브러리와 같은 smart_resize로 계산한다. factor가 없으면 None."""
    if factor is None:
        return None
    from paddlex.inference.models.doc_vlm.processors.paddleocr_vl._siglip import smart_resize
    resized_height, resized_width = smart_resize(height, width, factor, config["min_pixels"], config["max_pixels"])
    return [int(resized_width), int(resized_height)]


def prompt_for(label: str, config: dict) -> str:
    """파이프라인이 그 라벨에 쓰는 프롬프트다. generation_limit 외 대상의 재인식에 쓴다."""
    return config["prompts"]["by_label"].get(label, config["prompts"]["default"])


def raster_dpi(record: dict, box: list, min_coverage: float) -> float | None:
    """블록을 덮는 PDF 래스터 이미지의 해상도(DPI)다. 블록 넓이의 min_coverage 이상을 덮는 이미지 중 가장 높은 값이다."""
    best = None
    block_area = text_layer.area(box)
    for item in (record.get("images") or {}).get("items") or []:
        bbox = item.get("bbox")
        if not bbox or not item.get("width") or bbox[2] <= bbox[0] or not block_area:
            continue
        if text_layer.intersection(bbox, box) / block_area < min_coverage:
            continue
        dpi = item["width"] / ((bbox[2] - bbox[0]) / POINTS_PER_INCH)
        best = dpi if best is None else max(best, dpi)
    return best


def number_recall(content: str, layer_numbers: list[str]) -> float:
    """텍스트층 숫자(다중집합) 중 표 출력에도 있는 비율이다. 같은 숫자가 여러 번 나오면 횟수까지 맞춰 센다."""
    layer = Counter(layer_numbers)
    total = sum(layer.values())
    return sum((layer & table_output_numbers(content)).values()) / total if total else 1.0


def expand_region(box: list, words: list[dict], margin: float, page_rect: list) -> list:
    """블록 상자를 잘린 단어 상자까지 넓히고 여백을 더한다. 페이지 밖으로는 넓히지 않는다."""
    region = list(box)
    for word in words:
        region = [min(region[0], word["bbox"][0]), min(region[1], word["bbox"][1]),
                  max(region[2], word["bbox"][2]), max(region[3], word["bbox"][3])]
    return [max(page_rect[0], region[0] - margin), max(page_rect[1], region[1] - margin),
            min(page_rect[2], region[2] + margin), min(page_rect[3], region[3] + margin)]


def find_targets(input_run: Path, config: dict, counter: TokenCounter) -> list[dict]:
    """선정 페이지의 블록 중 대상 규칙에 걸린 블록을 찾고 시도 계획을 만든다. 파일은 읽기만 한다."""
    selection = load_selection(input_run / SELECTION_FILE)
    threshold = config["generation_limit_tokens"] - config["limit_margin_tokens"]
    enabled = set(config["targets"])
    targets = []
    for item in selection["documents"]:
        doc_id = document_id(item["document_name"])
        for number in sorted(item["page_numbers"]):
            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
            if not path.is_file():
                continue
            record = read_json(path)
            findings = {}
            if enabled - {"generation_limit"}:
                try:
                    for finding in inspect_page(record)["findings"]:
                        findings.setdefault((finding["element_id"], finding["rule"]), finding["evidence"])
                except (KeyError, TypeError, ValueError):
                    findings = {}
            words = text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if text_layer.has_text_layer(record) else []
            page_rect = (record.get("geometry") or {}).get("cropbox") or [0, 0, math.inf, math.inf]
            parse_dpi = (record.get("render") or {}).get("dpi")
            for block in (record.get("parsing") or {}).get("blocks", []):
                label, eid, box = block["label"], block["element_id"], block["bbox_pdf_points"]
                tokens = counter.count(block["content"])
                plan, rules, notes = [], [], {}
                if "generation_limit" in enabled and tokens >= threshold:
                    rules.append("generation_limit")
                    for step in config["attempts"]["by_label"].get(label, config["attempts"]["default"]):
                        plan.append({**step, "mode": "block", "region_points": list(box)})
                if "truncated_text_layer_word" in enabled and (eid, "truncated_text_layer_word") in findings:
                    cut = {w["word"] for w in findings[(eid, "truncated_text_layer_word")]["words"]}
                    cut_words = [w for w in words if w["text"] in cut and text_layer.intersection(w["bbox"], box) > 0]
                    rules.append("truncated_text_layer_word")
                    notes["expected_words"] = sorted({t for w in cut for t in text_layer.word_tokens(w)})
                    notes["original_expected_present"] = present_words(block["content"], notes["expected_words"])
                    plan.append({"prompt": prompt_for(label, config), "dpi": parse_dpi, "mode": "block",
                                 "region_points": expand_region(box, cut_words, config["expand"]["margin_points"], page_rect)})
                if "cjk_in_latin_block" in enabled and (eid, "cjk_in_latin_block") in findings:
                    source = raster_dpi(record, box, config["raster"]["min_coverage"])
                    notes["source_raster_dpi"] = source
                    if source and parse_dpi and source >= parse_dpi * config["raster"]["min_ratio"]:
                        rules.append("cjk_in_latin_block")
                        notes["original_cjk_characters"] = cjk_count(block["content"])
                        plan.append({"prompt": prompt_for(label, config), "mode": "block", "region_points": list(box),
                                     "dpi": int(min(round(source), config["raster"]["max_render_dpi"]))})
                if ("table_number_recall" in enabled and label == TABLE_LABEL
                        and (eid, "table_number_mismatch") in findings):
                    layer_numbers = sorted(n for w in words if text_layer.center_inside(w["bbox"], box)
                                           for n in text_layer.numbers(w["text"]))
                    recall = number_recall(block["content"], layer_numbers)
                    if recall < config["table_number_recall"]["min_recall"]:
                        rules.append("table_number_recall")
                        notes["text_layer_numbers"] = layer_numbers
                        notes["original_number_recall"] = recall
                        # 잘린 단어 대상이 이미 같은 프롬프트·DPI 시도(넓힌 영역)를 만들었으면 그 시도로 함께 판정한다.
                        if not any(s.get("prompt") == prompt_for(label, config) and s["dpi"] == parse_dpi for s in plan):
                            plan.append({"prompt": prompt_for(label, config), "dpi": parse_dpi, "mode": "block",
                                         "region_points": list(box)})
                arithmetic = config["arithmetic_sequence_rows"]
                if ("arithmetic_sequence_rows" in enabled and label in arithmetic["labels"]
                        and (eid, "arithmetic_sequence_rows") in findings):
                    rules.append("arithmetic_sequence_rows")
                    notes["original_arithmetic_rows"] = arithmetic_count(block["content"], label)
                    for step in arithmetic["attempts"]:
                        if step not in [{k: s[k] for k in step if k in s} for s in plan]:
                            plan.append({**step, "mode": "block", "region_points": list(box)})
                if not rules:
                    continue
                skip = None
                if label in config["unsupported_labels"]:
                    skip = "unsupported_label"
                elif label == TABLE_LABEL and any(text_layer.center_inside(i["bbox"], box)
                                                  for i in (record.get("images") or {}).get("items") or []):
                    # 파이프라인은 표 안 그림을 토큰으로 바꿔 넣는다(tokenize_figure_of_table). 재현하지 않으므로 건너뛴다.
                    skip = "table_with_pdf_images"
                targets.append({
                    "element_id": eid, "page_id": record["page_id"], "document_id": record["document_id"],
                    "document_name": record["document_name"], "page_number": record["page_number"],
                    "page_index": record["page_index"], "label": label, "bbox_pdf_points": box,
                    "bbox_image_pixels": block.get("bbox_image_pixels"), "targets": rules, "notes": notes,
                    "page_json": path.relative_to(input_run).as_posix(), "page_json_sha256": file_hash(path),
                    "source_sha256": record["source_sha256"], "skip": skip, "plan": plan,
                    "source_raster_dpi": raster_dpi(record, box, config["raster"]["min_coverage"]),
                    "original": {"content_sha256": digest(block["content"].encode("utf-8")), "tokens": tokens,
                                 "characters": len(block["content"]),
                                 "findings": [rule for rule, _ in content_findings(block["content"], label)]},
                })
    return targets


def render_region(pdf_path: Path, page_index: int, bbox_points: list, dpi: int) -> np.ndarray:
    """PDF 한 페이지의 사각형 영역을 지정 DPI로 렌더링해 RGB uint8 배열(높이×너비×3)을 반환한다."""
    scale = dpi / POINTS_PER_INCH
    with pymupdf.open(pdf_path) as document:
        # alpha=False: 투명 채널 없이 흰 배경 RGB로 받는다. 파싱 단계 페이지 렌더링과 같은 색 공간이다.
        pixmap = document[page_index].get_pixmap(matrix=pymupdf.Matrix(scale, scale),
                                                 clip=pymupdf.Rect(bbox_points), alpha=False,
                                                 colorspace=pymupdf.csRGB)
        return np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, 3).copy()


def tile_regions(box: list, settings: dict) -> list[list]:
    """영역을 size_points 크기, overlap_ratio만큼 겹치는 격자 타일로 나눈다. 가장자리 타일은 영역 끝에 맞춘다."""
    size = settings["size_points"]
    step = size * (1 - settings["overlap_ratio"])

    def starts(low, high):
        if high - low <= size:
            return [low]
        count = math.ceil((high - low - size) / step) + 1
        return [low + (high - low - size) * i / (count - 1) for i in range(count)]

    return [[x, y, min(x + size, box[2]), min(y + size, box[3])]
            for y in starts(box[1], box[3]) for x in starts(box[0], box[2])]


def load_model(config: dict, model_dir: Path):
    """PaddleX 인식 모델 하나만 불러온다. 지연 import로 --check와 테스트는 모델 라이브러리를 읽지 않는다."""
    from paddlex import create_model
    return create_model(model_name=config["model"]["model_name"], model_dir=str(model_dir),
                        device=config["model"]["device"])


def load_text_ocr(config: dict):
    """문자 검출·인식 파이프라인(PaddleOCR)을 불러온다. PP-OCR 시도가 처음 필요할 때만 부른다.

    모델 이름은 Structure 파서(structure_parser.py)와 같은 PP-OCRv6 medium이다. 문서 방향 분류·펴기는 끈다.
    재인식 영역은 이미 PDF에서 바로 렌더링한 것이라 회전·휨 보정이 필요 없고, 좌표 역변환도 하지 않는다.
    oneDNN은 Structure 파서와 같은 이유(Windows 실행 오류 기록)로 끈다.
    """
    from paddleocr import PaddleOCR
    settings = config["text_ocr"]
    ocr = PaddleOCR(text_detection_model_name=settings["text_detection_model_name"],
                    text_recognition_model_name=settings["text_recognition_model_name"],
                    textline_orientation_model_name=settings["textline_orientation_model_name"],
                    use_doc_orientation_classify=False, use_doc_unwarping=False,
                    use_textline_orientation=settings["use_textline_orientation"], enable_mkldnn=False,
                    device=config["model"]["device"], cpu_threads=settings["cpu_threads"])
    # 줄 방향 판정 규칙은 Structure 파서와 같은 함수로 건다(textline_orientation_rule, structure_parser.TEXTLINE_ORIENTATION_MODES).
    apply_textline_orientation(ocr.paddlex_pipeline, settings["textline_orientation_rule"])
    return ocr


def read_text_ocr(ocr, image_rgb: np.ndarray, settings: dict) -> str:
    """영역 이미지를 PP-OCR로 읽고 줄을 regroup으로 묶어 줄바꿈으로 잇는다.

    PaddleOCR은 numpy 배열을 OpenCV 관례인 BGR로 받으므로 채널을 뒤집어 넣는다.
    """
    result = next(iter(ocr.predict(image_rgb[..., ::-1].copy())))
    lines = [{"text": text, "box": list(map(float, box))}
             for text, box in zip(result["rec_texts"], result["rec_boxes"]) if text.strip()]
    return "\n".join(group["text"] for group in regroup(lines, settings["regroup"])) if lines else ""


def recognize(model, image_rgb: np.ndarray, prompt: str, config: dict) -> str:
    """영역 이미지를 설정한 채널 순서·픽셀 범위로 모델에 넣고 생성 글자를 받는다.

    channel_order는 파싱 실행과 맞춘다. 파싱의 VLM 입력 보정(project_vlm_input_channel_order)과 같은 값을 써야
    재인식만 다른 조건이 되지 않는다.
    """
    image = image_rgb[..., ::-1].copy() if config["channel_order"] == "bgr" else image_rgb
    result = next(iter(model.predict([{"image": image, "query": prompt}],
                                     max_new_tokens=config["max_new_tokens"], min_pixels=config["min_pixels"],
                                     max_pixels=config["max_pixels"], use_cache=True, skip_special_tokens=True)))
    return result["result"]


def table_html(text: str) -> str:
    """표 출력(OTSL)을 파이프라인과 같은 함수로 HTML로 바꾼다. 바꾸지 못하면 원래 글자를 둔다."""
    from paddlex.inference.pipelines.paddleocr_vl.uilts import convert_otsl_to_html
    html = convert_otsl_to_html(text)
    return html if html else text


def present_words(text: str, words: list[str]) -> int:
    present = set(text_layer.word_tokens(text))
    return sum(w in present for w in words)


def cjk_count(text: str) -> int:
    return sum(text_layer.is_cjk(ch) for ch in text)


def arithmetic_count(text: str, label: str) -> int:
    """같은 차로 늘어나는 행·열 수다(규칙 검사의 arithmetic_sequence_rows와 같은 함수)."""
    return len(arithmetic_rows(text, label)) + len(arithmetic_columns(text, label))


def grade(done: bool, value: float, original: float, higher_is_better: bool = True) -> str:
    """대상 신호 하나의 판정. done이면 해소, 아니면 원래 출력과 비교해 나쁘지 않음·나빠짐이다."""
    if done:
        return RESOLVED
    return NOT_WORSE if (value >= original if higher_is_better else value <= original) else WORSE


def judge(text: str, label: str, counter: TokenCounter, config: dict, target: dict) -> dict:
    """한도 전에 끝났는지, 반복·길이 신호, 대상 신호별 해소 여부를 판정한다(모듈 설명의 채택 판정)."""
    tokens = counter.count(text)
    ended = tokens < config["generation_limit_tokens"] - config["limit_margin_tokens"]
    findings = [rule for rule, _ in content_findings(text, label) if rule in config["rejection_rules"]]
    notes, grades = target["notes"], {}
    if "generation_limit" in target["targets"]:
        grades["generation_limit"] = RESOLVED if ended else WORSE
    if "truncated_text_layer_word" in target["targets"]:
        found = present_words(text, notes["expected_words"])
        grades["truncated_text_layer_word"] = grade(found == len(notes["expected_words"]), found,
                                                    notes["original_expected_present"])
    if "cjk_in_latin_block" in target["targets"]:
        count = cjk_count(text)
        grades["cjk_in_latin_block"] = grade(count == 0, count, notes["original_cjk_characters"], higher_is_better=False)
    if "table_number_recall" in target["targets"]:
        recall = number_recall(text, notes["text_layer_numbers"])
        grades["table_number_recall"] = grade(recall >= config["table_number_recall"]["min_recall"], recall,
                                              notes["original_number_recall"])
    if "arithmetic_sequence_rows" in target["targets"]:
        count = arithmetic_count(text, label)
        grades["arithmetic_sequence_rows"] = grade(count == 0, count, notes["original_arithmetic_rows"],
                                                   higher_is_better=False)
    accepted = (ended and not findings and WORSE not in grades.values() and RESOLVED in grades.values())
    return {"output_tokens": tokens, "ended_before_limit": ended, "findings": findings, "target_grades": grades,
            "accepted": accepted}


def dedupe_tiles(texts: list[str]) -> str:
    """타일 출력을 위→아래 순서로 잇고, 겹친 부분에서 앞 타일에 이미 나온 줄은 뺀다."""
    seen, lines = set(), []
    for text in texts:
        for line in text.splitlines():
            key = " ".join(line.split())
            if key and key not in seen:
                seen.add(key)
                lines.append(line)
    return "\n".join(lines)


def code_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__), Path(__file__).parent / "quality_checks.py", Path(__file__).parent / "pdf_source.py",
             Path(__file__).parent / "text_layer.py", Path(__file__).parent / "table_text_layer.py",
             Path(__file__).parent / "enrich.py"]
    files += sorted(Path(common.__file__).parent.glob("*.py"))
    return {path.relative_to(root).as_posix(): file_hash(path) for path in files}


def environment() -> dict:
    packages = {}
    for name in RECORDED_PACKAGES:
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    return {"python": sys.version, "platform": platform.platform(), "packages": packages}


def model_files(model_dir: Path) -> list[dict]:
    """모델 폴더의 파일별 크기·SHA-256이다. 가중치가 바뀌면 재인식 결과를 비교할 수 없으므로 남긴다."""
    return [{"path": p.relative_to(model_dir).as_posix(), "size": p.stat().st_size, "sha256": file_hash(p)}
            for p in sorted(model_dir.rglob("*")) if p.is_file()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


class Runner:
    """대상 하나의 시도들을 실행하고 기록한다. 모델·측정기·출력 폴더를 묶는다.

    PP-OCR은 필요한 시도가 있을 때 text_ocr_loader로 한 번만 불러온다.
    """

    def __init__(self, model, counter, config, output, factor, text_ocr_loader=None):
        self.model, self.counter, self.config, self.output, self.factor = model, counter, config, output, factor
        self.text_ocr_loader, self.text_ocr = text_ocr_loader, None

    def attempt(self, target, pdf_path, step, seen_inputs, suffix):
        """시도 하나. 건너뛸 조건이면 모델을 부르지 않고 사유만 남긴다."""
        image = render_region(pdf_path, target["page_index"], step["region_points"], step["dpi"])
        engine = step.get("engine")
        # PP-OCR은 VLM의 smart_resize를 거치지 않아 입력 크기·유효 해상도 비교를 하지 않는다.
        size = None if engine else model_input_size(image.shape[0], image.shape[1], self.factor, self.config)
        region_width = step["region_points"][2] - step["region_points"][0]
        effective_dpi = size[0] / (region_width / POINTS_PER_INCH) if size and region_width > 0 else None
        record = {"mode": step["mode"], "prompt": step.get("prompt"), "engine": engine, "dpi": step["dpi"],
                  "region_points": step["region_points"], "input_size": [int(image.shape[1]), int(image.shape[0])],
                  "model_input_size": size, "effective_dpi": effective_dpi, "accepted": False}
        key = (step.get("prompt") or engine, step["mode"], tuple(size) if size else None, tuple(step["region_points"]))
        source = target["source_raster_dpi"]
        if size is not None and key in seen_inputs:
            return {**record, "skipped": "same_model_input"}, None
        if (source and effective_dpi and step["mode"] == "block"
                and effective_dpi > source * self.config["raster"]["max_effective_ratio"]):
            return {**record, "skipped": "beyond_source_resolution"}, None
        seen_inputs.add(key)
        crop_name = f"{target['element_id'].replace(':', '_')}_{suffix}.png"
        Image.fromarray(image).save(self.output / CROPS_DIRECTORY / crop_name)
        began = perf_counter()
        if engine:
            if self.text_ocr is None:
                self.text_ocr = self.text_ocr_loader()
            text = read_text_ocr(self.text_ocr, image, self.config["text_ocr"])
        else:
            text = recognize(self.model, image, step["prompt"], self.config)
        if target["label"] == TABLE_LABEL and step.get("prompt") == prompt_for(TABLE_LABEL, self.config):
            text = table_html(text)
        verdict = judge(text, target["label"], self.counter, self.config, target)
        print(json.dumps({"element_id": target["element_id"], "suffix": suffix,
                          **{k: verdict[k] for k in ("output_tokens", "ended_before_limit", "findings", "target_grades",
                                                    "accepted")}},
                         ensure_ascii=False), flush=True)
        return {**record, "crop": f"{CROPS_DIRECTORY}/{crop_name}", "seconds": perf_counter() - began,
                "text_sha256": digest(text.encode("utf-8")), "characters": len(text), "text": text, **verdict}, text

    def tile(self, target, pdf_path, region, name, depth, records):
        """타일 하나를 인식하고, 통과하지 못하면 깊이 한도까지 4등분해 다시 인식한다. (통과 여부, 글자 목록)을 반환한다."""
        settings = self.config["tiles"]
        image = render_region(pdf_path, target["page_index"], region, settings["dpi"])
        ink = float((image.min(axis=2) < settings["ink_threshold"]).mean())
        if ink < settings["min_ink_ratio"]:
            records.append({"mode": "tile", "region_points": region, "dpi": settings["dpi"], "ink_ratio": ink,
                            "split_depth": depth, "skipped": "blank_tile", "accepted": True})
            return True, []
        step = {"prompt": prompt_for(target["label"], self.config), "dpi": settings["dpi"], "mode": "tile",
                "region_points": region}
        record, text = self.attempt(target, pdf_path, step, set(), f"{name}_{settings['dpi']}dpi")
        record.update(ink_ratio=ink, split_depth=depth)
        records.append(record)
        if record["accepted"]:
            return True, [text or ""]
        if depth >= settings["max_split_depth"]:
            return False, []
        # 가로·세로 절반으로 4등분한다. 겹침 없이 나누므로 경계에 걸친 글자는 잘릴 수 있다(dedupe_tiles가 겹침 줄만 정리).
        x0, y0, x1, y1 = region
        xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
        texts, accepted = [], True
        for index, part in enumerate([[x0, y0, xm, ym], [xm, y0, x1, ym], [x0, ym, xm, y1], [xm, ym, x1, y1]]):
            ok, part_texts = self.tile(target, pdf_path, part, f"{name}.{index}", depth + 1, records)
            accepted = accepted and ok
            texts += part_texts
        return accepted, texts

    def tiles(self, target, pdf_path):
        """큰 그림을 타일로 나눠 인식한다. 거의 빈 타일(잉크 비율 미만)은 모델에 넣지 않는다."""
        texts, records, accepted = [], [], True
        for index, region in enumerate(tile_regions(target["bbox_pdf_points"], self.config["tiles"])):
            ok, tile_texts = self.tile(target, pdf_path, region, f"tile{index}", 0, records)
            accepted = accepted and ok
            texts += tile_texts
        return records, (dedupe_tiles(texts) if accepted and texts else None)

    def run(self, target, pdf_path) -> dict:
        row = {**target, "id_origin": "project_generated", "attempts": [], "status": None, "mode": None,
               "content": None, "content_sha256": None}
        seen_inputs = set()
        chosen = None
        for index, step in enumerate(target["plan"]):
            record, text = self.attempt(target, pdf_path, step, seen_inputs, f"{index}_{step['dpi']}dpi")
            row["attempts"].append(record)
            if record["accepted"]:
                chosen = (record, text)
                break
        # 타일(C-01): 모델이 줄여 넣는 큰 그림이면 전체 시도의 채택 여부와 관계없이 타일 결과를 만들어 본다.
        first = row["attempts"][0] if row["attempts"] else None
        if ("generation_limit" in target["targets"] and target["label"] in self.config["tiles"]["labels"]
                and first and first["input_size"][0] * first["input_size"][1] > self.config["max_pixels"]):
            tile_records, tile_text = self.tiles(target, pdf_path)
            row["attempts"] += tile_records
            if tile_text is not None:
                chosen = ({"mode": "tiles", "prompt": prompt_for(target["label"], self.config)}, tile_text)
        if chosen is not None:
            record, text = chosen
            row.update(status=ACCEPTED, mode=record["mode"], content=text, content_sha256=digest(text.encode("utf-8")),
                       accepted_prompt=record.get("prompt"), accepted_engine=record.get("engine"))
        else:
            row["status"] = UNRESOLVED if "generation_limit" in target["targets"] else KEPT
        return row


def rerecognize(input_run: Path, config: dict, context: dict, counter: TokenCounter, model) -> dict:
    """대상 블록을 다시 인식해 새 폴더에 저장하고 요약을 반환한다."""
    started = perf_counter()
    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
    output = context["paths"]["output_root"] / f"rerecognition_{SUPPORTED_PARSER}_{stamp}"
    (output / CROPS_DIRECTORY).mkdir(parents=True, exist_ok=False)
    model_dir = context["paths"]["model_dir"]
    factor = resize_factor(model_dir)
    write_json(output / RUN_FILE, {
        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
        "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE),
        "model": {**config["model"], "resolved_model_dir": str(model_dir), "files": model_files(model_dir),
                  "resize_factor": factor},
        # PP-OCR 시도에 쓰는 모델 폴더의 파일 해시다. 실제로 불렀는지는 blocks.jsonl의 시도 기록(engine)으로 본다.
        "text_ocr": {name: model_files(context["paths"]["text_ocr_root"] / name)
                     for name in (config["text_ocr"]["text_detection_model_name"],
                                  config["text_ocr"]["text_recognition_model_name"],
                                  config["text_ocr"]["textline_orientation_model_name"])
                     if (context["paths"]["text_ocr_root"] / name).is_dir()},
        "tokenizer": counter.record, "quality_rule_version": RULE_VERSION, "quality_checks": LIMITS_RECORD,
        "code_sha256": code_hashes(), "environment": environment()})

    runner = Runner(model, counter, config, output, factor, text_ocr_loader=lambda: load_text_ocr(config))
    rows = []
    for target in find_targets(input_run, config, counter):
        if target["skip"] is not None:
            rows.append({**target, "id_origin": "project_generated", "attempts": [],
                         "status": SKIPPED if "generation_limit" in target["targets"] else KEPT,
                         "mode": None, "content": None, "content_sha256": None})
            continue
        pdf_path = input_run / document_path(target["document_id"], SOURCE_PDF_FILE)
        if file_hash(pdf_path) != target["source_sha256"]:
            raise ValueError(f"원본 PDF 사본의 해시가 페이지 기록과 다릅니다: {pdf_path}")
        rows.append(runner.run(target, pdf_path))

    write_jsonl(output / BLOCKS_FILE, rows)
    counts = {status: sum(r["status"] == status for r in rows) for status in (ACCEPTED, UNRESOLVED, SKIPPED, KEPT)}
    by_target = {}
    for row in rows:
        for rule in row["targets"]:
            by_target.setdefault(rule, {}).setdefault(row["status"], 0)
            by_target[rule][row["status"]] += 1
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed",
               "finished_at_utc": datetime.now(timezone.utc).isoformat(),
               "elapsed_seconds": perf_counter() - started, "input_run": str(input_run), "output_dir": str(output),
               "targets": len(rows), **counts, "by_target": by_target,
               "blocks": [{"element_id": r["element_id"], "label": r["label"], "targets": r["targets"],
                           "status": r["status"], "mode": r["mode"], "original_tokens": r["original"]["tokens"],
                           "attempts": [{k: a.get(k) for k in ("mode", "prompt", "engine", "dpi", "output_tokens",
                                                               "ended_before_limit", "findings", "target_grades", "skipped",
                                                               "accepted")}
                                        for a in r["attempts"]]} for r in rows]}
    write_json(output / SUMMARY_FILE, summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="VL 문제 신호 블록의 조건을 바꾼 재인식")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="재인식 설정 JSON")
    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 VL 파싱 실행 폴더")
    cli.add_argument("--check", action="store_true", help="설정·입력·대상 확인만. 모델 로딩·파일 생성 없음")
    options = cli.parse_args(argv)
    try:
        config, context = load_config(options.config)
        if options.input_run:
            context["paths"]["input_run"] = options.input_run.resolve()
            config = {**config, "input_run": str(context["paths"]["input_run"])}
        input_run = context["paths"]["input_run"]
        parser = read_json(input_run / RUN_FILE).get("parser")
        if parser != SUPPORTED_PARSER:
            raise ValueError(f"VL 파싱 실행만 처리합니다(입력 parser={parser!r}).")
        counter = TokenCounter(context["paths"]["model_dir"] / TOKENIZER_FILE)
        if options.check:
            targets = find_targets(input_run, config, counter)
            print(json.dumps({"status": "configuration_valid", "input_run": str(input_run),
                              "targets": [{k: t[k] for k in ("element_id", "label", "targets", "skip")}
                                          | {"original_tokens": t["original"]["tokens"],
                                             "plan": [(s.get("prompt") or s.get("engine"), s["dpi"]) for s in t["plan"]]}
                                          for t in targets]},
                             ensure_ascii=False, indent=2))
            return 0
        model = load_model(config, context["paths"]["model_dir"])
        summary = rerecognize(input_run, config, context, counter, model)
        print(json.dumps({k: summary[k] for k in ("output_dir", "targets", ACCEPTED, UNRESOLVED, SKIPPED, KEPT)},
                         ensure_ascii=False))
        return 0 if not summary[UNRESOLVED] else 1
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.exit(2, f"재인식 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
