"""Structure 파싱의 그림 영역 OCR 줄을 다른 인식기로 다시 읽어, 줄마다 다른 인식기도 같은 글자를 읽었는지 기록하는 후처리 단계다.

전체 위치: 파싱(outputs/parsing_structure_*) → 인식기 일치 기록〔현재〕(outputs/ocr_agreement_structure_*)
          → 보강(enrich.py, 규칙 ocr_agreement가 일치하지 않는 줄을 검색 글에서 뺌) → 청킹
입력: configs/ocr_agreement.json(입력 실행·대상 영역 라벨·렌더링 DPI·인식기 설정), 입력 실행의 페이지 JSON(원시 OCR 줄·레이아웃 상자)과
      documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본, sha256 확인).
출력: 새 폴더 outputs/ocr_agreement_structure_<UTC 시각>/
  run.json       설정, 입력 실행 run.json 해시, 모델 설정, 코드 해시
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
입력 실행 폴더는 읽기만 하고 출력 폴더는 새로 만들며 덮어쓰지 않는다. --check는 대상 영역 수만 출력한다.
"""

# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, difflib.SequenceMatcher는 글자열 유사도, json은 JSONL,
# Path는 경로, perf_counter는 경과 시간, unicodedata는 NFKC 정규화다.
import argparse
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
from pathlib import Path
from time import perf_counter
import unicodedata

# 외부 라이브러리: PIL(Pillow)은 렌더링 배열을 VLM 입력 이미지로 바꾼다.
from PIL import Image

# 내부 모듈: common.files는 엄격한 JSON 읽기·배타적 저장·해시, enrich는 원시 OCR 줄·좌표 변환(보강과 같은 함수),
# rerecognize는 영역 렌더링·래스터 해상도·모델 불러오기·인식(재인식과 같은 함수), text_layer는 사각형 계산·텍스트층 단어,
# quality_checks.LIMITS는 단어 잇기 기준, result_store는 원본 사본 경로, pdf_source는 선정 목록 검증이다.
import common
from common.files import file_hash, read_json, write_json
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
VLM_FIELDS = frozenset({"repo_id", "revision", "device", "dtype", "cpu_threads", "prompt", "max_new_tokens",
                        "min_pixels", "max_pixels"})
TEXT_OCR_FIELDS = frozenset({"model_root", "device", "text_detection_model_name", "text_recognition_model_name",
                             "use_textline_orientation", "textline_orientation_model_name", "textline_orientation_rule",
                             "cpu_threads"})
READERS = ("text_ocr", "vlm")
POINTS_PER_INCH = 72
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, REGIONS_FILE, LINES_FILE, SUMMARY_FILE = "run.json", "regions.jsonl", "lines.jsonl", "summary.json"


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


class Readers:
    """설정한 인식기를 처음 쓸 때 불러오는 묶음이다. read(image_rgb)는 {인식기 이름: 출력}을 돌려준다."""

    def __init__(self, config: dict):
        self.config = config
        self.models = {}

    def read(self, image_rgb) -> dict:
        outputs = {}
        for name in self.config["readers"]:
            started = perf_counter()
            if name == "text_ocr":
                if name not in self.models:
                    self.models[name] = load_text_ocr({"text_ocr": self.config["text_ocr"],
                                                       "model": {"device": self.config["text_ocr"]["device"]}})
                # PaddleOCR은 numpy 배열을 OpenCV 관례인 BGR로 받는다.
                result = next(iter(self.models[name].predict(image_rgb[..., ::-1].copy())))
                lines = [{"text": text, "box": list(map(float, box)), "score": float(score)}
                         for text, box, score in zip(result["rec_texts"], result["rec_boxes"], result["rec_scores"])
                         if text.strip()]
                outputs[name] = {"lines": lines}
            else:
                if name not in self.models:
                    # 캡션 단계의 모델 클래스를 쓴다. caption이 이 모듈을 가져오므로 순환 import를 피하려고 여기서 가져온다.
                    from .caption import CaptionModel
                    vlm = self.config["vlm"]
                    self.models[name] = CaptionModel({
                        "model": {k: vlm[k] for k in ("repo_id", "revision", "device", "dtype", "cpu_threads")},
                        **{k: vlm[k] for k in ("min_pixels", "max_pixels", "max_new_tokens")}})
                result = self.models[name].describe(Image.fromarray(image_rgb), self.config["vlm"]["prompt"])
                outputs[name] = {"text": result["text"], "output_tokens": result["output_tokens"],
                                 "reached_max_new_tokens": result["reached_max_new_tokens"]}
            outputs[name]["seconds"] = perf_counter() - started
        return outputs


