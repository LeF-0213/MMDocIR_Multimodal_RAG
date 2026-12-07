"""
파싱 결과의 한 페이지를 검사하는 순수 검사 모듈이다.
입력은 저장된 페이지 JSON이며, 출력은 측정값과 검토 항목이다.
원본을 수정하거나 모델을 호출하지 않는다. 파일 조회·결과 저장은 validate_run.py가 맡는다.
예외로 기준값(LIMITS)은 모듈을 불러올 때 configs/quality_checks.json에서 한 번 읽는다. 값이 빠지거나 형식이 틀리면 불러오기가 실패한다.
검사 통과는 원문 내용의 정확성 보장이 아니며, 반복 임계값은 개발용 초기값이다.
0.4.0부터 PDF 텍스트층(text_layer.py)과 모델 출력을 대조하는 신호를 더했다. 텍스트층은 모델이 아닌 원문 글자라
대조 기준으로 쓰되, 이미지 속 글자가 없고 단어 좌표가 어림값이라 신호는 검토 후보일 뿐이다.
"""

# 표준 라이브러리: html은 표 HTML의 문자 참조 복원, math는 좌표·기준값의 유한성을, re는 출력의 단어를 검사한다.
# Counter는 반복 횟수를 집계하고 HTMLParser는 표 태그와 병합 범위를 읽는다. Path는 기준값 설정 파일 경로다.
import html
import math
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

# 내부 모듈: common.files는 기준값 설정 파일을 엄격한 JSON으로 읽고(read_json) 실행 기록용 해시(file_hash)를 계산한다.
from common.files import file_hash, read_json

# 내부 모듈: text_layer는 저장된 텍스트층을 단어·줄·숫자로 꺼낸다. 모델 출력과 대조할 근거다.
# table_text_layer는 텍스트층으로 표 격자를 만들어 모델 표의 행 정렬을 잰다(0.5.0).
from . import table_text_layer, text_layer

