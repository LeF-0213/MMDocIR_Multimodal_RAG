# 실행 전후 비교 보고서

기준 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_vl_20261110T233124280038Z
비교 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_vl_20261115T235327333287Z

## 요약

| 항목 | 값 |
|---|---|
| after_problems | 0 |
| before_problems | 0 |
| common_pages | 27 |
| different_pdf_pages | 0 |
| model_comparison | verified |
| page_count | 27 |
| quality_status | unmeasured |
| unconfirmed_pdf_pages | 0 |

## 실행 설정 변경

| 설정 경로 | 변경 종류 | 전 | 후 |
|---|---|---|---|
| parser_options/project_vlm_input_channel_order | added | (키 없음) | rgb |

## 소스 변경

### configs/chunking.json

changed / verified

```diff
--- before/configs/chunking.json
+++ after/configs/chunking.json
@@ -1,9 +1,13 @@
 {
   "schema_version": "project.chunking.v1",
   "input_runs": [
-    "../outputs/parsing_vl_20261027T015138481163Z",
-    "../outputs/parsing_structure_20261028T232222203813Z"
+    "../outputs/parsing_vl_20261110T233124280038Z",
+    "../outputs/parsing_structure_20261111T073737685789Z"
   ],
+  "rerecognition_runs": [
+    "../outputs/rerecognition_vl_20261111T101144801007Z"
+  ],
+  "enrichment_runs": [],
   "selection": "selection.json",
   "output_root": "../outputs",
   "tokenizer": {
@@ -16,7 +20,15 @@
   "max_tokens": 512,
   "overlap_tokens": 0,
   "caption_max_gap_points": 72,
+  "caption_min_horizontal_overlap": 0.5,
+  "title_rules": {
+    "stack_unused_same_level": true,
+    "reanchor": true,
+    "column_overlap_ratio": 0.5,
+    "vertical_margin_points": 2
+  },
   "table_header_rows_without_th": 1,
+  "table_header_rules": ["rowspan", "empty_header", "year_row"],
   "kind_markers": {
     "table": "[Table]",
     "chart": "[Chart]",
@@ -38,6 +50,14 @@
     "long_number_sequence",
     "output_length",
     "merged_content_scope",
-    "table_grid"
+    "table_grid",
+    "table_structure_limit",
+    "long_arithmetic_run",
+    "cjk_in_latin_block",
+    "arithmetic_sequence_rows",
+    "truncated_text_layer_word",
+    "table_number_mismatch",
+    "table_column_mismatch",
+    "visual_text_layer_recall"
   ]
 }

```

### configs/embedding.json

added / verified

```diff
--- before/configs/embedding.json
+++ after/configs/embedding.json
@@ -0,0 +1,34 @@
+{
+  "schema_version": "project.embedding.v1",
+  "selection": "selection.json",
+  "output_root": "../outputs",
+  "channels": ["image", "text"],
+  "text": {
+    "chunking_runs": [
+      "../outputs/chunking_vl_20261111T105933020828Z",
+      "../outputs/chunking_structure_20261111T105933765387Z"
+    ],
+    "model": {
+      "model_id": "qwen/qwen3-embedding-8b",
+      "api_base": "https://openrouter.ai/api/v1",
+      "api_key_env": "OPENROUTER_API_KEY",
+      "batch_size": 32,
+      "timeout_seconds": 60,
+      "max_retries": 3,
+      "retry_backoff_seconds": 5,
+      "query_instruction": "Given a question about a document, retrieve passages from the document that answer the question"
+    }
+  },
+  "image": {
+    "page_image_run": "../outputs/parsing_vl_20261110T233124280038Z",
+    "model": {
+      "repo_id": "Qwen/Qwen3-VL-Embedding-2B",
+      "revision": "9f2f7e710d6d81056aa5c0a4f04764fec6bb7bda",
+      "device": "cpu",
+      "dtype": "float32",
+      "cpu_threads": 4,
+      "document_prompt": "Represent the user's input.",
+      "query_prompt": "Retrieve document page images that answer the user's question."
+    }
+  }
+}

```

### configs/enrichment.json

added / verified

```diff
--- before/configs/enrichment.json
+++ after/configs/enrichment.json
@@ -0,0 +1,19 @@
+{
+  "schema_version": "project.enrichment.v1",
+  "input_run": "../outputs/parsing_structure_20261111T073737685789Z",
+  "output_root": "../outputs",
+  "rules": ["region_ocr", "dropped_layout", "table_unplaced_ocr", "table_pdf_images", "uncovered_text_layer"],
+  "regroup": {
+    "line_overlap_ratio": 0.6,
+    "same_line_gap_ratio": 1.5,
+    "paragraph_gap_ratio": 0.8
+  },
+  "dropped_layout": {
+    "labels": ["image", "chart"],
+    "min_score": 0.5,
+    "match_iou": 0.5
+  },
+  "uncovered_text_layer": {
+    "min_lines": 10
+  }
+}

```

### configs/experiment_recording.json

changed / verified

```diff
--- before/configs/experiment_recording.json
+++ after/configs/experiment_recording.json
@@ -5,7 +5,6 @@
   "source_suffixes": [".py", ".json", ".txt"],
   "git_timeout_seconds": 10,
   "secret_environment_names": [],
-  "environment_packages": ["paddleocr", "paddlex", "paddlepaddle", "paddlepaddle-gpu", "PyMuPDF", "numpy", "psutil"],
   "memory": {
     "interval_seconds": 0.1,
     "include_children": true,

```

### configs/indexing.json

added / verified

```diff
--- before/configs/indexing.json
+++ after/configs/indexing.json
@@ -0,0 +1,12 @@
+{
+  "schema_version": "project.indexing.v1",
+  "embedding_runs": [
+    "../outputs/embedding_image_page_20261114T045842594709Z"
+  ],
+  "output_root": "../outputs",
+  "qdrant": {"path": "../data/qdrant", "url": null, "api_key_env": null},
+  "distance": "COSINE",
+  "hnsw": {"m": 16, "ef_construct": 100, "full_scan_threshold": 10000},
+  "upsert_batch_size": 64,
+  "check": {"top_k": 10, "hnsw_ef": 128}
+}

```

### configs/parsing_run_local_structure.json

added / verified

```diff
--- before/configs/parsing_run_local_structure.json
+++ after/configs/parsing_run_local_structure.json
@@ -0,0 +1,28 @@
+{
+  "schema_version": "project.parsing_run.v1",
+  "selection": "selection.json",
+  "input": {
+    "kind": "local",
+    "pdf_directory": "../data/doc_pdfs",
+    "base_url": null
+  },
+  "output_root": "../outputs",
+  "parser": "structure",
+  "device": "cpu",
+  "cpu_threads": 4,
+  "dpi": 144,
+  "http_timeout_seconds": 30,
+  "formula_model": "PP-FormulaNet_plus-L",
+  "all_pages": false,
+  "recording": {
+    "enabled": true,
+    "config": "experiment_recording.json"
+  },
+  "comparison": {
+    "enabled": true,
+    "baseline": null,
+    "output_directory": null,
+    "gold": null,
+    "evaluation_config": "experiment_evaluation.json"
+  }
+}

```

### configs/parsing_run_local_vl.json

added / verified

```diff
--- before/configs/parsing_run_local_vl.json
+++ after/configs/parsing_run_local_vl.json
@@ -0,0 +1,28 @@
+{
+  "schema_version": "project.parsing_run.v1",
+  "selection": "selection.json",
+  "input": {
+    "kind": "local",
+    "pdf_directory": "../data/doc_pdfs",
+    "base_url": null
+  },
+  "output_root": "../outputs",
+  "parser": "vl",
+  "device": "cpu",
+  "cpu_threads": 4,
+  "dpi": 144,
+  "http_timeout_seconds": 30,
+  "formula_model": null,
+  "all_pages": false,
+  "recording": {
+    "enabled": true,
+    "config": "experiment_recording.json"
+  },
+  "comparison": {
+    "enabled": true,
+    "baseline": null,
+    "output_directory": null,
+    "gold": null,
+    "evaluation_config": "experiment_evaluation.json"
+  }
+}

```

### configs/rerecognition.json

added / verified

```diff
--- before/configs/rerecognition.json
+++ after/configs/rerecognition.json
@@ -0,0 +1,62 @@
+{
+  "schema_version": "project.rerecognition.v2",
+  "input_run": "../outputs/parsing_vl_20261110T233124280038Z",
+  "output_root": "../outputs",
+  "model": {
+    "model_name": "PaddleOCR-VL-1.6-0.9B",
+    "model_dir": "~/.paddlex/official_models/PaddleOCR-VL-1.6",
+    "device": "cpu"
+  },
+  "generation_limit_tokens": 4096,
+  "limit_margin_tokens": 16,
+  "max_new_tokens": 4096,
+  "min_pixels": 112896,
+  "max_pixels": 1003520,
+  "channel_order": "rgb",
+  "targets": ["generation_limit", "truncated_text_layer_word", "cjk_in_latin_block"],
+  "attempts": {
+    "default": [{"prompt": "OCR:", "dpi": 576}],
+    "by_label": {
+      "chart": [{"prompt": "Chart Recognition:", "dpi": 576}, {"prompt": "OCR:", "dpi": 576}],
+      "table": [{"prompt": "Table Recognition:", "dpi": 288}]
+    }
+  },
+  "prompts": {
+    "default": "OCR:",
+    "by_label": {
+      "table": "Table Recognition:",
+      "chart": "Chart Recognition:"
+    }
+  },
+  "expand": {
+    "margin_points": 2
+  },
+  "raster": {
+    "min_ratio": 1.2,
+    "max_render_dpi": 576,
+    "max_effective_ratio": 2.0,
+    "min_coverage": 0.5
+  },
+  "tiles": {
+    "labels": ["image"],
+    "size_points": 120,
+    "overlap_ratio": 0.2,
+    "dpi": 288,
+    "min_ink_ratio": 0.01,
+    "ink_threshold": 200
+  },
+  "unsupported_labels": [
+    "display_formula",
+    "inline_formula",
+    "formula",
+    "seal",
+    "spotting"
+  ],
+  "rejection_rules": [
+    "dominant_token",
+    "repeated_trigrams",
+    "long_number_sequence",
+    "output_length",
+    "long_arithmetic_run"
+  ]
+}

```

### configs/selection_3m_page9.json

removed / verified

```diff
--- before/configs/selection_3m_page9.json
+++ after/configs/selection_3m_page9.json
@@ -1,9 +0,0 @@
-{
-  "page_numbering": "pdf_viewer_1_based",
-  "documents": [
-    {
-      "document_name": "3M_2018_10K",
-      "page_numbers": [9]
-    }
-  ]
-}

```

### configs/table_resplit.json

added / verified

```diff
--- before/configs/table_resplit.json
+++ after/configs/table_resplit.json
@@ -0,0 +1,18 @@
+{
+  "schema_version": "project.table_resplit.v1",
+  "input_run": "../outputs/parsing_structure_20261111T073737685789Z",
+  "output_root": "../outputs",
+  "device": "cpu",
+  "cpu_threads": 4,
+  "max_pieces": 4,
+  "white_threshold": 245,
+  "min_band_pixels": 2,
+  "table_options": {
+    "use_e2e_wired_table_rec_model": false,
+    "use_e2e_wireless_table_rec_model": true,
+    "use_wired_table_cells_trans_to_html": false,
+    "use_wireless_table_cells_trans_to_html": false,
+    "use_table_orientation_classify": true,
+    "use_ocr_results_with_table_cells": true
+  }
+}

```

### experiments/automatic.py

changed / verified

```diff
--- before/experiments/automatic.py
+++ after/experiments/automatic.py
@@ -4,9 +4,12 @@
 파서·선정 범위가 같은 최근 실행을 찾으며 모델이나 정답을 추정하지 않는다.
 종료 후 보고서는 입력 폴더 밖에 만들고, 비교 상태는 현재 실행 안에 따로 남긴다.
 기록·추론 구간을 닫은 뒤 실행하므로 보고서 생성 비용은 파싱 자원 측정에 포함하지 않는다.
+재개할 때는 restore_comparison이 중단 전 run.json에 고정한 계획을 다시 적용한다.
 """
 
-# 표준 라이브러리: datetime은 기록된 UTC 시각 정렬, pathlib는 입력·출력 경계를 확인한다.
+# 표준 라이브러리: argparse는 재개용 인자 사본(Namespace) 생성, datetime은 기록된 UTC 시각 정렬,
+# pathlib는 입력·출력 경계를 확인한다.
+import argparse
 from datetime import datetime, timezone
 from pathlib import Path
 
@@ -19,6 +22,8 @@
 from .compare import LEGACY_RUN_FILE, LEGACY_SUMMARY_FILE, REPORT_JSON, REPORT_MARKDOWN, load_run, run_comparison
 from .evaluate import validate_gold, validate_settings
 from parsing.pdf_source import load_selection
+# 실행 폴더에 저장한 선정 목록의 파일 이름이다. 저장 모듈의 정의를 쓴다.
+from parsing.result_store import SELECTION_FILE
 
 # 프로젝트 루트 기준 기본 설정 경로다. 실행 인자로 교체할 수 있고 실제 경로·해시는 기록한다.
 # 설치된 이 모듈의 위치를 기준으로 잡아 다른 현재 디렉터리에서도 같은 설정을 사용한다.
@@ -29,7 +34,6 @@
 AUTO_COMPARISON_FILE = "auto_comparison.json"
 AUTO_COMPARISON_SCHEMA = "project.parsing_auto_comparison.v1"
 COMPARISON_DIRECTORY_SUFFIX = "_comparison"
-SELECTION_FILE = "selection.json"
 TERMINAL_STATUSES = frozenset({"completed", "completed_with_errors"})
 # 파싱 결과가 남은 페이지 상태의 정의다. failed는 비교할 출력이 없으므로 제외한다.
 USABLE_PAGE_STATUSES = ("ok", "empty", "partial")
@@ -60,12 +64,18 @@
             if (root / name).is_file()}
 
 
+def _base_plan(args, mode):
+    """비교 계획의 공통 필드다. mode는 기준을 정한 방법(explicit·latest_compatible_sibling·restored)이다."""
+    candidate = args.output_dir.resolve()
+    return {"schema_version": AUTO_COMPARISON_SCHEMA, "status": "pending", "candidate": str(candidate),
+            "mode": mode, "baseline": None, "search_root": str(candidate.parent),
+            "all_pages": args.all_pages, "ignored": []}
+
+
 def prepare_comparison(args, selection):
     """파일 생성·모델 로딩 전에 대상·출력·정답을 검증한다. 자동 선택의 근거도 반환한다."""
     candidate = args.output_dir.resolve()
-    plan = {"schema_version": AUTO_COMPARISON_SCHEMA, "status": "pending", "candidate": str(candidate),
-            "mode": "explicit" if args.compare_baseline else "latest_compatible_sibling",
-            "baseline": None, "search_root": str(candidate.parent), "all_pages": args.all_pages, "ignored": []}
+    plan = _base_plan(args, "explicit" if args.compare_baseline else "latest_compatible_sibling")
     if args.no_auto_compare:
         return {**plan, "status": "disabled", "reason": "--no-auto-compare 지정"}
     if args.comparison_gold:
@@ -124,6 +134,39 @@
             "output_dir": str(output)}
 
 
+def restore_comparison(original, args, selection):
+    """중단 전 run.json에 고정한 비교 계획을 재개 세그먼트에 다시 적용한다. 파일은 읽기만 한다.
+
+    입력 original은 처음 실행이 추론 전에 저장한 계획(run.json의 automatic_comparison)이다.
+    시작할 때 기준을 고정한다는 원칙을 재개에도 지킨다. 자동 선택으로 골랐던 기준도 다시 찾지 않는다.
+    중단 사이에 더 최근 실행이 생겨도 그 실행으로 바뀌지 않게 하려는 것이다.
+    고정한 기준이 사라졌거나 메타데이터 해시가 달라졌으면 다른 내용과 비교하게 되므로 비교를 생략한다.
+    이때 파싱 재개는 막지 않는다. 정답·보고서 폴더는 재개 CLI에서 지정한 값이 있으면 그 값을 쓴다.
+    """
+    restored = {"source": "run.json", "original_mode": original.get("mode"),
+                "original_status": original.get("status")}
+    plan = {**_base_plan(args, "restored"), "restored": restored}
+    if original.get("status") == "disabled":
+        return {**plan, "status": "disabled", "reason": "중단 전 실행에서 자동 비교를 껐음"}
+    if original.get("status") != "pending" or not original.get("baseline"):
+        # 시작할 때 기준이 없어 생략했던 계획이다. 지금 다시 찾으면 고정 원칙이 깨지므로 생략을 잇는다.
+        return {**plan, "status": "skipped",
+                "reason": f"중단 전 시작 시 비교 기준 없음: {original.get('reason')}"}
+    baseline = Path(original["baseline"])
+    if not baseline.is_dir() or _evidence(baseline) != original.get("baseline_evidence"):
+        return {**plan, "status": "skipped", "baseline": str(baseline),
+                "reason": "중단 전 고정한 기준 실행이 없거나 메타데이터가 바뀌었습니다."}
+    # 원래 인자를 바꾸지 않도록 사본에 고정 기준을 넣고, 검증은 새 실행과 같은 prepare_comparison에 맡긴다.
+    options = argparse.Namespace(**vars(args))
+    options.compare_baseline, options.no_auto_compare = baseline, False
+    if options.comparison_gold is None and original.get("gold"):
+        options.comparison_gold = Path(original["gold"])
+        options.comparison_evaluation_config = Path(original["evaluation_config"])
+    if options.comparison_output_dir is None and original.get("output_dir"):
+        options.comparison_output_dir = Path(original["output_dir"])
+    return {**prepare_comparison(options, selection), "mode": "restored", "restored": restored}
+
+
 def finish_comparison(plan, root, *, interrupted=False, secrets=()):
     """파싱 결과를 보존한 채 비교 성공·생략·실패를 기록한다. 비교 실패는 호출부에 알린다."""
     result = dict(plan)

```

### experiments/compare.py

changed / verified

