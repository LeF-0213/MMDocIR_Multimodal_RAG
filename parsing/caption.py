"""끝난 파싱 실행의 그림·차트 블록마다 범용 VLM으로 그림 설명을 만들어 파생 블록으로 저장하는 후처리 단계다.

전체 위치: PDF → 파싱(outputs/parsing_*) → 그림 설명〔현재〕(outputs/caption_<파서>_*) → 청킹 → 임베딩
입력: configs/caption.json(입력 실행·대상 라벨·모델·revision·프롬프트·렌더링 DPI·입력 픽셀 범위·최대 생성 길이·근거 검사 기준),
      입력 실행의 selection.json·페이지 JSON(원시 OCR 줄·텍스트층)·documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본, sha256 확인),
      설정하면 인식기 일치 기록(outputs/ocr_agreement_*, 믿지 않는 OCR 줄을 근거에서 뺌).
출력: 새 폴더 outputs/caption_<파서>_<UTC 시각>/
  run.json      설정 내용·해시, 입력 실행 run.json 해시, 모델 ID·revision, 코드 해시, 환경
  blocks.jsonl  채택한 설명마다 add 한 줄. 보강(enrich.py)과 같은 형식이라 청킹이 enrichment_runs로 읽는다.
  attempts.jsonl 대상 블록마다 한 줄. 입력 크기·출력 토큰 수·시간·채택 여부와 사유(채택하지 않은 블록도 남긴다)
  crops/        모델에 넣은 영역 이미지(RGB PNG). 설명과 원본 그림을 눈으로 대조하는 용도
  resumes.jsonl 이어 한 시각·끝난 대상 수·코드 해시(--resume으로 이어 했을 때만, common/resume.py)
  summary.json  대상·채택·거절 수와 경과 시간
--resume <출력 폴더>는 도중에 멈춘 실행에서 attempts.jsonl에 없는 대상만 이어서 설명한다.

왜 필요한가(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 6절, P-09)
- OCR·PaddleOCR-VL은 그림 속 글자만 옮긴다. 아이콘(전원 버튼), 사진, 도식의 뜻은 글로 나오지 않는다.
- 페이지 이미지 임베딩(Qwen3-VL-Embedding-2B)은 질의와 그림을 같은 공간에서 비교할 뿐 글을 만들지 않는다.
  텍스트 채널에서 그림 내용을 찾으려면 그림을 설명한 글이 필요하다.
- 비교 실험용이다. 설명 청크를 넣은 검색과 넣지 않은 검색, 데이터셋이 제공한 vlm_text를 넣은 검색을 같은 질의로 비교한다
  (데이터셋 vlm_text 가져오기는 배포 파일을 확인한 뒤 구현한다. 이 모듈에는 없다).

출력 블록(add 행의 block)
- label: 설정 block_label(청킹 라벨 역할에서 그림으로 다룰 라벨). content_origin: vlm_generated(모델이 만든 글, 원문 아님).
- bbox_pdf_points·bbox_image_pixels는 null이다. 설명은 페이지 위 글자가 아니라 그림 전체에 대한 글이라 위치가 없다.
  청킹은 위치 없는 블록을 캡션 연결·제목 위치 보정 대상으로 보지 않으므로, 원래 그림 청크의 캡션을 빼앗지 않는다.
  설명한 그림의 요소 ID와 영역은 visual_element_id·described_bbox_pdf_points에 둔다.
- 원래 그림 블록 내용은 바꾸지 않는다. 설명 청크는 그림 청크와 따로 생긴다(기존 청크를 그대로 두고 더하기만 하는 비교).

틀리거나 지어낸 설명을 줄이는 방법(2026-11-22 원인 분석, docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 6절)
- 렌더링 해상도: 그림 아래 래스터 그림의 원본 해상도가 dpi보다 높으면 그 해상도로(max_dpi 이하), 래스터가 없는 벡터 그림은
  max_dpi로 렌더링한다. 144 DPI로 넣은 NASA p6(원본 204 DPI)은 연도를 1980으로 잘못 읽었고 원본 해상도에서는 1975로 읽었다.
  모델에 들어가는 픽셀 수는 min_pixels~max_pixels로 다시 맞춰진다.
- 그림 안 글자 제공: 그림 영역 안 OCR 줄(인식기 일치 판정을 통과한 줄)과 텍스트층 줄을 프롬프트의 {visible_text} 자리에 넣는다.
  페이지 전체 글을 넣으면 그림에 없는 항목을 빌려 썼다(UHD p8 "Zoom"). 그래서 그림 영역 글자만 준다.
- 정해진 칸 출력: {"figure_type", "visible_text": [...], "description"} JSON으로 받는다. 형식이 틀리면 채택하지 않는다.
- 근거 검사(grounding): visible_text 항목은 그림 영역 글자에서 grounding.min_similarity 이상으로 찾아야 남긴다.
  description은 문장마다 확인할 말(숫자, 한중일 글자열, 문장 첫 단어가 아닌 대문자 단어, 따옴표 안 글)을 뽑아 페이지 글자(OCR 줄·
  텍스트층)에 없는 말이 있으면 그 문장을 뺀다. 지어낸 말("1980", "Space Shuttle", "豊田鋼領")은 모두 페이지에 없었다.
  뺀 항목은 근거에 남긴다. 페이지에 있는 말로 짝을 잘못 맞춘 설명(어느 아이콘이 어느 기능인지)은 잡지 못한다.

채택: 출력이 비지 않고, 반복·길이 신호(설정 rejection_rules, quality_checks.content_findings)가 없고, JSON 형식이 맞고,
근거 검사 뒤 남은 내용이 있어야 한다. 최대 생성 길이에 닿은 출력은 JSON이 닫히지 않아 형식 오류가 된다.

실행 부작용: 처음 실행하면 모델 가중치(Qwen3-VL-2B-Instruct 약 4.3GB)를 Hugging Face 캐시에 내려받는다.
블록당 CPU 추론 수십 초~수 분. 입력 실행 폴더는 읽기만 하고 출력 폴더는 새로 만들며 덮어쓰지 않는다.
--check는 설정·입력·대상 목록만 출력하고 모델 로딩·다운로드·파일 생성을 하지 않는다.
"""

# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, importlib.metadata는 설치 버전, json은 JSONL,
# Path는 경로, platform·sys는 실행 환경, perf_counter는 경과 시간이다.
import argparse
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import platform
import sys
from time import perf_counter

# 외부 라이브러리: PIL(Pillow)은 렌더링 배열을 모델 입력 이미지와 crops/ PNG로 바꾼다.
from PIL import Image

# 표준 라이브러리: re는 문장 나누기와 확인할 말 뽑기에 쓴다.
import re

# 내부 모듈: common은 엄격한 JSON 읽기·배타적 저장·해시와 멈춘 실행 이어 하기(common.resume), pdf_source는 선정 목록 검증, result_store는 실행 폴더 규칙,
# quality_checks.content_findings는 출력의 반복·길이 신호(재인식과 같은 판정), rerecognize.render_region·raster_dpi는
# 원본 사본의 영역 렌더링과 영역 아래 래스터 그림 해상도(재인식과 같은 함수), enrich는 원시 OCR 줄·좌표 변환·인식기 일치 판정
# (보강과 같은 판정), ocr_agreement.best_substring·normalized는 글자 비교, peak_rss_kib는 최대 메모리, text_layer는 텍스트층 줄·숫자·한중일 판별이다.
import common
from common.files import digest, file_hash, read_json, write_json
from common.resume import announce_output, append_row, check_resume, read_rows, record_resume
from .enrich import agreement_tokens, load_agreement, ocr_lines, to_pdf
from .ocr_agreement import best_substring, normalized, peak_rss_kib
from .pdf_source import load_selection
from .quality_checks import CONTENT_RULES, LIMITS, LIMITS_RECORD, content_findings
from .rerecognize import raster_dpi, render_region
from .result_store import SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path, page_stem
from . import text_layer

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "caption.json"
CONFIG_SCHEMA = "project.caption.v2"
CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "labels", "block_label", "model", "prompt",
                           "dpi", "max_dpi", "raster_min_coverage", "min_pixels", "max_pixels", "max_new_tokens",
                           "rejection_rules", "ocr_agreement", "grounding"})
MODEL_FIELDS = frozenset({"repo_id", "revision", "device", "dtype", "quantization", "cpu_threads"})
# quantization: null이면 가중치를 dtype으로 올려 그대로 계산한다. "dynamic_int8"이면 선형 층(nn.Linear) 가중치를 int8로 바꾸고
# 활성값은 계산할 때마다 int8로 바꾼다(PyTorch 동적 양자화). 2026-12-02 메모리 부족(OOM kill) 대응으로 넣었다.
DYNAMIC_INT8 = "dynamic_int8"
QUANTIZATIONS = (None, DYNAMIC_INT8)
AGREEMENT_FIELDS = frozenset({"run", "min_similarity", "min_support"})
GROUNDING_FIELDS = frozenset({"min_similarity"})
# 프롬프트에서 그림 영역 글자를 넣을 자리와, 글자가 없을 때 넣는 말이다.
VISIBLE_TEXT_SLOT, NO_VISIBLE_TEXT = "{visible_text}", "(none)"
OUTPUT_KEYS = ("figure_type", "visible_text", "description")
# 행의 규칙 이름과 블록 출처 표시다. 청킹·검색 결과에서 모델이 만든 글을 원문과 구분하는 데 쓴다.
RULE, CONTENT_ORIGIN = "vlm_caption", "vlm_generated"
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, BLOCKS_FILE, ATTEMPTS_FILE, SUMMARY_FILE, CROPS_DIRECTORY = (
    "run.json", "blocks.jsonl", "attempts.jsonl", "summary.json", "crops")
RECORDED_PACKAGES = ("transformers", "torch", "pymupdf", "pillow", "huggingface_hub")
ACCEPTED, EMPTY, REJECTED, MODEL_ERROR = "accepted", "empty_output", "rejected_by_rules", "model_error"
# 채택 행(blocks.jsonl)의 evidence에 시도 기록(attempts.jsonl)에서 옮기는 필드다. 이어 하기에서 빠진 채택 행을 다시 만들 때도 쓴다.
EVIDENCE_FIELDS = ("crop", "crop_size", "dpi", "findings", "visible_text_given", "grounding", "input_tokens", "output_tokens",
                   "image_grid_thw", "reached_max_new_tokens", "seconds")
INVALID_FORMAT, EMPTY_AFTER_GROUNDING = "invalid_format", "empty_after_grounding"
# 확인할 말: 숫자, 한중일 글자열, 따옴표 안 글, 대문자가 든 영문 단어(문장 첫 단어 제외)다.
# 따옴표는 큰따옴표와 낫표만 본다. 작은따옴표는 소유격·축약(Toyota's)의 아포스트로피와 구분할 수 없다.
QUOTED = re.compile(r"[\"“”「」『』]([^\"“”「」『』]{2,})[\"“”「」『』]")
CAPITALIZED = re.compile(r"\b[A-Za-z]*[A-Z][A-Za-z0-9]*\b")
SENTENCE_END = re.compile(r"(?<=[.!?。])\s+")