# 0.2.0: 생략 가능한 표 종료 태그 허용, 미해결만 있는 페이지의 검토 상태 분리
# 0.3.0: 반복·길이 검사를 content_findings()로 분리, Structure 표 구조 토큰 상한(table_structure_limit) 추가
# 0.3.1: 번호 자릿수 상한을 LIMITS의 maximum_sequence_digits로 옮김. 값(9자리)과 판정은 0.3.0과 같다
# 0.4.0: 텍스트층 대조 신호(잘린 단어·표 숫자·표 열 수·그림 단어 재현율·블록 밖 줄), 내용 신호(영문 블록의 한중일 문자,
#        등차 숫자 행, 긴 등차 숫자열) 추가. 기존 규칙의 판정은 0.3.1과 같다
# 0.5.0: 잘린 단어 신호에서 블록 내용에 이미 있는 단어를 뺌(재인식으로 단어를 되찾은 블록의 거짓 양성).
#        그림 속 빠진 텍스트층 줄(visual_text_layer_missing_lines), 표 행 정렬(table_row_misalignment) 추가.
#        표 열 수 대조는 텍스트층으로 다시 만든 표의 열 범위 수로 센다(떨어진 통화 기호를 열로 세던 거짓 양성).
#        근거: docs/planning/PARSING_REMAINING_ISSUES_PLAN.md 2.1·2.5·2.8절
# 0.6.0: 텍스트층 단어를 공백 없이 붙은 span끼리 잇고(작은 대문자), 같은 span 안은 칸을 나누지 않는다. 표 열 수는 텍스트층으로 다시 만든 표가 clean_grid 검사를 통과할 때만 그 표로 센다.
#        그림 단어 재현율도 글꼴 하한 미만 글자를 뺀다. 글 블록의 텍스트층 단어 재현율 신호(text_block_text_layer_recall) 추가.
#        근거: docs/planning/PARSING_SIGNAL_FOLLOWUP_PLAN.md 2.2·3.1~3.4절
# 0.7.0: 낮은 점수 OCR 줄 신호(low_ocr_score) 추가. 기존 규칙의 판정은 0.6.0과 같다. 표 칸 글자 교정·후보 검사·아이콘 글자
#        거르기 기준값(보강이 읽는다)도 이 설정 파일에 더했다. 근거: docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 2·4·5절
RULE_VERSION = "0.7.0"
# 아래 수치는 개발용 초기값이며 환각 확정 기준이 아니다. 신호는 원본과 대조할 후보를 고를 뿐이다.
# 반복·길이 수치를 처음 정한 이유는 커밋·문서 어디에도 기록되지 않았다. 그래서 값마다 단위·역할과
# 저장된 실행에서 잰 분포만 적는다. 측정은 tools/limits_distribution.py로 2026-11-12에 했고, 대상은
# 파싱 실행 4개(VL 2026-10-27·2026-11-10, Structure 2026-10-28·2026-11-11)의 저장된 선정 페이지 블록 1,651개다.
# 이미 본 개발 표본이므로 일반적인 기준의 근거가 아니며, 평가 성능으로 쓰지 않는다.
# 기준값 이름이다. 값은 configs/quality_checks.json의 "limits"에만 둔다(코드와 설정에 같은 값을 두 번 두지 않으려고).
# 아래 주석은 각 값의 단위·역할과 정한 근거다. 값을 바꾸면 이 주석의 측정 근거도 함께 확인한다.
LIMIT_KEYS = (
    # 단위: \w+ 토큰 수. 이보다 짧은 블록은 반복 비율을 보지 않는다. 짧으면 우연한 반복도 비율이 높다.
    # 측정: 3~39토큰 블록 880개 중 최다 토큰 비율 0.5 이상은 10개였고 모두 4~5토큰 블록이다.
    "minimum_tokens",
    # 단위: 가장 많은 토큰 수 / 전체 토큰 수. 한 단어가 블록을 차지하는 반복을 찾는다.
    # 측정: 40토큰 이상 485개 중 최댓값 0.99(VL Toyota p2, 두 실행), 그다음 0.35. 표본에서는 0.35~0.99
    # 사이 어느 값이든 결과가 같아, 이 표본이 0.5라는 값 자체를 뒷받침하지는 않는다.
    "dominant_token_ratio",
    # 단위: 블록 content의 문자 수. 비정상적으로 긴 출력을 찾는다.
    # 측정: 최댓값 14,355(VL Toyota p2), 그다음 8,068(VL RAG 논문 p6 표). 정상적으로 긴 블록도 걸릴 수 있다.
    "maximum_characters",
    # 단위: 1 - 고유한 세 단어 묶음 수 / 전체 묶음 수. 한 단어 비율이 낮아도 문장이 반복되면 잡는다.
    # 측정: 40토큰 이상 중 최댓값 0.989(VL Toyota p2), 그다음 0.39. 0.39~0.989 사이면 표본 결과가 같다.
    "repeated_trigram_ratio",
    # 단위: 1씩 증가하는 번호의 연속 개수. 원문의 정상 목록일 수도 있어 표시만 한다.
    # 측정: 834(VL Toyota p7), 697(VL 슬라이드 p6), 63(Structure 슬라이드 p6), 그다음 3.
    # 3을 넘는 값이면 표본 결과가 같다.
    "long_sequence_length",
    # 단위: 번호 숫자의 자릿수. 이보다 긴 값은 연속 번호 검사에서 뺀다. 빠진 값은 신호로 남지 않는다.
    # Python int()는 기본 4,300자리를 넘는 문자열을 거부하고 큰 수는 변환 비용도 크므로 상한이 필요하다.
    # 측정: 10자리 이상은 Structure 슬라이드 p15의 '1994199519965' 같은 값뿐이고, 연도가 붙어 읽힌 형태다.
    "maximum_sequence_digits",
    # 단위: 병합을 펼친 표 격자의 칸 수. 품질 기준이 아니라 잘못된 rowspan·colspan의 자원 한도다.
    "maximum_grid_slots",
    # 단위: PDF point(1/72 inch). 같은 행렬로 다시 계산한 좌표의 부동소수점 비교용이며
    # 문장 위치의 허용 오차가 아니다.
    "coordinate_tolerance",
    # PP-StructureV3 표 구조 모델(SLANet_plus·SLANeXt_wired)의 inference.yml max_text_length다.
    # 디코더는 이 길이까지만 구조 토큰을 내므로, 이 수에 닿은 표는 뒤쪽 행이 잘렸을 수 있다.
    # 근거: docs/parsing/log/2026-11-11_structure.md 3.1절(RAG 논문 p6, 다시 센 구조 토큰 501개).
    "table_structure_tokens",

    # 아래는 0.4.0에서 더한 값이다. 근거는 docs/parsing/log/2026-11-13_vl.md·2026-11-13_structure.md의 원인 조사이며,
    # 개발 표본(선정 27페이지)에서 정한 값이라 일반 기준이 아니다. 판정은 검토 후보 표시만 한다.
    # 단위: 단어 넓이 중 블록 안에 든 비율. 어느 블록에도 상한 이상 들지 않고 하한 이상 걸친 단어를 "잘린 단어"로 본다.
    # 3M p9 Elected(블록과 겹침 0.40)가 걸리고, 재파싱 VL 12,417단어 중 9개가 걸렸다(P-06).
    "truncated_word_min_overlap",
    "truncated_word_max_overlap",
    # 영문 블록 안 한중일 문자 신호(P-07). 라틴 단어가 이 수 이상인 블록에서만 본다.
    "cjk_min_latin_tokens",
    # 단위: 한중일 문자 수 / (한중일 문자 수 + 라틴 글자 수). 이 비율 미만으로 섞이면 오인식 후보로 본다.
    # 일본어 그림처럼 한중일 문자가 많은 블록은 이 비율을 넘어 걸리지 않는다. RAG p3의 原始 2자가 대상이다.
    "cjk_minority_ratio",
    # 표·그림 텍스트층 대조에 필요한 최소 근거 수다. 근거가 적으면 우연한 차이가 신호가 된다.
    "table_text_layer_min_numbers",
    "visual_text_layer_min_words",
    # 단위: PDF point. 텍스트층 단어를 줄(세로 중심 차)과 칸(가로 간격)으로 묶는 기준이다.
    # DETR p13 Table 3 표 점수에서 쓴 조건(줄 3pt, 칸 간격 6pt)을 그대로 쓴다(P-10).
    "table_row_y_tolerance",
    "table_cell_gap",
    # 단위: 텍스트층 단어 중 블록 내용에도 있는 비율. NUS p9 그림(0.882)을 잡는 값이다(P-06 NUS).
    "visual_text_layer_recall",
    # 단위: PDF point(글꼴 크기). 그림 속 빠진 줄(0.5.0)은 이보다 작은 글자의 줄을 보지 않는다. 다른 페이지를 줄여 넣은
    # 섬네일 속 글자는 화면에서 읽을 수 없는 크기인데, 빠진 줄로 세면 다른 페이지 본문이 이 페이지 내용으로 들어간다.
    # 측정(선정 27페이지 그림 블록 안 줄): Toyota p2 섬네일 0.7~2.6pt, 그 밖의 그림 글자 4.5pt 이상. 두 무리 사이 값이다.
    "visual_text_layer_min_font_points",
    # 페이지 단위: 어느 블록에도 들지 않은 텍스트층 줄 수. Toyota p21은 18~23줄, 다른 페이지는 0~5줄이었다(P-03).
    "uncovered_text_lines",
    # 등차 숫자 행(P-15): 한 행에서 이 수 이상의 숫자가 0이 아닌 같은 차로 늘면 생성된 값의 후보로 본다.
    # 연도 머리 행(2006, 2007, …)은 정상이라 모든 값이 연도 범위인 행은 뺀다.
    # 열 방향은 한 열 안에서 이 수 이상 연속으로 같은 차인 구간을 본다. 슬라이드 p15 RGB 출력은 행이 아니라 열마다
    # ±100,000씩 7~8개가 이어졌다. 1씩 느는 정수(번호 열)와 연도 구간은 정상 값으로 보고 뺀다.
    # 27페이지 두 파서에서 이 조건에 걸린 것은 값 라벨이 없는 차트 두 개(슬라이드 p15, 산점도 p16)뿐이었다.
    "arithmetic_row_min_values",
    "year_range",
    # 긴 등차 숫자열(P-04): 출력의 숫자를 나온 순서대로 읽어 같은 차로 이어지는 길이. 숫자만 있는 줄이나 표 칸 안 소수처럼
    # 기존 연속 번호 검사(줄 머리 "N |"·"N.")가 못 보는 숫자 이어 세기를 잡는다. 슬라이드 p6 재인식 출력(58.5…131.5, 74개)이 대상이다.
    "arithmetic_run_length",

    # 아래는 0.6.0에서 더한 값이다. 근거는 docs/planning/PARSING_SIGNAL_FOLLOWUP_PLAN.md이고 개발 표본(선정 27페이지)에서 정했다.
    # 단위: 글꼴 크기 대비 비율(em). 같은 줄에서 공백 없이 맞붙은 span 사이 간격이 이 이하면 한 단어로 잇는다.
    # 측정: 맞붙은 span 235쌍의 간격은 중앙값 0.0em, 90% 0.05em, 99% 0.31em. 단어 사이 공백(약 0.25em)보다 충분히 작게 잡았다.
    "span_join_max_gap_em",
    # 글 블록 텍스트층 재현율 신호(P-23)를 볼 최소 텍스트층 단어 수다. 짧은 블록은 단어 하나 차이로 비율이 크게 흔들린다.
    "text_block_min_tokens",
    # 단위: 글 블록 안 텍스트층 단어 중 출력에도 있는 비율. 이 미만이면 OCR이 글을 깨뜨린 후보로 본다.
    # 측정: Structure 글 블록 248개 중 최솟값 0.0(Toyota p34 각주 `No une t.`), 하위 2% 0.6, 중앙값 1.0. 0.5~0.8은 숫자·단어가 붙은 출력이 대부분이다.
    "text_block_text_layer_recall",

    # 아래는 0.7.0에서 더한 값이다. 근거는 docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md이고 개발 표본(선정 27페이지)에서 정했다.
    # 단위: 단어 수. 표 칸 글자 교정(보강)이 다른 구간을 텍스트층 단어로 바꾸려면 옆에 있어야 하는 일치 단어 수다(계획 2.5절).
    # Toyota p34의 세 군데는 앞쪽 일치 단어가 모두 2개 이상이다. 1이면 흔한 단어 하나로 엉뚱한 구간을 붙일 수 있다.
    "table_cell_fix_min_match_tokens",
    # 단위: difflib 글자 비율(0~1). 칸 시작·끝에 붙어 한쪽만 일치 단어로 고정된 구간을 바꿀 때 모델 글자와 텍스트층 글자의 하한이다.
    # 측정(27쪽 개발 표본): 맞게 고칠 구간 Toyota p34 `81en`↔`18,917 yen` 0.57, `ar ues`↔`year as reference values` 0.40,
    # 이웃 구조의 줄을 끌어온 Toyota p32 `in their`↔다음 글머리 항목 0.13. 두 무리 사이 값이다.
    "table_cell_fix_min_edge_similarity",
    # 단위: 표 영역 텍스트층 단어(다중집합) 중 후보 표에 든 비율. 텍스트층으로 다시 만든 표·선 기준 표 후보의 채택 하한이다(계획 2.4절).
    # 숫자 없는 열이 통째로 빠진 후보를 숫자 검사로는 못 잡아 더했다. 값을 정한 측정은 docs/parsing/README.md "보강"에 적었다.
    "table_candidate_min_word_coverage",
    # 아이콘으로 보이는 OCR 글자 거르기(P-24, 계획 4.2절). 글자 수 이하이고 OCR 점수 미만이며, 텍스트층 단어 없는 그림 영역에 있고,
    # 문서 텍스트층에 없는 문자 체계인 OCR 줄을 검색 글에서 뺀다. RAG p4의 圆 0.176·园 0.344·次 0.092가 대상이고,
    # Toyota p7 붓글씨 일본어 줄(여러 글자)은 글자 수 조건에서 빠진다.
    "icon_token_max_chars",
    "icon_token_max_score",
    # 단위: OCR 인식 점수(rec_scores, 0~1). 이 미만인 OCR 줄 글자가 블록 내용에 남아 있으면 low_ocr_score 신호를 낸다(계획 5.3절).
    # 고치지 못하는 스캔 페이지 오인식을 평가에서 실패 원인별로 나누기 위한 표시다.
    # 측정: 27쪽 Structure OCR 줄 3,119개 중 0.5 미만 35개이고 대부분 깨진 글자였다(계획 4.1절).
    "ocr_line_min_score",
)

