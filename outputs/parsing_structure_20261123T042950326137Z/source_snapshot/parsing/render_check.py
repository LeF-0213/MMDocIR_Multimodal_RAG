"""텍스트층 없는 그림 페이지의 렌더링 해상도 규칙(실험 E2)을 사람 대조 없이 채점하는 실험 단계다.

전체 위치: 파싱(outputs/parsing_*) → 렌더링 해상도 채점〔현재〕(outputs/render_check_<파서>_*) → 결과로 전체 파싱 설정
          scan_max_render_dpi를 켤지 정한다(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 5절, 404쪽 파싱 시작 기준 A1).
입력: configs/render_check.json(입력 실행·출력 위치·시험할 상한), 입력 실행의 run.json(기본 DPI·파서 설정)·페이지 JSON·
      documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본, sha256 확인).
출력: 새 폴더 outputs/render_check_<파서>_<UTC 시각>/
  run.json        설정, 입력 실행 run.json 해시, 시험 조건, 파서 설정, 코드 해시
  results.jsonl   (조건, 대상 페이지, 렌더링 방식)마다 한 줄. 렌더링 DPI, 텍스트층 단어 수, OCR 단어 수, 일치 수, OCR 줄 글자
  summary.json    조건·방식별 재현율·정밀도·F1과 규칙을 켤지 판단(rule_better)

왜 이렇게 재나
- 텍스트층 없는 그림 페이지(슬라이드에 JPEG 한 장)는 정답 글자가 없어 OCR이 얼마나 맞는지 직접 잴 수 없다.
- 그래서 정답(텍스트층)이 있는 페이지를 그 그림 페이지와 같은 상태의 그림 한 장짜리 페이지로 바꿔 대신 잰다.
  27쪽에서 텍스트층 없는 7쪽은 모두 종이 스캔이 아니라 슬라이드에 놓인 JPEG이었다. 화질을 정하는 것은 그림의 원본 해상도와
  JPEG 압축뿐이고, 둘 다 PDF에서 그대로 읽힌다. 그래서 흐림·잡음 같은 값을 추정하지 않는다.
  - 해상도: 그림 페이지에 가장 넓게 놓인 그림의 원본 DPI(pdf_parser.source_image_dpi)로 대상 페이지를 렌더링한다.
  - 압축: 그 그림이 JPEG이면 그 파일의 양자화 표·색 서브샘플링을 그대로 써서 다시 압축한다. JPEG이 아니면 무손실 PNG로 둔다.
  - 만든 그림을 대상 페이지와 같은 크기의 새 PDF 페이지 전체에 놓는다. 텍스트층이 없는 그림 한 장짜리 페이지가 된다.
- 그 페이지를 실제 파싱과 같은 함수(prepare_page → structure_parser.parse_image)로 두 번 처리한다.
  base는 규칙을 끈 렌더링(기본 DPI), rule은 규칙을 켠 렌더링(max(기본 DPI, min(원본 DPI, 상한)))이다.
- 채점은 원래 대상 페이지의 텍스트층 단어(대소문자 무시, text_layer.word_tokens)와 OCR 줄 단어의 다중집합 일치다.
  재현율 = 일치 / 텍스트층 단어, 정밀도 = 일치 / OCR 단어. 단어 순서와 블록 구조는 보지 않는다.

시험 조건은 입력 실행에서 규칙이 실제로 렌더링을 바꾸는 그림 페이지(원본 DPI가 기본 DPI보다 높은 페이지)마다 하나다.
원본 DPI가 기본 DPI 이하인 그림 페이지는 규칙을 켜도 같은 DPI로 렌더링돼 시험할 차이가 없다.

한계
- 대상 페이지는 디지털 문서라 글꼴·배치가 실제 그림 페이지(인포그래픽·슬라이드 사진)와 다르다. 결과는
  "실제 그림 페이지와 해상도·압축이 같은 조건의 정확도"이고 실제 그림 페이지의 정확도는 아니다.
- 원래 페이지에 있던 그림 속 글자는 텍스트층에 없어 정답에서 빠진다. 그 글자를 OCR이 읽으면 정밀도가 낮게 나온다.
  두 방식에 똑같이 적용되므로 비교에는 영향이 적다.

실행 부작용: PP-StructureV3 모델을 불러온다(파싱과 같은 캐시). 조건 수 × 대상 페이지 수 × 2번 추론하므로 CPU에서 시간이 걸린다.
입력 실행 폴더는 읽기만 하고 출력 폴더는 새로 만들며 덮어쓰지 않는다. --check는 조건·대상 목록만 출력한다.
"""

