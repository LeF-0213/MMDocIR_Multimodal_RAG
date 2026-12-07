# 검색·리랭킹·검색 평가

작성일: 2026-11-15.

```text
PDF → 파싱 → 청킹 → 임베딩 → 인덱싱 → 검색·평가〔현재〕
```

- 구현 코드: [retrieval/run.py](../../retrieval/run.py)(검색 진입점), [fusion.py](../../retrieval/fusion.py)(페이지 집계·결합 방식),
  [rerank.py](../../retrieval/rerank.py)(리랭커), [evaluation/retrieval.py](../../evaluation/retrieval.py)(검색 점수)
- 설정 파일: `configs/retrieval.json`, `configs/evaluation_retrieval.json`(질문 파일이 준비되면 만든다. 아직 없음),
  [configs/questions.json](../../configs/questions.json)(MMDocIR 정답 파일 → 질의·정답 파일 변환, [evaluation/mmdocir_questions.py](../../evaluation/mmdocir_questions.py))

질문마다 채널별로 Qdrant를 검색하고, 페이지 단위로 모아 결합한 뒤 리랭커로 다시 정렬한다.
결합과 리랭킹은 설정을 여러 개 둘 수 있다. 한 번의 검색 결과로 방식마다 순위를 만들고, 평가가 방식마다 점수를 낸다(2026-11-21 추가).
점수는 별도 평가 단계가 정답 파일과 비교해 낸다. 검색 단계는 정답 파일을 읽지 않는다.

## 1. 결정 사항과 이유