# 기준값 설정 파일과 그 스키마다. 저장소 루트의 configs/ 아래에 있고, 값을 바꿀 때는 이 파일만 고친다.
# 규칙 검사·재인식·표 재분할·보강·청킹이 모두 이 파일 하나를 읽고, 실행 기록(run.json)에 경로·해시·값을 남긴다.
QUALITY_CONFIG = Path(__file__).resolve().parent.parent / "configs" / "quality_checks.json"
QUALITY_SCHEMA = "project.quality_checks.v1"
# year_range만 [시작 연도, 끝 연도] 목록이고 나머지는 수다.
RANGE_KEYS = frozenset({"year_range"})


def load_limits(path: Path) -> tuple[dict, dict]:
    """기준값 설정 파일을 읽어 검사한다. 키가 LIMIT_KEYS와 정확히 같아야 하고 값은 수(year_range는 수 두 개의 목록)다.

    반환: (기준값 {이름: 값}, 실행 기록용 {"path", "sha256", "limits"}). 빠진 키나 모르는 키가 있으면 ValueError다.
    """
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != {"schema_version", "limits"} or config["schema_version"] != QUALITY_SCHEMA:
        raise ValueError(f"기준값 설정의 스키마·필드를 확인하세요: {path}")
    limits = config["limits"]
    if not isinstance(limits, dict) or set(limits) != set(LIMIT_KEYS):
        raise ValueError(f"limits 키가 LIMIT_KEYS와 다릅니다. 빠진 키: {sorted(set(LIMIT_KEYS) - set(limits or {}))}, "
                         f"모르는 키: {sorted(set(limits or {}) - set(LIMIT_KEYS))}")
    def number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    for key, value in limits.items():
        valid = (isinstance(value, list) and len(value) == 2 and all(map(number, value))) if key in RANGE_KEYS else number(value)
        if not valid:
            raise ValueError(f"기준값 {key}의 값 형식이 틀렸습니다: {value!r}")
    return dict(limits), {"path": str(path), "sha256": file_hash(path), "limits": dict(limits)}


# 모듈을 불러올 때 한 번 읽는다. LIMITS_RECORD는 각 단계가 run.json의 "quality_checks"에 그대로 저장한다.
LIMITS, LIMITS_RECORD = load_limits(QUALITY_CONFIG)
# 표 구조 토큰 상한을 적용할 파싱 출처다. VL 표는 VLM이 직접 만들어 이 상한과 관계없다.
STRUCTURE_TABLE_SOURCE = "pp_structure_v3"
# 표 구조 모델 사전의 구역 태그다. 각각 구조 토큰 하나로 센다.
STRUCTURE_SECTION_TOKENS = ("<thead>", "</thead>", "<tbody>", "</tbody>")
# 병합 범위 속성(colspan·rowspan)은 사전에서 값까지 포함한 토큰 하나다.
SPAN_ATTRIBUTE = re.compile(r'\s(?:colspan|rowspan)="\d+"')
TABLE_CELL = re.compile(r"<td(\s[^>]*)?>.*?</td>", re.IGNORECASE | re.DOTALL)
# content_findings()가 내는 규칙 이름이다. 블록 내용을 다른 글자로 바꿨을 때 다시 계산할 대상이다.
CONTENT_RULES = frozenset({"dominant_token", "repeated_trigrams", "long_number_sequence", "output_length",
                           "long_arithmetic_run", "cjk_in_latin_block"})
