"""Structure 파싱의 그림 영역 OCR 줄을 다른 인식기로 다시 읽어, 줄마다 다른 인식기도 같은 글자를 읽었는지 기록하는 후처리 단계다.

전체 위치: 파싱(outputs/parsing_structure_*) → 인식기 일치 기록〔현재〕(outputs/ocr_agreement_structure_*)
          → 보강(enrich.py, 규칙 ocr_agreement가 일치하지 않는 줄을 검색 글에서 뺌) → 청킹
입력: configs/ocr_agreement.json(입력 실행·대상 영역 라벨·렌더링 DPI·인식기 설정), 입력 실행의 페이지 JSON(원시 OCR 줄·레이아웃 상자)과
      documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본, sha256 확인).
출력: 새 폴더 outputs/ocr_agreement_structure_<UTC 시각>/
  run.json       설정, 입력 실행 run.json 해시, 모델 설정, 코드 해시
  reads/targets.jsonl   대상 영역 목록(key 순서, 렌더링 정보). 이어 읽을 때 같은 목록인지 확인한다
  reads/<인식기>.jsonl  인식기별 중간 출력. 영역마다 한 줄 {key, page_json, region, size, output}. 인식기 하나가 모든 영역을 읽은 뒤 다음 인식기로 넘어간다
  resumes.jsonl  --resume으로 이어 읽은 시각, 그때까지 읽은 영역 수, 코드 해시(이어 읽었을 때만)
  regions.jsonl  영역마다 한 줄. 렌더링 DPI, 인식기별 출력, 시간
  lines.jsonl    영역 안 원래 OCR 줄마다 한 줄. 원래 글자·점수·상자, 인식기별 유사도와 대응 글자, 텍스트층 단어 유무
  summary.json   영역·줄 수, 인식기별 시간, 입력 해시

왜 필요한가(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 4절, P-24)
- 그림 속 아이콘을 OCR이 한자 같은 글자로 읽는다(RAG p4 `圆`·`园`·`次`, UHD p8 `围`). 그림 속 글자는 텍스트층에 없어 대조할 원문이 없다.
- 이전 규칙(icon_ocr_tokens)은 글자 수·점수·문자 체계 조건을 27쪽을 보며 정했고, 텍스트층이 없는 문서에서는 꺼졌다.
- 여러 인식기가 같은 자리를 같은 글자로 읽으면 믿고, 서로 다르게 읽으면 믿지 않는다는 생각은 Consensus Entropy
  (arXiv 2504.11101, CVPR 2026)를 따랐다. 그 논문은 여러 VLM 출력의 엔트로피를 쓰고, 이 모듈은 인식기 수가 적어
  "원래 줄을 지지한 인식기 수"를 센다(엔트로피 계산은 하지 않는다). 텍스트층을 쓰지 않으므로 그림 페이지에도 같게 적용된다.

인식기(설정 readers)
- text_ocr: PP-OCR(문자 검출 + 인식)을 영역에 다시 돌린다. 줄 상자가 있어 원래 줄과 겹치는 줄끼리만 비교한다.
  파싱과 같은 PP-OCRv6 모델이라 오류가 겹칠 수 있다. 다른 점은 입력 해상도(원본 그림 해상도 이상)다.
- vlm: 범용 VLM(Qwen3-VL-2B-Instruct, 캡션 단계와 같은 모델·revision)에 글자를 그대로 옮기라는 프롬프트로 영역을 읽힌다.
  PaddleOCR 계열이 아닌 모델이라 오류가 덜 겹친다. 상자가 없어 출력 글 안에서 원래 줄과 가장 닮은 부분을 찾는다.
  처음에는 PaddleOCR-VL을 썼으나 CPU에서 한 스레드로만 돌아 영역 하나에 10분 넘게 걸렸다(재인식 기록도 영역당 약 11분).
  404쪽 전체에 쓸 수 없어 torch로 여러 스레드를 쓰는 Qwen3-VL로 바꿨다(2026-11-22).

유사도: 두 글자열을 NFKC로 정규화하고 대소문자를 접고 공백을 지운 뒤 difflib.SequenceMatcher.ratio()로 잰다(0~1).
판정(어느 줄을 믿지 않을지)은 이 단계가 하지 않는다. 보강 설정의 기준으로 판정해, 기준을 바꿀 때 모델을 다시 돌리지 않게 한다.

한계
- 짧은 줄(한두 글자)은 vlm 출력 어딘가에 같은 글자가 있으면 지지로 센다. 숫자·영문 한 글자는 우연히 맞기 쉽다.
- 모든 인식기가 같은 글자로 틀리면 잡지 못한다.

실행 부작용: Qwen3-VL(Hugging Face 캐시)·PP-OCR(PaddleX 캐시) 모델을 불러온다. 영역마다 CPU 추론 수 초~수십 초.
인식기마다 자식 프로세스를 하나씩 차례로 띄워 그 안에서만 모델을 올린다(run_reader_process, 메모리 부족 대응).
입력 실행 폴더는 읽기만 하고 출력 폴더는 새로 만들며 덮어쓰지 않는다. --check는 대상 영역 수만 출력한다.
--resume <출력 폴더>는 도중에 멈춘 폴더의 reads/<인식기>.jsonl 끝에 남은 영역의 출력을 덧붙이고, 다 읽으면 합쳐 저장한다.
"""

# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, difflib.SequenceMatcher는 글자열 유사도, json은 JSONL,
# multiprocessing은 인식기별 자식 프로세스, Path는 경로, perf_counter는 경과 시간, unicodedata는 NFKC 정규화,
# resource는 /proc이 없는 환경에서 프로세스의 최대 메모리(peak RSS)를 읽는다.
import argparse
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
import multiprocessing
from pathlib import Path
from time import perf_counter
import resource
import unicodedata

# 외부 라이브러리: PIL(Pillow)은 렌더링 배열을 VLM 입력 이미지로 바꾼다.
from PIL import Image

# 내부 모듈: common.files는 엄격한 JSON 읽기·배타적 저장·해시, common.resume은 멈춘 실행 이어 하기(행 읽기·확인·기록), enrich는 원시 OCR 줄·좌표 변환(보강과 같은 함수),
# rerecognize는 영역 렌더링·래스터 해상도·모델 불러오기·인식(재인식과 같은 함수), text_layer는 사각형 계산·텍스트층 단어,
# quality_checks.LIMITS는 단어 잇기 기준, result_store는 원본 사본 경로, pdf_source는 선정 목록 검증이다.
import common
from common.files import file_hash, read_json, write_json
from common.resume import announce_output, append_row, check_resume, read_rows, record_resume
from .enrich import STRUCTURE_SOURCE, ocr_lines, to_pdf
from .pdf_source import load_selection
from .quality_checks import LIMITS
from .rerecognize import load_text_ocr, raster_dpi, render_region
from .result_store import SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path, page_stem
from . import text_layer

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "ocr_agreement.json"
CONFIG_SCHEMA = "project.ocr_agreement.v1"
CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "region_labels", "min_layout_score", "dpi",
                           "max_dpi", "raster_min_coverage", "line_overlap_ratio", "readers", "vlm", "text_ocr"})
VLM_FIELDS = frozenset({"repo_id", "revision", "device", "dtype", "quantization", "cpu_threads", "prompt", "max_new_tokens",
                        "min_pixels", "max_pixels", "repetition_stop"})
# repetition_stop: 생성 중 마지막 완성 줄들이 max_period_lines줄 이하 묶음을 min_repeats번 이상 연속 되풀이하면 생성을 멈춘다.
REPETITION_STOP_FIELDS = frozenset({"max_period_lines", "min_repeats"})
TEXT_OCR_FIELDS = frozenset({"model_root", "device", "text_detection_model_name", "text_recognition_model_name",
                             "use_textline_orientation", "textline_orientation_model_name", "textline_orientation_rule",
                             "cpu_threads"})
READERS = ("text_ocr", "vlm")
POINTS_PER_INCH = 72
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, REGIONS_FILE, LINES_FILE, SUMMARY_FILE = "run.json", "regions.jsonl", "lines.jsonl", "summary.json"
READS_DIR, TARGETS_FILE = "reads", "targets.jsonl"


