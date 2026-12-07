"""
PP-StructureV3 비교 경로의 설정·모델 로딩·페이지 추론을 담당한다.
run.py가 전달한 BGR 페이지 이미지를 model_result.py의 저장 규칙으로 정리한다.
OCR은 PP-OCRv6 medium, 수식 인식은 실행 시 지정한 모델을 사용한다.
모델 원본 출력과 영역을 반환하며 PDF 좌표 변환·저장은 run.py에 맡긴다.
모델 초기화 시 다운로드와 캐시 생성이 발생할 수 있다.
생성자 설정은 parser_options(), 페이지별 predict 설정은 predict_options()가 정하며
run.py는 같은 함수의 반환값을 run.json에 기록한다.
`project_`로 시작하는 옵션은 PaddleOCR 생성자 옵션이 아니라 이 모듈이 모델 로딩 뒤 적용하는 프로젝트 보정이다.

옵션 근거는 설치된 PaddleOCR 3.7.0의 PPStructureV3 생성자와 predict다.
https://github.com/PaddlePaddle/PaddleOCR/blob/v3.7.0/paddleocr/_pipelines/pp_structurev3.py
"""

# 표준 라이브러리 copy의 deepcopy는 중첩 옵션을 복사해 라이브러리의 수정이 다음 페이지에 번지지 않게 한다.
from copy import deepcopy

# NumPy(별칭 np)는 PDF 렌더링에서 받은 uint8 BGR 배열의 타입을 표현한다.
import numpy as np

# 프로젝트 보정 옵션의 키 접두사와 표 입력 이미지 선택지다(P-13).
# "library_default": 라이브러리 그대로, 수식 영역을 흰색으로 칠한 페이지로 표를 인식한다.
# "restore_formula_regions": 수식 영역을 칠하기 전 픽셀로 되돌린 사본으로 표를 인식한다.
PROJECT_OPTION_PREFIX = "project_"
TABLE_INPUT_MODES = ("library_default", "restore_formula_regions")
# 줄 방향 판정 선택지다(2026-11-23, docs/parsing/log/2026-11-22_structure.md 5절).
# "library_default": 방향 분류 모델이 180도라고 하면 그대로 뒤집어 인식한다.
# "recognition_score": 180도 판정이 나온 줄만 뒤집은 쪽과 그대로인 쪽을 둘 다 인식해, 뒤집은 쪽 인식 점수가 더 높을 때만 뒤집는다.
TEXTLINE_ORIENTATION_MODES = ("library_default", "recognition_score")
# PaddleX 줄 방향 분류(PP-LCNet_x1_0_textline_ori)의 class_ids 정의다. 0은 0도, 1은 180도다(ocr/pipeline.py rotate_image).
UPRIGHT, ROTATED_180 = 0, 1
# 이 옵션이 생기기 전 실행 기록(run.json parser_options)에는 키가 없다. 없으면 그때의 동작(라이브러리 그대로)으로 읽는다.
ABSENT_PROJECT_OPTIONS = {"project_textline_orientation": "library_default"}

# 내부 결과 모듈은 JSON 변환·영역 검증·오류·시간 기록을 맡는다.
# VL과 같은 형식으로 저장하되 source와 요소 ID 접두사는 구분한다.
from .model_result import predict_page