# 텍스트층과 대조하는 블록 라벨 묶음이다. 그림 단어 재현율은 글자가 그림 안에 있는 라벨만 본다.
VISUAL_LABELS = frozenset({"image", "chart"})
# 글 블록 텍스트층 재현율(0.6.0)을 보는 라벨이다. 두 파서 실행에서 나온 레이아웃 라벨 중 내용이 평문인 것이고,
# 수식(LaTeX)·표(HTML)·그림, 청크에서 빼는 머리말·꼬리말·쪽 번호는 뺀다. 모델 라벨 이름의 정의라 설정값이 아니다.
TEXT_BLOCK_LABELS = frozenset({"text", "paragraph_title", "doc_title", "figure_title", "footnote", "vision_footnote",
                               "aside_text", "vertical_text"})


class TableGrid(HTMLParser):
    """단일 표의 행·셀·병합 범위를 읽는다. 일반 HTML의 완전한 유효성 검사기는 아니다.

    HTML 표준은 </td>·</th>·</tr> 종료 태그의 생략을 허용한다(WHATWG HTML "Optional tags").
    다음 셀·행이 시작되거나 상위 요소가 닫히면 열린 셀·행을 닫은 것으로 본다.
    생략을 오류로 세면 정상 표가 구조 확인 불가로 분류된다.
    </table>은 생략할 수 없으므로 끝까지 닫히지 않은 표는 계속 거부한다.
    """

    # thead·tbody·tfoot의 시작·종료는 열린 행을 닫는다. 셀 위치 계산에는 영향이 없다.
    SECTION_TAGS = ("thead", "tbody", "tfoot")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None
        self.table_count = 0
        self.table_open = False

    def close_cell(self):
        if self.cell is not None:
            self.row.append(self.cell)
            self.cell = None

    def close_row(self):
        self.close_cell()
        if self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self.table_count += 1
            if self.table_count > 1:
                raise ValueError("한 블록의 중첩 표 또는 여러 표는 별도 처리가 필요합니다.")
            self.table_open = True
        elif tag in self.SECTION_TAGS:
            if not self.table_open:
                raise ValueError("표 바깥의 표 구역 태그입니다.")
            self.close_row()
        elif tag == "tr":
            if not self.table_open:
                raise ValueError("표 바깥의 행입니다.")
            self.close_row()
            self.row = []
        elif tag in ("td", "th"):
            # 행 없이 시작한 셀은 브라우저가 행을 만들어 주지만, 모델 출력의 구조 손상일 수
            # 있어 추정하지 않고 거부한다.
            if self.row is None:
                raise ValueError("행 바깥의 셀입니다.")
            self.close_cell()
            rowspan = int(attrs.get("rowspan", "1"))
            colspan = int(attrs.get("colspan", "1"))
            if min(rowspan, colspan) < 1:
                raise ValueError("현재 검사기는 양수 병합 범위만 지원합니다.")
            self.cell = (rowspan, colspan)

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            if self.cell is None:
                raise ValueError("열린 셀이 없습니다.")
            self.close_cell()
        elif tag == "tr":
            if self.row is None:
                raise ValueError("열린 행이 없습니다.")
            self.close_row()
        elif tag in self.SECTION_TAGS:
            self.close_row()
        elif tag == "table":
            if not self.table_open:
                raise ValueError("열린 표가 없습니다.")
            self.close_row()
            self.table_open = False

    def measure(self, html):
        """양수 병합 범위를 가진 단일 표를 검사한다. 생략 가능한 종료 태그는 허용한다."""
        self.feed(html)
        self.close()
        if (self.table_count != 1 or self.table_open
                or self.row is not None or self.cell is not None):
            raise ValueError("표·행·셀 구성을 확인할 수 없습니다.")
        if not self.rows:
            raise ValueError("표에 행이 없습니다.")

        # occupied는 rowspan으로 앞 행에서 차지한 자리도 포함한다.
        # 단순 td 개수 비교로 정상적인 병합 표를 오류 처리하는 일을 피한다.
        occupied = set()
        for r, row in enumerate(self.rows):
            c = 0
            for rowspan, colspan in row:
                while (r, c) in occupied:
                    c += 1
                if r + rowspan > len(self.rows):
                    raise ValueError("rowspan이 실제 행 수를 넘습니다.")
                if len(occupied) + rowspan * colspan > LIMITS["maximum_grid_slots"]:
                    raise ValueError("검사 자원 한도를 넘는 표입니다.")
                slots = {
                    (rr, cc)
                    for rr in range(r, r + rowspan)
                    for cc in range(c, c + colspan)
                }
                if occupied & slots:
                    raise ValueError("병합 셀이 서로 겹칩니다.")
                occupied.update(slots)
                c += colspan
        if not occupied:
            raise ValueError("표에 셀이 없습니다.")
        width = 1 + max(c for _, c in occupied)
        holes = len(self.rows) * width - len(occupied)
        return {"rows": len(self.rows), "columns": width, "unfilled_slots": holes}


def structure_token_count(html):
    """표 HTML을 표 구조 모델의 출력 토큰 수로 다시 센다. 셀 안 글자는 OCR 결과라 세지 않는다.

    모델 사전은 병합 없는 셀을 "<td></td>" 한 토큰으로 묶는다(merge_no_span_structure: true).
    병합 셀은 "<td", 속성마다 한 토큰, ">", "</td>"로 센다. 행은 "<tr>"·"</tr>" 두 토큰이다.
    html·body·table 태그는 후처리가 덧붙인 것이라 모델 토큰이 아니다.
    """
    count = sum(html.count(tag) for tag in STRUCTURE_SECTION_TOKENS)
    count += html.count("<tr>") + html.count("</tr>")
    for match in TABLE_CELL.finditer(html):
        attributes = match.group(1) or ""
        spans = len(SPAN_ATTRIBUTE.findall(attributes))
        count += 1 if not spans else 3 + spans
    return count


