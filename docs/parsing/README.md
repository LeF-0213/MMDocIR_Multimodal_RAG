# 파싱

작성: 2026-11-12. 흩어져 있던 파싱 설계 결정을 모으고 기록 문서로 링크한다.

```text
PDF → 파싱〔현재〕 → 청킹 → 임베딩 → 인덱스 → 검색·평가
```

- 구현 코드: [parsing/](../../parsing/). 모듈별 역할과 호출 순서는 루트 [README의 구조와 코드 읽는 순서](../../README.md#구조와-코드-읽는-순서)에 있다.
- 설정 파일: [configs/parsing_run.json](../../configs/parsing_run.json)(입력·파서·장치·DPI·출력),
  [configs/experiment_recording.json](../../configs/experiment_recording.json)(`pipeline_options`·`predict_options` 덮어쓰기),
  [configs/selection.json](../../configs/selection.json)(문서·페이지), [configs/rerecognition.json](../../configs/rerecognition.json)(재인식),
  [configs/enrichment.json](../../configs/enrichment.json)(보강(enrichment)), [configs/table_resplit.json](../../configs/table_resplit.json)(표 재분할),
  [configs/quality_checks.json](../../configs/quality_checks.json)(규칙 검사 기준값. 규칙 검사·재인식·표 재분할·보강·청킹이 함께 읽음),
  [configs/parsing_run_local_vl.json](../../configs/parsing_run_local_vl.json)·[parsing_run_local_structure.json](../../configs/parsing_run_local_structure.json)(로컬 PDF 입력 실행)
- 실행 기록: [파싱 기록 타임라인](log/README.md)
- 검증 계획: [파싱 품질 검증 단계 계획](../planning/PARSING_VALIDATION_PLAN.md), 남은 이슈 수정 계획: [PARSING_REMAINING_ISSUES_PLAN.md](../planning/PARSING_REMAINING_ISSUES_PLAN.md)

PDF 페이지를 이미지로 렌더링해 레이아웃 파서로 영역(블록)별 내용을 얻고, 각 블록에 이미지 좌표와 PDF 좌표를 붙여 저장한다.
PDF 텍스트층은 모델 결과와 따로 보존해 대조 자료로 쓴다.

## 1. 데이터 흐름

노드는 데이터, 화살표는 그 데이터를 바꾸는 함수다. 원통은 파일로 저장되는 데이터, 둥근 사각형은 메모리에만 있는
중간 데이터다. 가운데 줄기가 주 흐름이고, 옆으로 나간 원통은 그 단계에서 함께 저장하는 파일이다.
원통 중 재인식·규칙 검사 결과를 뺀 나머지는 `outputs/parsing_파서_UTC시각/documents/문서 ID/` 아래에 저장된다.
모델 안의 흐름은 모델마다 달라 [VL](log/2026-10-30_vl.md#15-데이터-흐름)·[Structure](log/2026-10-30_structure.md#14-데이터-흐름) 기록에 따로 그렸다.

```mermaid
flowchart TD
    SEL[/"configs/selection.json<br/>문서명 · 페이지 번호"/]
    PDF("원본 PDF bytes")
    PAGE("페이지 준비 결과<br/>PDF 텍스트층 · 이미지 배치<br/>144 DPI BGR 페이지 이미지<br/>픽셀 → PDF 좌표 변환 행렬")
    RAW("모델 결과 JSON<br/>영역 상자 · 라벨 · 내용")
    BLOCKS("공통 블록<br/>element_id · label · content<br/>픽셀 bbox + PDF bbox")
    PJSON[("page_N.json<br/>native · render<br/>parsing.raw · parsing.blocks")]
    REREC[("rerecognition_vl_UTC시각/<br/>blocks.jsonl")]
    CHUNK["청킹 단계"]

    COPY[("source.pdf<br/>page_N.png")]
    CROPS[("page_N/imgs/*.jpg")]
    REVIEW[("review_파서.pdf")]
    REPORT[("규칙 검사<br/>보고서 JSON")]

    SEL -->|"① read_pdf_bytes"| PDF
    PDF -->|"② prepare_page"| PAGE
    PDF -.->|"③ 저장"| COPY
    PAGE -->|"④ predict_page"| RAW
    RAW -.->|"⑤ result_images"| CROPS
    RAW -->|"⑥ normalize · add_pdf_coordinates"| BLOCKS
    BLOCKS -.->|"⑦ add_review_page"| REVIEW
    BLOCKS -->|"⑧ save_page"| PJSON
    PJSON -.->|"⑨ validate_run"| REPORT
    PJSON -->|"⑩ rerecognize"| REREC
    PJSON -->|"⑪"| CHUNK
    REREC -->|"⑪"| CHUNK
```

2026-11-15부터 ⑩ 자리의 후처리가 셋으로 늘었다. 그림은 아직 고치지 않았다(그림 검사 도구를 이 환경에서 실행하지 못함).
셋 다 끝난 파싱 실행을 읽기만 하고 새 폴더에 결과를 쓰며, 청킹이 입력 실행의 `run.json` 해시가 같을 때만 적용한다.
2026-11-21부터 보강은 재인식·표 재분할을 마친 뒤 실행하고, 두 단계가 바꾼 내용을 기준(`base_runs`)으로 규칙을 계산한다.
청킹은 보강 행의 원래 내용 해시가 앞 단계 내용의 해시와 같을 때만 이어서 적용한다.

| 후처리 | 대상 파서 | 입력 → 출력 | 다루는 이슈 |
|---|---|---|---|
| [rerecognize](../../parsing/rerecognize.py) | VL | 문제 신호 블록 → `rerecognition_vl_*/blocks.jsonl`(모델 다시 실행) | 최대 생성 길이까지 반복(P-04·C-02), 잘린 단어(P-06), 한중일 문자 오인식(P-07), 큰 그림 부분 전사(C-01), 숫자가 대부분 빠진 표(P-05 후속), 값 라벨 없는 차트의 지어낸 수치(P-15, PP-OCR) |
| [table_resplit](../../parsing/table_resplit.py) | Structure | 구조 토큰 상한에 닿은 표·셀이 없는 자리가 있는 표 → `table_resplit_structure_*/blocks.jsonl`(표 모델 다시 실행) | 표 구조 토큰 상한(P-12), 서로 다른 구조를 묶은 표 상자(P-02) |
| [enrich](../../parsing/enrich.py) | 두 파서 | 저장된 원시 결과·텍스트층 + 위 두 단계 결과 → `enrichment_*/blocks.jsonl`(모델 없음) | 그림 속 글자 섞임(P-08)·순서(P-03), 지어낸 차트 표(P-16), 지워진 상자(P-03), 표에 못 들어간 글자(P-02·P-14), 텍스트층 표 대조(P-10·P-11·P-13·P-14·P-09), 그림 속 빠진 줄(P-06) |

| 화살표 | 함수 | 하는 일 |
|---|---|---|
| ① | `pdf_source.read_pdf_bytes` | 선정 문서의 PDF를 HTTP 주소나 로컬 폴더에서 읽는다 |
| ② | `pdf_parser.prepare_page` | 텍스트층·이미지 배치를 추출하고, 페이지를 144 DPI로 렌더링해 RGB→BGR 배열로 바꾸고, 좌표 변환 행렬을 만든다 |
| ③ | `run.process_document`·`run.parse_page` | 원본 사본 `source.pdf`(커밋하지 않음)와 RGB 렌더링 PNG를 저장한다 |
| ④ | 어댑터 `parse_image` → `model_result.predict_page` | 페이지 이미지 하나를 모델에 넣어 레이아웃 검출과 영역 인식을 한다 |
| ⑤ | `model_result.result_images` | 결과 객체의 그림 crop(`markdown_images`)을 꺼내 저장한다 |
| ⑥ | `model_result.normalize_result_blocks`·`pdf_parser.add_pdf_coordinates` | 모델 결과를 공통 블록으로 옮기고(내용·픽셀 bbox 그대로), ②의 행렬로 PDF 좌표를 더한다 |
| ⑦ | `review_pdf.add_review_page` | 원본 페이지 사본 위에 블록 bbox와 번호를 표시한다 |
| ⑧ | `run.save_page` | 텍스트층(`native`), 렌더링 정보, 모델 원본(`parsing.raw`), 공통 블록을 한 JSON으로 저장한다 |
| ⑨ | `validate_run.inspect_run` | 저장된 페이지를 읽기만 하고 규칙 신호를 별도 보고서로 낸다 |
| ⑩ | `rerecognize` | 문제 신호(최대 생성 길이, 잘린 단어, 한중일 문자, 낮은 표 숫자 재현율)가 있는 VL 블록만 골라 `source.pdf` 사본에서 그 영역을 대상별 DPI로 다시 렌더링해 다시 인식한다. 보강·표 재분할은 위 후처리 표에 있다 |
| ⑪ | `chunking.run` | 페이지 JSON의 블록과 재인식 결과를 함께 읽어 청크를 만든다 |

## 2. 결정 사항과 이유

| 항목 | 결정 | 이유·한계 | 근거 |
|---|---|---|---|
| 파서 | PP-StructureV3 주 경로, PaddleOCR-VL v1.6 비교 경로(2026-11-21 변경. 이전에는 VL 주 경로) | VL의 생성 단계 실수(지어낸 수치·항목 누락·틀린 열 수)는 출력에 흔적이 없고 모델 출력으로 고칠 수 없었다. Structure의 실수는 대부분 원시 결과로 되돌렸고 27쪽 파싱이 약 1/6 시간(2,808초 대 16,298초)이었다. 하이브리드는 전체 평가의 실패 사례를 본 뒤 다시 검토한다. 검색 점수로 비교한 결론은 아니다 | [주 파서 선택](../planning/MAIN_PARSER_DECISION.md), [프로젝트 계획](../planning/PROJECT_PLAN.md) |
| 한 실행의 파서 | 하나만. 두 결과를 자동으로 합치지 않음 | 출력과 모델 메모리를 구분한다. 한 파서를 다른 파서의 정답 판정기로 쓰지 않는다 | 프로젝트 계획 |
| 모델 입력 | 페이지 전체 이미지. PDF 텍스트층은 `native`로 따로 보존 | 기록에는 동작만 있고 선택 이유는 적혀 있지 않다. 선정 27페이지 중 7페이지는 텍스트층이 비어 있다. 텍스트층은 대조 자료로 쓴다 | [첫 실행 묶음 VL](log/2026-10-30_vl.md) 1.5·2절 |
| 렌더링 DPI | 144 | 기존 실행 조건을 이어받은 시작값이다. 품질·속도 최적값을 측정하지 않았다. 작은 글자가 있는 그림에서는 부족했다 | 루트 README, [VL 최대 생성 길이까지 반복](log/2026-11-11_vl.md#4-vlm-영역-인식-최대-생성-길이까지-반복된-출력) |
| VL 영역 병합 | 끔(`merge_layout_blocks=False`, 2026-11-08) | 병합하면 여러 영역의 글자가 첫 블록에 몰리고 bbox는 따로 남는다. 청킹·검색은 bbox로 원문 위치를 찾는다. 상자 경계에서 문장이 나뉘고 VLM 호출 수가 늘 수 있다 | [VL 영역 병합](log/2026-11-11_vl.md#3-레이아웃-영역-병합-해제), `vl_parser.py` |
| VL 그림·차트 인식 | 켬(`use_ocr_for_image_block`·`use_chart_recognition`) | 그림 속 글자와 그래프 값을 얻으려고 공식 기본값(끔)을 바꿨다. 대가로 최대 생성 길이까지 반복하는 블록이 생겼다 | [VL 최대 생성 길이까지 반복](log/2026-11-11_vl.md#4-vlm-영역-인식-최대-생성-길이까지-반복된-출력) 4.2절, `vl_parser.py` |
| 방향 분류·이미지 보정 | 끔 | 좌표 역변환은 렌더링 원점·배율·PDF 회전만 처리한다. 추가 회전이나 비선형 보정은 되돌리지 못한다. 품질 최적화 결론은 아니다 | `vl_parser.py` |
| 도장 인식 | 끔(공식 기본값 유지) | 선정 PDF에 도장이 없다고 확인한 것은 아니다. 누락이 보이면 전후를 비교한다 | `vl_parser.py`, 프로젝트 계획 |
| VL 내부 큐 | 끔 | 페이지 단위로 결과·오류를 기록하는 추적을 우선한다. 처리량 차이는 측정하지 않았다 | `vl_parser.py` |
| Structure oneDNN | 끔(`enable_mkldnn=False`) | Windows·PaddlePaddle 3.3.1에서 oneDNN 오류로 추론이 실패했다. 호환성 조치이며 품질과 관계없다 | 프로젝트 계획 |
| 처리 상태 | `ok`·`empty`·`partial`·`failed` | 처리 상태이며 품질 판정이 아니다. 문자열이 있으면 `ok`다 | [첫 실행 묶음 VL](log/2026-10-30_vl.md) 1.5절 |
| 규칙 검사 | 별도 실행, 별도 보고서, 원본 결과 수정 없음 | 반복·병합·표 격자 같은 신호는 원문 대조가 필요한 후보다. 신호로 확정 오류를 판정하지 않는다 | [검증 계획](../planning/PARSING_VALIDATION_PLAN.md) |
| 규칙 검사의 선정 목록 | 기본은 실행 폴더에 저장된 `selection.json`. `--selection`으로 다른 목록을 주면 저장된 목록과의 차이를 요약에 남김(2026-11-12) | 예전 기본값 `configs/selection.json`은 실행 뒤 바뀔 수 있어, 검사 범위가 실행과 달라져도 드러나지 않았다. 저장된 목록이 없으면 멈춘다 | [코드 리뷰 기록](../reviews/2026-11-06_code-review.md#3-수정하지-않은-항목) 2번 |
| 규칙 검사 임계값 | 개발용 초기값 유지. 2026-11-21부터 값은 [configs/quality_checks.json](../../configs/quality_checks.json)에만 두고, 코드(`quality_checks.LIMIT_KEYS`)에는 이름과 근거 주석만 둔다. 각 단계 `run.json`의 `quality_checks`에 경로·해시·값을 남긴다 | 처음 정한 이유가 기록에 없다. 값마다 단위·역할과 저장된 실행 4개에서 잰 분포를 주석에 적었다. 표본에서는 0.5 같은 값 자체를 뒷받침하지 못한다. 설정으로 옮긴 이유는 코드를 고치지 않고 값을 바꾸고, 실행 기록만 보고 쓴 값을 알며, 보강 설정에 중복으로 있던 표 줄·칸 기준(3pt·6pt)을 한 곳으로 모으기 위해서다 | `quality_checks.py`, [tools/limits_distribution.py](../../tools/limits_distribution.py) |
| 최대 생성 길이에 닿은 블록 | 끝난 실행의 해당 블록만 라벨별 (프롬프트, DPI) 시도 목록으로 다시 인식, 별도 폴더 저장. chart는 차트 프롬프트 다음 `OCR:`. 같은 모델 입력이나 원본 해상도 2배를 넘는 시도는 건너뜀. 큰 그림은 타일로 나누고, 한도에 닿은 타일은 한 번 더 4등분(2026-11-16) | 원래 결과를 덮어쓰지 않는다. 채택은 "반복 없이 스스로 끝남"이며 정확성 보증이 아니다. 시도 목록은 2026-11-15 확장 | [VL 최대 생성 길이까지 반복](log/2026-11-11_vl.md#4-vlm-영역-인식-최대-생성-길이까지-반복된-출력) 4.3절, [원인 조사 7.1절](log/2026-11-13_vl.md#71-최대-생성-길이까지-반복이-576-dpi로-남은-이유) |
| 재인식 채택 판정 | 대상 신호마다 해소·나쁘지 않음·나빠짐을 매겨, 나빠진 신호가 없고 하나 이상 해소일 때 채택(2026-11-16) | 처음에는 모든 대상 신호가 해소돼야 채택해, 원래 출력에도 없던 경계 단어 하나 때문에 빈 표를 되살린 출력(숫자 재현율 0→0.938)을 버렸다. 표 숫자 재현율 기준 0.5는 27페이지에서 무너진 표(0.0)와 일부만 빠진 표(0.72~0.97)를 가르는 값이다 | [VL 기록 7.1절](log/2026-11-16_vl.md#71-채택-판정-보완과-표-숫자-재현율-대상) |
| VLM 입력 색 순서 | RGB(`project_vlm_input_channel_order`, 2026-11-15) | PaddleX 로컬 경로만 BGR 배열을 그대로 VLM에 넣고 서버 경로·모델 카드는 RGB다. 블록 실험에서 영향 방향이 일정하지 않아 27페이지 재파싱으로 이전 BGR 실행과 비교한다. 재인식의 `channel_order`도 같은 값으로 둔다 | [원인 조사 2절](log/2026-11-13_vl.md#2-입력렌더링-vlm-입력-색-순서) |
| Structure 표 인식 입력 | 수식 영역을 칠하기 전 페이지(`project_table_input_image`, 2026-11-15) | 라이브러리는 수식 영역을 흰색으로 칠한 페이지로 표를 인식해 머리글의 수식 칸이 빈다. 표 인식에만 원래 페이지를 넣고 OCR은 그대로 둔다. 라이브러리 내부 하위 파이프라인을 감싸므로 PaddleX 버전이 바뀌면 경로를 다시 확인한다 | [원인 조사 5.3절](log/2026-11-13_structure.md#53-detr-p13-table-4-머리글과-체크-표시) |
| 검토 PDF 경계 검사 | 렌더링 1픽셀(행렬로 계산)까지는 경고로 보지 않고 초과량만 기록(2026-11-15) | PyMuPDF가 렌더링 크기를 정수 픽셀로 올림해 이미지 끝에 닿은 상자가 1픽셀 미만 넘는다. 좌표 오류가 아니라 `partial`로 올리지 않는다 | [원인 조사 6절](log/2026-11-13_vl.md#6-결과-변환저장-bbox-경계-초과와-partial) |
| 텍스트층 대조 신호 | 규칙 0.4.0(2026-11-15). 잘린 단어, 표 숫자·열 수, 그림 단어 재현율, 블록 밖 줄, 영문 블록의 한중일 문자, 등차 숫자(행 방향, 2026-11-16부터 열 방향 구간도). 0.5.0(2026-11-21): 잘린 단어 중 블록 내용에 있는 단어는 뺌, 그림 속 빠진 줄(글꼴 4pt 미만 줄은 보지 않음), 표 행 정렬, 표 열 수는 텍스트층으로 다시 만든 표의 열 범위로 셈, 단어 토큰은 NFKC로 정규화 | VL의 바꾸기·누락은 원시 근거가 없어 원문 텍스트층과 대조해야 드러난다. 기준값은 선정 27페이지 개발 표본에서 정했다. 글꼴 하한은 다른 페이지를 줄여 넣은 섬네일 글자(Toyota p2, 0.7~2.6pt)를 이 페이지 내용으로 넣지 않으려고 두었다([기록](log/2026-11-21_vl.md#33-toyota-p2-섬네일-글자이번-묶음에서-찾고-고침)) | `quality_checks.py`, [text_layer.py](../../parsing/text_layer.py), [table_text_layer.py](../../parsing/table_text_layer.py) |
| 보강 | 저장된 원시 결과로만 계산, 원래 내용은 보존하고 출처(`content_origin`) 표시(2026-11-15) | Structure는 원시 OCR 줄과 상자가 남아 모델을 다시 돌리지 않고 되돌릴 수 있다. 블록 밖 텍스트층 줄은 두 파서 모두 원문 글자로 보충한다 | [Structure 원인 조사 8.1절](log/2026-11-13_structure.md#81-하이브리드-파싱이-필요한-이유) |
| 표 재분할 | 구조 토큰 상한에 닿은 Structure 표만 흰 여백에서 2~4조각으로 나눠 다시 인식(2026-11-15) | 상한은 모델 그래프에 고정돼 바꿀 수 없다. 조각마다 상한 미만·셀이 없는 자리 없음·행 수가 텍스트층 줄 수 이하인 분할 중 행이 가장 많은 쪽을 고른다 | [원인 조사 5.2절](log/2026-11-13_structure.md#52-구조-토큰-상한-501) |
| 표 분할 | 셀이 없는 자리가 있는 Structure 표를 표 너비 전체가 흰 가로 여백과 가장 넓은 흰 세로 여백 하나에서 나눠 다시 인식. 조각의 셀이 없는 자리 합이 줄고 텍스트층 단어 재현율이 낮아지지 않을 때만 채택(2026-11-21) | 레이아웃 모델이 서로 다른 구조를 상자 하나로 낸 경우(P-02)다. 세로 선 없는 표는 열 사이가 모두 흰 여백라 세로는 한 번만, 대상은 셀이 없는 자리가 있는 표로 제한한다 | [계획 2.3절](../planning/PARSING_REMAINING_ISSUES_PLAN.md#23-표-상자-분할p-02) |
| 텍스트층 표 대조 | 표마다 텍스트층 단어로 표(열 범위·머리글·데이터 행)를 다시 만들어 모델 표와 비교. 열 수·빠진 숫자·행 정렬 중 하나가 틀리고 다시 만든 표가 `clean_grid`를 통과하면 그 표로 바꾸고, 아니면 칸 단위로만 고침(기호 한 글자, 빈 머리글, 빈 아이콘 칸)(2026-11-21) | 디지털 PDF의 텍스트층은 원문 글자와 좌표라 모델이 처음부터 틀린 열 수(VL)나 칸 상자 어긋남(Structure)을 모델 없이 되돌릴 수 있다. 칸마다 여러 줄 글이 든 표는 다시 만든 표가 `clean_grid`를 통과하지 못해 바꾸지 않는다. 텍스트층이 없는 표는 다루지 못한다 | [계획 2.1·2.2절](../planning/PARSING_REMAINING_ISSUES_PLAN.md#21-표-텍스트층으로-다시-만든-표p-10-p-11) |
| 차트 PP-OCR | VL 재인식 시도 목록에 PP-OCR(PP-OCRv6, Structure와 같은 모델)을 둠. 최대 생성 길이 차트의 마지막 시도와 등차 수치 차트(P-15)의 시도(2026-11-21) | 생성 모델이 아니라 반복·지어낸 값이 없다. 대신 인쇄된 글자(축·범례·라벨)만 나오고 차트 값은 없다. Structure는 같은 문제(P-16)를 원시 OCR 줄로 해결했다 | [계획 2.6절](../planning/PARSING_REMAINING_ISSUES_PLAN.md#26-차트-생성-실패와-지어낸-수치p-04-슬라이드-p6-p-15-슬라이드-p15) |
| 그림 글자 순서 | 다시 묶은 문단을 XY-cut 순서로 놓음(글자 높이의 `xycut_gap_ratio`배 이상 빈 틈에서 열·행으로 나눔)(2026-11-21) | 나란히 놓인 도식의 글이 높이 순서로 번갈아 나오지 않게 한다(P-03). 같은 내용의 순서만 바뀐다 | [계획 2.4절](../planning/PARSING_REMAINING_ISSUES_PLAN.md#24-그림-속-글자-순서p-03) |

## 3. 실행

명령, 입력 준비, 실행 부작용은 루트 README에 있다.

- [파싱 실행](../../README.md#파싱-실행)
- [결과 확인](../../README.md#결과-확인)
- [저장 결과의 규칙 검사](../../README.md#저장-결과의-규칙-검사)
- [최대 생성 길이에 닿은 블록 재인식](../../README.md#최대-생성-길이에-닿은-블록-재인식)

## 4. 출력 형식

페이지 JSON의 필드, ID 규칙, 이미지 좌표와 PDF 좌표의 관계는 루트
[README의 페이지 JSON 필드와 ID·좌표 연결](../../README.md#페이지-json-필드와-id좌표-연결)에 있다.
재인식 결과(`run.json`·`blocks.jsonl`·`crops/`·`summary.json`)의 필드는
[parsing/rerecognize.py](../../parsing/rerecognize.py)의 모듈 설명에 있다.

실행 폴더의 저장 형식(문서 ID = 문서명 SHA-256, `documents/<문서 ID>/page_00001.json`, `source.pdf`,
`selection.json`, 페이지 ID `<문서 ID>:p<번호>`, 페이지 번호 기준 `pdf_viewer_1_based`)은
[parsing/result_store.py](../../parsing/result_store.py) 한곳에서 정의하고, 아래 읽는 코드도 그 정의를 가져다 쓴다(2026-11-12).
예전에는 모듈마다 같은 규칙을 따로 적어 한쪽만 바뀌어도 드러나지 않았다.

페이지 JSON의 `parsing.blocks`를 읽는 코드는 다음과 같다. 형식을 바꾸면 함께 확인한다.

| 읽는 코드 | 용도 |
|---|---|
| [chunking/run.py](../../chunking/run.py)·[structure.py](../../chunking/structure.py) | 청크 생성 |
| [parsing/quality_checks.py](../../parsing/quality_checks.py)·[validate_run.py](../../parsing/validate_run.py) | 규칙 검사 |
| [parsing/rerecognize.py](../../parsing/rerecognize.py) | 재인식 대상 선택 |
| [parsing/enrich.py](../../parsing/enrich.py)·[table_resplit.py](../../parsing/table_resplit.py) | 보강·표 재분할 대상 선택 |
| [parsing/resume.py](../../parsing/resume.py) | 중단 실행의 저장 페이지 재사용 |
| [experiments/compare.py](../../experiments/compare.py)·[evaluate.py](../../experiments/evaluate.py) | 실행 전후 비교·정답 기반 평가 |

## 5. 알려진 한계

- 정답 전사본이 없어 문자·표·문장 위치 정확도를 측정하지 않았다. 지금까지의 판단은 정성 대조와 규칙 신호다.
- 미해결 문제는 [파싱 이슈 목록](log/README.md#이슈-목록)에서 상태가 "미해결"·"부분 해결"인 행을 본다.
  2026-11-13에 "관찰만"이던 이슈까지 원인을 조사했고([VL](log/2026-11-13_vl.md), [Structure](log/2026-11-13_structure.md)),
  2026-11-15~17에 수정을 적용해 다시 파싱했다([VL](log/2026-11-16_vl.md), [Structure](log/2026-11-16_structure.md)).
- 텍스트층 대조 신호와 재인식·보강의 기준값은 선정 27페이지 개발 표본에서 정했다. 전체 문서에서 거짓 양성과 대상 수를 다시 재야 한다.
- VL의 실수 중 생성 단계에서 생긴 것(값 라벨 없는 차트의 수치 생성, 생성 중 항목 누락, 처음부터 틀린 표 열 수)은 모델 출력 자체를 고칠 수 없다.
  2026-11-21부터는 텍스트층이 있으면 텍스트층 글자로 바꾸거나 보충하고, 차트는 PP-OCR의 인쇄된 글자로 바꾼다.
  텍스트층이 없는 스캔 페이지의 표·그림 누락은 여전히 탐지하지 못한다.
  두 파서의 고칠 수 있는 것과 없는 것의 비교는 [Structure 원인 조사 8.1절](log/2026-11-13_structure.md#81-하이브리드-파싱이-필요한-이유)에 있다.
- 수식 첨자(DETR p5)는 원문 PDF의 조판 그대로라 파싱 오류가 아니었다.

## 6. 현재 상태

- 최신 파싱 실행: VL [parsing_vl_20261115T235327333287Z](../../outputs/parsing_vl_20261115T235327333287Z),
  Structure [parsing_structure_20261115T230635858744Z](../../outputs/parsing_structure_20261115T230635858744Z)(이슈 수정 재파싱)
- 최신 후처리(2026-11-21 묶음, [VL 기록](log/2026-11-21_vl.md)·[Structure 기록](log/2026-11-21_structure.md)): 재인식 [rerecognition_vl_20261121T012133440656Z](../../outputs/rerecognition_vl_20261121T012133440656Z),
  보강 [VL](../../outputs/enrichment_vl_20261121T032228271060Z)·[Structure](../../outputs/enrichment_structure_20261121T032227892960Z),
  표 재분할 [table_resplit_structure_20261121T012223242334Z](../../outputs/table_resplit_structure_20261121T012223242334Z)
- Structure 후속 후처리(2026-11-21, 주 파서 결정 뒤, [Structure 기록 7절](log/2026-11-21_structure.md#7-후속-남은-신호-원인-수정규칙-060)): 표 재분할 [table_resplit_structure_20261121T043703131126Z](../../outputs/table_resplit_structure_20261121T043703131126Z),
  보강 [enrichment_structure_20261121T044428022876Z](../../outputs/enrichment_structure_20261121T044428022876Z). VL 후처리는 비교 경로라 다시 만들지 않았다.
- 규칙 검사 버전: 0.6.0(span 잇기·같은 span 칸, `clean_grid`를 통과한 텍스트층 표만 열 수 비교, 재현율 글꼴 하한, 글 블록 텍스트층 재현율 신호, 2026-11-21). VL 후처리 결과는 0.5.0이다
- 파싱 이슈 24개 중 해결 18, 부분 해결 3(P-02 Toyota p32 표 구조, P-09 아이콘 뜻, P-23 표 칸 OCR 오류), 한계 2(P-20 차트 PP-OCR 오인식, P-24 아이콘 한자),
  정상 동작 1이다([이슈 목록](log/README.md#이슈-목록)). 404쪽 전체 파싱은 27쪽 결과를 확인한 뒤 Structure로 한다.