```diff
--- before/experiments/compare.py
+++ after/experiments/compare.py
@@ -6,10 +6,9 @@
 """
 
 # 표준 라이브러리: argparse는 입력 경로, Counter는 상태 집계, difflib는 실제 소스 diff,
-# hashlib는 기존 문서명 ID 매핑, json은 콘솔 요약, re는 페이지 파일 형식을 확인한다.
+# json은 콘솔 요약, re는 보고서 코드 블록의 백틱 표식 길이를 확인한다.
 import argparse
 from difflib import unified_diff
-import hashlib
 import json
 import re
 # pathlib는 경로, datetime은 비교 시각을 기록한다.
@@ -24,13 +23,13 @@
 from .evaluate import evaluate_pair, validate_settings
 # 기존 규칙 검사는 의미 정확도 평가와 별도로 재사용한다. 이 모듈도 모델 의존성이 없다.
 from parsing.quality_checks import LIMITS, RULE_VERSION, inspect_page
-
-# 파일명·정규식은 기존 parsing.v1 저장 형식의 정의이며 실행 경로 기본값이 아니다.
+# 실행 폴더의 문서 ID·폴더·파일 이름 규칙은 저장 모듈의 정의를 그대로 써서 어긋남을 막는다.
+from parsing.result_store import (DOCUMENT_DIRECTORY, PAGE_JSON_PATTERN, PAGE_NUMBERING, SOURCE_PDF_FILE,
+                                  document_id)
+
+# 파일명은 기존 parsing.v1 저장 형식의 정의이며 실행 경로 기본값이 아니다.
 LEGACY_RUN_FILE = "run.json"
 LEGACY_SUMMARY_FILE = "summary.json"
-LEGACY_DOCUMENT_DIRECTORY = "documents"
-LEGACY_SOURCE_FILE = "source.pdf"
-PAGE_FILENAME = re.compile(r"page_(\d+)\.json$")
 REPORT_JSON = "comparison.json"
 REPORT_MARKDOWN = "comparison.md"
 # 결과에 영향을 주도록 요청한 실행 조건이다. 시각·경로·비교 계획 같은 운영 정보와 구분해 보여준다.
@@ -98,22 +97,22 @@
     if selection is not None:
         if not isinstance(selection, dict) or not isinstance(selection.get("documents"), list) or not selection["documents"]:
             raise ValueError("선정 목록에 문서 목록이 필요합니다.")
-        if selection.get("page_numbering") != "pdf_viewer_1_based":
+        if selection.get("page_numbering") != PAGE_NUMBERING:
             raise ValueError("선정 목록의 페이지 기준을 확인해야 합니다.")
         for item in selection["documents"]:
             if not isinstance(item.get("document_name"), str) or not item["document_name"]:
                 raise ValueError("선정 목록에는 비어 있지 않은 문서명이 필요합니다.")
             if not isinstance(item.get("page_numbers"), list) or not item["page_numbers"]:
                 raise ValueError("선정 목록에는 페이지 순번 목록이 필요합니다.")
-            doc_id = hashlib.sha256(item["document_name"].encode("utf-8")).hexdigest()
+            doc_id = document_id(item["document_name"])
             for number in item["page_numbers"]:
                 if type(number) is not int or number < 1 or (doc_id, number) in expected:
                     raise ValueError("선정 목록 페이지 순번·중복 오류")
                 expected.add((doc_id, number))
-    document_root = root / LEGACY_DOCUMENT_DIRECTORY
+    document_root = root / DOCUMENT_DIRECTORY
     files = sorted(document_root.glob("*/page_*.json")) if document_root.exists() else []
     for path in files:
-        match = PAGE_FILENAME.fullmatch(path.name)
+        match = PAGE_JSON_PATTERN.fullmatch(path.name)
         if not match:
             continue
         key = (path.parent.name, int(match.group(1)))
@@ -126,7 +125,7 @@
                 raise ValueError("페이지 결과는 JSON 객체여야 합니다.")
             if key[1] < 1 or (record.get("document_id"), record.get("page_number")) != key:
                 raise ValueError("페이지 파일 경로와 내부 ID 불일치")
-            if record.get("page_numbering") != "pdf_viewer_1_based":
+            if record.get("page_numbering") != PAGE_NUMBERING:
                 raise ValueError("페이지 번호 기준 불일치")
             blocks = record.get("parsing", {}).get("blocks", [])
             if not isinstance(blocks, list) or any(not isinstance(b, dict) or not isinstance(b.get("content"), str) for b in blocks):
@@ -138,7 +137,7 @@
             record["_page_execution"] = ({"path": supplemental.relative_to(root).as_posix(),
                 "sha256": file_hash(inside(root, supplemental.relative_to(root))),
                 "record": read_json(inside(root, supplemental.relative_to(root)))} if supplemental.is_file() else None)
-            source = path.parent / LEGACY_SOURCE_FILE
+            source = path.parent / SOURCE_PDF_FILE
             if key[0] not in source_hashes:
                 source_hashes[key[0]] = file_hash(inside(root, source.relative_to(root))) if source.is_file() else None
                 if source_hashes[key[0]] is None:

```

### experiments/parsing_stage.py

changed / verified

```diff
--- before/experiments/parsing_stage.py
+++ after/experiments/parsing_stage.py
@@ -16,7 +16,9 @@
 from common.files import digest
 from common.redaction import clean, known_secrets
 from parsing.pdf_source import load_selection
-from parsing.run import add_parsing_arguments, run_parsing, validate_parsing_arguments, validate_source
+# ENVIRONMENT_PACKAGES는 run.json과 실험 기록이 함께 쓰는 버전 기록 대상 패키지 목록이다.
+from parsing.run import (ENVIRONMENT_PACKAGES, add_parsing_arguments, run_parsing, validate_parsing_arguments,
+                         validate_source)
 
 # automatic은 기준 실행 선택과 종료 후 비교를 맡는다. 기본 설정 경로도 이 모듈이 소유한다.
 from . import automatic
@@ -79,7 +81,7 @@
         """run.json을 저장한 뒤 parsing.run이 호출한다. 시작 기록에 같은 실행 조건을 남긴다."""
         nonlocal recorder
         from .record import ExperimentRecorder
-        recorder = ExperimentRecorder(root, recording, metadata)
+        recorder = ExperimentRecorder(root, recording, metadata, environment_packages=ENVIRONMENT_PACKAGES)
         return recorder
 
     try:

```

### experiments/record.py

changed / verified

```diff
--- before/experiments/record.py
+++ after/experiments/record.py
@@ -71,12 +71,12 @@
     config = read_json(path)
     required = {"schema_version", "project_root", "source_paths", "source_suffixes",
                 "git_timeout_seconds", "memory", "experiment", "model_bindings",
-                "secret_environment_names", "environment_packages", "pipeline_options", "predict_options"}
+                "secret_environment_names", "pipeline_options", "predict_options"}
     if not isinstance(config, dict) or set(config) != required:
         raise ValueError(f"기록 설정의 필수 필드를 확인하세요: {sorted(required)}")
     if config["schema_version"] != RECORD_SCHEMA:
         raise ValueError("지원하지 않는 기록 설정 스키마입니다.")
-    for key in ("source_paths", "source_suffixes", "model_bindings", "secret_environment_names", "environment_packages"):
+    for key in ("source_paths", "source_suffixes", "model_bindings", "secret_environment_names"):
         if not isinstance(config[key], list):
             raise ValueError(f"{key}는 목록이어야 합니다.")
     for key in ("pipeline_options", "predict_options", "experiment", "memory"):
@@ -95,7 +95,7 @@
         raise ValueError("Git 조회 제한 시간은 유한한 양수 초여야 합니다.")
     if (not config["source_paths"] or not config["source_suffixes"]
             or any(not isinstance(x, str) or not x for x in config["source_paths"] + config["source_suffixes"]
-                   + config["secret_environment_names"] + config["environment_packages"])):
+                   + config["secret_environment_names"])):
         raise ValueError("소스 목록·확장자·환경 변수 이름을 확인하세요.")
     root = (path.parent / config["project_root"]).resolve()
     if not root.is_dir():
@@ -222,8 +222,11 @@
     """단계 공통 기록 API다. 후속 청킹·검색은 stage 이름과 결과물 종류만 달리 연결한다."""
 
     def __init__(self, root, config, requested, stage="parsing", *, record_dir=None, run_id=None,
-                 expected_models=None):
+                 expected_models=None, environment_packages=()):
         """record_dir·run_id·expected_models는 재개 세그먼트에서만 지정한다.
+
+        environment_packages: 버전을 기록할 패키지 이름. 무엇을 기록할지는 단계가 정하므로 호출부가 넘긴다.
+            파싱은 parsing.run.ENVIRONMENT_PACKAGES를 넘겨 run.json과 같은 목록을 쓴다. 비우면 OS·Python만 남긴다.
 
         record_dir: 시작 manifest·자원 기록·소스 복사본을 둘 폴더. 기본은 실행 폴더다.
         run_id: 중단 전 실행의 ID. 종료 기록이 같은 실행으로 연결되도록 이어받는다.
@@ -234,6 +237,7 @@
         if not self.record_dir.is_relative_to(self.root):
             raise ValueError("세그먼트 기록 폴더는 실행 폴더 안에 있어야 합니다.")
         self.config = config
+        self.environment_packages = tuple(environment_packages)
         self.project = Path(config["project_root"]).resolve()
         self.secrets = known_secrets(config["secret_environment_names"])
         self.started = perf_counter()
@@ -264,7 +268,7 @@
     def _environment(self):
         """지정한 패키지 버전과 OS·Python 정보를 읽는다. 모델이나 인증 환경은 import하지 않는다."""
         packages = {}
-        for name in self.config["environment_packages"]:
+        for name in self.environment_packages:
             try:
                 packages[name] = version(name)
             except PackageNotFoundError:

```

### experiments/resume_stage.py

changed / verified

```diff
--- before/experiments/resume_stage.py
+++ after/experiments/resume_stage.py
@@ -7,6 +7,7 @@
 출력: 같은 실행 폴더의 resume/segment_<번호>/ 기록, summary.json, experiment_finished.json,
       선택적 비교 보고서(<실행명>_comparison/).
 
+비교 기준은 재개 CLI에서 지정하지 않으면 중단 전 run.json에 고정한 계획(기준 폴더·정답·보고서 폴더)을 잇는다.
 기록 설정은 현재 configs 파일이 아니라 중단 전 experiment.json에 남은 설정을 그대로 쓴다.
 설정이 바뀌어 pipeline·predict 옵션이 달라지는 것을 막기 위해서다. 중단 전 실행이 기록을 껐다면
 재개도 기록 없이 진행한다. --check는 호환성·재사용 예정만 출력하고 파일을 만들지 않는다.
@@ -26,7 +27,8 @@
 # 원본 위치 검사를 맡는다. 의존 방향은 experiments → parsing이며 parsing은 이 모듈을 모른다.
 from parsing.resume import (FIRST_SEGMENT, RESUME_DIRECTORY, SEGMENT_PREFIX, ResumeError, ResumeSession,
                             check_compatibility, plan_resume, restore_arguments)
-from parsing.run import run_parsing, validate_source
+# ENVIRONMENT_PACKAGES는 run.json과 실험 기록이 함께 쓰는 버전 기록 대상 패키지 목록이다.
+from parsing.run import ENVIRONMENT_PACKAGES, run_parsing, validate_source
 
 # 내부 실험 모듈: automatic은 비교 기준 고정과 종료 후 보고서, schema는 기록 파일 이름,
 # record는 세그먼트 기록기를 제공한다(psutil 로딩을 늦추려고 실행 시점에 가져온다).
@@ -43,7 +45,8 @@
     source.add_argument("--base-url", help="원본 PDF HTTP(S) 폴더 URL. 생략하면 기록된 위치")
     cli.add_argument("--check", action="store_true", help="호환성·재사용 예정만 출력. 파일·모델 로딩 없음")
     comparison = cli.add_mutually_exclusive_group()
-    comparison.add_argument("--compare-baseline", type=Path, help="자동 선택 대신 비교할 기준 실행 폴더")
+    comparison.add_argument("--compare-baseline", type=Path,
+                            help="비교할 기준 실행 폴더. 생략하면 중단 전 실행이 고정한 기준")
     comparison.add_argument("--no-auto-compare", action="store_true", help="종료 후 자동 비교 끄기")
     cli.add_argument("--comparison-output-dir", type=Path, help="자동 보고서용 새 폴더")
     cli.add_argument("--comparison-gold", type=Path, help="자동 비교에 사용할 확인된 파싱 정답 JSON")
@@ -53,6 +56,20 @@
     if args.no_auto_compare and (args.comparison_gold or args.comparison_output_dir):
         cli.error("--no-auto-compare와 자동 비교의 정답·출력 옵션을 함께 사용할 수 없습니다.")
     return args
+
+
+def comparison_plan(options: argparse.Namespace, args: argparse.Namespace, metadata: dict,
+                    selection: dict) -> dict:
+    """재개 세그먼트의 비교 계획을 정한다. 파일·모델을 만들지 않고 읽기만 한다.
+
+    재개 CLI에서 --compare-baseline이나 --no-auto-compare를 지정하면 그 선택을 따른다.
+    지정하지 않으면 중단 전 run.json에 고정한 계획을 다시 쓴다. 처음 실행에 지정한 기준이
+    재개 때 사라져 자동 선택으로 바뀌는 것을 막기 위해서다. 계획이 없는 과거 실행은 자동 선택이다.
+    """
+    original = metadata.get("automatic_comparison")
+    if options.compare_baseline or options.no_auto_compare or not isinstance(original, dict):
+        return automatic.prepare_comparison(args, selection)
+    return automatic.restore_comparison(original, args, selection)
 
 
 def previous_models(root: Path) -> dict | None:
@@ -93,15 +110,14 @@
         predict = recording["predict_options"] if recording else None
         compatibility = check_compatibility(args, metadata, pipeline_overrides=pipeline, predict_overrides=predict)
 
+        plan = comparison_plan(options, args, metadata, selection)
         if options.check:
-            plan = automatic.prepare_comparison(args, selection)
             print(json.dumps(clean({"status": "resumable", "run_dir": str(root), "compatibility": compatibility,
                                     "recording": "previous_config" if recording else "disabled",
                                     "documents": plan_resume(args, selection, root),
                                     "automatic_comparison": plan}, secrets), ensure_ascii=False, indent=2))
             return 0
 
-        comparison_plan = automatic.prepare_comparison(args, selection)
         expected = previous_models(root) if recording else None
         session = ResumeSession(root, metadata, compatibility)
         # 이전 시도의 종료 기록·자동 비교 상태 파일은 실험 기록 쪽 파일이라 여기서 이름을 넘긴다.
@@ -113,7 +129,8 @@
             nonlocal recorder
             from .record import ExperimentRecorder
             recorder = ExperimentRecorder(run_root, recording, requested, record_dir=session.directory,
-                                          run_id=manifest["run_id"], expected_models=expected)
+                                          run_id=manifest["run_id"], expected_models=expected,
+                                          environment_packages=ENVIRONMENT_PACKAGES)
             return recorder
     except (OSError, ValueError, TypeError, KeyError) as exc:
         print(f"재개 실패: {clean(str(exc))}", flush=True)
@@ -131,7 +148,7 @@
     summary, interrupted = outcome["summary"], outcome["interrupted"]
     if recorder:
         recorder.finish("interrupted" if interrupted else summary["status"], summary["fatal_error"])
-    comparison_result = automatic.finish_comparison(comparison_plan, outcome["root"],
+    comparison_result = automatic.finish_comparison(plan, outcome["root"],
                                                     interrupted=interrupted is not None, secrets=secrets)
     if interrupted:
         raise interrupted

```

### parsing/enrich.py

added / verified