def content_measurements(content, label):
    """블록 내용 하나의 반복·길이 측정값이다. 임계값은 적용하지 않는다.

    content_findings()가 이 값에 LIMITS를 적용하고, tools/limits_distribution.py가 같은 값으로
    저장된 실행의 분포를 잰다. 측정과 판정을 나눠 두 곳이 같은 계산을 쓰게 한다.
    """
    # 표 태그 이름의 반복이 문자 반복 신호로 섞이지 않도록 태그를 제외한다.
    # 이 문자열은 검사에만 쓰며 원본 content에는 반영하지 않는다.
    text = re.sub(r"<[^>]*>", " ", content) if label == "table" else content
    tokens = re.findall(r"\w+", text.casefold())
    measured = {"tokens": len(tokens), "characters": len(content),
                "dominant_token": None, "dominant_count": 0, "dominant_ratio": None,
                "repeated_trigram_ratio": None}
    if tokens:
        token, count = Counter(tokens).most_common(1)[0]
        measured.update(dominant_token=token, dominant_count=count, dominant_ratio=count / len(tokens))
    trigrams = list(zip(tokens, tokens[1:], tokens[2:]))
    if trigrams:
        # 연속한 세 단어 묶음의 중복 비율이다. 긴 문장이 반복되면 한 단어의
        # 점유율이 낮아도 신호를 얻는다. 정상 반복도 표시될 수 있다.
        measured["repeated_trigram_ratio"] = 1 - len(set(trigrams)) / len(trigrams)

    # 번호 목록·차트의 연속 행 번호는 원문의 정상 목록일 수도 있다.
    # 표 행 머리 번호와 "1." 형식 번호를 이 순서로 따로 세어 각각의 최장 연속 길이를 남긴다.
    sequences = [
        re.findall(r"(?m)^\s*(\d+)\s*\|", content),
        re.findall(r"\b(\d+)\.", content),
    ]
    measured["sequence_lengths"] = []
    measured["skipped_long_numbers"] = []
    for values in sequences:
        measured["skipped_long_numbers"] += [v for v in values if len(v) > LIMITS["maximum_sequence_digits"]]
        numbers = [int(v) for v in values if len(v) <= LIMITS["maximum_sequence_digits"]]
        longest = streak = 1 if numbers else 0
        for previous, current in zip(numbers, numbers[1:]):
            streak = streak + 1 if current == previous + 1 else 1
            longest = max(longest, streak)
        measured["sequence_lengths"].append(longest)
    measured["arithmetic_run"] = arithmetic_run(text_layer.numbers(text))
    latin = sum(ch.isascii() and ch.isalpha() for ch in content)
    cjk = sum(text_layer.is_cjk(ch) for ch in content)
    measured["latin_tokens"] = len(re.findall(r"[A-Za-z]{2,}", content))
    measured["cjk_characters"] = cjk
    measured["cjk_ratio"] = cjk / (cjk + latin) if cjk + latin else 0.0
    return measured


def as_number(token):
    """정규화한 숫자 토큰을 float로 바꾼다. 소수 쉼표처럼 해석할 수 없으면 None이다."""
    try:
        return float(token)
    except ValueError:
        return None


def arithmetic_run(tokens):
    """숫자 토큰을 나온 순서대로 읽어 0이 아닌 같은 차로 이어지는 가장 긴 길이를 센다."""
    values = [v for v in (as_number(t) for t in tokens) if v is not None]
    longest = 1 if values else 0
    run, step = 1, None
    for previous, current in zip(values, values[1:]):
        difference = round(current - previous, 6)
        if difference != 0 and difference == step:
            run += 1
        else:
            run, step = 2, difference if difference != 0 else None
            if step is None:
                run = 1
        longest = max(longest, run)
    return longest


def arithmetic_rows(content, label):
    """표·차트 행 중 숫자가 같은 차로만 늘어나는 행을 찾는다(P-15). 모든 값이 연도인 행은 뺀다."""
    if label == "table":
        rows = [re.sub(r"<[^>]*>", " | ", row) for row in re.split(r"(?i)</tr>", content)]
    else:
        rows = content.splitlines()
    low, high = LIMITS["year_range"]
    found = []
    for row in rows:
        values = [v for v in (as_number(t) for t in text_layer.numbers(row)) if v is not None]
        if len(values) < LIMITS["arithmetic_row_min_values"]:
            continue
        if all(v.is_integer() and low <= v <= high for v in values):
            continue
        steps = {round(b - a, 6) for a, b in zip(values, values[1:])}
        if len(steps) == 1 and 0 not in steps:
            found.append({"direction": "row", "values": len(values), "step": steps.pop(), "row": row.strip()[:120]})
    return found


