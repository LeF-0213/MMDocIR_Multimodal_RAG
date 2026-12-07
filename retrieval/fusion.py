"""채널별 검색 결과를 평가 단위(페이지)로 모으고 여러 채널의 순위·점수를 하나로 합친다.

전체 위치: Qdrant 후보(채널별 청크·페이지) → 페이지 집계·결합〔현재〕 → 리랭킹
입력: 채널마다 [{"page_id", "score", ...}] 점수 내림차순 목록과 결합 설정 하나. 출력: [(페이지 ID, 결합 점수)] 내림차순.
     trichef만 채널 목록에 없는 후보의 채널 점수(completed)를 더 받는다.

결합 방식(설정 "method")
- rrf:     순위만 쓴다. 페이지 점수 = Σ 가중치 × 1/(k + 채널 순위). 채널마다 점수 분포가 달라도 영향을 받지 않는다
           (Cormack et al., 2009).
- combsum: 채널마다 점수를 정규화한 뒤 가중 합(Fox & Shaw, TREC-2). 정규화는 최소-최대(Lee, SIGIR 1997)다.
- combmnz: combsum 값에 그 페이지의 정규화 점수가 0보다 큰 채널 수를 곱한다(Fox & Shaw의 "0이 아닌 점수 수").
           여러 채널이 함께 찾은 페이지를 더 올린다. 최소-최대에서 채널의 마지막 페이지는 0이라 그 채널은 세지 않는다.
- dbsf:    채널마다 평균 μ와 표본 표준편차 σ로 [μ - nσ, μ + nσ]를 0~1로 옮긴 뒤 가중 합. Qdrant 하이브리드 검색 문서의
           Distribution-Based Score Fusion 설명(문서를 옮긴 페이지 기준, Qdrant는 n = 3)을 따른 이 프로젝트의 구현이다.
           Qdrant 소스로 표준편차 종류와 범위 밖 값 처리를 확인하지 않았으므로 Qdrant 결과와 같다고 보장하지 않는다.
           범위 밖 값은 0~1로 자른다. n은 설정의 sigmas다.
- trichef: 페이지 점수 = sqrt(Σ (가중치 × 채널 코사인)²). Tri-CHEF v1.1 식 (1) s = sqrt(A² + (αB)² + (βC)²)의 형태다
           (Song et al., Zenodo 2026, §III-C). 실수 점수의 제곱합이라 복소수 Hermitian 내적·위상 계산과 같지 않다.
           정규화하지 않은 원래 코사인을 쓰므로, 후보 합집합의 모든 페이지에 모든 채널 점수가 있어야 한다.
           채널 목록(상위 k_retrieve)에 없는 페이지의 점수는 검색 단계가 따로 계산해 completed로 넘긴다(retrieval/run.py).
           계산하지 않은 점수를 0으로 채우지 않는다. 0으로 채우면 한 채널에만 나온 페이지가 근거 없이 불리해진다.
           음수 코사인 처리(negative_scores): 논문 본문에는 처리 방법이 없다. keep은 식을 그대로 따라 제곱하므로
           -0.8이 +0.8과 같은 크기로 기여한다. clip은 음수를 0으로 바꾼 뒤 제곱한다. 두 방식을 설정으로 비교한다.
점수를 쓰는 방식(combsum·combmnz·dbsf)은 한 질의의 검색 결과(상위 k_retrieve) 안에서만 정규화한다. 그래서 점수 차이가
같아도 후보 수가 다르면 정규화 값이 달라진다. 가중치는 컬렉션 이름별이고, 주지 않으면 모두 1이다.
trichef의 가중치는 식 (1)의 α·β 자리다(채널 코사인에 곱한 뒤 제곱). 논문 배포값 α = 0.4, β = 0.2는 SigLIP2·BGE-M3·DINOv2의
점수 척도 차이를 맞춘 값이라 다른 모델 조합에 그대로 옮기지 않는다.
가중치를 평가 데이터로 고르면 평가 결과가 부풀려지므로, 고를 때는 평가와 겹치지 않는 개발용 질문을 쓴다.
"""

# 표준 라이브러리: math.sqrt는 trichef의 제곱근, statistics는 DBSF의 평균·표준편차다.
import math
import statistics

FUSION_METHODS = ("rrf", "combsum", "combmnz", "dbsf", "trichef")
# trichef의 음수 코사인 처리. keep: 그대로 제곱, clip: 0으로 바꾼 뒤 제곱.
NEGATIVE_SCORE_POLICIES = ("keep", "clip")
# 점수를 쓰는 방식과 그 방식이 받는 정규화. dbsf는 정규화가 방식 자체에 들어 있다.
SCORE_NORMALIZATIONS = ("minmax",)
# 한 채널의 점수가 모두 같을 때(후보 1개 포함)의 정규화 값이다. 나눌 범위가 0이라 순서 정보가 없다.
# Qdrant DBSF 설명(하이브리드 검색 문서를 옮긴 페이지에서 확인, 원문 미확인)도 이 경우 0.5를 준다.
# 최소-최대도 같은 값을 써서 방식끼리 비교할 때 이 경우가 차이를 만들지 않게 한다.
TIED_SCORE = 0.5