```diff
--- before/parsing/enrich.py
+++ after/parsing/enrich.py
@@ -0,0 +1,344 @@
+"""끝난 파싱 실행의 저장된 원시 결과로 파생 블록·대체 내용을 계산하는 후처리 단계다. 모델을 다시 돌리지 않는다.
+
+전체 위치: PDF → 파싱(outputs/parsing_*) → 파생 보정〔현재〕(outputs/enrichment_*) → 청킹
+입력: configs/enrichment.json(입력 실행·규칙별 설정), 입력 실행의 selection.json·페이지 JSON(parsing.raw·native·images).
+출력: 새 폴더 outputs/enrichment_<파서>_<UTC 시각>/
+  run.json      설정 내용·해시, 입력 실행 run.json 해시, 코드 해시
+  blocks.jsonl  한 줄에 처리 하나. kind가 replace(블록 내용 대체), add(파생 블록 추가), annotate(참조 정보 추가)다.
+  summary.json  규칙별 처리 수와 경과 시간
+
+규칙(원인과 근거는 docs/parsing/log/2026-11-13_structure.md, 2026-11-13_vl.md)
+- region_ocr(P-08·P-16, Structure): image·chart 블록 안의 원시 OCR 줄을 가로 간격 제한을 둔 규칙으로 다시 묶어 내용을 대체한다.
+  라이브러리는 같은 높이의 줄을 가로 간격과 관계없이 한 줄로 이어 붙여 그림 속 다른 상자의 글이 섞였다(P-08).
+  chart 블록은 차트→표 모델이 검증 없이 만든 표 대신 실제로 보이는 글자(OCR 줄)를 쓴다(P-16).
+- dropped_layout(P-03, Structure): 레이아웃 검출은 했지만 겹침 제거 규칙이 지운 image·chart 상자 안의, 어느 블록에도 없는
+  OCR 줄로 파생 블록을 만든다.
+- table_unplaced_ocr(P-02·P-14, Structure): 표 영역 OCR 줄 중 표 HTML에 없는 글자를 표 바로 뒤 파생 블록으로 보존한다.
+  표 구조는 고치지 못하지만 글자는 잃지 않는다.
+- table_pdf_images(P-09, Structure·VL): 표 영역 안에 놓인 PDF 래스터 이미지(아이콘 등)의 참조를 표에 붙인다.
+- uncovered_text_layer(P-03, 두 파서): 어느 블록에도 들지 않은 텍스트층 줄이 설정 수 이상인 페이지에서 그 줄을 묶어
+  파생 블록으로 만든다. 텍스트층은 원문 글자이며, 파생 블록에는 출처를 표시한다.
+원래 페이지 JSON은 읽기만 한다. 파생 값은 모두 id_origin=project_generated와 content_origin으로 출처를 남긴다.
+"""
+
+# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, json은 JSONL, re는 글자 정규화, Path는 경로,
+# perf_counter는 경과 시간이다.
+import argparse
+from datetime import datetime, timezone
+import json
+from pathlib import Path
+import re
+from time import perf_counter
+
+# 내부 모듈: common은 엄격한 JSON·배타적 저장·해시, pdf_source는 선정 목록 검증, result_store는 실행 폴더의 파일 규칙,
+# text_layer는 텍스트층 단어·줄과 사각형 계산을 맡는다.
+import common
+from common.files import digest, file_hash, read_json, write_json
+from .pdf_source import load_selection
+from .result_store import SELECTION_FILE, document_id, document_path, page_stem
+from . import text_layer
+
+DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "enrichment.json"
+CONFIG_SCHEMA = "project.enrichment.v1"
+CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "rules", "regroup", "dropped_layout",
+                           "uncovered_text_layer"})
+RULES = ("region_ocr", "dropped_layout", "table_unplaced_ocr", "table_pdf_images", "uncovered_text_layer")
+REGROUP_FIELDS = frozenset({"line_overlap_ratio", "same_line_gap_ratio", "paragraph_gap_ratio"})
+DROPPED_FIELDS = frozenset({"labels", "min_score", "match_iou"})
+UNCOVERED_FIELDS = frozenset({"min_lines"})
+# 원시 OCR 줄을 쓰는 규칙은 PP-StructureV3 결과에만 있다. VL은 생성 글자만 남아 OCR 줄이 없다.
+STRUCTURE_SOURCE = "pp_structure_v3"
+OCR_RULES = frozenset({"region_ocr", "dropped_layout", "table_unplaced_ocr"})
+RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
+RUN_FILE, BLOCKS_FILE, SUMMARY_FILE = "run.json", "blocks.jsonl", "summary.json"
+
+
+def load_config(path: Path) -> tuple[dict, dict]:
+    path = Path(path).resolve()
+    config = read_json(path)
+    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
+        raise ValueError(f"파생 보정 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
+    if not isinstance(config["rules"], list) or not set(config["rules"]) <= set(RULES):
+        raise ValueError(f"rules는 {RULES} 중에서 고른 목록이어야 합니다.")
+    for key, fields in (("regroup", REGROUP_FIELDS), ("dropped_layout", DROPPED_FIELDS),
+                        ("uncovered_text_layer", UNCOVERED_FIELDS)):
+        if not isinstance(config[key], dict) or set(config[key]) != fields:
+            raise ValueError(f"{key} 필드를 확인하세요: {sorted(fields)}")
+    base = path.parent
+    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
+    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}
+
+
+def to_pdf(box: list, matrix: list) -> list:
+    """이미지 픽셀 사각형을 페이지의 pixel_to_pdf 행렬로 PDF point 사각형으로 바꾼다(네 꼭짓점의 외접 사각형)."""
+    a, b, c, d, e, f = matrix
+    points = [(a * x + c * y + e, b * x + d * y + f) for x, y in ((box[0], box[1]), (box[2], box[1]),
+                                                                  (box[2], box[3]), (box[0], box[3]))]
+    return [min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)]
+
+
+def iou(a, b) -> float:
+    inter = text_layer.intersection(a, b)
+    union = text_layer.area(a) + text_layer.area(b) - inter
+    return inter / union if union else 0.0
+
+
+def ocr_lines(raw: dict) -> list[dict]:
+    """원시 결과의 페이지 OCR 줄이다. 좌표는 렌더링 이미지 픽셀. 반환: [{"text", "box"}]."""
+    ocr = raw.get("overall_ocr_res") or {}
+    return [{"text": text, "box": list(map(float, box))}
+            for text, box in zip(ocr.get("rec_texts", []), ocr.get("rec_boxes", [])) if text.strip()]
+
+
+def regroup(lines: list[dict], settings: dict) -> list[dict]:
+    """OCR 줄을 같은 줄 → 문단 순서로 다시 묶는다. 반환: [{"text", "box"}] 위→아래, 왼쪽→오른쪽 순서.
+
+    같은 줄: 세로 겹침이 낮은 쪽 높이의 line_overlap_ratio 이상이고 가로 간격이 줄 높이의 same_line_gap_ratio배 이하.
+    라이브러리 규칙(layout_objects.py group_boxes_into_lines)에서 가로 간격 조건만 더한 것이다.
+    문단: 세로 간격이 줄 높이의 paragraph_gap_ratio배 이하이고 가로 투영이 겹치는 줄을 잇는다.
+    """
+    def height(box):
+        return max(box[3] - box[1], 1.0)
+
+    rows: list[dict] = []
+    for line in sorted(lines, key=lambda item: (item["box"][1], item["box"][0])):
+        box = line["box"]
+        target = None
+        for row in rows:
+            rb = row["box"]
+            overlap = min(rb[3], box[3]) - max(rb[1], box[1])
+            gap = max(box[0] - rb[2], rb[0] - box[2])
+            if (overlap >= settings["line_overlap_ratio"] * min(height(rb), height(box))
+                    and gap <= settings["same_line_gap_ratio"] * min(height(rb), height(box))):
+                target = row
+                break
+        if target is None:
+            rows.append({"parts": [line], "box": list(box)})
+        else:
+            target["parts"].append(line)
+            target["box"] = [min(target["box"][0], box[0]), min(target["box"][1], box[1]),
+                             max(target["box"][2], box[2]), max(target["box"][3], box[3])]
+    for row in rows:
+        row["text"] = " ".join(p["text"].strip() for p in sorted(row["parts"], key=lambda p: p["box"][0]))
+
+    groups: list[dict] = []
+    for row in sorted(rows, key=lambda r: (r["box"][1], r["box"][0])):
+        box = row["box"]
+        target = None
+        for group in groups:
+            gb = group["box"]
+            vertical = box[1] - group["last"][3]
+            horizontal = min(gb[2], box[2]) - max(gb[0], box[0])
+            if 0 <= vertical + height(box) and vertical <= settings["paragraph_gap_ratio"] * height(box) and horizontal > 0:
+                target = group
+                break
+        if target is None:
+            groups.append({"rows": [row], "box": list(box), "last": box})
+        else:
+            target["rows"].append(row)
+            target["last"] = box
+            target["box"] = [min(target["box"][0], box[0]), min(target["box"][1], box[1]),
+                             max(target["box"][2], box[2]), max(target["box"][3], box[3])]
+    return [{"text": " ".join(r["text"] for r in g["rows"]), "box": g["box"]}
+            for g in sorted(groups, key=lambda g: (g["box"][1], g["box"][0]))]
+
+
+def placed(text: str, table_tokens: list[str]) -> bool:
+    """OCR 줄의 단어들이 표 HTML 단어 흐름 안에 순서대로 붙어 나오는지 본다.
+
+    단어 단위로 비교해 Age가 Manager 안에서 찾히는 식의 부분 문자열 일치를 막는다. 칸 경계를 넘어 이어진 줄도
+    단어 흐름에서는 붙어 있으므로 찾는다.
+    """
+    words = text_layer.word_tokens(text)
+    if not words:
+        return True
+    size = len(words)
+    return any(table_tokens[i:i + size] == words for i in range(len(table_tokens) - size + 1))
+
+
+def insert_position(blocks: list[dict], box_pdf: list) -> dict:
+    """파생 블록을 넣을 위치다. 같은 열(가로 겹침)에서 위쪽이 파생 블록보다 아래인 첫 블록 앞, 없으면 페이지 끝이다."""
+    for block in blocks:
+        other = block.get("bbox_pdf_points")
+        if not other:
+            continue
+        overlap = min(other[2], box_pdf[2]) - max(other[0], box_pdf[0])
+        if overlap > 0 and other[1] >= box_pdf[1]:
+            return {"before_element_id": block["element_id"]}
+    return {"before_element_id": None}
+
+
+def page_rows(record: dict, page_json: str, page_hash: str, config: dict) -> list[dict]:
+    """페이지 하나의 처리 목록이다. 모든 행에 페이지 JSON 경로·해시를 붙여 청킹이 같은 입력인지 확인하게 한다."""
+    parsing = record.get("parsing") or {}
+    blocks = parsing.get("blocks") or []
+    raw = (parsing.get("raw") or {}).get("res") or {}
+    matrix = record["render"]["pixel_to_pdf_matrix"]
+    rules = set(config["rules"])
+    structure = parsing.get("source") == STRUCTURE_SOURCE
+    common_fields = {"page_id": record["page_id"], "page_json": page_json, "page_json_sha256": page_hash,
+                     "id_origin": "project_generated"}
+    rows = []
+    added = 0
+
+    def derived_id(rule):
+        nonlocal added
+        added += 1
+        return f"{record['page_id']}:{parsing.get('source')}:derived:{rule}:{added - 1}"
+
+    lines = ocr_lines(raw) if structure else []
+    block_boxes = [b["bbox_image_pixels"] for b in blocks if b.get("bbox_image_pixels")]
+
+    if structure and "region_ocr" in rules:
+        for block in blocks:
+            if block["label"] not in ("image", "chart") or not block.get("bbox_image_pixels"):
+                continue
+            inside = [l for l in lines if text_layer.center_inside(l["box"], block["bbox_image_pixels"])]
+            if not inside:
+                continue
+            groups = regroup(inside, config["regroup"])
+            content = "\n".join(g["text"] for g in groups)
+            origin = "region_ocr_regrouped"
+            rows.append({**common_fields, "kind": "replace", "rule": "region_ocr", "element_id": block["element_id"],
+                         "label": block["label"], "content": content, "content_sha256": digest(content.encode("utf-8")),
+                         "content_origin": origin, "original_content_sha256": digest(block["content"].encode("utf-8")),
+                         "evidence": {"ocr_lines": len(inside), "groups": len(groups),
+                                      # chart의 원래 내용은 차트→표 모델이 만든 표다. 지우지 않고 출처만 남긴다.
+                                      "replaced_origin": "chart_to_table_model_generated" if block["label"] == "chart"
+                                      else "library_line_grouping"}})
+
+    if structure and "dropped_layout" in rules:
+        settings = config["dropped_layout"]
+        kept = [b["bbox_image_pixels"] for b in blocks if b.get("bbox_image_pixels")]
+        for box in (raw.get("layout_det_res") or {}).get("boxes", []):
+            if box["label"] not in settings["labels"] or box["score"] < settings["min_score"]:
+                continue
+            coordinate = list(map(float, box["coordinate"]))
+            if any(iou(coordinate, k) >= settings["match_iou"] for k in kept):
+                continue
+            orphan = [l for l in lines if text_layer.center_inside(l["box"], coordinate)
+                      and not any(text_layer.center_inside(l["box"], k) for k in kept)]
+            if not orphan:
+                continue
+            groups = regroup(orphan, config["regroup"])
+            box_pdf = to_pdf(coordinate, matrix)
+            rows.append({**common_fields, "kind": "add", "rule": "dropped_layout", **insert_position(blocks, box_pdf),
+                         "block": {"element_id": derived_id("dropped_layout"), "label": box["label"],
+                                   "content": "\n".join(g["text"] for g in groups), "bbox_image_pixels": coordinate,
+                                   "bbox_pdf_points": box_pdf, "content_origin": "dropped_layout_region_ocr"},
+                         "evidence": {"layout_score": box["score"], "ocr_lines": len(orphan)}})
+            block_boxes.append(coordinate)
+
+    if structure and "table_unplaced_ocr" in rules:
+        tables = [b for b in blocks if b["label"] == "table"]
+        for result in raw.get("table_res_list", []):
+            block = next((b for b in tables if b["content"] == result.get("pred_html")), None)
+            prediction = result.get("table_ocr_pred") or {}
+            if block is None:
+                continue
+            table_tokens = text_layer.word_tokens(re.sub(r"<[^>]*>", " ", block["content"]))
+            missing = [{"text": t, "box": list(map(float, b))}
+                       for t, b in zip(prediction.get("rec_texts", []), prediction.get("rec_boxes", []))
+                       if t.strip() and not placed(t, table_tokens)]
+            if not missing:
+                continue
+            rows.append({**common_fields, "kind": "add", "rule": "table_unplaced_ocr",
+                         "after_element_id": block["element_id"],
+                         "block": {"element_id": derived_id("table_unplaced_ocr"), "label": "text",
+                                   "content": "\n".join(m["text"] for m in sorted(missing, key=lambda m: (m["box"][1], m["box"][0]))),
+                                   "bbox_image_pixels": block.get("bbox_image_pixels"),
+                                   "bbox_pdf_points": block.get("bbox_pdf_points"),
+                                   "content_origin": "table_unplaced_ocr", "table_element_id": block["element_id"]},
+                         "evidence": {"table_ocr_items": len(prediction.get("rec_texts", [])), "unplaced": len(missing)}})
+
+    if "table_pdf_images" in rules:
+        items = (record.get("images") or {}).get("items") or []
+        for block in blocks:
+            if block["label"] != "table" or not block.get("bbox_pdf_points"):
+                continue
+            inside = [{"xref": item.get("xref"), "bbox": item["bbox"], "width": item.get("width"), "height": item.get("height")}
+                      for item in items if text_layer.center_inside(item["bbox"], block["bbox_pdf_points"])]
+            if inside:
+                rows.append({**common_fields, "kind": "annotate", "rule": "table_pdf_images",
+                             "element_id": block["element_id"], "label": "table", "pdf_images": inside})
+
+    if "uncovered_text_layer" in rules and text_layer.has_text_layer(record):
+        regions = [b["bbox_pdf_points"] for b in blocks if b.get("bbox_pdf_points")]
+        regions += [r["block"]["bbox_pdf_points"] for r in rows if r["kind"] == "add" and r["rule"] == "dropped_layout"]
+        uncovered = [line for line in text_layer.text_lines(record)
+                     if not any(text_layer.center_inside(line["bbox"], region) for region in regions)]
+        if len(uncovered) >= config["uncovered_text_layer"]["min_lines"]:
+            # 텍스트층 줄은 PDF point라 같은 묶기 규칙을 쓰려고 box 키로 넘긴다. 글자 높이 기준이라 단위와 무관하다.
+            groups = regroup([{"text": l["text"], "box": l["bbox"]} for l in uncovered], config["regroup"])
+            for group in groups:
+                rows.append({**common_fields, "kind": "add", "rule": "uncovered_text_layer",
+                             **insert_position(blocks, group["box"]),
+                             "block": {"element_id": derived_id("uncovered_text_layer"), "label": "text",
+                                       "content": group["text"], "bbox_image_pixels": None,
+                                       "bbox_pdf_points": group["box"], "content_origin": "pdf_text_layer_uncovered"},
+                             "evidence": {"page_uncovered_lines": len(uncovered)}})
+    return rows
+
+
+def code_hashes() -> dict:
+    root = Path(__file__).resolve().parents[1]
+    files = [Path(__file__), Path(__file__).parent / "text_layer.py", Path(__file__).parent / "pdf_source.py"]
+    files += sorted(Path(common.__file__).parent.glob("*.py"))
+    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}
+
+
+def enrich(input_run: Path, config: dict, context: dict) -> dict:
+    started = perf_counter()
+    parser = read_json(input_run / RUN_FILE)["parser"]
+    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
+    output = context["paths"]["output_root"] / f"enrichment_{parser}_{stamp}"
+    output.mkdir(parents=True, exist_ok=False)
+    write_json(output / RUN_FILE, {
+        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
+        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
+        "input_run": str(input_run), "input_parser": parser, "input_run_json_sha256": file_hash(input_run / RUN_FILE),
+        "code_sha256": code_hashes()})
+    selection = load_selection(input_run / SELECTION_FILE)
+    rows, missing = [], []
+    for item in selection["documents"]:
+        doc_id = document_id(item["document_name"])
+        for number in sorted(item["page_numbers"]):
+            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
+            if not path.is_file():
+                missing.append({"document_name": item["document_name"], "page_number": number})
+                continue
+            rows += page_rows(read_json(path), path.relative_to(input_run).as_posix(), file_hash(path), config)
+    with (output / BLOCKS_FILE).open("x", encoding="utf-8") as stream:
+        for row in rows:
+            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
+    counts = {}
+    for row in rows:
+        counts.setdefault(row["rule"], {}).setdefault(row["kind"], 0)
+        counts[row["rule"]][row["kind"]] += 1
+    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
+               "input_parser": parser, "output_dir": str(output), "rows": len(rows), "by_rule": counts,
+               "missing_pages": missing, "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
+               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
+    write_json(output / SUMMARY_FILE, summary)
+    return summary
+
+
+def main(argv: list[str] | None = None) -> int:
+    cli = argparse.ArgumentParser(description="저장된 원시 결과로 파생 블록·대체 내용 계산")
+    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="파생 보정 설정 JSON")
+    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 파싱 실행 폴더")
+    options = cli.parse_args(argv)
+    try:
+        config, context = load_config(options.config)
+        if options.input_run:
+            context["paths"]["input_run"] = options.input_run.resolve()
+            config = {**config, "input_run": str(context["paths"]["input_run"])}
+        summary = enrich(context["paths"]["input_run"], config, context)
+        print(json.dumps({k: summary[k] for k in ("output_dir", "rows", "by_rule")}, ensure_ascii=False, indent=2))
+        return 0
+    except (OSError, ValueError, TypeError, KeyError) as exc:
+        cli.exit(2, f"파생 보정 실패: {exc}\n")
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())

```

### parsing/pdf_source.py

changed / verified

```diff
--- before/parsing/pdf_source.py
+++ after/parsing/pdf_source.py
@@ -14,7 +14,9 @@
 from urllib.request import urlopen
 
 # 내부 공통 모듈: read_json은 중복 키·NaN을 거부하는 엄격한 설정 읽기를 맡는다.
+# result_store는 실행 폴더 형식과 함께 프로젝트의 페이지 번호 기준을 정의한다.
 from common.files import read_json
+from .result_store import PAGE_NUMBERING
 
 
 def load_selection(path: Path) -> dict:
@@ -22,8 +24,8 @@
     data = read_json(path)
     if not isinstance(data, dict):
         raise ValueError("선택 설정의 최상위 값은 객체여야 합니다.")
-    if data.get("page_numbering") != "pdf_viewer_1_based":
-        raise ValueError("페이지 번호 기준은 pdf_viewer_1_based여야 합니다.")
+    if data.get("page_numbering") != PAGE_NUMBERING:
+        raise ValueError(f"페이지 번호 기준은 {PAGE_NUMBERING}여야 합니다.")
 
     documents = data.get("documents")
     if not isinstance(documents, list) or not documents:
@@ -93,10 +95,10 @@
     return f"{base_url.rstrip('/')}/{filename}"
 
 
-def read_pdf_bytes(pdf_url: str, timeout: float = 30) -> bytes:
+def read_pdf_bytes(pdf_url: str, timeout: float) -> bytes:
     """응답 전체를 메모리로 읽는다. HTTP 오류를 숨기지 않으며 PDF 형식은 이후 검사한다."""
-    # 30초는 연결·읽기 대기의 초기 설정이며 총 다운로드 시간 상한은 아니다.
-    # CLI에서 바꿀 수 있다. 재시도를 자동 추가해 비용·실패를 숨기지 않는다.
+    # timeout은 연결·읽기 대기 초이며 총 다운로드 시간 상한은 아니다.
+    # 기본값은 run.py의 DEFAULT_HTTP_TIMEOUT_SECONDS가 정한다. 재시도를 자동 추가해 비용·실패를 숨기지 않는다.
     with urlopen(pdf_url, timeout=timeout) as response:
         data = response.read()
 

```

### parsing/quality_checks.py

changed / unavailable

수집이 보류되거나 실패한 소스
### parsing/rerecognize.py

added / verified