def load_config(path: Path) -> tuple[dict, dict]:
    """설정 오타·잘못된 값을 모델 로딩 전에 거부하고 상대 경로를 설정 파일 기준으로 푼다."""
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"인식기 일치 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    if not isinstance(config["vlm"], dict) or set(config["vlm"]) != VLM_FIELDS:
        raise ValueError(f"vlm 필드를 확인하세요: {sorted(VLM_FIELDS)}")
    if not isinstance(config["text_ocr"], dict) or set(config["text_ocr"]) != TEXT_OCR_FIELDS:
        raise ValueError(f"text_ocr 필드를 확인하세요: {sorted(TEXT_OCR_FIELDS)}")
    if not isinstance(config["readers"], list) or not config["readers"] or not set(config["readers"]) <= set(READERS):
        raise ValueError(f"readers는 {READERS} 중에서 고른 비어 있지 않은 목록이어야 합니다.")
    if not isinstance(config["region_labels"], list) or not config["region_labels"]:
        raise ValueError("region_labels에는 대상 레이아웃 라벨이 하나 이상 필요합니다.")
    for key in ("dpi", "max_dpi"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
    if config["dpi"] > config["max_dpi"]:
        raise ValueError("dpi는 max_dpi보다 클 수 없습니다.")
    for key in ("min_layout_score", "raster_min_coverage", "line_overlap_ratio"):
        if not isinstance(config[key], (int, float)) or not 0 <= config[key] <= 1:
            raise ValueError(f"{key}는 0 이상 1 이하의 수여야 합니다.")
    for key in ("cpu_threads", "max_new_tokens", "min_pixels", "max_pixels"):
        if type(config["vlm"][key]) is not int or config["vlm"][key] < 1:
            raise ValueError(f"vlm.{key}는 1 이상의 정수여야 합니다.")
    # quantization 값 확인은 모델을 올리는 caption.CaptionModel과 같은 함수로 한다(순환 import라 여기서 가져온다).
    from .caption import check_quantization
    check_quantization(config["vlm"], "vlm")
    stop = config["vlm"]["repetition_stop"]
    if (not isinstance(stop, dict) or set(stop) != REPETITION_STOP_FIELDS or type(stop["max_period_lines"]) is not int
            or stop["max_period_lines"] < 1 or type(stop["min_repeats"]) is not int or stop["min_repeats"] < 2):
        raise ValueError("vlm.repetition_stop은 max_period_lines(1 이상 정수)·min_repeats(2 이상 정수)만 가져야 합니다.")
    base = path.parent
    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def normalized(text: str) -> str:
    """비교용 글자열이다. 호환 문자(전각·합자)를 NFKC로 펴고 대소문자를 접고 공백을 지운다."""
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def similarity(a: str, b: str) -> float:
    """정규화한 두 글자열의 SequenceMatcher 비율이다. 둘 다 비면 1, 한쪽만 비면 0이다."""
    a, b = normalized(a), normalized(b)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def repeating_tail(text: str, max_period_lines: int, min_repeats: int) -> bool:
    """생성 중인 글의 마지막 완성 줄들이 period줄 묶음(1 ≤ period ≤ max_period_lines)을 min_repeats번 이상 연속 되풀이하는지다.

    마지막 줄은 아직 생성 중일 수 있어 보지 않고, 빈 줄은 건너뛴다. 2026-11-23 27쪽 인식기 일치에서 Qwen3-VL-2B(탐욕 디코딩)가
    그림 32곳 중 11곳에서 같은 줄이나 줄 묶음(`Audit` 482회, `SOURCE·VOL+·VOL-·PIP` 4줄 묶음 등)을 최대 생성 길이까지 되풀이했다.
    """
    lines = [line.strip() for line in text.split("\n")[:-1]]
    lines = [line for line in lines if line]
    for period in range(1, max_period_lines + 1):
        size = period * min_repeats
        if len(lines) < size:
            break
        tail = lines[-size:]
        if all(tail[i] == tail[i + period] for i in range(size - period)):
            return True
    return False


def best_substring(line: str, text: str) -> tuple[float, str]:
    """text 안에서 line과 길이가 같은 구간 중 가장 닮은 구간과 그 유사도다. 상자가 없는 인식기 출력과 비교할 때 쓴다.

    text가 line보다 짧으면 text 전체와 비교한다. 같은 유사도면 앞 구간을 고른다.
    """
    a, b = normalized(line), normalized(text)
    if not a or not b:
        return similarity(a, b), ""
    if len(b) <= len(a):
        return SequenceMatcher(None, a, b, autojunk=False).ratio(), b
    best = (-1.0, "")
    matcher = SequenceMatcher(None, autojunk=False)
    matcher.set_seq2(a)
    for start in range(len(b) - len(a) + 1):
        window = b[start:start + len(a)]
        matcher.set_seq1(window)
        score = matcher.ratio()
        if score > best[0]:
            best = (score, window)
            if score == 1.0:
                break
    return best


def overlapping_text(box_pdf: list, lines: list[dict], min_ratio: float) -> str:
    """원래 줄과 같은 줄에 있는 인식기 줄을 왼쪽부터 이은 글자다. 상자가 있는 인식기 출력과 비교할 때 쓴다.

    같은 줄은 가로로 겹치고, 세로 겹침이 두 줄 중 낮은 줄 높이의 min_ratio 이상인 줄이다. 위아래 이웃 줄이 픽셀 반올림으로
    조금 닿기만 해도 이어 붙이면 유사도가 낮아져, 맞게 읽은 줄을 지지하지 않은 것으로 세게 된다.
    """
    def same_line(other):
        if other[0] >= box_pdf[2] or box_pdf[0] >= other[2]:
            return False
        overlap = min(box_pdf[3], other[3]) - max(box_pdf[1], other[1])
        height = min(box_pdf[3] - box_pdf[1], other[3] - other[1])
        return height > 0 and overlap >= min_ratio * height

    found = [l for l in lines if same_line(l["box_pdf"])]
    return " ".join(l["text"] for l in sorted(found, key=lambda l: l["box_pdf"][0]))


def crop_to_pdf(box: list, region: list, dpi: int) -> list:
    """영역을 dpi로 렌더링한 이미지 안의 픽셀 사각형을 페이지 PDF point 사각형으로 바꾼다."""
    scale = POINTS_PER_INCH / dpi
    return [region[0] + box[0] * scale, region[1] + box[1] * scale, region[0] + box[2] * scale, region[1] + box[3] * scale]


def page_targets(record: dict, config: dict) -> list[dict]:
    """페이지 하나의 대상 영역과 그 안의 원래 OCR 줄이다. 줄이 없는 영역은 뺀다.

    영역은 먼저 최종 블록 중 라벨이 region_labels인 블록(보강 region_ocr가 줄을 고르는 상자 bbox_image_pixels)이고,
    다음은 레이아웃 검출 상자 중 라벨이 region_labels이고 점수가 min_layout_score 이상인 것(보강 dropped_layout이 쓰는 상자)이다.
    min_layout_score와 region_labels는 보강 설정 dropped_layout의 min_score·labels와 같게 둔다. 한 줄은 처음 들어간 영역 하나에만 속한다.
    """
    parsing = record.get("parsing") or {}
    if parsing.get("source") != STRUCTURE_SOURCE:
        return []
    raw = (parsing.get("raw") or {}).get("res") or {}
    matrix = record["render"]["pixel_to_pdf_matrix"]
    lines = ocr_lines(raw)
    candidates = [(block["label"], None, list(map(float, block["bbox_image_pixels"])))
                  for block in parsing.get("blocks") or []
                  if block["label"] in config["region_labels"] and block.get("bbox_image_pixels")]
    candidates += [(box["label"], box["score"], list(map(float, box["coordinate"])))
                   for box in (raw.get("layout_det_res") or {}).get("boxes", [])
                   if box["label"] in config["region_labels"] and box["score"] >= config["min_layout_score"]]
    taken, regions = set(), []
    for label, score, coordinate in candidates:
        inside = [l for l in lines if l["index"] not in taken and text_layer.center_inside(l["box"], coordinate)]
        if not inside:
            continue
        taken.update(l["index"] for l in inside)
        regions.append({"label": label, "layout_score": score, "box_image_pixels": coordinate,
                        "box_pdf": to_pdf(coordinate, matrix),
                        "lines": [{**l, "box_pdf": to_pdf(l["box"], matrix)} for l in inside]})
    return regions


def region_dpi(record: dict, region_pdf: list, config: dict) -> int:
    """영역을 렌더링할 DPI다. 영역을 덮는 래스터 그림의 원본 해상도가 dpi보다 높으면 그 해상도로, max_dpi를 넘지 않게 한다."""
    native = raster_dpi(record, region_pdf, config["raster_min_coverage"])
    return min(config["max_dpi"], max(config["dpi"], int(round(native)) if native else 0))


def load_reader(name: str, config: dict):
    """인식기 하나를 불러와 image_rgb(RGB uint8 배열) → 출력 dict 함수를 돌려준다. 모델 로딩은 이 호출에서 한 번만 한다."""
    if name == "text_ocr":
        model = load_text_ocr({"text_ocr": config["text_ocr"], "model": {"device": config["text_ocr"]["device"]}})

        def read(image_rgb) -> dict:
            # PaddleOCR은 numpy 배열을 OpenCV 관례인 BGR로 받는다.
            result = next(iter(model.predict(image_rgb[..., ::-1].copy())))
            return {"lines": [{"text": text, "box": list(map(float, box)), "score": float(score)}
                              for text, box, score in zip(result["rec_texts"], result["rec_boxes"], result["rec_scores"])
                              if text.strip()]}
        return read
    # 캡션 단계의 모델 클래스를 쓴다. caption이 이 모듈을 가져오므로 순환 import를 피하려고 여기서 가져온다.
    from .caption import CaptionModel
    vlm = config["vlm"]
    model = CaptionModel({"model": {k: vlm[k] for k in ("repo_id", "revision", "device", "dtype", "quantization", "cpu_threads")},
                          **{k: vlm[k] for k in ("min_pixels", "max_pixels", "max_new_tokens")}})
    stop = vlm["repetition_stop"]

    def read(image_rgb) -> dict:
        result = model.describe(Image.fromarray(image_rgb), vlm["prompt"],
                                stop=lambda text: repeating_tail(text, stop["max_period_lines"], stop["min_repeats"]))
        return {"text": result["text"], "output_tokens": result["output_tokens"],
                "reached_max_new_tokens": result["reached_max_new_tokens"],
                "stopped_by_repetition": result["stopped_by_repetition"]}
    return read


def peak_rss_kib() -> int:
    """이 프로세스가 지금까지 쓴 최대 메모리(peak RSS, KiB)다.

    리눅스의 /proc/self/status VmHWM을 읽는다. getrusage의 ru_maxrss는 exec 뒤에도 부모 값을 이어받아, spawn으로 띄운
    인식기 자식의 값이 부모의 최고치보다 작게 나올 수 없다. VmHWM은 이 프로세스의 값만이다. 없는 환경에서는 ru_maxrss
    (리눅스 KiB, macOS는 바이트)로 대신한다.
    처리 단위마다 행에 남긴다. 강제 종료돼도 그때까지의 최댓값이 남고, 모델을 올린 순간의 최댓값도 포함된다.
    float32·int8 등 정밀도별 메모리를 비교하려고 2026-12-02에 넣었다.
    """
    status = Path("/proc/self/status")
    if status.exists():
        for line in status.read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1])
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def read_targets(name: str, config: dict, targets: list[dict], path: str) -> None:
    """인식기 하나로 targets를 렌더링·인식해 path(JSONL) 끝에 영역마다 한 줄 {key, page_json, region, size, output}을 덧붙인다.

    run_reader_process가 자식 프로세스에서 부른다. 한 줄씩 바로 써서, 도중에 멈춰도 읽은 영역까지는 파일에 남는다.
    이어 읽기(agreement_run의 resume)는 이 파일에 없는 영역만 targets로 넘기므로 덧붙이기(a)로 연다.
    """
    read = load_reader(name, config)
    with Path(path).open("a", encoding="utf-8") as out:
        for target in targets:
            image = render_region(Path(target["pdf"]), target["page_index"], target["box_pdf"], target["dpi"])
            started = perf_counter()
            output = {**read(image), "seconds": perf_counter() - started, "peak_rss_kib": peak_rss_kib()}
            append_row(out, {"key": target["key"], "page_json": target["page_json"], "region": target["region"],
                             "size": [image.shape[1], image.shape[0]], "output": output})
            print(json.dumps({"reader": name, "page_json": target["page_json"], "region": target["region"],
                              "dpi": target["dpi"], "seconds": round(output["seconds"], 1)}, ensure_ascii=False), flush=True)