def pages_by_max(hits):
    """청크 결과를 페이지로 모은다. 한 페이지의 여러 청크 중 가장 높은 점수를 그 페이지 점수로 쓴다.

    max는 근거가 한 청크에만 있어도 페이지를 올린다. 같은 페이지 청크가 상위를 독점하는 것을 막는 효과도 있다.
    반환: [{"page_id", "score", "best_record_id"}] 점수 내림차순, 같은 점수는 페이지 ID 순으로 고정.
    """
    best = {}
    for page_id, score, record_id in hits:
        if page_id not in best or score > best[page_id]["score"]:
            best[page_id] = {"page_id": page_id, "score": score, "best_record_id": record_id}
    return sorted(best.values(), key=lambda item: (-item["score"], item["page_id"]))


def minmax(scores):
    """최소-최대 정규화. 가장 높은 점수가 1, 가장 낮은 점수가 0이 된다. 후보가 없으면 빈 목록이다."""
    if not scores:
        return []
    low, high = min(scores), max(scores)
    if high == low:
        return [TIED_SCORE] * len(scores)
    return [(s - low) / (high - low) for s in scores]


def distribution_normalize(scores, sigmas):
    """DBSF 정규화. μ - nσ를 0, μ + nσ를 1로 옮기고 범위 밖은 자른다. σ는 표본 표준편차다."""
    if len(scores) < 2 or len(set(scores)) == 1:
        return [TIED_SCORE] * len(scores)
    mean, spread = statistics.mean(scores), statistics.stdev(scores)
    low, width = mean - sigmas * spread, 2 * sigmas * spread
    return [min(1.0, max(0.0, (s - low) / width)) for s in scores]


def contributions(pages, variant):
    """한 채널의 페이지 목록을 결합 방식에 맞는 값(가중치 곱하기 전)으로 바꾼다."""
    method = variant["method"]
    if method == "rrf":
        return [1.0 / (variant["k"] + rank) for rank in range(1, len(pages) + 1)]
    scores = [p["score"] for p in pages]
    if method == "dbsf":
        return distribution_normalize(scores, variant["sigmas"])
    return minmax(scores)


def fuse(channel_pages, variant, collections, completed=None):
    """채널별 페이지 목록을 결합 설정 하나로 합친다.

    channel_pages: 채널 순서대로 페이지 목록. collections: 같은 순서의 컬렉션 이름(가중치 찾기용).
    completed: trichef에만 쓴다. 채널 순서대로 {페이지 ID: 점수 또는 None}(채널 목록에 없던 후보의 점수).
    한 채널에만 나온 페이지도 그 채널의 몫만 받는다(trichef 제외). 반환은 점수 내림차순, 같은 점수는 페이지 ID 순.
    """
    if variant["method"] == "trichef":
        return sum_of_squares(channel_pages, variant, collections, completed)
    weights = variant.get("weights") or {}
    scores, found = {}, {}
    for name, pages in zip(collections, channel_pages):
        weight = weights.get(name, 1.0)
        for page, value in zip(pages, contributions(pages, variant)):
            scores[page["page_id"]] = scores.get(page["page_id"], 0.0) + weight * value
            found[page["page_id"]] = found.get(page["page_id"], 0) + (value > 0)
    if variant["method"] == "combmnz":
        scores = {page: value * found[page] for page, value in scores.items()}
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def candidate_pages(channel_pages):
    """후보 합집합: 어느 채널 목록에든 나온 페이지 ID(정렬). trichef와 점수 채우기(retrieval/run.py)가 같은 정의를 쓴다."""
    return sorted({page["page_id"] for pages in channel_pages for page in pages})


def sum_of_squares(channel_pages, variant, collections, completed):
    """Tri-CHEF 식 (1)의 형태로 합친다. 후보는 모든 채널 목록의 합집합이다.

    점수가 None인 채널은 그 페이지의 레코드가 그 채널에 없다는 뜻이다(예: 청크가 하나도 없는 페이지의 텍스트 채널).
    이 경우 기여는 0이다. 논문도 정보가 없는 축의 임베딩을 영 벡터로 두어 C = 0으로 만든다(§III-C, Mov/Rec).
    계산하지 않은 점수(채널 목록에도 completed에도 없음)는 오류로 멈춘다.
    """
    if completed is None or len(completed) != len(channel_pages):
        raise ValueError("trichef는 채널마다 후보 합집합의 점수(completed)가 필요합니다.")
    weights = variant.get("weights") or {}
    candidates = candidate_pages(channel_pages)
    totals = dict.fromkeys(candidates, 0.0)
    for name, pages, extra in zip(collections, channel_pages, completed):
        known = {page["page_id"]: page["score"] for page in pages} | extra
        weight = weights.get(name, 1.0)
        for page_id in candidates:
            if page_id not in known:
                raise ValueError(f"{name} 채널 점수를 계산하지 않은 후보입니다: {page_id}")
            score = known[page_id]
            if score is None:
                continue
            if variant["negative_scores"] == "clip":
                score = max(0.0, score)
            totals[page_id] += (weight * score) ** 2
    return sorted(((page_id, math.sqrt(total)) for page_id, total in totals.items()),
                  key=lambda item: (-item[1], item[0]))