```diff
--- before/parsing/rerecognize.py
+++ after/parsing/rerecognize.py
@@ -0,0 +1,536 @@
+"""끝난 VL 파싱 실행에서 문제 신호가 있는 블록만 조건을 바꿔 다시 인식하는 후처리 단계다.
+
+전체 위치: PDF → 파싱(outputs/parsing_vl_*) → 재인식〔현재〕(outputs/rerecognition_vl_*) → 청킹
+입력: configs/rerecognition.json(입력 실행·모델·대상 규칙·시도 목록·채택 규칙), 입력 실행의
+      selection.json·페이지 JSON·documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본).
+출력: 새 폴더 outputs/rerecognition_vl_<UTC 시각>/
+  run.json      설정 내용·해시, 입력 실행 run.json 해시, 모델 파일 해시, 코드 해시, 환경
+  blocks.jsonl  대상 블록마다 한 줄. 대상 규칙, 원래 출력 해시·토큰 수, 시도별 영역·DPI·입력 크기·신호, 채택 결과
+  crops/        시도마다 모델에 넣은 영역 이미지(RGB PNG). 원본과 눈으로 대조하는 용도
+  summary.json  대상 규칙·상태별 수와 경과 시간
+
+대상 규칙(원인 조사: docs/parsing/log/2026-11-13_vl.md)
+- generation_limit(P-04·C-02): 출력이 생성 한도에 닿은 블록. 라벨별 (프롬프트, DPI) 시도 목록을 차례로 쓴다.
+  chart는 차트 프롬프트가 숫자를 이어 세며 한도에 닿으므로 다음 시도로 "OCR:"를 쓴다. 채택한 OCR 글자는 차트 값이 아니라
+  라벨 글자이므로 프롬프트를 기록한다.
+- truncated_text_layer_word(P-06): 레이아웃 상자가 텍스트층 단어를 잘라 반쪽 글자가 입력된 블록. 잘린 단어까지 덮도록
+  영역을 넓혀 파싱과 같은 DPI·프롬프트로 다시 인식한다. 잘린 단어가 출력에 나와야 채택한다.
+- cjk_in_latin_block(P-07): 영문 블록에 한중일 문자가 소수 섞인 블록(낮은 대비 글자를 판독하지 못한 흔적). 블록 아래 원본
+  래스터의 해상도가 파싱 DPI보다 높을 때만 원본 해상도로 다시 렌더링해 인식한다. 한중일 문자가 사라져야 채택한다.
+- 타일(C-01): generation_limit 대상 중 설정한 라벨이고 모델이 입력을 줄여 넣는 큰 영역이면, 겹치는 작은 타일로 나눠 따로
+  인식해 잇는다. 큰 혼합 그림을 한 번에 넣으면 크고 깨끗한 글자만 옮기고 끝냈다. 모든 타일이 통과해야 채택한다.
+공통: 모델 입력 크기(smart_resize 결과)가 이전 같은 프롬프트 시도와 같거나, 모델이 보는 해상도가 원본 래스터의 설정 배수를
+넘는 시도는 건너뛰고 사유를 남긴다(같은 입력에 수십 분을 쓰지 않기 위해서다).
+표는 파이프라인처럼 OTSL 출력을 HTML로 바꾼다. 표 안 그림 토큰화는 재현하지 않으므로 PDF 이미지가 든 표는 건너뛴다.
+원래 출력을 고치거나 지우지 않는다. 채택하지 못하면 generation_limit 대상은 unresolved(청킹에서 제외),
+다른 대상은 kept_original(원래 출력 유지)로 남긴다.
+
+실행 부작용: 모델 가중치 로딩(약 2GB)과 블록당 수 분~수십 분의 CPU 추론. 입력 실행 폴더는 읽기만 하고,
+출력 폴더는 새로 만들며 덮어쓰지 않는다. --check는 설정·입력·대상 목록만 출력하고 모델 로딩·파일 생성을 하지 않는다.
+cpu_threads 설정은 PaddleX 정적 그래프 실행기에만 적용되고 VL 인식 모델(동적 그래프)에는 전달되지 않아 받지 않는다.
+"""
+
+# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, importlib.metadata는 설치 버전,
+# json은 JSONL 직렬화·콘솔 출력, math는 타일 개수 계산, Path는 경로, platform·sys는 실행 환경, perf_counter는 경과 시간이다.
+import argparse
+from datetime import datetime, timezone
+from importlib.metadata import PackageNotFoundError, version
+import json
+import math
+from pathlib import Path
+import platform
+import sys
+from time import perf_counter
+
+# 외부 라이브러리: numpy는 모델 입력 배열, pymupdf(PyMuPDF)는 블록 영역을 지정 DPI로 다시 렌더링,
+# PIL(Pillow)은 시도 이미지 저장, tokenizers는 모델의 tokenizer.json으로 출력 토큰 수를 센다.
+import numpy as np
+from PIL import Image
+import pymupdf
+from tokenizers import Tokenizer
+
+# 내부 모듈: common은 엄격한 JSON 읽기·배타적 저장·해시, pdf_source는 선정 목록 검증, result_store는 실행 폴더 규칙,
+# quality_checks는 원래 출력과 재인식 출력을 같은 반복·길이 규칙으로 판정하고 대상 신호를 만든다,
+# text_layer는 단어 토큰·한중일 문자·사각형 계산을 맡는다.
+import common
+from common.files import digest, file_hash, read_json, write_json
+from .pdf_source import load_selection
+from .result_store import SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path, page_stem
+from .quality_checks import RULE_VERSION, content_findings, inspect_page
+from . import text_layer
+
+DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "rerecognition.json"
+CONFIG_SCHEMA = "project.rerecognition.v2"
+CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "model", "generation_limit_tokens",
+                           "limit_margin_tokens", "max_new_tokens", "min_pixels", "max_pixels", "channel_order",
+                           "targets", "attempts", "prompts", "expand", "raster", "tiles", "unsupported_labels",
+                           "rejection_rules"})
+MODEL_FIELDS = frozenset({"model_name", "model_dir", "device"})
+TARGETS = ("generation_limit", "truncated_text_layer_word", "cjk_in_latin_block")
+EXPAND_FIELDS = frozenset({"margin_points"})
+RASTER_FIELDS = frozenset({"min_ratio", "max_render_dpi", "max_effective_ratio", "min_coverage"})
+TILE_FIELDS = frozenset({"labels", "size_points", "overlap_ratio", "dpi", "min_ink_ratio", "ink_threshold"})
+CHANNEL_ORDERS = ("bgr", "rgb")
+SUPPORTED_PARSER = "vl"
+RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
+RUN_FILE, BLOCKS_FILE, SUMMARY_FILE, CROPS_DIRECTORY = "run.json", "blocks.jsonl", "summary.json", "crops"
+TOKENIZER_FILE, PREPROCESSOR_FILE = "tokenizer.json", "preprocessor_config.json"
+# PDF 1 point = 1/72 inch. DPI를 렌더링 배율로 바꾸는 정의값이다.
+POINTS_PER_INCH = 72
+RECORDED_PACKAGES = ("paddlex", "paddleocr", "paddlepaddle", "pymupdf", "tokenizers", "numpy", "pillow")
+ACCEPTED, UNRESOLVED, SKIPPED, KEPT = "accepted", "unresolved", "skipped_unsupported_label", "kept_original"
+TABLE_LABEL = "table"
+
+
+def load_config(path: Path) -> tuple[dict, dict]:
+    """설정 오타·잘못된 값을 모델 로딩 전에 거부하고 상대 경로를 설정 파일 기준으로 푼다."""
+    path = Path(path).resolve()
+    config = read_json(path)
+    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
+        raise ValueError(f"재인식 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
+    if not isinstance(config["model"], dict) or set(config["model"]) != MODEL_FIELDS:
+        raise ValueError(f"model 필드를 확인하세요: {sorted(MODEL_FIELDS)}")
+    for key in ("generation_limit_tokens", "max_new_tokens", "min_pixels", "max_pixels"):
+        if type(config[key]) is not int or config[key] < 1:
+            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
+    if type(config["limit_margin_tokens"]) is not int or not 0 <= config["limit_margin_tokens"] < config["generation_limit_tokens"]:
+        raise ValueError("limit_margin_tokens는 0 이상 generation_limit_tokens 미만의 정수여야 합니다.")
+    if config["min_pixels"] > config["max_pixels"]:
+        raise ValueError("min_pixels는 max_pixels보다 클 수 없습니다.")
+    if config["channel_order"] not in CHANNEL_ORDERS:
+        raise ValueError(f"channel_order는 {CHANNEL_ORDERS} 중 하나여야 합니다.")
+    if not isinstance(config["targets"], list) or not set(config["targets"]) <= set(TARGETS):
+        raise ValueError(f"targets는 {TARGETS} 중에서 고른 목록이어야 합니다.")
+    attempts = config["attempts"]
+    if not isinstance(attempts, dict) or set(attempts) != {"default", "by_label"}:
+        raise ValueError("attempts에는 default 목록과 by_label 객체가 필요합니다.")
+    for plan in [attempts["default"], *attempts["by_label"].values()]:
+        if not isinstance(plan, list) or not plan or any(
+                set(a) != {"prompt", "dpi"} or not isinstance(a["prompt"], str) or type(a["dpi"]) is not int or a["dpi"] < 1
+                for a in plan):
+            raise ValueError("시도 목록의 항목은 prompt 문자열과 1 이상의 정수 dpi여야 합니다.")
+    prompts = config["prompts"]
+    if (not isinstance(prompts, dict) or set(prompts) != {"default", "by_label"}
+            or not isinstance(prompts["default"], str) or not isinstance(prompts["by_label"], dict)):
+        raise ValueError("prompts에는 default 문자열과 by_label 객체가 필요합니다.")
+    for key, fields in (("expand", EXPAND_FIELDS), ("raster", RASTER_FIELDS), ("tiles", TILE_FIELDS)):
+        if not isinstance(config[key], dict) or set(config[key]) != fields:
+            raise ValueError(f"{key} 필드를 확인하세요: {sorted(fields)}")
+    for key in ("unsupported_labels", "rejection_rules"):
+        if not isinstance(config[key], list) or not all(isinstance(v, str) for v in config[key]):
+            raise ValueError(f"{key}는 문자열 목록이어야 합니다.")
+    base = path.parent
+    paths = {"input_run": (base / config["input_run"]).resolve(),
+             "output_root": (base / config["output_root"]).resolve(),
+             "model_dir": Path(config["model"]["model_dir"]).expanduser().resolve()}
+    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}
+
+
+class TokenCounter:
+    """모델의 tokenizer.json으로 출력 글자를 다시 인코딩해 토큰 수를 센다. 특수 토큰은 넣지 않는다."""
+
+    def __init__(self, tokenizer_path: Path):
+        self.path = Path(tokenizer_path)
+        self.tokenizer = Tokenizer.from_file(str(self.path))
+        self.record = {"path": str(self.path), "sha256": file_hash(self.path)}
+
+    def count(self, text: str) -> int:
+        return len(self.tokenizer.encode(text, add_special_tokens=False).ids)
+
+
+def resize_factor(model_dir: Path) -> int | None:
+    """모델 입력 크기를 맞추는 배수(patch_size × merge_size)다. 전처리 설정이 없으면 None(크기 비교를 하지 않음)."""
+    path = model_dir / PREPROCESSOR_FILE
+    if not path.is_file():
+        return None
+    settings = read_json(path)
+    return settings["patch_size"] * settings["merge_size"]
+
+
+def model_input_size(height: int, width: int, factor: int | None, config: dict) -> list | None:
+    """모델이 실제로 보는 [너비, 높이]다. 라이브러리와 같은 smart_resize로 계산한다. factor가 없으면 None."""
+    if factor is None:
+        return None
+    from paddlex.inference.models.doc_vlm.processors.paddleocr_vl._siglip import smart_resize
+    resized_height, resized_width = smart_resize(height, width, factor, config["min_pixels"], config["max_pixels"])
+    return [int(resized_width), int(resized_height)]
+
+
+def prompt_for(label: str, config: dict) -> str:
+    """파이프라인이 그 라벨에 쓰는 프롬프트다. generation_limit 외 대상의 재인식에 쓴다."""
+    return config["prompts"]["by_label"].get(label, config["prompts"]["default"])
+
+
+def raster_dpi(record: dict, box: list, min_coverage: float) -> float | None:
+    """블록을 덮는 PDF 래스터 이미지의 해상도(DPI)다. 블록 넓이의 min_coverage 이상을 덮는 이미지 중 가장 높은 값이다."""
+    best = None
+    block_area = text_layer.area(box)
+    for item in (record.get("images") or {}).get("items") or []:
+        bbox = item.get("bbox")
+        if not bbox or not item.get("width") or bbox[2] <= bbox[0] or not block_area:
+            continue
+        if text_layer.intersection(bbox, box) / block_area < min_coverage:
+            continue
+        dpi = item["width"] / ((bbox[2] - bbox[0]) / POINTS_PER_INCH)
+        best = dpi if best is None else max(best, dpi)
+    return best
+
+
+def expand_region(box: list, words: list[dict], margin: float, page_rect: list) -> list:
+    """블록 상자를 잘린 단어 상자까지 넓히고 여백을 더한다. 페이지 밖으로는 넓히지 않는다."""
+    region = list(box)
+    for word in words:
+        region = [min(region[0], word["bbox"][0]), min(region[1], word["bbox"][1]),
+                  max(region[2], word["bbox"][2]), max(region[3], word["bbox"][3])]
+    return [max(page_rect[0], region[0] - margin), max(page_rect[1], region[1] - margin),
+            min(page_rect[2], region[2] + margin), min(page_rect[3], region[3] + margin)]
+
+
+def find_targets(input_run: Path, config: dict, counter: TokenCounter) -> list[dict]:
+    """선정 페이지의 블록 중 대상 규칙에 걸린 블록을 찾고 시도 계획을 만든다. 파일은 읽기만 한다."""
+    selection = load_selection(input_run / SELECTION_FILE)
+    threshold = config["generation_limit_tokens"] - config["limit_margin_tokens"]
+    enabled = set(config["targets"])
+    targets = []
+    for item in selection["documents"]:
+        doc_id = document_id(item["document_name"])
+        for number in sorted(item["page_numbers"]):
+            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
+            if not path.is_file():
+                continue
+            record = read_json(path)
+            findings = {}
+            if enabled - {"generation_limit"}:
+                try:
+                    for finding in inspect_page(record)["findings"]:
+                        findings.setdefault((finding["element_id"], finding["rule"]), finding["evidence"])
+                except (KeyError, TypeError, ValueError):
+                    findings = {}
+            words = text_layer.text_words(record) if text_layer.has_text_layer(record) else []
+            page_rect = (record.get("geometry") or {}).get("cropbox") or [0, 0, math.inf, math.inf]
+            parse_dpi = (record.get("render") or {}).get("dpi")
+            for block in (record.get("parsing") or {}).get("blocks", []):
+                label, eid, box = block["label"], block["element_id"], block["bbox_pdf_points"]
+                tokens = counter.count(block["content"])
+                plan, rules, notes = [], [], {}
+                if "generation_limit" in enabled and tokens >= threshold:
+                    rules.append("generation_limit")
+                    for step in config["attempts"]["by_label"].get(label, config["attempts"]["default"]):
+                        plan.append({**step, "mode": "block", "region_points": list(box)})
+                if "truncated_text_layer_word" in enabled and (eid, "truncated_text_layer_word") in findings:
+                    cut = {w["word"] for w in findings[(eid, "truncated_text_layer_word")]["words"]}
+                    cut_words = [w for w in words if w["text"] in cut and text_layer.intersection(w["bbox"], box) > 0]
+                    rules.append("truncated_text_layer_word")
+                    notes["expected_words"] = sorted({t for w in cut for t in text_layer.word_tokens(w)})
+                    plan.append({"prompt": prompt_for(label, config), "dpi": parse_dpi, "mode": "block",
+                                 "region_points": expand_region(box, cut_words, config["expand"]["margin_points"], page_rect)})
+                if "cjk_in_latin_block" in enabled and (eid, "cjk_in_latin_block") in findings:
+                    source = raster_dpi(record, box, config["raster"]["min_coverage"])
+                    notes["source_raster_dpi"] = source
+                    if source and parse_dpi and source >= parse_dpi * config["raster"]["min_ratio"]:
+                        rules.append("cjk_in_latin_block")
+                        plan.append({"prompt": prompt_for(label, config), "mode": "block", "region_points": list(box),
+                                     "dpi": int(min(round(source), config["raster"]["max_render_dpi"]))})
+                if not rules:
+                    continue
+                skip = None
+                if label in config["unsupported_labels"]:
+                    skip = "unsupported_label"
+                elif label == TABLE_LABEL and any(text_layer.center_inside(i["bbox"], box)
+                                                  for i in (record.get("images") or {}).get("items") or []):
+                    # 파이프라인은 표 안 그림을 토큰으로 바꿔 넣는다(tokenize_figure_of_table). 재현하지 않으므로 건너뛴다.
+                    skip = "table_with_pdf_images"
+                targets.append({
+                    "element_id": eid, "page_id": record["page_id"], "document_id": record["document_id"],
+                    "document_name": record["document_name"], "page_number": record["page_number"],
+                    "page_index": record["page_index"], "label": label, "bbox_pdf_points": box,
+                    "bbox_image_pixels": block.get("bbox_image_pixels"), "targets": rules, "notes": notes,
+                    "page_json": path.relative_to(input_run).as_posix(), "page_json_sha256": file_hash(path),
+                    "source_sha256": record["source_sha256"], "skip": skip, "plan": plan,
+                    "source_raster_dpi": raster_dpi(record, box, config["raster"]["min_coverage"]),
+                    "original": {"content_sha256": digest(block["content"].encode("utf-8")), "tokens": tokens,
+                                 "characters": len(block["content"]),
+                                 "findings": [rule for rule, _ in content_findings(block["content"], label)]},
+                })
+    return targets
+
+
+def render_region(pdf_path: Path, page_index: int, bbox_points: list, dpi: int) -> np.ndarray:
+    """PDF 한 페이지의 사각형 영역을 지정 DPI로 렌더링해 RGB uint8 배열(높이×너비×3)을 반환한다."""
+    scale = dpi / POINTS_PER_INCH
+    with pymupdf.open(pdf_path) as document:
+        # alpha=False: 투명 채널 없이 흰 배경 RGB로 받는다. 파싱 단계 페이지 렌더링과 같은 색 공간이다.
+        pixmap = document[page_index].get_pixmap(matrix=pymupdf.Matrix(scale, scale),
+                                                 clip=pymupdf.Rect(bbox_points), alpha=False,
+                                                 colorspace=pymupdf.csRGB)
+        return np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, 3).copy()
+
+
+def tile_regions(box: list, settings: dict) -> list[list]:
+    """영역을 size_points 크기, overlap_ratio만큼 겹치는 격자 타일로 나눈다. 가장자리 타일은 영역 끝에 맞춘다."""
+    size = settings["size_points"]
+    step = size * (1 - settings["overlap_ratio"])
+
+    def starts(low, high):
+        if high - low <= size:
+            return [low]
+        count = math.ceil((high - low - size) / step) + 1
+        return [low + (high - low - size) * i / (count - 1) for i in range(count)]
+
+    return [[x, y, min(x + size, box[2]), min(y + size, box[3])]
+            for y in starts(box[1], box[3]) for x in starts(box[0], box[2])]
+
+
+def load_model(config: dict, model_dir: Path):
+    """PaddleX 인식 모델 하나만 불러온다. 지연 import로 --check와 테스트는 모델 라이브러리를 읽지 않는다."""
+    from paddlex import create_model
+    return create_model(model_name=config["model"]["model_name"], model_dir=str(model_dir),
+                        device=config["model"]["device"])
+
+
+def recognize(model, image_rgb: np.ndarray, prompt: str, config: dict) -> str:
+    """영역 이미지를 설정한 채널 순서·픽셀 범위로 모델에 넣고 생성 글자를 받는다.
+
+    channel_order는 파싱 실행과 맞춘다. 파싱의 VLM 입력 보정(project_vlm_input_channel_order)과 같은 값을 써야
+    재인식만 다른 조건이 되지 않는다.
+    """
+    image = image_rgb[..., ::-1].copy() if config["channel_order"] == "bgr" else image_rgb
+    result = next(iter(model.predict([{"image": image, "query": prompt}],
+                                     max_new_tokens=config["max_new_tokens"], min_pixels=config["min_pixels"],
+                                     max_pixels=config["max_pixels"], use_cache=True, skip_special_tokens=True)))
+    return result["result"]
+
+
+def table_html(text: str) -> str:
+    """표 출력(OTSL)을 파이프라인과 같은 함수로 HTML로 바꾼다. 바꾸지 못하면 원래 글자를 둔다."""
+    from paddlex.inference.pipelines.paddleocr_vl.uilts import convert_otsl_to_html
+    html = convert_otsl_to_html(text)
+    return html if html else text
+
+
+def judge(text: str, label: str, counter: TokenCounter, config: dict, target: dict) -> dict:
+    """한도 전에 끝났는지, 반복·길이 신호, 대상 신호가 사라졌는지를 판정한다. 모두 통과해야 채택한다."""
+    tokens = counter.count(text)
+    ended = tokens < config["generation_limit_tokens"] - config["limit_margin_tokens"]
+    findings = [rule for rule, _ in content_findings(text, label) if rule in config["rejection_rules"]]
+    resolved = {}
+    if "truncated_text_layer_word" in target["targets"]:
+        present = set(text_layer.word_tokens(text))
+        resolved["truncated_text_layer_word"] = all(w in present for w in target["notes"]["expected_words"])
+    if "cjk_in_latin_block" in target["targets"]:
+        resolved["cjk_in_latin_block"] = not any(text_layer.is_cjk(ch) for ch in text)
+    return {"output_tokens": tokens, "ended_before_limit": ended, "findings": findings, "target_resolved": resolved,
+            "accepted": ended and not findings and all(resolved.values())}
+
+
+def dedupe_tiles(texts: list[str]) -> str:
+    """타일 출력을 위→아래 순서로 잇고, 겹친 부분에서 앞 타일에 이미 나온 줄은 뺀다."""
+    seen, lines = set(), []
+    for text in texts:
+        for line in text.splitlines():
+            key = " ".join(line.split())
+            if key and key not in seen:
+                seen.add(key)
+                lines.append(line)
+    return "\n".join(lines)
+
+
+def code_hashes() -> dict:
+    root = Path(__file__).resolve().parents[1]
+    files = [Path(__file__), Path(__file__).parent / "quality_checks.py", Path(__file__).parent / "pdf_source.py",
+             Path(__file__).parent / "text_layer.py"]
+    files += sorted(Path(common.__file__).parent.glob("*.py"))
+    return {path.relative_to(root).as_posix(): file_hash(path) for path in files}
+
+
+def environment() -> dict:
+    packages = {}
+    for name in RECORDED_PACKAGES:
+        try:
+            packages[name] = version(name)
+        except PackageNotFoundError:
+            packages[name] = None
+    return {"python": sys.version, "platform": platform.platform(), "packages": packages}
+
+
+def model_files(model_dir: Path) -> list[dict]:
+    """모델 폴더의 파일별 크기·SHA-256이다. 가중치가 바뀌면 재인식 결과를 비교할 수 없으므로 남긴다."""
+    return [{"path": p.relative_to(model_dir).as_posix(), "size": p.stat().st_size, "sha256": file_hash(p)}
+            for p in sorted(model_dir.rglob("*")) if p.is_file()]
+
+
+def write_jsonl(path: Path, rows: list[dict]) -> None:
+    with path.open("x", encoding="utf-8") as stream:
+        for row in rows:
+            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
+
+
+class Runner:
+    """대상 하나의 시도들을 실행하고 기록한다. 모델·측정기·출력 폴더를 묶는다."""
+
+    def __init__(self, model, counter, config, output, factor):
+        self.model, self.counter, self.config, self.output, self.factor = model, counter, config, output, factor
+
+    def attempt(self, target, pdf_path, step, seen_inputs, suffix):
+        """시도 하나. 건너뛸 조건이면 모델을 부르지 않고 사유만 남긴다."""
+        image = render_region(pdf_path, target["page_index"], step["region_points"], step["dpi"])
+        size = model_input_size(image.shape[0], image.shape[1], self.factor, self.config)
+        region_width = step["region_points"][2] - step["region_points"][0]
+        effective_dpi = size[0] / (region_width / POINTS_PER_INCH) if size and region_width > 0 else None
+        record = {"mode": step["mode"], "prompt": step["prompt"], "dpi": step["dpi"],
+                  "region_points": step["region_points"], "input_size": [int(image.shape[1]), int(image.shape[0])],
+                  "model_input_size": size, "effective_dpi": effective_dpi, "accepted": False}
+        key = (step["prompt"], step["mode"], tuple(size) if size else None, tuple(step["region_points"]))
+        source = target["source_raster_dpi"]
+        if size is not None and key in seen_inputs:
+            return {**record, "skipped": "same_model_input"}, None
+        if (source and effective_dpi and step["mode"] == "block"
+                and effective_dpi > source * self.config["raster"]["max_effective_ratio"]):
+            return {**record, "skipped": "beyond_source_resolution"}, None
+        seen_inputs.add(key)
+        crop_name = f"{target['element_id'].replace(':', '_')}_{suffix}.png"
+        Image.fromarray(image).save(self.output / CROPS_DIRECTORY / crop_name)
+        began = perf_counter()
+        text = recognize(self.model, image, step["prompt"], self.config)
+        if target["label"] == TABLE_LABEL and step["prompt"] == prompt_for(TABLE_LABEL, self.config):
+            text = table_html(text)
+        verdict = judge(text, target["label"], self.counter, self.config, target)
+        print(json.dumps({"element_id": target["element_id"], "suffix": suffix,
+                          **{k: verdict[k] for k in ("output_tokens", "ended_before_limit", "findings", "accepted")}},
+                         ensure_ascii=False), flush=True)
+        return {**record, "crop": f"{CROPS_DIRECTORY}/{crop_name}", "seconds": perf_counter() - began,
+                "text_sha256": digest(text.encode("utf-8")), "characters": len(text), "text": text, **verdict}, text
+
+    def tiles(self, target, pdf_path):
+        """큰 그림을 타일로 나눠 인식한다. 거의 빈 타일(잉크 비율 미만)은 모델에 넣지 않는다."""
+        settings = self.config["tiles"]
+        prompt = prompt_for(target["label"], self.config)
+        texts, records, accepted = [], [], True
+        for index, region in enumerate(tile_regions(target["bbox_pdf_points"], settings)):
+            image = render_region(pdf_path, target["page_index"], region, settings["dpi"])
+            ink = float((image.min(axis=2) < settings["ink_threshold"]).mean())
+            if ink < settings["min_ink_ratio"]:
+                records.append({"mode": "tile", "region_points": region, "dpi": settings["dpi"], "ink_ratio": ink,
+                                "skipped": "blank_tile", "accepted": True})
+                continue
+            step = {"prompt": prompt, "dpi": settings["dpi"], "mode": "tile", "region_points": region}
+            record, text = self.attempt(target, pdf_path, step, set(), f"tile{index}_{settings['dpi']}dpi")
+            record["ink_ratio"] = ink
+            records.append(record)
+            accepted = accepted and record["accepted"]
+            texts.append(text or "")
+        return records, (dedupe_tiles(texts) if accepted and texts else None)
+
+    def run(self, target, pdf_path) -> dict:
+        row = {**target, "id_origin": "project_generated", "attempts": [], "status": None, "mode": None,
+               "content": None, "content_sha256": None}
+        seen_inputs = set()
+        chosen = None
+        for index, step in enumerate(target["plan"]):
+            record, text = self.attempt(target, pdf_path, step, seen_inputs, f"{index}_{step['dpi']}dpi")
+            row["attempts"].append(record)
+            if record["accepted"]:
+                chosen = (record, text)
+                break
+        # 타일(C-01): 모델이 줄여 넣는 큰 그림이면 전체 시도의 채택 여부와 관계없이 타일 결과를 만들어 본다.
+        first = row["attempts"][0] if row["attempts"] else None
+        if ("generation_limit" in target["targets"] and target["label"] in self.config["tiles"]["labels"]
+                and first and first["input_size"][0] * first["input_size"][1] > self.config["max_pixels"]):
+            tile_records, tile_text = self.tiles(target, pdf_path)
+            row["attempts"] += tile_records
+            if tile_text is not None:
+                chosen = ({"mode": "tiles", "prompt": prompt_for(target["label"], self.config)}, tile_text)
+        if chosen is not None:
+            record, text = chosen
+            row.update(status=ACCEPTED, mode=record["mode"], content=text, content_sha256=digest(text.encode("utf-8")),
+                       accepted_prompt=record.get("prompt"))
+        else:
+            row["status"] = UNRESOLVED if "generation_limit" in target["targets"] else KEPT
+        return row
+
+
+def rerecognize(input_run: Path, config: dict, context: dict, counter: TokenCounter, model) -> dict:
+    """대상 블록을 다시 인식해 새 폴더에 저장하고 요약을 반환한다."""
+    started = perf_counter()
+    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
+    output = context["paths"]["output_root"] / f"rerecognition_{SUPPORTED_PARSER}_{stamp}"
+    (output / CROPS_DIRECTORY).mkdir(parents=True, exist_ok=False)
+    model_dir = context["paths"]["model_dir"]
+    factor = resize_factor(model_dir)
+    write_json(output / RUN_FILE, {
+        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
+        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
+        "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE),
+        "model": {**config["model"], "resolved_model_dir": str(model_dir), "files": model_files(model_dir),
+                  "resize_factor": factor},
+        "tokenizer": counter.record, "quality_rule_version": RULE_VERSION,
+        "code_sha256": code_hashes(), "environment": environment()})
+
+    runner = Runner(model, counter, config, output, factor)
+    rows = []
+    for target in find_targets(input_run, config, counter):
+        if target["skip"] is not None:
+            rows.append({**target, "id_origin": "project_generated", "attempts": [],
+                         "status": SKIPPED if "generation_limit" in target["targets"] else KEPT,
+                         "mode": None, "content": None, "content_sha256": None})
+            continue
+        pdf_path = input_run / document_path(target["document_id"], SOURCE_PDF_FILE)
+        if file_hash(pdf_path) != target["source_sha256"]:
+            raise ValueError(f"원본 PDF 사본의 해시가 페이지 기록과 다릅니다: {pdf_path}")
+        rows.append(runner.run(target, pdf_path))
+
+    write_jsonl(output / BLOCKS_FILE, rows)
+    counts = {status: sum(r["status"] == status for r in rows) for status in (ACCEPTED, UNRESOLVED, SKIPPED, KEPT)}
+    by_target = {}
+    for row in rows:
+        for rule in row["targets"]:
+            by_target.setdefault(rule, {}).setdefault(row["status"], 0)
+            by_target[rule][row["status"]] += 1
+    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed",
+               "finished_at_utc": datetime.now(timezone.utc).isoformat(),
+               "elapsed_seconds": perf_counter() - started, "input_run": str(input_run), "output_dir": str(output),
+               "targets": len(rows), **counts, "by_target": by_target,
+               "blocks": [{"element_id": r["element_id"], "label": r["label"], "targets": r["targets"],
+                           "status": r["status"], "mode": r["mode"], "original_tokens": r["original"]["tokens"],
+                           "attempts": [{k: a.get(k) for k in ("mode", "prompt", "dpi", "output_tokens",
+                                                               "ended_before_limit", "findings", "skipped", "accepted")}
+                                        for a in r["attempts"]]} for r in rows]}
+    write_json(output / SUMMARY_FILE, summary)
+    return summary
+
+
+def main(argv: list[str] | None = None) -> int:
+    cli = argparse.ArgumentParser(description="VL 문제 신호 블록의 조건을 바꾼 재인식")
+    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="재인식 설정 JSON")
+    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 VL 파싱 실행 폴더")
+    cli.add_argument("--check", action="store_true", help="설정·입력·대상 확인만. 모델 로딩·파일 생성 없음")
+    options = cli.parse_args(argv)
+    try:
+        config, context = load_config(options.config)
+        if options.input_run:
+            context["paths"]["input_run"] = options.input_run.resolve()
+            config = {**config, "input_run": str(context["paths"]["input_run"])}
+        input_run = context["paths"]["input_run"]
+        parser = read_json(input_run / RUN_FILE).get("parser")
+        if parser != SUPPORTED_PARSER:
+            raise ValueError(f"VL 파싱 실행만 처리합니다(입력 parser={parser!r}).")
+        counter = TokenCounter(context["paths"]["model_dir"] / TOKENIZER_FILE)
+        if options.check:
+            targets = find_targets(input_run, config, counter)
+            print(json.dumps({"status": "configuration_valid", "input_run": str(input_run),
+                              "targets": [{k: t[k] for k in ("element_id", "label", "targets", "skip")}
+                                          | {"original_tokens": t["original"]["tokens"],
+                                             "plan": [(s["prompt"], s["dpi"]) for s in t["plan"]]} for t in targets]},
+                             ensure_ascii=False, indent=2))
+            return 0
+        model = load_model(config, context["paths"]["model_dir"])
+        summary = rerecognize(input_run, config, context, counter, model)
+        print(json.dumps({k: summary[k] for k in ("output_dir", "targets", ACCEPTED, UNRESOLVED, SKIPPED, KEPT)},
+                         ensure_ascii=False))
+        return 0 if not summary[UNRESOLVED] else 1
+    except (OSError, ValueError, TypeError, KeyError) as exc:
+        cli.exit(2, f"재인식 실패: {exc}\n")
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())

```