def value_grid(content, label):
    """표·차트 출력을 칸 글자의 2차원 목록으로 나눈다. 표는 td·th, 차트는 줄과 "|" 구분이다."""
    if label == "table":
        rows = [re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", row) for row in re.split(r"(?i)</tr>", content)]
    else:
        rows = [line.split("|") for line in content.splitlines()]
    return [row for row in rows if row]


def arithmetic_columns(content, label):
    """표·차트 열 중 같은 차로 이어지는 구간이 설정 길이 이상인 열을 찾는다(P-15 열 방향).

    칸마다 숫자가 정확히 하나일 때만 값으로 읽고, 아니면 구간을 끊는다. 1씩 느는 정수와 연도만으로 된 구간은 뺀다.
    """
    grid = value_grid(content, label)
    low, high = LIMITS["year_range"]
    minimum = LIMITS["arithmetic_row_min_values"]
    found = []
    for column in range(max((len(row) for row in grid), default=0)):
        values = []
        for row in grid:
            numbers = text_layer.numbers(re.sub(r"<[^>]*>", " ", row[column])) if column < len(row) else []
            values.append(as_number(numbers[0]) if len(numbers) == 1 else None)
        best, run, step, start = 0, 1, None, 0
        for index, (a, b) in enumerate(zip(values, values[1:])):
            if a is None or b is None:
                run, step = 1, None
                continue
            difference = round(b - a, 6)
            if difference != 0 and difference == step:
                run += 1
            else:
                run, step, start = (2, difference, index) if difference != 0 else (1, None, index)
            segment = values[start:index + 2]
            numbering = abs(difference) == 1 and all(v.is_integer() for v in segment)
            years = all(v.is_integer() and low <= v <= high for v in segment)
            if not numbering and not years:
                best = max(best, run)
        if best >= minimum:
            found.append({"direction": "column", "column": column, "run": best})
    return found


def content_findings(content, label):
    """블록 내용 하나의 반복·길이 신호를 (규칙, 근거) 목록으로 반환한다. 페이지 정보가 필요 없다.

    inspect_page와 재인식 단계(rerecognize.py)가 같은 기준으로 판정하도록 분리했다.
    """
    found = []
    measured = content_measurements(content, label)
    if measured["tokens"] >= LIMITS["minimum_tokens"]:
        if measured["dominant_ratio"] >= LIMITS["dominant_token_ratio"]:
            found.append(("dominant_token", {"token": measured["dominant_token"],
                                             "count": measured["dominant_count"],
                                             "ratio": measured["dominant_ratio"]}))
        if measured["repeated_trigram_ratio"] >= LIMITS["repeated_trigram_ratio"]:
            found.append(("repeated_trigrams", {"ratio": measured["repeated_trigram_ratio"]}))
    # 자동 삭제하거나 환각으로 확정하지 않고 긴 연속 구간만 표시한다. 두 형식 중 먼저 넘은 쪽을 근거로 남긴다.
    for length in measured["sequence_lengths"]:
        if length >= LIMITS["long_sequence_length"]:
            found.append(("long_number_sequence", {"length": length}))
            break
    if measured["characters"] > LIMITS["maximum_characters"]:
        found.append(("output_length", {"characters": measured["characters"]}))
    if measured["arithmetic_run"] >= LIMITS["arithmetic_run_length"]:
        found.append(("long_arithmetic_run", {"length": measured["arithmetic_run"]}))
    if (measured["latin_tokens"] >= LIMITS["cjk_min_latin_tokens"] and measured["cjk_characters"]
            and measured["cjk_ratio"] < LIMITS["cjk_minority_ratio"]):
        found.append(("cjk_in_latin_block", {"cjk_characters": measured["cjk_characters"],
                                             "ratio": measured["cjk_ratio"]}))
    return found


def table_output_numbers(content):
    """표 출력에 든 숫자 다중집합이다. HTML 태그를 먼저 지워 colspan="6" 같은 속성 값이 숫자로 섞이지 않게 한다."""
    return Counter(text_layer.numbers(re.sub(r"<[^>]*>", " ", content)))


def text_layer_findings(record, blocks, table_columns):
    """텍스트층과 블록을 대조한 (규칙, 요소 ID, 근거) 목록이다. 텍스트층이 없거나 회전된 페이지는 빈 목록이다.

    table_columns: {요소 ID: 출력 표의 열 수}. TableGrid로 잰 값이며 표 구조를 읽지 못한 표는 없다.
    """
    if not text_layer.has_text_layer(record):
        return []
    found = []
    boxes = [(b["element_id"], b["bbox_pdf_points"]) for b in blocks
             if isinstance(b.get("bbox_pdf_points"), list) and len(b["bbox_pdf_points"]) == 4]
    words = text_layer.text_words(record, LIMITS["span_join_max_gap_em"])

    # 잘린 단어(P-06): 단어가 어느 블록에도 충분히 들지 않고 어떤 블록에는 일부만 걸쳤다.
    # 0.5.0: 그 단어의 토큰이 모두 블록 내용에 있으면 모델이 단어를 읽은 것이라 뺀다. 위치만 보면 재인식으로 단어를
    # 되찾은 블록(3M p9 Elected)에도 신호가 남아 재인식 대상을 다시 고르게 된다.
    contents = {b["element_id"]: set(text_layer.word_tokens(b["content"])) for b in blocks}
    truncated = {}
    for word in words:
        word_area = text_layer.area(word["bbox"])
        if not word_area or not text_layer.WORD.search(word["text"]):
            continue
        shares = [(text_layer.intersection(word["bbox"], box) / word_area, eid) for eid, box in boxes]
        best, eid = max(shares, default=(0.0, None))
        if LIMITS["truncated_word_min_overlap"] <= best < LIMITS["truncated_word_max_overlap"]:
            if set(text_layer.word_tokens(word["text"])) <= contents.get(eid, set()):
                continue
            truncated.setdefault(eid, []).append({"word": word["text"], "overlap": round(best, 3)})
    for eid, items in truncated.items():
        found.append(("truncated_text_layer_word", eid, {"words": items}))

    # 블록 밖 텍스트층 줄(P-03): 검출 누락이나 겹침 제거로 내용이 사라진 페이지를 드러낸다.
    uncovered = [line["text"] for line in text_layer.text_lines(record)
                 if not any(text_layer.center_inside(line["bbox"], box) for _, box in boxes)]
    if len(uncovered) >= LIMITS["uncovered_text_lines"]:
        found.append(("uncovered_text_layer_lines", None, {"lines": len(uncovered), "examples": uncovered[:10]}))

    for block in blocks:
        box = block.get("bbox_pdf_points")
        if not isinstance(box, list) or len(box) != 4:
            continue
        inside = [w for w in words if text_layer.center_inside(w["bbox"], box)]
        eid, content = block["element_id"], block["content"]
        if block["label"] == "table":
            # 표 숫자 대조(P-10): 텍스트층에는 있는데 출력에 없는 숫자와 그 반대를 다중집합으로 센다.
            layer = Counter(n for w in inside for n in text_layer.numbers(w["text"]))
            output = table_output_numbers(content)
            if sum(layer.values()) >= LIMITS["table_text_layer_min_numbers"]:
                missing, added = layer - output, output - layer
                if missing:
                    found.append(("table_number_mismatch", eid,
                                  {"text_layer_numbers": sum(layer.values()), "missing": sorted(missing.elements()),
                                   "added": sorted(added.elements())}))
            settings = {"row_y_tolerance": LIMITS["table_row_y_tolerance"], "cell_gap": LIMITS["table_cell_gap"]}
            grid = table_text_layer.build_grid(inside, settings, LIMITS["year_range"]) if inside else None
            # 표 열 수 대조(P-10): 텍스트층 열 수를 출력 열 수와 비교한다. 머리글 어긋남은 숫자 대조로 보이지 않아 따로 센다.
            # 0.5.0: 텍스트층으로 다시 만든 표가 있으면 그 열 범위 수(통화 기호를 값 칸에 붙여 센 수)와 비교하고, 출력 열이 많은 경우(빈 열)도
            # 신호로 본다. 텍스트층으로 다시 만든 표가 없으면(데이터 값 줄 없음) 0.4.0처럼 한 줄의 가장 많은 칸 수가 출력보다 클 때만 본다.
            if eid in table_columns and inside:
                # 0.6.0: 텍스트층으로 다시 만든 표가 clean_grid 검사를 통과할 때만 열 범위 수를 믿는다. 칸마다 여러 줄 글이 든 표는 열 범위가 합쳐진다(Toyota p34 평가표).
                if grid is not None and table_text_layer.clean_grid(grid):
                    layer_columns = len(grid["bands"])
                    differs = layer_columns != table_columns[eid]
                else:
                    rows = text_layer.group_rows(inside, LIMITS["table_row_y_tolerance"])
                    layer_columns = max(text_layer.row_cells(row, LIMITS["table_cell_gap"]) for row in rows)
                    differs = layer_columns > table_columns[eid]
                if differs:
                    found.append(("table_column_mismatch", eid,
                                  {"text_layer_columns": layer_columns, "output_columns": table_columns[eid]}))
            # 표 행 정렬(P-11, 0.5.0): 텍스트층 한 줄에 함께 있는 숫자가 모델 표의 한 행(병합 칸을 펼친 행)에 함께 있지 않다.
            if grid is not None:
                aligned, total = table_text_layer.row_alignment(content, grid)
                if aligned < total:
                    found.append(("table_row_misalignment", eid, {"aligned_rows": aligned, "rows": total}))
        elif block["label"] in VISUAL_LABELS:
            # 그림 단어 재현율(P-06 NUS): 그림 안 텍스트층 단어 중 출력에도 있는 비율. 같은 단어가 여러 번 나오는 그림
            # (부채꼴마다 Economics)에서 한 번만 옮겨도 다 맞은 것으로 세지 않도록 횟수까지 맞춰 센다(다중집합).
            # 0.6.0: 글꼴 하한 미만 단어(다른 페이지 섬네일 글자)는 세지 않는다. 빠진 줄 신호와 같은 하한이다.
            legible = [w for w in inside if w.get("size") is None or w["size"] >= LIMITS["visual_text_layer_min_font_points"]]
            layer_tokens = Counter(t for w in legible for t in text_layer.word_tokens(w["text"]))
            if sum(layer_tokens.values()) >= LIMITS["visual_text_layer_min_words"]:
                output_tokens = Counter(text_layer.word_tokens(content))
                recall = sum((layer_tokens & output_tokens).values()) / sum(layer_tokens.values())
                if recall < LIMITS["visual_text_layer_recall"]:
                    found.append(("visual_text_layer_recall", eid,
                                  {"recall": round(recall, 3), "text_layer_tokens": sum(layer_tokens.values())}))
            missing = missing_visual_lines(record, box, content)
            if missing:
                found.append(("visual_text_layer_missing_lines", eid, {"lines": missing}))
        elif block["label"] in TEXT_BLOCK_LABELS:
            # 글 블록 텍스트층 재현율(P-23, 0.6.0): OCR이 작은 글씨를 깨뜨린 블록(`No une t.`)을 찾는다.
            measured = text_block_recall(inside, content)
            if measured is not None and measured["recall"] < LIMITS["text_block_text_layer_recall"]:
                found.append(("text_block_text_layer_recall", eid, measured))
    return found


def text_block_recall(words, content):
    """블록 안 텍스트층 단어 중 출력에도 있는 비율이다(다중집합). 단어가 text_block_min_tokens 미만이면 None이다.

    보강(enrich.py의 text_layer_text)도 같은 함수로 교체 대상을 고른다. 반환: {"recall", "text_layer_tokens"}.
    """
    layer = Counter(t for w in words for t in text_layer.word_tokens(w["text"]))
    total = sum(layer.values())
    if total < LIMITS["text_block_min_tokens"]:
        return None
    recall = sum((layer & Counter(text_layer.word_tokens(content))).values()) / total
    return {"recall": round(recall, 3), "text_layer_tokens": total}


def missing_visual_lines(record, box, content):
    """그림 영역 텍스트층 줄 중 단어 열이 출력에 이어서 나오지 않는 줄이다(P-06 NUS, 0.5.0).

    줄의 단어 토큰이 출력 토큰 흐름에 같은 순서로 붙어 나오면 찾은 것으로 보고 그 자리를 쓴 것으로 표시한다.
    반환 순서는 맞춰 본 순서(긴 줄 먼저)다.
    같은 단어가 반복되는 그림(NUS p9의 Business, Economics)에서 단어 다중집합으로 세면 다른 줄의 단어가 대신 세어져
    빠진 줄(- Business Economics)이 묻힌다. 모델이 줄 안 단어 순서를 바꿔 읽으면 빠진 줄로 잘못 셀 수 있다.
    보강(enrich.py의 visual_text_layer_lines)도 같은 함수로 빠진 줄을 고른다.
    """
    stream = text_layer.word_tokens(content)
    used = [False] * len(stream)
    missing = []
    lines = visual_lines(record, box)
    # 긴 줄부터 맞춘다. 한 단어 줄((BIZ))이 먼저 긴 구절(Two Minors (non-BIZ)) 안의 같은 단어를 차지하지 않게 한다.
    for line in sorted(lines, key=lambda item: -len(text_layer.word_tokens(item["text"]))):
        tokens = text_layer.word_tokens(line["text"])
        if not tokens:
            continue
        size = len(tokens)
        start = next((i for i in range(len(stream) - size + 1)
                      if stream[i:i + size] == tokens and not any(used[i:i + size])), None)
        if start is None:
            missing.append(line["text"].strip())
        else:
            used[start:start + size] = [True] * size
    return missing


def visual_lines(record, box):
    """그림 영역 안 텍스트층 줄 중 읽을 수 있는 크기(visual_text_layer_min_font_points 이상)의 줄이다.

    글꼴 크기가 없는 줄(크기를 저장하지 않은 기록)은 거르지 않는다.
    """
    return [line for line in text_layer.text_lines(record) if text_layer.center_inside(line["bbox"], box)
            and (line["size"] is None or line["size"] >= LIMITS["visual_text_layer_min_font_points"])]


def low_score_lines(raw, blocks):
    """블록 안 OCR 줄 중 점수가 ocr_line_min_score 미만이고 그 글자가 아직 블록 내용에 남은 줄이다(0.7.0).

    줄 중심이 블록 상자(렌더링 픽셀) 안에 있는 줄을 본다. 보강이 블록 내용을 텍스트층 글자로 바꿔 그 줄 글자가 사라졌으면
    신호를 내지 않는다. 반환: [(요소 ID, {"lines": [{"text", "score"}]})].
    """
    ocr = raw.get("overall_ocr_res") or {}
    lines = [{"text": t, "score": float(s), "box": list(map(float, b))}
             for t, s, b in zip(ocr.get("rec_texts", []), ocr.get("rec_scores", []), ocr.get("rec_boxes", []))
             if t.strip() and float(s) < LIMITS["ocr_line_min_score"]]
    found = []
    for block in blocks:
        box = block.get("bbox_image_pixels")
        if not isinstance(box, list) or len(box) != 4:
            continue
        # 표 HTML은 태그를 지우고 문자 참조(&amp;)를 풀어 단어 흐름을 만든다(table_text_layer.table_tokens).
        plain = html.unescape(re.sub(r"<[^>]*>", " ", block["content"]))
        stream = table_text_layer.table_tokens(block["content"])
        kept = []
        for line in lines:
            if not text_layer.center_inside(line["box"], box):
                continue
            tokens = text_layer.word_tokens(line["text"])
            present = (table_text_layer.contains_sequence(stream, tokens) if tokens
                       else line["text"].strip() in plain)
            if present:
                kept.append({"text": line["text"], "score": round(line["score"], 3)})
        if kept:
            found.append((block["element_id"], {"lines": kept}))
    return found


def review_status(findings):
    """의심·확정 오류가 있으면 검토 필요, 확인하지 못한 항목만 있으면 미해결로 나눈다.

    원본 PDF가 없어 해시를 대조하지 못한 페이지를 내용이 의심되는 페이지와 같은 상태로
    세면 검토 대상 수가 부풀고 실제 신호가 묻힌다.
    """
    if any(f["status"] in ("confirmed_error", "suspected") for f in findings):
        return "needs_review"
    return "unresolved" if findings else "not_reviewed"


def box(value):
    """bool·NaN·역전·면적 0을 허용하지 않는 사각형 검사다."""
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError("bbox에는 숫자 네 개가 필요합니다.")
    if any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        for v in value
    ):
        raise ValueError("bbox에는 유한한 숫자가 필요합니다.")
    if value[2] <= value[0] or value[3] <= value[1]:
        raise ValueError("bbox가 역전됐거나 면적이 0입니다.")
    return value