# 표준 라이브러리: argparse는 CLI, Counter는 단어 다중집합, datetime은 UTC 실행 이름, html·re는 블록 HTML 태그 제거,
# io는 JPEG bytes 처리, json은 JSONL, Path는 경로, perf_counter는 경과 시간이다.
import argparse
from collections import Counter
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from time import perf_counter

# 외부 라이브러리: PIL(Pillow)은 원본 JPEG의 양자화 표(quantization)·서브샘플링을 읽고 같은 설정으로 다시 압축한다.
# JpegImagePlugin.get_sampling은 JPEG 파일의 색 서브샘플링 방식을 Pillow 저장 인자 값으로 돌려준다.
# PyMuPDF(pymupdf)는 원본 사본에서 그림을 꺼내고, 대상 페이지를 렌더링하고, 그림 한 장짜리 새 PDF 페이지를 만든다.
from PIL import Image, JpegImagePlugin
import pymupdf

# 내부 모듈: common.files는 엄격한 JSON 읽기·배타적 저장·해시, pdf_parser는 원본 DPI 계산·렌더링 DPI 규칙·실제 파싱과 같은
# 페이지 준비, quality_checks.LIMITS는 단어 잇기 기준, text_layer는 텍스트층 단어·단어 토큰, vector_graphics.SourceCache는
# 원본 사본을 sha256으로 확인해 연다. structure_parser는 파싱과 같은 파서 생성·추론이다(모델은 실행 때만 불러온다).
import common
from common.files import file_hash, read_json, write_json
from .pdf_parser import prepare_page, render_dpi, source_image_dpi
from .quality_checks import LIMITS
from . import text_layer
from .vector_graphics import SourceCache

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "render_check.json"
CONFIG_SCHEMA = "project.render_check.v1"
CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "scan_max_render_dpi", "cpu_threads"})
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, RESULTS_FILE, SUMMARY_FILE = "run.json", "results.jsonl", "summary.json"
MODES = ("base", "rule")
STRUCTURE_PARSER = "structure"
JPEG_EXTENSION = "jpeg"


def load_config(path: Path) -> tuple[dict, dict]:
    """설정 오타·잘못된 값을 모델 로딩 전에 거부하고 상대 경로를 설정 파일 기준으로 푼다."""
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"렌더링 해상도 채점 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    if type(config["scan_max_render_dpi"]) is not int or config["scan_max_render_dpi"] < 1:
        raise ValueError("scan_max_render_dpi는 1 이상의 정수여야 합니다.")
    if config["cpu_threads"] is not None and (type(config["cpu_threads"]) is not int or config["cpu_threads"] < 1):
        raise ValueError("cpu_threads는 null 또는 1 이상의 정수여야 합니다.")
    base = path.parent
    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def page_records(input_run: Path) -> list[tuple[str, dict]]:
    """입력 실행의 페이지 JSON(상대 경로, 기록) 목록이다. 문서 ID·페이지 순서로 정렬한다."""
    return [(path.relative_to(input_run).as_posix(), read_json(path))
            for path in sorted(input_run.glob("documents/*/page_*.json"))]


def largest_image(page: pymupdf.Page) -> dict | None:
    """페이지에 가장 넓게 놓인 그림의 xref·놓인 영역이다. source_image_dpi가 고르는 그림과 같은 기준(놓인 넓이)이다.

    페이지 안에 직접 적힌 그림(inline image)은 xref가 0이라 압축 설정을 꺼낼 수 없다. 그래도 넓이 비교에는 넣어,
    해상도를 정한 그림과 압축을 읽은 그림이 달라지지 않게 한다(호출부가 xref 0이면 무손실로 둔다).
    """
    best = None
    for info in page.get_image_info(xrefs=True):
        box = info["bbox"]
        placed = (box[2] - box[0]) * (box[3] - box[1])
        if placed > 0 and (best is None or placed > best["placed"]):
            best = {"xref": info["xref"], "placed": placed}
    return best


