# 실행 전후 비교 보고서

기준 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_structure_20261122T140044311727Z
비교 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_structure_20261123T042950326137Z

## 요약

| 항목 | 값 |
|---|---|
| after_problems | 0 |
| before_problems | 0 |
| common_pages | 404 |
| different_pdf_pages | 0 |
| model_comparison | incomplete |
| page_count | 404 |
| quality_status | unmeasured |
| unconfirmed_pdf_pages | 0 |

## 실행 설정 변경

| 설정 경로 | 변경 종류 | 전 | 후 |
|---|---|---|---|
| parser_options/project_textline_orientation | added | (키 없음) | recognition_score |

## 소스 변경

### configs/caption.json

changed / verified

```diff
--- before/configs/caption.json
+++ after/configs/caption.json
@@ -1,6 +1,6 @@
 {
   "schema_version": "project.caption.v2",
-  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
+  "input_run": "../outputs/parsing_structure_20261123T004101886702Z",
   "output_root": "../outputs",
   "labels": [
     "image",
@@ -29,7 +29,7 @@
     "long_arithmetic_run"
   ],
   "ocr_agreement": {
-    "run": null,
+    "run": "../outputs/ocr_agreement_structure_20261123T031434034333Z",
     "min_similarity": 0.5,
     "min_support": 1
   },

```

### configs/chunking.json

changed / verified

```diff
--- before/configs/chunking.json
+++ after/configs/chunking.json
@@ -2,15 +2,15 @@
   "schema_version": "project.chunking.v1",
   "input_runs": [
     "../outputs/parsing_vl_20261115T235327333287Z",
-    "../outputs/parsing_structure_20261115T230635858744Z"
+    "../outputs/parsing_structure_20261123T004101886702Z"
   ],
   "rerecognition_runs": [
     "../outputs/rerecognition_vl_20261121T012133440656Z"
   ],
   "enrichment_runs": [
     "../outputs/enrichment_vl_20261121T032228271060Z",
-    "../outputs/enrichment_structure_20261121T044428022876Z",
-    "../outputs/table_resplit_structure_20261121T043703131126Z"
+    "../outputs/enrichment_structure_20261123T040215868602Z",
+    "../outputs/table_resplit_structure_20261123T030700222108Z"
   ],
   "selection": "selection.json",
   "output_root": "../outputs",

```

### configs/enrichment.json

changed / verified

```diff
--- before/configs/enrichment.json
+++ after/configs/enrichment.json
@@ -1,10 +1,10 @@
 {
   "schema_version": "project.enrichment.v2",
-  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
-  "base_runs": ["../outputs/rerecognition_vl_20261121T012133440656Z", "../outputs/table_resplit_structure_20261121T043703131126Z"],
+  "input_run": "../outputs/parsing_structure_20261123T004101886702Z",
+  "base_runs": ["../outputs/rerecognition_vl_20261121T012133440656Z", "../outputs/table_resplit_structure_20261123T030700222108Z"],
   "output_root": "../outputs",
   "rules": ["region_ocr", "dropped_layout", "table_text_layer", "table_unplaced_ocr", "table_pdf_images",
-            "uncovered_text_layer", "visual_text_layer_lines", "text_layer_text", "icon_ocr_tokens"],
+            "uncovered_text_layer", "visual_text_layer_lines", "text_layer_text", "ocr_agreement"],
   "regroup": {
     "line_overlap_ratio": 0.6,
     "same_line_gap_ratio": 1.5,
@@ -23,7 +23,7 @@
     "cell_image_min_coverage": 0.5
   },
   "ocr_agreement": {
-    "run": null,
+    "run": "../outputs/ocr_agreement_structure_20261123T031434034333Z",
     "min_similarity": 0.5,
     "min_support": 1
   }

```

### configs/ocr_agreement.json

changed / verified

```diff
--- before/configs/ocr_agreement.json
+++ after/configs/ocr_agreement.json
@@ -1,6 +1,6 @@
 {
   "schema_version": "project.ocr_agreement.v1",
-  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
+  "input_run": "../outputs/parsing_structure_20261123T004101886702Z",
   "output_root": "../outputs",
   "region_labels": [
     "image",
@@ -33,6 +33,7 @@
     "text_recognition_model_name": "PP-OCRv6_medium_rec",
     "use_textline_orientation": true,
     "textline_orientation_model_name": "PP-LCNet_x1_0_textline_ori",
+    "textline_orientation_rule": "recognition_score",
     "cpu_threads": 8
   }
 }

```

