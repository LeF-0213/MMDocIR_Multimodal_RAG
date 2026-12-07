# 실행 전후 비교 보고서

기준 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_structure_20261122T234501237764Z
비교 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_structure_20261123T004101886702Z

## 요약

| 항목 | 값 |
|---|---|
| after_problems | 0 |
| before_problems | 0 |
| common_pages | 27 |
| different_pdf_pages | 0 |
| model_comparison | incomplete |
| page_count | 27 |
| quality_status | unmeasured |
| unconfirmed_pdf_pages | 0 |

## 실행 설정 변경

| 설정 경로 | 변경 종류 | 전 | 후 |
|---|---|---|---|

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
+  "input_run": "../outputs/parsing_structure_20261122T234501237764Z",
   "output_root": "../outputs",
   "labels": [
     "image",

```

### configs/enrichment.json

changed / verified

```diff
--- before/configs/enrichment.json
+++ after/configs/enrichment.json
@@ -1,6 +1,6 @@
 {
   "schema_version": "project.enrichment.v2",
-  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
+  "input_run": "../outputs/parsing_structure_20261122T234501237764Z",
   "base_runs": ["../outputs/rerecognition_vl_20261121T012133440656Z", "../outputs/table_resplit_structure_20261122T113946714213Z"],
   "output_root": "../outputs",
   "rules": ["region_ocr", "dropped_layout", "table_text_layer", "table_unplaced_ocr", "table_pdf_images",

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
+  "input_run": "../outputs/parsing_structure_20261122T234501237764Z",
   "output_root": "../outputs",
   "region_labels": [
     "image",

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
+  "input_run": "../outputs/parsing_structure_20261122T234501237764Z",
   "output_root": "../outputs",
   "device": "cpu",
   "cpu_threads": 4,

```

### parsing/quality_checks.py

unchanged / unavailable

수집이 보류되거나 실패한 소스
### parsing/structure_parser.py

changed / verified

```diff
--- before/parsing/structure_parser.py
+++ after/parsing/structure_parser.py
@@ -173,14 +173,14 @@
         raise ValueError(f"project_textline_orientation은 {TEXTLINE_ORIENTATION_MODES} 중 하나여야 합니다.")
     if mode == "library_default":
         return
-    # OCRPipeline은 병렬 래퍼이고 실제 모델은 안쪽 _pipeline(_OCRPipeline)에 있다. 경로가 없으면 버전이 바뀐 것이라 멈춘다.
+    # OCRPipeline은 병렬 래퍼이고 실제 모델은 안쪽 _pipeline(_OCRPipeline)에 있다.
+    # 경로·속성이 없으면 버전이 바뀐 것이라, 보정을 조용히 빼지 않고 멈춘다.
     core = getattr(ocr_pipeline, "_pipeline", ocr_pipeline)
-    if not getattr(core, "use_textline_orientation", False):
-        return
-    try:
-        classifier, recognizer = core.textline_orientation_model, core.text_rec_model
-    except AttributeError as exc:
-        raise RuntimeError("OCR 파이프라인의 방향 분류·인식 모델 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc
+    if not all(hasattr(core, name) for name in ("use_textline_orientation", "text_rec_model", "rotate_image")):
+        raise RuntimeError("OCR 파이프라인의 방향 분류·인식 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.")
+    if not core.use_textline_orientation:
+        return
+    classifier, recognizer = core.textline_orientation_model, core.text_rec_model
     if isinstance(classifier, _Delegate):
         return
 
@@ -190,10 +190,14 @@
         flagged = [i for i, r in enumerate(results) if int(np.asarray(r["class_ids"]).ravel()[0]) == ROTATED_180]
         if not flagged:
             return results
-        # 그대로인 줄과 180도 돌린 줄을 한 번에 인식한다. rot90(k=2)는 PaddleX rotate_image(180)와 같은 픽셀 배치다.
-        reads = list(recognizer([images[i] for i in flagged] + [np.rot90(images[i], 2).copy() for i in flagged]))
+        # 돌린 이미지는 라이브러리가 실제로 인식할 이미지와 같아야 하므로 파이프라인의 rotate_image를 쓴다(warpAffine).
+        rotated_images = core.rotate_image([images[i] for i in flagged], [ROTATED_180] * len(flagged))
+        # 한 줄의 두 방향을 [그대로, 돌린 것] 짝으로 이어 넣는다. 인식 모델은 묶음 안 최대 폭까지 오른쪽을 채우므로,
+        # 짝이 같은 묶음에 들어가야 두 점수를 같은 조건으로 비교한다(묶음 크기가 짝수면 짝이 나뉘지 않는다).
+        pairs = [image for i, turned in zip(flagged, rotated_images) for image in (images[i], turned)]
+        reads = list(recognizer(pairs))
         for k, i in enumerate(flagged):
-            upright, rotated = float(reads[k]["rec_score"]), float(reads[len(flagged) + k]["rec_score"])
+            upright, rotated = float(reads[2 * k]["rec_score"]), float(reads[2 * k + 1]["rec_score"])
             keep = rotated > upright
             if not keep:
                 # 결과 객체는 dict 하위 클래스다. 원래 객체를 바꾸지 않고 class_ids만 바꾼 사본을 돌려준다.
@@ -227,13 +231,26 @@
     parser.project_textline_orientation_log = []
     try:
         pipeline = parser.paddlex_pipeline._pipeline
-        ocr_pipelines = [pipeline.general_ocr_pipeline,
-                         getattr(pipeline.table_recognition_pipeline, "general_ocr_pipeline", None)]
+        table = getattr(pipeline.table_recognition_pipeline, "_pipeline", pipeline.table_recognition_pipeline)
+        page_ocr, table_ocr = pipeline.general_ocr_pipeline, table.general_ocr_pipeline
     except AttributeError as exc:
         raise RuntimeError("OCR 하위 파이프라인 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc
-    for ocr_pipeline in ocr_pipelines:
-        if ocr_pipeline is not None:
-            apply_textline_orientation(ocr_pipeline, orientation, parser.project_textline_orientation_log)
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