def parser_options(device: str, formula_model: str, cpu_threads: int, *, overrides: dict | None = None) -> dict:
    """모델을 로딩하지 않고 실제 초기화와 실행 기록에 쓸 설정을 반환한다."""
    if not isinstance(device, str) or not device.strip():
        raise ValueError("device에 실행 장치를 지정해야 합니다.")
    if not isinstance(formula_model, str) or not formula_model.strip():
        raise ValueError("formula_model에 비교할 수식 모델 ID를 지정해야 합니다.")
    if type(cpu_threads) is not int or cpu_threads < 1:
        raise ValueError("cpu_threads는 양의 정수여야 합니다.")

    options = {
        # PaddlePaddle 실행 경로다. 프레임워크 이름을 인식 품질의 근거로 삼지 않는다.
        "engine": "paddle",
        "device": device,
        # 기본값은 run.py의 DEFAULT_CPU_THREADS가 정하며 CLI·실행 설정으로 바꿀 수 있다.
        "cpu_threads": cpu_threads,
        # Windows·PaddlePaddle 3.3.1·PaddleX 3.7.2의 실제 페이지 추론에서
        # oneDNN 경로가 pir::ArrayAttribute<pir::DoubleAttribute> 오류로 실패했다.
        # 설치된 PaddleOCR _common_args.py가 지원하는 옵션으로 oneDNN을 끄고
        # 일반 Paddle CPU 경로를 사용한다. 인식 품질 개선을 뜻하는 설정은 아니며
        # 가속을 끈 만큼 처리 시간이 늘어날 수 있다. 실행 기록에도 이 값을 남긴다.
        "enable_mkldnn": False,
        # 3.7.0 래퍼의 ocr_version은 v3·v4·v5만 허용한다.
        # v6를 그 옵션에 넣지 않고 설치된 구현이 받는 모델 이름을 직접 지정한다.
        "text_detection_model_name": "PP-OCRv6_medium_det",
        "text_recognition_model_name": "PP-OCRv6_medium_rec",
        # 수식 인식 모델은 OCR과 별개다. 실행에서 선택한 ID를 기록한다.
        "formula_recognition_model_name": formula_model,
        "use_formula_recognition": True,
        # 선정 페이지의 표·차트 정보를 보존하려는 설정이며 정확성은 원본과 대조한다.
        "use_table_recognition": True,
        "use_chart_recognition": True,
        # 현재 PDF 역변환은 렌더링 원점·배율·PDF 회전만 되돌린다.
        # 추가 회전·비선형 보정의 역매핑이 없어 페이지 전처리는 적용하지 않는다.
        # 이 설정이 인식 품질에 가장 좋다고 측정한 것은 아니다.
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        # 잘라낸 텍스트 줄의 0·180도 방향을 판단해 OCR에 사용한다.
        # 페이지 전체 이미지나 검출 좌표를 회전시키는 옵션과 구분한다.
        # 설치된 PaddleX 3.7.2의 GeneralOCR 기본값을 유지한다.
        "use_textline_orientation": True,
        # 도장은 직인·인장 속 글자를 뜻한다. 설치된 파이프라인의 기본값을 유지한다.
        # 표본에 도장이 없다고 확인한 것은 아니며 발견 시 별도 검토가 필요하다.
        "use_seal_recognition": False,
        # 원본 라벨·내용을 비교할 수 있도록 추가 서식화와 Markdown 라벨 제외를 끈다.
        "format_block_content": False,
        "markdown_ignore_labels": [],
        # 프로젝트 보정(P-13): 라이브러리는 수식 인식 뒤 페이지 이미지의 수식 영역을 흰색(255)으로 칠하고,
        # 그 이미지로 OCR과 표 인식을 한 다음에야 원래 픽셀로 되돌린다(layout_parsing/pipeline_v2.py:1102-1105, 1297-1301).
        # 표 머리글에 수식(ℓ1, AP50 등)이 있으면 표 구조 모델이 머리글 절반이 빈 이미지를 본다.
        # DETR p13 Table 4는 칠하지 않으면 머리글이 원본대로 10칸이 됐다(docs/parsing/log/2026-11-13_structure.md 5.3절).
        # 2026-11-15 결정: 표 인식에만 칠하기 전 이미지를 넣는다. OCR은 그대로 칠한 이미지를 써서 수식 글자를
        # 두 번 읽지 않고, 표 칸에 넣는 글자 후보(OCR 줄 + $수식$)도 라이브러리 그대로다.
        "project_table_input_image": "restore_formula_regions",
        # 프로젝트 보정(2026-11-23): 줄 방향 분류 모델이 똑바른 줄을 180도로 판정해 뒤집어 읽는 일이 있다.
        # 404쪽 실행에서 텍스트층이 있는 페이지의 180도 판정 줄은 텍스트층과의 유사도가 평균 0.459였다(그대로 둔 줄 0.963).
        # 180도 판정 줄만 양쪽으로 인식해 점수가 높은 쪽을 쓰면 0.823이 됐다. 실제로 돌아간 글자는 뒤집은 쪽 점수가 높아 그대로 뒤집힌다.
        "project_textline_orientation": "recognition_score",
    }
    options.update(deepcopy(overrides or {}))
    return options