### configs/rerecognition.json

changed / verified

```diff
--- before/configs/rerecognition.json
+++ after/configs/rerecognition.json
@@ -75,6 +75,7 @@
     "text_recognition_model_name": "PP-OCRv6_medium_rec",
     "use_textline_orientation": true,
     "textline_orientation_model_name": "PP-LCNet_x1_0_textline_ori",
+    "textline_orientation_rule": "recognition_score",
     "cpu_threads": 8,
     "regroup": {
       "line_overlap_ratio": 0.6,

```

### configs/table_resplit.json

changed / verified

```diff
--- before/configs/table_resplit.json
+++ after/configs/table_resplit.json
@@ -1,6 +1,6 @@
 {
   "schema_version": "project.table_resplit.v3",
-  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
+  "input_run": "../outputs/parsing_structure_20261123T004101886702Z",
   "output_root": "../outputs",
   "device": "cpu",
   "cpu_threads": 4,

```

### experiments/postprocess_gate.py

changed / verified

```diff
--- before/experiments/postprocess_gate.py
+++ after/experiments/postprocess_gate.py
@@ -6,6 +6,8 @@
 - B2: 텍스트층 있는 페이지에서 최종 청크 글에 든 텍스트층 단어 비율이 이전보다 낮지 않다.
   표 블록 영역 안 텍스트층 숫자 중 그 페이지 청크 글에 없는 숫자가 0개다.
 입력: 두 청킹 실행 폴더의 chunks.jsonl·summary.json·run.json, 그 입력 파싱 실행의 페이지 JSON(텍스트층·블록).
+두 입력 파싱 실행은 같지 않아도 되지만 선정 목록(selection.json, 문서·페이지)은 같아야 한다. 2026-11-23 줄 방향 판정 수정으로
+파싱 자체가 바뀌어, 이전 결과와 파싱+후처리 전체를 같은 페이지에서 비교하기 위해서다. 이때 파싱 몫과 후처리 몫은 이 비교로 나눌 수 없다.
 출력: 표준 출력 JSON(파일을 만들지 않는다). 결과는 파싱 기록에 옮겨 적는다.
 
 계산
@@ -24,8 +26,9 @@
 from pathlib import Path
 
 # 내부 모듈: common.files는 엄격한 JSON 읽기, parsing.text_layer는 텍스트층 단어·숫자와 사각형 계산,
-# parsing.quality_checks.LIMITS는 단어 잇기 기준(규칙 검사와 같은 값)이다.
+# parsing.quality_checks.LIMITS는 단어 잇기 기준(규칙 검사와 같은 값), parsing.result_store.SELECTION_FILE은 실행 폴더의 선정 목록 파일 이름이다.
 from common.files import read_json
+from parsing.result_store import SELECTION_FILE
 from parsing import text_layer
 from parsing.quality_checks import LIMITS
 
@@ -95,16 +98,17 @@
 
 
 def gate(before: Path, after: Path, new_rules: list[str]) -> dict:
-    """B1·B2 판정이다. 두 실행의 입력 파싱 실행이 다르면 페이지 비교가 뜻이 없어 멈춘다."""
+    """B1·B2 판정이다. 두 입력 파싱 실행의 선정 목록(문서·페이지)이 다르면 페이지 비교가 뜻이 없어 멈춘다."""
     old, new = load_chunks(before), load_chunks(after)
-    if old["input_run"] != new["input_run"]:
-        raise ValueError("두 청킹 실행의 입력 파싱 실행이 다릅니다.")
+    if read_json(old["input_run"] / SELECTION_FILE) != read_json(new["input_run"] / SELECTION_FILE):
+        raise ValueError("두 청킹 실행의 입력 파싱 실행이 다룬 문서·페이지가 다릅니다.")
     old_flags, new_flags = flag_counts(old["summary"]), flag_counts(new["summary"])
     new_only = {rule: count for rule, count in new_flags["by_flag"].items() if rule in new_rules}
     old_kept = {rule: count for rule, count in new_flags["by_flag"].items() if rule not in new_rules}
     kept_old, kept_new = preservation(old), preservation(new)
     lost_numbers = missing_table_numbers(new)
     return {"before": str(before), "after": str(after),
+            "input_runs": {"before": str(old["input_run"]), "after": str(new["input_run"])},
             "B1": {"before": old_flags, "after": new_flags, "new_rules": new_only,
                    "after_without_new_rules": old_kept,
                    # 신호 규칙별 청크 수의 합이 늘지 않아야 한다(새 규칙 제외). 한 청크에 신호가 여럿이면 여러 번 센다.

```