| 항목 | 결정 | 이유·한계 |
|---|---|---|
| 평가 단위 | 페이지 | 이미지 채널은 페이지 하나가 벡터 하나라 페이지보다 작은 단위를 낼 수 없다. 세 채널을 같은 단위로 비교하려고 페이지로 맞췄다. 레이아웃(영역) 단위 평가는 텍스트 채널 보조 평가로 검토 중이다 |
| 검색 범위 | 질문이 걸린 문서 안 | 2026-11-15 결정. 질문 파일에 `document_name`을 두고 Qdrant payload 필터로 그 문서의 레코드만 검색한다. 필터는 유사도 계산 전에 적용돼 상위 k가 모두 그 문서에서 나온다 |
| 채널 검색 | 채널(컬렉션)마다 그 컬렉션을 만든 임베딩 설정으로 질의를 인코딩 | 문서와 질의를 같은 모델·지시문으로 인코딩해야 같은 공간에서 비교된다 |
| 청크 → 페이지 | 페이지별 최고 점수 청크(max) | 근거가 청크 하나에만 있어도 페이지가 올라간다. 같은 페이지 청크가 상위를 독점하지 않는다 |
| 결합 | 다섯 방식을 설정(`fusion.variants`)마다 비교: RRF, CombSUM, CombMNZ, DBSF, Tri-CHEF 제곱합. 방식마다 채널별 가중치(`weights`)를 줄 수 있다 | 아래 "결합 방식" 표. 어느 방식이 나은지는 측정 전이다. 가중치는 평가 데이터로 고르지 않는다 |
| 리랭킹 | Qwen3-VL-Reranker-2B. 설정(`rerank.variants`)마다 모델, 입력(페이지 이미지·페이지 글·둘 다), 후보를 가져올 결합 설정, `k_rerank`를 고른다 | 질문과 페이지를 함께 읽어 더 정밀하게 판정한다. 점수는 yes/no 로짓 차이이며 확률이 아니다. CPU에서 이미지 입력 쌍당 약 20초(4스레드 실측)라 후보 수를 제한한다. 같은 (모델, 입력, 질문, 페이지) 점수는 한 번만 계산해 설정끼리 나눠 쓴다. 창 밖 페이지는 결합 순서대로 뒤에 붙인다 |
| 리랭킹 글 입력 | 청킹 실행의 청크 글을 페이지별로 청크 순서대로 빈 줄로 이음. `max_chars`보다 길면 앞부분만 | 리랭커는 쌍마다 모델을 돌려 글 길이가 시간·메모리를 정한다. 텍스트 채널이 있으면 그 채널이 임베딩한 청크 파일과 해시가 같아야 한다. 잘린 페이지는 요약에 남긴다 |
| 글이 없는 페이지 | 청크가 하나도 없는 페이지(모든 블록 제외)는 글 입력에서 판정하지 않고 점수 받은 페이지 뒤에 결합 순서대로 둔다. 이미지+글 입력은 이미지만 넘긴다 | 빈 글로 매긴 점수는 뜻이 없다. 해당 페이지 목록과 판정하지 않은 쌍 수를 요약에 남긴다 |
| 모델 적재 | 한 번에 하나씩 올리고 내림 | 컨테이너 메모리 한도가 16GiB이고 2B float32 모델 하나가 약 13GB를 쓴다 |
| 질의와 라벨 분리 | 질문 파일은 `query_id`·`document_name`·`question`만 허용, 정답은 `qrels.jsonl`로 따로 | 정답이 검색 입력에 섞이지 않게 한다. 다른 필드가 있으면 실행을 거부한다 |
| 개발용·평가용 분할 | 문서 단위. 문서 ID(문서명 SHA-256) 순 앞 `dev_documents`(3)개 문서가 개발용, 나머지가 평가용(2026-11-22 결정). 9개 문서에서 개발용 26문항, 평가용 28문항([questions_20261122T114951364834Z](../../outputs/questions_20261122T114951364834Z/)) | 결합 가중치·리랭킹 설정 개선은 개발용 질문으로만 하고 평가용 점수는 한 번만 잰다. 같은 문서의 질문이 양쪽에 있으면 문서에 맞춘 설정이 평가 점수를 부풀린다. 결과를 보고 고르지 않으려고 해시 순 규칙으로 나눴다. 3개는 9개 문서의 1/3이고 측정해 고른 값이 아니다. 문항이 적어 점수 차이의 신뢰 구간이 넓다 |
| 정답 페이지 번호 | MMDocIR `page_id`를 문서 안 0부터 센 위치로 보고 프로젝트 페이지 ID `<문서 ID>:p<page_id + 1>`로 바꿈 | 공식 평가 코드(github.com/MMDocRAG/MMDocIR `search.py`·`metric_eval.py`, main 브랜치, commit 미확인)가 page_id를 문서 페이지 목록의 0부터 세는 위치와 바로 비교한다. 규칙이 문서에 적혀 있지는 않아, 변환할 때 문서마다 `page_indices` 범위 쪽수가 PDF 쪽수와 같고 page_id가 0 이상 쪽수 미만인지 확인한다(9개 문서 모두 통과). 공식 지표는 Recall@1·3·5(질문 평균, 여러 정답 페이지는 부분 점수)다 |

### 결합 방식