### parsing/result_store.py

changed / verified

```diff
--- before/parsing/result_store.py
+++ after/parsing/result_store.py
@@ -1,14 +1,48 @@
 """
 run.py가 전달한 결과를 새 실행 폴더의 JSON·PDF·PNG 파일로 저장하는 모듈이다.
+실행 폴더의 저장 형식(문서 ID, 폴더·파일 이름, 페이지 번호 기준)도 여기서만 정의한다.
+저장(run.py, resume.py)과 읽기(validate_run.py, rerecognize.py, experiments.compare, chunking.run)가
+같은 규칙을 쓰게 해, 한쪽만 바뀌어 기존 실행 폴더를 잘못 읽는 일을 막는다.
 모델 추론·좌표 변환은 하지 않으며 기존 파일을 덮어쓰지 않는다.
-디렉터리·파일 생성은 이 모듈의 함수가 호출될 때 발생한다.
+디렉터리·파일 생성은 저장 함수가 호출될 때만 발생한다. 형식 정의 함수는 파일을 만들지 않는다.
 """
 
-# 표준 라이브러리: Path는 경로와 배타적 파일 생성을 맡는다.
+# 표준 라이브러리: Path는 경로와 배타적 파일 생성을, re는 페이지 결과 파일 이름 해석을 맡는다.
 from pathlib import Path
+import re
 
-# 내부 공통 모듈: write_json은 타입·NaN 검사와 배타적 저장을 맡는다.
-from common.files import write_json
+# 내부 공통 모듈: write_json은 타입·NaN 검사와 배타적 저장을, digest는 문서 ID용 SHA-256을 맡는다.
+from common.files import digest, write_json
+
+# 실행 폴더의 저장 형식 정의다. 실행 환경에 따라 달라지는 값이 아니며, 바꾸면 기존 실행 폴더를 읽지 못한다.
+# PDF 뷰어처럼 첫 페이지를 1로 세는 프로젝트의 페이지 번호 기준이다.
+PAGE_NUMBERING = "pdf_viewer_1_based"
+DOCUMENT_DIRECTORY = "documents"
+SOURCE_PDF_FILE = "source.pdf"
+# 실행할 때 쓴 선정 목록을 실행 폴더에 그대로 남기는 파일이다.
+SELECTION_FILE = "selection.json"
+# 페이지 결과 파일 이름을 해석한다. 숫자 자릿수는 고정하지 않아 큰 페이지 번호도 읽는다.
+PAGE_JSON_PATTERN = re.compile(r"page_(\d+)\.json")
+
+
+def document_id(name: str) -> str:
+    """문서명의 SHA-256이다. 파일명 문자와 길이에 영향받지 않는 폴더 이름으로 쓴다."""
+    return digest(name.encode("utf-8"))
+
+
+def page_identifier(doc_id: str, number: int) -> str:
+    """프로젝트가 만드는 페이지 식별자다. 원본 데이터셋의 ID가 아니다."""
+    return f"{doc_id}:p{number}"
+
+
+def page_stem(number: int) -> str:
+    """페이지 JSON·PNG·모델 부산물 폴더가 함께 쓰는 확장자 없는 이름이다. 정렬되도록 5자리로 채운다."""
+    return f"page_{number:05d}"
+
+
+def document_path(doc_id: str, filename: str = "") -> str:
+    """실행 폴더 기준 상대 경로다. 기록 파일에 OS와 무관하게 / 구분자로 남긴다."""
+    return f"{DOCUMENT_DIRECTORY}/{doc_id}/{filename}" if filename else f"{DOCUMENT_DIRECTORY}/{doc_id}"
 
 
 def create_output_directory(output_dir: Path) -> None:

```

### parsing/resume.py

changed / verified

```diff
--- before/parsing/resume.py
+++ after/parsing/resume.py
@@ -25,25 +25,25 @@
 from datetime import datetime, timezone
 from pathlib import Path
 
-# 내부 공통 모듈: digest·file_hash는 원본·결과 파일 동일성, inside는 기록된 상대 경로가
+# 내부 공통 모듈: file_hash는 원본·결과 파일 동일성, inside는 기록된 상대 경로가
 # 실행 폴더 밖으로 나가지 않는지 확인, read_json은 엄격한 JSON 읽기를 맡는다.
 # clean은 저장 전 민감정보 제거다.
-from common.files import digest, file_hash, inside, read_json
+from common.files import file_hash, inside, read_json
 from common.redaction import clean
 
-# 내부 파싱 모듈: pdf_source는 선정 목록 검증, result_store는 배타적 저장을 맡는다.
+# 내부 파싱 모듈: pdf_source는 선정 목록 검증, result_store는 배타적 저장과 실행 폴더의
+# 문서 ID·폴더·파일 이름 규칙을 맡는다. 재개는 run.py가 만든 폴더를 같은 규칙으로 다시 읽어야 한다.
 # run.py는 이 모듈을 import하므로, run.py의 함수는 필요한 함수 안에서만 늦게 가져와 순환 import를 피한다.
 from .pdf_source import load_selection
-from .result_store import save_json
+from .result_store import (SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path, page_identifier,
+                           page_stem, save_json)
 
 # 아래 이름은 실행 폴더 저장 형식의 정의다. run.py가 같은 이름으로 파일을 만든다.
+# 문서 폴더·페이지 파일 이름처럼 검사·비교·청킹도 읽는 규칙은 result_store에 있다.
 RUN_SCHEMA = "project.parsing.v1"
 RUN_FILE = "run.json"
 SUMMARY_FILE = "summary.json"
-SELECTION_FILE = "selection.json"
 DOCUMENT_FILE = "document.json"
-SOURCE_FILE = "source.pdf"
-DOCUMENTS_DIRECTORY = "documents"
 # 재개 기록 형식의 정의다. 최초 실행을 1번 세그먼트로 세고 재개는 2번부터 만든다.
 RESUME_SCHEMA = "project.parsing_resume.v1"
 RESUME_DIRECTORY = "resume"
@@ -58,11 +58,6 @@
 
 class ResumeError(ValueError):
     """재개 조건을 만족하지 않는다. 결과를 섞지 않도록 처리를 시작하거나 계속하지 않는다."""
-
-
-def page_stem(number: int) -> str:
-    """run.py와 같은 페이지 파일 이름 규칙이다."""
-    return f"page_{number:05d}"
 
 
 def restore_arguments(root: Path, *, pdf_directory: Path | None = None,
@@ -166,7 +161,7 @@
         return None, f"unreadable_json: {type(exc).__name__}"
     if not isinstance(record, dict):
         return None, "not_object"
-    if record.get("page_id") != f"{doc_id}:p{number}" or record.get("page_number") != number:
+    if record.get("page_id") != page_identifier(doc_id, number) or record.get("page_number") != number:
         return None, "id_mismatch"
     if source_sha256 is not None and record.get("source_sha256") != source_sha256:
         return None, "source_hash_mismatch"
@@ -199,7 +194,7 @@
         "page_number": number,
         "page_id": record["page_id"],
         "status": record["status"],
-        "json_path": f"{DOCUMENTS_DIRECTORY}/{doc_id}/{page_stem(number)}.json",
+        "json_path": document_path(doc_id, f"{page_stem(number)}.json"),
         "native_status": (record.get("native") or {}).get("status"),
         "parser_status": (record.get("parsing") or {}).get("status"),
     }
@@ -210,14 +205,14 @@
     root = Path(root).resolve()
     plan = []
     for item in selection["documents"]:
-        doc_id = digest(item["document_name"].encode("utf-8"))
-        folder = root / DOCUMENTS_DIRECTORY / doc_id
+        doc_id = document_id(item["document_name"])
+        folder = root / document_path(doc_id)
         entry = {"document_name": item["document_name"], "document_id": doc_id}
         if (folder / DOCUMENT_FILE).is_file():
             entry["action"] = "reuse_document"
             plan.append(entry)
             continue
-        source = folder / SOURCE_FILE
+        source = folder / SOURCE_PDF_FILE
         source_sha256 = file_hash(source) if source.is_file() else None
         entry["action"] = "resume_document"
         entry["saved_source"] = source_sha256 is not None
@@ -314,7 +309,7 @@
         if not isinstance(entry, dict) or entry.get("document_id") != doc_id:
             raise ResumeError(f"완료 문서 기록의 ID가 다릅니다: {doc_id}")
         source_sha256 = entry.get("source_sha256")
-        source = folder / SOURCE_FILE
+        source = folder / SOURCE_PDF_FILE
         if source_sha256 and (not source.is_file() or file_hash(source) != source_sha256):
             raise ResumeError(f"완료 문서의 원본 사본이 없거나 해시가 다릅니다: {doc_id}")
         review = entry.get("review_pdf")
@@ -342,7 +337,7 @@
 
     def check_source(self, folder: Path, source_sha256: str, name: str) -> bool:
         """미완료 문서의 원본 사본이 있으면 해시를 대조한다. 있으면 True(새로 저장하지 않음)다."""
-        saved = folder / SOURCE_FILE
+        saved = folder / SOURCE_PDF_FILE
         if not saved.is_file():
             return False
         # 중단 전과 다른 원본으로 남은 페이지를 처리하면 한 문서에 두 원본이 섞인다.
@@ -362,13 +357,16 @@
 
     def reuse_page(self, context, number: int, document, review, record: dict, report: dict) -> dict:
         """저장된 블록으로 검토 PDF 페이지를 다시 만들고 결과물로 등록한 뒤 문서 요약 항목을 반환한다."""
-        from .review_pdf import add_review_page
+        from .review_pdf import add_review_page, pixel_size_points
 
         if number <= len(document):
+            # 처음 처리할 때와 같은 허용 오차(렌더링 1픽셀)로 다시 만들어야 저장된 검토 기록과 비교할 수 있다.
             rebuilt = add_review_page(review, document, number,
                                       {"status": record["status"],
                                        "blocks": (record.get("parsing") or {}).get("blocks", [])},
-                                      f"{DOCUMENTS_DIRECTORY}/{context.doc_id}/{page_stem(number)}.json")
+                                      document_path(context.doc_id, f"{page_stem(number)}.json"),
+                                      boundary_tolerance_points=pixel_size_points(
+                                          (record.get("render") or {}).get("pixel_to_pdf_matrix")))
             saved = record.get("review") or {}
             keys = ("review_page_number", "status", "drawn_count", "warnings")
             if any(rebuilt.get(key) != saved.get(key) for key in keys):

```

### parsing/review_pdf.py

changed / verified