def check_quantization(settings: dict, name: str) -> None:
    """quantization 값을 모델 로딩 전에 확인한다. 인식기 일치 단계(ocr_agreement)의 vlm 설정도 이 함수로 확인한다.

    dynamic_int8은 CPU 전용(PyTorch fbgemm 커널)이고, int8 선형 층이 float32 입력을 받으므로 나머지 층도 float32로 계산해야 한다.
    """
    if settings["quantization"] not in QUANTIZATIONS:
        raise ValueError(f"{name}.quantization은 {QUANTIZATIONS} 중 하나여야 합니다.")
    if settings["quantization"] == DYNAMIC_INT8 and (settings["device"] != "cpu" or settings["dtype"] != "float32"):
        raise ValueError(f"{name}.quantization이 {DYNAMIC_INT8}이면 device는 cpu, dtype은 float32여야 합니다.")


def quantize_linear_int8(model, torch) -> int:
    """model의 선형 층(nn.Linear)을 하나씩 int8 동적 양자화 층으로 바꾸고 나머지 층을 float32로 바꾼다. 바꾼 층 수를 돌려준다.

    - 층 하나씩 바꾸는 이유: 원본 가중치(bfloat16, 약 4.3GB)를 모델 전체 float32(약 8.5GB)로 올린 뒤 바꾸면 그 순간 메모리가
      다시 한도에 닿는다. 층마다 float32로 바꾼 즉시 int8로 바꾸면 float32 사본은 층 하나 크기만 잠깐 생긴다.
    - per_channel_dynamic_qconfig: 출력 채널(가중치 행)마다 배율을 따로 둔다. 층 전체에 배율 하나를 쓰는 방식보다 오차가 작다.
    - torch.ao.nn.quantized.dynamic.Linear: 가중치는 int8로 저장하고, 입력(활성값)은 계산할 때마다 그 값의 범위로 int8로 바꾼다.
      PyTorch가 이 API(양자화 전용 자료형 qint8)를 제거 예정으로 표시했다(이슈 #184982). torch 2.15에서는 경고만 내고 동작한다.
    - 임베딩·정규화·합성곱 층은 바꾸지 않고 float32로 계산한다. 임베딩과 가중치를 공유하는 출력 층(lm_head)은 int8 사본을 따로 갖는다.
    """
    # 외부 라이브러리: torch.ao는 PyTorch의 양자화 모듈이다. 처음 쓸 때 가져온다.
    from torch.ao.nn.quantized.dynamic import Linear as DynamicInt8Linear
    from torch.ao.quantization import per_channel_dynamic_qconfig
    # 선형 층을 가진 부모 모듈만 모은다. model.modules()는 선형 층 자신도 내놓으므로 그 목록을 그대로 들고 돌면 바꾼 원래 층이
    # 함수가 끝날 때까지 float32로 남아, 끝 무렵에는 모든 선형 층의 float32 사본이 한꺼번에 메모리에 있게 된다.
    parents = [module for module in model.modules()
               if any(type(child) is torch.nn.Linear for child in module.children())]
    count = 0
    for module in parents:
        for child_name in [name for name, child in module.named_children() if type(child) is torch.nn.Linear]:
            child = getattr(module, child_name).float()
            child.qconfig = per_channel_dynamic_qconfig
            setattr(module, child_name, DynamicInt8Linear.from_float(child))
            del child  # 원래 층의 마지막 참조를 끊어 float32 가중치를 바로 돌려준다.
            count += 1
    model.float()
    return count


