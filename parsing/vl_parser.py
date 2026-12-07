"""
PaddleOCR-VL 모델 로딩/페이지 이미지 추론/결과 정리를 담당하는 모듈이다.
BGR 이미지 배열을 입력받아 모델 원본 JSON과 공통 블록 목록을 반환한다.
추론 결과 변환 과정에서 발생한 오류와 처리 시간을 기록한다.

run.py가 이 모듈을 호출한다.
반환한 블록의 PDF 좌표 변환은 pdf_parser.py가 담당하고,
결과 저장과 bbox 시각화는 별도 모듈에서 수행한다.
모델 초기화 시 가중치 다운로드와 캐시 생성이 발생할 수 있다.

추론·JSON 변환·블록 정리·오류·시간 기록은 model_result.py에 위임한다.
생성자 설정은 parser_options(), 페이지별 predict 설정은 predict_options()가 정한다.
두 함수의 반환값을 run.py의 실행 기록과 실제 초기화·추론에 함께 사용해
run.json에 남긴 설정과 실제로 적용한 설정이 어긋나지 않게 한다.

설정 근거: PaddleOCR v3.7.0 생성자·predict와 공식 사용법.
https://github.com/PaddlePaddle/PaddleOCR/blob/v3.7.0/paddleocr/_pipelines/paddleocr_vl.py
https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/PaddleOCR-VL.html
"""

# 표준 라이브러리 copy의 deepcopy는 라이브러리가 중첩 실험 옵션을 바꿔도 다음 페이지의 설정을 보존한다.
from copy import deepcopy

# NumPy(별칭 np)는 pdf_parser.py가 만든 uint8 BGR 배열의 타입을 표현한다.
import numpy as np

# 프로젝트 보정 설정의 키 접두사다. 이 접두사가 붙은 키는 PaddleOCR 생성자 옵션이 아니라 이 모듈이 적용하는 보정이다.
# parser_options()에 함께 두어 run.json 기록·실험 설정 덮어쓰기·재개 호환성 검사를 기존 경로 그대로 탄다.
PROJECT_OPTION_PREFIX = "project_"
# VLM 입력 채널 순서. "bgr"은 라이브러리 로컬 경로 그대로(페이지 BGR 배열에서 자른 블록을 변환 없이 넣음),
# "rgb"는 넣기 직전에 채널을 뒤집는다.
VLM_CHANNEL_ORDERS = ("bgr", "rgb")

# 내부 결과 모듈: 모델 출력의 JSON 변환·영역 검증·실패 기록을 맡는다.
# json_builtin도 이 모듈에서 가져올 수 있도록 기존 공개 이름을 유지한다.
from .model_result import json_builtin, normalize_result_blocks, predict_page