```diff
--- before/parsing/review_pdf.py
+++ after/parsing/review_pdf.py
@@ -13,6 +13,35 @@
 # 이미 사용하는 PDF 라이브러리로 원문을 유지하며 별도 래스터 PDF 변환을 피한다.
 import pymupdf
 
+# 검토 PDF 표시값이다. 화면 확인용이라 파싱 결과와 검색 품질에는 영향을 주지 않는다.
+# 원문을 가리지 않으면서 눈에 띄도록 정한 값이며 실측한 값은 아니다. 좌표·크기 단위는 PDF point다.
+NOTE_POSITION = (10, 10)
+# PyMuPDF 색상은 0~1 범위의 RGB다. 테두리와 번호가 같은 색을 쓰도록 하나로 둔다.
+BOX_COLOR = (0.05, 0.25, 0.85)
+BOX_BORDER_WIDTH = 0.7
+LABEL_FONT_SIZE = 7
+# 번호를 테두리 왼쪽 위 안쪽에 넣고, 페이지 아래로 잘리지 않게 여백을 둔다.
+LABEL_OFFSET_X = 1
+LABEL_OFFSET_Y = 7
+LABEL_BOTTOM_MARGIN = 2
+
+
+def pixel_size_points(pixel_to_pdf_matrix: list | None) -> float:
+    """렌더링 이미지 1픽셀이 PDF에서 차지하는 길이(point)다. 행렬이 없으면 0(허용 오차 없음)이다.
+
+    행렬 (a, b, c, d, e, f)에서 x로 1픽셀 움직이면 (a, b), y로 1픽셀 움직이면 (c, d)만큼 PDF 좌표가 바뀐다.
+    회전이 있어도 두 벡터 길이 중 큰 값을 쓰면 어느 방향의 1픽셀도 덮는다.
+    """
+    if not pixel_to_pdf_matrix:
+        return 0.0
+    a, b, c, d = pixel_to_pdf_matrix[:4]
+    return max((a * a + b * b) ** 0.5, (c * c + d * d) ** 0.5)
+
+
+def boundary_overshoot(rect: pymupdf.Rect, bounds: pymupdf.Rect) -> float:
+    """상자가 페이지 경계 밖으로 나간 최대 길이(point)다. 안에 있으면 0이다."""
+    return max(0.0, bounds.x0 - rect.x0, bounds.y0 - rect.y0, rect.x1 - bounds.x1, rect.y1 - bounds.y1)
+
 
 def add_review_page(
     review: pymupdf.Document,
@@ -20,8 +49,15 @@
     page_number: int,
     result: dict,
     json_reference: str,
+    boundary_tolerance_points: float = 0.0,
 ) -> dict:
-    """선택 페이지 한 장을 복사하고 PDF 좌표 기준의 영역을 표시한다."""
+    """선택 페이지 한 장을 복사하고 PDF 좌표 기준의 영역을 표시한다.
+
+    boundary_tolerance_points: 경계 초과를 경고로 보지 않는 최대 길이(point). 호출부는 렌더링 1픽셀의 PDF 크기를 넘긴다.
+    PyMuPDF가 렌더링 크기를 정수 픽셀로 올림해 이미지 오른쪽·아래 끝이 페이지보다 1픽셀 미만 넓다. 모델 상자가
+    이미지 끝에 닿으면 PDF 좌표가 그만큼 넘는다(docs/parsing/log/2026-11-13_vl.md 6절, P-19). 이 크기 이하의 초과는
+    좌표 오류가 아니므로 경고 대신 `boundary_rounding`에 초과량만 남긴다. 원래 좌표는 자르지 않는다.
+    """
     # 원본의 내용·회전·주석을 복사한다. 원본 파일에 save하지 않는다.
     review.insert_pdf(
         source,
@@ -36,13 +72,15 @@
         "status": "ok",
         "drawn_count": 0,
         "warnings": [],
+        "boundary_rounding": [],
+        "boundary_tolerance_points": boundary_tolerance_points,
         "json_path": json_reference,
     }
 
     # 페이지 상태는 영역이 없거나 파싱에 실패한 페이지도 검토 PDF에 남기기 위한
     # 메모다. 모든 실패 페이지에 가짜 bbox를 만드는 방식은 사용하지 않는다.
     # 뷰어 좌상단 위치를 회전 전 좌표로 옮겨 PDF 회전이 있는 페이지도 배치한다.
-    note_point = pymupdf.Point(10, 10) * page.derotation_matrix
+    note_point = pymupdf.Point(*NOTE_POSITION) * page.derotation_matrix
     note = page.add_text_annot(note_point, f"JSON: {json_reference}\n상태: {result['status']}")
     note.set_info(title="파싱 실행 정보", subject=json_reference)
     note.update()
@@ -65,15 +103,19 @@
 
         # 경계 초과는 경고로 남긴다. JSON의 원래 좌표를 잘라 정상처럼 숨기지 않는다.
         visible = rect & bounds
-        if not bounds.contains(rect):
-            report["warnings"].append({"element_id": element_id, "reason": "페이지 경계 초과"})
+        overshoot = boundary_overshoot(rect, bounds)
+        if overshoot > boundary_tolerance_points:
+            report["warnings"].append({"element_id": element_id, "reason": "페이지 경계 초과",
+                                       "overshoot_points": overshoot})
+        elif overshoot > 0:
+            report["boundary_rounding"].append({"element_id": element_id, "overshoot_points": overshoot})
         if visible.is_empty:
             continue
 
         # 렌더링용 테두리만 표시 영역으로 제한한다. 원본 숫자는 JSON에 유지한다.
         annot = page.add_rect_annot(visible)
-        annot.set_colors(stroke=(0.05, 0.25, 0.85))
-        annot.set_border(width=0.7)
+        annot.set_colors(stroke=BOX_COLOR)
+        annot.set_border(width=BOX_BORDER_WIDTH)
         annot.set_info(
             title=element_id,
             subject=f"{block['label']} | {json_reference}",
@@ -89,8 +131,9 @@
         # 판정값이 아니다. 전체 ID·추출 내용은 주석 또는 JSON에서 확인한다.
         # 한글 본문을 작은 상자에 욱여넣지 않아 원문 가림을 줄인다.
         label = str(block["source_list_index"] + 1)
-        point = pymupdf.Point(visible.x0 + 1, min(visible.y0 + 7, bounds.y1 - 2))
-        page.insert_text(point, label, fontsize=7, color=(0.05, 0.25, 0.85), overlay=True)
+        point = pymupdf.Point(visible.x0 + LABEL_OFFSET_X,
+                              min(visible.y0 + LABEL_OFFSET_Y, bounds.y1 - LABEL_BOTTOM_MARGIN))
+        page.insert_text(point, label, fontsize=LABEL_FONT_SIZE, color=BOX_COLOR, overlay=True)
         report["drawn_count"] += 1
 
     if report["warnings"]:

```

### parsing/run.py

changed / verified

```diff
--- before/parsing/run.py
+++ after/parsing/run.py
@@ -45,10 +45,33 @@
 # 아래 내부 모듈은 네트워크 입력과 파일 저장의 책임을 분리한다.
 # PDF 처리·모델·검토 모듈은 CLI 검증 뒤 가져와 --help의 의존성을 줄인다.
 from .pdf_source import build_pdf_url, load_selection, local_pdf_path, read_pdf_bytes
-from .result_store import create_output_directory, save_bytes, save_bytes_under, save_json
+# result_store는 저장 함수와 함께 실행 폴더의 ID·파일 이름 규칙을 정의한다. 읽는 쪽 모듈도 같은 정의를 쓴다.
+from .result_store import (PAGE_NUMBERING, SELECTION_FILE, SOURCE_PDF_FILE, create_output_directory,
+                           document_id, document_path, page_identifier, page_stem, save_bytes, save_bytes_under,
+                           save_json)
 # 재개 모듈: 재개 세션을 받으면 끝난 문서·페이지를 재사용한다. ResumeError는 재개 조건 위반이다.
 from .resume import ResumeError
 
+# 인자를 직접 지정하는 실행의 기본값이다. main.py는 configs/parsing_run.json의 값을 넘긴다.
+# 경로는 이 파일 위치 기준이라 실행 위치가 달라도 같은 폴더를 가리킨다. 실제 적용 값은 run.json에 남는다.
+PROJECT_ROOT = Path(__file__).resolve().parents[1]
+DEFAULT_SELECTION = PROJECT_ROOT / "configs" / "selection.json"
+DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "outputs"
+# 별도 장치 없이 실행할 수 있는 값으로 시작한다. 속도나 품질을 비교해 고른 값이 아니다.
+DEFAULT_DEVICE = "cpu"
+# 전달받은 개인 컨테이너의 4코어에 맞춘 시작값이다. 서버 전체의 코어 수를 뜻하지 않는다.
+# 두 어댑터는 기본값 없이 이 값을 인자로 받는다.
+DEFAULT_CPU_THREADS = 4
+# PDF 1포인트를 2픽셀로 렌더링하는 시작값이다. 최적 품질로 실측한 값이 아니며
+# 작은 수식은 높은 DPI와 비용을 비교해야 한다.
+DEFAULT_DPI = 144
+# HTTP 연결·읽기 대기 초다. 총 다운로드 시간 제한이 아니며 실측해 고른 값이 아니다.
+DEFAULT_HTTP_TIMEOUT_SECONDS = 30
+# 버전을 기록할 파싱 의존성이다. CPU·GPU 빌드 중 어느 쪽이 설치됐는지도 구분한다.
+# 실행 환경마다 달라지는 값이 아니라 무엇을 기록할지의 정의다. run.json과 실험 기록(experiment.json)이
+# 같은 목록을 쓰도록 이 정의 하나만 두고, experiments.parsing_stage·resume_stage가 기록기에 넘긴다.
+ENVIRONMENT_PACKAGES = ("paddleocr", "paddlex", "paddlepaddle", "paddlepaddle-gpu",
+                        "PyMuPDF", "numpy", "pillow", "psutil")
 # 실행 폴더 이름의 UTC 직렬화 형식이다. 실제 상위 폴더·파서는 설정이나 CLI에서 받는다.
 RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
 
@@ -72,7 +95,7 @@
     cli.add_argument(
         "--selection",
         type=Path,
-        default=Path("configs/selection.json"),
+        default=DEFAULT_SELECTION,
         help="PDF 뷰어 기준 1부터 시작하는 페이지 선택 목록",
     )
     source = cli.add_mutually_exclusive_group(required=True)
@@ -86,17 +109,14 @@
         default="vl",
         help="vl: PaddleOCR-VL, structure: PP-StructureV3",
     )
-    cli.add_argument("--device", default="cpu", help="예: cpu 또는 gpu:0")
-    cli.add_argument("--cpu-threads", type=positive_int, default=4)
-
-    # 144 DPI는 PDF 1포인트를 2픽셀로 렌더링하는 시작값이다.
-    # 최적 품질로 실측한 값이 아니며 작은 수식은 높은 DPI와 비용을 비교해야 한다.
-    cli.add_argument("--dpi", type=positive_int, default=144)
+    cli.add_argument("--device", default=DEFAULT_DEVICE, help="예: cpu 또는 gpu:0")
+    cli.add_argument("--cpu-threads", type=positive_int, default=DEFAULT_CPU_THREADS)
+    cli.add_argument("--dpi", type=positive_int, default=DEFAULT_DPI)
     cli.add_argument("--formula-model", help="structure 경로에서 사용할 수식 모델 ID")
     cli.add_argument(
         "--timeout",
         type=float,
-        default=30,
+        default=DEFAULT_HTTP_TIMEOUT_SECONDS,
         help="HTTP 연결·읽기 대기 초. 총 다운로드 시간 제한은 아님",
     )
     cli.add_argument(
@@ -118,7 +138,7 @@
         cli.error("--device에는 비어 있지 않은 장치를 지정해야 합니다.")
     if args.output_dir is None:
         # 마이크로초를 포함하되 충돌하면 덮어쓰지 않고 실패한다.
-        args.output_dir = new_output_directory(Path("outputs"), args.parser)
+        args.output_dir = new_output_directory(DEFAULT_OUTPUT_ROOT, args.parser)
 
 
 def arguments(argv: list[str] | None = None) -> argparse.Namespace:
@@ -155,16 +175,7 @@
 def environment_record() -> dict:
     """모델을 import하지 않고 설치 버전과 실제 실행 환경을 조회한다."""
     packages = {}
-    for name in (
-        "paddleocr",
-        "paddlex",
-        "paddlepaddle",
-        "paddlepaddle-gpu",
-        "PyMuPDF",
-        "numpy",
-        "pillow",
-        "psutil",
-    ):
+    for name in ENVIRONMENT_PACKAGES:
         try:
             packages[name] = version(name)
         except PackageNotFoundError:
@@ -217,7 +228,7 @@
 
     recorder = context.recorder
     page_id = record["page_id"]
-    stem = f"page_{number:05d}"
+    stem = page_stem(number)
     image_artifact = None
     page_stage = "page_validation"
     # image·png는 이 함수의 지역 변수라 기록에 들어가지 않고, 반환과 함께 참조가 사라진다.
@@ -233,7 +244,7 @@
         if png is not None:
             save_bytes(context.folder / f"{stem}.png", png)
             record["page_image"] = {
-                "path": f"documents/{context.doc_id}/{stem}.png",
+                "path": document_path(context.doc_id, f"{stem}.png"),
                 "sha256": digest(png),
             }
             if recorder:
@@ -267,7 +278,7 @@
             page_stage = "result_image_save"
             for reference, data in sorted(image_bytes.items()):
                 path = save_bytes_under(context.folder / stem, reference, data)
-                relative = f"documents/{context.doc_id}/{stem}/{reference}"
+                relative = document_path(context.doc_id, f"{stem}/{reference}")
                 parsed["result_images"]["items"].append(
                     {"reference": reference, "path": relative, "sha256": digest(data)})
                 if recorder:
@@ -301,7 +312,7 @@
 def add_page_review(context: DocumentContext, number: int, document, review, record: dict) -> None:
     """원본 페이지 복사본에 bbox를 표시해 검토 PDF에 추가하고, 실패를 페이지 상태에 반영한다."""
     from .pdf_parser import error_info
-    from .review_pdf import add_review_page
+    from .review_pdf import add_review_page, pixel_size_points
 
     try:
         record["review"] = add_review_page(
@@ -316,7 +327,9 @@
                 # 빈 목록을 넘겨 원본 복사본과 실패 상태만 남긴다.
                 "blocks": record.get("parsing", {}).get("blocks", []),
             },
-            f"documents/{context.doc_id}/page_{number:05d}.json",
+            document_path(context.doc_id, f"{page_stem(number)}.json"),
+            # 렌더링 1픽셀의 PDF 크기를 경계 허용 오차로 쓴다. 고정값이 아니라 이 페이지의 행렬에서 계산한다.
+            boundary_tolerance_points=pixel_size_points((record.get("render") or {}).get("pixel_to_pdf_matrix")),
         )
         record["review"]["path"] = context.review_pdf
         if (
@@ -333,12 +346,12 @@
     """한 페이지를 처리한다. 실패는 record에 남기며 다음 페이지 처리를 막지 않는다."""
     started = perf_counter()
     record = {
-        "page_id": f"{context.doc_id}:p{number}",
+        "page_id": page_identifier(context.doc_id, number),
         "id_origin": "project_generated",
         "document_id": context.doc_id,
         "document_name": context.name,
         "page_number": number,
-        "page_numbering": "pdf_viewer_1_based",
+        "page_numbering": PAGE_NUMBERING,
         "page_index": number - 1,
         "source_sha256": context.source_sha256,
         "status": "failed",
@@ -360,7 +373,7 @@
     from .model_result import json_builtin
 
     recorder = context.recorder
-    stem = f"page_{number:05d}"
+    stem = page_stem(number)
     if recorder:
         record["experiment"] = {"run_id": recorder.run_id, "stage_run_id": recorder.stage_id}
     save_json(context.folder / f"{stem}.json", diagnostic_clean(json_builtin(record), recorder.secrets if recorder else ()))
@@ -371,7 +384,7 @@
         "page_number": number,
         "page_id": record["page_id"],
         "status": record["status"],
-        "json_path": f"documents/{context.doc_id}/{stem}.json",
+        "json_path": document_path(context.doc_id, f"{stem}.json"),
         "native_status": record.get("native", {}).get("status"),
         "parser_status": record.get("parsing", {}).get("status"),
     }
@@ -401,8 +414,8 @@
     name = item["document_name"]
     # 경로명은 문서명 해시 전체를 쓴다. 파일명에 OS 예약문자·긴 이름이 있어도
     # 안전하게 저장하며 이름의 해시와 원본 bytes의 해시는 별개 필드로 기록한다.
-    doc_id = digest(name.encode("utf-8"))
-    folder = root / "documents" / doc_id
+    doc_id = document_id(name)
+    folder = root / document_path(doc_id)
     report = None
     if resume is not None:
         # document.json까지 저장된 문서는 검증 후 그대로 쓴다. 손상되면 ResumeError로 실행을 멈춘다.
@@ -425,11 +438,11 @@
     try:
         data = read_source(entry, args, recorder)
         entry["source_sha256"] = digest(data)
-        entry["source_pdf"] = f"documents/{doc_id}/source.pdf"
+        entry["source_pdf"] = document_path(doc_id, SOURCE_PDF_FILE)
         # 재개 중 원본 사본이 이미 있으면 해시만 대조하고 새로 저장하지 않는다.
         if resume is None or not resume.check_source(folder, entry["source_sha256"], name):
-            save_bytes(folder / "source.pdf", data)
-        source_artifact = (recorder.artifact(folder / "source.pdf", "source_pdf", source_sha256=entry["source_sha256"])
+            save_bytes(folder / SOURCE_PDF_FILE, data)
+        source_artifact = (recorder.artifact(folder / SOURCE_PDF_FILE, "source_pdf", source_sha256=entry["source_sha256"])
                            if recorder else None)
 
         stage = "open_pdf"
@@ -443,7 +456,7 @@
                 else sorted(item["page_numbers"])
             )
             entry["requested_page_numbers"] = page_numbers
-            entry["review_pdf"] = f"documents/{doc_id}/review_{args.parser}.pdf"
+            entry["review_pdf"] = document_path(doc_id, f"review_{args.parser}.pdf")
             context = DocumentContext(args, adapter, parser, recorder, predict_overrides, folder, doc_id, name,
                                       entry["source_sha256"], source_artifact, entry["review_pdf"])
 
@@ -534,7 +547,7 @@
     root = args.output_dir
     if resume is None:
         create_output_directory(root)
-        save_json(root / "selection.json", selection)
+        save_json(root / SELECTION_FILE, selection)
     started = perf_counter()
     metadata = {
         "schema_version": "project.parsing.v1",

```

### parsing/structure_parser.py

changed / verified