def compression(document: pymupdf.Document, xref: int) -> dict:
    """그림의 저장 형식과 JPEG 압축 설정이다. JPEG이면 양자화 표와 서브샘플링을 Pillow 저장 인자로 돌려준다."""
    extracted = document.extract_image(xref)
    if extracted["ext"] != JPEG_EXTENSION:
        return {"ext": extracted["ext"], "jpeg": None}
    image = Image.open(io.BytesIO(extracted["image"]))
    # quantization: {표 번호: 64개 계수}. 저장할 때 qtables로 넘기면 같은 표로 압축한다(품질 값을 추정하지 않는다).
    return {"ext": extracted["ext"],
            "jpeg": {"qtables": {k: list(v) for k, v in image.quantization.items()},
                     "subsampling": JpegImagePlugin.get_sampling(image)}}


def conditions(input_run: Path, records: list[tuple[str, dict]], dpi: int, cap: int) -> list[dict]:
    """규칙이 렌더링을 실제로 바꾸는 그림 페이지마다 시험 조건(원본 DPI·압축 설정)을 만든다."""
    found = []
    with SourceCache(input_run) as sources:
        for page_json, record in records:
            chosen, rule = render_dpi(record, dpi, cap)
            if rule is None or chosen == dpi:
                continue
            page, reason = sources.page(record)
            if page is None:
                raise ValueError(f"원본 사본을 열 수 없습니다({reason}): {page_json}")
            image = largest_image(page)
            if image is None:
                continue
            setting = (compression(page.parent, image["xref"]) if image["xref"]
                       else {"ext": "inline_image", "jpeg": None})
            found.append({"index": len(found), "page_json": page_json, "page_id": record["page_id"],
                          "source_image_dpi": source_image_dpi((record.get("images") or {}).get("items") or []),
                          "render_dpi_rule": chosen, **setting})
    return found


def image_page(page: pymupdf.Page, condition: dict) -> pymupdf.Document:
    """대상 페이지를 조건의 원본 DPI로 렌더링·압축해 같은 크기의 새 PDF 페이지 전체에 놓는다. 텍스트층이 없는 페이지가 된다."""
    pixmap = page.get_pixmap(dpi=int(round(condition["source_image_dpi"])), alpha=False)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    buffer = io.BytesIO()
    if condition["jpeg"] is not None:
        tables = {int(k): v for k, v in condition["jpeg"]["qtables"].items()}
        image.save(buffer, format="JPEG", qtables=tables, subsampling=condition["jpeg"]["subsampling"])
    else:
        image.save(buffer, format="PNG")
    document = pymupdf.open()
    target = document.new_page(width=page.rect.width, height=page.rect.height)
    target.insert_image(target.rect, stream=buffer.getvalue())
    return document


def ocr_words(parsed: dict) -> list[str]:
    """파싱 결과 페이지 OCR 줄의 단어 토큰이다(enrich.ocr_lines와 같은 원시 결과 위치)."""
    ocr = ((parsed.get("raw") or {}).get("res") or {}).get("overall_ocr_res") or {}
    return [token for text in ocr.get("rec_texts", []) for token in text_layer.word_tokens(text)]


def score(truth: list[str], found: list[str]) -> dict:
    """단어 다중집합 일치 수와 재현율·정밀도다. 같은 단어가 여러 번 나오면 적은 쪽 횟수만큼 맞힌 것으로 센다."""
    matched = sum((Counter(truth) & Counter(found)).values())
    return {"truth_words": len(truth), "ocr_words": len(found), "matched": matched,
            "recall": matched / len(truth) if truth else None, "precision": matched / len(found) if found else None}