def inspect_page(record):
    """확정 가능한 형식·계산 오류와 원본 검토가 필요한 신호를 구분한다."""
    findings = []
    tables = []

    def add(rule, status, element_id, evidence):
        findings.append({
            "rule": rule,
            "status": status,
            "element_id": element_id,
            "evidence": evidence,
        })

    if not isinstance(record, dict):
        raise ValueError("페이지 JSON은 객체여야 합니다.")
    parsing = record["parsing"]
    if not isinstance(parsing, dict):
        raise ValueError("parsing은 객체여야 합니다.")
    blocks = parsing["blocks"]
    if not isinstance(blocks, list):
        raise ValueError("parsing.blocks는 목록이어야 합니다.")
    if parsing.get("status") in ("failed", "skipped"):
        add("processing_status", "unresolved", None,
            {"page_status": record.get("status"),
             "parser_status": parsing.get("status")})
    render = record["render"]
    matrix = render["pixel_to_pdf_matrix"]
    if (
        not isinstance(matrix, list) or len(matrix) != 6
        or any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(v) for v in matrix)
    ):
        raise ValueError("유한한 숫자 여섯 개의 좌표 행렬이 필요합니다.")
    a, b, c, d, e, f = matrix
    width, height = render["width"], render["height"]
    if (type(width) is not int or type(height) is not int
            or width <= 0 or height <= 0):
        raise ValueError("양수 이미지 크기가 필요합니다.")

    # raw의 순번을 공통 블록의 source_list_index와 연결한다.
    # 원본 라벨·내용·bbox를 바꾸지 않고 병합 정보만 검사 근거로 읽는다.
    raw = parsing.get("raw") or {}
    if not isinstance(raw, dict):
        raise ValueError("raw는 객체 또는 null이어야 합니다.")
    raw = raw.get("res", raw)
    if not isinstance(raw, dict):
        raise ValueError("raw.res는 객체여야 합니다.")
    raw_blocks = raw.get("parsing_res_list", [])
    if not isinstance(raw_blocks, list):
        raise ValueError("raw parsing_res_list는 목록이어야 합니다.")
    groups = {}
    seen = set()

    for block in blocks:
        if not isinstance(block, dict):
            raise ValueError("블록은 객체여야 합니다.")
        eid = block["element_id"]
        if not isinstance(eid, str) or not eid:
            raise ValueError("비어 있지 않은 요소 ID가 필요합니다.")
        if eid in seen:
            add("duplicate_id", "confirmed_error", eid, {"value": eid})
        seen.add(eid)
        content = block["content"]
        if not isinstance(content, str):
            raise ValueError("블록 내용은 문자열이어야 합니다.")
        index = block["source_list_index"]
        if type(index) is not int or not 0 <= index < len(raw_blocks):
            add("raw_mapping", "unresolved", eid, {"index": index})
        else:
            original = raw_blocks[index]
            if (content != original.get("block_content")
                    or block.get("bbox_image_pixels") != original.get("block_bbox")):
                add("raw_mapping", "confirmed_error", eid, {"index": index})
            gid = original.get("group_id")
            if gid is not None:
                groups.setdefault(str(gid), []).append((eid, bool(content.strip())))

        try:
            x0, y0, x1, y1 = box(block["bbox_image_pixels"])
            # x'=a*x+c*y+e, y'=b*x+d*y+f인 아핀 변환이다.
            # 회전된 페이지도 포함하므로 네 꼭짓점으로 PDF 사각형을 다시 구한다.
            points = [
                (a*x + c*y + e, b*x + d*y + f)
                for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
            ]
            expected = [
                min(x for x, _ in points), min(y for _, y in points),
                max(x for x, _ in points), max(y for _, y in points),
            ]
            actual = box(block["bbox_pdf_points"])
            error = max(abs(x-y) for x, y in zip(expected, actual))
            if error > LIMITS["coordinate_tolerance"]:
                add("coordinate_mapping", "confirmed_error", eid, {"max_error": error})
            if min(x0, y0) < 0 or x1 > width or y1 > height:
                add("image_bounds", "confirmed_error", eid, {"bbox": [x0,y0,x1,y1]})
        except (KeyError, TypeError, ValueError) as exc:
            add("coordinate_structure", "confirmed_error", eid, {"reason": str(exc)})

        for rule, evidence in content_findings(content, block["label"]):
            add(rule, "suspected", eid, evidence)
        if block["label"] in ("table", "chart"):
            rows = arithmetic_rows(content, block["label"]) + arithmetic_columns(content, block["label"])
            if rows:
                add("arithmetic_sequence_rows", "suspected", eid, {"rows": rows})

        if block["label"] == "table":
            try:
                measured = TableGrid().measure(content)
                tables.append({"element_id": eid, **measured})
                if measured["unfilled_slots"]:
                    add("table_grid", "suspected", eid, measured)
            except (ValueError, TypeError) as exc:
                add("table_grid", "unresolved", eid, {"reason": str(exc)})
            # 구조 토큰이 모델 상한에 닿은 표는 뒤쪽 행이 잘리고 남은 글자가 마지막 칸에 몰렸을 수 있다.
            # 내용은 고치지 않고 신호만 남긴다. 프로젝트가 만든 내용(content_origin이 있는 블록, 예: 표 재분할로 조각마다
            # 상한 아래에서 인식해 이은 표)은 모델 한 번의 출력이 아니므로 이 상한을 적용하지 않는다.
            if parsing.get("source") == STRUCTURE_TABLE_SOURCE and not block.get("content_origin"):
                tokens_used = structure_token_count(content)
                if tokens_used >= LIMITS["table_structure_tokens"]:
                    add("table_structure_limit", "suspected", eid,
                        {"structure_tokens": tokens_used, "limit": LIMITS["table_structure_tokens"]})

    if parsing.get("source") == STRUCTURE_TABLE_SOURCE:
        for eid, evidence in low_score_lines(raw, blocks):
            add("low_ocr_score", "suspected", eid, evidence)

    for gid, members in groups.items():
        if len(members) > 1 and any(not filled for _, filled in members):
            add("merged_content_scope", "suspected", None,
                {"group_id": gid, "members": [eid for eid, _ in members]})
    columns = {t["element_id"]: t["columns"] for t in tables}
    for rule, eid, evidence in text_layer_findings(record, blocks, columns):
        add(rule, "suspected", eid, evidence)
    return {
        "page_id": record["page_id"],
        "processing_status": record["status"],
        "review_status": review_status(findings),
        "block_count": len(blocks),
        "tables": tables,
        "findings": findings,
    }