def load_config(path: Path) -> tuple[dict, dict]:
    """설정 오타·잘못된 값을 모델 로딩 전에 거부하고 상대 경로를 설정 파일 기준으로 푼다."""
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"그림 설명 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    if not isinstance(config["model"], dict) or set(config["model"]) != MODEL_FIELDS:
        raise ValueError(f"model 필드를 확인하세요: {sorted(MODEL_FIELDS)}")
    check_quantization(config["model"], "model")
    if not all(isinstance(config["model"][k], str) and config["model"][k].strip()
               for k in ("repo_id", "revision", "device", "dtype")):
        raise ValueError("model의 repo_id·revision·device·dtype은 비어 있지 않은 문자열이어야 합니다.")
    for key in ("dpi", "min_pixels", "max_pixels", "max_new_tokens"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
    if type(config["model"]["cpu_threads"]) is not int or config["model"]["cpu_threads"] < 1:
        raise ValueError("model.cpu_threads는 1 이상의 정수여야 합니다.")
    if config["min_pixels"] > config["max_pixels"]:
        raise ValueError("min_pixels는 max_pixels보다 클 수 없습니다.")
    if type(config["max_dpi"]) is not int or config["max_dpi"] < config["dpi"]:
        raise ValueError("max_dpi는 dpi 이상의 정수여야 합니다.")
    if not isinstance(config["raster_min_coverage"], (int, float)) or not 0 <= config["raster_min_coverage"] <= 1:
        raise ValueError("raster_min_coverage는 0 이상 1 이하의 수여야 합니다.")
    agreement, grounding = config["ocr_agreement"], config["grounding"]
    if not isinstance(agreement, dict) or set(agreement) != AGREEMENT_FIELDS:
        raise ValueError(f"ocr_agreement 필드를 확인하세요: {sorted(AGREEMENT_FIELDS)}")
    if agreement["run"] is not None and not isinstance(agreement["run"], str):
        raise ValueError("ocr_agreement.run은 인식기 일치 실행 폴더 경로나 null이어야 합니다.")
    if not isinstance(grounding, dict) or set(grounding) != GROUNDING_FIELDS:
        raise ValueError(f"grounding 필드를 확인하세요: {sorted(GROUNDING_FIELDS)}")
    for value in (agreement["min_similarity"], grounding["min_similarity"]):
        if not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError("min_similarity는 0 이상 1 이하의 수여야 합니다.")
    if type(agreement["min_support"]) is not int or agreement["min_support"] < 1:
        raise ValueError("ocr_agreement.min_support는 1 이상의 정수여야 합니다.")
    for key in ("labels", "rejection_rules"):
        if not isinstance(config[key], list) or not all(isinstance(v, str) for v in config[key]):
            raise ValueError(f"{key}는 문자열 목록이어야 합니다.")
    if not config["labels"]:
        raise ValueError("labels에는 대상 라벨이 하나 이상 필요합니다.")
    # 철자가 틀린 규칙 이름은 어떤 신호와도 맞지 않아 그 거절이 조용히 꺼진다. 반복·길이 신호 이름만 받는다.
    if not set(config["rejection_rules"]) <= CONTENT_RULES:
        raise ValueError(f"rejection_rules는 {sorted(CONTENT_RULES)} 중에서 고른 목록이어야 합니다.")
    for key in ("prompt", "block_label"):
        if not isinstance(config[key], str) or not config[key].strip():
            raise ValueError(f"{key}는 비어 있지 않은 문자열이어야 합니다.")
    if VISIBLE_TEXT_SLOT not in config["prompt"]:
        raise ValueError(f"prompt에 그림 영역 글자를 넣을 자리 {VISIBLE_TEXT_SLOT}가 필요합니다.")
    base = path.parent
    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve(),
             "ocr_agreement_run": (base / agreement["run"]).resolve() if agreement["run"] else None}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def find_targets(input_run: Path, labels: list[str]) -> list[dict]:
    """선정 페이지의 대상 라벨 블록이다. 영역(PDF point)이 없는 블록은 렌더링할 수 없어 사유와 함께 건너뛴다.

    반환: [{"page_json", "page_json_sha256", "record", "block", "skip"}]. skip이 None이 아니면 처리하지 않는다.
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
            page_hash = file_hash(path)
            for block in (record.get("parsing") or {}).get("blocks", []):
                if block["label"] not in labels:
                    continue
                box = block.get("bbox_pdf_points")
                skip = None if isinstance(box, list) and len(box) == 4 and box[2] > box[0] and box[3] > box[1] \
                    else "no_pdf_region"
                targets.append({"page_json": path.relative_to(input_run).as_posix(), "page_json_sha256": page_hash,
                                "record": record, "block": block, "skip": skip})
    return targets


def judge(text: str, label: str, rules: list[str]) -> tuple[str, list[str]]:
    """출력의 채택 상태와 걸린 신호다. 빈 출력은 empty_output, 설정한 반복·길이 신호가 있으면 rejected_by_rules다."""
    if not text.strip():
        return EMPTY, []
    found = [rule for rule, _ in content_findings(text, label) if rule in rules]
    return (REJECTED if found else ACCEPTED), found


def page_evidence(record: dict, agreement: dict | None, settings: dict) -> list[dict]:
    """페이지의 근거 글자 줄이다. 반환: [{"text", "box_pdf", "origin"}]. origin은 ocr 또는 text_layer다.

    OCR 줄은 Structure 원시 결과의 페이지 OCR 줄이다. 인식기 일치 기록(agreement, {줄 index: 행})이 있으면 보강과 같은 판정
    (enrich.agreement_tokens)으로 믿지 않는 줄을 뺀다. 텍스트층 줄은 원문 글자라 그대로 넣는다.
    """
    raw = ((record.get("parsing") or {}).get("raw") or {}).get("res") or {}
    matrix = (record.get("render") or {}).get("pixel_to_pdf_matrix")
    lines = ocr_lines(raw) if matrix else []
    words = text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if text_layer.has_text_layer(record) else []
    if agreement is not None and lines:
        lines, _ = agreement_tokens(lines, agreement, words, matrix, settings)
    found = [{"text": l["text"], "box_pdf": to_pdf(l["box"], matrix), "origin": "ocr"} for l in lines]
    if text_layer.has_text_layer(record):
        found += [{"text": l["text"], "box_pdf": l["bbox"], "origin": "text_layer"} for l in text_layer.text_lines(record)]
    return found


def region_text(evidence: list[dict], box_pdf: list) -> list[str]:
    """근거 줄 중 중심이 그림 영역 안에 있는 줄의 글자다. 같은 글자가 OCR과 텍스트층에 모두 있으면 한 번만 넣는다."""
    seen, texts = set(), []
    for line in evidence:
        key = normalized(line["text"])
        if key and key not in seen and text_layer.center_inside(line["box_pdf"], box_pdf):
            seen.add(key)
            texts.append(line["text"].strip())
    return texts


def caption_dpi(record: dict, box_pdf: list, config: dict) -> int:
    """그림을 렌더링할 DPI다. 래스터 그림이면 max(dpi, min(원본 해상도, max_dpi)), 래스터가 없는 벡터 그림이면 max_dpi다."""
    native = raster_dpi(record, box_pdf, config["raster_min_coverage"])
    if native is None:
        return config["max_dpi"]
    return max(config["dpi"], min(int(round(native)), config["max_dpi"]))


def parse_output(text: str) -> dict | None:
    """모델 출력에서 첫 JSON 객체를 꺼낸다. 형식(OUTPUT_KEYS, visible_text는 문자열 목록)이 틀리면 None이다."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    if (not isinstance(value, dict) or set(value) != set(OUTPUT_KEYS) or not isinstance(value["figure_type"], str)
            or not isinstance(value["description"], str) or not isinstance(value["visible_text"], list)
            or not all(isinstance(item, str) for item in value["visible_text"])):
        return None
    return value