### parsing/ocr_agreement.py

changed / verified

```diff
--- before/parsing/ocr_agreement.py
+++ after/parsing/ocr_agreement.py
@@ -68,7 +68,8 @@
 VLM_FIELDS = frozenset({"repo_id", "revision", "device", "dtype", "cpu_threads", "prompt", "max_new_tokens",
                         "min_pixels", "max_pixels"})
 TEXT_OCR_FIELDS = frozenset({"model_root", "device", "text_detection_model_name", "text_recognition_model_name",
-                             "use_textline_orientation", "textline_orientation_model_name", "cpu_threads"})
+                             "use_textline_orientation", "textline_orientation_model_name", "textline_orientation_rule",
+                             "cpu_threads"})
 READERS = ("text_ocr", "vlm")
 POINTS_PER_INCH = 72
 RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"

```

### parsing/quality_checks.py

unchanged / unavailable

수집이 보류되거나 실패한 소스
### parsing/render_check.py

changed / verified

```diff
--- before/parsing/render_check.py
+++ after/parsing/render_check.py
@@ -190,9 +190,10 @@
     cpu_threads를 주면 재현을 확인한 뒤 추론 스레드 수만 바꾼다. 모델·옵션은 같고 속도만 달라지는 값이라
     (입력 실행은 4스레드로 파싱 한 번에 수 분) 채점 시간을 줄이려고 둔다. 실제로 쓴 값은 run.json의 parser_settings에 남는다.
     """
-    from .structure_parser import parser_options, predict_options
-
-    recorded = run["parser_options"]
+    from .structure_parser import ABSENT_PROJECT_OPTIONS, parser_options, predict_options
+
+    # 옵션이 생기기 전 실행 기록에는 그 키가 없다. 그때의 동작 값으로 채워 재현을 비교한다.
+    recorded = {**ABSENT_PROJECT_OPTIONS, **run["parser_options"]}
     arguments = {"device": recorded["device"], "formula_model": recorded["formula_recognition_model_name"],
                  "cpu_threads": recorded["cpu_threads"]}
     defaults = parser_options(**arguments)

```

### parsing/rerecognize.py

changed / verified

```diff
--- before/parsing/rerecognize.py
+++ after/parsing/rerecognize.py
@@ -67,11 +67,13 @@
 # quality_checks는 원래 출력과 재인식 출력을 같은 반복·길이 규칙으로 판정하고 대상 신호를 만든다,
 # text_layer는 단어 토큰·한중일 문자·사각형 계산을 맡는다.
 # enrich의 regroup은 PP-OCR 줄을 보강과 같은 규칙으로 문단·XY-cut 순서로 묶는다.
+# structure_parser의 apply_textline_orientation은 PP-OCR 줄 방향 판정을 Structure 파서와 같은 규칙으로 바꾼다.
 import common
 from common.files import digest, file_hash, read_json, write_json
 from .enrich import regroup
 from .pdf_source import load_selection
 from .result_store import SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path, page_stem
+from .structure_parser import apply_textline_orientation
 from .quality_checks import (LIMITS, LIMITS_RECORD, RULE_VERSION, arithmetic_columns, arithmetic_rows, content_findings, inspect_page,
                              table_output_numbers)
 from . import text_layer
@@ -88,7 +90,8 @@
 TABLE_NUMBER_RECALL_FIELDS = frozenset({"min_recall"})
 ARITHMETIC_FIELDS = frozenset({"labels", "attempts"})
 TEXT_OCR_FIELDS = frozenset({"model_root", "text_detection_model_name", "text_recognition_model_name",
-                             "use_textline_orientation", "textline_orientation_model_name", "cpu_threads", "regroup"})
+                             "use_textline_orientation", "textline_orientation_model_name", "textline_orientation_rule",
+                             "cpu_threads", "regroup"})
 # 시도 목록 항목에 쓸 수 있는 VLM 밖 인식기다. text_ocr은 문자 검출·인식 모델이다.
 ENGINES = ("text_ocr",)
 RESOLVED, NOT_WORSE, WORSE = "resolved", "not_worse", "worse"
@@ -372,12 +375,15 @@
     """
     from paddleocr import PaddleOCR
     settings = config["text_ocr"]
-    return PaddleOCR(text_detection_model_name=settings["text_detection_model_name"],
-                     text_recognition_model_name=settings["text_recognition_model_name"],
-                     textline_orientation_model_name=settings["textline_orientation_model_name"],
-                     use_doc_orientation_classify=False, use_doc_unwarping=False,
-                     use_textline_orientation=settings["use_textline_orientation"], enable_mkldnn=False,
-                     device=config["model"]["device"], cpu_threads=settings["cpu_threads"])
+    ocr = PaddleOCR(text_detection_model_name=settings["text_detection_model_name"],
+                    text_recognition_model_name=settings["text_recognition_model_name"],
+                    textline_orientation_model_name=settings["textline_orientation_model_name"],
+                    use_doc_orientation_classify=False, use_doc_unwarping=False,
+                    use_textline_orientation=settings["use_textline_orientation"], enable_mkldnn=False,
+                    device=config["model"]["device"], cpu_threads=settings["cpu_threads"])
+    # 줄 방향 판정 규칙은 Structure 파서와 같은 함수로 건다(textline_orientation_rule, structure_parser.TEXTLINE_ORIENTATION_MODES).
+    apply_textline_orientation(ocr.paddlex_pipeline, settings["textline_orientation_rule"])
+    return ocr
 
 
 def read_text_ocr(ocr, image_rgb: np.ndarray, settings: dict) -> str:

```