| 방식 | 계산 | 특징 |
|---|---|---|
| `rrf` | Σ 가중치 × 1/(k + 채널 순위) (Cormack et al., 2009) | 순위만 써서 점수 분포 차이에 영향을 받지 않는다. 설정 `k` |
| `combsum` | 채널마다 최소-최대 정규화(Lee, 1997) 뒤 가중 합(Fox & Shaw, TREC-2) | 점수 차이의 크기를 반영한다. 한 채널의 이상치가 정규화를 끌 수 있다 |
| `combmnz` | combsum × 그 페이지의 정규화 점수가 0보다 큰 채널 수 | 여러 채널이 함께 찾은 페이지를 더 올린다. 최소-최대에서 채널의 마지막 페이지는 0이라 세지 않는다 |
| `dbsf` | 채널마다 평균과 표본 표준편차로 [μ − nσ, μ + nσ]를 0~1로 옮겨 자른 뒤 가중 합 | Qdrant 하이브리드 검색 문서의 Distribution-Based Score Fusion 설명(Qdrant는 n = 3)을 따른 이 프로젝트의 구현. Qdrant 소스로 표준편차 종류와 범위 밖 값 처리를 확인하지 않아 Qdrant 결과와 같다고 보장하지 않는다. 설정 `sigmas` |
| `trichef` | sqrt(Σ (가중치 × 채널 코사인)²). [Tri-CHEF v1.1](https://zenodo.org/records/20046344/files/Tri-CHEF_paper_v1.1.pdf) §III-C 식 (1) s = sqrt(A² + (αB)² + (βC)²)의 형태 | 정규화하지 않은 원래 코사인을 쓴다. 그래서 후보 합집합의 모든 페이지에 모든 채널 점수가 있어야 하고, 채널 목록에 없던 페이지의 점수를 따로 계산한다(아래). 가장 큰 채널이 점수 크기를 정하고 다른 채널은 작은 가산점이 된다(논문의 설명). 실수 점수의 제곱합이며 복소수 Hermitian 내적·위상과 같지 않다. 설정 `negative_scores` |

- 정규화는 한 질의의 검색 결과(상위 `k_retrieve`) 안에서 한다.
- 점수가 모두 같거나 후보가 하나면 순서 정보가 없어 0.5를 준다(`TIED_SCORE`).

**Tri-CHEF 제곱합의 세부 결정**(2026-11-22 추가, 논문 본문 확인 범위)

| 항목 | 이 프로젝트 | 논문 |
|---|---|---|
| 후보 | 모든 채널의 상위 `k_retrieve` 페이지 합집합. 다른 결합 방식과 같은 후보라 결합법만의 효과를 비교할 수 있다 | 후보를 어떻게 모으는지 적혀 있지 않다(FAISS `IndexFlatIP` 전수 검색을 쓴다는 언급만 있음) |
| 빠진 채널 점수 | (질의, 채널)마다 한 번, 문서 필터와 빠진 페이지 목록 필터를 걸고 `query_points_groups`(페이지별 최고 레코드 하나, 전수 비교)로 채운다. 텍스트 채널은 청크 최고 점수다. 0으로 채우지 않는다. 채널 검색이 근사 검색이어도 채우기는 전수 비교라, 채우기 방식을 요약에 따로 남긴다 | 해당 없음 |
| 채널에 레코드가 없는 페이지 | 기여 0(점수 `null`로 기록) | 정보가 없는 축은 임베딩을 영 벡터로 두어 C = 0(§III-C, Mov/Rec) |
| 거리 함수 | 모든 채널이 COSINE 컬렉션이어야 한다(인덱싱 요약의 `distance`로 확인, 아니면 실행 거부) | 채널 내부 코사인 |
| 음수 코사인 | `negative_scores`: `keep`(그대로 제곱), `clip`(0으로 바꾼 뒤 제곱) 둘 다 비교 | 처리 방법이 적혀 있지 않다 |
| 가중치 α·β | `weights`(컬렉션별, 코사인에 곱한 뒤 제곱). 주지 않으면 1 | 배포값 α = 0.4, β = 0.2. "인코더 사이 점수 척도 차이를 흡수하는 채널 가중치"라고만 하고 고른 방법은 적혀 있지 않다 |

- `keep`은 -0.8이 +0.8과 같은 크기로 기여한다. 실제 점수에 음수가 얼마나 있는지는 요약의 `negative_channel_scores`로 본다.
- 논문의 α·β는 SigLIP2·BGE-M3·DINOv2 조합의 값이라 이 프로젝트 모델에 옮기지 않는다. 가중치는 평가와 겹치지 않는 개발용 질문으로 정한다.
- 논문의 `α_IM`(BGE-M3 축 안에서 캡션과 본문 임베딩을 섞는 비율)은 위 α와 다른 값이다.

## 2. 데이터 흐름

```text
queries.jsonl {query_id, document_name, question}  +  indexing 실행(컬렉션 → 임베딩 실행)
  → search_channel(): 채널마다 질의 인코딩 → query_points(문서 필터, 상위 k_retrieve) → pages_by_max()
  → complete_scores(): trichef 설정이 있을 때만, 후보 합집합에서 채널 목록에 없던 페이지의 채널 점수를 정확 검색으로 계산
  → fuse(): 결합 설정마다 채널별 페이지 목록 결합
  → rerank_variants(): 리랭킹 설정마다 지정한 결합 결과의 상위 k_rerank 페이지를 지정한 모델·입력으로 다시 정렬
  → outputs/retrieval_*/ run.json · rankings.jsonl · summary.json

rankings.jsonl + qrels.jsonl {query_id, page_id, relevance}
  → evaluation.retrieval: 시스템별(channel:<컬렉션>, fused:<결합 설정>, rerank:<리랭킹 설정>) 지표와
    final_system 하나 기준 질의별 실패 단계
  → outputs/evaluation_retrieval_*/ run.json · per_query.jsonl · summary.json
```

## 3. 지표와 실패 단계

질의 하나, 관련 페이지 집합 R, 순위 목록 L에 대해 계산하고 질의 평균을 낸다. 관련성은 이진이다.

| 지표 | 정의 |
|---|---|
| Recall@k | (R ∩ L[:k]의 원소 수) ÷ (R의 원소 수) |
| Hit@k | `R ∩ L[:k]`가 비어 있지 않으면 1 |
| MRR@k | 첫 관련 페이지 순위 r ≤ k면 1/r, 아니면 0 |
| nDCG@k | 이진 이득의 DCG를 이상 순위(최대 k개)의 DCG로 나눈 값 |

관련 페이지가 없는 질의는 평균에서 빼고 따로 센다. 실패 단계는 평가 설정 `final_system`(`fused:<이름>` 또는 `rerank:<이름>`)의
최종 순위로, 첫 관련 페이지 하나만 보고 판정한다. `not_in_candidates`는 결합 결과가 아니라 채널 결과에서 본다.
결합만 최종으로 고르면 리랭킹 창이 없어 `outside_rerank`는 나오지 않는다.

| 단계 | 뜻 | 살펴볼 곳 |
|---|---|---|
| `not_in_candidates` | 어느 채널도 k_retrieve 안에서 찾지 못함 | 파싱·청킹·임베딩·질의 표현 |
| `outside_rerank` | 결합 순위가 k_rerank 밖 | 후보 수·결합 |
| `ranked_below_final` | 리랭킹 창 안이었지만 최종 순위가 k_final 밖 | 리랭킹 |
| `hit` | 최종 순위가 k_final 이내 | — |

MMDocIR 공식 평가의 K 값과 계산 방식은 아직 확인하지 않았다. 이 지표는 프로젝트 자체 지표다.

## 4. 실행

```bash
python -m retrieval.run --check          # 설정·질문 파일만 확인. 문서별 질문 수를 보여 준다
set -a; source .env; set +a              # 텍스트 채널이 있으면 질의 인코딩에 API 키가 필요하다
python -m retrieval.run
python -m evaluation.retrieval           # 정답 파일은 이 단계만 읽는다
```

### 설정 예시

설정 파일은 질문 파일이 준비되면 만든다. 아래는 형식 예시이며 경로·값은 실제 실행 전에 정한다.

```json
{
  "schema_version": "project.retrieval.v2",
  "fusion": {"variants": [
    {"name": "rrf", "method": "rrf", "k": 60, "weights": null},
    {"name": "combsum", "method": "combsum", "normalization": "minmax", "weights": null},
    {"name": "combmnz", "method": "combmnz", "normalization": "minmax", "weights": null},
    {"name": "dbsf", "method": "dbsf", "sigmas": 3, "weights": null},
    {"name": "trichef_keep", "method": "trichef", "negative_scores": "keep", "weights": null},
    {"name": "trichef_clip", "method": "trichef", "negative_scores": "clip", "weights": null}
  ]},
  "rerank": {
    "enabled": true,
    "page_image_run": "../outputs/<파싱 실행>",
    "page_text": {"chunking_run": "../outputs/<청킹 실행>", "max_chars": 4000},
    "models": {"qwen3_vl_2b": {"repo_id": "Qwen/Qwen3-VL-Reranker-2B", "revision": "<commit>", "device": "cpu",
                               "dtype": "float32", "cpu_threads": 4, "instruction": "<지시문>"}},
    "variants": [
      {"name": "image", "model": "qwen3_vl_2b", "input": "image", "fusion": "rrf", "k_rerank": 10},
      {"name": "text", "model": "qwen3_vl_2b", "input": "text", "fusion": "rrf", "k_rerank": 10},
      {"name": "image_text", "model": "qwen3_vl_2b", "input": "image_text", "fusion": "rrf", "k_rerank": 10}
    ]
  }
}
```

나머지 필드(`indexing_run`, `queries`, `selection`, `output_root`, `qdrant`, `collections`, `k_retrieve`, `search`)는 바뀌지 않았다.
평가 설정에는 `final_system`이 더해졌다(스키마 `project.evaluation_retrieval.v2`).
한 번에 바꾸는 변수를 통제하려면, 결합 방식을 비교할 때는 리랭킹을 끄거나 같은 리랭킹 설정을 결합 방식마다 하나씩 둔다.
리랭킹 입력을 비교할 때는 결합 설정과 `k_rerank`를 같게 둔다.

## 5. 출력 형식

- `rankings.jsonl`: 질의마다 `query_id`·`document_name`·`question`, `channels`(컬렉션별 `[{page_id, score, best_record_id}]`),
  `completed_scores`(`{컬렉션: {page_id: 점수 또는 null}}`, trichef용으로 채운 점수, trichef가 없으면 빈 객체),
  `fused`(`{결합 설정 이름: [{page_id, score}]}`), `reranked`(`{리랭킹 설정 이름: [{page_id, rerank_score, fused_rank}]}`,
  리랭킹을 끄면 빈 객체). `fused_rank`는 그 리랭킹 설정이 후보를 가져온 결합 설정에서의 순위다.
  평가([evaluation/retrieval.py](../../evaluation/retrieval.py))가 읽는다.
- `summary.json`(검색): 문서별 질의 수, 검색 범위, `rankings.jsonl` 해시, 채널별 인코딩·검색 시간,
  점수 채우기 기록(`score_completion`: 검색 방식, Qdrant 호출 수, 레코드 없는 채널 점수 수, 음수 채널 점수 수, 시간, trichef가 없으면 null), 리랭커 기록
  (모델별 적재·쌍 시간, 계산한 쌍 수, 글 입력의 청크 해시·잘린 페이지·글 없는 페이지).
- `per_query.jsonl`·`summary.json`(평가): 질의별 관련 페이지·실패 단계·시스템별 지표, 전체 평균과 실패 단계 수.

## 6. 알려진 한계

- 지금 인덱스는 선정 27페이지뿐이라 문서마다 후보가 1~5장이다. 이 상태의 Recall@3 이상은 자명하게 높고,
  정답이 선정 페이지 밖에 있으면 찾을 수 없다. 전체 페이지 인덱싱은 파싱 개선을 확인한 뒤 진행한다.
- 리랭커가 CPU에서 느려 후보 수와 질의 수가 실행 시간을 정한다.

## 7. 현재 상태

코드와 단위 테스트까지 작성했다. 질문 파일·정답 파일과 설정 파일이 없어 실제 검색과 평가는 실행하지 않았다.
2026-11-21에 결합 네 방식과 리랭킹 설정 여러 개를 비교하도록 바꿨다(단위 테스트만, 실제 모델로 글·이미지+글 입력을 돌려 보지 않음).
2026-11-22에 Tri-CHEF 제곱합(`trichef`)과 빠진 채널 점수 채우기를 더했다(단위 테스트와 가짜 Qdrant 객체로만 확인, 실제 Qdrant에서 실행하지 않음).