def check_terms(sentence: str) -> list[str]:
    """문장에서 페이지에 있는지 확인할 말이다. 숫자, 한중일 글자열, 따옴표 안 글, 대문자가 든 영문 단어(문장 첫 단어 제외)."""
    terms = list(text_layer.numbers(sentence))
    run = ""
    for character in sentence + " ":
        if text_layer.is_cjk(character):
            run += character
        elif run:
            terms.append(run)
            run = ""
    terms += QUOTED.findall(sentence)
    words = CAPITALIZED.findall(sentence)
    first = re.match(r"\W*([A-Za-z0-9]+)", sentence)
    terms += [w for i, w in enumerate(words) if not (i == 0 and first and first.group(1) == w)]
    return terms


def present(term: str, page_text: str, page_words: set, page_numbers: set) -> bool:
    """확인할 말이 페이지 글자에 있는지다.

    숫자는 숫자 토큰으로 본다. 한중일 글자가 든 말은 단어 경계가 없어 정규화한 글자열 포함으로 본다.
    나머지는 단어 토큰(text_layer.word_tokens, 대소문자 무시)이 모두 페이지 단어에 있어야 한다. 문장부호 차이("User,")는 무시된다.
    """
    if text_layer.numbers(term) == [term]:
        return term in page_numbers
    if any(text_layer.is_cjk(ch) for ch in term):
        return normalized(term) in page_text
    return all(word in page_words for word in text_layer.word_tokens(term))


def ground(output: dict, visible: list[str], evidence: list[dict], settings: dict) -> dict:
    """근거 검사 결과다. 반환: {"figure_type", "visible_text", "description", "removed_visible_text", "removed_sentences",
    "terms", "unverified_terms"}. terms·unverified_terms는 원래 출력에서 확인한 말과 페이지에 없던 말의 수다.
    """
    region = "\n".join(visible)
    kept_visible, removed_visible = [], []
    for item in output["visible_text"]:
        if item.strip() and region and best_substring(item, region)[0] >= settings["min_similarity"]:
            kept_visible.append(item.strip())
        elif item.strip():
            removed_visible.append(item)
    page_text = normalized(" ".join(line["text"] for line in evidence))
    page_words = {w for line in evidence for w in text_layer.word_tokens(line["text"])}
    page_numbers = {n for line in evidence for n in text_layer.numbers(line["text"])}
    kept, removed, terms, unverified = [], [], 0, 0
    for sentence in SENTENCE_END.split(output["description"].strip()):
        if not sentence:
            continue
        found = check_terms(sentence)
        missing = [t for t in found if not present(t, page_text, page_words, page_numbers)]
        terms += len(found)
        unverified += len(missing)
        if missing:
            removed.append({"sentence": sentence, "missing": missing})
        else:
            kept.append(sentence)
    return {"figure_type": output["figure_type"].strip(), "visible_text": kept_visible, "description": " ".join(kept),
            "removed_visible_text": removed_visible, "removed_sentences": removed,
            "terms": terms + len(output["visible_text"]), "unverified_terms": unverified + len(removed_visible)}


def caption_content(grounded: dict) -> str:
    """청크에 넣을 설명 글이다. 근거 검사를 통과한 칸만 잇는다. 남은 글자 칸·설명이 없으면 빈 글이다."""
    parts = []
    if grounded["visible_text"]:
        parts.append("Visible text: " + "; ".join(grounded["visible_text"]) + ".")
    if grounded["description"]:
        parts.append(grounded["description"])
    if parts and grounded["figure_type"]:
        parts.insert(0, f"Figure type: {grounded['figure_type']}.")
    return " ".join(parts)


def caption_row(target: dict, text: str, index: int, block_label: str, evidence: dict) -> dict:
    """채택한 설명의 add 행이다. 보강 행과 같은 필드라 청킹(chunking/run.py add_enrichment_row)이 그대로 읽는다."""
    record, block = target["record"], target["block"]
    source = (record.get("parsing") or {}).get("source")
    return {"page_id": record["page_id"], "page_json": target["page_json"], "page_json_sha256": target["page_json_sha256"],
            "id_origin": "project_generated", "kind": "add", "rule": RULE, "after_element_id": block["element_id"],
            "block": {"element_id": f"{record['page_id']}:{source}:derived:{RULE}:{index}", "label": block_label,
                      "content": text, "bbox_image_pixels": None, "bbox_pdf_points": None,
                      "content_origin": CONTENT_ORIGIN, "visual_element_id": block["element_id"],
                      "visual_label": block["label"], "described_bbox_pdf_points": block["bbox_pdf_points"]},
            "evidence": evidence}