def predict_options() -> dict:
    """페이지마다 predict()에 넘길 설정이다. run.py는 같은 함수로 run.json에 기록한다."""
    # 표 셀 검출·OCR 결과 배정 같은 표 처리 옵션은 v3.7.0에서 predict 전용 인자다.
    # 현재는 아무것도 넘기지 않아 라이브러리 기본값을 사용한다.
    # 빈 딕셔너리는 "기본값을 확인했다"는 뜻이 아니며, 실제 기본값은 라이브러리 버전에 따른다.
    return {}


class _Delegate:
    """하위 파이프라인 객체를 감싸 호출만 바꾸고 나머지 속성은 원래 객체에서 읽는다.

    실행 기록(experiments)이 formula_recognition_pipeline.formula_rec_model 같은 속성 경로로 모델 정보를 읽으므로
    함수로 바꿔 끼우면 그 경로가 끊긴다. __getattr__은 이 객체에 없는 속성을 원래 객체로 넘긴다.
    """

    def __init__(self, wrapped, call):
        self._wrapped = wrapped
        self._call = call

    def __call__(self, *args, **kwargs):
        return self._call(self._wrapped, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._wrapped, name)


def apply_table_input_image(parser, mode: str) -> None:
    """표 인식 하위 파이프라인이 수식을 칠하기 전 페이지 사본을 받게 한다. library_default면 바꾸지 않는다.

    수식 인식이 불릴 때(아직 칠하기 전) 입력 페이지의 사본을 객체 id로 보관하고, 표 인식이 같은 페이지
    배열로 불리면 그 사본을 대신 넘긴다. 수식 인식을 끄면 보관한 것이 없어 라이브러리 동작 그대로다.
    """
    if mode not in TABLE_INPUT_MODES:
        raise ValueError(f"project_table_input_image는 {TABLE_INPUT_MODES} 중 하나여야 합니다.")
    if mode == "library_default":
        return
    # 경로: PPStructureV3.paddlex_pipeline(병렬 래퍼)._pipeline(LayoutParsingPipelineV2).
    # 파이프라인은 self.formula_recognition_pipeline(images, ...)와 self.table_recognition_pipeline(image, ...)를 부른다.
    # 경로가 없으면 버전이 바뀐 것이므로 보정 없이 실행하지 않고 멈춘다.
    try:
        pipeline = parser.paddlex_pipeline._pipeline
        formula, table = pipeline.formula_recognition_pipeline, pipeline.table_recognition_pipeline
    except AttributeError as exc:
        raise RuntimeError("수식·표 인식 하위 파이프라인 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc
    unpainted = {}

    def formula_call(original, images, *args, **kwargs):
        # 페이지 묶음마다 새로 채운다. 이전 페이지 사본이 메모리를 잡거나 재사용된 id와 섞이지 않게 한다.
        unpainted.clear()
        for image in images:
            if isinstance(image, np.ndarray):
                unpainted[id(image)] = image.copy()
        return original(images, *args, **kwargs)

    def table_call(original, image, *args, **kwargs):
        return original(unpainted.get(id(image), image), *args, **kwargs)

    pipeline.formula_recognition_pipeline = _Delegate(formula, formula_call)
    pipeline.table_recognition_pipeline = _Delegate(table, table_call)


def apply_textline_orientation(ocr_pipeline, mode: str, log: list | None = None) -> None:
    """OCR 하위 파이프라인의 줄 방향 판정을 바꾼다. library_default면 바꾸지 않는다.

    PaddleX OCR 파이프라인은 방향 분류 결과의 class_ids만 읽어 줄 이미지를 180도 돌린 뒤 인식한다(ocr/pipeline.py 432~442행).
    여기서는 분류 모델을 감싸, 180도 판정이 나온 줄만 그대로인 이미지와 돌린 이미지를 같은 인식 모델로 읽고
    돌린 쪽 점수가 더 높을 때만 180도를 남긴다. 나머지 줄은 분류 결과 그대로다. 점수가 같으면 돌리지 않는다.
    log를 주면 180도 판정 줄마다 {"upright_score", "rotated_score", "rotated"}를 더한다.
    추가 비용은 180도 판정 줄 수의 두 배만큼의 인식이다(404쪽 실행에서 전체 줄의 약 0.7%).
    """
    if mode not in TEXTLINE_ORIENTATION_MODES:
        raise ValueError(f"project_textline_orientation은 {TEXTLINE_ORIENTATION_MODES} 중 하나여야 합니다.")
    if mode == "library_default":
        return
    # OCRPipeline은 병렬 래퍼이고 실제 모델은 안쪽 _pipeline(_OCRPipeline)에 있다.
    # 경로·속성이 없으면 버전이 바뀐 것이라, 보정을 조용히 빼지 않고 멈춘다.
    core = getattr(ocr_pipeline, "_pipeline", ocr_pipeline)
    if not all(hasattr(core, name) for name in ("use_textline_orientation", "text_rec_model", "rotate_image")):
        raise RuntimeError("OCR 파이프라인의 방향 분류·인식 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.")
    if not core.use_textline_orientation:
        return
    classifier, recognizer = core.textline_orientation_model, core.text_rec_model
    if isinstance(classifier, _Delegate):
        return

    def classify(original, images, *args, **kwargs):
        images = list(images)
        results = list(original(images, *args, **kwargs))
        flagged = [i for i, r in enumerate(results) if int(np.asarray(r["class_ids"]).ravel()[0]) == ROTATED_180]
        if not flagged:
            return results
        # 돌린 이미지는 라이브러리가 실제로 인식할 이미지와 같아야 하므로 파이프라인의 rotate_image를 쓴다(warpAffine).
        rotated_images = core.rotate_image([images[i] for i in flagged], [ROTATED_180] * len(flagged))
        # 한 줄의 두 방향을 [그대로, 돌린 것] 짝으로 이어 넣는다. 인식 모델은 묶음 안 최대 폭까지 오른쪽을 채우므로,
        # 짝이 같은 묶음에 들어가야 두 점수를 같은 조건으로 비교한다(묶음 크기가 짝수면 짝이 나뉘지 않는다).
        pairs = [image for i, turned in zip(flagged, rotated_images) for image in (images[i], turned)]
        reads = list(recognizer(pairs))
        for k, i in enumerate(flagged):
            upright, rotated = float(reads[2 * k]["rec_score"]), float(reads[2 * k + 1]["rec_score"])
            keep = rotated > upright
            if not keep:
                # 결과 객체는 dict 하위 클래스다. 원래 객체를 바꾸지 않고 class_ids만 바꾼 사본을 돌려준다.
                results[i] = {**results[i], "class_ids": np.array([UPRIGHT])}
            if log is not None:
                log.append({"upright_score": upright, "rotated_score": rotated, "rotated": keep})
        return results

    core.textline_orientation_model = _Delegate(classifier, classify)


def build_parser(device: str, formula_model: str, cpu_threads: int, *, overrides: dict | None = None):
    """명시한 설정으로 모델을 로딩하고 프로젝트 보정을 적용한다. 초기화 실패는 실행부에 전달한다."""
    options = parser_options(device, formula_model, cpu_threads, overrides=overrides)
    library = {k: v for k, v in options.items() if not k.startswith(PROJECT_OPTION_PREFIX)}
    project = {k: v for k, v in options.items() if k.startswith(PROJECT_OPTION_PREFIX)}
    unknown = set(project) - {"project_table_input_image", "project_textline_orientation"}
    if unknown:
        raise ValueError(f"알 수 없는 프로젝트 보정 옵션입니다: {sorted(unknown)}")
    orientation = {**ABSENT_PROJECT_OPTIONS, **project}["project_textline_orientation"]
    if orientation not in TEXTLINE_ORIENTATION_MODES:
        raise ValueError(f"project_textline_orientation은 {TEXTLINE_ORIENTATION_MODES} 중 하나여야 합니다.")

    # PaddleOCR의 PPStructureV3는 레이아웃·OCR·표·수식 모델을 연결한다.
    # 지연 import로 도움말·설정 조회만으로 모델을 로딩하지 않게 한다.
    from paddleocr import PPStructureV3

    parser = PPStructureV3(**library)
    # 줄 방향 보정은 표 입력 보정보다 먼저 건다. 표 파이프라인이 _Delegate로 감싸지면 속성 설정이 원래 객체에 닿지 않는다.
    # 페이지 전체 OCR(general_ocr_pipeline)과 표 파이프라인 안 OCR(있을 때)에 같은 판정을 쓴다.
    parser.project_textline_orientation_log = []
    try:
        pipeline = parser.paddlex_pipeline._pipeline
        table = getattr(pipeline.table_recognition_pipeline, "_pipeline", pipeline.table_recognition_pipeline)
        page_ocr, table_ocr = pipeline.general_ocr_pipeline, table.general_ocr_pipeline
    except AttributeError as exc:
        raise RuntimeError("OCR 하위 파이프라인 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc
    log = parser.project_textline_orientation_log
    apply_textline_orientation(page_ocr, orientation, log)
    if table_ocr is not None:
        apply_textline_orientation(table_ocr, orientation, log)
    # 표 파이프라인은 PP-StructureV3 설정(use_ocr_model: False)에서 OCR을 미리 만들지 않고, 표 방향 분류 등이 필요한
    # 첫 predict 때 create_pipeline으로 만든다(table_recognition/pipeline_v2.py 1221~1231행). 그때 만든 OCR에도 같은 규칙을 건다.
    if orientation != "library_default":
        create = table.create_pipeline

        def create_with_rule(config, **kwargs):
            created = create(config, **kwargs)
            if hasattr(getattr(created, "_pipeline", created), "textline_orientation_model"):
                apply_textline_orientation(created, orientation, log)
            return created

        table.create_pipeline = create_with_rule
    apply_table_input_image(parser, project["project_table_input_image"])
    return parser


def parse_image(parser, image: np.ndarray, page_id: str, *, predict_overrides: dict | None = None) -> dict:
    """VL과 구분한 source·요소 ID로 원본 결과와 영역을 반환한다.

    줄 방향 보정을 켠 파서면 이 페이지의 180도 판정 줄 기록을 project_textline_orientation에 남긴다.
    """
    options = predict_options()
    options.update(deepcopy(predict_overrides or {}))
    log = getattr(parser, "project_textline_orientation_log", None)
    if log is not None:
        log.clear()
    output = predict_page(
        parser,
        image,
        page_id,
        "pp_structure_v3",
        "structure",
        predict_options=options,
    )
    if log is not None:
        output["project_textline_orientation"] = {"classified_180": len(log),
                                                  "kept_upright": sum(not d["rotated"] for d in log),
                                                  "lines": list(log)}
    return output