def parser_options(device: str, cpu_threads: int, *, overrides: dict | None = None) -> dict:
    """모델을 로딩하지 않고 초기화 설정을 구성한다. 실행 기록에도 사용한다."""
    if not isinstance(device, str) or not device.strip():
        raise ValueError("device에 'cpu', 'gpu:0' 등의 장치를 지정해야 합니다.")
    if type(cpu_threads) is not int or cpu_threads < 1:
        raise ValueError("cpu_threads는 양의 정수여야 합니다.")

    options = {
        # 공식 API가 지원하는 버전을 명시해 향후 기본 버전 변경을 피한다.
        # v1.6의 우열을 이 프로젝트에서 측정했다는 뜻은 아니다.
        "pipeline_version": "v1.6",

        # 각 모델에 맞는 Paddle 정적/동적 실행 경로를 사용한다.
        # 선정한 실행 프레임워크는 PaddlePaddle이다. OCR 모델 이름과 구분한다.
        "engine": "paddle",
        "device": device,

        # 기본값은 run.py의 DEFAULT_CPU_THREADS가 정하며 CLI·실행 설정으로 바꿀 수 있다.
        # 이 값 하나로 모든 라이브러리의 스레드 수가 제한되지는 않는다.
        "cpu_threads": cpu_threads,

        # 외부 VLM 서버가 확인되지 않아 로컬 native 경로를 사용한다.
        # 개인 컨테이너에서 실행 가능한 속도·메모리인지 별도 측정해야 한다.
        "vl_rec_backend": "native",

        # 영역별 내용·좌표가 필요하므로 페이지 전체를 단일 문자열로 받지 않는다.
        "use_layout_detection": True,

        # 공식 기능: True이면 조건이 맞는 인접 영역의 이미지를 이어 붙여 첫 블록에서 한 번에
        # 인식하고, 나머지 블록은 빈 내용으로 둔 채 각자의 bbox만 유지한다.
        # 설치된 PaddleX 3.7.2의 파이프라인 기본값은 True다(paddleocr_vl/pipeline.py의
        # config.get("merge_layout_blocks", True)와 merge_blocks()).
        # 프로젝트 판단: 2026-10-27 실행의 게슈탈트 8페이지에서 오른쪽 문단이 왼쪽 블록의
        # 내용으로 기록되고 오른쪽 블록은 빈 문자열로 남았다. 청킹·검색은 bbox로 원문 위치를
        # 찾으므로 영역마다 따로 인식하도록 끈다.
        # 끈 상태의 품질·속도 효과는 아직 측정하지 않았다. 상자 경계에서 문장이 나뉘고
        # VLM 호출 수가 늘 수 있다. 같은 환경의 True 실행은 기록 설정의
        # pipeline_options로 이 값만 덮어써 비교한다.
        "merge_layout_blocks": False,

        # 공식 기능: 문서 방향 분류는 추가 회전, unwarping은 이미지 보정을 한다.
        # 프로젝트 판단: 현재 pixel_to_pdf_matrix는 렌더링 원점·배율·PDF 회전만
        # 되돌린다. 추가 회전의 역행렬이나 비선형 변형의 역매핑은 구현하지 않았다.
        # 여기서는 추가 방향 교정과 비선형 보정을 적용하지 않는다.
        # 따라서 입력 이미지와 bbox의 기준을 단순하게 유지하도록 둘 다 끈다.
        # 공식 반환 좌표가 추가 전처리 전으로 복원되는지는 활성화 시 다시 확인해야
        # 하며, 항상 좌표가 틀린다고 단정하는 설정은 아니다. 비선형 변형은 일반적으로
        # 6개 숫자의 아핀 행렬만으로 되돌릴 수 없다.
        # 품질 최적화 결론도 아니다. 잘못 돌아간 스캔·굴곡 문서는 불리할 수 있으므로
        # 원문과 비교해 별도 전처리 실험으로 다룬다. PDF 메타데이터 회전은 이미
        # pdf_parser.py의 렌더링에 반영되어 여기의 추가 방향 교정과 구분된다.
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,

        # 표본에 그래프가 있어 차트 인식을 시도한다. 값·축·범례의 정확성은
        # 검증되지 않았으므로 생성 내용을 정답 데이터처럼 사용하지 않는다.
        "use_chart_recognition": True,

        # 그림 영역에 글자가 포함된 표본을 다루므로 그림 내부 OCR도 시도한다.
        # 이 옵션이 모든 그림 속 문자를 복구한다는 보장은 없다.
        "use_ocr_for_image_block": True,

        # 도장(seal)은 문서에 찍힌 직인·인장이며, 여기서는 그 안의 글자를 뜻한다.
        # 이 옵션은 VL 파이프라인의 도장 영역 인식을 제어한다.
        # 근거: 설치된 PaddleX 3.7.2의 PaddleOCR-VL-1.6.yaml은 기본값이 False다.
        # 현재는 그 기본값을 유지한다. DATA_SPEC.md에 도장 관찰이 기록돼 있지 않지만
        # PDF에 도장이 없다고 확인한 것은 아니다. False의 품질상 이점도 미검증이다.
        # 도장 속 글자가 발견되면 같은 페이지에서 활성화 전후의 누락과 비용을 비교한다.
        # 공식 설정:
        # https://github.com/PaddlePaddle/PaddleX/blob/release/3.7/paddlex/configs/pipelines/PaddleOCR-VL-1.6.yaml
        "use_seal_recognition": False,

        # 모델 출력에 프로젝트가 별도 Markdown 서식을 덧붙이지 않기 위한 설정이다.
        # 표의 HTML·수식 표현 자체를 일반 문장으로 바꾸거나 정제하지 않는다.
        "format_block_content": False,

        # 나중에 Markdown을 만들더라도 머리말·각주 등을 자동 제외하지 않도록 한다.
        # 현재 저장하는 원본 JSON에 없던 내용이 이 설정으로 생기지는 않는다.
        "markdown_ignore_labels": [],
        
        # 공식 기능: True이면 입력 읽기·레이아웃·VLM 단계를 큐와 여러 스레드로
        # 연결한다. 대량 입력의 처리량을 높일 수 있다(공식 문서 및 PaddleX 구현).
        # 프로젝트 판단: 현재 run.py는 직접 렌더링한 한 장을 전달하고 그 결과·오류를
        # 저장한 뒤 다음 장으로 진행한다. 단계별 겹침보다 페이지 단위 추적을 우선해
        # 내부 큐를 끈다. CPU 커널까지 단일 스레드로 만든다는 뜻은 아니다.
        # 큐 비활성화의 품질·메모리·속도 이점은 측정하지 않았다. 전체 PDF 처리량이
        # 병목이면 다중 이미지 입력과 함께 큐 유무·최대 메모리를 통제 비교한다.
        "use_queues": False,

        # 프로젝트 보정(P-05): PaddleX 3.7.2 로컬 경로는 BGR 페이지 배열에서 자른 블록을 채널 변환 없이
        # VLM에 넣는다(paddleocr_vl/pipeline.py:301-353, doc_vlm/processors/common.py:447-464).
        # 같은 라이브러리의 서버 경로(doc_vlm/predictor.py:485)와 모델 카드 예제는 RGB로 넣는다.
        # 2026-11-15 결정: 공식 경로와 맞춰 RGB로 넣는다. 블록 실험에서 품질 영향의 방향이 일정하지 않았으므로
        # (docs/parsing/log/2026-11-13_vl.md 2절) 이 설정으로 만든 27페이지 실행을 이전 BGR 실행과 비교해 판단한다.
        # 레이아웃 검출 모델은 BGR 입력을 그대로 받는다. 바꾸는 것은 VLM 입력뿐이다.
        "project_vlm_input_channel_order": "rgb",
    }
    # 기록 설정에서 받은 변경값을 실제 초기화와 manifest에 함께 사용한다.
    # 기존 기본값의 교체와 실험 설정의 추가를 구분한다.
    options.update(deepcopy(overrides or {}))
    return options