### parsing/structure_parser.py

changed / verified

```diff
--- before/parsing/structure_parser.py
+++ after/parsing/structure_parser.py
@@ -23,6 +23,14 @@
 # "restore_formula_regions": 수식 영역을 칠하기 전 픽셀로 되돌린 사본으로 표를 인식한다.
 PROJECT_OPTION_PREFIX = "project_"
 TABLE_INPUT_MODES = ("library_default", "restore_formula_regions")
+# 줄 방향 판정 선택지다(2026-11-23, docs/parsing/log/2026-11-22_structure.md 5절).
+# "library_default": 방향 분류 모델이 180도라고 하면 그대로 뒤집어 인식한다.
+# "recognition_score": 180도 판정이 나온 줄만 뒤집은 쪽과 그대로인 쪽을 둘 다 인식해, 뒤집은 쪽 인식 점수가 더 높을 때만 뒤집는다.
+TEXTLINE_ORIENTATION_MODES = ("library_default", "recognition_score")
+# PaddleX 줄 방향 분류(PP-LCNet_x1_0_textline_ori)의 class_ids 정의다. 0은 0도, 1은 180도다(ocr/pipeline.py rotate_image).
+UPRIGHT, ROTATED_180 = 0, 1
+# 이 옵션이 생기기 전 실행 기록(run.json parser_options)에는 키가 없다. 없으면 그때의 동작(라이브러리 그대로)으로 읽는다.
+ABSENT_PROJECT_OPTIONS = {"project_textline_orientation": "library_default"}
 
 # 내부 결과 모듈은 JSON 변환·영역 검증·오류·시간 기록을 맡는다.
 # VL과 같은 형식으로 저장하되 source와 요소 ID 접두사는 구분한다.
@@ -82,6 +90,10 @@
         # 2026-11-15 결정: 표 인식에만 칠하기 전 이미지를 넣는다. OCR은 그대로 칠한 이미지를 써서 수식 글자를
         # 두 번 읽지 않고, 표 칸에 넣는 글자 후보(OCR 줄 + $수식$)도 라이브러리 그대로다.
         "project_table_input_image": "restore_formula_regions",
+        # 프로젝트 보정(2026-11-23): 줄 방향 분류 모델이 똑바른 줄을 180도로 판정해 뒤집어 읽는 일이 있다.
+        # 404쪽 실행에서 텍스트층이 있는 페이지의 180도 판정 줄은 텍스트층과의 유사도가 평균 0.459였다(그대로 둔 줄 0.963).
+        # 180도 판정 줄만 양쪽으로 인식해 점수가 높은 쪽을 쓰면 0.823이 됐다. 실제로 돌아간 글자는 뒤집은 쪽 점수가 높아 그대로 뒤집힌다.
+        "project_textline_orientation": "recognition_score",
     }
     options.update(deepcopy(overrides or {}))
     return options
@@ -148,29 +160,112 @@
     pipeline.table_recognition_pipeline = _Delegate(table, table_call)
 
 
+def apply_textline_orientation(ocr_pipeline, mode: str, log: list | None = None) -> None:
+    """OCR 하위 파이프라인의 줄 방향 판정을 바꾼다. library_default면 바꾸지 않는다.
+
+    PaddleX OCR 파이프라인은 방향 분류 결과의 class_ids만 읽어 줄 이미지를 180도 돌린 뒤 인식한다(ocr/pipeline.py 432~442행).
+    여기서는 분류 모델을 감싸, 180도 판정이 나온 줄만 그대로인 이미지와 돌린 이미지를 같은 인식 모델로 읽고
+    돌린 쪽 점수가 더 높을 때만 180도를 남긴다. 나머지 줄은 분류 결과 그대로다. 점수가 같으면 돌리지 않는다.
+    log를 주면 180도 판정 줄마다 {"upright_score", "rotated_score", "rotated"}를 더한다.
+    추가 비용은 180도 판정 줄 수의 두 배만큼의 인식이다(404쪽 실행에서 전체 줄의 약 0.7%).
+    """
+    if mode not in TEXTLINE_ORIENTATION_MODES:
+        raise ValueError(f"project_textline_orientation은 {TEXTLINE_ORIENTATION_MODES} 중 하나여야 합니다.")
+    if mode == "library_default":
+        return
+    # OCRPipeline은 병렬 래퍼이고 실제 모델은 안쪽 _pipeline(_OCRPipeline)에 있다.
+    # 경로·속성이 없으면 버전이 바뀐 것이라, 보정을 조용히 빼지 않고 멈춘다.
+    core = getattr(ocr_pipeline, "_pipeline", ocr_pipeline)
+    if not all(hasattr(core, name) for name in ("use_textline_orientation", "text_rec_model", "rotate_image")):
+        raise RuntimeError("OCR 파이프라인의 방향 분류·인식 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.")
+    if not core.use_textline_orientation:
+        return
+    classifier, recognizer = core.textline_orientation_model, core.text_rec_model
+    if isinstance(classifier, _Delegate):
+        return
+
+    def classify(original, images, *args, **kwargs):
+        images = list(images)
+        results = list(original(images, *args, **kwargs))
+        flagged = [i for i, r in enumerate(results) if int(np.asarray(r["class_ids"]).ravel()[0]) == ROTATED_180]
+        if not flagged:
+            return results
+        # 돌린 이미지는 라이브러리가 실제로 인식할 이미지와 같아야 하므로 파이프라인의 rotate_image를 쓴다(warpAffine).
+        rotated_images = core.rotate_image([images[i] for i in flagged], [ROTATED_180] * len(flagged))
+        # 한 줄의 두 방향을 [그대로, 돌린 것] 짝으로 이어 넣는다. 인식 모델은 묶음 안 최대 폭까지 오른쪽을 채우므로,
+        # 짝이 같은 묶음에 들어가야 두 점수를 같은 조건으로 비교한다(묶음 크기가 짝수면 짝이 나뉘지 않는다).
+        pairs = [image for i, turned in zip(flagged, rotated_images) for image in (images[i], turned)]
+        reads = list(recognizer(pairs))
+        for k, i in enumerate(flagged):
+            upright, rotated = float(reads[2 * k]["rec_score"]), float(reads[2 * k + 1]["rec_score"])
+            keep = rotated > upright
+            if not keep:
+                # 결과 객체는 dict 하위 클래스다. 원래 객체를 바꾸지 않고 class_ids만 바꾼 사본을 돌려준다.
+                results[i] = {**results[i], "class_ids": np.array([UPRIGHT])}
+            if log is not None:
+                log.append({"upright_score": upright, "rotated_score": rotated, "rotated": keep})
+        return results
+
+    core.textline_orientation_model = _Delegate(classifier, classify)
+
+
 def build_parser(device: str, formula_model: str, cpu_threads: int, *, overrides: dict | None = None):
     """명시한 설정으로 모델을 로딩하고 프로젝트 보정을 적용한다. 초기화 실패는 실행부에 전달한다."""
     options = parser_options(device, formula_model, cpu_threads, overrides=overrides)
     library = {k: v for k, v in options.items() if not k.startswith(PROJECT_OPTION_PREFIX)}
     project = {k: v for k, v in options.items() if k.startswith(PROJECT_OPTION_PREFIX)}
-    unknown = set(project) - {"project_table_input_image"}
+    unknown = set(project) - {"project_table_input_image", "project_textline_orientation"}
     if unknown:
         raise ValueError(f"알 수 없는 프로젝트 보정 옵션입니다: {sorted(unknown)}")
+    orientation = {**ABSENT_PROJECT_OPTIONS, **project}["project_textline_orientation"]
+    if orientation not in TEXTLINE_ORIENTATION_MODES:
+        raise ValueError(f"project_textline_orientation은 {TEXTLINE_ORIENTATION_MODES} 중 하나여야 합니다.")
 
     # PaddleOCR의 PPStructureV3는 레이아웃·OCR·표·수식 모델을 연결한다.
     # 지연 import로 도움말·설정 조회만으로 모델을 로딩하지 않게 한다.
     from paddleocr import PPStructureV3
 
     parser = PPStructureV3(**library)
+    # 줄 방향 보정은 표 입력 보정보다 먼저 건다. 표 파이프라인이 _Delegate로 감싸지면 속성 설정이 원래 객체에 닿지 않는다.
+    # 페이지 전체 OCR(general_ocr_pipeline)과 표 파이프라인 안 OCR(있을 때)에 같은 판정을 쓴다.
+    parser.project_textline_orientation_log = []
+    try:
+        pipeline = parser.paddlex_pipeline._pipeline
+        table = getattr(pipeline.table_recognition_pipeline, "_pipeline", pipeline.table_recognition_pipeline)
+        page_ocr, table_ocr = pipeline.general_ocr_pipeline, table.general_ocr_pipeline
+    except AttributeError as exc:
+        raise RuntimeError("OCR 하위 파이프라인 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc
+    log = parser.project_textline_orientation_log
+    apply_textline_orientation(page_ocr, orientation, log)
+    if table_ocr is not None:
+        apply_textline_orientation(table_ocr, orientation, log)
+    # 표 파이프라인은 PP-StructureV3 설정(use_ocr_model: False)에서 OCR을 미리 만들지 않고, 표 방향 분류 등이 필요한
+    # 첫 predict 때 create_pipeline으로 만든다(table_recognition/pipeline_v2.py 1221~1231행). 그때 만든 OCR에도 같은 규칙을 건다.
+    if orientation != "library_default":
+        create = table.create_pipeline
+
+        def create_with_rule(config, **kwargs):
+            created = create(config, **kwargs)
+            if hasattr(getattr(created, "_pipeline", created), "textline_orientation_model"):
+                apply_textline_orientation(created, orientation, log)
+            return created
+
+        table.create_pipeline = create_with_rule
     apply_table_input_image(parser, project["project_table_input_image"])
     return parser
 
 
 def parse_image(parser, image: np.ndarray, page_id: str, *, predict_overrides: dict | None = None) -> dict:
-    """VL과 구분한 source·요소 ID로 원본 결과와 영역을 반환한다."""
+    """VL과 구분한 source·요소 ID로 원본 결과와 영역을 반환한다.
+
+    줄 방향 보정을 켠 파서면 이 페이지의 180도 판정 줄 기록을 project_textline_orientation에 남긴다.
+    """
     options = predict_options()
     options.update(deepcopy(predict_overrides or {}))
-    return predict_page(
+    log = getattr(parser, "project_textline_orientation_log", None)
+    if log is not None:
+        log.clear()
+    output = predict_page(
         parser,
         image,
         page_id,
@@ -178,3 +273,8 @@
         "structure",
         predict_options=options,
     )
+    if log is not None:
+        output["project_textline_orientation"] = {"classified_180": len(log),
+                                                  "kept_upright": sum(not d["rotated"] for d in log),
+                                                  "lines": list(log)}
+    return output

```

### parsing/table_resplit.py

changed / verified

```diff
--- before/parsing/table_resplit.py
+++ after/parsing/table_resplit.py
@@ -504,8 +504,9 @@
                                           for _, _, b, mode in find_targets(input_run)]}, ensure_ascii=False))
             return 0
         # 파싱 실행에 기록된 생성자 설정 그대로 파서를 만든다. 프로젝트 보정(project_*)도 같이 적용된다.
-        from .structure_parser import build_parser
-        recorded = run["parser_options"]
+        from .structure_parser import ABSENT_PROJECT_OPTIONS, build_parser
+        # 옵션이 생기기 전 실행 기록에는 그 키가 없다. 그때의 동작 값으로 채워 입력 실행과 같은 규칙으로 다시 읽는다.
+        recorded = {**ABSENT_PROJECT_OPTIONS, **run["parser_options"]}
         parser = build_parser(config["device"], recorded["formula_recognition_model_name"], config["cpu_threads"],
                               overrides={k: v for k, v in recorded.items() if k not in ("device", "cpu_threads")})
         summary = resplit(input_run, config, context, parser.paddlex_pipeline._pipeline)

```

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