def pooled(rows: list[dict]) -> dict:
    """여러 페이지의 일치 수를 모두 더해 계산한 재현율·정밀도·F1(마이크로 평균)이다."""
    truth = sum(r["truth_words"] for r in rows)
    found = sum(r["ocr_words"] for r in rows)
    matched = sum(r["matched"] for r in rows)
    recall = matched / truth if truth else None
    precision = matched / found if found else None
    # 재현율·정밀도가 모두 있으면 둘 다 0이어도 F1은 0이다. 일치가 없다는 측정값이라 None(측정 못 함)과 구분한다.
    f1 = None if recall is None or precision is None else (
        2 * recall * precision / (recall + precision) if recall + precision else 0.0)
    return {"pages": len(rows), "truth_words": truth, "ocr_words": found, "matched": matched,
            "recall": recall, "precision": precision, "f1": f1}


def parser_settings(run: dict, cpu_threads: int | None = None) -> tuple[dict, dict]:
    """입력 실행 run.json에 기록된 파서·predict 설정을 그대로 재현하는 build_parser 인자다. 다르면 멈춘다.

    cpu_threads를 주면 재현을 확인한 뒤 추론 스레드 수만 바꾼다. 모델·옵션은 같고 속도만 달라지는 값이라
    (입력 실행은 4스레드로 파싱 한 번에 수 분) 채점 시간을 줄이려고 둔다. 실제로 쓴 값은 run.json의 parser_settings에 남는다.
    """
    from .structure_parser import ABSENT_PROJECT_OPTIONS, parser_options, predict_options

    # 옵션이 생기기 전 실행 기록에는 그 키가 없다. 그때의 동작 값으로 채워 재현을 비교한다.
    recorded = {**ABSENT_PROJECT_OPTIONS, **run["parser_options"]}
    arguments = {"device": recorded["device"], "formula_model": recorded["formula_recognition_model_name"],
                 "cpu_threads": recorded["cpu_threads"]}
    defaults = parser_options(**arguments)
    overrides = {k: v for k, v in recorded.items() if defaults.get(k) != v}
    if parser_options(**arguments, overrides=overrides) != recorded:
        raise ValueError("입력 실행의 파서 설정을 재현할 수 없습니다.")
    predict = {k: v for k, v in (run.get("predict_options") or {}).items() if predict_options().get(k) != v}
    if cpu_threads is not None:
        arguments["cpu_threads"] = cpu_threads
    return {**arguments, "overrides": overrides}, predict


def code_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__).parent / name for name in ("render_check.py", "pdf_parser.py", "structure_parser.py",
                                                       "model_result.py", "text_layer.py", "vector_graphics.py",
                                                       "quality_checks.py", "result_store.py")]
    files += sorted(Path(common.__file__).parent.glob("*.py"))
    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}


def plan(input_run: Path, config: dict) -> dict:
    """모델을 불러오지 않고 시험 조건·대상 페이지·파서 설정을 정한다."""
    run = read_json(input_run / RUN_FILE)
    if run["parser"] != STRUCTURE_PARSER:
        raise ValueError("렌더링 해상도 채점은 Structure 파싱 실행만 받습니다(E2는 Structure 설정의 실험이다).")
    records = page_records(input_run)
    targets = [(page_json, record) for page_json, record in records if text_layer.has_text_layer(record)]
    return {"run": run, "dpi": run["dpi"], "conditions": conditions(input_run, records, run["dpi"],
                                                                      config["scan_max_render_dpi"]),
            "targets": targets}