def predict_options() -> dict:
    """페이지마다 predict()에 넘길 설정이다. run.py는 같은 함수로 run.json에 기록한다."""
    # 반복 억제·생성 길이 같은 생성 설정은 v3.7.0에서 생성자가 아닌 predict 인자다.
    # 이 설정을 바꿀 때는 이 함수만 고친다. 호출할 때마다 새 딕셔너리를 반환하므로
    # 호출부에서 값을 바꿔도 다음 호출의 설정에 영향을 주지 않는다.
    return {
        # rect는 공식 predict 옵션이다. 현재 공통 bbox 스키마가 축 정렬 사각형이므로
        # 영역을 원본 PDF 위에 표시할 수 있도록 사각형 bbox로 받는다.
        # 휘어진 영역의 정밀한 윤곽을 그대로 보존하는 설정은 아니다.
        "layout_shape_mode": "rect",
    }


def split_project_options(options: dict) -> tuple[dict, dict]:
    """PaddleOCR 생성자 옵션과 프로젝트 보정 옵션을 나눈다. 보정 옵션은 생성자에 넘기면 오류가 난다."""
    library = {k: v for k, v in options.items() if not k.startswith(PROJECT_OPTION_PREFIX)}
    project = {k: v for k, v in options.items() if k.startswith(PROJECT_OPTION_PREFIX)}
    return library, project