```diff
--- before/parsing/structure_parser.py
+++ after/parsing/structure_parser.py
@@ -6,6 +6,7 @@
 모델 초기화 시 다운로드와 캐시 생성이 발생할 수 있다.
 생성자 설정은 parser_options(), 페이지별 predict 설정은 predict_options()가 정하며
 run.py는 같은 함수의 반환값을 run.json에 기록한다.
+`project_`로 시작하는 옵션은 PaddleOCR 생성자 옵션이 아니라 이 모듈이 모델 로딩 뒤 적용하는 프로젝트 보정이다.
 
 옵션 근거는 설치된 PaddleOCR 3.7.0의 PPStructureV3 생성자와 predict다.
 https://github.com/PaddlePaddle/PaddleOCR/blob/v3.7.0/paddleocr/_pipelines/pp_structurev3.py
@@ -17,12 +18,18 @@
 # NumPy(별칭 np)는 PDF 렌더링에서 받은 uint8 BGR 배열의 타입을 표현한다.
 import numpy as np
 
+# 프로젝트 보정 옵션의 키 접두사와 표 입력 이미지 선택지다(P-13).
+# "library_default": 라이브러리 그대로, 수식 영역을 흰색으로 칠한 페이지로 표를 인식한다.
+# "restore_formula_regions": 수식 영역을 칠하기 전 픽셀로 되돌린 사본으로 표를 인식한다.
+PROJECT_OPTION_PREFIX = "project_"
+TABLE_INPUT_MODES = ("library_default", "restore_formula_regions")
+
 # 내부 결과 모듈은 JSON 변환·영역 검증·오류·시간 기록을 맡는다.
 # VL과 같은 형식으로 저장하되 source와 요소 ID 접두사는 구분한다.
 from .model_result import predict_page
 
 
-def parser_options(device: str, formula_model: str, cpu_threads: int = 4, *, overrides: dict | None = None) -> dict:
+def parser_options(device: str, formula_model: str, cpu_threads: int, *, overrides: dict | None = None) -> dict:
     """모델을 로딩하지 않고 실제 초기화와 실행 기록에 쓸 설정을 반환한다."""
     if not isinstance(device, str) or not device.strip():
         raise ValueError("device에 실행 장치를 지정해야 합니다.")
@@ -35,7 +42,7 @@
         # PaddlePaddle 실행 경로다. 프레임워크 이름을 인식 품질의 근거로 삼지 않는다.
         "engine": "paddle",
         "device": device,
-        # 개인 컨테이너의 4코어를 초기 기준으로 삼으며 CLI에서 변경할 수 있다.
+        # 기본값은 run.py의 DEFAULT_CPU_THREADS가 정하며 CLI·실행 설정으로 바꿀 수 있다.
         "cpu_threads": cpu_threads,
         # Windows·PaddlePaddle 3.3.1·PaddleX 3.7.2의 실제 페이지 추론에서
         # oneDNN 경로가 pir::ArrayAttribute<pir::DoubleAttribute> 오류로 실패했다.
@@ -68,6 +75,13 @@
         # 원본 라벨·내용을 비교할 수 있도록 추가 서식화와 Markdown 라벨 제외를 끈다.
         "format_block_content": False,
         "markdown_ignore_labels": [],
+        # 프로젝트 보정(P-13): 라이브러리는 수식 인식 뒤 페이지 이미지의 수식 영역을 흰색(255)으로 칠하고,
+        # 그 이미지로 OCR과 표 인식을 한 다음에야 원래 픽셀로 되돌린다(layout_parsing/pipeline_v2.py:1102-1105, 1297-1301).
+        # 표 머리글에 수식(ℓ1, AP50 등)이 있으면 표 구조 모델이 머리글 절반이 빈 이미지를 본다.
+        # DETR p13 Table 4는 칠하지 않으면 머리글이 원본대로 10칸이 됐다(docs/parsing/log/2026-11-13_structure.md 5.3절).
+        # 2026-11-15 결정: 표 인식에만 칠하기 전 이미지를 넣는다. OCR은 그대로 칠한 이미지를 써서 수식 글자를
+        # 두 번 읽지 않고, 표 칸에 넣는 글자 후보(OCR 줄 + $수식$)도 라이브러리 그대로다.
+        "project_table_input_image": "restore_formula_regions",
     }
     options.update(deepcopy(overrides or {}))
     return options
@@ -81,13 +95,75 @@
     return {}
 
 
-def build_parser(device: str, formula_model: str, cpu_threads: int = 4, *, overrides: dict | None = None):
-    """명시한 설정으로 모델을 로딩한다. 초기화 실패는 실행부에 전달한다."""
+class _Delegate:
+    """하위 파이프라인 객체를 감싸 호출만 바꾸고 나머지 속성은 원래 객체에서 읽는다.
+
+    실행 기록(experiments)이 formula_recognition_pipeline.formula_rec_model 같은 속성 경로로 모델 정보를 읽으므로
+    함수로 바꿔 끼우면 그 경로가 끊긴다. __getattr__은 이 객체에 없는 속성을 원래 객체로 넘긴다.
+    """
+
+    def __init__(self, wrapped, call):
+        self._wrapped = wrapped
+        self._call = call
+
+    def __call__(self, *args, **kwargs):
+        return self._call(self._wrapped, *args, **kwargs)
+
+    def __getattr__(self, name):
+        return getattr(self._wrapped, name)
+
+
+def apply_table_input_image(parser, mode: str) -> None:
+    """표 인식 하위 파이프라인이 수식을 칠하기 전 페이지 사본을 받게 한다. library_default면 바꾸지 않는다.
+
+    수식 인식이 불릴 때(아직 칠하기 전) 입력 페이지의 사본을 객체 id로 보관하고, 표 인식이 같은 페이지
+    배열로 불리면 그 사본을 대신 넘긴다. 수식 인식을 끄면 보관한 것이 없어 라이브러리 동작 그대로다.
+    """
+    if mode not in TABLE_INPUT_MODES:
+        raise ValueError(f"project_table_input_image는 {TABLE_INPUT_MODES} 중 하나여야 합니다.")
+    if mode == "library_default":
+        return
+    # 경로: PPStructureV3.paddlex_pipeline(병렬 래퍼)._pipeline(LayoutParsingPipelineV2).
+    # 파이프라인은 self.formula_recognition_pipeline(images, ...)와 self.table_recognition_pipeline(image, ...)를 부른다.
+    # 경로가 없으면 버전이 바뀐 것이므로 보정 없이 실행하지 않고 멈춘다.
+    try:
+        pipeline = parser.paddlex_pipeline._pipeline
+        formula, table = pipeline.formula_recognition_pipeline, pipeline.table_recognition_pipeline
+    except AttributeError as exc:
+        raise RuntimeError("수식·표 인식 하위 파이프라인 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc
+    unpainted = {}
+
+    def formula_call(original, images, *args, **kwargs):
+        # 페이지 묶음마다 새로 채운다. 이전 페이지 사본이 메모리를 잡거나 재사용된 id와 섞이지 않게 한다.
+        unpainted.clear()
+        for image in images:
+            if isinstance(image, np.ndarray):
+                unpainted[id(image)] = image.copy()
+        return original(images, *args, **kwargs)
+
+    def table_call(original, image, *args, **kwargs):
+        return original(unpainted.get(id(image), image), *args, **kwargs)
+
+    pipeline.formula_recognition_pipeline = _Delegate(formula, formula_call)
+    pipeline.table_recognition_pipeline = _Delegate(table, table_call)
+
+
+def build_parser(device: str, formula_model: str, cpu_threads: int, *, overrides: dict | None = None):
+    """명시한 설정으로 모델을 로딩하고 프로젝트 보정을 적용한다. 초기화 실패는 실행부에 전달한다."""
+    options = parser_options(device, formula_model, cpu_threads, overrides=overrides)
+    library = {k: v for k, v in options.items() if not k.startswith(PROJECT_OPTION_PREFIX)}
+    project = {k: v for k, v in options.items() if k.startswith(PROJECT_OPTION_PREFIX)}
+    unknown = set(project) - {"project_table_input_image"}
+    if unknown:
+        raise ValueError(f"알 수 없는 프로젝트 보정 옵션입니다: {sorted(unknown)}")
+
     # PaddleOCR의 PPStructureV3는 레이아웃·OCR·표·수식 모델을 연결한다.
     # 지연 import로 도움말·설정 조회만으로 모델을 로딩하지 않게 한다.
     from paddleocr import PPStructureV3
 
-    return PPStructureV3(**parser_options(device, formula_model, cpu_threads, overrides=overrides))
+    parser = PPStructureV3(**library)
+    apply_table_input_image(parser, project["project_table_input_image"])
+    return parser
 
 
 def parse_image(parser, image: np.ndarray, page_id: str, *, predict_overrides: dict | None = None) -> dict:

```

### parsing/table_resplit.py

added / verified

```diff
--- before/parsing/table_resplit.py
+++ after/parsing/table_resplit.py
@@ -0,0 +1,238 @@
+"""Structure 실행에서 표 구조 토큰 상한에 닿은 표만 가로로 나눠 다시 인식하고 행을 이어 붙이는 후처리 단계다(P-12).
+
+전체 위치: PDF → 파싱(outputs/parsing_structure_*) → 표 재분할〔현재〕(outputs/table_resplit_structure_*) → 청킹
+입력: configs/table_resplit.json(입력 실행·분할 수·흰 띠 기준·표 인식 옵션), 입력 실행의 run.json(파서 설정)·
+      페이지 JSON·페이지 PNG.
+출력: 새 폴더 outputs/table_resplit_structure_<UTC 시각>/
+  run.json      설정 내용·해시, 입력 실행 run.json 해시, 코드 해시
+  blocks.jsonl  대상 표마다 한 줄. 파생 보정(enrich.py)과 같은 replace 형식이라 청킹이 enrichment_runs로 읽는다.
+  summary.json  대상·채택 수와 분할별 결과
+
+왜 필요한가(docs/parsing/log/2026-11-13_structure.md 5.2절)
+- 표 구조 모델(SLANet_plus·SLANeXt_wired)은 구조 토큰을 501개까지만 낸다. 상한은 내보낸 모델 그래프에 고정돼 바꿀 수 없다.
+- 상한에 닿은 RAG p6 표는 63행에서 잘렸고 남은 글자가 마지막 칸에 몰렸다. 표를 3조각으로 나눠 다시 인식하자 72행이 됐다.
+
+처리
+1. 규칙 검사(quality_checks)가 table_structure_limit 신호를 낸 표만 대상이다.
+2. 저장된 페이지 PNG에서 표 영역을 자르고, 표 너비 전체가 흰색인 가로 띠를 분할 후보로 찾는다.
+3. 조각 수 2..max_pieces마다 높이를 고르게 나누는 띠에서 자르고, 파싱 때와 같은 Structure 파서의 OCR·표 인식
+   하위 파이프라인으로 조각마다 인식한다. 조각의 행을 순서대로 이어 하나의 표로 만든다.
+4. 채택 후보: 모든 조각의 구조 토큰이 상한 미만이고, 이은 표의 빈 자리(unfilled_slots)가 0이며, 행 수가 텍스트층 줄 수를
+   넘지 않는다(텍스트층이 있을 때). 후보 중 행이 가장 많은 분할을 고르고, 같으면 조각이 적은 쪽을 고른다.
+   행이 많을수록 여러 행이 한 칸에 몰리지 않았다는 뜻이고, 텍스트층 줄 수는 행을 잘못 쪼갠 경우를 막는 상한이다.
+원래 페이지 JSON은 읽기만 한다. 실행 부작용: Structure 모델 로딩과 조각당 수십 초의 CPU 추론.
+"""
+
+# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, json은 JSONL, re는 표 행 추출, Path는 경로, perf_counter는 시간이다.
+import argparse
+from datetime import datetime, timezone
+import json
+from pathlib import Path
+import re
+from time import perf_counter
+
+# 외부 라이브러리: numpy는 흰 띠 계산과 모델 입력 배열, PIL(Pillow)은 저장된 페이지 PNG 읽기다.
+import numpy as np
+from PIL import Image
+
+# 내부 모듈: common은 JSON·해시, pdf_source·result_store는 선정 목록과 실행 폴더 규칙, quality_checks는 대상 신호·표 격자·구조 토큰,
+# text_layer는 텍스트층 줄 수, structure_parser는 파싱 때와 같은 설정으로 Structure 파서를 만든다.
+import common
+from common.files import digest, file_hash, read_json, write_json
+from .pdf_source import load_selection
+from .result_store import SELECTION_FILE, document_id, document_path, page_stem
+from .quality_checks import LIMITS, TableGrid, inspect_page, structure_token_count
+from . import text_layer
+
+DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "table_resplit.json"
+CONFIG_SCHEMA = "project.table_resplit.v1"
+CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "device", "cpu_threads", "max_pieces",
+                           "white_threshold", "min_band_pixels", "table_options"})
+SUPPORTED_SOURCE = "pp_structure_v3"
+RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
+RUN_FILE, BLOCKS_FILE, SUMMARY_FILE = "run.json", "blocks.jsonl", "summary.json"
+ROW = re.compile(r"<tr\b.*?</tr>", re.IGNORECASE | re.DOTALL)
+
+
+def load_config(path: Path) -> tuple[dict, dict]:
+    path = Path(path).resolve()
+    config = read_json(path)
+    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
+        raise ValueError(f"표 재분할 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
+    for key in ("cpu_threads", "max_pieces", "min_band_pixels"):
+        if type(config[key]) is not int or config[key] < 1:
+            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
+    if config["max_pieces"] < 2:
+        raise ValueError("max_pieces는 2 이상이어야 합니다.")
+    base = path.parent
+    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
+    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}
+
+
+def white_bands(gray: np.ndarray, threshold: int, min_height: int) -> list[int]:
+    """표 너비 전체가 threshold 이상(흰색)인 가로 띠의 가운데 행 번호다. 위·아래 끝에 붙은 띠는 뺀다."""
+    white = (gray >= threshold).all(axis=1)
+    centers, start = [], None
+    for y, is_white in enumerate(list(white) + [False]):
+        if is_white and start is None:
+            start = y
+        elif not is_white and start is not None:
+            if y - start >= min_height and start > 0 and y < len(white):
+                centers.append((start + y - 1) // 2)
+            start = None
+    return centers
+
+
+def choose_cuts(bands: list[int], height: int, pieces: int) -> list[int] | None:
+    """높이를 pieces 등분하는 위치에 가장 가까운 흰 띠를 고른다. 서로 다른 띠가 모자라면 None이다."""
+    cuts = []
+    for k in range(1, pieces):
+        target = height * k / pieces
+        options = [b for b in bands if b not in cuts and (not cuts or b > cuts[-1])]
+        if not options:
+            return None
+        cuts.append(min(options, key=lambda b: abs(b - target)))
+    return cuts
+
+
+def merge_rows(htmls: list[str]) -> str:
+    """조각 표의 행(<tr>)을 순서대로 이어 하나의 표 HTML로 만든다. 파이프라인 출력과 같은 바깥 태그를 쓴다."""
+    rows = [row for html in htmls for row in ROW.findall(html)]
+    return "<html><body><table>" + "".join(rows) + "</table></body></html>"
+
+
+def recognize_piece(pipeline, piece_bgr: np.ndarray, options: dict) -> str:
+    """조각 하나를 파싱 때와 같은 OCR·표 인식 하위 파이프라인으로 인식해 표 HTML을 돌려준다."""
+    ocr = list(pipeline.general_ocr_pipeline([piece_bgr]))[0]
+    result = list(pipeline.table_recognition_pipeline(
+        piece_bgr, use_doc_orientation_classify=False, use_doc_unwarping=False, use_layout_detection=False,
+        use_ocr_model=False, overall_ocr_res=ocr, **options))[0]
+    tables = result["table_res_list"]
+    return tables[0]["pred_html"] if tables else ""
+
+
+def find_targets(input_run: Path) -> list[tuple[Path, dict, dict]]:
+    """table_structure_limit 신호가 난 Structure 표 블록이다. 반환: [(페이지 경로, 페이지 기록, 블록)]."""
+    selection = load_selection(input_run / SELECTION_FILE)
+    targets = []
+    for item in selection["documents"]:
+        doc_id = document_id(item["document_name"])
+        for number in sorted(item["page_numbers"]):
+            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
+            if not path.is_file():
+                continue
+            record = read_json(path)
+            if (record.get("parsing") or {}).get("source") != SUPPORTED_SOURCE:
+                continue
+            limited = {f["element_id"] for f in inspect_page(record)["findings"] if f["rule"] == "table_structure_limit"}
+            targets += [(path, record, b) for b in record["parsing"]["blocks"] if b["element_id"] in limited]
+    return targets
+
+
+def resplit(input_run: Path, config: dict, context: dict, pipeline) -> dict:
+    started = perf_counter()
+    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
+    output = context["paths"]["output_root"] / f"table_resplit_structure_{stamp}"
+    output.mkdir(parents=True, exist_ok=False)
+    root = Path(__file__).resolve().parents[1]
+    code = [Path(__file__), Path(__file__).parent / "quality_checks.py", Path(__file__).parent / "text_layer.py",
+            Path(__file__).parent / "structure_parser.py"] + sorted(Path(common.__file__).parent.glob("*.py"))
+    write_json(output / RUN_FILE, {
+        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
+        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
+        "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE),
+        "code_sha256": {p.relative_to(root).as_posix(): file_hash(p) for p in code}})
+    rows, attempts_summary = [], []
+    for path, record, block in find_targets(input_run):
+        image = np.array(Image.open(input_run / record["page_image"]["path"]).convert("RGB"))
+        x0, y0, x1, y1 = (int(round(v)) for v in block["bbox_image_pixels"])
+        # 파싱 단계는 BGR 배열을 넘긴다(pdf_parser.prepare_page). 같은 입력을 만들려고 채널을 뒤집는다.
+        crop = image[y0:y1, x0:x1][..., ::-1].copy()
+        gray = crop.mean(axis=2)
+        bands = white_bands(gray, config["white_threshold"], config["min_band_pixels"])
+        layer_rows = None
+        if text_layer.has_text_layer(record):
+            words = [w for w in text_layer.text_words(record) if text_layer.center_inside(w["bbox"], block["bbox_pdf_points"])]
+            layer_rows = len(text_layer.group_rows(words, LIMITS["table_row_y_tolerance"])) if words else None
+        tried = []
+        for pieces in range(2, config["max_pieces"] + 1):
+            cuts = choose_cuts(bands, crop.shape[0], pieces)
+            if cuts is None:
+                tried.append({"pieces": pieces, "skipped": "not_enough_white_bands"})
+                continue
+            edges = [0, *cuts, crop.shape[0]]
+            began = perf_counter()
+            htmls = [recognize_piece(pipeline, crop[a:b].copy(), config["table_options"]) for a, b in zip(edges, edges[1:])]
+            merged = merge_rows(htmls)
+            tokens = [structure_token_count(h) for h in htmls]
+            try:
+                grid = TableGrid().measure(merged)
+            except ValueError as exc:
+                grid = {"error": str(exc)}
+            ok = (all(t < LIMITS["table_structure_tokens"] for t in tokens) and grid.get("unfilled_slots") == 0
+                  and (layer_rows is None or grid.get("rows", 0) <= layer_rows))
+            tried.append({"pieces": pieces, "cuts": cuts, "structure_tokens": tokens, "grid": grid, "candidate": ok,
+                          "seconds": perf_counter() - began, "content": merged})
+            print(json.dumps({"element_id": block["element_id"], "pieces": pieces, "tokens": tokens, "grid": grid,
+                              "candidate": ok}, ensure_ascii=False), flush=True)
+        candidates = [t for t in tried if t.get("candidate")]
+        best = max(candidates, key=lambda t: (t["grid"]["rows"], -t["pieces"]), default=None)
+        attempts_summary.append({"element_id": block["element_id"], "text_layer_rows": layer_rows,
+                                 "original_grid": TableGrid().measure(block["content"]),
+                                 "tried": [{k: v for k, v in t.items() if k != "content"} for t in tried],
+                                 "chosen_pieces": best["pieces"] if best else None})
+        if best is None:
+            continue
+        rows.append({"page_id": record["page_id"], "page_json": path.relative_to(input_run).as_posix(),
+                     "page_json_sha256": file_hash(path), "id_origin": "project_generated", "kind": "replace",
+                     "rule": "table_resplit", "element_id": block["element_id"], "label": "table",
+                     "content": best["content"], "content_sha256": digest(best["content"].encode("utf-8")),
+                     "content_origin": "table_resplit_rerecognized",
+                     "original_content_sha256": digest(block["content"].encode("utf-8")),
+                     "evidence": {"pieces": best["pieces"], "cuts_pixels": best["cuts"],
+                                  "structure_tokens": best["structure_tokens"], "grid": best["grid"],
+                                  "text_layer_rows": layer_rows}})
+    with (output / BLOCKS_FILE).open("x", encoding="utf-8") as stream:
+        for row in rows:
+            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
+    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
+               "output_dir": str(output), "targets": len(attempts_summary), "accepted": len(rows),
+               "tables": attempts_summary, "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
+               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
+    write_json(output / SUMMARY_FILE, summary)
+    return summary
+
+
+def main(argv: list[str] | None = None) -> int:
+    cli = argparse.ArgumentParser(description="구조 토큰 상한에 닿은 Structure 표의 분할 재인식")
+    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="표 재분할 설정 JSON")
+    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 Structure 파싱 실행 폴더")
+    cli.add_argument("--check", action="store_true", help="대상 표만 출력. 모델 로딩·파일 생성 없음")
+    options = cli.parse_args(argv)
+    try:
+        config, context = load_config(options.config)
+        if options.input_run:
+            context["paths"]["input_run"] = options.input_run.resolve()
+            config = {**config, "input_run": str(context["paths"]["input_run"])}
+        input_run = context["paths"]["input_run"]
+        run = read_json(input_run / RUN_FILE)
+        if run.get("parser") != "structure":
+            raise ValueError(f"Structure 파싱 실행만 처리합니다(입력 parser={run.get('parser')!r}).")
+        if options.check:
+            print(json.dumps({"status": "configuration_valid",
+                              "targets": [b["element_id"] for _, _, b in find_targets(input_run)]}, ensure_ascii=False))
+            return 0
+        # 파싱 실행에 기록된 생성자 설정 그대로 파서를 만든다. 프로젝트 보정(project_*)도 같이 적용된다.
+        from .structure_parser import build_parser
+        recorded = run["parser_options"]
+        parser = build_parser(config["device"], recorded["formula_recognition_model_name"], config["cpu_threads"],
+                              overrides={k: v for k, v in recorded.items() if k not in ("device", "cpu_threads")})
+        summary = resplit(input_run, config, context, parser.paddlex_pipeline._pipeline)
+        print(json.dumps({k: summary[k] for k in ("output_dir", "targets", "accepted")}, ensure_ascii=False))
+        return 0
+    except (OSError, ValueError, TypeError, KeyError) as exc:
+        cli.exit(2, f"표 재분할 실패: {exc}\n")
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())

```