def compare(region: dict, outputs: dict, dpi: int, min_ratio: float) -> list[dict]:
    """원래 줄마다 인식기별 유사도와 대응 글자를 계산한다.

    VLM 출력이 최대 생성 길이에 닿아 잘렸으면 그 인식기는 판정하지 못한 것으로 둔다(유사도 None). 잘린 뒤쪽 줄을
    지지하지 않은 줄로 세지 않기 위해서다.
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
            elif out.get("reached_max_new_tokens"):
                readers[name] = {"similarity": None, "matched": None, "truncated": True}
            else:
                score, matched = best_substring(line["text"], out["text"])
                readers[name] = {"similarity": score, "matched": matched}
        rows.append({"index": line["index"], "text": line["text"], "score": line["score"], "box": line["box"],
                     "box_pdf": line["box_pdf"], "readers": readers})
    return rows


def code_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__).parent / name for name in ("ocr_agreement.py", "enrich.py", "rerecognize.py", "text_layer.py",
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


def agreement_run(input_run: Path, config: dict, context: dict, readers=None) -> dict:
    """대상 영역을 차례로 렌더링·재인식·비교해 새 출력 폴더에 저장하고 요약을 반환한다. readers는 read(image)를 제공한다."""
    started = perf_counter()
    run = read_json(input_run / RUN_FILE)
    if run["parser"] != "structure":
        raise ValueError("인식기 일치 기록은 Structure 파싱 실행만 받습니다(원시 OCR 줄이 있는 파서).")
    readers = readers or Readers(config)
    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
    output = context["paths"]["output_root"] / f"ocr_agreement_{run['parser']}_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / RUN_FILE, {
        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
        "input_run": str(input_run), "input_parser": run["parser"], "input_run_json_sha256": file_hash(input_run / RUN_FILE),
        "span_join_max_gap_em": LIMITS["span_join_max_gap_em"], "code_sha256": code_hashes()})
    counts = {"pages": 0, "regions": 0, "lines": 0, "text_layer_lines": 0}
    seconds = {name: 0.0 for name in config["readers"]}
    checked = {}
    with (output / REGIONS_FILE).open("x", encoding="utf-8") as regions_out, \
            (output / LINES_FILE).open("x", encoding="utf-8") as lines_out:
        def write(stream, item):
            stream.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n")
            stream.flush()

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
                image = render_region(pdf_path, record["page_index"], region["box_pdf"], dpi)
                outputs = readers.read(image)
                for name in config["readers"]:
                    seconds[name] += outputs[name]["seconds"]
                write(regions_out, {"page_json": page_json, "page_json_sha256": page_hash, "region": number,
                                    "label": region["label"], "layout_score": region["layout_score"],
                                    "box_pdf": region["box_pdf"], "dpi": dpi, "size": [image.shape[1], image.shape[0]],
                                    "outputs": outputs})
                for row in compare(region, outputs, dpi, config["line_overlap_ratio"]):
                    under = [w["text"] for w in words if text_layer.center_inside(w["bbox"], row["box_pdf"])]
                    counts["lines"] += 1
                    counts["text_layer_lines"] += bool(under)
                    write(lines_out, {"page_json": page_json, "page_json_sha256": page_hash, "region": number,
                                      "text_layer_words": under, **row})
                counts["regions"] += 1
                print(json.dumps({"page_json": page_json, "region": number, "dpi": dpi, "lines": len(region["lines"]),
                                  "seconds": {k: round(outputs[k]["seconds"], 1) for k in config["readers"]}},
                                 ensure_ascii=False), flush=True)
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
               "output_dir": str(output), **counts, "reader_seconds": seconds,
               "lines_jsonl_sha256": file_hash(output / LINES_FILE),
               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
    write_json(output / SUMMARY_FILE, summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="그림 영역 OCR 줄의 인식기 일치 기록")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="인식기 일치 설정 JSON")
    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 파싱 실행 폴더")
    cli.add_argument("--check", action="store_true", help="대상 영역·줄 수만 출력. 모델 로딩·파일 생성 없음")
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
        summary = agreement_run(input_run, config, context)
        print(json.dumps({k: summary[k] for k in ("output_dir", "regions", "lines", "text_layer_lines")},
                         ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.exit(2, f"인식기 일치 기록 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