def rgb_vlm_inputs(inputs) -> list[dict]:
    """VLM predict 입력 목록의 image 배열을 BGR→RGB로 뒤집은 새 목록이다. 원래 배열은 바꾸지 않는다.

    파이프라인은 블록 crop(높이×너비×3 uint8 배열)을 넣는다. 다른 형식이 오면 조용히 넘기지 않고 멈춘다.
    라이브러리 버전이 바뀌어 입력 형식이 달라졌을 때 색 순서가 섞인 채 실행되는 것을 막기 위해서다.
    """
    converted = []
    for item in inputs:
        image = item.get("image") if isinstance(item, dict) else None
        if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3:
            raise TypeError("VLM 입력이 3채널 배열이 아닙니다. 라이브러리 버전과 입력 경로를 확인하세요.")
        # [..., ::-1]은 마지막 축(채널)을 거꾸로 읽는 view다. copy()로 연속 배열을 만들어 원래 crop과 분리한다.
        converted.append({**item, "image": image[..., ::-1].copy()})
    return converted


def apply_vlm_channel_order(parser, channel_order: str) -> None:
    """VLM 인식 모델의 predict만 감싸 입력 채널 순서를 바꾼다. "bgr"이면 아무것도 바꾸지 않는다."""
    if channel_order not in VLM_CHANNEL_ORDERS:
        raise ValueError(f"project_vlm_input_channel_order는 {VLM_CHANNEL_ORDERS} 중 하나여야 합니다.")
    if channel_order == "bgr":
        return
    # 경로: PaddleOCRVL.paddlex_pipeline(병렬 래퍼)._pipeline(_PaddleOCRVLPipeline).vl_rec_model.
    # 파이프라인은 self.vl_rec_model.predict(...)를 직접 부른다(paddleocr_vl/pipeline.py:513-523).
    # 경로가 없으면 버전이 바뀐 것이므로 보정 없이 실행하지 않고 멈춘다.
    try:
        model = parser.paddlex_pipeline._pipeline.vl_rec_model
        original = model.predict
    except AttributeError as exc:
        raise RuntimeError("VLM 인식 모델 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc

    def predict_rgb(inputs, *args, **kwargs):
        return original(rgb_vlm_inputs(inputs), *args, **kwargs)

    # 인스턴스 속성으로 덮어써 이 파서 객체의 이 모델에만 적용한다. 클래스와 다른 파이프라인은 그대로다.
    model.predict = predict_rgb


def build_parser(device: str, cpu_threads: int, *, overrides: dict | None = None):
    """명시한 설정으로 모델을 한 번 로딩하고 프로젝트 보정을 적용한다. 실패는 run.py에 전달한다."""
    library, project = split_project_options(parser_options(device, cpu_threads, overrides=overrides))
    unknown = set(project) - {"project_vlm_input_channel_order"}
    if unknown:
        raise ValueError(f"알 수 없는 프로젝트 보정 옵션입니다: {sorted(unknown)}")

    # PaddleOCR는 문서 분석 도구 모음이며 PaddleOCRVL은 그 안의 파이프라인이다.
    # 지연 import를 사용해 --help와 설정 조회만으로 모델 의존성을 로딩하지 않는다.
    from paddleocr import PaddleOCRVL

    parser = PaddleOCRVL(**library)
    apply_vlm_channel_order(parser, project["project_vlm_input_channel_order"])
    return parser


def normalize_blocks(raw: dict, page_id: str) -> list[dict]:
    """기존 호출부에서도 사용할 수 있는 VL 공통 블록 변환 함수다."""
    return normalize_result_blocks(raw, page_id, "paddleocr_vl", "vl")


def parse_image(parser, image: np.ndarray, page_id: str, *, predict_overrides: dict | None = None) -> dict:
    """원본 결과와 공통 블록을 반환한다. PDF 좌표는 run.py에서 추가한다."""
    # 원본 JSON은 함께 보존해 추가로 반환된 모델 필드가 사라지지 않게 한다.
    options = predict_options()
    options.update(deepcopy(predict_overrides or {}))
    return predict_page(
        parser,
        image,
        page_id,
        "paddleocr_vl",
        "vl",
        predict_options=options,
    )