def run_reader_process(name: str, config: dict, targets: list[dict], path: Path) -> None:
    """read_targets를 새 프로세스(spawn)에서 돌리고 끝날 때까지 기다린다.

    2026-11-27 27쪽 실행이 첫 영역 뒤 메모리 부족으로 종료됐다(OOM kill, 최대 사용량이 컨테이너 한도 16GiB에 닿음).
    이전에는 한 프로세스가 PP-OCR과 Qwen3-VL-2B(float32)를 함께 올려 두고 영역마다 둘 다 돌렸다. 인식기마다 프로세스를 따로 두면
    앞 인식기의 모델 메모리가 프로세스 종료와 함께 운영체제로 돌아가므로, 최대 사용량은 두 모델의 합이 아니라 더 큰 쪽 하나가 된다.
    같은 프로세스에서 del로 지우는 방식은 Paddle·torch 할당자가 메모리를 쥐고 있을 수 있어 쓰지 않았다.
    spawn은 부모의 메모리를 복사하지 않고 새 인터프리터로 시작한다(fork는 부모 상태를 그대로 물려받는다).
    """
    process = multiprocessing.get_context("spawn").Process(target=read_targets, args=(name, config, targets, str(path)))
    process.start()
    process.join()
    if process.exitcode != 0:
        # 종료 코드가 음수이면 그 번호의 신호로 끝났다는 뜻이다(-9는 SIGKILL, 메모리 부족 종료에서 흔하다).
        raise ValueError(f"인식기 {name} 프로세스가 종료 코드 {process.exitcode}로 끝났습니다. 읽은 영역까지는 {path}에 남아 있습니다.")