class CaptionModel:
    """Qwen3-VL Instruct 모델로 그림 한 장의 설명을 만든다. transformers·torch는 처음 쓸 때 불러온다(--check·테스트는 불러오지 않는다)."""

    def __init__(self, config: dict):
        # 외부 라이브러리: torch는 추론 스레드 수·자료형, transformers는 Qwen3-VL 모델(Qwen3VLForConditionalGeneration)과
        # 이미지·채팅 형식 전처리(AutoProcessor)다. 공식 모델 카드의 사용 방식과 같은 클래스다.
        import torch
        from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

        settings = config["model"]
        torch.set_num_threads(settings["cpu_threads"])
        self.torch = torch
        self.config = config
        # revision은 커밋 해시로 고정한다. 같은 모델 ID라도 가중치·채팅 형식이 바뀌면 설명이 달라진다.
        self.processor = AutoProcessor.from_pretrained(settings["repo_id"], revision=settings["revision"])
        quantize = settings["quantization"] == DYNAMIC_INT8
        # 양자화할 때는 배포된 자료형 그대로("auto", 이 모델은 bfloat16) 올린 뒤 층마다 바꾼다(quantize_linear_int8).
        self.model = Qwen3VLForConditionalGeneration.from_pretrained(
            settings["repo_id"], revision=settings["revision"], dtype="auto" if quantize else getattr(torch, settings["dtype"]))
        self.quantized_layers = quantize_linear_int8(self.model, torch) if quantize else 0
        self.model.to(settings["device"]).eval()
        # 끝 토큰 ID다. 생성 설정에 하나(int) 또는 여럿(list)으로 들어 있다.
        eos = self.model.generation_config.eos_token_id
        self.eos = {eos} if isinstance(eos, int) else set(eos or [])

    def describe(self, image: Image.Image, prompt: str, stop=None) -> dict:
        """설명 글과 입력·출력 크기다. 탐욕 디코딩(do_sample=False)이라 같은 입력이면 같은 출력이다.

        stop은 지금까지 생성한 글을 받아 True면 생성을 멈추는 함수다(인식기 일치의 반복 멈춤). 줄바꿈 토큰이 나올 때만 부른다.
        캡션 단계는 넘기지 않는다.
        """
        criteria = None
        if stop is not None:
            # transformers.StoppingCriteria는 생성 한 걸음마다 불려 True면 생성을 멈춘다. 처음 쓸 때 가져온다.
            from transformers import StoppingCriteria, StoppingCriteriaList
            torch, processor = self.torch, self.processor

            class TextStop(StoppingCriteria):
                def __init__(self, start: int):
                    self.start, self.hit = start, False

                def __call__(self, input_ids, scores, **kwargs):
                    if "\n" in processor.decode(input_ids[0, -1:]):
                        self.hit = bool(stop(processor.decode(input_ids[0, self.start:], skip_special_tokens=True)))
                    return torch.full((input_ids.shape[0],), self.hit, dtype=torch.bool, device=input_ids.device)
        messages = [{"role": "user", "content": [{"type": "image", "image": image},
                                                 {"type": "text", "text": prompt}]}]
        # size: 모델이 보는 이미지 픽셀 수 범위(shortest_edge=최소, longest_edge=최대 픽셀 수). 범위 밖이면 비율을 지켜 크기를 바꾼다.
        # 설치된 transformers 5.x는 processor_kwargs로 넘겨야 적용된다(apply_chat_template의 다른 인자는 무시된다).
        inputs = self.processor.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt",
            processor_kwargs={"size": {"shortest_edge": self.config["min_pixels"],
                                       "longest_edge": self.config["max_pixels"]}})
        inputs = inputs.to(self.config["model"]["device"])
        extra = {}
        if stop is not None:
            criteria = TextStop(inputs["input_ids"].shape[1])
            extra["stopping_criteria"] = StoppingCriteriaList([criteria])
        started = perf_counter()
        with self.torch.inference_mode():
            output = self.model.generate(**inputs, max_new_tokens=self.config["max_new_tokens"], do_sample=False, **extra)
        generated = output[0, inputs["input_ids"].shape[1]:].tolist()
        text = self.processor.decode(generated, skip_special_tokens=True).strip()
        return {"text": text, "input_tokens": int(inputs["input_ids"].shape[1]),
                "output_tokens": len(generated), "image_grid_thw": inputs["image_grid_thw"][0].tolist(),
                # 끝 토큰 없이 최대 생성 길이에 닿았으면 설명이 잘렸을 수 있다.
                "reached_max_new_tokens": len(generated) >= self.config["max_new_tokens"]
                and not (generated and generated[-1] in self.eos),
                "stopped_by_repetition": bool(criteria and criteria.hit),
                "seconds": perf_counter() - started}


def code_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__).parent / name for name in ("caption.py", "rerecognize.py", "quality_checks.py", "text_layer.py",
                                                       "table_text_layer.py", "pdf_source.py", "result_store.py", "enrich.py",
                                                       "ocr_agreement.py")]
    files += sorted(Path(common.__file__).parent.glob("*.py"))
    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}


def environment() -> dict:
    packages = {}
    for name in RECORDED_PACKAGES:
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    return {"python": sys.version, "platform": platform.platform(), "packages": packages}


def resume_fields(input_run: Path, config: dict, context: dict, max_targets: int | None) -> dict:
    """이어 할 때 처음 실행의 run.json과 같아야 하는 필드다."""
    return {"config": config, "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE),
            "max_targets": max_targets,
            "ocr_agreement_run": (str(context["paths"]["ocr_agreement_run"])
                                  if context["paths"].get("ocr_agreement_run") else None)}


