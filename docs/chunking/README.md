# 구조 기반 청킹

작성일: 2026-11-10. 재파싱·재인식 결과로 입력 변경: 2026-11-11. 설계 문서와 실행 기록 분리: 2026-11-12.

```text
PDF → 파싱 → 청킹〔현재〕 → 임베딩 → 인덱스 → 검색·평가
```

- 구현 코드: [chunking/run.py](../../chunking/run.py)(진입점·입출력), [structure.py](../../chunking/structure.py)(페이지별 청크 생성),
  [tables.py](../../chunking/tables.py)(표 변환), [tokens.py](../../chunking/tokens.py)(토큰 측정·분할)
- 설정 파일: [configs/chunking.json](../../configs/chunking.json)
- 실행 기록: [청킹 기록 타임라인](log/README.md)

파싱 결과의 레이아웃 블록을 검색 단위 청크로 나눈다. 청크마다 원래 블록 ID·페이지·PDF 좌표·
입력 페이지 JSON 해시를 남겨, 검색 결과에서 원문 위치로 돌아갈 수 있게 한다.

## 1. 결정 사항과 이유

| 항목 | 결정 | 이유·한계 |
|---|---|---|
| 분할 방식 | 구조 기반 하나 | 2026-11-10 프로젝트 결정. 기본 커리큘럼의 "고정 길이 vs 구조 기반" 비교는 하지 않는다. 비교 기준선이 없으므로 구조 기반이 고정 길이보다 낫다고 주장하지 않는다 |
| 청크 경계 | 한 페이지 안 | 선정 페이지가 연속하지 않아(예: 3·4·6쪽) 페이지를 넘는 문맥을 확인할 수 없다 |
| 입력 | 병합 해제 재파싱의 VL·Structure 실행 둘 다 + VL 재인식 결과 | 같은 설정으로 두 파서 결과의 청크 수·길이·제외 블록을 비교한다. 2026-11-11에 기준 파싱 실행에서 바꿨다 |
| 표 표현 | 행별 "열 제목: 값" + 원본 HTML 보존. 값이 하나도 없는 열의 제목 글은 표 끝에 한 줄로 따로 남김(2026-11-23) | 값마다 열 제목을 붙여 조각만 봐도 숫자의 의미가 남게 한다. 원본은 `table.source_content`에 둔다. 머리글 규칙이 본문 행을 머리글로 잘못 보면 그 글이 값 없는 열 제목이 되어 청크에서 사라졌다([C-15](log/2026-11-23_structure.md#2-표-변환-값이-없는-열의-머리글-글)) |
| 길이 측정 | Qwen3-Embedding-8B 토크나이저 | 텍스트 임베딩 우선 후보. 실제 임베딩 입력과 같은 기준으로 세려고 토크나이저 파일만 받고 가중치는 받지 않았다 |
| 최대 생성 길이에 닿은 VL 블록 | 재인식 글자로 바꾸거나, 복구하지 못하면 청크에서 빼고 사유를 남긴다 | 2026-11-11 결정. 한도에서 잘린 반복 출력은 원문이 아님을 확인했다([VL 최대 생성 길이까지 반복](../parsing/log/2026-11-11_vl.md#4-vlm-영역-인식-최대-생성-길이까지-반복된-출력)). 원문이 아닌 글자를 임베딩하지 않는다. 지우지 않고 `excluded.jsonl`에 남겨 누락이 드러나게 한다 |
| 여러 페이지 여백에 반복되는 블록 | 청크에서 빼고 `repeated_margin` 사유를 남긴다 | 2026-11-21 결정(P-22). 레이아웃 모델이 반복 목차 탭을 페이지마다 다른 라벨로 내서 본문 청크에 섞였다. 블록 전체가 위·아래 여백 안이고 텍스트층 줄 절반 이상이 같은 문서 다른 페이지에도 있을 때만 뺀다. 텍스트층이 없는 페이지는 판정하지 않는다([계획 2.1절](../planning/PARSING_SIGNAL_FOLLOWUP_PLAN.md#21-반복되는-상단-목차-탭이-청크에-섞임새-이슈-p-22)) |
| 그 밖의 반복·이상 신호 | 청크로 만들고 신호만 표시 | 원문일 가능성이 남아 있어 지우면 근거까지 잃을 수 있다. 크기 통계는 신호 없는 청크(`unflagged`)를 따로 집계한다 |
| 재인식 결과 적용 조건 | 입력 실행 `run.json` 해시가 같을 때만 적용, 재인식 뒤 페이지 JSON이 바뀌었으면 실행 중단 | 폴더 이름만 같고 내용이 다른 실행에 엉뚱한 결과를 덮어쓰지 않기 위해서다 |

## 2. 데이터 흐름

노드는 데이터, 화살표는 그 데이터를 바꾸는 함수다. 원통은 파일로 저장되는 데이터, 둥근 사각형은 메모리에만 있는
중간 데이터다. 출력 원통 세 개는 `outputs/chunking_파서_UTC시각/` 아래에 저장된다.

```mermaid
flowchart TD
    PJSON[("파싱 실행의 page_N.json<br/>parsing.blocks")]
    RJSON[("재인식 blocks.jsonl<br/>VL만")]
    IN("블록별 입력<br/>원래 글자 또는 대체 글자 · 제외 사유<br/>블록별 검사 신호")
    ROLE("역할이 붙은 블록<br/>제목 · 본문 · 표 · 차트 · 그림 · 캡션")
    GRP("청크 후보 묶음<br/>제목 경로 + 본문 묶음<br/>표 · 차트 · 그림은 따로, 캡션은 대상에")
    UNITS("조각 목록<br/>문장 · 표 행(열 제목: 값) · 그림 줄")
    CHUNKS[("chunks.jsonl")]
    EXC[("excluded.jsonl")]
    SUM[("summary.json<br/>run.json")]

    PJSON -->|"① page_flags"| IN
    RJSON -->|"② load_rerecognition"| IN
    IN -->|"③ build_page_chunks"| ROLE
    ROLE -.->|"④ 제외"| EXC
    ROLE -->|"⑤ 캡션 연결 · 제목 묶음"| GRP
    GRP -->|"⑥ 행 변환 · 경계 분할"| UNITS
    UNITS -->|"⑦ 토큰 측정 · 채우기"| CHUNKS
    CHUNKS -->|"⑧ chunk_run"| SUM
    EXC -.->|"⑧"| SUM
```

| 화살표 | 함수 | 하는 일 |
|---|---|---|
| ① | `run.page_flags` → `parsing.quality_checks.inspect_page` | 페이지 JSON의 블록마다 반복·병합·표 격자·표 구조 상한·텍스트층 대조 신호를 계산한다. 대체 글자가 있는 블록은 그 글자를 넣은 페이지 사본으로 검사한다(2026-11-16) |
| ② | `run.load_rerecognition`·`run.load_enrichment` | 입력 실행 `run.json`·페이지 JSON 해시가 같을 때만 재인식·보강(enrichment) 결과를 읽어, 채택 블록은 새 글자로, 나머지는 제외 사유로 바꾼다 |
| ③ | `structure.build_page_chunks` | 설정(`configs/chunking.json`)의 라벨 역할에 따라 블록에 역할을 붙인다 |
| ④ | `structure.PageChunker.exclude` | 제외 라벨·빈 내용·재인식 미복구 블록을 사유와 함께 따로 모은다 |
| ⑤ | `structure.PageChunker` | 캡션을 가장 가까운 표·차트·그림에 붙이고, 제목이 바뀔 때마다 본문 묶음을 끊는다 |
| ⑥ | `tables.html_table_rows`·`pipe_table_rows`·`PageChunker.split_units` | 표·차트를 행으로 바꾸고, 상한을 넘는 조각은 문장 → 토큰 경계로 나눈다(2.2절) |
| ⑦ | `tokens.TokenCounter`·`PageChunker.pack` | 실제 토크나이저로 길이를 재며 상한까지 조각을 채우고, 제목·캡션 앞머리를 반복하고, 블록 신호를 청크 `flags`로 옮긴다 |
| ⑧ | `run.chunk_run` | 모든 블록이 청크·제목 문맥·제외 기록 중 한 곳에 있는지 확인하고 통계와 입력 해시를 남긴다 |

### 2.1 처리 단계

1. **역할 분류**: 라벨을 제목(단계별)·본문·표·차트·그림·캡션·제외로 나눈다. 설정에 없는 라벨은 본문으로 다루고
   `unmapped_labels`에 센다. 내용이 빈 블록은 `empty_content`, 머리글·바닥글·쪽 번호는 `excluded_label`로 남긴다.
2. **캡션 연결**: 캡션을 가로로 겹치는(좁은 쪽 폭의 `caption_min_horizontal_overlap` 이상) 표·차트·그림 중 세로 간격이
   가장 가까운 대상에 붙인다. 간격이 설정값을 넘거나 겹치는 대상이 없으면 본문으로 다룬다(2026-11-15, C-14).
3. **제목 위치 보정**: 파서 순서에서 제목이 같은 열의 자기 본문 뒤에 왔거나(R1), 위쪽 다른 블록 앞에 끼어들었으면서
   뒤에 같은 열 본문이 있는 경우(R2)만 bbox로 제목 위치를 옮긴다. 옮긴 기록은 `summary.json`의 페이지별
   `titles_reanchored`에 남는다(2026-11-15, C-09).
4. **제목 묶음**: 블록 순서대로 걸으며 제목이 바뀔 때 본문 묶음을 끊는다. 같은 단계 이상의 제목이 오면 그 단계와 하위 단계
   제목을 지운다. 다만 앞 제목이 아직 어떤 청크의 문맥으로도 쓰이지 않았고 단계가 같으면 지우지 않고 그 아래에 쌓는다
   (2026-11-15, C-08). 파서가 절 > 하위 절을 같은 단계 라벨로 낸 경우가 대부분이었다.
   표·차트·그림은 별도 청크다. 모든 청크 앞에 `상위 제목 > 하위 제목`을 붙인다.
5. **길이 맞추기**: 아래 2.2절.
6. **누락 확인**: 모든 블록이 청크 내용·제목 문맥·제외 기록 중 한 곳에 있는지 대조한다(`blocks.unassigned`).

재인식 결과와 보강 결과는 1단계에서 적용한다. 원래 페이지 JSON은 바꾸지 않는다.
입력 실행 폴더에서 페이지 JSON을 찾는 규칙(문서 ID, `documents/<문서 ID>/page_00001.json`)은 파싱 저장 모듈
[parsing/result_store.py](../../parsing/result_store.py)의 정의를 그대로 쓴다. 파싱이 저장 규칙을 바꾸면 청킹도 같이 따라간다.

- `accepted` 블록: 재인식 글자로 청크를 만든다. 신호는 대체 글자를 넣은 페이지 사본을 다시 검사해 계산한다(2026-11-16).
  예전에는 반복·길이 신호만 다시 계산해, 표 재분할로 바꾼 표에 원래 출력의 표 구조 상한 신호가 남았다.
  사본의 대체 블록에는 `content_origin`을 붙여, 모델 한 번의 출력에만 뜻이 있는 표 구조 상한 신호는 계산하지 않는다.
- `unresolved`·`skipped_unsupported_label` 블록(최대 생성 길이 대상): 청크에서 빼고 `excluded.jsonl`에
  `generation_limit_unrecovered`·`generation_limit_not_rerecognized`와 재인식 근거를 남긴다.
- `kept_original` 블록(잘린 단어·한중일 문자 대상에서 채택하지 못함): 원래 글자를 그대로 쓴다.
- 보강 결과(`enrichment_runs`, 2026-11-15): `replace`는 블록 내용을 바꾸고(예: Structure 그림·차트의 원시 OCR 다시 묶기,
  표 재분할), `add`는 파생 블록을 지정한 위치에 끼우며(지워진 레이아웃 상자의 OCR, 표에 들어가지 못한 글자, 블록 밖 텍스트층 줄),
  `annotate`는 표 안 PDF 이미지 참조를 청크의 `blocks`에 붙인다. 같은 블록 내용을 두 단계(재인식·표 재분할·보강)가 바꾸면,
  한쪽 행의 `original_content_sha256`이 다른 쪽이 바꾼 내용의 해시와 같을 때만 뒤 단계 내용을 쓰고 앞 단계 출처를 `base`로 남긴다
  (2026-11-21, `run.chain_replacement`). 보강이 재인식 결과 위에서 계산한 경우다. 이어지지 않으면 어느 쪽을 쓸지 정할 수 없어 멈춘다.
- 2026-11-22(코드만 적용, 청킹 실행 전): 보강은 표 재분할이 더한 조각 표(파생 블록)의 내용도 바꾼다. 청킹은 파생 블록에도
  같은 요소 ID의 `replace`를 적용한다(`structure.PageChunker.classify`가 파생 블록도 대체를 찾는다. 코드 변경 없음).
  그림 설명 단계([parsing/caption.py](../../parsing/caption.py))의 결과도 `enrichment_runs`에 넣어 읽는다. 설명은 그림 바로 뒤의
  위치 없는 파생 그림 블록(`content_origin: vlm_generated`)이라 따로 그림 청크가 되고, 위치가 없어 캡션 연결·제목 위치 보정 대상이 아니다.
  그래서 원래 그림 청크와 캡션 연결은 그대로다.

뒤따르는 내용이 없어 어떤 청크의 제목 문맥으로도 쓰이지 않은 제목은 단독 청크로 남기고 `title_only`로 표시한다.

### 2.2 길이 맞추기와 강제 분할

청크가 최대 토큰(`max_tokens`)을 넘으면 의미가 덜 깨지는 경계부터 차례로 나눈다.

| 순서 | 본문 | 표·차트 | 그림 |
|---|---|---|---|
| 1 | 블록 단위 | 행 단위 | 줄 단위 |
| 2 | 영어 문장 경계(마침표·물음표·느낌표 뒤 공백 다음에 대문자·숫자·여는 기호) | 같음 | 같음 |
| 3 | 토큰 경계(`hard_split` 표시) | 같음 | 같음 |

판단 순서(데이터 흐름이 아니라 조각 하나를 나누는 규칙)다.

```mermaid
flowchart LR
    P["조각<br/>본문 블록 · 표 행 · 그림 줄"] --> Q1{"상한 이하?"}
    Q1 -- 예 --> USE["그대로 쓴다"]
    Q1 -- 아니오 --> SEN["문장 경계로 나눈다"] --> Q2{"문장 하나가<br/>상한 이하?"}
    Q2 -- 예 --> USE
    Q2 -- 아니오 --> HARD["토큰 개수로 자른다<br/>hard_split 표시"]
```

- 나눈 조각마다 제목·캡션·종류 표시(`[Table]` 등)를 반복한다. 조각만 검색돼도 무엇의 일부인지 알 수 있게 하기 위해서다.
- 3순위가 있는 이유: 정한 청크 크기 상한을 모든 청크가 지키게 하기 위해서다. 문장 하나가 상한보다 길면 경계로는
  더 나눌 수 없으므로 마지막 수단으로 토큰 개수 단위로 자른다. 자른 조각은 원문의 연속 부분 문자열이다.
  상한 512는 임베딩 모델의 위치 한도(40,960)가 아니라 검색 단위 크기로 정한 시작값이다(3절).
- `hard_split`은 오류가 아니라 "자연스러운 경계가 없는 글"이라는 신호다. 마침표 없이 같은 단어가 이어진 반복 출력도
  여기까지 내려온다. 강제 분할이 많으면 입력 글자부터 확인한다.

## 3. 설정값

[configs/chunking.json](../../configs/chunking.json)이 원본이다. 상대 경로는 설정 파일 폴더 기준이다.

| 필드 | 현재 값 | 의미·선택 이유 |
|---|---|---|
| `input_runs` | VL·Structure 재파싱 실행(2026-11-10·11) | 청킹할 파싱 실행 폴더. `--input-run`으로 바꿀 수 있다 |
| `rerecognition_runs` | 재인식 실행 폴더 목록 | 적용할 재인식 결과. 입력 실행의 `run.json` 해시가 같을 때만 쓴다 |
| `enrichment_runs` | 보강·표 재분할·그림 설명 실행 폴더 목록 | 적용할 보강 결과([parsing/enrich.py](../../parsing/enrich.py)·[table_resplit.py](../../parsing/table_resplit.py)·[caption.py](../../parsing/caption.py)). 같은 해시 조건이다 |
| `selection` | `selection.json` | 처리할 문서·페이지. 3M은 8·9·15쪽 |
| `tokenizer.repo_id`·`revision` | `Qwen/Qwen3-Embedding-8B`·`1d8ad4ca9b3d…` | 2026-11-10 조회한 저장소 최신 commit으로 고정 |
| `tokenizer.add_special_tokens` | `true` | 문서 입력 끝에 붙는 `<|endoftext|>`까지 센다 |
| `max_tokens` | 512 | 계획의 256/512/1024 후보 중 시작값. 검색 품질로 정한 값이 아니다 |
| `overlap_tokens` | 0 | 겹침 없이 시작. 문장·행 단위로만 겹친다 |
| `caption_max_gap_points` | 72 | 캡션–대상 세로 간격 한도(PDF point, 1인치). 측정으로 정한 값이 아니다 |
| `caption_min_horizontal_overlap` | 0.5 | 캡션과 대상의 가로 겹침 비율 하한(좁은 쪽 폭 기준). 같은 열이면 1에 가깝고 다른 열이면 0이다. 효과로 정한 값이 아니다 |
| `title_rules` | 쌓기·위치 보정 켬, 같은 열 0.5, 여유 2pt | C-08·C-09 규칙의 켜기와 같은 열 판정 비율, 위·아래 판정 여유(PDF point). 원인 조사의 시뮬레이션과 같은 값이다 |
| `table_header_rows_without_th` | 1 | `<th>`가 없는 표에서 헤더로 볼 기본 앞 행 수 |
| `table_header_rules` | `rowspan`·`empty_header`·`year_row` | 기본 행 수에서 다단 머리글을 늘리는 규칙(C-12). 머리글 rowspan 끝까지, 빈 머리글 다음 행, 첫 열 뺀 칸이 모두 연도·날짜인 행 |
| `kind_markers` | `[Table]`·`[Chart]`·`[Figure]`·`Caption:` | 청크 텍스트 안 종류 표시. 임베딩 입력에 들어간다 |
| `labels` | 두 파서 결과에서 관찰한 라벨만 | 다른 라벨은 본문으로 처리하고 따로 센다 |
| `flag_rules` | 반복·번호 나열·길이·병합 그룹·표 격자·표 구조 상한, 2026-11-15부터 텍스트층 대조 신호(잘린 단어·표 숫자·표 열 수·그림 단어 재현율)·등차 숫자·한중일 문자, 2026-11-21부터 표 행 정렬·그림 빠진 줄·글 블록 텍스트층 재현율, 2026-11-22부터 낮은 점수 OCR 줄(`low_ocr_score`, 규칙 0.7.0) | 청크에 표시할 파싱 검사 신호 |
| `repeated_margin` | 여백 0.05, 다른 페이지 1곳, 줄 비율 0.5 | 반복 머리말·꼬리말 제외(P-22). `margin_ratio`는 페이지 높이 대비 위·아래 여백, `min_pages`는 같은 줄이 나와야 하는 다른 페이지 수, `min_line_share`는 블록 안 텍스트층 줄 중 반복 줄 비율 하한. 선정 27쪽에서 정했다(목차 탭은 위쪽 4.1% 안, 진짜 제목은 6.2%부터) |

## 4. 실행

```bash
.venv/bin/python -B -m chunking.run --check   # 설정·입력 확인. 다운로드·파일 생성 없음
.venv/bin/python -B -m chunking.run           # 입력 실행마다 새 청킹 폴더 생성
```

처음 실행하면 토크나이저(`tokenizer.json` 11.4MB)와 `config.json`을 Hugging Face 캐시에 내려받는다.
입력 파싱 결과는 읽기만 하고, 출력 폴더는 매번 새로 만든다. 선정 페이지가 입력에 없거나 블록이 빠지면
종료 코드 1과 `completed_with_problems`로 알린다.

## 5. 출력 형식

`outputs/chunking_<파서>_<UTC>/`에 네 파일을 만든다. 쓰는 코드는 [chunking/run.py](../../chunking/run.py)와
[structure.py](../../chunking/structure.py)다. 이 형식은 임베딩([embedding/run.py](../../embedding/run.py)의 `text_inputs`)이 읽는다.

| 파일 | 내용 |
|---|---|
| `run.json` | 설정 내용·해시, 입력 실행 경로와 `run.json` 해시, 적용한 재인식 결과, 선정 목록 해시, 토크나이저 출처, 규칙 검사 버전, 코드 해시, 환경 |
| `chunks.jsonl` | 청크 한 줄에 하나 |
| `excluded.jsonl` | 청크에 넣지 않은 블록 한 줄에 하나. `element_id`·`label`·`page_id`·`page_json`·`reason`·`characters`, 재인식으로 뺀 블록은 `rerecognition`, 반복 머리말·꼬리말로 뺀 블록은 `source`(쪽 번호·위치·줄 수·반복 줄 수) |
| `summary.json` | 페이지·블록·청크 수, 토큰 분포, 제외 사유별 수, 재인식 적용 수, 캡션·제목 단독·강제 분할 수, 페이지별 통계 |

`chunks.jsonl`의 필드:

| 필드 | 타입 | 뜻 |
|---|---|---|
| `chunk_id` | 문자열 | `<page_id>:<vl\|structure>:chunk:<페이지 안 순번>`. 프로젝트가 만든 값(`id_origin: project_generated`) |
| `kind` | 문자열 | `text`·`table`·`chart`·`visual` |
| `document_id`·`document_name`·`page_id`·`page_number` | 문자열·정수 | 파싱 페이지 JSON의 값을 그대로 옮긴다 |
| `text` | 문자열 | 임베딩에 넣을 글자. 제목 경로·캡션·종류 표시를 포함한다 |
| `token_count` | 정수 | `text`의 토큰 수(끝 토큰 포함) |
| `heading`·`heading_element_ids` | 문자열·목록 | 붙인 제목 경로와 그 제목 블록 ID |
| `element_ids`·`caption_element_ids` | 목록 | 청크 내용에 들어간 블록 ID, 붙인 캡션 블록 ID |
| `blocks` | 목록 | 블록마다 `element_id`·`label`·`role`·`bbox_pdf_points`·`bbox_image_pixels`·`content_source`(`parsing`·`rerecognition`·`enrichment`). 재인식 글자면 `rerecognition`에 결과 폴더·상태·DPI·대상 규칙·채택 방식·원래 출력 해시·새 글자 해시, 보강이면 `enrichment`에 결과 폴더·규칙·`content_origin`. 표 안 PDF 이미지 참조가 있으면 `pdf_images` |
| `flags` | 목록 | 파싱 검사 신호와 청킹 신호(`hard_split`·`title_only` 등) |
| `split` | 객체 | 한 블록·묶음을 나눈 조각의 `index`·`count` |
| `table` | 객체 | 표·차트 청크만. `format`·`headers`·`row_count`·`piece_rows`·`empty_cells`·`image_cells`·`source_content`(원본 HTML) |
| `source` | 객체 | 입력 `page_json` 경로·해시, 페이지 상태, 신호 계산 상태 |

정답 답변과 관련성 레이블은 청크에 넣지 않는다.

## 6. 알려진 한계

- `<th>` 없이 머리글이 여러 줄인 표는 2026-11-15부터 `table_header_rules`로 머리글 행을 늘린다. 규칙은 선정 표 27개에서
  만든 것이라 다른 표에서 데이터 행을 머리글로 잘못 넣을 수 있다. 머리글이 없는 표(Toyota p34 Table 1)의 첫 행이 머리글이 되는
  반대 방향 오류는 이 규칙으로 막지 못한다([원인 조사](log/2026-11-13_vl.md#51-th-없는-다단-머리글)).
- 표 변환은 파서가 만든 표 구조를 그대로 따른다. Structure의 3M 15쪽처럼 값이 다른 행으로 옮겨진 표는 청크에서도 틀린다.
- 문장 분할은 영어 규칙이다. `e.g.` 같은 약어에서 잘못 나눌 수 있다. 최신 실행에서 실제로 잘못 나눈 곳은 0건이다
  ([측정](log/2026-11-13_vl.md#52-약어에서-문장-분할)).
- 읽기 순서는 파서가 돌려준 블록 순서를 따르고, 제목 위치만 R1·R2 규칙으로 국소 보정한다. 본문끼리의 순서 오류는 고치지 않는다.
  규칙은 54쪽 표본에서 정확히 3건만 옮기는 것을 확인한 것이라 일반화하지 않는다([원인 조사](log/2026-11-13_structure.md#3-제목-묶음-읽기-순서-오류-3건)).
- 같은 단계 제목 쌓기는 형제 제목(목차 항목)을 부모·자식 경로로 만들 수 있다([원인 조사](log/2026-11-13_vl.md#4-제목-묶음-제목-단독-청크-10개의-원인)).
- 청크가 검색 정답 근거를 보존하는지(핵심 근거 보존)는 질의·정답 라벨이 없어 아직 측정하지 않았다.
- 실행 기록은 청킹 폴더의 `run.json`에 남기며 `experiments`의 공통 기록기·자동 비교와는 아직 연결하지 않았다.
- 재인식으로 바꾼 글자도 완전한 원문은 아니다. Toyota p7은 타일 재인식으로 일본어 항목을 대체로 읽었지만 오인식이 많고,
  타일이 겹친 곳의 줄이 두 번 들어간다([VL 파싱 기록 7.2절](../parsing/log/2026-11-16_vl.md#72-최대-생성-길이에-닿은-블록-타일-재분할)).
- 복구하지 못해 뺀 블록은 원래 출력에 맞는 글자가 일부 있어도 함께 빠진다(`excluded.jsonl`에서 확인).
- Structure 차트는 2026-11-16부터 차트→표 출력 대신 원시 OCR 글자로 바꿔 넣는다. 지어낸 값은 빠지지만, 값 라벨이 인쇄된 차트도
  표 형태를 잃고 OCR 오인식이 섞인다([Structure 파싱 기록 5절](../parsing/log/2026-11-16_structure.md#5-차트-인식-지어낸-표-대신-ocr-글자)).
- 재인식 결과 적용은 파일 해시로 판정하므로 줄바꿈이 바뀐 작업 사본에서는 실패한다
  ([CRLF 해시 불일치](../environment/log/2026-11-11_windows-crlf-hash-mismatch.md)).

## 7. 현재 상태

최신 실행은 2026-11-21 묶음이다([VL](log/2026-11-21_vl.md), [Structure](log/2026-11-21_structure.md), Structure는 5절 후속 실행).
VL 165개·Structure 136개 청크이고 미배정 블록과 512토큰 초과 청크, 제목 단독 청크는 없다.
청킹 이슈 14개 중 남은 것은 VL 재인식 글자의 오인식(C-01)과 Toyota p32 표 구조 신호(C-05)다.