def render_check(input_run: Path, config: dict, context: dict, parse=None) -> dict:
    """조건 × 대상 페이지 × 두 렌더링 방식을 파싱·채점해 새 출력 폴더에 저장하고 요약을 반환한다.

    parse(image, page_id) -> 파싱 결과 dict. None이면 입력 실행과 같은 설정으로 PP-StructureV3를 불러온다(테스트는 가짜를 넣는다).
    """
    started = perf_counter()
    planned = plan(input_run, config)
    if not planned["conditions"] or not planned["targets"]:
        raise ValueError("시험 조건(원본 DPI가 기본 DPI보다 높은 그림 페이지) 또는 텍스트층 있는 대상 페이지가 없습니다.")
    settings, predict = parser_settings(planned["run"], config["cpu_threads"])
    if parse is None:
        from .structure_parser import build_parser, parse_image

        parser = build_parser(settings["device"], settings["formula_model"], settings["cpu_threads"],
                              overrides=settings["overrides"])

        def parse(image, page_id):
            return parse_image(parser, image, page_id, predict_overrides=predict)

    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
    output = context["paths"]["output_root"] / f"render_check_{planned['run']['parser']}_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / RUN_FILE, {
        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
        "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE),
        "base_dpi": planned["dpi"], "conditions": planned["conditions"],
        "targets": [page_json for page_json, _ in planned["targets"]],
        "parser_settings": settings, "predict_overrides": predict,
        "span_join_max_gap_em": LIMITS["span_join_max_gap_em"], "code_sha256": code_hashes()})
    rows = []
    with SourceCache(input_run) as sources, (output / RESULTS_FILE).open("x", encoding="utf-8") as stream:
        for condition in planned["conditions"]:
            for page_json, record in planned["targets"]:
                page, reason = sources.page(record)
                if page is None:
                    raise ValueError(f"원본 사본을 열 수 없습니다({reason}): {page_json}")
                truth = [token for word in text_layer.text_words(record, LIMITS["span_join_max_gap_em"])
                         for token in text_layer.word_tokens(word["text"])]
                with image_page(page, condition) as made:
                    for mode in MODES:
                        cap = config["scan_max_render_dpi"] if mode == "rule" else None
                        prepared, image, _ = prepare_page(made[0], planned["dpi"], cap)
                        expected = condition["render_dpi_rule"] if mode == "rule" else planned["dpi"]
                        if prepared["render"].get("dpi") != expected:
                            raise ValueError(f"렌더링 DPI가 예상({expected})과 다릅니다: {prepared['render'].get('dpi')}")
                        page_id = f"{record['page_id']}:render_check:{condition['index']}:{mode}"
                        parsed = parse(image, page_id)
                        found = ocr_words(parsed)
                        row = {"condition": condition["index"], "page_json": page_json, "mode": mode,
                               "render_dpi": expected, "parsing_status": parsed.get("status"), **score(truth, found)}
                        rows.append(row)
                        stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
                        stream.flush()
                        print(json.dumps({k: row[k] for k in ("condition", "page_json", "mode", "recall", "precision")},
                                         ensure_ascii=False), flush=True)
    by_condition = {}
    for condition in planned["conditions"]:
        found = [r for r in rows if r["condition"] == condition["index"]]
        by_condition[str(condition["index"])] = {mode: pooled([r for r in found if r["mode"] == mode]) for mode in MODES}
    overall = {mode: pooled([r for r in rows if r["mode"] == mode]) for mode in MODES}
    base_f1, rule_f1 = overall["base"]["f1"], overall["rule"]["f1"]
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "output_dir": str(output),
               "conditions": len(planned["conditions"]), "targets": len(planned["targets"]),
               "by_condition": by_condition, "overall": overall,
               # 판단 기준(404쪽 파싱 시작 기준 A1): 모든 조건을 합친 F1이 규칙을 켠 쪽에서 더 높으면 켠다.
               "rule_better": base_f1 is not None and rule_f1 is not None and rule_f1 > base_f1,
               "failed_parses": sum(r["parsing_status"] in ("failed", "skipped") for r in rows),
               "results_jsonl_sha256": file_hash(output / RESULTS_FILE),
               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
    write_json(output / SUMMARY_FILE, summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="텍스트층 없는 그림 페이지 렌더링 해상도 규칙(E2) 채점")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="렌더링 해상도 채점 설정 JSON")
    cli.add_argument("--check", action="store_true", help="시험 조건·대상 목록만 출력. 모델 로딩·파일 생성 없음")
    options = cli.parse_args(argv)
    try:
        config, context = load_config(options.config)
        input_run = context["paths"]["input_run"]
        if options.check:
            planned = plan(input_run, config)
            print(json.dumps({"status": "configuration_valid", "base_dpi": planned["dpi"],
                              "conditions": [{k: c[k] for k in ("page_json", "source_image_dpi", "render_dpi_rule", "ext")}
                                             for c in planned["conditions"]],
                              "targets": len(planned["targets"])}, ensure_ascii=False))
            return 0
        summary = render_check(input_run, config, context)
        print(json.dumps({k: summary[k] for k in ("output_dir", "overall", "rule_better")}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.exit(2, f"렌더링 해상도 채점 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
