# 실행 전후 비교 보고서

기준 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_structure_20261122T134337926235Z
비교 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_structure_20261122T134951152541Z

## 요약

| 항목 | 값 |
|---|---|
| after_problems | 0 |
| before_problems | 0 |
| common_pages | 2 |
| different_pdf_pages | 0 |
| model_comparison | incomplete |
| page_count | 2 |
| quality_status | unmeasured |
| unconfirmed_pdf_pages | 0 |

## 실행 설정 변경

| 설정 경로 | 변경 종류 | 전 | 후 |
|---|---|---|---|
| parser_options/cpu_threads | changed | 4 | 32 |
| scan_max_render_dpi | type_changed | 300 | None |

## 소스 변경

### parsing/quality_checks.py

unchanged / unavailable

수집이 보류되거나 실패한 소스
### parsing/table_text_layer.py

unchanged / unavailable

수집이 보류되거나 실패한 소스
### parsing/text_layer.py

unchanged / unavailable

수집이 보류되거나 실패한 소스

## 품질

상태: unmeasured

원문 확인한 정답 파일이 전달되지 않음

## 비용·모델·입력 근거

상세 관측값·모델 파일 목록·출력 차이·매칭 근거는 같은 폴더의 comparison.json에 보존한다.
RSS 최대값은 관측 최대값이며 블록 위치 점수는 문장 위치의 정밀 검증과 구분한다.