def compare(region: dict, outputs: dict, dpi: int, min_ratio: float) -> list[dict]:
    """원래 줄마다 인식기별 유사도와 대응 글자를 계산한다.

    VLM 출력이 최대 생성 길이에 닿아 잘렸거나 반복으로 멈췄으면 유사도를 재되 partial로 표시한다. 보강은 partial 인식기를
    지지(유사도가 기준 이상)로만 세고, 기준 미만이면 판정하지 않은 것으로 본다. 잘린 뒤쪽 줄을 지지하지 않은 줄로 세지 않으면서,
    잘리기 전에 읽은 줄은 지지에 쓰기 위해서다. 2026-11-23 전에는 잘린 출력 전체를 판정에서 뺐다(유사도 None).
    """
    boxed = {name: [{**l, "box_pdf": crop_to_pdf(l["box"], region["box_pdf"], dpi)} for l in out["lines"]]
             for name, out in outputs.items() if "lines" in out}
    rows = []
    for line in region["lines"]:
        readers = {}
        for name, out in outputs.items():
            if "lines" in out:
                matched = overlapping_text(line["box_pdf"], boxed[name], min_ratio)
                readers[name] = {"similarity": similarity(line["text"], matched), "matched": matched}
            else:
                score, matched = best_substring(line["text"], out["text"])
                readers[name] = {"similarity": score, "matched": matched}
                if out.get("reached_max_new_tokens") or out.get("stopped_by_repetition"):
                    readers[name]["partial"] = True
        rows.append({"index": line["index"], "text": line["text"], "score": line["score"], "box": line["box"],
                     "box_pdf": line["box_pdf"], "readers": readers})
    return rows