def caption_run(input_run: Path, config: dict, context: dict, model, max_targets: int | None = None,
                resume: Path | None = None) -> dict:
    """대상 블록을 차례로 렌더링·설명하고 새 출력 폴더에 저장한 뒤 요약을 반환한다. model은 describe(image)를 제공한다.

    resume에 도중에 멈춘 이 단계의 출력 폴더를 주면 새 폴더를 만들지 않고, attempts.jsonl에 없는 대상만 이어서 설명한다.
    모델 오류(model_error)로 끝난 대상도 다시 설명한다. 메모리 부족처럼 다시 하면 될 수 있는 오류이기 때문이다.
    설정·입력 실행·대상 수 제한·인식기 일치 기록이 처음 실행과 같아야 한다(common/resume.py).
    """
    started = perf_counter()
    parser = read_json(input_run / RUN_FILE)["parser"]
    expected = resume_fields(input_run, config, context, max_targets)
    if resume is None:
        stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
        output = context["paths"]["output_root"] / f"caption_{parser}_{stamp}"
        output.mkdir(parents=True, exist_ok=False)
        (output / CROPS_DIRECTORY).mkdir()
        write_json(output / RUN_FILE, {
            "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
            "config_path": context["path"], "config_sha256": context["sha256"],
            "prompt_sha256": digest(config["prompt"].encode("utf-8")), "input_parser": parser,
            "quality_checks": LIMITS_RECORD, "code_sha256": code_hashes(), "environment": environment(), **expected})
    else:
        output = Path(resume)
        check_resume(output, RUN_FILE, expected, [SUMMARY_FILE], required=(ATTEMPTS_FILE,))
        record_resume(output, [ATTEMPTS_FILE, BLOCKS_FILE],
                      lambda: {"targets": len({a["element_id"] for a in read_rows(output / ATTEMPTS_FILE)
                                               if a["status"] != MODEL_ERROR})}, code_hashes())
    targets = find_targets(input_run, config["labels"])
    if max_targets is not None:
        targets = targets[:max_targets]
    agreement, agreement_used = None, None
    if context["paths"].get("ocr_agreement_run"):
        agreement, agreement_used = load_agreement(input_run, context["paths"]["ocr_agreement_run"])
    evidence_cache = {}
    # 원본 사본 해시는 추론 전에 모두 확인한다. 몇 시간 추론한 뒤 다른 PDF임을 알고 멈추지 않기 위해서다.
    checked = {}
    for target in targets:
        record = target["record"]
        pdf_path = input_run / document_path(record["document_id"], SOURCE_PDF_FILE)
        if target["skip"]:
            continue
        if pdf_path not in checked:
            checked[pdf_path] = file_hash(pdf_path)
        if checked[pdf_path] != record["source_sha256"]:
            raise ValueError(f"원본 사본의 sha256이 페이지 JSON과 다릅니다: {pdf_path}")
    # 이어 할 때는 이미 쓴 시도·채택 행을 읽어 둔다. 시도 행은 채택 행보다 먼저 쓰므로, 두 줄 사이에서 멈췄으면 마지막 채택
    # 시도에 채택 행이 없다. 그 행은 시도 기록(근거 검사 결과·evidence)에서 같은 함수로 다시 만든다.
    attempts = read_rows(output / ATTEMPTS_FILE)
    rows = read_rows(output / BLOCKS_FILE)
    done = {attempt["element_id"] for attempt in attempts if attempt["status"] != MODEL_ERROR}
    rows_missing = ([a for a in attempts if a["status"] == ACCEPTED][len(rows):])
    if len(rows_missing) > 1:
        raise ValueError(f"채택 시도와 채택 행 수가 둘 이상 어긋납니다. 이어 하지 않습니다: {output}")
    # 결과는 블록마다 바로 한 줄씩 쓴다. 중간에 멈춰도 그때까지 만든 설명과 시도 기록이 남는다(summary.json은 끝까지 간 실행에만 있다).
    with (output / BLOCKS_FILE).open("a", encoding="utf-8") as blocks_out, \
            (output / ATTEMPTS_FILE).open("a", encoding="utf-8") as attempts_out:
        # 이어 하기에 필요한 attempts.jsonl이 생긴 뒤에 폴더를 알린다. 그 전에 멈춘 폴더는 이어 할 수 없어 다음 실행이 새로 시작한다.
        announce_output(output)
        write = append_row
        for attempt in rows_missing:
            target = next(t for t in targets if t["block"]["element_id"] == attempt["element_id"])
            rows.append(caption_row(target, caption_content(attempt["grounding"]), len(rows), config["block_label"],
                                    {k: attempt[k] for k in EVIDENCE_FIELDS}))
            write(blocks_out, rows[-1])

        for index, target in enumerate(targets):
            record, block = target["record"], target["block"]
            if block["element_id"] in done:
                continue
            attempt = {"element_id": block["element_id"], "page_json": target["page_json"], "label": block["label"]}
            if target["skip"]:
                attempts.append({**attempt, "status": target["skip"]})
                write(attempts_out, attempts[-1])
                continue
            pdf_path = input_run / document_path(record["document_id"], SOURCE_PDF_FILE)
            if target["page_json"] not in evidence_cache:
                entry = (agreement or {}).get(target["page_json"])
                if entry is not None and entry["sha256"] != target["page_json_sha256"]:
                    raise ValueError(f"인식기 일치 기록의 페이지 JSON 해시가 다릅니다: {target['page_json']}")
                found = None if agreement is None else (entry["lines"] if entry else {})
                evidence_cache[target["page_json"]] = page_evidence(record, found, config["ocr_agreement"])
            evidence_lines = evidence_cache[target["page_json"]]
            visible = region_text(evidence_lines, block["bbox_pdf_points"])
            prompt = config["prompt"].replace(VISIBLE_TEXT_SLOT, "\n".join(visible) if visible else NO_VISIBLE_TEXT)
            dpi = caption_dpi(record, block["bbox_pdf_points"], config)
            image = Image.fromarray(render_region(pdf_path, record["page_index"], block["bbox_pdf_points"], dpi))
            crop = f"{CROPS_DIRECTORY}/{index:04d}.png"
            image.save(output / crop)
            try:
                result = model.describe(image, prompt)
            except RuntimeError as exc:
                # 메모리 부족 같은 추론 오류는 그 블록만 기록하고 다음 블록으로 간다(torch는 이런 오류를 RuntimeError로 낸다).
                attempts.append({**attempt, "status": MODEL_ERROR, "crop": crop, "error": f"{type(exc).__name__}: {exc}",
                                 "peak_rss_kib": peak_rss_kib()})
                write(attempts_out, attempts[-1])
                continue
            status, findings = judge(result["text"], block["label"], config["rejection_rules"])
            grounded, content = None, ""
            if status == ACCEPTED:
                parsed = parse_output(result["text"])
                if parsed is None:
                    status = INVALID_FORMAT
                else:
                    grounded = ground(parsed, visible, evidence_lines, config["grounding"])
                    content = caption_content(grounded)
                    status = ACCEPTED if content else EMPTY_AFTER_GROUNDING
            evidence = {"crop": crop, "crop_size": list(image.size), "dpi": dpi, "findings": findings,
                        "visible_text_given": visible, "grounding": grounded,
                        **{k: result[k] for k in ("input_tokens", "output_tokens", "image_grid_thw",
                                                  "reached_max_new_tokens", "seconds")}}
            # peak_rss_kib는 이 프로세스의 최대 메모리다(모델 로딩 포함). 채택 행(evidence)에는 넣지 않는다.
            attempts.append({**attempt, "status": status, "text": result["text"], **evidence, "peak_rss_kib": peak_rss_kib()})
            write(attempts_out, attempts[-1])
            if status == ACCEPTED:
                rows.append(caption_row(target, content, len(rows), config["block_label"], evidence))
                write(blocks_out, rows[-1])
            print(json.dumps({"element_id": block["element_id"], "status": status,
                              "output_tokens": result["output_tokens"], "seconds": round(result["seconds"], 1)},
                             ensure_ascii=False), flush=True)
    # 다시 설명한 대상은 시도 행이 둘 이상이다. 요약은 대상마다 마지막 시도로 센다(모델 시간은 모든 시도의 합).
    latest = list({attempt["element_id"]: attempt for attempt in attempts}.values())
    statuses = {}
    for attempt in latest:
        statuses[attempt["status"]] = statuses.get(attempt["status"], 0) + 1
    # 이어 한 실행의 elapsed_seconds는 마지막 실행 시간만이다. 모델 시간(model_seconds)은 시도 기록 전체의 합이다.
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run), "input_parser": parser,
               "output_dir": str(output), "resumed": resume is not None, "targets": len(targets), "accepted": len(rows), "by_status": statuses,
               "reached_max_new_tokens": sum(bool(a.get("reached_max_new_tokens")) for a in latest),
               "model_seconds": sum(a.get("seconds", 0.0) for a in attempts),
               # 모든 시도 중 최대 메모리(KiB)다. 이 기능 전에 만든 시도에는 값이 없어 None이 될 수 있다.
               "peak_rss_kib": max((a.get("peak_rss_kib") or 0 for a in attempts), default=0) or None,
               # 근거 검사(404쪽 파싱 기준 B4): 모델 출력에서 확인한 말 중 페이지(또는 그림 영역)에 없던 말의 수다.
               "grounding_terms": sum((a.get("grounding") or {}).get("terms", 0) for a in latest),
               "grounding_unverified_terms": sum((a.get("grounding") or {}).get("unverified_terms", 0) for a in latest),
               "ocr_agreement_run": agreement_used,
               # int8로 바꾼 선형 층 수다(양자화하지 않았거나 가짜 모델이면 0·None). 마지막 실행의 모델 기준이다.
               "quantized_layers": getattr(model, "quantized_layers", None),
               "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
    write_json(output / SUMMARY_FILE, summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="그림·차트 블록의 VLM 그림 설명 생성")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="그림 설명 설정 JSON")
    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 파싱 실행 폴더")
    cli.add_argument("--max-targets", type=int,
                     help="앞에서부터 이 수의 대상만 처리(동작 확인용). 실행 기록에 남는다. --output-root를 함께 줘야 한다")
    cli.add_argument("--output-root", type=Path,
                     help="설정의 output_root 대신 결과 폴더를 만들 곳. 시험 실행(--max-targets)은 설정의 output_root 밖이어야 한다")
    cli.add_argument("--check", action="store_true", help="대상 목록만 출력. 모델 로딩·다운로드·파일 생성 없음")
    cli.add_argument("--resume", type=Path, help="도중에 멈춘 이 단계의 출력 폴더. 설명하지 않은 대상만 이어서 처리한다")
    options = cli.parse_args(argv)
    try:
        config, context = load_config(options.config)
        if options.max_targets is not None and options.max_targets < 1:
            raise ValueError("--max-targets는 1 이상이어야 합니다.")
        # 시험 실행은 outputs/(기록으로 보관하고 지우지 않는 폴더) 밖에 둔다. 동작 확인용 폴더가 기록 사이에 쌓이지 않게 하기 위해서다(2026-12-02).
        configured_root = context["paths"]["output_root"]
        if options.output_root:
            context["paths"]["output_root"] = options.output_root.resolve()
        if options.max_targets is not None and not options.check and (
                options.output_root is None or context["paths"]["output_root"].is_relative_to(configured_root)):
            raise ValueError(f"--max-targets 시험 실행은 --output-root로 {configured_root} 밖의 폴더를 지정해야 합니다.")
        if options.input_run:
            context["paths"]["input_run"] = options.input_run.resolve()
            config = {**config, "input_run": str(context["paths"]["input_run"])}
        input_run = context["paths"]["input_run"]
        if options.check:
            targets = find_targets(input_run, config["labels"])
            print(json.dumps({"status": "configuration_valid", "input_run": str(input_run), "targets": len(targets),
                              "skipped": sum(bool(t["skip"]) for t in targets),
                              "by_label": {label: sum(t["block"]["label"] == label for t in targets)
                                           for label in config["labels"]}}, ensure_ascii=False))
            return 0
        if options.resume:
            # 모델(약 8GB)을 올리기 전에 이어 할 수 있는 폴더인지 먼저 본다(파일을 바꾸지 않는 확인).
            check_resume(options.resume.resolve(), RUN_FILE, resume_fields(input_run, config, context, options.max_targets),
                         [SUMMARY_FILE], required=(ATTEMPTS_FILE,))
        summary = caption_run(input_run, config, context, CaptionModel(config), options.max_targets,
                              resume=options.resume.resolve() if options.resume else None)
        print(json.dumps({k: summary[k] for k in ("output_dir", "targets", "accepted", "by_status")}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.exit(2, f"그림 설명 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