### parsing/text_layer.py

added / unavailable

수집이 보류되거나 실패한 소스
### parsing/validate_run.py

changed / verified

```diff
--- before/parsing/validate_run.py
+++ after/parsing/validate_run.py
@@ -1,6 +1,8 @@
 """
 기존 파싱 실행 폴더를 읽고 품질 검사 보고서를 만드는 실행 모듈이다.
-선정 목록의 문서·페이지만 읽어 3M의 과거 7페이지가 섞이는 일을 피한다.
+선정 목록의 문서·페이지만 읽는다. 목록을 지정하지 않으면 실행 폴더에 저장된 selection.json,
+즉 그 실행이 실제로 쓴 목록을 쓴다. 다른 목록을 지정하면 저장된 목록과의 차이를 요약에 남겨,
+검사 범위가 실행과 달라졌는데도 드러나지 않는 일을 막는다.
 기본 실행은 콘솔 출력만 한다. --output 지정 시 입력 실행 폴더 밖에 새 JSON 하나를 만든다.
 모델 로딩·설치·네트워크 호출·기존 파일 덮어쓰기를 하지 않는다.
 
@@ -8,12 +10,11 @@
 대조하며, 이 경우 사본의 무결성만 확인하고 원래 배포 파일과 같은지는 확인하지 않는다.
 """
 
-# 표준 라이브러리: argparse는 CLI, json은 보고서, hashlib는 문서명 ID를 처리한다.
+# 표준 라이브러리: argparse는 CLI, json은 보고서를 처리한다.
 # re는 블록 내용의 <img src> 참조를 찾고, sys는 실행 환경, Counter는 요약,
 # datetime은 UTC 실행 시각을 기록한다.
 # Path는 경로·파일 접근을, perf_counter는 검사 소요 시간 측정을 맡는다.
 import argparse
-import hashlib
 import json
 import re
 import sys
@@ -26,6 +27,11 @@
 from common import files as common_files
 from common.files import file_hash, read_json
 from .quality_checks import LIMITS, RULE_VERSION, inspect_page, review_status
+# pdf_source는 선정 목록의 필드·번호 기준 검증을, result_store는 실행 폴더의 ID·파일 이름 규칙을 맡는다.
+from . import pdf_source, result_store
+from .pdf_source import load_selection
+from .result_store import (PAGE_NUMBERING, SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path,
+                           page_identifier, page_stem)
 
 # 모델 출력 HTML의 그림 참조다. 속성 순서와 따옴표 종류만 허용 범위로 둔다.
 # PaddleX 출력에는 alt="Image"" 같은 깨진 속성이 있어 src 값만 읽는다.
@@ -67,8 +73,32 @@
     return findings
 
 
+def selection_pages(selection):
+    """선정 목록의 (문서명, 페이지) 집합이다. 문서·페이지 순서와 JSON 공백 차이는 무시한다."""
+    return {(item["document_name"], number) for item in selection["documents"]
+            for number in item["page_numbers"]}
+
+
+def compare_saved_selection(root, selection_path, selection):
+    """검사에 쓴 목록을 실행 당시 저장한 목록과 비교한다. 어느 쪽이 맞는지는 판정하지 않는다."""
+    saved_path = root / SELECTION_FILE
+    if Path(selection_path).resolve() == saved_path.resolve():
+        return {"status": "run_saved"}
+    if not saved_path.is_file():
+        return {"status": "no_saved_selection"}
+    try:
+        saved = selection_pages(load_selection(saved_path))
+    except (OSError, ValueError) as exc:
+        return {"status": "unreadable", "reason": str(exc)}
+    given = selection_pages(selection)
+    # 저장할 때 들여쓰기·키 순서가 바뀔 수 있어 파일 해시가 아닌 문서·페이지 내용으로 비교한다.
+    return {"status": "matched" if given == saved else "different",
+            "only_in_given": [list(page) for page in sorted(given - saved)],
+            "only_in_saved": [list(page) for page in sorted(saved - given)]}
+
+
 def inspect_run(root, selection_path, pdf_dir=None):
-    """현재 선정 목록을 기준으로 페이지를 검사하고 원본 참조·해시를 남긴다.
+    """지정한 선정 목록의 페이지를 검사하고 원본 참조·해시를 남긴다.
 
     pdf_dir가 None이면 실행 폴더의 documents/<문서 ID>/source.pdf 사본을 대조한다.
     """
@@ -77,7 +107,7 @@
     selection = read_json(selection_path)
     if not isinstance(selection, dict):
         raise ValueError("선정 목록은 객체여야 합니다.")
-    if selection.get("page_numbering") != "pdf_viewer_1_based":
+    if selection.get("page_numbering") != PAGE_NUMBERING:
         raise ValueError("선정 목록의 페이지 번호 기준을 확인해야 합니다.")
     documents = selection["documents"]
     if not isinstance(documents, list) or not documents:
@@ -97,9 +127,9 @@
                 or any(type(n) is not int or n < 1 for n in numbers)
                 or len(numbers) != len(set(numbers))):
             raise ValueError("페이지 번호에는 중복 없는 양의 정수가 필요합니다.")
-        doc_id = hashlib.sha256(name.encode("utf-8")).hexdigest()
+        doc_id = document_id(name)
         source_path = (pdf_dir / f"{name}.pdf" if pdf_dir is not None
-                       else root / "documents" / doc_id / "source.pdf")
+                       else root / document_path(doc_id, SOURCE_PDF_FILE))
         try:
             source_hash = file_hash(source_path)
             source_error = None
@@ -107,8 +137,8 @@
             source_hash, source_error = None, str(exc)
 
         for number in sorted(numbers):
-            path = root / "documents" / doc_id / f"page_{number:05d}.json"
-            page_id = f"{doc_id}:p{number}"
+            path = root / document_path(doc_id, f"{page_stem(number)}.json")
+            page_id = page_identifier(doc_id, number)
             report = {
                 "page_id": page_id, "processing_status": None,
                 "review_status": "needs_review", "block_count": None,
@@ -138,7 +168,7 @@
                 expected = {
                     "document_name": name, "document_id": doc_id,
                     "page_number": number, "page_id": page_id,
-                    "page_numbering": "pdf_viewer_1_based",
+                    "page_numbering": PAGE_NUMBERING,
                     "page_index": number - 1,
                 }
                 for key, value in expected.items():
@@ -194,6 +224,8 @@
         "source_reference": "pdf_directory" if pdf_dir is not None else "run_copy",
         "summary": {
             "page_count": len(results),
+            # run_saved는 실행 폴더의 목록으로 검사했다는 뜻이다. different면 검사 범위가 실행과 다르다.
+            "selection_check": compare_saved_selection(root, selection_path, selection),
             # 의심·확정 오류가 있는 페이지와 확인하지 못한 항목만 있는 페이지를 따로 센다.
             "pages_needing_review": statuses["needs_review"],
             "pages_unresolved": statuses["unresolved"],
@@ -207,7 +239,9 @@
 def main():
     cli = argparse.ArgumentParser(description="저장된 파싱 결과의 규칙 검사")
     cli.add_argument("--run-dir", type=Path, required=True)
-    cli.add_argument("--selection", type=Path, default=Path("configs/selection.json"))
+    # 기본값을 코드에 경로로 두지 않고, 실행 폴더에 저장된 그 실행의 목록을 쓴다.
+    cli.add_argument("--selection", type=Path,
+                     help="검사할 선정 목록. 생략 시 실행 폴더의 selection.json(실행 당시 목록)")
     # 원본 PDF 위치는 환경마다 다르므로 기본 경로를 두지 않는다. 생략하면 실행 폴더의 사본을 쓴다.
     cli.add_argument("--pdf-dir", type=Path, help="원본 PDF 폴더. 생략 시 실행 폴더의 source.pdf 사본과 대조")
     cli.add_argument("--output", type=Path)
@@ -215,9 +249,12 @@
     root = args.run_dir.resolve()
     if args.output and args.output.resolve().is_relative_to(root):
         cli.error("검사 보고서는 입력 실행 폴더 밖에 저장해야 합니다.")
+    selection_path = (args.selection or root / SELECTION_FILE).resolve()
+    if not selection_path.is_file():
+        cli.error(f"선정 목록이 없습니다: {selection_path}. 실행 폴더에 {SELECTION_FILE}이 없으면 --selection으로 지정하세요.")
     started = perf_counter()
     try:
-        report = inspect_run(root, args.selection.resolve(),
+        report = inspect_run(root, selection_path,
                              args.pdf_dir.resolve() if args.pdf_dir else None)
         report["checked_at_utc"] = datetime.now(timezone.utc).isoformat()
         report["python"] = sys.version
@@ -225,7 +262,7 @@
         report["code_sha256"] = {
             path.name: file_hash(path)
             for path in (Path(__file__), Path(__file__).with_name("quality_checks.py"),
-                         Path(common_files.__file__))
+                         Path(pdf_source.__file__), Path(result_store.__file__), Path(common_files.__file__))
         }
         serialized = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
         if args.output:

```

### parsing/vl_parser.py

changed / verified

```diff
--- before/parsing/vl_parser.py
+++ after/parsing/vl_parser.py
@@ -24,12 +24,19 @@
 # NumPy(별칭 np)는 pdf_parser.py가 만든 uint8 BGR 배열의 타입을 표현한다.
 import numpy as np
 
+# 프로젝트 보정 설정의 키 접두사다. 이 접두사가 붙은 키는 PaddleOCR 생성자 옵션이 아니라 이 모듈이 적용하는 보정이다.
+# parser_options()에 함께 두어 run.json 기록·실험 설정 덮어쓰기·재개 호환성 검사를 기존 경로 그대로 탄다.
+PROJECT_OPTION_PREFIX = "project_"
+# VLM 입력 채널 순서. "bgr"은 라이브러리 로컬 경로 그대로(페이지 BGR 배열에서 자른 블록을 변환 없이 넣음),
+# "rgb"는 넣기 직전에 채널을 뒤집는다.
+VLM_CHANNEL_ORDERS = ("bgr", "rgb")
+
 # 내부 결과 모듈: 모델 출력의 JSON 변환·영역 검증·실패 기록을 맡는다.
 # json_builtin도 이 모듈에서 가져올 수 있도록 기존 공개 이름을 유지한다.
 from .model_result import json_builtin, normalize_result_blocks, predict_page
 
 
-def parser_options(device: str, cpu_threads: int = 4, *, overrides: dict | None = None) -> dict:
+def parser_options(device: str, cpu_threads: int, *, overrides: dict | None = None) -> dict:
     """모델을 로딩하지 않고 초기화 설정을 구성한다. 실행 기록에도 사용한다."""
     if not isinstance(device, str) or not device.strip():
         raise ValueError("device에 'cpu', 'gpu:0' 등의 장치를 지정해야 합니다.")
@@ -46,8 +53,7 @@
         "engine": "paddle",
         "device": device,
 
-        # 전달받은 개인 컨테이너의 4코어에 맞춘 초기값이다.
-        # 전체 서버의 코어 수를 가정하지 않으며 CLI로 바꿀 수 있다.
+        # 기본값은 run.py의 DEFAULT_CPU_THREADS가 정하며 CLI·실행 설정으로 바꿀 수 있다.
         # 이 값 하나로 모든 라이브러리의 스레드 수가 제한되지는 않는다.
         "cpu_threads": cpu_threads,
 
@@ -118,6 +124,14 @@
         # 큐 비활성화의 품질·메모리·속도 이점은 측정하지 않았다. 전체 PDF 처리량이
         # 병목이면 다중 이미지 입력과 함께 큐 유무·최대 메모리를 통제 비교한다.
         "use_queues": False,
+
+        # 프로젝트 보정(P-05): PaddleX 3.7.2 로컬 경로는 BGR 페이지 배열에서 자른 블록을 채널 변환 없이
+        # VLM에 넣는다(paddleocr_vl/pipeline.py:301-353, doc_vlm/processors/common.py:447-464).
+        # 같은 라이브러리의 서버 경로(doc_vlm/predictor.py:485)와 모델 카드 예제는 RGB로 넣는다.
+        # 2026-11-15 결정: 공식 경로와 맞춰 RGB로 넣는다. 블록 실험에서 품질 영향의 방향이 일정하지 않았으므로
+        # (docs/parsing/log/2026-11-13_vl.md 2절) 이 설정으로 만든 27페이지 실행을 이전 BGR 실행과 비교해 판단한다.
+        # 레이아웃 검출 모델은 BGR 입력을 그대로 받는다. 바꾸는 것은 VLM 입력뿐이다.
+        "project_vlm_input_channel_order": "rgb",
     }
     # 기록 설정에서 받은 변경값을 실제 초기화와 manifest에 함께 사용한다.
     # 기존 기본값의 교체와 실험 설정의 추가를 구분한다.
@@ -138,15 +152,65 @@
     }
 
 
-def build_parser(device: str, cpu_threads: int = 4, *, overrides: dict | None = None):
-    """명시한 설정으로 모델을 한 번 로딩한다. 실패는 run.py에 전달한다."""
-    options = parser_options(device, cpu_threads, overrides=overrides)
+def split_project_options(options: dict) -> tuple[dict, dict]:
+    """PaddleOCR 생성자 옵션과 프로젝트 보정 옵션을 나눈다. 보정 옵션은 생성자에 넘기면 오류가 난다."""
+    library = {k: v for k, v in options.items() if not k.startswith(PROJECT_OPTION_PREFIX)}
+    project = {k: v for k, v in options.items() if k.startswith(PROJECT_OPTION_PREFIX)}
+    return library, project
+
+
+def rgb_vlm_inputs(inputs) -> list[dict]:
+    """VLM predict 입력 목록의 image 배열을 BGR→RGB로 뒤집은 새 목록이다. 원래 배열은 바꾸지 않는다.
+
+    파이프라인은 블록 crop(높이×너비×3 uint8 배열)을 넣는다. 다른 형식이 오면 조용히 넘기지 않고 멈춘다.
+    라이브러리 버전이 바뀌어 입력 형식이 달라졌을 때 색 순서가 섞인 채 실행되는 것을 막기 위해서다.
+    """
+    converted = []
+    for item in inputs:
+        image = item.get("image") if isinstance(item, dict) else None
+        if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3:
+            raise TypeError("VLM 입력이 3채널 배열이 아닙니다. 라이브러리 버전과 입력 경로를 확인하세요.")
+        # [..., ::-1]은 마지막 축(채널)을 거꾸로 읽는 view다. copy()로 연속 배열을 만들어 원래 crop과 분리한다.
+        converted.append({**item, "image": image[..., ::-1].copy()})
+    return converted
+
+
+def apply_vlm_channel_order(parser, channel_order: str) -> None:
+    """VLM 인식 모델의 predict만 감싸 입력 채널 순서를 바꾼다. "bgr"이면 아무것도 바꾸지 않는다."""
+    if channel_order not in VLM_CHANNEL_ORDERS:
+        raise ValueError(f"project_vlm_input_channel_order는 {VLM_CHANNEL_ORDERS} 중 하나여야 합니다.")
+    if channel_order == "bgr":
+        return
+    # 경로: PaddleOCRVL.paddlex_pipeline(병렬 래퍼)._pipeline(_PaddleOCRVLPipeline).vl_rec_model.
+    # 파이프라인은 self.vl_rec_model.predict(...)를 직접 부른다(paddleocr_vl/pipeline.py:513-523).
+    # 경로가 없으면 버전이 바뀐 것이므로 보정 없이 실행하지 않고 멈춘다.
+    try:
+        model = parser.paddlex_pipeline._pipeline.vl_rec_model
+        original = model.predict
+    except AttributeError as exc:
+        raise RuntimeError("VLM 인식 모델 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc
+
+    def predict_rgb(inputs, *args, **kwargs):
+        return original(rgb_vlm_inputs(inputs), *args, **kwargs)
+
+    # 인스턴스 속성으로 덮어써 이 파서 객체의 이 모델에만 적용한다. 클래스와 다른 파이프라인은 그대로다.
+    model.predict = predict_rgb
+
+
+def build_parser(device: str, cpu_threads: int, *, overrides: dict | None = None):
+    """명시한 설정으로 모델을 한 번 로딩하고 프로젝트 보정을 적용한다. 실패는 run.py에 전달한다."""
+    library, project = split_project_options(parser_options(device, cpu_threads, overrides=overrides))
+    unknown = set(project) - {"project_vlm_input_channel_order"}
+    if unknown:
+        raise ValueError(f"알 수 없는 프로젝트 보정 옵션입니다: {sorted(unknown)}")
 
     # PaddleOCR는 문서 분석 도구 모음이며 PaddleOCRVL은 그 안의 파이프라인이다.
     # 지연 import를 사용해 --help와 설정 조회만으로 모델 의존성을 로딩하지 않는다.
     from paddleocr import PaddleOCRVL
 
-    return PaddleOCRVL(**options)
+    parser = PaddleOCRVL(**library)
+    apply_vlm_channel_order(parser, project["project_vlm_input_channel_order"])
+    return parser
 
 
 def normalize_blocks(raw: dict, page_id: str) -> list[dict]:

```

### requirements.txt

changed / verified

```diff
--- before/requirements.txt
+++ after/requirements.txt
@@ -21,3 +21,16 @@
 
 # 고정 revision의 토크나이저·설정 파일만 내려받는 Hugging Face 클라이언트(2026-11-10 설치 버전)
 huggingface_hub==2.4.0
+
+# 아래는 임베딩·인덱싱·검색 단계(2026-11-14 설치 버전). CPU 휠은 PyTorch 색인에서 받는다:
+#   --extra-index-url https://download.pytorch.org/whl/cpu
+# 로컬 Qwen3-VL-Embedding·Qwen3-VL-Reranker 실행(가중치 dtype·스레드 지정)
+torch==2.15.0+cpu
+# Qwen3-VL 비디오·이미지 전처리기가 import한다(모델 카드의 sentence-transformers[image] 의존성)
+torchvision==0.29.2+cpu
+# Qwen3-VL 모델 구현(모델 카드 요구: 4.57.0 이상)
+transformers==5.23.0
+# 모델 카드가 안내하는 로딩·풀링·정규화(SentenceTransformer)와 리랭커 점수(CrossEncoder)
+sentence-transformers==6.3.0
+# 벡터 DB Qdrant 클라이언트. 로컬 모드(서버 없이 폴더에 저장)와 서버 연결을 같은 API로 쓴다
+qdrant-client==1.20.0

```


## 품질

상태: unmeasured

원문 확인한 정답 파일이 전달되지 않음

## 비용·모델·입력 근거

상세 관측값·모델 파일 목록·출력 차이·매칭 근거는 같은 폴더의 comparison.json에 보존한다.
RSS 최대값은 관측 최대값이며 블록 위치 점수는 문장 위치의 정밀 검증과 구분한다.