def code_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__).parent / name for name in ("ocr_agreement.py", "caption.py", "enrich.py", "rerecognize.py", "text_layer.py",
                                                       "quality_checks.py", "pdf_source.py", "result_store.py")]
    files += sorted(Path(common.__file__).parent.glob("*.py"))
    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}


def selected_pages(input_run: Path) -> list[tuple[str, Path]]:
    """선정 목록 순서의 (페이지 JSON 상대 경로, 절대 경로)다. 파일이 없는 페이지는 건너뛴다."""
    selection = load_selection(input_run / SELECTION_FILE)
    pages = []
    for item in selection["documents"]:
        doc_id = document_id(item["document_name"])
        for number in sorted(item["page_numbers"]):
            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
            if path.is_file():
                pages.append((path.relative_to(input_run).as_posix(), path))
    return pages


def agreement_run(input_run: Path, config: dict, context: dict, run_reader=run_reader_process,
                  resume: Path | None = None) -> dict:
    """대상 영역을 모은 뒤 인식기마다 한 번씩 모든 영역을 읽히고, 그 출력을 영역별로 합쳐 비교·저장하고 요약을 반환한다.

    run_reader(name, config, targets, path)는 인식기 name으로 targets를 읽어 path에 덧붙인다(기본은 인식기별 자식 프로세스).
    resume에 도중에 멈춘 이 단계의 출력 폴더를 주면 새 폴더를 만들지 않고, reads/<인식기>.jsonl에 없는 영역만 이어서 읽는다.
    설정·입력 실행·대상 영역 목록이 처음 실행과 같아야 하고, 이어 읽은 시각과 그때의 코드 해시는 resumes.jsonl에 덧붙인다.
    2026-11-27 전에는 영역마다 두 인식기를 한 프로세스에서 번갈아 돌렸다. 비교 계산과 저장 형식은 같다.
    """
    started = perf_counter()
    run = read_json(input_run / RUN_FILE)
    if run["parser"] != "structure":
        raise ValueError("인식기 일치 기록은 Structure 파싱 실행만 받습니다(원시 OCR 줄이 있는 파서).")
    if resume is None:
        stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
        output = context["paths"]["output_root"] / f"ocr_agreement_{run['parser']}_{stamp}"
        output.mkdir(parents=True, exist_ok=False)
        write_json(output / RUN_FILE, {
            "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
            "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
            "input_run": str(input_run), "input_parser": run["parser"],
            "input_run_json_sha256": file_hash(input_run / RUN_FILE),
            "span_join_max_gap_em": LIMITS["span_join_max_gap_em"], "code_sha256": code_hashes()})
    else:
        output = Path(resume)
        check_resume(output, RUN_FILE, {"config": config, "input_run": str(input_run),
                                        "input_run_json_sha256": file_hash(input_run / RUN_FILE)},
                     [REGIONS_FILE, LINES_FILE, SUMMARY_FILE], required=(f"{READS_DIR}/{TARGETS_FILE}",))
    counts = {"pages": 0, "regions": 0, "lines": 0, "text_layer_lines": 0}
    # entries는 비교·저장에 쓰는 영역 정보, targets는 자식 프로세스에 넘기는 렌더링 정보다(같은 순서, key로 연결).
    entries, targets, checked = [], [], {}
    for page_json, path in selected_pages(input_run):
        record = read_json(path)
        regions = page_targets(record, config)
        if not regions:
            continue
        counts["pages"] += 1
        pdf_path = input_run / document_path(record["document_id"], SOURCE_PDF_FILE)
        if pdf_path not in checked:
            checked[pdf_path] = file_hash(pdf_path)
        if checked[pdf_path] != record["source_sha256"]:
            raise ValueError(f"원본 사본의 sha256이 페이지 JSON과 다릅니다: {pdf_path}")
        # 줄 자리에 텍스트층 단어가 있는지(채점용 정답 표시)다. 판정에는 쓰지 않는다.
        words = (text_layer.text_words(record, LIMITS["span_join_max_gap_em"])
                 if text_layer.has_text_layer(record) else [])
        page_hash = file_hash(path)
        for number, region in enumerate(regions):
            dpi = region_dpi(record, region["box_pdf"], config)
            entries.append({"page_json": page_json, "page_hash": page_hash, "region_number": number, "region": region,
                            "dpi": dpi, "words": words})
            targets.append({"key": len(targets), "page_json": page_json, "region": number, "pdf": str(pdf_path),
                            "page_index": record["page_index"], "box_pdf": region["box_pdf"], "dpi": dpi})
    reads_dir = output / READS_DIR
    if resume is None:
        reads_dir.mkdir()
        # 임시 이름으로 다 쓴 뒤 이름을 바꾼다. 쓰는 도중 멈춰 목록이 잘린 채 남으면 이어 하기에서 목록이 다르다고 거부되기 때문이다.
        partial = reads_dir / f"{TARGETS_FILE}.partial"
        with partial.open("x", encoding="utf-8") as stream:
            stream.writelines(json.dumps(t, ensure_ascii=False) + "\n" for t in targets)
        partial.rename(reads_dir / TARGETS_FILE)
    else:
        with (reads_dir / TARGETS_FILE).open(encoding="utf-8") as stream:
            if list(map(json.loads, stream)) != targets:
                raise ValueError(f"대상 영역 목록이 처음 실행과 다릅니다: {reads_dir / TARGETS_FILE}")
        record_resume(output, [f"{READS_DIR}/{name}.jsonl" for name in config["readers"]],
                      lambda: {name: len(read_rows(reads_dir / f"{name}.jsonl")) for name in config["readers"]},
                      code_hashes())
    # 이어 하기에 필요한 대상 목록이 생긴 뒤에 폴더를 알린다. 그 전에 멈춘 폴더는 이어 할 수 없어 다음 실행이 새로 시작한다.
    announce_output(output)
    reads = {}
    for name in config["readers"]:
        path = reads_dir / f"{name}.jsonl"
        done = {row["key"] for row in read_rows(path)}
        remaining = [t for t in targets if t["key"] not in done]
        if remaining:
            run_reader(name, config, remaining, path)
        reads[name] = {row["key"]: row for row in read_rows(path)}
        if sorted(reads[name]) != list(range(len(targets))):
            raise ValueError(f"인식기 {name}의 출력이 대상 영역 {len(targets)}개와 맞지 않습니다: {path}")
    # 인식기별로 출력이 최대 생성 길이에서 잘린 영역과 반복으로 멈춘 영역 수다. 이 영역의 줄은 그 인식기가 지지로만 쓰인다(compare).
    partial = {name: {"reached_max_new_tokens": 0, "stopped_by_repetition": 0} for name in config["readers"]}
    seconds = {name: 0.0 for name in config["readers"]}
    # 인식기 프로세스의 최대 메모리다. 이 기능 전에 읽은 영역에는 값이 없어 None이 될 수 있다.
    peaks = {name: max((row["output"].get("peak_rss_kib") or 0 for row in reads[name].values()), default=0) or None
             for name in config["readers"]}
    with (output / REGIONS_FILE).open("x", encoding="utf-8") as regions_out, \
            (output / LINES_FILE).open("x", encoding="utf-8") as lines_out:
        def write(stream, item):
            stream.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n")

        for key, entry in enumerate(entries):
            region, dpi = entry["region"], entry["dpi"]
            outputs = {name: reads[name][key]["output"] for name in config["readers"]}
            for name in config["readers"]:
                seconds[name] += outputs[name]["seconds"]
                for flag in partial[name]:
                    partial[name][flag] += bool(outputs[name].get(flag))
            write(regions_out, {"page_json": entry["page_json"], "page_json_sha256": entry["page_hash"],
                                "region": entry["region_number"], "label": region["label"],
                                "layout_score": region["layout_score"], "box_pdf": region["box_pdf"], "dpi": dpi,
                                "size": reads[config["readers"][0]][key]["size"], "outputs": outputs})
            for row in compare(region, outputs, dpi, config["line_overlap_ratio"]):
                under = [w["text"] for w in entry["words"] if text_layer.center_inside(w["bbox"], row["box_pdf"])]
                counts["lines"] += 1
                counts["text_layer_lines"] += bool(under)
                write(lines_out, {"page_json": entry["page_json"], "page_json_sha256": entry["page_hash"],
                                  "region": entry["region_number"], "text_layer_words": under, **row})
            counts["regions"] += 1
    # elapsed_seconds는 이 프로세스(마지막 실행)의 시간이다. 이어 읽기 전 실행의 시간은 reader_seconds에만 합쳐진다.
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
               "output_dir": str(output), "resumed": resume is not None, **counts, "reader_seconds": seconds, "reader_peak_rss_kib": peaks, "partial_regions": partial,
               "lines_jsonl_sha256": file_hash(output / LINES_FILE),
               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
    write_json(output / SUMMARY_FILE, summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="그림 영역 OCR 줄의 인식기 일치 기록")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="인식기 일치 설정 JSON")
    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 파싱 실행 폴더")
    cli.add_argument("--check", action="store_true", help="대상 영역·줄 수만 출력. 모델 로딩·파일 생성 없음")
    cli.add_argument("--resume", type=Path, help="도중에 멈춘 이 단계의 출력 폴더. 읽지 못한 영역만 이어서 읽는다")
    options = cli.parse_args(argv)
    try:
        config, context = load_config(options.config)
        if options.input_run:
            context["paths"]["input_run"] = options.input_run.resolve()
            config = {**config, "input_run": str(context["paths"]["input_run"])}
        input_run = context["paths"]["input_run"]
        if options.check:
            regions = [r for _, path in selected_pages(input_run) for r in page_targets(read_json(path), config)]
            print(json.dumps({"status": "configuration_valid", "input_run": str(input_run), "regions": len(regions),
                              "lines": sum(len(r["lines"]) for r in regions)}, ensure_ascii=False))
            return 0
        summary = agreement_run(input_run, config, context,
                                resume=options.resume.resolve() if options.resume else None)
        print(json.dumps({k: summary[k] for k in ("output_dir", "regions", "lines", "text_layer_lines")},
                         ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.exit(2, f"인식기 일치 기록 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
