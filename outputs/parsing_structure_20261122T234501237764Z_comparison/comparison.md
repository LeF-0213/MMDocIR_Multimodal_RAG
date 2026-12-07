# 실행 전후 비교 보고서

기준 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_structure_20261115T230635858744Z
비교 실행: /home/yeeun-hwang/abs-sandbox/MMDocIR_Multimodal_RAG/outputs/parsing_structure_20261122T234501237764Z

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
| parser_options/project_textline_orientation | added | (키 없음) | recognition_score |

## 소스 변경

### configs/caption.json

added / verified

```diff
--- before/configs/caption.json
+++ after/configs/caption.json
@@ -0,0 +1,39 @@
+{
+  "schema_version": "project.caption.v2",
+  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
+  "output_root": "../outputs",
+  "labels": [
+    "image",
+    "chart"
+  ],
+  "block_label": "image",
+  "model": {
+    "repo_id": "Qwen/Qwen3-VL-2B-Instruct",
+    "revision": "89644892e4d85e24eaac8bacfd4f463576704203",
+    "device": "cpu",
+    "dtype": "float32",
+    "cpu_threads": 8
+  },
+  "prompt": "This image is a figure cropped from a document page. Text that OCR found inside the figure:\n{visible_text}\n\nReturn only a JSON object with exactly these keys:\n\"figure_type\": one of photo, diagram, chart, screenshot, icon, logo, map, table image, other.\n\"visible_text\": a list of the text strings you can actually read in the image, copied exactly. Use the OCR text above when it matches the image. Leave out text you cannot read.\n\"description\": at most 3 short sentences saying what the figure shows. Use only what is visible in the image or written in the visible text. Do not name icons, people, places, dates or numbers that are not readable in the image. If something is unclear, say that it is unclear.",
+  "dpi": 144,
+  "max_dpi": 300,
+  "raster_min_coverage": 0.5,
+  "min_pixels": 65536,
+  "max_pixels": 1003520,
+  "max_new_tokens": 512,
+  "rejection_rules": [
+    "dominant_token",
+    "repeated_trigrams",
+    "long_number_sequence",
+    "output_length",
+    "long_arithmetic_run"
+  ],
+  "ocr_agreement": {
+    "run": "../outputs/ocr_agreement_structure_20261122T224347746715Z",
+    "min_similarity": 0.5,
+    "min_support": 1
+  },
+  "grounding": {
+    "min_similarity": 0.8
+  }
+}

```

### configs/chunking.json

changed / verified

```diff
--- before/configs/chunking.json
+++ after/configs/chunking.json
@@ -1,11 +1,16 @@
 {
   "schema_version": "project.chunking.v1",
   "input_runs": [
-    "../outputs/parsing_vl_20261110T233124280038Z",
-    "../outputs/parsing_structure_20261111T073737685789Z"
+    "../outputs/parsing_vl_20261115T235327333287Z",
+    "../outputs/parsing_structure_20261115T230635858744Z"
   ],
   "rerecognition_runs": [
-    "../outputs/rerecognition_vl_20261111T101144801007Z"
+    "../outputs/rerecognition_vl_20261121T012133440656Z"
+  ],
+  "enrichment_runs": [
+    "../outputs/enrichment_vl_20261121T032228271060Z",
+    "../outputs/enrichment_structure_20261121T044428022876Z",
+    "../outputs/table_resplit_structure_20261121T043703131126Z"
   ],
   "selection": "selection.json",
   "output_root": "../outputs",
@@ -19,7 +24,15 @@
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
@@ -42,6 +55,22 @@
     "output_length",
     "merged_content_scope",
     "table_grid",
-    "table_structure_limit"
-  ]
+    "table_structure_limit",
+    "long_arithmetic_run",
+    "cjk_in_latin_block",
+    "arithmetic_sequence_rows",
+    "truncated_text_layer_word",
+    "table_number_mismatch",
+    "table_column_mismatch",
+    "table_row_misalignment",
+    "visual_text_layer_recall",
+    "visual_text_layer_missing_lines",
+    "text_block_text_layer_recall",
+    "low_ocr_score"
+  ],
+  "repeated_margin": {
+    "margin_ratio": 0.05,
+    "min_pages": 1,
+    "min_line_share": 0.5
+  }
 }

```

### configs/enrichment.json

added / verified

```diff
--- before/configs/enrichment.json
+++ after/configs/enrichment.json
@@ -0,0 +1,30 @@
+{
+  "schema_version": "project.enrichment.v2",
+  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
+  "base_runs": ["../outputs/rerecognition_vl_20261121T012133440656Z", "../outputs/table_resplit_structure_20261122T113946714213Z"],
+  "output_root": "../outputs",
+  "rules": ["region_ocr", "dropped_layout", "table_text_layer", "table_unplaced_ocr", "table_pdf_images",
+            "uncovered_text_layer", "visual_text_layer_lines", "text_layer_text", "ocr_agreement"],
+  "regroup": {
+    "line_overlap_ratio": 0.6,
+    "same_line_gap_ratio": 1.5,
+    "paragraph_gap_ratio": 0.8,
+    "xycut_gap_ratio": 1.0
+  },
+  "dropped_layout": {
+    "labels": ["image", "chart"],
+    "min_score": 0.5,
+    "match_iou": 0.5
+  },
+  "uncovered_text_layer": {
+    "min_lines": 10
+  },
+  "table_text_layer": {
+    "cell_image_min_coverage": 0.5
+  },
+  "ocr_agreement": {
+    "run": "../outputs/ocr_agreement_structure_20261122T224347746715Z",
+    "min_similarity": 0.5,
+    "min_support": 1
+  }
+}

```

### configs/ocr_agreement.json

added / verified

```diff
--- before/configs/ocr_agreement.json
+++ after/configs/ocr_agreement.json
@@ -0,0 +1,39 @@
+{
+  "schema_version": "project.ocr_agreement.v1",
+  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
+  "output_root": "../outputs",
+  "region_labels": [
+    "image",
+    "chart"
+  ],
+  "min_layout_score": 0.5,
+  "dpi": 288,
+  "max_dpi": 576,
+  "raster_min_coverage": 0.5,
+  "line_overlap_ratio": 0.6,
+  "readers": [
+    "text_ocr",
+    "vlm"
+  ],
+  "vlm": {
+    "repo_id": "Qwen/Qwen3-VL-2B-Instruct",
+    "revision": "89644892e4d85e24eaac8bacfd4f463576704203",
+    "device": "cpu",
+    "dtype": "float32",
+    "cpu_threads": 16,
+    "prompt": "Transcribe all text in this image exactly as written, one line per text line. Output only the text. If the image contains no text, output nothing.",
+    "max_new_tokens": 1024,
+    "min_pixels": 65536,
+    "max_pixels": 1003520
+  },
+  "text_ocr": {
+    "model_root": "~/.paddlex/official_models",
+    "device": "cpu",
+    "text_detection_model_name": "PP-OCRv6_medium_det",
+    "text_recognition_model_name": "PP-OCRv6_medium_rec",
+    "use_textline_orientation": true,
+    "textline_orientation_model_name": "PP-LCNet_x1_0_textline_ori",
+    "textline_orientation_rule": "recognition_score",
+    "cpu_threads": 8
+  }
+}

```

### configs/parsing_run.json

changed / verified

```diff
--- before/configs/parsing_run.json
+++ after/configs/parsing_run.json
@@ -11,6 +11,7 @@
   "device": "cpu",
   "cpu_threads": 4,
   "dpi": 144,
+  "scan_max_render_dpi": null,
   "http_timeout_seconds": 30,
   "formula_model": null,
   "all_pages": false,

```

### configs/parsing_run_local_structure.json

changed / verified

```diff
--- before/configs/parsing_run_local_structure.json
+++ after/configs/parsing_run_local_structure.json
@@ -11,6 +11,7 @@
   "device": "cpu",
   "cpu_threads": 4,
   "dpi": 144,
+  "scan_max_render_dpi": null,
   "http_timeout_seconds": 30,
   "formula_model": "PP-FormulaNet_plus-L",
   "all_pages": false,

```

### configs/parsing_run_local_structure_e2.json

added / verified

```diff
--- before/configs/parsing_run_local_structure_e2.json
+++ after/configs/parsing_run_local_structure_e2.json
@@ -0,0 +1,29 @@
+{
+  "schema_version": "project.parsing_run.v1",
+  "selection": "selection_e2_scan.json",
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
+  "scan_max_render_dpi": 300,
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

### configs/parsing_run_local_structure_full.json

added / verified

```diff
--- before/configs/parsing_run_local_structure_full.json
+++ after/configs/parsing_run_local_structure_full.json
@@ -0,0 +1,29 @@
+{
+  "schema_version": "project.parsing_run.v1",
+  "selection": "selection_full.json",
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
+  "scan_max_render_dpi": null,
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

changed / verified

```diff
--- before/configs/parsing_run_local_vl.json
+++ after/configs/parsing_run_local_vl.json
@@ -11,6 +11,7 @@
   "device": "cpu",
   "cpu_threads": 4,
   "dpi": 144,
+  "scan_max_render_dpi": null,
   "http_timeout_seconds": 30,
   "formula_model": null,
   "all_pages": false,

```

### configs/quality_checks.json

added / verified

```diff
--- before/configs/quality_checks.json
+++ after/configs/quality_checks.json
@@ -0,0 +1,37 @@
+{
+  "schema_version": "project.quality_checks.v1",
+  "limits": {
+    "minimum_tokens": 40,
+    "dominant_token_ratio": 0.5,
+    "maximum_characters": 10000,
+    "repeated_trigram_ratio": 0.7,
+    "long_sequence_length": 50,
+    "maximum_sequence_digits": 9,
+    "maximum_grid_slots": 20000,
+    "coordinate_tolerance": 1e-05,
+    "table_structure_tokens": 500,
+    "truncated_word_min_overlap": 0.1,
+    "truncated_word_max_overlap": 0.7,
+    "cjk_min_latin_tokens": 20,
+    "cjk_minority_ratio": 0.05,
+    "table_text_layer_min_numbers": 5,
+    "visual_text_layer_min_words": 20,
+    "table_row_y_tolerance": 3.0,
+    "table_cell_gap": 6.0,
+    "visual_text_layer_recall": 0.9,
+    "visual_text_layer_min_font_points": 4.0,
+    "uncovered_text_lines": 10,
+    "arithmetic_row_min_values": 5,
+    "year_range": [1900, 2100],
+    "arithmetic_run_length": 50,
+    "span_join_max_gap_em": 0.1,
+    "text_block_min_tokens": 5,
+    "text_block_text_layer_recall": 0.5,
+    "table_cell_fix_min_match_tokens": 2,
+    "table_cell_fix_min_edge_similarity": 0.3,
+    "table_candidate_min_word_coverage": 0.9,
+    "icon_token_max_chars": 2,
+    "icon_token_max_score": 0.5,
+    "ocr_line_min_score": 0.5
+  }
+}

```

### configs/questions.json

added / verified

```diff
--- before/configs/questions.json
+++ after/configs/questions.json
@@ -0,0 +1,8 @@
+{
+  "schema_version": "project.questions.v1",
+  "annotations": "../data/mmdocir_eval/bdcb36ecb3eee73667180ee3fb24fe433f6dd2a4/MMDocIR_annotations.jsonl",
+  "selection": "selection_full.json",
+  "pdf_directory": "../data/doc_pdfs",
+  "output_root": "../outputs",
+  "dev_documents": 3
+}

```

### configs/render_check.json

added / verified

```diff
--- before/configs/render_check.json
+++ after/configs/render_check.json
@@ -0,0 +1,7 @@
+{
+  "schema_version": "project.render_check.v1",
+  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
+  "output_root": "../outputs",
+  "scan_max_render_dpi": 300,
+  "cpu_threads": 32
+}

```

### configs/rerecognition.json

changed / verified

```diff
--- before/configs/rerecognition.json
+++ after/configs/rerecognition.json
@@ -1,6 +1,6 @@
 {
-  "schema_version": "project.rerecognition.v1",
-  "input_run": "../outputs/parsing_vl_20261110T233124280038Z",
+  "schema_version": "project.rerecognition.v3",
+  "input_run": "../outputs/parsing_vl_20261115T235327333287Z",
   "output_root": "../outputs",
   "model": {
     "model_name": "PaddleOCR-VL-1.6-0.9B",
@@ -10,18 +10,52 @@
   "generation_limit_tokens": 4096,
   "limit_margin_tokens": 16,
   "max_new_tokens": 4096,
-  "render_dpis": [576],
   "min_pixels": 112896,
   "max_pixels": 1003520,
-  "channel_order": "bgr",
+  "channel_order": "rgb",
+  "targets": ["generation_limit", "truncated_text_layer_word", "cjk_in_latin_block", "table_number_recall",
+              "arithmetic_sequence_rows"],
+  "table_number_recall": {
+    "min_recall": 0.5
+  },
+  "arithmetic_sequence_rows": {
+    "labels": ["chart"],
+    "attempts": [{"engine": "text_ocr", "dpi": 288}]
+  },
+  "attempts": {
+    "default": [{"prompt": "OCR:", "dpi": 576}],
+    "by_label": {
+      "chart": [{"prompt": "Chart Recognition:", "dpi": 576}, {"prompt": "OCR:", "dpi": 576},
+                {"engine": "text_ocr", "dpi": 288}],
+      "table": [{"prompt": "Table Recognition:", "dpi": 288}]
+    }
+  },
   "prompts": {
     "default": "OCR:",
     "by_label": {
+      "table": "Table Recognition:",
       "chart": "Chart Recognition:"
     }
   },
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
+    "ink_threshold": 200,
+    "max_split_depth": 1
+  },
   "unsupported_labels": [
-    "table",
     "display_formula",
     "inline_formula",
     "formula",
@@ -32,6 +66,22 @@
     "dominant_token",
     "repeated_trigrams",
     "long_number_sequence",
-    "output_length"
-  ]
+    "output_length",
+    "long_arithmetic_run"
+  ],
+  "text_ocr": {
+    "model_root": "~/.paddlex/official_models",
+    "text_detection_model_name": "PP-OCRv6_medium_det",
+    "text_recognition_model_name": "PP-OCRv6_medium_rec",
+    "use_textline_orientation": true,
+    "textline_orientation_model_name": "PP-LCNet_x1_0_textline_ori",
+    "textline_orientation_rule": "recognition_score",
+    "cpu_threads": 8,
+    "regroup": {
+      "line_overlap_ratio": 0.6,
+      "same_line_gap_ratio": 1.5,
+      "paragraph_gap_ratio": 0.8,
+      "xycut_gap_ratio": 1.0
+    }
+  }
 }

```

### configs/selection_e2_scan.json

added / verified

```diff
--- before/configs/selection_e2_scan.json
+++ after/configs/selection_e2_scan.json
@@ -0,0 +1,12 @@
+{
+  "page_numbering": "pdf_viewer_1_based",
+  "documents": [
+    {
+      "document_name": "0e94b4197b10096b1f4c699701570fbf",
+      "page_numbers": [
+        4,
+        6
+      ]
+    }
+  ]
+}

```

### configs/selection_full.json

added / verified

```diff
--- before/configs/selection_full.json
+++ after/configs/selection_full.json
@@ -0,0 +1,454 @@
+{
+  "documents": [
+    {
+      "document_name": "0b85477387a9d0cc33fca0f4becaa0e5",
+      "page_numbers": [
+        1,
+        2,
+        3,
+        4,
+        5,
+        6,
+        7,
+        8,
+        9,
+        10,
+        11,
+        12,
+        13,
+        14,
+        15,
+        16
+      ]
+    },
+    {
+      "document_name": "0e94b4197b10096b1f4c699701570fbf",
+      "page_numbers": [
+        1,
+        2,
+        3,
+        4,
+        5,
+        6,
+        7,
+        8,
+        9,
+        10,
+        11,
+        12,
+        13,
+        14,
+        15
+      ]
+    },
+    {
+      "document_name": "3M_2018_10K",
+      "page_numbers": [
+        1,
+        2,
+        3,
+        4,
+        5,
+        6,
+        7,
+        8,
+        9,
+        10,
+        11,
+        12,
+        13,
+        14,
+        15,
+        16,
+        17,
+        18,
+        19,
+        20,
+        21,
+        22,
+        23,
+        24,
+        25,
+        26,
+        27,
+        28,
+        29,
+        30,
+        31,
+        32,
+        33,
+        34,
+        35,
+        36,
+        37,
+        38,
+        39,
+        40,
+        41,
+        42,
+        43,
+        44,
+        45,
+        46,
+        47,
+        48,
+        49,
+        50,
+        51,
+        52,
+        53,
+        54,
+        55,
+        56,
+        57,
+        58,
+        59,
+        60,
+        61,
+        62,
+        63,
+        64,
+        65,
+        66,
+        67,
+        68,
+        69,
+        70,
+        71,
+        72,
+        73,
+        74,
+        75,
+        76,
+        77,
+        78,
+        79,
+        80,
+        81,
+        82,
+        83,
+        84,
+        85,
+        86,
+        87,
+        88,
+        89,
+        90,
+        91,
+        92,
+        93,
+        94,
+        95,
+        96,
+        97,
+        98,
+        99,
+        100,
+        101,
+        102,
+        103,
+        104,
+        105,
+        106,
+        107,
+        108,
+        109,
+        110,
+        111,
+        112,
+        113,
+        114,
+        115,
+        116,
+        117,
+        118,
+        119,
+        120,
+        121,
+        122,
+        123,
+        124,
+        125,
+        126,
+        127,
+        128,
+        129,
+        130,
+        131,
+        132,
+        133,
+        134,
+        135,
+        136,
+        137,
+        138,
+        139,
+        140,
+        141,
+        142,
+        143,
+        144,
+        145,
+        146,
+        147,
+        148,
+        149,
+        150,
+        151,
+        152,
+        153,
+        154,
+        155,
+        156,
+        157,
+        158,
+        159,
+        160
+      ]
+    },
+    {
+      "document_name": "2005.12872v3",
+      "page_numbers": [
+        1,
+        2,
+        3,
+        4,
+        5,
+        6,
+        7,
+        8,
+        9,
+        10,
+        11,
+        12,
+        13,
+        14,
+        15,
+        16,
+        17,
+        18,
+        19,
+        20,
+        21,
+        22,
+        23,
+        24,
+        25,
+        26
+      ]
+    },
+    {
+      "document_name": "2312.10997v5",
+      "page_numbers": [
+        1,
+        2,
+        3,
+        4,
+        5,
+        6,
+        7,
+        8,
+        9,
+        10,
+        11,
+        12,
+        13,
+        14,
+        15,
+        16,
+        17,
+        18,
+        19,
+        20,
+        21
+      ]
+    },
+    {
+      "document_name": "competitiveoutcomes-091006065143-phpapp01_95",
+      "page_numbers": [
+        1,
+        2,
+        3,
+        4,
+        5,
+        6,
+        7,
+        8,
+        9,
+        10,
+        11,
+        12,
+        13,
+        14,
+        15,
+        16,
+        17,
+        18,
+        19,
+        20,
+        21,
+        22,
+        23,
+        24,
+        25,
+        26,
+        27,
+        28,
+        29,
+        30,
+        31,
+        32,
+        33,
+        34,
+        35,
+        36,
+        37,
+        38,
+        39,
+        40,
+        41,
+        42,
+        43,
+        44,
+        45,
+        46,
+        47,
+        48
+      ]
+    },
+    {
+      "document_name": "91521110100M_4K_UHD_Display_User_Manual_V1.1",
+      "page_numbers": [
+        1,
+        2,
+        3,
+        4,
+        5,
+        6,
+        7,
+        8,
+        9,
+        10,
+        11,
+        12,
+        13,
+        14,
+        15,
+        16,
+        17,
+        18,
+        19,
+        20,
+        21,
+        22,
+        23,
+        24,
+        25,
+        26,
+        27,
+        28,
+        29,
+        30,
+        31,
+        32,
+        33,
+        34,
+        35,
+        36,
+        37,
+        38,
+        39,
+        40
+      ]
+    },
+    {
+      "document_name": "NYSE_TM_2021",
+      "page_numbers": [
+        1,
+        2,
+        3,
+        4,
+        5,
+        6,
+        7,
+        8,
+        9,
+        10,
+        11,
+        12,
+        13,
+        14,
+        15,
+        16,
+        17,
+        18,
+        19,
+        20,
+        21,
+        22,
+        23,
+        24,
+        25,
+        26,
+        27,
+        28,
+        29,
+        30,
+        31,
+        32,
+        33,
+        34,
+        35,
+        36,
+        37,
+        38,
+        39,
+        40,
+        41,
+        42,
+        43,
+        44,
+        45,
+        46,
+        47,
+        48,
+        49,
+        50,
+        51,
+        52,
+        53,
+        54
+      ]
+    },
+    {
+      "document_name": "NUS-Business-School-BBA-Brochure-2024",
+      "page_numbers": [
+        1,
+        2,
+        3,
+        4,
+        5,
+        6,
+        7,
+        8,
+        9,
+        10,
+        11,
+        12,
+        13,
+        14,
+        15,
+        16,
+        17,
+        18,
+        19,
+        20,
+        21,
+        22,
+        23,
+        24
+      ]
+    }
+  ],
+  "page_numbering": "pdf_viewer_1_based"
+}

```

### configs/table_resplit.json

added / verified

```diff
--- before/configs/table_resplit.json
+++ after/configs/table_resplit.json
@@ -0,0 +1,26 @@
+{
+  "schema_version": "project.table_resplit.v3",
+  "input_run": "../outputs/parsing_structure_20261115T230635858744Z",
+  "output_root": "../outputs",
+  "device": "cpu",
+  "cpu_threads": 4,
+  "max_pieces": 4,
+  "white_threshold": 245,
+  "min_band_pixels": 2,
+  "structures": {
+    "methods": ["vector_graphics", "white_bands"],
+    "min_piece_pixels": 20,
+    "min_vertical_band_pixels": 20,
+    "link_gap_points": 2.0,
+    "text_min_gap_ratio": 2.0,
+    "text_min_piece_columns": 2
+  },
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

### experiments/compare.py

changed / verified

```diff
--- before/experiments/compare.py
+++ after/experiments/compare.py
@@ -34,8 +34,11 @@
 REPORT_MARKDOWN = "comparison.md"
 # 결과에 영향을 주도록 요청한 실행 조건이다. 시각·경로·비교 계획 같은 운영 정보와 구분해 보여준다.
 # 환경·코드는 별도 항목으로 비교하고, 입력 PDF는 input_comparison에서 해시로 비교한다.
-SETTING_KEYS = ("parser", "parser_options", "predict_options", "dpi", "all_pages")
+SETTING_KEYS = ("parser", "parser_options", "predict_options", "dpi", "scan_max_render_dpi", "all_pages")
 SEPARATELY_COMPARED_KEYS = ("environment",)
+# 나중에 더한 설정 키가 옛 기록에 없을 때 그 실행이 실제로 쓴 값이다. 키 없음과 이 값을 같은 설정으로 본다.
+# scan_max_render_dpi(2026-11-22): 이전 실행은 모든 페이지를 dpi로 렌더링했으므로 null(규칙 없음)과 같다.
+SETTING_DEFAULTS = {"scan_max_render_dpi": None}
 
 
 def differences(before, after, path=()):
@@ -57,8 +60,8 @@
 
 
 def setting_view(requested):
-    """요청 기록을 실행 설정과 운영 정보로 나눈다. 없는 키를 만들지 않는다."""
-    requested = requested or {}
+    """요청 기록을 실행 설정과 운영 정보로 나눈다. 없는 키는 SETTING_DEFAULTS에 있는 키만 그 값으로 채우고 나머지는 만들지 않는다."""
+    requested = {**SETTING_DEFAULTS, **(requested or {})}
     settings = {key: requested[key] for key in SETTING_KEYS if key in requested}
     operations = {key: value for key, value in requested.items()
                   if key not in SETTING_KEYS and key not in SEPARATELY_COMPARED_KEYS}
@@ -185,7 +188,7 @@
     requested = (manifest or {}).get("requested")
     if requested is None:
         requested = {k: (legacy or {}).get(k) for k in (
-            "parser", "parser_options", "predict_options", "dpi", "all_pages", "environment")}
+            "parser", "parser_options", "predict_options", "dpi", "scan_max_render_dpi", "all_pages", "environment")}
     return {"root": root, "legacy": legacy, "manifest": manifest, "finished": finished,
             "summary": summary, "pages": pages, "expected": expected, "problems": problems,
             "requested": clean(requested),

```

### experiments/postprocess_gate.py

added / verified

```diff
--- before/experiments/postprocess_gate.py
+++ after/experiments/postprocess_gate.py
@@ -0,0 +1,130 @@
+"""같은 파싱 입력의 두 청킹 실행(이전·이후)을 비교해 27쪽 후처리 만족 기준 B1·B2를 재는 CLI다.
+
+전체 위치: 파싱 → 후처리(표 재분할·보강·캡션) → 청킹(outputs/chunking_*) → 기준 확인〔현재〕 → (통과하면) 404쪽에 같은 후처리 적용
+기준(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 7.1절, 2026-11-22 확정)
+- B1: 이후 실행에서 품질 신호가 붙은 청크 수가 이전보다 늘지 않는다. 이전 실행에 없던 신호 규칙(new_rules)은 따로 센다.
+- B2: 텍스트층 있는 페이지에서 최종 청크 글에 든 텍스트층 단어 비율이 이전보다 낮지 않다.
+  표 블록 영역 안 텍스트층 숫자 중 그 페이지 청크 글에 없는 숫자가 0개다.
+입력: 두 청킹 실행 폴더의 chunks.jsonl·summary.json·run.json, 그 입력 파싱 실행의 페이지 JSON(텍스트층·블록).
+출력: 표준 출력 JSON(파일을 만들지 않는다). 결과는 파싱 기록에 옮겨 적는다.
+
+계산
+- 텍스트층 단어·숫자는 규칙 검사와 같은 함수(text_layer.text_words·word_tokens·numbers, 단어 잇기 기준 LIMITS)로 뽑는다.
+- 보존률 = 페이지별로 텍스트층 단어 다중집합과 그 페이지 청크 글 단어 다중집합의 겹침 합 ÷ 텍스트층 단어 수 합(마이크로 평균).
+  청크 글에는 제목 경로·표 머리글 반복이 들어 있어 단어가 늘 수 있으나, 겹침은 텍스트층 횟수를 넘지 않는다.
+- 표 숫자 누락은 이후 실행 기준으로만 센다(표 블록은 이후 실행의 입력 파싱 페이지 JSON의 table 라벨 블록이다).
+  표 재분할 조각처럼 파생 블록이 표를 나눠도 같은 페이지 청크 글에서 찾으므로 누락으로 세지 않는다.
+한계: 단어가 청크에 있는지만 보고 순서·표 칸 위치가 맞는지는 보지 않는다.
+"""
+
+# 표준 라이브러리: argparse는 CLI, Counter는 단어 다중집합, json은 입출력, Path는 경로다.
+import argparse
+from collections import Counter
+import json
+from pathlib import Path
+
+# 내부 모듈: common.files는 엄격한 JSON 읽기, parsing.text_layer는 텍스트층 단어·숫자와 사각형 계산,
+# parsing.quality_checks.LIMITS는 단어 잇기 기준(규칙 검사와 같은 값)이다.
+from common.files import read_json
+from parsing import text_layer
+from parsing.quality_checks import LIMITS
+
+TABLE_LABEL = "table"
+
+
+def load_chunks(run: Path) -> dict:
+    """청킹 실행의 {page_json: [청크 글]}과 요약·입력 실행 경로다."""
+    pages = {}
+    for line in (run / "chunks.jsonl").read_text(encoding="utf-8").splitlines():
+        chunk = json.loads(line)
+        pages.setdefault(chunk["source"]["page_json"], []).append(chunk["text"])
+    summary = read_json(run / "summary.json")
+    return {"pages": pages, "summary": summary, "input_run": Path(summary["input_run"])}
+
+
+def flag_counts(summary: dict) -> dict:
+    """요약의 신호 규칙별 청크 수와 신호가 붙은 청크 수다."""
+    chunks = summary["chunks"]
+    return {"flagged": chunks["flagged"], "by_flag": chunks.get("by_flag", {})}
+
+
+def page_words(record: dict) -> tuple[list[str], list[dict]]:
+    """텍스트층 단어 토큰 목록과 단어 기록이다. 텍스트층 없는 페이지는 빈 목록이다."""
+    if not text_layer.has_text_layer(record):
+        return [], []
+    words = text_layer.text_words(record, LIMITS["span_join_max_gap_em"])
+    return [token for word in words for token in text_layer.word_tokens(word["text"])], words
+
+
+def preservation(run: dict) -> dict:
+    """텍스트층 있는 페이지의 단어 보존률(마이크로 평균)과 페이지 수다."""
+    total = matched = pages = 0
+    for path in sorted(run["input_run"].glob("documents/*/page_*.json")):
+        record = read_json(path)
+        truth, _ = page_words(record)
+        if not truth:
+            continue
+        page_json = path.relative_to(run["input_run"]).as_posix()
+        found = [t for text in run["pages"].get(page_json, []) for t in text_layer.word_tokens(text)]
+        total += len(truth)
+        matched += sum((Counter(truth) & Counter(found)).values())
+        pages += 1
+    return {"pages": pages, "text_layer_words": total, "matched": matched, "rate": matched / total if total else None}
+
+
+def missing_table_numbers(run: dict) -> list[dict]:
+    """표 블록 영역 안 텍스트층 숫자 중 그 페이지 청크 글에 없는 숫자(다중집합 차이)다."""
+    missing = []
+    for path in sorted(run["input_run"].glob("documents/*/page_*.json")):
+        record = read_json(path)
+        _, words = page_words(record)
+        if not words:
+            continue
+        page_json = path.relative_to(run["input_run"]).as_posix()
+        chunk_numbers = Counter(n for text in run["pages"].get(page_json, []) for n in text_layer.numbers(text))
+        for block in (record.get("parsing") or {}).get("blocks", []):
+            box = block.get("bbox_pdf_points")
+            if block["label"] != TABLE_LABEL or not box:
+                continue
+            numbers = Counter(n for w in words if text_layer.center_inside(w["bbox"], box)
+                              for n in text_layer.numbers(w["text"]))
+            lost = numbers - chunk_numbers
+            if lost:
+                missing.append({"page_json": page_json, "element_id": block["element_id"], "numbers": sorted(lost.elements())})
+    return missing
+
+
+def gate(before: Path, after: Path, new_rules: list[str]) -> dict:
+    """B1·B2 판정이다. 두 실행의 입력 파싱 실행이 다르면 페이지 비교가 뜻이 없어 멈춘다."""
+    old, new = load_chunks(before), load_chunks(after)
+    if old["input_run"] != new["input_run"]:
+        raise ValueError("두 청킹 실행의 입력 파싱 실행이 다릅니다.")
+    old_flags, new_flags = flag_counts(old["summary"]), flag_counts(new["summary"])
+    new_only = {rule: count for rule, count in new_flags["by_flag"].items() if rule in new_rules}
+    old_kept = {rule: count for rule, count in new_flags["by_flag"].items() if rule not in new_rules}
+    kept_old, kept_new = preservation(old), preservation(new)
+    lost_numbers = missing_table_numbers(new)
+    return {"before": str(before), "after": str(after),
+            "B1": {"before": old_flags, "after": new_flags, "new_rules": new_only,
+                   "after_without_new_rules": old_kept,
+                   # 신호 규칙별 청크 수의 합이 늘지 않아야 한다(새 규칙 제외). 한 청크에 신호가 여럿이면 여러 번 센다.
+                   "pass": sum(old_kept.values()) <= sum(old_flags["by_flag"].values())},
+            "B2": {"before": kept_old, "after": kept_new, "missing_table_numbers": lost_numbers,
+                   "pass": (kept_new["rate"] or 0) >= (kept_old["rate"] or 0) and not lost_numbers}}
+
+
+def main(argv: list[str] | None = None) -> int:
+    cli = argparse.ArgumentParser(description="27쪽 후처리 만족 기준 B1·B2")
+    cli.add_argument("--before", type=Path, required=True, help="이전 청킹 실행 폴더")
+    cli.add_argument("--after", type=Path, required=True, help="이후 청킹 실행 폴더")
+    cli.add_argument("--new-rule", action="append", default=[], help="이전 실행에 없던 신호 규칙(따로 센다, 여러 번 줄 수 있음)")
+    options = cli.parse_args(argv)
+    try:
+        print(json.dumps(gate(options.before, options.after, options.new_rule), ensure_ascii=False, indent=2))
+        return 0
+    except (OSError, ValueError, KeyError) as exc:
+        cli.exit(2, f"기준 확인 실패: {exc}\n")
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())

```

### main.py

changed / verified

```diff
--- before/main.py
+++ after/main.py
@@ -30,7 +30,7 @@
 # 아래 스키마·필드 목록은 실행 값이 아니라 지원하는 설정 형식의 정의다.
 RUN_CONFIG_SCHEMA = "project.parsing_run.v1"
 RUN_FIELDS = frozenset({"schema_version", "selection", "input", "output_root", "parser", "device",
-                        "cpu_threads", "dpi", "http_timeout_seconds", "formula_model", "all_pages",
+                        "cpu_threads", "dpi", "scan_max_render_dpi", "http_timeout_seconds", "formula_model", "all_pages",
                         "recording", "comparison"})
 SOURCE_FIELDS = frozenset({"kind", "pdf_directory", "base_url"})
 RECORDING_FIELDS = frozenset({"enabled", "config"})
@@ -55,6 +55,9 @@
     for key in ("cpu_threads", "dpi"):
         if type(config[key]) is not int:
             raise ValueError(f"{key}는 정수여야 합니다.")
+    if config["scan_max_render_dpi"] is not None and (type(config["scan_max_render_dpi"]) is not int
+                                                      or config["scan_max_render_dpi"] < 1):
+        raise ValueError("scan_max_render_dpi는 1 이상의 정수 또는 null이어야 합니다.")
     if type(config["http_timeout_seconds"]) not in (int, float):
         raise ValueError("http_timeout_seconds는 숫자여야 합니다.")
     for key in ("parser", "device"):
@@ -85,6 +88,8 @@
         invocation.extend(["--base-url", source["base_url"]])
     else:
         raise ValueError("input.kind는 local 또는 http여야 합니다.")
+    if config["scan_max_render_dpi"] is not None:
+        invocation.extend(["--scan-max-dpi", str(config["scan_max_render_dpi"])])
     if config["all_pages"]:
         invocation.append("--all-pages")
     if config["formula_model"] is not None:

```

### parsing/caption.py

added / verified

```diff
--- before/parsing/caption.py
+++ after/parsing/caption.py
@@ -0,0 +1,536 @@
+"""끝난 파싱 실행의 그림·차트 블록마다 범용 VLM으로 그림 설명을 만들어 파생 블록으로 저장하는 후처리 단계다.
+
+전체 위치: PDF → 파싱(outputs/parsing_*) → 그림 설명〔현재〕(outputs/caption_<파서>_*) → 청킹 → 임베딩
+입력: configs/caption.json(입력 실행·대상 라벨·모델·revision·프롬프트·렌더링 DPI·입력 픽셀 범위·최대 생성 길이·근거 검사 기준),
+      입력 실행의 selection.json·페이지 JSON(원시 OCR 줄·텍스트층)·documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본, sha256 확인),
+      설정하면 인식기 일치 기록(outputs/ocr_agreement_*, 믿지 않는 OCR 줄을 근거에서 뺌).
+출력: 새 폴더 outputs/caption_<파서>_<UTC 시각>/
+  run.json      설정 내용·해시, 입력 실행 run.json 해시, 모델 ID·revision, 코드 해시, 환경
+  blocks.jsonl  채택한 설명마다 add 한 줄. 보강(enrich.py)과 같은 형식이라 청킹이 enrichment_runs로 읽는다.
+  attempts.jsonl 대상 블록마다 한 줄. 입력 크기·출력 토큰 수·시간·채택 여부와 사유(채택하지 않은 블록도 남긴다)
+  crops/        모델에 넣은 영역 이미지(RGB PNG). 설명과 원본 그림을 눈으로 대조하는 용도
+  summary.json  대상·채택·거절 수와 경과 시간
+
+왜 필요한가(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 6절, P-09)
+- OCR·PaddleOCR-VL은 그림 속 글자만 옮긴다. 아이콘(전원 버튼), 사진, 도식의 뜻은 글로 나오지 않는다.
+- 페이지 이미지 임베딩(Qwen3-VL-Embedding-2B)은 질의와 그림을 같은 공간에서 비교할 뿐 글을 만들지 않는다.
+  텍스트 채널에서 그림 내용을 찾으려면 그림을 설명한 글이 필요하다.
+- 비교 실험용이다. 설명 청크를 넣은 검색과 넣지 않은 검색, 데이터셋이 제공한 vlm_text를 넣은 검색을 같은 질의로 비교한다
+  (데이터셋 vlm_text 가져오기는 배포 파일을 확인한 뒤 구현한다. 이 모듈에는 없다).
+
+출력 블록(add 행의 block)
+- label: 설정 block_label(청킹 라벨 역할에서 그림으로 다룰 라벨). content_origin: vlm_generated(모델이 만든 글, 원문 아님).
+- bbox_pdf_points·bbox_image_pixels는 null이다. 설명은 페이지 위 글자가 아니라 그림 전체에 대한 글이라 위치가 없다.
+  청킹은 위치 없는 블록을 캡션 연결·제목 위치 보정 대상으로 보지 않으므로, 원래 그림 청크의 캡션을 빼앗지 않는다.
+  설명한 그림의 요소 ID와 영역은 visual_element_id·described_bbox_pdf_points에 둔다.
+- 원래 그림 블록 내용은 바꾸지 않는다. 설명 청크는 그림 청크와 따로 생긴다(기존 청크를 그대로 두고 더하기만 하는 비교).
+
+틀리거나 지어낸 설명을 줄이는 방법(2026-11-22 원인 분석, docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 6절)
+- 렌더링 해상도: 그림 아래 래스터 그림의 원본 해상도가 dpi보다 높으면 그 해상도로(max_dpi 이하), 래스터가 없는 벡터 그림은
+  max_dpi로 렌더링한다. 144 DPI로 넣은 NASA p6(원본 204 DPI)은 연도를 1980으로 잘못 읽었고 원본 해상도에서는 1975로 읽었다.
+  모델에 들어가는 픽셀 수는 min_pixels~max_pixels로 다시 맞춰진다.
+- 그림 안 글자 제공: 그림 영역 안 OCR 줄(인식기 일치 판정을 통과한 줄)과 텍스트층 줄을 프롬프트의 {visible_text} 자리에 넣는다.
+  페이지 전체 글을 넣으면 그림에 없는 항목을 빌려 썼다(UHD p8 "Zoom"). 그래서 그림 영역 글자만 준다.
+- 정해진 칸 출력: {"figure_type", "visible_text": [...], "description"} JSON으로 받는다. 형식이 틀리면 채택하지 않는다.
+- 근거 검사(grounding): visible_text 항목은 그림 영역 글자에서 grounding.min_similarity 이상으로 찾아야 남긴다.
+  description은 문장마다 확인할 말(숫자, 한중일 글자열, 문장 첫 단어가 아닌 대문자 단어, 따옴표 안 글)을 뽑아 페이지 글자(OCR 줄·
+  텍스트층)에 없는 말이 있으면 그 문장을 뺀다. 지어낸 말("1980", "Space Shuttle", "豊田鋼領")은 모두 페이지에 없었다.
+  뺀 항목은 근거에 남긴다. 페이지에 있는 말로 짝을 잘못 맞춘 설명(어느 아이콘이 어느 기능인지)은 잡지 못한다.
+
+채택: 출력이 비지 않고, 반복·길이 신호(설정 rejection_rules, quality_checks.content_findings)가 없고, JSON 형식이 맞고,
+근거 검사 뒤 남은 내용이 있어야 한다. 최대 생성 길이에 닿은 출력은 JSON이 닫히지 않아 형식 오류가 된다.
+
+실행 부작용: 처음 실행하면 모델 가중치(Qwen3-VL-2B-Instruct 약 4.3GB)를 Hugging Face 캐시에 내려받는다.
+블록당 CPU 추론 수십 초~수 분. 입력 실행 폴더는 읽기만 하고 출력 폴더는 새로 만들며 덮어쓰지 않는다.
+--check는 설정·입력·대상 목록만 출력하고 모델 로딩·다운로드·파일 생성을 하지 않는다.
+"""
+
+# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, importlib.metadata는 설치 버전, json은 JSONL,
+# Path는 경로, platform·sys는 실행 환경, perf_counter는 경과 시간이다.
+import argparse
+from datetime import datetime, timezone
+from importlib.metadata import PackageNotFoundError, version
+import json
+from pathlib import Path
+import platform
+import sys
+from time import perf_counter
+
+# 외부 라이브러리: PIL(Pillow)은 렌더링 배열을 모델 입력 이미지와 crops/ PNG로 바꾼다.
+from PIL import Image
+
+# 표준 라이브러리: re는 문장 나누기와 확인할 말 뽑기에 쓴다.
+import re
+
+# 내부 모듈: common은 엄격한 JSON 읽기·배타적 저장·해시, pdf_source는 선정 목록 검증, result_store는 실행 폴더 규칙,
+# quality_checks.content_findings는 출력의 반복·길이 신호(재인식과 같은 판정), rerecognize.render_region·raster_dpi는
+# 원본 사본의 영역 렌더링과 영역 아래 래스터 그림 해상도(재인식과 같은 함수), enrich는 원시 OCR 줄·좌표 변환·인식기 일치 판정
+# (보강과 같은 판정), ocr_agreement.best_substring·normalized는 글자 비교, text_layer는 텍스트층 줄·숫자·한중일 판별이다.
+import common
+from common.files import digest, file_hash, read_json, write_json
+from .enrich import agreement_tokens, load_agreement, ocr_lines, to_pdf
+from .ocr_agreement import best_substring, normalized
+from .pdf_source import load_selection
+from .quality_checks import CONTENT_RULES, LIMITS, LIMITS_RECORD, content_findings
+from .rerecognize import raster_dpi, render_region
+from .result_store import SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path, page_stem
+from . import text_layer
+
+DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "caption.json"
+CONFIG_SCHEMA = "project.caption.v2"
+CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "labels", "block_label", "model", "prompt",
+                           "dpi", "max_dpi", "raster_min_coverage", "min_pixels", "max_pixels", "max_new_tokens",
+                           "rejection_rules", "ocr_agreement", "grounding"})
+MODEL_FIELDS = frozenset({"repo_id", "revision", "device", "dtype", "cpu_threads"})
+AGREEMENT_FIELDS = frozenset({"run", "min_similarity", "min_support"})
+GROUNDING_FIELDS = frozenset({"min_similarity"})
+# 프롬프트에서 그림 영역 글자를 넣을 자리와, 글자가 없을 때 넣는 말이다.
+VISIBLE_TEXT_SLOT, NO_VISIBLE_TEXT = "{visible_text}", "(none)"
+OUTPUT_KEYS = ("figure_type", "visible_text", "description")
+# 행의 규칙 이름과 블록 출처 표시다. 청킹·검색 결과에서 모델이 만든 글을 원문과 구분하는 데 쓴다.
+RULE, CONTENT_ORIGIN = "vlm_caption", "vlm_generated"
+RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
+RUN_FILE, BLOCKS_FILE, ATTEMPTS_FILE, SUMMARY_FILE, CROPS_DIRECTORY = (
+    "run.json", "blocks.jsonl", "attempts.jsonl", "summary.json", "crops")
+RECORDED_PACKAGES = ("transformers", "torch", "pymupdf", "pillow", "huggingface_hub")
+ACCEPTED, EMPTY, REJECTED, MODEL_ERROR = "accepted", "empty_output", "rejected_by_rules", "model_error"
+INVALID_FORMAT, EMPTY_AFTER_GROUNDING = "invalid_format", "empty_after_grounding"
+# 확인할 말: 숫자, 한중일 글자열, 따옴표 안 글, 대문자가 든 영문 단어(문장 첫 단어 제외)다.
+# 따옴표는 큰따옴표와 낫표만 본다. 작은따옴표는 소유격·축약(Toyota's)의 아포스트로피와 구분할 수 없다.
+QUOTED = re.compile(r"[\"“”「」『』]([^\"“”「」『』]{2,})[\"“”「」『』]")
+CAPITALIZED = re.compile(r"\b[A-Za-z]*[A-Z][A-Za-z0-9]*\b")
+SENTENCE_END = re.compile(r"(?<=[.!?。])\s+")
+
+
+def load_config(path: Path) -> tuple[dict, dict]:
+    """설정 오타·잘못된 값을 모델 로딩 전에 거부하고 상대 경로를 설정 파일 기준으로 푼다."""
+    path = Path(path).resolve()
+    config = read_json(path)
+    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
+        raise ValueError(f"그림 설명 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
+    if not isinstance(config["model"], dict) or set(config["model"]) != MODEL_FIELDS:
+        raise ValueError(f"model 필드를 확인하세요: {sorted(MODEL_FIELDS)}")
+    if not all(isinstance(config["model"][k], str) and config["model"][k].strip()
+               for k in ("repo_id", "revision", "device", "dtype")):
+        raise ValueError("model의 repo_id·revision·device·dtype은 비어 있지 않은 문자열이어야 합니다.")
+    for key in ("dpi", "min_pixels", "max_pixels", "max_new_tokens"):
+        if type(config[key]) is not int or config[key] < 1:
+            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
+    if type(config["model"]["cpu_threads"]) is not int or config["model"]["cpu_threads"] < 1:
+        raise ValueError("model.cpu_threads는 1 이상의 정수여야 합니다.")
+    if config["min_pixels"] > config["max_pixels"]:
+        raise ValueError("min_pixels는 max_pixels보다 클 수 없습니다.")
+    if type(config["max_dpi"]) is not int or config["max_dpi"] < config["dpi"]:
+        raise ValueError("max_dpi는 dpi 이상의 정수여야 합니다.")
+    if not isinstance(config["raster_min_coverage"], (int, float)) or not 0 <= config["raster_min_coverage"] <= 1:
+        raise ValueError("raster_min_coverage는 0 이상 1 이하의 수여야 합니다.")
+    agreement, grounding = config["ocr_agreement"], config["grounding"]
+    if not isinstance(agreement, dict) or set(agreement) != AGREEMENT_FIELDS:
+        raise ValueError(f"ocr_agreement 필드를 확인하세요: {sorted(AGREEMENT_FIELDS)}")
+    if agreement["run"] is not None and not isinstance(agreement["run"], str):
+        raise ValueError("ocr_agreement.run은 인식기 일치 실행 폴더 경로나 null이어야 합니다.")
+    if not isinstance(grounding, dict) or set(grounding) != GROUNDING_FIELDS:
+        raise ValueError(f"grounding 필드를 확인하세요: {sorted(GROUNDING_FIELDS)}")
+    for value in (agreement["min_similarity"], grounding["min_similarity"]):
+        if not isinstance(value, (int, float)) or not 0 <= value <= 1:
+            raise ValueError("min_similarity는 0 이상 1 이하의 수여야 합니다.")
+    if type(agreement["min_support"]) is not int or agreement["min_support"] < 1:
+        raise ValueError("ocr_agreement.min_support는 1 이상의 정수여야 합니다.")
+    for key in ("labels", "rejection_rules"):
+        if not isinstance(config[key], list) or not all(isinstance(v, str) for v in config[key]):
+            raise ValueError(f"{key}는 문자열 목록이어야 합니다.")
+    if not config["labels"]:
+        raise ValueError("labels에는 대상 라벨이 하나 이상 필요합니다.")
+    # 철자가 틀린 규칙 이름은 어떤 신호와도 맞지 않아 그 거절이 조용히 꺼진다. 반복·길이 신호 이름만 받는다.
+    if not set(config["rejection_rules"]) <= CONTENT_RULES:
+        raise ValueError(f"rejection_rules는 {sorted(CONTENT_RULES)} 중에서 고른 목록이어야 합니다.")
+    for key in ("prompt", "block_label"):
+        if not isinstance(config[key], str) or not config[key].strip():
+            raise ValueError(f"{key}는 비어 있지 않은 문자열이어야 합니다.")
+    if VISIBLE_TEXT_SLOT not in config["prompt"]:
+        raise ValueError(f"prompt에 그림 영역 글자를 넣을 자리 {VISIBLE_TEXT_SLOT}가 필요합니다.")
+    base = path.parent
+    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve(),
+             "ocr_agreement_run": (base / agreement["run"]).resolve() if agreement["run"] else None}
+    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}
+
+
+def find_targets(input_run: Path, labels: list[str]) -> list[dict]:
+    """선정 페이지의 대상 라벨 블록이다. 영역(PDF point)이 없는 블록은 렌더링할 수 없어 사유와 함께 건너뛴다.
+
+    반환: [{"page_json", "page_json_sha256", "record", "block", "skip"}]. skip이 None이 아니면 처리하지 않는다.
+    """
+    selection = load_selection(input_run / SELECTION_FILE)
+    targets = []
+    for item in selection["documents"]:
+        doc_id = document_id(item["document_name"])
+        for number in sorted(item["page_numbers"]):
+            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
+            if not path.is_file():
+                continue
+            record = read_json(path)
+            page_hash = file_hash(path)
+            for block in (record.get("parsing") or {}).get("blocks", []):
+                if block["label"] not in labels:
+                    continue
+                box = block.get("bbox_pdf_points")
+                skip = None if isinstance(box, list) and len(box) == 4 and box[2] > box[0] and box[3] > box[1] \
+                    else "no_pdf_region"
+                targets.append({"page_json": path.relative_to(input_run).as_posix(), "page_json_sha256": page_hash,
+                                "record": record, "block": block, "skip": skip})
+    return targets
+
+
+def judge(text: str, label: str, rules: list[str]) -> tuple[str, list[str]]:
+    """출력의 채택 상태와 걸린 신호다. 빈 출력은 empty_output, 설정한 반복·길이 신호가 있으면 rejected_by_rules다."""
+    if not text.strip():
+        return EMPTY, []
+    found = [rule for rule, _ in content_findings(text, label) if rule in rules]
+    return (REJECTED if found else ACCEPTED), found
+
+
+def page_evidence(record: dict, agreement: dict | None, settings: dict) -> list[dict]:
+    """페이지의 근거 글자 줄이다. 반환: [{"text", "box_pdf", "origin"}]. origin은 ocr 또는 text_layer다.
+
+    OCR 줄은 Structure 원시 결과의 페이지 OCR 줄이다. 인식기 일치 기록(agreement, {줄 index: 행})이 있으면 보강과 같은 판정
+    (enrich.agreement_tokens)으로 믿지 않는 줄을 뺀다. 텍스트층 줄은 원문 글자라 그대로 넣는다.
+    """
+    raw = ((record.get("parsing") or {}).get("raw") or {}).get("res") or {}
+    matrix = (record.get("render") or {}).get("pixel_to_pdf_matrix")
+    lines = ocr_lines(raw) if matrix else []
+    words = text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if text_layer.has_text_layer(record) else []
+    if agreement is not None and lines:
+        lines, _ = agreement_tokens(lines, agreement, words, matrix, settings)
+    found = [{"text": l["text"], "box_pdf": to_pdf(l["box"], matrix), "origin": "ocr"} for l in lines]
+    if text_layer.has_text_layer(record):
+        found += [{"text": l["text"], "box_pdf": l["bbox"], "origin": "text_layer"} for l in text_layer.text_lines(record)]
+    return found
+
+
+def region_text(evidence: list[dict], box_pdf: list) -> list[str]:
+    """근거 줄 중 중심이 그림 영역 안에 있는 줄의 글자다. 같은 글자가 OCR과 텍스트층에 모두 있으면 한 번만 넣는다."""
+    seen, texts = set(), []
+    for line in evidence:
+        key = normalized(line["text"])
+        if key and key not in seen and text_layer.center_inside(line["box_pdf"], box_pdf):
+            seen.add(key)
+            texts.append(line["text"].strip())
+    return texts
+
+
+def caption_dpi(record: dict, box_pdf: list, config: dict) -> int:
+    """그림을 렌더링할 DPI다. 래스터 그림이면 max(dpi, min(원본 해상도, max_dpi)), 래스터가 없는 벡터 그림이면 max_dpi다."""
+    native = raster_dpi(record, box_pdf, config["raster_min_coverage"])
+    if native is None:
+        return config["max_dpi"]
+    return max(config["dpi"], min(int(round(native)), config["max_dpi"]))
+
+
+def parse_output(text: str) -> dict | None:
+    """모델 출력에서 첫 JSON 객체를 꺼낸다. 형식(OUTPUT_KEYS, visible_text는 문자열 목록)이 틀리면 None이다."""
+    start, end = text.find("{"), text.rfind("}")
+    if start < 0 or end <= start:
+        return None
+    try:
+        value = json.loads(text[start:end + 1])
+    except json.JSONDecodeError:
+        return None
+    if (not isinstance(value, dict) or set(value) != set(OUTPUT_KEYS) or not isinstance(value["figure_type"], str)
+            or not isinstance(value["description"], str) or not isinstance(value["visible_text"], list)
+            or not all(isinstance(item, str) for item in value["visible_text"])):
+        return None
+    return value
+
+
+def check_terms(sentence: str) -> list[str]:
+    """문장에서 페이지에 있는지 확인할 말이다. 숫자, 한중일 글자열, 따옴표 안 글, 대문자가 든 영문 단어(문장 첫 단어 제외)."""
+    terms = list(text_layer.numbers(sentence))
+    run = ""
+    for character in sentence + " ":
+        if text_layer.is_cjk(character):
+            run += character
+        elif run:
+            terms.append(run)
+            run = ""
+    terms += QUOTED.findall(sentence)
+    words = CAPITALIZED.findall(sentence)
+    first = re.match(r"\W*([A-Za-z0-9]+)", sentence)
+    terms += [w for i, w in enumerate(words) if not (i == 0 and first and first.group(1) == w)]
+    return terms
+
+
+def present(term: str, page_text: str, page_words: set, page_numbers: set) -> bool:
+    """확인할 말이 페이지 글자에 있는지다.
+
+    숫자는 숫자 토큰으로 본다. 한중일 글자가 든 말은 단어 경계가 없어 정규화한 글자열 포함으로 본다.
+    나머지는 단어 토큰(text_layer.word_tokens, 대소문자 무시)이 모두 페이지 단어에 있어야 한다. 문장부호 차이("User,")는 무시된다.
+    """
+    if text_layer.numbers(term) == [term]:
+        return term in page_numbers
+    if any(text_layer.is_cjk(ch) for ch in term):
+        return normalized(term) in page_text
+    return all(word in page_words for word in text_layer.word_tokens(term))
+
+
+def ground(output: dict, visible: list[str], evidence: list[dict], settings: dict) -> dict:
+    """근거 검사 결과다. 반환: {"figure_type", "visible_text", "description", "removed_visible_text", "removed_sentences",
+    "terms", "unverified_terms"}. terms·unverified_terms는 원래 출력에서 확인한 말과 페이지에 없던 말의 수다.
+    """
+    region = "\n".join(visible)
+    kept_visible, removed_visible = [], []
+    for item in output["visible_text"]:
+        if item.strip() and region and best_substring(item, region)[0] >= settings["min_similarity"]:
+            kept_visible.append(item.strip())
+        elif item.strip():
+            removed_visible.append(item)
+    page_text = normalized(" ".join(line["text"] for line in evidence))
+    page_words = {w for line in evidence for w in text_layer.word_tokens(line["text"])}
+    page_numbers = {n for line in evidence for n in text_layer.numbers(line["text"])}
+    kept, removed, terms, unverified = [], [], 0, 0
+    for sentence in SENTENCE_END.split(output["description"].strip()):
+        if not sentence:
+            continue
+        found = check_terms(sentence)
+        missing = [t for t in found if not present(t, page_text, page_words, page_numbers)]
+        terms += len(found)
+        unverified += len(missing)
+        if missing:
+            removed.append({"sentence": sentence, "missing": missing})
+        else:
+            kept.append(sentence)
+    return {"figure_type": output["figure_type"].strip(), "visible_text": kept_visible, "description": " ".join(kept),
+            "removed_visible_text": removed_visible, "removed_sentences": removed,
+            "terms": terms + len(output["visible_text"]), "unverified_terms": unverified + len(removed_visible)}
+
+
+def caption_content(grounded: dict) -> str:
+    """청크에 넣을 설명 글이다. 근거 검사를 통과한 칸만 잇는다. 남은 글자 칸·설명이 없으면 빈 글이다."""
+    parts = []
+    if grounded["visible_text"]:
+        parts.append("Visible text: " + "; ".join(grounded["visible_text"]) + ".")
+    if grounded["description"]:
+        parts.append(grounded["description"])
+    if parts and grounded["figure_type"]:
+        parts.insert(0, f"Figure type: {grounded['figure_type']}.")
+    return " ".join(parts)
+
+
+def caption_row(target: dict, text: str, index: int, block_label: str, evidence: dict) -> dict:
+    """채택한 설명의 add 행이다. 보강 행과 같은 필드라 청킹(chunking/run.py add_enrichment_row)이 그대로 읽는다."""
+    record, block = target["record"], target["block"]
+    source = (record.get("parsing") or {}).get("source")
+    return {"page_id": record["page_id"], "page_json": target["page_json"], "page_json_sha256": target["page_json_sha256"],
+            "id_origin": "project_generated", "kind": "add", "rule": RULE, "after_element_id": block["element_id"],
+            "block": {"element_id": f"{record['page_id']}:{source}:derived:{RULE}:{index}", "label": block_label,
+                      "content": text, "bbox_image_pixels": None, "bbox_pdf_points": None,
+                      "content_origin": CONTENT_ORIGIN, "visual_element_id": block["element_id"],
+                      "visual_label": block["label"], "described_bbox_pdf_points": block["bbox_pdf_points"]},
+            "evidence": evidence}
+
+
+class CaptionModel:
+    """Qwen3-VL Instruct 모델로 그림 한 장의 설명을 만든다. transformers·torch는 처음 쓸 때 불러온다(--check·테스트는 불러오지 않는다)."""
+
+    def __init__(self, config: dict):
+        # 외부 라이브러리: torch는 추론 스레드 수·자료형, transformers는 Qwen3-VL 모델(Qwen3VLForConditionalGeneration)과
+        # 이미지·채팅 형식 전처리(AutoProcessor)다. 공식 모델 카드의 사용 방식과 같은 클래스다.
+        import torch
+        from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
+
+        settings = config["model"]
+        torch.set_num_threads(settings["cpu_threads"])
+        self.torch = torch
+        self.config = config
+        # revision은 커밋 해시로 고정한다. 같은 모델 ID라도 가중치·채팅 형식이 바뀌면 설명이 달라진다.
+        self.processor = AutoProcessor.from_pretrained(settings["repo_id"], revision=settings["revision"])
+        self.model = Qwen3VLForConditionalGeneration.from_pretrained(
+            settings["repo_id"], revision=settings["revision"], dtype=getattr(torch, settings["dtype"]))
+        self.model.to(settings["device"]).eval()
+        # 끝 토큰 ID다. 생성 설정에 하나(int) 또는 여럿(list)으로 들어 있다.
+        eos = self.model.generation_config.eos_token_id
+        self.eos = {eos} if isinstance(eos, int) else set(eos or [])
+
+    def describe(self, image: Image.Image, prompt: str) -> dict:
+        """설명 글과 입력·출력 크기다. 탐욕 디코딩(do_sample=False)이라 같은 입력이면 같은 출력이다."""
+        messages = [{"role": "user", "content": [{"type": "image", "image": image},
+                                                 {"type": "text", "text": prompt}]}]
+        # size: 모델이 보는 이미지 픽셀 수 범위(shortest_edge=최소, longest_edge=최대 픽셀 수). 범위 밖이면 비율을 지켜 크기를 바꾼다.
+        # 설치된 transformers 5.x는 processor_kwargs로 넘겨야 적용된다(apply_chat_template의 다른 인자는 무시된다).
+        inputs = self.processor.apply_chat_template(
+            messages, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt",
+            processor_kwargs={"size": {"shortest_edge": self.config["min_pixels"],
+                                       "longest_edge": self.config["max_pixels"]}})
+        inputs = inputs.to(self.config["model"]["device"])
+        started = perf_counter()
+        with self.torch.inference_mode():
+            output = self.model.generate(**inputs, max_new_tokens=self.config["max_new_tokens"], do_sample=False)
+        generated = output[0, inputs["input_ids"].shape[1]:].tolist()
+        text = self.processor.decode(generated, skip_special_tokens=True).strip()
+        return {"text": text, "input_tokens": int(inputs["input_ids"].shape[1]),
+                "output_tokens": len(generated), "image_grid_thw": inputs["image_grid_thw"][0].tolist(),
+                # 끝 토큰 없이 최대 생성 길이에 닿았으면 설명이 잘렸을 수 있다.
+                "reached_max_new_tokens": len(generated) >= self.config["max_new_tokens"]
+                and not (generated and generated[-1] in self.eos),
+                "seconds": perf_counter() - started}
+
+
+def code_hashes() -> dict:
+    root = Path(__file__).resolve().parents[1]
+    files = [Path(__file__).parent / name for name in ("caption.py", "rerecognize.py", "quality_checks.py", "text_layer.py",
+                                                       "table_text_layer.py", "pdf_source.py", "result_store.py", "enrich.py",
+                                                       "ocr_agreement.py")]
+    files += sorted(Path(common.__file__).parent.glob("*.py"))
+    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}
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
+def caption_run(input_run: Path, config: dict, context: dict, model, max_targets: int | None = None) -> dict:
+    """대상 블록을 차례로 렌더링·설명하고 새 출력 폴더에 저장한 뒤 요약을 반환한다. model은 describe(image)를 제공한다."""
+    started = perf_counter()
+    parser = read_json(input_run / RUN_FILE)["parser"]
+    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
+    output = context["paths"]["output_root"] / f"caption_{parser}_{stamp}"
+    output.mkdir(parents=True, exist_ok=False)
+    (output / CROPS_DIRECTORY).mkdir()
+    write_json(output / RUN_FILE, {
+        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
+        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
+        "prompt_sha256": digest(config["prompt"].encode("utf-8")),
+        "input_run": str(input_run), "input_parser": parser, "input_run_json_sha256": file_hash(input_run / RUN_FILE),
+        "max_targets": max_targets, "quality_checks": LIMITS_RECORD, "code_sha256": code_hashes(),
+        "ocr_agreement_run": (str(context["paths"]["ocr_agreement_run"])
+                              if context["paths"].get("ocr_agreement_run") else None),
+        "environment": environment()})
+    targets = find_targets(input_run, config["labels"])
+    if max_targets is not None:
+        targets = targets[:max_targets]
+    agreement, agreement_used = None, None
+    if context["paths"].get("ocr_agreement_run"):
+        agreement, agreement_used = load_agreement(input_run, context["paths"]["ocr_agreement_run"])
+    evidence_cache = {}
+    # 원본 사본 해시는 추론 전에 모두 확인한다. 몇 시간 추론한 뒤 다른 PDF임을 알고 멈추지 않기 위해서다.
+    checked = {}
+    for target in targets:
+        record = target["record"]
+        pdf_path = input_run / document_path(record["document_id"], SOURCE_PDF_FILE)
+        if target["skip"]:
+            continue
+        if pdf_path not in checked:
+            checked[pdf_path] = file_hash(pdf_path)
+        if checked[pdf_path] != record["source_sha256"]:
+            raise ValueError(f"원본 사본의 sha256이 페이지 JSON과 다릅니다: {pdf_path}")
+    rows, attempts = [], []
+    # 결과는 블록마다 바로 한 줄씩 쓴다. 중간에 멈춰도 그때까지 만든 설명과 시도 기록이 남는다(summary.json은 끝까지 간 실행에만 있다).
+    with (output / BLOCKS_FILE).open("x", encoding="utf-8") as blocks_out, \
+            (output / ATTEMPTS_FILE).open("x", encoding="utf-8") as attempts_out:
+        def write(stream, item):
+            stream.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n")
+            stream.flush()
+
+        for index, target in enumerate(targets):
+            record, block = target["record"], target["block"]
+            attempt = {"element_id": block["element_id"], "page_json": target["page_json"], "label": block["label"]}
+            if target["skip"]:
+                attempts.append({**attempt, "status": target["skip"]})
+                write(attempts_out, attempts[-1])
+                continue
+            pdf_path = input_run / document_path(record["document_id"], SOURCE_PDF_FILE)
+            if target["page_json"] not in evidence_cache:
+                entry = (agreement or {}).get(target["page_json"])
+                if entry is not None and entry["sha256"] != target["page_json_sha256"]:
+                    raise ValueError(f"인식기 일치 기록의 페이지 JSON 해시가 다릅니다: {target['page_json']}")
+                found = None if agreement is None else (entry["lines"] if entry else {})
+                evidence_cache[target["page_json"]] = page_evidence(record, found, config["ocr_agreement"])
+            evidence_lines = evidence_cache[target["page_json"]]
+            visible = region_text(evidence_lines, block["bbox_pdf_points"])
+            prompt = config["prompt"].replace(VISIBLE_TEXT_SLOT, "\n".join(visible) if visible else NO_VISIBLE_TEXT)
+            dpi = caption_dpi(record, block["bbox_pdf_points"], config)
+            image = Image.fromarray(render_region(pdf_path, record["page_index"], block["bbox_pdf_points"], dpi))
+            crop = f"{CROPS_DIRECTORY}/{index:04d}.png"
+            image.save(output / crop)
+            try:
+                result = model.describe(image, prompt)
+            except RuntimeError as exc:
+                # 메모리 부족 같은 추론 오류는 그 블록만 기록하고 다음 블록으로 간다(torch는 이런 오류를 RuntimeError로 낸다).
+                attempts.append({**attempt, "status": MODEL_ERROR, "crop": crop, "error": f"{type(exc).__name__}: {exc}"})
+                write(attempts_out, attempts[-1])
+                continue
+            status, findings = judge(result["text"], block["label"], config["rejection_rules"])
+            grounded, content = None, ""
+            if status == ACCEPTED:
+                parsed = parse_output(result["text"])
+                if parsed is None:
+                    status = INVALID_FORMAT
+                else:
+                    grounded = ground(parsed, visible, evidence_lines, config["grounding"])
+                    content = caption_content(grounded)
+                    status = ACCEPTED if content else EMPTY_AFTER_GROUNDING
+            evidence = {"crop": crop, "crop_size": list(image.size), "dpi": dpi, "findings": findings,
+                        "visible_text_given": visible, "grounding": grounded,
+                        **{k: result[k] for k in ("input_tokens", "output_tokens", "image_grid_thw",
+                                                  "reached_max_new_tokens", "seconds")}}
+            attempts.append({**attempt, "status": status, "text": result["text"], **evidence})
+            write(attempts_out, attempts[-1])
+            if status == ACCEPTED:
+                rows.append(caption_row(target, content, len(rows), config["block_label"], evidence))
+                write(blocks_out, rows[-1])
+            print(json.dumps({"element_id": block["element_id"], "status": status,
+                              "output_tokens": result["output_tokens"], "seconds": round(result["seconds"], 1)},
+                             ensure_ascii=False), flush=True)
+    statuses = {}
+    for attempt in attempts:
+        statuses[attempt["status"]] = statuses.get(attempt["status"], 0) + 1
+    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run), "input_parser": parser,
+               "output_dir": str(output), "targets": len(targets), "accepted": len(rows), "by_status": statuses,
+               "reached_max_new_tokens": sum(bool(a.get("reached_max_new_tokens")) for a in attempts),
+               "model_seconds": sum(a.get("seconds", 0.0) for a in attempts),
+               # 근거 검사(404쪽 파싱 기준 B4): 모델 출력에서 확인한 말 중 페이지(또는 그림 영역)에 없던 말의 수다.
+               "grounding_terms": sum((a.get("grounding") or {}).get("terms", 0) for a in attempts),
+               "grounding_unverified_terms": sum((a.get("grounding") or {}).get("unverified_terms", 0) for a in attempts),
+               "ocr_agreement_run": agreement_used,
+               "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
+               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
+    write_json(output / SUMMARY_FILE, summary)
+    return summary
+
+
+def main(argv: list[str] | None = None) -> int:
+    cli = argparse.ArgumentParser(description="그림·차트 블록의 VLM 그림 설명 생성")
+    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="그림 설명 설정 JSON")
+    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 파싱 실행 폴더")
+    cli.add_argument("--max-targets", type=int, help="앞에서부터 이 수의 대상만 처리(동작 확인용). 실행 기록에 남는다")
+    cli.add_argument("--check", action="store_true", help="대상 목록만 출력. 모델 로딩·다운로드·파일 생성 없음")
+    options = cli.parse_args(argv)
+    try:
+        config, context = load_config(options.config)
+        if options.max_targets is not None and options.max_targets < 1:
+            raise ValueError("--max-targets는 1 이상이어야 합니다.")
+        if options.input_run:
+            context["paths"]["input_run"] = options.input_run.resolve()
+            config = {**config, "input_run": str(context["paths"]["input_run"])}
+        input_run = context["paths"]["input_run"]
+        if options.check:
+            targets = find_targets(input_run, config["labels"])
+            print(json.dumps({"status": "configuration_valid", "input_run": str(input_run), "targets": len(targets),
+                              "skipped": sum(bool(t["skip"]) for t in targets),
+                              "by_label": {label: sum(t["block"]["label"] == label for t in targets)
+                                           for label in config["labels"]}}, ensure_ascii=False))
+            return 0
+        summary = caption_run(input_run, config, context, CaptionModel(config), options.max_targets)
+        print(json.dumps({k: summary[k] for k in ("output_dir", "targets", "accepted", "by_status")}, ensure_ascii=False))
+        return 0
+    except (OSError, ValueError, TypeError, KeyError) as exc:
+        cli.exit(2, f"그림 설명 실패: {exc}\n")
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())

```

### parsing/enrich.py

added / verified

```diff
--- before/parsing/enrich.py
+++ after/parsing/enrich.py
@@ -0,0 +1,831 @@
+"""끝난 파싱 실행의 저장된 원시 결과로 파생 블록·대체 내용을 계산하는 후처리 단계다. 모델을 다시 돌리지 않는다.
+
+전체 위치: PDF → 파싱(outputs/parsing_*) → 보강〔현재〕(outputs/enrichment_*) → 청킹
+입력: configs/enrichment.json(입력 실행·규칙별 설정), 입력 실행의 selection.json·페이지 JSON(parsing.raw·native·images),
+      표 후보 B를 만들 때 documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본, sha256 확인).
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
+- table_text_layer(P-10·P-11·P-13·P-14·P-09, 두 파서): 표를 텍스트층으로 다시 만든 표와 대조한다(table_text_layer.py).
+  열 수·빠진 숫자·행 정렬 중 하나가 틀리고 텍스트층으로 다시 만든 표가 clean_grid 검사를 통과하면 표를 그 표로 바꾼다. 아니면 칸 단위로만 고친다.
+  기호 칸(칸 상자 안 텍스트층 한 글자), 빈 머리글 칸(모델 표에 없는 텍스트층 머리글), 빈 아이콘 칸(PDF 이미지)이다.
+- visual_text_layer_lines(P-06, 두 파서): 그림 블록 출력에 없는 텍스트층 줄이 있으면, 그 줄이 든 문단을 그림 바로 뒤
+  파생 블록으로 넣는다. 원래 그림 내용은 바꾸지 않는다.
+- text_layer_text(P-23, 두 파서): 평문 블록의 텍스트층 단어 재현율이 기준 미만이면(OCR이 작은 글씨를 깨뜨림) 블록 내용을
+  블록 안 텍스트층 줄을 다시 묶은 글로 바꾼다. 대상 선정은 규칙 검사의 text_block_text_layer_recall 신호와 같은 함수다.
+- icon_ocr_tokens(P-24, Structure): region_ocr·dropped_layout이 묶는 그림 속 OCR 줄 중, 글자 수가 기준 이하이고 점수가 기준 미만이며
+  텍스트층 단어가 없는 자리에 있고 문자 체계가 문서 텍스트층에도 같은 그림의 점수 높은 줄에도 없는 줄(아이콘을 한자로 읽은 글자)을 뺀다.
+  뺀 글자와 점수는 근거에 남긴다.
+  문서 텍스트층에 글자가 없으면(스캔 문서) 비교할 근거가 없어 거르지 않는다.
+- ocr_agreement(P-24, Structure, icon_ocr_tokens 대신 쓰는 규칙): 인식기 일치 기록(parsing/ocr_agreement.py)에서 원래 OCR 줄을
+  min_similarity 이상으로 다시 읽은 인식기가 min_support개 미만인 줄을 region_ocr·dropped_layout이 묶는 줄에서 뺀다.
+  줄 자리에 텍스트층 단어가 있으면 원문이 있다는 뜻이라 빼지 않는다. 뺀 글자와 인식기별 유사도는 근거에 남긴다.
+  두 규칙을 함께 켜면 어느 쪽이 뺐는지 나눌 수 없어 멈춘다.
+표 처리 순서(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 2.4절): table_text_layer는 모델 표 검사에서 문제가 있으면
+  후보 A(텍스트층으로 다시 만든 표) → 후보 B(선 기준 표 추출, 원본 PDF의 벡터 그래픽) 순서로 같은 채택 검사를 하고, 통과한 후보가
+  없거나 문제가 없으면 칸 글자 교정(단어열 정렬)과 기호 칸·빈 아이콘 칸·빈 머리글 채우기를 한다.
+  표 재분할이 더한 조각 표(add 행)에도 같은 순서를 적용하고, 결과는 조각 표의 파생 요소 ID에 대한 replace 행이다.
+줄 묶음 순서(P-03): regroup은 다시 묶은 문단을 XY-cut 순서로 놓는다. 나란히 놓인 도식의 글이 위→아래 순서로 섞이지 않게 한다.
+앞 단계 결과(base_runs): 재인식·표 재분할이 바꾼 블록은 바뀐 내용을 기준으로 규칙을 계산하고, 행에 그 기준을 남긴다.
+청킹은 original_content_sha256이 앞 단계 내용의 해시와 같을 때만 이어서 적용한다.
+원래 페이지 JSON은 읽기만 한다. 파생 값은 모두 id_origin=project_generated와 content_origin으로 출처를 남긴다.
+"""
+
+# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, html은 표 칸 글자 이스케이프·복원, json은 JSONL,
+# re는 글자 정규화, statistics는 줄 높이 중앙값, Path는 경로, perf_counter는 경과 시간이다.
+import argparse
+from datetime import datetime, timezone
+from html import escape, unescape
+import json
+from pathlib import Path
+import re
+import statistics
+from time import perf_counter
+
+# 내부 모듈: common은 엄격한 JSON·배타적 저장·해시, pdf_source는 선정 목록 검증, result_store는 실행 폴더의 파일 규칙,
+# text_layer는 텍스트층 단어·줄과 사각형 계산을 맡는다. quality_checks는 표 열 수(TableGrid)·기준값(LIMITS)·
+# 그림 속 빠진 줄(missing_visual_lines)과 읽을 수 있는 크기의 그림 속 줄(visual_lines)을 규칙 검사와 같은 함수로 계산하고, table_text_layer는 표 격자 대조를 맡는다.
+# vector_graphics는 원본 사본을 열어(sha256 확인) 선 기준 표 후보를 만든다.
+import common
+from common.files import digest, file_hash, read_json, write_json
+from .pdf_source import load_selection
+from .quality_checks import (LIMITS, LIMITS_RECORD, TEXT_BLOCK_LABELS, TableGrid, missing_visual_lines, text_block_recall,
+                             visual_lines)
+from .result_store import SELECTION_FILE, document_id, document_path, page_stem
+from . import table_text_layer, text_layer, vector_graphics
+
+DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "enrichment.json"
+CONFIG_SCHEMA = "project.enrichment.v2"
+CONFIG_FIELDS = frozenset({"schema_version", "input_run", "base_runs", "output_root", "rules", "regroup", "dropped_layout",
+                           "uncovered_text_layer", "table_text_layer", "ocr_agreement"})
+RULES = ("region_ocr", "dropped_layout", "table_text_layer", "table_unplaced_ocr", "table_pdf_images",
+         "uncovered_text_layer", "visual_text_layer_lines", "text_layer_text", "icon_ocr_tokens", "ocr_agreement")
+# 인식기 일치 판정 설정이다. run은 ocr_agreement 실행 폴더(규칙을 쓰지 않으면 null), min_similarity는 인식기 하나가 원래 줄을
+# 같은 글자로 읽었다고 볼 유사도(0~1), min_support는 그런 인식기가 몇 개 있어야 줄을 믿을지다.
+OCR_AGREEMENT_FIELDS = frozenset({"run", "min_similarity", "min_support"})
+REGROUP_FIELDS = frozenset({"line_overlap_ratio", "same_line_gap_ratio", "paragraph_gap_ratio", "xycut_gap_ratio"})
+DROPPED_FIELDS = frozenset({"labels", "min_score", "match_iou"})
+UNCOVERED_FIELDS = frozenset({"min_lines"})
+# 텍스트층 줄·칸 묶음 기준(table_row_y_tolerance·table_cell_gap)은 규칙 검사의 표 열 수·행 정렬 신호와 같은 값이어야 해서
+# 여기 두지 않고 기준값 설정(configs/quality_checks.json)에서 읽는다.
+TABLE_TEXT_LAYER_FIELDS = frozenset({"cell_image_min_coverage"})
+# 그림 라벨이다. visual_text_layer_lines는 규칙 검사의 그림 단어 재현율과 같은 라벨을 본다.
+VISUAL_LABELS = frozenset({"image", "chart"})
+# 표 안 아이콘 칸에 넣는 그림 표시다. 청킹(chunking/tables.py)은 <img>를 [image] 표시로 바꾼다.
+CELL_IMAGE_TAG = '<img alt="pdf_image_xref_{xref}" />'
+# 앞 단계 실행의 결과 형식이다. 재인식(rerecognize.py)은 status, 표 재분할(table_resplit.py)은 kind를 쓴다.
+REREC_ACCEPTED = "accepted"
+# 원시 OCR 줄을 쓰는 규칙은 PP-StructureV3 결과에만 있다. VL은 생성 글자만 남아 OCR 줄이 없다.
+STRUCTURE_SOURCE = "pp_structure_v3"
+OCR_RULES = frozenset({"region_ocr", "dropped_layout", "table_unplaced_ocr"})
+RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
+RUN_FILE, BLOCKS_FILE, SUMMARY_FILE = "run.json", "blocks.jsonl", "summary.json"
+# 인식기 일치 기록(parsing/ocr_agreement.py)의 줄 파일 이름이다.
+AGREEMENT_LINES_FILE = "lines.jsonl"
+
+
+def load_config(path: Path) -> tuple[dict, dict]:
+    path = Path(path).resolve()
+    config = read_json(path)
+    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
+        raise ValueError(f"보강 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
+    if not isinstance(config["rules"], list) or not set(config["rules"]) <= set(RULES):
+        raise ValueError(f"rules는 {RULES} 중에서 고른 목록이어야 합니다.")
+    for key, fields in (("regroup", REGROUP_FIELDS), ("dropped_layout", DROPPED_FIELDS),
+                        ("uncovered_text_layer", UNCOVERED_FIELDS), ("table_text_layer", TABLE_TEXT_LAYER_FIELDS)):
+        if not isinstance(config[key], dict) or set(config[key]) != fields:
+            raise ValueError(f"{key} 필드를 확인하세요: {sorted(fields)}")
+    if not isinstance(config["base_runs"], list) or not all(isinstance(item, str) for item in config["base_runs"]):
+        raise ValueError("base_runs는 실행 폴더 경로 문자열 목록이어야 합니다.")
+    agreement = config["ocr_agreement"]
+    if not isinstance(agreement, dict) or set(agreement) != OCR_AGREEMENT_FIELDS:
+        raise ValueError(f"ocr_agreement 필드를 확인하세요: {sorted(OCR_AGREEMENT_FIELDS)}")
+    if not isinstance(agreement["min_similarity"], (int, float)) or not 0 <= agreement["min_similarity"] <= 1:
+        raise ValueError("ocr_agreement.min_similarity는 0 이상 1 이하의 수여야 합니다.")
+    if type(agreement["min_support"]) is not int or agreement["min_support"] < 1:
+        raise ValueError("ocr_agreement.min_support는 1 이상의 정수여야 합니다.")
+    if "ocr_agreement" in config["rules"]:
+        if not isinstance(agreement["run"], str):
+            raise ValueError("ocr_agreement 규칙에는 인식기 일치 실행 폴더(ocr_agreement.run)가 필요합니다.")
+        if "icon_ocr_tokens" in config["rules"]:
+            raise ValueError("icon_ocr_tokens와 ocr_agreement는 함께 켤 수 없습니다(어느 규칙이 뺐는지 나눌 수 없음).")
+    base = path.parent
+    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve(),
+             "base_runs": [(base / item).resolve() for item in config["base_runs"]],
+             "ocr_agreement_run": (base / agreement["run"]).resolve() if isinstance(agreement["run"], str) else None}
+    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}
+
+
+def load_base(input_run: Path, folders: list[Path]) -> tuple[dict, list]:
+    """앞 단계(재인식·표 재분할)가 바꾼 블록 내용이다. 입력 실행 run.json 해시가 같은 실행만 쓴다.
+
+    반환: ({element_id: {"content", "content_sha256", "stage", "run", "bbox_pdf_points", "pieces"}}, 쓴 실행 기록 목록).
+    bbox_pdf_points는 내용이 다루는 영역이다. 표 재분할의 표 분할은 원래 상자 중 첫 조각만 바꾸므로 그 조각 영역이고,
+    나머지 조각 표(파생 블록)는 pieces에 둔다. 표에 못 들어간 글자를 셀 때 다른 조각에 들어간 글자를 빼고,
+    조각 표에도 표 처리 순서를 적용하기 위해서다. pieces: [{"element_id", "content", "bbox_pdf_points"}].
+    같은 블록을 두 실행이 바꾸면 어느 쪽이 기준인지 정할 수 없어 멈춘다.
+    """
+    run_hash = file_hash(input_run / RUN_FILE)
+    contents, used, pieces = {}, [], {}
+    for folder in folders:
+        record = read_json(folder / RUN_FILE)
+        if record.get("input_run_json_sha256") != run_hash:
+            continue
+        stage = "rerecognition" if folder.name.startswith("rerecognition_") else "table_resplit"
+        used.append({"path": str(folder), "stage": stage, "run_json_sha256": file_hash(folder / RUN_FILE),
+                     "blocks_jsonl_sha256": file_hash(folder / BLOCKS_FILE)})
+        for line in (folder / BLOCKS_FILE).read_text(encoding="utf-8").splitlines():
+            row = json.loads(line)
+            if stage == "table_resplit" and row.get("kind") == "add":
+                pieces.setdefault(row["block"]["table_element_id"], []).append(
+                    {key: row["block"][key] for key in ("element_id", "content", "bbox_pdf_points")}
+                    | {"stage": stage, "run": folder.name})
+                continue
+            accepted = row.get("status") == REREC_ACCEPTED if stage == "rerecognition" else row.get("kind") == "replace"
+            if not accepted:
+                continue
+            if row["element_id"] in contents:
+                raise ValueError(f"앞 단계 결과 둘이 같은 블록을 바꿉니다: {row['element_id']}")
+            contents[row["element_id"]] = {"content": row["content"], "content_sha256": row["content_sha256"],
+                                           "stage": stage, "run": folder.name,
+                                           "bbox_pdf_points": row.get("content_bbox_pdf_points"), "pieces": []}
+    for element_id, found in pieces.items():
+        if element_id in contents:
+            contents[element_id]["pieces"] = found
+    return contents, used
+
+
+def load_agreement(input_run: Path, folder: Path) -> tuple[dict, dict]:
+    """인식기 일치 기록(ocr_agreement 실행)을 페이지별로 읽는다. 입력 실행 run.json 해시가 다르면 다른 파싱 결과라 멈춘다.
+
+    반환: ({page_json: {"sha256": 페이지 JSON 해시, "lines": {OCR 줄 index: 기록 행}}}, 쓴 실행 기록).
+    """
+    record = read_json(folder / RUN_FILE)
+    if record.get("input_run_json_sha256") != file_hash(input_run / RUN_FILE):
+        raise ValueError(f"인식기 일치 기록의 입력 실행이 보강 입력 실행과 다릅니다: {folder}")
+    # 중간에 멈춘 실행은 lines.jsonl이 일부 페이지만 담아, 빠진 페이지의 줄을 모두 남기게 된다. 끝까지 간 실행만 받는다.
+    summary_path = folder / SUMMARY_FILE
+    if not summary_path.is_file() or read_json(summary_path).get("status") != "completed":
+        raise ValueError(f"끝나지 않은 인식기 일치 기록입니다(summary.json 없음): {folder}")
+    if read_json(summary_path).get("lines_jsonl_sha256") != file_hash(folder / AGREEMENT_LINES_FILE):
+        raise ValueError(f"인식기 일치 기록의 lines.jsonl 해시가 요약과 다릅니다: {folder}")
+    pages = {}
+    for line in (folder / AGREEMENT_LINES_FILE).read_text(encoding="utf-8").splitlines():
+        row = json.loads(line)
+        page = pages.setdefault(row["page_json"], {"sha256": row["page_json_sha256"], "lines": {}})
+        page["lines"][row["index"]] = row
+    return pages, {"path": str(folder), "run_json_sha256": file_hash(folder / RUN_FILE),
+                   "lines_jsonl_sha256": file_hash(folder / AGREEMENT_LINES_FILE)}
+
+
+def agreement_support(row: dict, min_similarity: float) -> int:
+    """원래 OCR 줄을 min_similarity 이상으로 다시 읽은 인식기 수다. 판정하지 못한 인식기(유사도 None)는 세지 않는다."""
+    return sum(found["similarity"] is not None and found["similarity"] >= min_similarity
+               for found in row["readers"].values())
+
+
+def agreement_judged(row: dict) -> bool:
+    """판정한 인식기가 하나라도 있는지다. 모든 인식기가 판정하지 못한 줄(예: VLM 출력이 잘리고 PP-OCR이 없음)은 남긴다."""
+    return any(found["similarity"] is not None for found in row["readers"].values())
+
+
+def agreement_tokens(lines: list[dict], agreement: dict, words: list[dict], matrix: list,
+                     settings: dict) -> tuple[list, list]:
+    """그림 속 OCR 줄을 (남길 줄, 인식기가 지지하지 않아 뺄 줄)로 나눈다(규칙 ocr_agreement).
+
+    지지한 인식기가 min_support개 미만이고 줄 자리에 텍스트층 단어 중심이 없으면 뺀다. 기록이 없는 줄과 판정한 인식기가
+    없는 줄은 근거가 없어 남기고, 그 수를 dropped 대신 unjudged로 센다(호출부가 근거에 남긴다).
+    """
+    kept, dropped = [], []
+    for line in lines:
+        row = agreement.get(line["index"])
+        if row is None or not agreement_judged(row):
+            kept.append({**line, "unjudged": True})
+            continue
+        if agreement_support(row, settings["min_similarity"]) >= settings["min_support"]:
+            kept.append(line)
+            continue
+        box_pdf = to_pdf(line["box"], matrix)
+        if any(text_layer.center_inside(w["bbox"], box_pdf) for w in words):
+            kept.append(line)
+            continue
+        dropped.append({"text": line["text"], "score": line["score"], "box": line["box"],
+                        "similarity": {name: found["similarity"] for name, found in row["readers"].items()}})
+    return kept, dropped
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
+    """원시 결과의 페이지 OCR 줄이다. 좌표는 렌더링 이미지 픽셀. 반환: [{"index", "text", "box", "score"}].
+
+    점수(rec_scores)가 없는 기록은 score가 None이다. index는 rec_texts 안 원래 위치다. 빈 줄을 빼도 바뀌지 않아
+    인식기 일치 기록(ocr_agreement)과 같은 줄을 가리키는 열쇠로 쓴다.
+    """
+    ocr = raw.get("overall_ocr_res") or {}
+    texts, boxes = ocr.get("rec_texts", []), ocr.get("rec_boxes", [])
+    scores = ocr.get("rec_scores") or [None] * len(texts)
+    return [{"index": index, "text": text, "box": list(map(float, box)), "score": None if score is None else float(score)}
+            for index, (text, box, score) in enumerate(zip(texts, boxes, scores)) if text.strip()]
+
+
+def icon_tokens(lines: list[dict], words: list[dict], matrix: list, document_scripts: set) -> tuple[list, list]:
+    """그림 속 OCR 줄을 (남길 줄, 아이콘으로 보고 뺄 줄)로 나눈다(P-24, 계획 4.2절).
+
+    lines는 그림 하나 안의 OCR 줄이다. 다섯 조건을 모두 만족해야 뺀다. 줄 자리(PDF point로 바꾼 줄 상자)에 텍스트층 단어 중심이 없고,
+    글자 수가 icon_token_max_chars 이하, 점수가 icon_token_max_score 미만이며, 문자 체계(text_layer.scripts)가 문서 텍스트층에도,
+    같은 그림의 점수 기준 이상 OCR 줄에도 없다.
+    마지막 조건은 계획(4.2절)에 없던 것으로, 27쪽에 적용해 보고 더했다. Toyota p7 피라미드 그림의 일본어 손글씨 조각(段是 0.40,
+    关丘 0.37, 股 0.46)은 아이콘이 아니라 실제 글자를 잘못 읽은 것이고, 같은 그림에 점수 0.5 이상인 일본어 줄(需要者の支持 0.87)이 있다.
+    숫자·기호만 있는 줄(✓)은 문자 체계가 없어 빼지 않는다. document_scripts가 비면(텍스트층 없는 문서) 아무것도 빼지 않는다.
+    """
+    confident = {name for line in lines if line["score"] is not None and line["score"] >= LIMITS["icon_token_max_score"]
+                 for name in text_layer.scripts(line["text"])}
+    kept, dropped = [], []
+    for line in lines:
+        text = line["text"].strip()
+        found = text_layer.scripts(text)
+        box_pdf = to_pdf(line["box"], matrix)
+        if (document_scripts and found and not found & (document_scripts | confident)
+                and len(text) <= LIMITS["icon_token_max_chars"]
+                and line["score"] is not None and line["score"] < LIMITS["icon_token_max_score"]
+                and not any(text_layer.center_inside(w["bbox"], box_pdf) for w in words)):
+            dropped.append({"text": line["text"], "score": line["score"], "box": line["box"]})
+        else:
+            kept.append(line)
+    return kept, dropped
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
+    paragraphs = [{"text": " ".join(r["text"] for r in g["rows"]), "box": g["box"]} for g in groups]
+    gap = settings["xycut_gap_ratio"] * statistics.median(height(line["box"]) for line in lines) if lines else 0.0
+    return xycut(paragraphs, gap)
+
+
+def xycut(items: list[dict], min_gap: float) -> list[dict]:
+    """문단 상자를 XY-cut 순서로 놓는다(P-03).
+
+    가로 투영에 min_gap 이상의 빈 틈이 있으면 그 틈에서 열로 나눠 왼쪽 열부터, 없으면 세로 투영의 틈에서 행으로 나눠
+    위쪽부터 놓고, 나뉜 조각 안에서 되풀이한다. 틈이 없는 묶음은 위→아래, 왼쪽→오른쪽이다.
+    나란히 놓인 두 도식의 글이 높이 순서로 번갈아 나오지 않게 한다.
+    나누기는 표 재분할과 같은 text_layer.xycut_regions이고, 여기서는 나뉜 조각의 순서만 쓴다.
+    """
+    if not items:
+        return []
+    region = [min(i["box"][0] for i in items), min(i["box"][1] for i in items),
+              max(i["box"][2] for i in items), max(i["box"][3] for i in items)]
+    return [item for _, part in text_layer.xycut_regions(items, region, min_gap)
+            for item in sorted(part, key=lambda item: (item["box"][1], item["box"][0]))]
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
+def read_into_table(box_pdf: list, words: list[dict], content: str) -> bool:
+    """OCR 항목 자리의 텍스트층 글자가 이미 표에 들어 있는지 본다. 그렇다면 그 OCR 항목은 같은 글자를 잘못 읽은 것이다.
+
+    텍스트층 대조(table_text_layer)가 표 칸을 고치면(J→✓, 一→-, s→$) 원래 OCR 글자는 표에서 사라진다. 이 항목을
+    "표에 못 들어간 글자"로 남기면 틀린 글자가 파생 블록으로 되살아난다. 텍스트층이 없거나 그 자리에 단어가 없으면 False다.
+    """
+    layer = [w for w in words if text_layer.center_inside(w["bbox"], box_pdf)]
+    if not layer:
+        return False
+    tokens = set(text_layer.word_tokens(re.sub(r"<[^>]*>", " ", content)))
+    plain = unescape(re.sub(r"<[^>]*>", " ", content))
+    for word in layer:
+        word_tokens = text_layer.word_tokens(word["text"])
+        # 글자 토큰이 없는 기호(✓, $, -)는 표 글자 안에 그대로 있는지 본다.
+        if not (set(word_tokens) <= tokens if word_tokens else word["text"].strip() in plain):
+            return False
+    return True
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
+def page_rows(record: dict, page_json: str, page_hash: str, config: dict, base: dict | None = None,
+              document_scripts: set | None = None, pdf_page=None, agreement: dict | None = None) -> list[dict]:
+    """페이지 하나의 처리 목록이다. 모든 행에 페이지 JSON 경로·해시를 붙여 청킹이 같은 입력인지 확인하게 한다.
+
+    base: load_base()의 {element_id: 앞 단계 내용}. 그 블록은 앞 단계 내용을 기준으로 규칙을 계산한다.
+    document_scripts: 같은 문서 텍스트층의 문자 체계 집합(icon_ocr_tokens). None이면 그 규칙을 적용하지 않는다.
+    pdf_page: 원본 사본의 이 페이지(pymupdf.Page). 있으면 표 후보 B(선 기준 표 추출)를 만든다.
+    agreement: 이 페이지의 인식기 일치 기록 {OCR 줄 index: 행}(ocr_agreement). None이면 그 규칙을 적용하지 않는다.
+    """
+    parsing = record.get("parsing") or {}
+    blocks = parsing.get("blocks") or []
+    raw = (parsing.get("raw") or {}).get("res") or {}
+    matrix = record["render"]["pixel_to_pdf_matrix"]
+    rules = set(config["rules"])
+    structure = parsing.get("source") == STRUCTURE_SOURCE
+    has_layer = text_layer.has_text_layer(record)
+    words = text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if has_layer else []
+    images = (record.get("images") or {}).get("items") or []
+    common_fields = {"page_id": record["page_id"], "page_json": page_json, "page_json_sha256": page_hash,
+                     "id_origin": "project_generated"}
+    base = base or {}
+    # 블록별 지금 내용이다. 앞 단계가 바꾼 블록은 그 내용에서 시작하고, 이 단계의 대체도 차례로 반영한다.
+    current = {b["element_id"]: base[b["element_id"]]["content"] if b["element_id"] in base else b["content"]
+               for b in blocks}
+    rows, replaced = [], set()
+    added = 0
+
+    def derived_id(rule):
+        nonlocal added
+        added += 1
+        return f"{record['page_id']}:{parsing.get('source')}:derived:{rule}:{added - 1}"
+
+    def replace(block, rule, content, origin, evidence):
+        """블록 내용을 바꾸는 행이다. 한 실행에서 한 블록은 한 번만 바꾼다(청킹이 대체 하나만 적용)."""
+        eid = block["element_id"]
+        if eid in replaced:
+            raise ValueError(f"한 보강 실행에서 같은 블록을 두 규칙이 바꿉니다: {eid}")
+        replaced.add(eid)
+        row = {**common_fields, "kind": "replace", "rule": rule, "element_id": eid, "label": block["label"],
+               "content": content, "content_sha256": digest(content.encode("utf-8")), "content_origin": origin,
+               "original_content_sha256": digest(current[eid].encode("utf-8")), "evidence": evidence}
+        if eid in base:
+            row["base"] = {k: base[eid][k] for k in ("stage", "run", "content_sha256")}
+        elif "base" in block:
+            # 표 재분할 조각 표(파생 블록): 그 조각을 만든 실행과 원래 내용 해시다.
+            row["base"] = {"stage": block["base"]["stage"], "run": block["base"]["run"],
+                           "content_sha256": digest(block["base"]["content"].encode("utf-8"))}
+        current[eid] = content
+        rows.append(row)
+
+    lines = ocr_lines(raw) if structure else []
+    block_boxes = [b["bbox_image_pixels"] for b in blocks if b.get("bbox_image_pixels")]
+    filter_icons = "icon_ocr_tokens" in rules and document_scripts is not None
+    filter_agreement = "ocr_agreement" in rules and agreement is not None
+
+    def picture_lines(found):
+        """그림 영역 OCR 줄에 아이콘 글자 거르기나 인식기 일치 판정을 적용한다. 반환: (남길 줄, 근거에 넣을 사전)."""
+        if filter_agreement:
+            kept, dropped = agreement_tokens(found, agreement, words, matrix, config["ocr_agreement"])
+            unjudged = sum(bool(l.get("unjudged")) for l in kept)
+            return kept, ({"ocr_agreement": dropped} if dropped else {}) | (
+                {"ocr_agreement_unjudged": unjudged} if unjudged else {})
+        if not filter_icons:
+            return found, {}
+        kept, dropped = icon_tokens(found, words, matrix, document_scripts)
+        return kept, ({"icon_ocr_tokens": dropped} if dropped else {})
+
+    if structure and "region_ocr" in rules:
+        for block in blocks:
+            if block["label"] not in VISUAL_LABELS or not block.get("bbox_image_pixels"):
+                continue
+            inside = [l for l in lines if text_layer.center_inside(l["box"], block["bbox_image_pixels"])]
+            if not inside:
+                continue
+            # 거른 뒤 남은 줄이 없으면(그림 속 글자가 모두 아이콘 글자) 빈 내용으로 바꾼다. 원래 내용은 같은 쓰레기 글자를 담은
+            # 라이브러리 줄 묶음이나 검증 없는 차트 표라 되살리지 않는다. 뺀 글자는 근거에 남고, 청킹은 빈 그림 블록을 제외 기록으로 남긴다.
+            inside, filtered = picture_lines(inside)
+            groups = regroup(inside, config["regroup"])
+            replace(block, "region_ocr", "\n".join(g["text"] for g in groups), "region_ocr_regrouped",
+                    {"ocr_lines": len(inside), "groups": len(groups), **filtered,
+                     # chart의 원래 내용은 차트→표 모델이 만든 표다. 지우지 않고 출처만 남긴다.
+                     "replaced_origin": "chart_to_table_model_generated" if block["label"] == "chart"
+                     else "library_line_grouping"})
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
+            orphan, filtered = picture_lines(orphan)
+            if not orphan:
+                continue
+            groups = regroup(orphan, config["regroup"])
+            box_pdf = to_pdf(coordinate, matrix)
+            rows.append({**common_fields, "kind": "add", "rule": "dropped_layout", **insert_position(blocks, box_pdf),
+                         "block": {"element_id": derived_id("dropped_layout"), "label": box["label"],
+                                   "content": "\n".join(g["text"] for g in groups), "bbox_image_pixels": coordinate,
+                                   "bbox_pdf_points": box_pdf, "content_origin": "dropped_layout_region_ocr"},
+                         "evidence": {"layout_score": box["score"], "ocr_lines": len(orphan), **filtered}})
+            block_boxes.append(coordinate)
+
+    # 표 재분할이 더한 조각 표다. 원래 표 블록의 base에 딸려 있고, 이 단계의 대체도 차례로 반영한다.
+    pieces = {block["element_id"]: (base.get(block["element_id"]) or {}).get("pieces", []) for block in blocks}
+    for found in pieces.values():
+        for piece in found:
+            current[piece["element_id"]] = piece["content"]
+    if "table_text_layer" in rules:
+        targets = [(block, (base.get(block["element_id"]) or {}).get("bbox_pdf_points") or block["bbox_pdf_points"],
+                    raw if structure else {})
+                   for block in blocks if block["label"] == "table" and block.get("bbox_pdf_points")]
+        # 조각 표는 칸 상자(원시 결과)가 없으므로 raw 없이 대조한다. 파생 블록이라 base 출처를 행에 직접 남긴다.
+        targets += [({"element_id": piece["element_id"], "label": "table", "base": piece}, piece["bbox_pdf_points"], {})
+                    for found in pieces.values() for piece in found]
+        for block, region, table_raw in targets:
+            row = table_text_layer_row(region, current[block["element_id"]], table_raw, matrix,
+                                       words, images, config["table_text_layer"], pdf_page)
+            if row is not None:
+                replace(block, "table_text_layer", *row)
+
+    if structure and "table_unplaced_ocr" in rules:
+        tables = [b for b in blocks if b["label"] == "table"]
+        for result in raw.get("table_res_list", []):
+            block = next((b for b in tables if b["content"] == result.get("pred_html")), None)
+            prediction = result.get("table_ocr_pred") or {}
+            if block is None:
+                continue
+            # 이 단계나 앞 단계가 표를 바꿨으면 바뀐 표에 없는 글자만 남긴다. 표 분할의 다른 조각 표도 같은 표로 본다.
+            content = " ".join([current[block["element_id"]], *(current[p["element_id"]] for p in pieces[block["element_id"]])])
+            table_tokens = text_layer.word_tokens(re.sub(r"<[^>]*>", " ", content))
+            missing = [{"text": t, "box": list(map(float, b))}
+                       for t, b in zip(prediction.get("rec_texts", []), prediction.get("rec_boxes", []))
+                       if t.strip() and not placed(t, table_tokens)
+                       and not read_into_table(to_pdf(list(map(float, b)), matrix), words, content)]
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
+        for block in blocks:
+            if block["label"] != "table" or not block.get("bbox_pdf_points"):
+                continue
+            inside = [{"xref": item.get("xref"), "bbox": item["bbox"], "width": item.get("width"), "height": item.get("height")}
+                      for item in images if text_layer.center_inside(item["bbox"], block["bbox_pdf_points"])]
+            if inside:
+                rows.append({**common_fields, "kind": "annotate", "rule": "table_pdf_images",
+                             "element_id": block["element_id"], "label": "table", "pdf_images": inside})
+
+    if "uncovered_text_layer" in rules and has_layer:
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
+
+    if "text_layer_text" in rules and has_layer:
+        for block in blocks:
+            box = block.get("bbox_pdf_points")
+            if block["label"] not in TEXT_BLOCK_LABELS or not box or block["element_id"] in replaced:
+                continue
+            inside = [w for w in words if text_layer.center_inside(w["bbox"], box)]
+            measured = text_block_recall(inside, current[block["element_id"]])
+            if measured is None or measured["recall"] >= LIMITS["text_block_text_layer_recall"]:
+                continue
+            # 텍스트층 줄을 같은 규칙으로 다시 묶는다. 줄 높이 기준이라 단위(PDF point)와 무관하다.
+            layer_lines = [{"text": l["text"], "box": l["bbox"]} for l in text_layer.text_lines(record)
+                           if text_layer.center_inside(l["bbox"], box)]
+            groups = regroup(layer_lines, config["regroup"])
+            replace(block, "text_layer_text", "\n".join(g["text"] for g in groups), "pdf_text_layer_text",
+                    {**measured, "lines": len(layer_lines)})
+
+    if "visual_text_layer_lines" in rules and has_layer:
+        for block in blocks:
+            box = block.get("bbox_pdf_points")
+            if block["label"] not in VISUAL_LABELS or not box:
+                continue
+            # 규칙 검사의 빠진 줄 신호와 같은 대상이다. 단어 재현율처럼 최소 단어 수를 두면 작은 그림의 오인식
+            # (Toyota p7 Kiichiro→Kichiro)에 신호만 남고 보충이 없다.
+            missing = missing_visual_lines(record, box, current[block["element_id"]])
+            if not missing:
+                continue
+            # 빠진 줄만 넣으면 "Primary Major"처럼 문맥 없는 조각이 되므로, 그림 안 줄을 다시 묶은 문단 중
+            # 빠진 줄이 든 문단을 넣는다.
+            inside = [{"text": l["text"], "box": l["bbox"]} for l in visual_lines(record, box)]
+            absent = [l for l in inside if l["text"].strip() in set(missing)]
+            groups = [g for g in regroup(inside, config["regroup"])
+                      if any(text_layer.center_inside(l["box"], g["box"]) for l in absent)]
+            rows.append({**common_fields, "kind": "add", "rule": "visual_text_layer_lines",
+                         "after_element_id": block["element_id"],
+                         "block": {"element_id": derived_id("visual_text_layer_lines"), "label": "text",
+                                   "content": "\n".join(g["text"] for g in groups), "bbox_image_pixels": None,
+                                   "bbox_pdf_points": box, "content_origin": "pdf_text_layer_missing_lines",
+                                   "visual_element_id": block["element_id"]},
+                         "evidence": {"missing_lines": missing, "paragraphs": len(groups),
+                                      **({"base": {k: base[block["element_id"]][k] for k in ("stage", "run")}}
+                                         if block["element_id"] in base else {})}})
+    return rows
+
+
+def table_text_layer_row(region: list, content: str, raw: dict, matrix: list, words: list[dict], images: list[dict],
+                         settings: dict, pdf_page=None) -> tuple | None:
+    """표 하나(내용이 다루는 영역 region, PDF point)를 텍스트층과 대조해 (새 내용, 출처, 근거)를 돌려준다. 바꿀 것이 없으면 None.
+
+    표 처리 순서(계획 2.4절)
+    1. 모델 표 검사(table_text_layer.assess): 열 수·빠진 숫자·행 어긋남.
+    2. 문제가 있으면 후보 A(텍스트층으로 다시 만든 표)와 후보 B(선 기준 표 추출, pdf_page가 있을 때)에 같은 채택 검사를 한다.
+       A가 통과하면 A, 아니면 B가 통과하면 B로 표 전체를 바꾼다. B는 영역 안에서 표 하나만 잡혔을 때만 후보로 본다.
+    3. 통과한 후보가 없거나 1에 문제가 없으면 칸 단위로 고친다. 기호 칸·빈 아이콘 칸(칸 상자 안 텍스트층·PDF 이미지),
+       칸 글자 교정(단어열 정렬), 빈 머리글 채우기 순서이고, 앞의 수정이 있는 칸은 뒤 수정을 하지 않는다.
+    칸 상자는 Structure 원시 결과에서 파싱 때 표 내용과 같은 표를 찾아 쓴다. 앞 단계가 표를 바꿨으면 상자와 칸이 맞지 않아 쓰지 않는다.
+    """
+    inside = [w for w in words if text_layer.center_inside(w["bbox"], region)]
+    try:
+        columns = TableGrid().measure(content)["columns"]
+    except (ValueError, TypeError):
+        columns = None
+    grid_settings = {"row_y_tolerance": LIMITS["table_row_y_tolerance"], "cell_gap": LIMITS["table_cell_gap"]}
+    coverage = LIMITS["table_candidate_min_word_coverage"]
+    assessed = (table_text_layer.assess(content, columns, inside, grid_settings, LIMITS["year_range"], coverage)
+                if inside else {"grid": None, "reasons": [], "replace": False})
+    if assessed["replace"]:
+        return assessed["grid_html"], "pdf_text_layer_grid", {"action": "grid", "reasons": assessed["reasons"],
+                                                              **assessed["evidence"]}
+    candidates = []
+    if assessed["reasons"] and pdf_page is not None:
+        tables = vector_graphics.line_tables(pdf_page, region)
+        candidate = {"candidate": "vector_lines", "tables_found": len(tables)}
+        if len(tables) == 1:
+            built = table_text_layer.rows_html(tables[0])
+            check = table_text_layer.candidate_check(built, inside, assessed["grid"], coverage)
+            candidate.update(check)
+            if check["accepted"]:
+                return built, "pdf_vector_lines_grid", {"action": "lines_grid", "reasons": assessed["reasons"],
+                                                        **assessed["evidence"], "lines_candidate": candidate}
+        candidates.append(candidate)
+    result = next((t for t in raw.get("table_res_list", []) if t.get("pred_html") == content), None)
+    boxes = [to_pdf(list(map(float, c)), matrix) for c in result.get("cell_box_list", [])] if result else []
+    glyphs = table_text_layer.cell_glyphs(content, boxes, inside) if boxes else {}
+    icons = table_text_layer.cell_images(content, boxes, images, settings["cell_image_min_coverage"]) if boxes else {}
+    fixes = (table_text_layer.cell_text_fixes(content, boxes, inside, LIMITS["table_row_y_tolerance"],
+                                              LIMITS["table_cell_fix_min_match_tokens"],
+                                              LIMITS["table_cell_fix_min_edge_similarity"]) if boxes else {})
+    fills = (table_text_layer.header_fills(content, assessed["grid"], columns, LIMITS["year_range"])
+             if assessed["grid"] else {})
+    # 칸에 넣는 글자는 이스케이프해 <, >, &가 태그로 읽히지 않게 한다.
+    changes = {i: escape(v["text_layer"], quote=False) for i, v in glyphs.items()}
+    changes.update({i: CELL_IMAGE_TAG.format(xref=v["xref"]) for i, v in icons.items() if i not in changes})
+    fixes = {i: v for i, v in fixes.items() if i not in changes}
+    changes.update({i: escape(v["text"], quote=False) for i, v in fixes.items()})
+    # prepend는 칸의 원래 내용(HTML) 앞에 텍스트층 머리글 글자를 붙인다.
+    inner = table_text_layer.CELL.findall(content)
+    fills = {i: v for i, v in fills.items() if i not in changes}
+    changes.update({i: escape(v["text"], quote=False) + (f" {inner[i]}" if v["mode"] == "prepend" else "")
+                    for i, v in fills.items()})
+    if not changes:
+        return None
+    return (table_text_layer.replace_cells(content, changes), "pdf_text_layer_cells",
+            {"action": "cells", "reasons": assessed["reasons"], "candidates": candidates,
+             "glyphs": [{"cell": i, **v} for i, v in sorted(glyphs.items())],
+             "icons": [{"cell": i, **v} for i, v in sorted(icons.items())],
+             "text_fixes": [{"cell": i, **v} for i, v in sorted(fixes.items())],
+             "header_fills": [{"cell": i, **v} for i, v in sorted(fills.items())]})
+
+
+def code_hashes() -> dict:
+    root = Path(__file__).resolve().parents[1]
+    files = [Path(__file__).parent / name for name in ("enrich.py", "text_layer.py", "pdf_source.py", "quality_checks.py",
+                                                         "table_text_layer.py", "vector_graphics.py", "result_store.py")]
+    files += sorted(Path(common.__file__).parent.glob("*.py"))
+    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}
+
+
+def agreement_check(pages: list[tuple[dict, dict]], scripts: set, settings: dict) -> dict:
+    """인식기 일치 판정을 텍스트층 단어가 있는 줄로 채점한다(404쪽 파싱 기준 B3). 판정에는 쓰지 않는다.
+
+    pages: [(페이지 기록, 그 페이지의 인식기 일치 기록 {index: 행})]. 텍스트층 단어가 있는 줄은 실제 글자라는 정답이다.
+    텍스트층 없는 그림 페이지에서는 텍스트층 조건이 없으므로, 그 조건을 뺀 판정이 실제 글자를 몇 줄 빼는지 센다.
+    같은 줄에 이전 규칙(icon_tokens)을 텍스트층 단어 없이 적용한 결과도 함께 센다. 아이콘 쪽 정답은 PDF 구조에서 거의
+    얻을 수 없어(27쪽 조사) 세지 않는다.
+    """
+    counts = {"judged_lines": 0, "unsupported": 0, "text_layer_lines": 0, "text_layer_unsupported": 0,
+              "text_layer_icon_rule_dropped": 0}
+    for record, agreement in pages:
+        matrix = record["render"]["pixel_to_pdf_matrix"]
+        regions = {}
+        for row in agreement.values():
+            if not agreement_judged(row):
+                continue
+            counts["judged_lines"] += 1
+            unsupported = agreement_support(row, settings["min_similarity"]) < settings["min_support"]
+            counts["unsupported"] += unsupported
+            if row["text_layer_words"]:
+                counts["text_layer_lines"] += 1
+                counts["text_layer_unsupported"] += unsupported
+            regions.setdefault(row["region"], []).append(row)
+        for found in regions.values():
+            _, dropped = icon_tokens(found, [], matrix, scripts)
+            counts["text_layer_icon_rule_dropped"] += sum(
+                any(d["box"] == row["box"] for d in dropped) for row in found if row["text_layer_words"])
+    return counts
+
+
+def enrich_documents(input_run: Path, selection: dict, config: dict, base: dict,
+                     sources: vector_graphics.SourceCache, scripts_by_document: dict,
+                     agreement: dict | None = None, checks: dict | None = None) -> tuple[list, list]:
+    """선정 문서의 페이지마다 page_rows를 계산한다. 반환: (행 목록, 없는 페이지 목록). scripts_by_document는 여기서 채운다.
+
+    agreement: load_agreement()의 페이지별 인식기 일치 기록. checks: 문서별 agreement_check 결과를 채울 사전.
+    """
+    rows, missing = [], []
+    rules = set(config["rules"])
+    for item in selection["documents"]:
+        doc_id = document_id(item["document_name"])
+        pages = []
+        for number in sorted(item["page_numbers"]):
+            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
+            if not path.is_file():
+                missing.append({"document_name": item["document_name"], "page_number": number})
+                continue
+            pages.append((path, read_json(path)))
+        # 아이콘 글자 거르기의 문서 텍스트층 문자 체계다. 선정 페이지만 훑으므로 선정 페이지가 적은 문서는 덜 모인다(계획 4.2절).
+        scripts = None
+        if rules & {"icon_ocr_tokens", "ocr_agreement"}:
+            scripts = {name for _, record in pages if text_layer.has_text_layer(record)
+                       for line in text_layer.text_lines(record) for name in text_layer.scripts(line["text"])}
+            scripts_by_document[item["document_name"]] = sorted(scripts)
+        judged = []
+        for path, record in pages:
+            # 벡터 그래픽은 텍스트층이 있는 페이지에서만 쓴다(스캔 페이지에는 그리기 명령이 없다).
+            pdf_page = (sources.page(record)[0] if "table_text_layer" in rules and text_layer.has_text_layer(record)
+                        else None)
+            page_json, page_hash = path.relative_to(input_run).as_posix(), file_hash(path)
+            found = None
+            if "ocr_agreement" in rules:
+                entry = agreement.get(page_json)
+                if entry is not None and entry["sha256"] != page_hash:
+                    raise ValueError(f"인식기 일치 기록의 페이지 JSON 해시가 다릅니다: {page_json}")
+                # 기록이 없는 페이지는 대상 그림 영역이 없던 페이지다. 빈 기록으로 판정해 모든 줄을 남긴다.
+                found = entry["lines"] if entry is not None else {}
+                judged.append((record, found))
+            rows += page_rows(record, page_json, page_hash, config, base,
+                              scripts if "icon_ocr_tokens" in rules else None, pdf_page, found)
+        if "ocr_agreement" in rules:
+            checks[item["document_name"]] = agreement_check(judged, scripts, config["ocr_agreement"])
+    return rows, missing
+
+
+def enrich(input_run: Path, config: dict, context: dict) -> dict:
+    started = perf_counter()
+    parser = read_json(input_run / RUN_FILE)["parser"]
+    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
+    output = context["paths"]["output_root"] / f"enrichment_{parser}_{stamp}"
+    base, base_runs = load_base(input_run, context["paths"]["base_runs"])
+    output.mkdir(parents=True, exist_ok=False)
+    write_json(output / RUN_FILE, {
+        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
+        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
+        "input_run": str(input_run), "input_parser": parser, "input_run_json_sha256": file_hash(input_run / RUN_FILE),
+        # 이 입력 실행에 맞는 앞 단계 결과만 남는다. 목록에 있어도 다른 입력의 결과는 쓰지 않는다.
+        "base_runs": base_runs, "quality_checks": LIMITS_RECORD, "code_sha256": code_hashes()})
+    selection = load_selection(input_run / SELECTION_FILE)
+    scripts_by_document, checks = {}, {}
+    agreement, agreement_used = (load_agreement(input_run, context["paths"]["ocr_agreement_run"])
+                                 if "ocr_agreement" in config["rules"] else (None, None))
+    # 선 기준 표 후보(B)는 원본 사본의 벡터 그래픽을 읽는다. 원본 사본이 없거나 해시가 다르면 후보 B만 빼고 계속하며,
+    # 사유는 요약의 vector_source_failures에 남는다.
+    with vector_graphics.SourceCache(input_run) as sources:
+        rows, missing = enrich_documents(input_run, selection, config, base, sources, scripts_by_document,
+                                         agreement, checks)
+    with (output / BLOCKS_FILE).open("x", encoding="utf-8") as stream:
+        for row in rows:
+            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
+    counts = {}
+    for row in rows:
+        counts.setdefault(row["rule"], {}).setdefault(row["kind"], 0)
+        counts[row["rule"]][row["kind"]] += 1
+    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
+               "input_parser": parser, "output_dir": str(output), "rows": len(rows), "by_rule": counts,
+               "base_blocks": len(base), "replaced_on_base": sum("base" in r for r in rows if r["kind"] == "replace"),
+               "missing_pages": missing, "document_scripts": scripts_by_document,
+               "ocr_agreement_run": agreement_used,
+               "ocr_agreement_dropped": sum(len(r["evidence"].get("ocr_agreement", [])) for r in rows
+                                            if isinstance(r.get("evidence"), dict)),
+               "ocr_agreement_unjudged": sum(r["evidence"].get("ocr_agreement_unjudged", 0) for r in rows
+                                             if isinstance(r.get("evidence"), dict)),
+               "ocr_agreement_check": {key: sum(c[key] for c in checks.values())
+                                       for key in next(iter(checks.values()), {})} if checks else None,
+               "vector_source_failures": sources.failures(),
+               "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
+               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
+    write_json(output / SUMMARY_FILE, summary)
+    return summary
+
+
+def main(argv: list[str] | None = None) -> int:
+    cli = argparse.ArgumentParser(description="저장된 원시 결과로 파생 블록·대체 내용 계산")
+    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="보강 설정 JSON")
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
+        cli.exit(2, f"보강 실패: {exc}\n")
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())

```

### parsing/ocr_agreement.py

added / verified

```diff
--- before/parsing/ocr_agreement.py
+++ after/parsing/ocr_agreement.py
@@ -0,0 +1,383 @@
+"""Structure 파싱의 그림 영역 OCR 줄을 다른 인식기로 다시 읽어, 줄마다 다른 인식기도 같은 글자를 읽었는지 기록하는 후처리 단계다.
+
+전체 위치: 파싱(outputs/parsing_structure_*) → 인식기 일치 기록〔현재〕(outputs/ocr_agreement_structure_*)
+          → 보강(enrich.py, 규칙 ocr_agreement가 일치하지 않는 줄을 검색 글에서 뺌) → 청킹
+입력: configs/ocr_agreement.json(입력 실행·대상 영역 라벨·렌더링 DPI·인식기 설정), 입력 실행의 페이지 JSON(원시 OCR 줄·레이아웃 상자)과
+      documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본, sha256 확인).
+출력: 새 폴더 outputs/ocr_agreement_structure_<UTC 시각>/
+  run.json       설정, 입력 실행 run.json 해시, 모델 설정, 코드 해시
+  regions.jsonl  영역마다 한 줄. 렌더링 DPI, 인식기별 출력, 시간
+  lines.jsonl    영역 안 원래 OCR 줄마다 한 줄. 원래 글자·점수·상자, 인식기별 유사도와 대응 글자, 텍스트층 단어 유무
+  summary.json   영역·줄 수, 인식기별 시간, 입력 해시
+
+왜 필요한가(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 4절, P-24)
+- 그림 속 아이콘을 OCR이 한자 같은 글자로 읽는다(RAG p4 `圆`·`园`·`次`, UHD p8 `围`). 그림 속 글자는 텍스트층에 없어 대조할 원문이 없다.
+- 이전 규칙(icon_ocr_tokens)은 글자 수·점수·문자 체계 조건을 27쪽을 보며 정했고, 텍스트층이 없는 문서에서는 꺼졌다.
+- 여러 인식기가 같은 자리를 같은 글자로 읽으면 믿고, 서로 다르게 읽으면 믿지 않는다는 생각은 Consensus Entropy
+  (arXiv 2504.11101, CVPR 2026)를 따랐다. 그 논문은 여러 VLM 출력의 엔트로피를 쓰고, 이 모듈은 인식기 수가 적어
+  "원래 줄을 지지한 인식기 수"를 센다(엔트로피 계산은 하지 않는다). 텍스트층을 쓰지 않으므로 그림 페이지에도 같게 적용된다.
+
+인식기(설정 readers)
+- text_ocr: PP-OCR(문자 검출 + 인식)을 영역에 다시 돌린다. 줄 상자가 있어 원래 줄과 겹치는 줄끼리만 비교한다.
+  파싱과 같은 PP-OCRv6 모델이라 오류가 겹칠 수 있다. 다른 점은 입력 해상도(원본 그림 해상도 이상)다.
+- vlm: 범용 VLM(Qwen3-VL-2B-Instruct, 캡션 단계와 같은 모델·revision)에 글자를 그대로 옮기라는 프롬프트로 영역을 읽힌다.
+  PaddleOCR 계열이 아닌 모델이라 오류가 덜 겹친다. 상자가 없어 출력 글 안에서 원래 줄과 가장 닮은 부분을 찾는다.
+  처음에는 PaddleOCR-VL을 썼으나 CPU에서 한 스레드로만 돌아 영역 하나에 10분 넘게 걸렸다(재인식 기록도 영역당 약 11분).
+  404쪽 전체에 쓸 수 없어 torch로 여러 스레드를 쓰는 Qwen3-VL로 바꿨다(2026-11-22).
+
+유사도: 두 글자열을 NFKC로 정규화하고 대소문자를 접고 공백을 지운 뒤 difflib.SequenceMatcher.ratio()로 잰다(0~1).
+판정(어느 줄을 믿지 않을지)은 이 단계가 하지 않는다. 보강 설정의 기준으로 판정해, 기준을 바꿀 때 모델을 다시 돌리지 않게 한다.
+
+한계
+- 짧은 줄(한두 글자)은 vlm 출력 어딘가에 같은 글자가 있으면 지지로 센다. 숫자·영문 한 글자는 우연히 맞기 쉽다.
+- 모든 인식기가 같은 글자로 틀리면 잡지 못한다.
+
+실행 부작용: Qwen3-VL(Hugging Face 캐시)·PP-OCR(PaddleX 캐시) 모델을 불러온다. 영역마다 CPU 추론 수 초~수십 초.
+입력 실행 폴더는 읽기만 하고 출력 폴더는 새로 만들며 덮어쓰지 않는다. --check는 대상 영역 수만 출력한다.
+"""
+
+# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, difflib.SequenceMatcher는 글자열 유사도, json은 JSONL,
+# Path는 경로, perf_counter는 경과 시간, unicodedata는 NFKC 정규화다.
+import argparse
+from datetime import datetime, timezone
+from difflib import SequenceMatcher
+import json
+from pathlib import Path
+from time import perf_counter
+import unicodedata
+
+# 외부 라이브러리: PIL(Pillow)은 렌더링 배열을 VLM 입력 이미지로 바꾼다.
+from PIL import Image
+
+# 내부 모듈: common.files는 엄격한 JSON 읽기·배타적 저장·해시, enrich는 원시 OCR 줄·좌표 변환(보강과 같은 함수),
+# rerecognize는 영역 렌더링·래스터 해상도·모델 불러오기·인식(재인식과 같은 함수), text_layer는 사각형 계산·텍스트층 단어,
+# quality_checks.LIMITS는 단어 잇기 기준, result_store는 원본 사본 경로, pdf_source는 선정 목록 검증이다.
+import common
+from common.files import file_hash, read_json, write_json
+from .enrich import STRUCTURE_SOURCE, ocr_lines, to_pdf
+from .pdf_source import load_selection
+from .quality_checks import LIMITS
+from .rerecognize import load_text_ocr, raster_dpi, render_region
+from .result_store import SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path, page_stem
+from . import text_layer
+
+DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "ocr_agreement.json"
+CONFIG_SCHEMA = "project.ocr_agreement.v1"
+CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "region_labels", "min_layout_score", "dpi",
+                           "max_dpi", "raster_min_coverage", "line_overlap_ratio", "readers", "vlm", "text_ocr"})
+VLM_FIELDS = frozenset({"repo_id", "revision", "device", "dtype", "cpu_threads", "prompt", "max_new_tokens",
+                        "min_pixels", "max_pixels"})
+TEXT_OCR_FIELDS = frozenset({"model_root", "device", "text_detection_model_name", "text_recognition_model_name",
+                             "use_textline_orientation", "textline_orientation_model_name", "textline_orientation_rule",
+                             "cpu_threads"})
+READERS = ("text_ocr", "vlm")
+POINTS_PER_INCH = 72
+RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
+RUN_FILE, REGIONS_FILE, LINES_FILE, SUMMARY_FILE = "run.json", "regions.jsonl", "lines.jsonl", "summary.json"
+
+
+def load_config(path: Path) -> tuple[dict, dict]:
+    """설정 오타·잘못된 값을 모델 로딩 전에 거부하고 상대 경로를 설정 파일 기준으로 푼다."""
+    path = Path(path).resolve()
+    config = read_json(path)
+    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
+        raise ValueError(f"인식기 일치 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
+    if not isinstance(config["vlm"], dict) or set(config["vlm"]) != VLM_FIELDS:
+        raise ValueError(f"vlm 필드를 확인하세요: {sorted(VLM_FIELDS)}")
+    if not isinstance(config["text_ocr"], dict) or set(config["text_ocr"]) != TEXT_OCR_FIELDS:
+        raise ValueError(f"text_ocr 필드를 확인하세요: {sorted(TEXT_OCR_FIELDS)}")
+    if not isinstance(config["readers"], list) or not config["readers"] or not set(config["readers"]) <= set(READERS):
+        raise ValueError(f"readers는 {READERS} 중에서 고른 비어 있지 않은 목록이어야 합니다.")
+    if not isinstance(config["region_labels"], list) or not config["region_labels"]:
+        raise ValueError("region_labels에는 대상 레이아웃 라벨이 하나 이상 필요합니다.")
+    for key in ("dpi", "max_dpi"):
+        if type(config[key]) is not int or config[key] < 1:
+            raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")
+    if config["dpi"] > config["max_dpi"]:
+        raise ValueError("dpi는 max_dpi보다 클 수 없습니다.")
+    for key in ("min_layout_score", "raster_min_coverage", "line_overlap_ratio"):
+        if not isinstance(config[key], (int, float)) or not 0 <= config[key] <= 1:
+            raise ValueError(f"{key}는 0 이상 1 이하의 수여야 합니다.")
+    for key in ("cpu_threads", "max_new_tokens", "min_pixels", "max_pixels"):
+        if type(config["vlm"][key]) is not int or config["vlm"][key] < 1:
+            raise ValueError(f"vlm.{key}는 1 이상의 정수여야 합니다.")
+    base = path.parent
+    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
+    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}
+
+
+def normalized(text: str) -> str:
+    """비교용 글자열이다. 호환 문자(전각·합자)를 NFKC로 펴고 대소문자를 접고 공백을 지운다."""
+    return "".join(unicodedata.normalize("NFKC", text).casefold().split())
+
+
+def similarity(a: str, b: str) -> float:
+    """정규화한 두 글자열의 SequenceMatcher 비율이다. 둘 다 비면 1, 한쪽만 비면 0이다."""
+    a, b = normalized(a), normalized(b)
+    if not a and not b:
+        return 1.0
+    if not a or not b:
+        return 0.0
+    return SequenceMatcher(None, a, b, autojunk=False).ratio()
+
+
+def best_substring(line: str, text: str) -> tuple[float, str]:
+    """text 안에서 line과 길이가 같은 구간 중 가장 닮은 구간과 그 유사도다. 상자가 없는 인식기 출력과 비교할 때 쓴다.
+
+    text가 line보다 짧으면 text 전체와 비교한다. 같은 유사도면 앞 구간을 고른다.
+    """
+    a, b = normalized(line), normalized(text)
+    if not a or not b:
+        return similarity(a, b), ""
+    if len(b) <= len(a):
+        return SequenceMatcher(None, a, b, autojunk=False).ratio(), b
+    best = (-1.0, "")
+    matcher = SequenceMatcher(None, autojunk=False)
+    matcher.set_seq2(a)
+    for start in range(len(b) - len(a) + 1):
+        window = b[start:start + len(a)]
+        matcher.set_seq1(window)
+        score = matcher.ratio()
+        if score > best[0]:
+            best = (score, window)
+            if score == 1.0:
+                break
+    return best
+
+
+def overlapping_text(box_pdf: list, lines: list[dict], min_ratio: float) -> str:
+    """원래 줄과 같은 줄에 있는 인식기 줄을 왼쪽부터 이은 글자다. 상자가 있는 인식기 출력과 비교할 때 쓴다.
+
+    같은 줄은 가로로 겹치고, 세로 겹침이 두 줄 중 낮은 줄 높이의 min_ratio 이상인 줄이다. 위아래 이웃 줄이 픽셀 반올림으로
+    조금 닿기만 해도 이어 붙이면 유사도가 낮아져, 맞게 읽은 줄을 지지하지 않은 것으로 세게 된다.
+    """
+    def same_line(other):
+        if other[0] >= box_pdf[2] or box_pdf[0] >= other[2]:
+            return False
+        overlap = min(box_pdf[3], other[3]) - max(box_pdf[1], other[1])
+        height = min(box_pdf[3] - box_pdf[1], other[3] - other[1])
+        return height > 0 and overlap >= min_ratio * height
+
+    found = [l for l in lines if same_line(l["box_pdf"])]
+    return " ".join(l["text"] for l in sorted(found, key=lambda l: l["box_pdf"][0]))
+
+
+def crop_to_pdf(box: list, region: list, dpi: int) -> list:
+    """영역을 dpi로 렌더링한 이미지 안의 픽셀 사각형을 페이지 PDF point 사각형으로 바꾼다."""
+    scale = POINTS_PER_INCH / dpi
+    return [region[0] + box[0] * scale, region[1] + box[1] * scale, region[0] + box[2] * scale, region[1] + box[3] * scale]
+
+
+def page_targets(record: dict, config: dict) -> list[dict]:
+    """페이지 하나의 대상 영역과 그 안의 원래 OCR 줄이다. 줄이 없는 영역은 뺀다.
+
+    영역은 먼저 최종 블록 중 라벨이 region_labels인 블록(보강 region_ocr가 줄을 고르는 상자 bbox_image_pixels)이고,
+    다음은 레이아웃 검출 상자 중 라벨이 region_labels이고 점수가 min_layout_score 이상인 것(보강 dropped_layout이 쓰는 상자)이다.
+    min_layout_score와 region_labels는 보강 설정 dropped_layout의 min_score·labels와 같게 둔다. 한 줄은 처음 들어간 영역 하나에만 속한다.
+    """
+    parsing = record.get("parsing") or {}
+    if parsing.get("source") != STRUCTURE_SOURCE:
+        return []
+    raw = (parsing.get("raw") or {}).get("res") or {}
+    matrix = record["render"]["pixel_to_pdf_matrix"]
+    lines = ocr_lines(raw)
+    candidates = [(block["label"], None, list(map(float, block["bbox_image_pixels"])))
+                  for block in parsing.get("blocks") or []
+                  if block["label"] in config["region_labels"] and block.get("bbox_image_pixels")]
+    candidates += [(box["label"], box["score"], list(map(float, box["coordinate"])))
+                   for box in (raw.get("layout_det_res") or {}).get("boxes", [])
+                   if box["label"] in config["region_labels"] and box["score"] >= config["min_layout_score"]]
+    taken, regions = set(), []
+    for label, score, coordinate in candidates:
+        inside = [l for l in lines if l["index"] not in taken and text_layer.center_inside(l["box"], coordinate)]
+        if not inside:
+            continue
+        taken.update(l["index"] for l in inside)
+        regions.append({"label": label, "layout_score": score, "box_image_pixels": coordinate,
+                        "box_pdf": to_pdf(coordinate, matrix),
+                        "lines": [{**l, "box_pdf": to_pdf(l["box"], matrix)} for l in inside]})
+    return regions
+
+
+def region_dpi(record: dict, region_pdf: list, config: dict) -> int:
+    """영역을 렌더링할 DPI다. 영역을 덮는 래스터 그림의 원본 해상도가 dpi보다 높으면 그 해상도로, max_dpi를 넘지 않게 한다."""
+    native = raster_dpi(record, region_pdf, config["raster_min_coverage"])
+    return min(config["max_dpi"], max(config["dpi"], int(round(native)) if native else 0))
+
+
+class Readers:
+    """설정한 인식기를 처음 쓸 때 불러오는 묶음이다. read(image_rgb)는 {인식기 이름: 출력}을 돌려준다."""
+
+    def __init__(self, config: dict):
+        self.config = config
+        self.models = {}
+
+    def read(self, image_rgb) -> dict:
+        outputs = {}
+        for name in self.config["readers"]:
+            started = perf_counter()
+            if name == "text_ocr":
+                if name not in self.models:
+                    self.models[name] = load_text_ocr({"text_ocr": self.config["text_ocr"],
+                                                       "model": {"device": self.config["text_ocr"]["device"]}})
+                # PaddleOCR은 numpy 배열을 OpenCV 관례인 BGR로 받는다.
+                result = next(iter(self.models[name].predict(image_rgb[..., ::-1].copy())))
+                lines = [{"text": text, "box": list(map(float, box)), "score": float(score)}
+                         for text, box, score in zip(result["rec_texts"], result["rec_boxes"], result["rec_scores"])
+                         if text.strip()]
+                outputs[name] = {"lines": lines}
+            else:
+                if name not in self.models:
+                    # 캡션 단계의 모델 클래스를 쓴다. caption이 이 모듈을 가져오므로 순환 import를 피하려고 여기서 가져온다.
+                    from .caption import CaptionModel
+                    vlm = self.config["vlm"]
+                    self.models[name] = CaptionModel({
+                        "model": {k: vlm[k] for k in ("repo_id", "revision", "device", "dtype", "cpu_threads")},
+                        **{k: vlm[k] for k in ("min_pixels", "max_pixels", "max_new_tokens")}})
+                result = self.models[name].describe(Image.fromarray(image_rgb), self.config["vlm"]["prompt"])
+                outputs[name] = {"text": result["text"], "output_tokens": result["output_tokens"],
+                                 "reached_max_new_tokens": result["reached_max_new_tokens"]}
+            outputs[name]["seconds"] = perf_counter() - started
+        return outputs
+
+
+def compare(region: dict, outputs: dict, dpi: int, min_ratio: float) -> list[dict]:
+    """원래 줄마다 인식기별 유사도와 대응 글자를 계산한다.
+
+    VLM 출력이 최대 생성 길이에 닿아 잘렸으면 그 인식기는 판정하지 못한 것으로 둔다(유사도 None). 잘린 뒤쪽 줄을
+    지지하지 않은 줄로 세지 않기 위해서다.
+    """
+    boxed = {name: [{**l, "box_pdf": crop_to_pdf(l["box"], region["box_pdf"], dpi)} for l in out["lines"]]
+             for name, out in outputs.items() if "lines" in out}
+    rows = []
+    for line in region["lines"]:
+        readers = {}
+        for name, out in outputs.items():
+            if "lines" in out:
+                matched = overlapping_text(line["box_pdf"], boxed[name], min_ratio)
+                readers[name] = {"similarity": similarity(line["text"], matched), "matched": matched}
+            elif out.get("reached_max_new_tokens"):
+                readers[name] = {"similarity": None, "matched": None, "truncated": True}
+            else:
+                score, matched = best_substring(line["text"], out["text"])
+                readers[name] = {"similarity": score, "matched": matched}
+        rows.append({"index": line["index"], "text": line["text"], "score": line["score"], "box": line["box"],
+                     "box_pdf": line["box_pdf"], "readers": readers})
+    return rows
+
+
+def code_hashes() -> dict:
+    root = Path(__file__).resolve().parents[1]
+    files = [Path(__file__).parent / name for name in ("ocr_agreement.py", "enrich.py", "rerecognize.py", "text_layer.py",
+                                                       "quality_checks.py", "pdf_source.py", "result_store.py")]
+    files += sorted(Path(common.__file__).parent.glob("*.py"))
+    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}
+
+
+def selected_pages(input_run: Path) -> list[tuple[str, Path]]:
+    """선정 목록 순서의 (페이지 JSON 상대 경로, 절대 경로)다. 파일이 없는 페이지는 건너뛴다."""
+    selection = load_selection(input_run / SELECTION_FILE)
+    pages = []
+    for item in selection["documents"]:
+        doc_id = document_id(item["document_name"])
+        for number in sorted(item["page_numbers"]):
+            path = input_run / document_path(doc_id, f"{page_stem(number)}.json")
+            if path.is_file():
+                pages.append((path.relative_to(input_run).as_posix(), path))
+    return pages
+
+
+def agreement_run(input_run: Path, config: dict, context: dict, readers=None) -> dict:
+    """대상 영역을 차례로 렌더링·재인식·비교해 새 출력 폴더에 저장하고 요약을 반환한다. readers는 read(image)를 제공한다."""
+    started = perf_counter()
+    run = read_json(input_run / RUN_FILE)
+    if run["parser"] != "structure":
+        raise ValueError("인식기 일치 기록은 Structure 파싱 실행만 받습니다(원시 OCR 줄이 있는 파서).")
+    readers = readers or Readers(config)
+    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
+    output = context["paths"]["output_root"] / f"ocr_agreement_{run['parser']}_{stamp}"
+    output.mkdir(parents=True, exist_ok=False)
+    write_json(output / RUN_FILE, {
+        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
+        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
+        "input_run": str(input_run), "input_parser": run["parser"], "input_run_json_sha256": file_hash(input_run / RUN_FILE),
+        "span_join_max_gap_em": LIMITS["span_join_max_gap_em"], "code_sha256": code_hashes()})
+    counts = {"pages": 0, "regions": 0, "lines": 0, "text_layer_lines": 0}
+    seconds = {name: 0.0 for name in config["readers"]}
+    checked = {}
+    with (output / REGIONS_FILE).open("x", encoding="utf-8") as regions_out, \
+            (output / LINES_FILE).open("x", encoding="utf-8") as lines_out:
+        def write(stream, item):
+            stream.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n")
+            stream.flush()
+
+        for page_json, path in selected_pages(input_run):
+            record = read_json(path)
+            regions = page_targets(record, config)
+            if not regions:
+                continue
+            counts["pages"] += 1
+            pdf_path = input_run / document_path(record["document_id"], SOURCE_PDF_FILE)
+            if pdf_path not in checked:
+                checked[pdf_path] = file_hash(pdf_path)
+            if checked[pdf_path] != record["source_sha256"]:
+                raise ValueError(f"원본 사본의 sha256이 페이지 JSON과 다릅니다: {pdf_path}")
+            # 줄 자리에 텍스트층 단어가 있는지(채점용 정답 표시)다. 판정에는 쓰지 않는다.
+            words = (text_layer.text_words(record, LIMITS["span_join_max_gap_em"])
+                     if text_layer.has_text_layer(record) else [])
+            page_hash = file_hash(path)
+            for number, region in enumerate(regions):
+                dpi = region_dpi(record, region["box_pdf"], config)
+                image = render_region(pdf_path, record["page_index"], region["box_pdf"], dpi)
+                outputs = readers.read(image)
+                for name in config["readers"]:
+                    seconds[name] += outputs[name]["seconds"]
+                write(regions_out, {"page_json": page_json, "page_json_sha256": page_hash, "region": number,
+                                    "label": region["label"], "layout_score": region["layout_score"],
+                                    "box_pdf": region["box_pdf"], "dpi": dpi, "size": [image.shape[1], image.shape[0]],
+                                    "outputs": outputs})
+                for row in compare(region, outputs, dpi, config["line_overlap_ratio"]):
+                    under = [w["text"] for w in words if text_layer.center_inside(w["bbox"], row["box_pdf"])]
+                    counts["lines"] += 1
+                    counts["text_layer_lines"] += bool(under)
+                    write(lines_out, {"page_json": page_json, "page_json_sha256": page_hash, "region": number,
+                                      "text_layer_words": under, **row})
+                counts["regions"] += 1
+                print(json.dumps({"page_json": page_json, "region": number, "dpi": dpi, "lines": len(region["lines"]),
+                                  "seconds": {k: round(outputs[k]["seconds"], 1) for k in config["readers"]}},
+                                 ensure_ascii=False), flush=True)
+    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
+               "output_dir": str(output), **counts, "reader_seconds": seconds,
+               "lines_jsonl_sha256": file_hash(output / LINES_FILE),
+               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
+    write_json(output / SUMMARY_FILE, summary)
+    return summary
+
+
+def main(argv: list[str] | None = None) -> int:
+    cli = argparse.ArgumentParser(description="그림 영역 OCR 줄의 인식기 일치 기록")
+    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="인식기 일치 설정 JSON")
+    cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 파싱 실행 폴더")
+    cli.add_argument("--check", action="store_true", help="대상 영역·줄 수만 출력. 모델 로딩·파일 생성 없음")
+    options = cli.parse_args(argv)
+    try:
+        config, context = load_config(options.config)
+        if options.input_run:
+            context["paths"]["input_run"] = options.input_run.resolve()
+            config = {**config, "input_run": str(context["paths"]["input_run"])}
+        input_run = context["paths"]["input_run"]
+        if options.check:
+            regions = [r for _, path in selected_pages(input_run) for r in page_targets(read_json(path), config)]
+            print(json.dumps({"status": "configuration_valid", "input_run": str(input_run), "regions": len(regions),
+                              "lines": sum(len(r["lines"]) for r in regions)}, ensure_ascii=False))
+            return 0
+        summary = agreement_run(input_run, config, context)
+        print(json.dumps({k: summary[k] for k in ("output_dir", "regions", "lines", "text_layer_lines")},
+                         ensure_ascii=False))
+        return 0
+    except (OSError, ValueError, TypeError, KeyError) as exc:
+        cli.exit(2, f"인식기 일치 기록 실패: {exc}\n")
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())

```

### parsing/pdf_parser.py

changed / verified

```diff
--- before/parsing/pdf_parser.py
+++ after/parsing/pdf_parser.py
@@ -4,10 +4,17 @@
 페이지를 모델 입력 이미지로 만들고, 이미지 좌표를 PDF 좌표로 변환한다.
 
 run.py가 이 모듈을 호출하고, 렌더링한 이미지를 vl_parser.py에 전달한다.
+
+스캔 페이지 렌더링 해상도(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 5절): scan_max_dpi를 주면 텍스트층이 없는 페이지는
+붙은 그림의 원본 해상도로 렌더링한다(기본 dpi보다 낮게는 하지 않고 scan_max_dpi를 넘지 않는다). 144 DPI로 렌더링하면
+원본 242 DPI 스캔이 59%로 줄어 작은 글자의 OCR이 나빠지기 때문이다. 디지털 페이지는 기본 dpi 그대로다.
 """
 
-# 표준 라이브러리 math로 NaN·무한대 좌표와 퇴화한 변환을 검사한다.
+# 표준 라이브러리 math로 NaN·무한대 좌표와 퇴화한 변환을 검사하고, 그림 원본 해상도의 제곱근을 계산한다.
 import math
+
+# PDF 1 point = 1/72 inch. 그림 픽셀 수와 놓인 크기(point)로 DPI를 계산하는 정의값이다.
+POINTS_PER_INCH = 72
 
 # NumPy(별칭 np)로 렌더링 bytes를 모델 입력 배열로 바꾸고 숫자 타입을 검사한다.
 import numpy as np
@@ -78,9 +85,44 @@
     return document
 
 
+def source_image_dpi(items: list[dict]) -> float | None:
+    """페이지에 놓인 그림 중 가장 넓게 놓인 그림의 원본 해상도(DPI)다. 그림이 없으면 None이다.
+
+    DPI = 72 × √(픽셀 수 ÷ 놓인 넓이(point²)). 가로·세로 해상도의 기하 평균이라, 그림이 90도 돌아 놓여
+    픽셀 폭이 놓인 높이에 대응해도 같은 값이 나온다.
+    """
+    best = None
+    for item in items:
+        bbox, width, height = item.get("bbox"), item.get("width"), item.get("height")
+        if not bbox or not width or not height:
+            continue
+        placed = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
+        if placed > 0 and (best is None or placed > best[0]):
+            best = (placed, POINTS_PER_INCH * math.sqrt(width * height / placed))
+    return best[1] if best else None
+
+
+def render_dpi(record: dict, dpi: int, scan_max_dpi: int | None) -> tuple[int, dict | None]:
+    """이 페이지를 렌더링할 DPI와 적용한 규칙 기록이다. scan_max_dpi가 None이면 규칙을 쓰지 않는다.
+
+    텍스트층 추출이 성공했는데 글자가 없고(native.status == "empty") 그림 정보가 있는 페이지만
+    max(dpi, min(원본 해상도, scan_max_dpi))로 렌더링한다. 텍스트층 추출이 실패한 페이지는 스캔인지 알 수 없어 그대로 둔다.
+    """
+    if scan_max_dpi is None:
+        return dpi, None
+    images = record.get("images") or {}
+    if (record.get("native") or {}).get("status") != "empty" or images.get("status") != "ok":
+        return dpi, None
+    source = source_image_dpi(images.get("items") or [])
+    chosen = dpi if source is None else max(dpi, min(int(round(source)), scan_max_dpi))
+    return chosen, {"rule": "scan_source_resolution", "source_image_dpi": source, "max_dpi": scan_max_dpi,
+                    "base_dpi": dpi}
+
+
 def prepare_page(
     page: pymupdf.Page,
     dpi: int,
+    scan_max_dpi: int | None = None,
 ) -> tuple[dict, np.ndarray | None, bytes | None]:
     """
     페이지 기록, BGR 이미지 배열, PNG bytes를 반환한다.
@@ -88,10 +130,13 @@
     텍스트층 추출·이미지 조회·렌더링의 실패를 각각 기록한다.
     렌더링이 실패하면 이미지 배열과 PNG는 None이다.
     page를 소유한 Document가 열린 상태에서 호출해야 한다.
+    scan_max_dpi: 텍스트층 없는 페이지의 렌더링 DPI 상한(render_dpi). None이면 모든 페이지를 dpi로 렌더링한다.
     """
     # 잘못된 실행 설정은 페이지별 추출 실패로 숨기지 않는다.
     if type(dpi) is not int or dpi <= 0:
         raise ValueError("dpi는 0보다 큰 정수여야 합니다.")
+    if scan_max_dpi is not None and (type(scan_max_dpi) is not int or scan_max_dpi <= 0):
+        raise ValueError("scan_max_dpi는 None 또는 0보다 큰 정수여야 합니다.")
 
     record = {
         "geometry": {
@@ -199,13 +244,16 @@
             "error": error_info(exc),
         }
 
+    # 텍스트층·그림 정보를 읽은 뒤에 이 페이지의 렌더링 DPI를 정한다. 규칙을 쓰지 않으면 dpi 그대로다.
+    page_dpi, dpi_rule = render_dpi(record, dpi, scan_max_dpi)
+
     try:
         # PDF는 72포인트가 1인치이다.
-        # dpi/72 배율로 렌더링해 지정한 해상도의 이미지를 만든다.
+        # page_dpi/72 배율로 렌더링해 지정한 해상도의 이미지를 만든다.
         # DPI가 커지면 픽셀 수와 메모리/추론 비용이 증가한다.
         scale = pymupdf.Matrix(
-            dpi / 72,
-            dpi / 72,
+            page_dpi / POINTS_PER_INCH,
+            page_dpi / POINTS_PER_INCH,
         )
 
         # csRGB: RGB 색상으로 렌더링한다.
@@ -253,7 +301,9 @@
 
         record["render"] = {
             "status": "ok",
-            "dpi": dpi,
+            # 실제 렌더링 DPI다. 스캔 페이지 규칙을 적용했으면 dpi_rule에 기본 DPI·원본 해상도·상한이 있다.
+            "dpi": page_dpi,
+            "dpi_rule": dpi_rule,
             "width": pix.width,
             "height": pix.height,
             "coordinate_system": "rendered_page_image_pixels",

```

### parsing/quality_checks.py

changed / unavailable

수집이 보류되거나 실패한 소스
### parsing/render_check.py

added / verified

```diff
--- before/parsing/render_check.py
+++ after/parsing/render_check.py
@@ -0,0 +1,327 @@
+"""텍스트층 없는 그림 페이지의 렌더링 해상도 규칙(실험 E2)을 사람 대조 없이 채점하는 실험 단계다.
+
+전체 위치: 파싱(outputs/parsing_*) → 렌더링 해상도 채점〔현재〕(outputs/render_check_<파서>_*) → 결과로 전체 파싱 설정
+          scan_max_render_dpi를 켤지 정한다(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 5절, 404쪽 파싱 시작 기준 A1).
+입력: configs/render_check.json(입력 실행·출력 위치·시험할 상한), 입력 실행의 run.json(기본 DPI·파서 설정)·페이지 JSON·
+      documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본, sha256 확인).
+출력: 새 폴더 outputs/render_check_<파서>_<UTC 시각>/
+  run.json        설정, 입력 실행 run.json 해시, 시험 조건, 파서 설정, 코드 해시
+  results.jsonl   (조건, 대상 페이지, 렌더링 방식)마다 한 줄. 렌더링 DPI, 텍스트층 단어 수, OCR 단어 수, 일치 수, OCR 줄 글자
+  summary.json    조건·방식별 재현율·정밀도·F1과 규칙을 켤지 판단(rule_better)
+
+왜 이렇게 재나
+- 텍스트층 없는 그림 페이지(슬라이드에 JPEG 한 장)는 정답 글자가 없어 OCR이 얼마나 맞는지 직접 잴 수 없다.
+- 그래서 정답(텍스트층)이 있는 페이지를 그 그림 페이지와 같은 상태의 그림 한 장짜리 페이지로 바꿔 대신 잰다.
+  27쪽에서 텍스트층 없는 7쪽은 모두 종이 스캔이 아니라 슬라이드에 놓인 JPEG이었다. 화질을 정하는 것은 그림의 원본 해상도와
+  JPEG 압축뿐이고, 둘 다 PDF에서 그대로 읽힌다. 그래서 흐림·잡음 같은 값을 추정하지 않는다.
+  - 해상도: 그림 페이지에 가장 넓게 놓인 그림의 원본 DPI(pdf_parser.source_image_dpi)로 대상 페이지를 렌더링한다.
+  - 압축: 그 그림이 JPEG이면 그 파일의 양자화 표·색 서브샘플링을 그대로 써서 다시 압축한다. JPEG이 아니면 무손실 PNG로 둔다.
+  - 만든 그림을 대상 페이지와 같은 크기의 새 PDF 페이지 전체에 놓는다. 텍스트층이 없는 그림 한 장짜리 페이지가 된다.
+- 그 페이지를 실제 파싱과 같은 함수(prepare_page → structure_parser.parse_image)로 두 번 처리한다.
+  base는 규칙을 끈 렌더링(기본 DPI), rule은 규칙을 켠 렌더링(max(기본 DPI, min(원본 DPI, 상한)))이다.
+- 채점은 원래 대상 페이지의 텍스트층 단어(대소문자 무시, text_layer.word_tokens)와 OCR 줄 단어의 다중집합 일치다.
+  재현율 = 일치 / 텍스트층 단어, 정밀도 = 일치 / OCR 단어. 단어 순서와 블록 구조는 보지 않는다.
+
+시험 조건은 입력 실행에서 규칙이 실제로 렌더링을 바꾸는 그림 페이지(원본 DPI가 기본 DPI보다 높은 페이지)마다 하나다.
+원본 DPI가 기본 DPI 이하인 그림 페이지는 규칙을 켜도 같은 DPI로 렌더링돼 시험할 차이가 없다.
+
+한계
+- 대상 페이지는 디지털 문서라 글꼴·배치가 실제 그림 페이지(인포그래픽·슬라이드 사진)와 다르다. 결과는
+  "실제 그림 페이지와 해상도·압축이 같은 조건의 정확도"이고 실제 그림 페이지의 정확도는 아니다.
+- 원래 페이지에 있던 그림 속 글자는 텍스트층에 없어 정답에서 빠진다. 그 글자를 OCR이 읽으면 정밀도가 낮게 나온다.
+  두 방식에 똑같이 적용되므로 비교에는 영향이 적다.
+
+실행 부작용: PP-StructureV3 모델을 불러온다(파싱과 같은 캐시). 조건 수 × 대상 페이지 수 × 2번 추론하므로 CPU에서 시간이 걸린다.
+입력 실행 폴더는 읽기만 하고 출력 폴더는 새로 만들며 덮어쓰지 않는다. --check는 조건·대상 목록만 출력한다.
+"""
+
+# 표준 라이브러리: argparse는 CLI, Counter는 단어 다중집합, datetime은 UTC 실행 이름, html·re는 블록 HTML 태그 제거,
+# io는 JPEG bytes 처리, json은 JSONL, Path는 경로, perf_counter는 경과 시간이다.
+import argparse
+from collections import Counter
+from datetime import datetime, timezone
+import io
+import json
+from pathlib import Path
+from time import perf_counter
+
+# 외부 라이브러리: PIL(Pillow)은 원본 JPEG의 양자화 표(quantization)·서브샘플링을 읽고 같은 설정으로 다시 압축한다.
+# JpegImagePlugin.get_sampling은 JPEG 파일의 색 서브샘플링 방식을 Pillow 저장 인자 값으로 돌려준다.
+# PyMuPDF(pymupdf)는 원본 사본에서 그림을 꺼내고, 대상 페이지를 렌더링하고, 그림 한 장짜리 새 PDF 페이지를 만든다.
+from PIL import Image, JpegImagePlugin
+import pymupdf
+
+# 내부 모듈: common.files는 엄격한 JSON 읽기·배타적 저장·해시, pdf_parser는 원본 DPI 계산·렌더링 DPI 규칙·실제 파싱과 같은
+# 페이지 준비, quality_checks.LIMITS는 단어 잇기 기준, text_layer는 텍스트층 단어·단어 토큰, vector_graphics.SourceCache는
+# 원본 사본을 sha256으로 확인해 연다. structure_parser는 파싱과 같은 파서 생성·추론이다(모델은 실행 때만 불러온다).
+import common
+from common.files import file_hash, read_json, write_json
+from .pdf_parser import prepare_page, render_dpi, source_image_dpi
+from .quality_checks import LIMITS
+from . import text_layer
+from .vector_graphics import SourceCache
+
+DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "render_check.json"
+CONFIG_SCHEMA = "project.render_check.v1"
+CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "scan_max_render_dpi", "cpu_threads"})
+RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
+RUN_FILE, RESULTS_FILE, SUMMARY_FILE = "run.json", "results.jsonl", "summary.json"
+MODES = ("base", "rule")
+STRUCTURE_PARSER = "structure"
+JPEG_EXTENSION = "jpeg"
+
+
+def load_config(path: Path) -> tuple[dict, dict]:
+    """설정 오타·잘못된 값을 모델 로딩 전에 거부하고 상대 경로를 설정 파일 기준으로 푼다."""
+    path = Path(path).resolve()
+    config = read_json(path)
+    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
+        raise ValueError(f"렌더링 해상도 채점 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
+    if type(config["scan_max_render_dpi"]) is not int or config["scan_max_render_dpi"] < 1:
+        raise ValueError("scan_max_render_dpi는 1 이상의 정수여야 합니다.")
+    if config["cpu_threads"] is not None and (type(config["cpu_threads"]) is not int or config["cpu_threads"] < 1):
+        raise ValueError("cpu_threads는 null 또는 1 이상의 정수여야 합니다.")
+    base = path.parent
+    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
+    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}
+
+
+def page_records(input_run: Path) -> list[tuple[str, dict]]:
+    """입력 실행의 페이지 JSON(상대 경로, 기록) 목록이다. 문서 ID·페이지 순서로 정렬한다."""
+    return [(path.relative_to(input_run).as_posix(), read_json(path))
+            for path in sorted(input_run.glob("documents/*/page_*.json"))]
+
+
+def largest_image(page: pymupdf.Page) -> dict | None:
+    """페이지에 가장 넓게 놓인 그림의 xref·놓인 영역이다. source_image_dpi가 고르는 그림과 같은 기준(놓인 넓이)이다.
+
+    페이지 안에 직접 적힌 그림(inline image)은 xref가 0이라 압축 설정을 꺼낼 수 없다. 그래도 넓이 비교에는 넣어,
+    해상도를 정한 그림과 압축을 읽은 그림이 달라지지 않게 한다(호출부가 xref 0이면 무손실로 둔다).
+    """
+    best = None
+    for info in page.get_image_info(xrefs=True):
+        box = info["bbox"]
+        placed = (box[2] - box[0]) * (box[3] - box[1])
+        if placed > 0 and (best is None or placed > best["placed"]):
+            best = {"xref": info["xref"], "placed": placed}
+    return best
+
+
+def compression(document: pymupdf.Document, xref: int) -> dict:
+    """그림의 저장 형식과 JPEG 압축 설정이다. JPEG이면 양자화 표와 서브샘플링을 Pillow 저장 인자로 돌려준다."""
+    extracted = document.extract_image(xref)
+    if extracted["ext"] != JPEG_EXTENSION:
+        return {"ext": extracted["ext"], "jpeg": None}
+    image = Image.open(io.BytesIO(extracted["image"]))
+    # quantization: {표 번호: 64개 계수}. 저장할 때 qtables로 넘기면 같은 표로 압축한다(품질 값을 추정하지 않는다).
+    return {"ext": extracted["ext"],
+            "jpeg": {"qtables": {k: list(v) for k, v in image.quantization.items()},
+                     "subsampling": JpegImagePlugin.get_sampling(image)}}
+
+
+def conditions(input_run: Path, records: list[tuple[str, dict]], dpi: int, cap: int) -> list[dict]:
+    """규칙이 렌더링을 실제로 바꾸는 그림 페이지마다 시험 조건(원본 DPI·압축 설정)을 만든다."""
+    found = []
+    with SourceCache(input_run) as sources:
+        for page_json, record in records:
+            chosen, rule = render_dpi(record, dpi, cap)
+            if rule is None or chosen == dpi:
+                continue
+            page, reason = sources.page(record)
+            if page is None:
+                raise ValueError(f"원본 사본을 열 수 없습니다({reason}): {page_json}")
+            image = largest_image(page)
+            if image is None:
+                continue
+            setting = (compression(page.parent, image["xref"]) if image["xref"]
+                       else {"ext": "inline_image", "jpeg": None})
+            found.append({"index": len(found), "page_json": page_json, "page_id": record["page_id"],
+                          "source_image_dpi": source_image_dpi((record.get("images") or {}).get("items") or []),
+                          "render_dpi_rule": chosen, **setting})
+    return found
+
+
+def image_page(page: pymupdf.Page, condition: dict) -> pymupdf.Document:
+    """대상 페이지를 조건의 원본 DPI로 렌더링·압축해 같은 크기의 새 PDF 페이지 전체에 놓는다. 텍스트층이 없는 페이지가 된다."""
+    pixmap = page.get_pixmap(dpi=int(round(condition["source_image_dpi"])), alpha=False)
+    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
+    buffer = io.BytesIO()
+    if condition["jpeg"] is not None:
+        tables = {int(k): v for k, v in condition["jpeg"]["qtables"].items()}
+        image.save(buffer, format="JPEG", qtables=tables, subsampling=condition["jpeg"]["subsampling"])
+    else:
+        image.save(buffer, format="PNG")
+    document = pymupdf.open()
+    target = document.new_page(width=page.rect.width, height=page.rect.height)
+    target.insert_image(target.rect, stream=buffer.getvalue())
+    return document
+
+
+def ocr_words(parsed: dict) -> list[str]:
+    """파싱 결과 페이지 OCR 줄의 단어 토큰이다(enrich.ocr_lines와 같은 원시 결과 위치)."""
+    ocr = ((parsed.get("raw") or {}).get("res") or {}).get("overall_ocr_res") or {}
+    return [token for text in ocr.get("rec_texts", []) for token in text_layer.word_tokens(text)]
+
+
+def score(truth: list[str], found: list[str]) -> dict:
+    """단어 다중집합 일치 수와 재현율·정밀도다. 같은 단어가 여러 번 나오면 적은 쪽 횟수만큼 맞힌 것으로 센다."""
+    matched = sum((Counter(truth) & Counter(found)).values())
+    return {"truth_words": len(truth), "ocr_words": len(found), "matched": matched,
+            "recall": matched / len(truth) if truth else None, "precision": matched / len(found) if found else None}
+
+
+def pooled(rows: list[dict]) -> dict:
+    """여러 페이지의 일치 수를 모두 더해 계산한 재현율·정밀도·F1(마이크로 평균)이다."""
+    truth = sum(r["truth_words"] for r in rows)
+    found = sum(r["ocr_words"] for r in rows)
+    matched = sum(r["matched"] for r in rows)
+    recall = matched / truth if truth else None
+    precision = matched / found if found else None
+    # 재현율·정밀도가 모두 있으면 둘 다 0이어도 F1은 0이다. 일치가 없다는 측정값이라 None(측정 못 함)과 구분한다.
+    f1 = None if recall is None or precision is None else (
+        2 * recall * precision / (recall + precision) if recall + precision else 0.0)
+    return {"pages": len(rows), "truth_words": truth, "ocr_words": found, "matched": matched,
+            "recall": recall, "precision": precision, "f1": f1}
+
+
+def parser_settings(run: dict, cpu_threads: int | None = None) -> tuple[dict, dict]:
+    """입력 실행 run.json에 기록된 파서·predict 설정을 그대로 재현하는 build_parser 인자다. 다르면 멈춘다.
+
+    cpu_threads를 주면 재현을 확인한 뒤 추론 스레드 수만 바꾼다. 모델·옵션은 같고 속도만 달라지는 값이라
+    (입력 실행은 4스레드로 파싱 한 번에 수 분) 채점 시간을 줄이려고 둔다. 실제로 쓴 값은 run.json의 parser_settings에 남는다.
+    """
+    from .structure_parser import ABSENT_PROJECT_OPTIONS, parser_options, predict_options
+
+    # 옵션이 생기기 전 실행 기록에는 그 키가 없다. 그때의 동작 값으로 채워 재현을 비교한다.
+    recorded = {**ABSENT_PROJECT_OPTIONS, **run["parser_options"]}
+    arguments = {"device": recorded["device"], "formula_model": recorded["formula_recognition_model_name"],
+                 "cpu_threads": recorded["cpu_threads"]}
+    defaults = parser_options(**arguments)
+    overrides = {k: v for k, v in recorded.items() if defaults.get(k) != v}
+    if parser_options(**arguments, overrides=overrides) != recorded:
+        raise ValueError("입력 실행의 파서 설정을 재현할 수 없습니다.")
+    predict = {k: v for k, v in (run.get("predict_options") or {}).items() if predict_options().get(k) != v}
+    if cpu_threads is not None:
+        arguments["cpu_threads"] = cpu_threads
+    return {**arguments, "overrides": overrides}, predict
+
+
+def code_hashes() -> dict:
+    root = Path(__file__).resolve().parents[1]
+    files = [Path(__file__).parent / name for name in ("render_check.py", "pdf_parser.py", "structure_parser.py",
+                                                       "model_result.py", "text_layer.py", "vector_graphics.py",
+                                                       "quality_checks.py", "result_store.py")]
+    files += sorted(Path(common.__file__).parent.glob("*.py"))
+    return {p.relative_to(root).as_posix(): file_hash(p) for p in files}
+
+
+def plan(input_run: Path, config: dict) -> dict:
+    """모델을 불러오지 않고 시험 조건·대상 페이지·파서 설정을 정한다."""
+    run = read_json(input_run / RUN_FILE)
+    if run["parser"] != STRUCTURE_PARSER:
+        raise ValueError("렌더링 해상도 채점은 Structure 파싱 실행만 받습니다(E2는 Structure 설정의 실험이다).")
+    records = page_records(input_run)
+    targets = [(page_json, record) for page_json, record in records if text_layer.has_text_layer(record)]
+    return {"run": run, "dpi": run["dpi"], "conditions": conditions(input_run, records, run["dpi"],
+                                                                      config["scan_max_render_dpi"]),
+            "targets": targets}
+
+
+def render_check(input_run: Path, config: dict, context: dict, parse=None) -> dict:
+    """조건 × 대상 페이지 × 두 렌더링 방식을 파싱·채점해 새 출력 폴더에 저장하고 요약을 반환한다.
+
+    parse(image, page_id) -> 파싱 결과 dict. None이면 입력 실행과 같은 설정으로 PP-StructureV3를 불러온다(테스트는 가짜를 넣는다).
+    """
+    started = perf_counter()
+    planned = plan(input_run, config)
+    if not planned["conditions"] or not planned["targets"]:
+        raise ValueError("시험 조건(원본 DPI가 기본 DPI보다 높은 그림 페이지) 또는 텍스트층 있는 대상 페이지가 없습니다.")
+    settings, predict = parser_settings(planned["run"], config["cpu_threads"])
+    if parse is None:
+        from .structure_parser import build_parser, parse_image
+
+        parser = build_parser(settings["device"], settings["formula_model"], settings["cpu_threads"],
+                              overrides=settings["overrides"])
+
+        def parse(image, page_id):
+            return parse_image(parser, image, page_id, predict_overrides=predict)
+
+    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
+    output = context["paths"]["output_root"] / f"render_check_{planned['run']['parser']}_{stamp}"
+    output.mkdir(parents=True, exist_ok=False)
+    write_json(output / RUN_FILE, {
+        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
+        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
+        "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE),
+        "base_dpi": planned["dpi"], "conditions": planned["conditions"],
+        "targets": [page_json for page_json, _ in planned["targets"]],
+        "parser_settings": settings, "predict_overrides": predict,
+        "span_join_max_gap_em": LIMITS["span_join_max_gap_em"], "code_sha256": code_hashes()})
+    rows = []
+    with SourceCache(input_run) as sources, (output / RESULTS_FILE).open("x", encoding="utf-8") as stream:
+        for condition in planned["conditions"]:
+            for page_json, record in planned["targets"]:
+                page, reason = sources.page(record)
+                if page is None:
+                    raise ValueError(f"원본 사본을 열 수 없습니다({reason}): {page_json}")
+                truth = [token for word in text_layer.text_words(record, LIMITS["span_join_max_gap_em"])
+                         for token in text_layer.word_tokens(word["text"])]
+                with image_page(page, condition) as made:
+                    for mode in MODES:
+                        cap = config["scan_max_render_dpi"] if mode == "rule" else None
+                        prepared, image, _ = prepare_page(made[0], planned["dpi"], cap)
+                        expected = condition["render_dpi_rule"] if mode == "rule" else planned["dpi"]
+                        if prepared["render"].get("dpi") != expected:
+                            raise ValueError(f"렌더링 DPI가 예상({expected})과 다릅니다: {prepared['render'].get('dpi')}")
+                        page_id = f"{record['page_id']}:render_check:{condition['index']}:{mode}"
+                        parsed = parse(image, page_id)
+                        found = ocr_words(parsed)
+                        row = {"condition": condition["index"], "page_json": page_json, "mode": mode,
+                               "render_dpi": expected, "parsing_status": parsed.get("status"), **score(truth, found)}
+                        rows.append(row)
+                        stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
+                        stream.flush()
+                        print(json.dumps({k: row[k] for k in ("condition", "page_json", "mode", "recall", "precision")},
+                                         ensure_ascii=False), flush=True)
+    by_condition = {}
+    for condition in planned["conditions"]:
+        found = [r for r in rows if r["condition"] == condition["index"]]
+        by_condition[str(condition["index"])] = {mode: pooled([r for r in found if r["mode"] == mode]) for mode in MODES}
+    overall = {mode: pooled([r for r in rows if r["mode"] == mode]) for mode in MODES}
+    base_f1, rule_f1 = overall["base"]["f1"], overall["rule"]["f1"]
+    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "output_dir": str(output),
+               "conditions": len(planned["conditions"]), "targets": len(planned["targets"]),
+               "by_condition": by_condition, "overall": overall,
+               # 판단 기준(404쪽 파싱 시작 기준 A1): 모든 조건을 합친 F1이 규칙을 켠 쪽에서 더 높으면 켠다.
+               "rule_better": base_f1 is not None and rule_f1 is not None and rule_f1 > base_f1,
+               "failed_parses": sum(r["parsing_status"] in ("failed", "skipped") for r in rows),
+               "results_jsonl_sha256": file_hash(output / RESULTS_FILE),
+               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
+    write_json(output / SUMMARY_FILE, summary)
+    return summary
+
+
+def main(argv: list[str] | None = None) -> int:
+    cli = argparse.ArgumentParser(description="텍스트층 없는 그림 페이지 렌더링 해상도 규칙(E2) 채점")
+    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="렌더링 해상도 채점 설정 JSON")
+    cli.add_argument("--check", action="store_true", help="시험 조건·대상 목록만 출력. 모델 로딩·파일 생성 없음")
+    options = cli.parse_args(argv)
+    try:
+        config, context = load_config(options.config)
+        input_run = context["paths"]["input_run"]
+        if options.check:
+            planned = plan(input_run, config)
+            print(json.dumps({"status": "configuration_valid", "base_dpi": planned["dpi"],
+                              "conditions": [{k: c[k] for k in ("page_json", "source_image_dpi", "render_dpi_rule", "ext")}
+                                             for c in planned["conditions"]],
+                              "targets": len(planned["targets"])}, ensure_ascii=False))
+            return 0
+        summary = render_check(input_run, config, context)
+        print(json.dumps({k: summary[k] for k in ("output_dir", "overall", "rule_better")}, ensure_ascii=False))
+        return 0
+    except (OSError, ValueError, TypeError, KeyError) as exc:
+        cli.exit(2, f"렌더링 해상도 채점 실패: {exc}\n")
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())

```

### parsing/rerecognize.py

changed / verified

```diff
--- before/parsing/rerecognize.py
+++ after/parsing/rerecognize.py
@@ -1,42 +1,56 @@
-"""끝난 VL 파싱 실행에서 생성 한도에 닿은 블록만 높은 해상도로 다시 인식하는 후처리 단계다.
+"""끝난 VL 파싱 실행에서 문제 신호가 있는 블록만 조건을 바꿔 다시 인식하는 후처리 단계다.
 
 전체 위치: PDF → 파싱(outputs/parsing_vl_*) → 재인식〔현재〕(outputs/rerecognition_vl_*) → 청킹
-입력: configs/rerecognition.json(입력 실행·모델·생성 한도·DPI·프롬프트·채택 규칙), 입력 실행의
+입력: configs/rerecognition.json(입력 실행·모델·대상 규칙·시도 목록·채택 규칙), 입력 실행의
       selection.json·페이지 JSON·documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본).
 출력: 새 폴더 outputs/rerecognition_vl_<UTC 시각>/
   run.json      설정 내용·해시, 입력 실행 run.json 해시, 모델 파일 해시, 코드 해시, 환경
-  blocks.jsonl  대상 블록마다 한 줄. 원래 출력의 해시·토큰 수, 시도별 DPI·입력 크기·토큰 수·신호, 채택 결과
+  blocks.jsonl  대상 블록마다 한 줄. 대상 규칙, 원래 출력 해시·토큰 수, 시도별 영역·DPI·입력 크기·신호, 채택 결과
   crops/        시도마다 모델에 넣은 영역 이미지(RGB PNG). 원본과 눈으로 대조하는 용도
-  summary.json  대상·채택·미해결 수와 경과 시간
-
-왜 필요한가(docs/parsing/log/2026-11-11_vl.md 4.2절):
-- VL 반복 출력 3건은 출력이 생성 한도 4,096토큰에 정확히 닿은 image·chart 블록이었다.
-- 설치된 PaddleX 로컬 경로는 repetition_penalty를 무시하므로 생성 설정으로는 반복을 끊을 수 없다.
-- Toyota p2는 같은 모델·프롬프트·입력 방식에서 해상도만 576 DPI로 올리면 반복 없이 원문을 옮겼다.
-
-처리 규칙:
-- 대상: 모델과 같은 tokenizer.json으로 센 출력 토큰 수가 (생성 한도 - 여유분) 이상인 블록.
-  디코딩한 글자를 다시 인코딩하면 생성 토큰 수와 몇 개 차이 날 수 있어 여유분을 둔다(실험에서 4,095개 관찰).
-- 표·수식 등 파이프라인이 프롬프트 외 전처리(표 안 그림 토큰화, 여백 자르기)를 하는 라벨은 그 전처리를
-  재현하지 않으므로 다시 인식하지 않고 사유를 남긴다.
-- 입력: 실행 폴더의 원본 PDF 사본에서 블록 PDF 영역만 지정 DPI로 렌더링한다. 파이프라인과 같은 채널 순서
-  (BGR 배열을 변환 없이 전달)로 넣는다. 픽셀 하한·상한도 파이프라인 기본값과 같게 둔다.
-- 채택: 생성이 한도 전에 끝났고 설정한 반복·길이 신호(quality_checks.content_findings)가 없을 때만.
-  모든 DPI에서 실패하면 unresolved로 남기고, 원래 출력을 고치거나 지우지 않는다.
-
-실행 부작용: 모델 가중치 로딩(약 2GB)과 블록당 수 분~수십 분의 CPU 추론. 모델 폴더에 파일이 없으면
-PaddleX가 내려받을 수 있다. 입력 실행 폴더는 읽기만 하고, 출력 폴더는 새로 만들며 덮어쓰지 않는다.
---check는 설정·입력·대상 목록만 출력하고 모델 로딩·파일 생성을 하지 않는다.
-cpu_threads 설정은 PaddleX 정적 그래프 실행기에만 적용되고 VL 인식 모델(동적 그래프)에는 전달되지 않아
-여기서 받지 않는다(같은 문서 조사 과정에서 확인).
+  summary.json  대상 규칙·상태별 수와 경과 시간
+
+대상 규칙(원인 조사: docs/parsing/log/2026-11-13_vl.md)
+- generation_limit(P-04·C-02): 출력이 최대 생성 길이에 닿은 블록. 라벨별 (프롬프트, DPI) 시도 목록을 차례로 쓴다.
+  chart는 차트 프롬프트가 숫자를 이어 세며 한도에 닿으므로 다음 시도로 "OCR:"를 쓴다. 채택한 OCR 글자는 차트 값이 아니라
+  라벨 글자이므로 프롬프트를 기록한다.
+- truncated_text_layer_word(P-06): 레이아웃 상자가 텍스트층 단어를 잘라 반쪽 글자가 입력된 블록. 잘린 단어까지 덮도록
+  영역을 넓혀 파싱과 같은 DPI·프롬프트로 다시 인식한다. 잘린 단어가 출력에 나와야 채택한다.
+- cjk_in_latin_block(P-07): 영문 블록에 한중일 문자가 소수 섞인 블록(낮은 대비 글자를 판독하지 못한 흔적). 블록 아래 원본
+  래스터의 해상도가 파싱 DPI보다 높을 때만 원본 해상도로 다시 렌더링해 인식한다. 한중일 문자가 사라져야 채택한다.
+- table_number_recall(P-05 후속): PDF 텍스트층 숫자 중 표 출력에 남은 비율(다중집합 재현율)이 설정 기준보다 낮은 표.
+  RGB 입력에서 Toyota p32 표가 빈 표로 나온 것처럼 표 구조 생성이 무너진 경우다. 파싱과 같은 DPI·프롬프트로 다시 인식한다.
+- 타일(C-01): generation_limit 대상 중 설정한 라벨이고 모델이 입력을 줄여 넣는 큰 영역이면, 겹치는 작은 타일로 나눠 따로
+  인식해 잇는다. 큰 혼합 그림을 한 번에 넣으면 크고 깨끗한 글자만 옮기고 끝냈다. 통과하지 못한 타일(빽빽한 글자에서 반복)은
+  max_split_depth까지 4등분해 다시 인식한다. 같은 원인(한 입력에 글자가 너무 많음)을 한 단계 더 작게 나눠 다룬다.
+  나눈 조각까지 모두 통과해야 채택한다.
+- arithmetic_sequence_rows(P-15): 값 라벨이 없는 차트에서 VLM이 같은 차로 늘어나는 수치표를 지어낸 블록. 설정한 라벨만 대상이고,
+  PP-OCR로 인쇄된 글자만 다시 읽는다. 등차 수치 신호가 사라져야 해소다.
+- PP-OCR 시도(P-04·P-15): 시도 목록 항목에 prompt 대신 engine("text_ocr")을 쓰면 VLM 대신 문자 검출·인식 모델
+  (PP-OCRv6, Structure 파서와 같은 모델)로 읽고, 줄을 보강과 같은 regroup(XY-cut 순서)으로 묶는다. 생성 모델이 아니라
+  반복·지어낸 값이 생기지 않는다. 대신 차트 값이 아니라 인쇄된 글자(축·범례·라벨)만 나오므로 accepted_engine으로 남긴다.
+  근거: docs/planning/PARSING_REMAINING_ISSUES_PLAN.md 2.6절(슬라이드 p6·p15 시험).
+채택 판정: 한도 전에 끝나고 반복·길이 신호가 없어야 한다. 그리고 대상 신호마다 "해소(resolved)", "원래 출력보다 나쁘지 않음
+(not_worse)", "나빠짐(worse)"을 매겨, 모두 해소이거나 나쁘지 않고 하나 이상 해소일 때 채택한다. 신호 하나가 원래 출력에서도
+풀리지 않은 채로 남았다고(예: 원래 출력에도 없던 경계 단어) 다른 신호를 해소한 출력을 버리지 않기 위해서다.
+공통: 모델 입력 크기(smart_resize 결과)가 이전 같은 프롬프트 시도와 같거나, 모델이 보는 해상도가 원본 래스터의 설정 배수를
+넘는 시도는 건너뛰고 사유를 남긴다(같은 입력에 수십 분을 쓰지 않기 위해서다).
+표는 파이프라인처럼 OTSL 출력을 HTML로 바꾼다. 표 안 그림 토큰화는 재현하지 않으므로 PDF 이미지가 든 표는 건너뛴다.
+원래 출력을 고치거나 지우지 않는다. 채택하지 못하면 generation_limit 대상은 unresolved(청킹에서 제외),
+다른 대상은 kept_original(원래 출력 유지)로 남긴다.
+
+실행 부작용: 모델 가중치 로딩(약 2GB)과 블록당 수 분~수십 분의 CPU 추론. 입력 실행 폴더는 읽기만 하고,
+출력 폴더는 새로 만들며 덮어쓰지 않는다. --check는 설정·입력·대상 목록만 출력하고 모델 로딩·파일 생성을 하지 않는다.
+cpu_threads 설정은 PaddleX 정적 그래프 실행기에만 적용되고 VL 인식 모델(동적 그래프)에는 전달되지 않아 받지 않는다.
 """
 
 # 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, importlib.metadata는 설치 버전,
-# json은 JSONL 직렬화·콘솔 출력, Path는 경로, platform·sys는 실행 환경, perf_counter는 경과 시간이다.
+# json은 JSONL 직렬화·콘솔 출력, math는 타일 개수 계산, Counter는 숫자 다중집합, Path는 경로, platform·sys는 실행 환경, perf_counter는 경과 시간이다.
 import argparse
 from datetime import datetime, timezone
 from importlib.metadata import PackageNotFoundError, version
 import json
+import math
+from collections import Counter
 from pathlib import Path
 import platform
 import sys
@@ -49,33 +63,52 @@
 import pymupdf
 from tokenizers import Tokenizer
 
-# 내부 모듈: common은 엄격한 JSON 읽기·배타적 저장·해시, pdf_source는 선정 목록 검증,
-# quality_checks는 원래 출력과 재인식 출력을 같은 반복·길이 규칙으로 판정한다.
+# 내부 모듈: common은 엄격한 JSON 읽기·배타적 저장·해시, pdf_source는 선정 목록 검증, result_store는 실행 폴더 규칙,
+# quality_checks는 원래 출력과 재인식 출력을 같은 반복·길이 규칙으로 판정하고 대상 신호를 만든다,
+# text_layer는 단어 토큰·한중일 문자·사각형 계산을 맡는다.
+# enrich의 regroup은 PP-OCR 줄을 보강과 같은 규칙으로 문단·XY-cut 순서로 묶는다.
+# structure_parser의 apply_textline_orientation은 PP-OCR 줄 방향 판정을 Structure 파서와 같은 규칙으로 바꾼다.
 import common
 from common.files import digest, file_hash, read_json, write_json
+from .enrich import regroup
 from .pdf_source import load_selection
-# result_store는 입력 실행 폴더의 문서 ID·폴더·파일 이름 규칙을 정의한다. 파싱이 저장한 규칙 그대로 읽는다.
 from .result_store import SELECTION_FILE, SOURCE_PDF_FILE, document_id, document_path, page_stem
-from .quality_checks import RULE_VERSION, content_findings
-
-# 기본 설정 위치다. --config로 바꿀 수 있고 실제 경로·해시는 run.json에 남긴다.
+from .structure_parser import apply_textline_orientation
+from .quality_checks import (LIMITS, LIMITS_RECORD, RULE_VERSION, arithmetic_columns, arithmetic_rows, content_findings, inspect_page,
+                             table_output_numbers)
+from . import text_layer
+
 DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "rerecognition.json"
-# 아래는 설정·출력 형식의 정의다.
-CONFIG_SCHEMA = "project.rerecognition.v1"
+CONFIG_SCHEMA = "project.rerecognition.v3"
 CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "model", "generation_limit_tokens",
-                           "limit_margin_tokens", "max_new_tokens", "render_dpis", "min_pixels", "max_pixels",
-                           "channel_order", "prompts", "unsupported_labels", "rejection_rules"})
+                           "limit_margin_tokens", "max_new_tokens", "min_pixels", "max_pixels", "channel_order",
+                           "targets", "attempts", "prompts", "expand", "raster", "tiles", "unsupported_labels",
+                           "rejection_rules", "table_number_recall", "arithmetic_sequence_rows", "text_ocr"})
 MODEL_FIELDS = frozenset({"model_name", "model_dir", "device"})
+TARGETS = ("generation_limit", "truncated_text_layer_word", "cjk_in_latin_block", "table_number_recall",
+           "arithmetic_sequence_rows")
+TABLE_NUMBER_RECALL_FIELDS = frozenset({"min_recall"})
+ARITHMETIC_FIELDS = frozenset({"labels", "attempts"})
+TEXT_OCR_FIELDS = frozenset({"model_root", "text_detection_model_name", "text_recognition_model_name",
+                             "use_textline_orientation", "textline_orientation_model_name", "textline_orientation_rule",
+                             "cpu_threads", "regroup"})
+# 시도 목록 항목에 쓸 수 있는 VLM 밖 인식기다. text_ocr은 문자 검출·인식 모델이다.
+ENGINES = ("text_ocr",)
+RESOLVED, NOT_WORSE, WORSE = "resolved", "not_worse", "worse"
+EXPAND_FIELDS = frozenset({"margin_points"})
+RASTER_FIELDS = frozenset({"min_ratio", "max_render_dpi", "max_effective_ratio", "min_coverage"})
+TILE_FIELDS = frozenset({"labels", "size_points", "overlap_ratio", "dpi", "min_ink_ratio", "ink_threshold",
+                         "max_split_depth"})
 CHANNEL_ORDERS = ("bgr", "rgb")
 SUPPORTED_PARSER = "vl"
 RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
 RUN_FILE, BLOCKS_FILE, SUMMARY_FILE, CROPS_DIRECTORY = "run.json", "blocks.jsonl", "summary.json", "crops"
-TOKENIZER_FILE = "tokenizer.json"
+TOKENIZER_FILE, PREPROCESSOR_FILE = "tokenizer.json", "preprocessor_config.json"
 # PDF 1 point = 1/72 inch. DPI를 렌더링 배율로 바꾸는 정의값이다.
 POINTS_PER_INCH = 72
-# 버전을 기록할 패키지다. 재인식 출력에 영향을 주는 모델 실행·렌더링·토큰 계산 패키지만 남긴다.
 RECORDED_PACKAGES = ("paddlex", "paddleocr", "paddlepaddle", "pymupdf", "tokenizers", "numpy", "pillow")
-ACCEPTED, UNRESOLVED, SKIPPED = "accepted", "unresolved", "skipped_unsupported_label"
+ACCEPTED, UNRESOLVED, SKIPPED, KEPT = "accepted", "unresolved", "skipped_unsupported_label", "kept_original"
+TABLE_LABEL = "table"
 
 
 def load_config(path: Path) -> tuple[dict, dict]:
@@ -93,23 +126,52 @@
         raise ValueError("limit_margin_tokens는 0 이상 generation_limit_tokens 미만의 정수여야 합니다.")
     if config["min_pixels"] > config["max_pixels"]:
         raise ValueError("min_pixels는 max_pixels보다 클 수 없습니다.")
-    dpis = config["render_dpis"]
-    if not isinstance(dpis, list) or not dpis or any(type(d) is not int or d < 1 for d in dpis):
-        raise ValueError("render_dpis에는 1 이상의 정수 DPI가 하나 이상 필요합니다.")
     if config["channel_order"] not in CHANNEL_ORDERS:
         raise ValueError(f"channel_order는 {CHANNEL_ORDERS} 중 하나여야 합니다.")
+    if not isinstance(config["targets"], list) or not set(config["targets"]) <= set(TARGETS):
+        raise ValueError(f"targets는 {TARGETS} 중에서 고른 목록이어야 합니다.")
+    attempts = config["attempts"]
+    if not isinstance(attempts, dict) or set(attempts) != {"default", "by_label"}:
+        raise ValueError("attempts에는 default 목록과 by_label 객체가 필요합니다.")
+    arithmetic = config["arithmetic_sequence_rows"]
+    if not isinstance(arithmetic, dict) or set(arithmetic) != ARITHMETIC_FIELDS or not isinstance(arithmetic["labels"], list):
+        raise ValueError(f"arithmetic_sequence_rows 필드를 확인하세요: {sorted(ARITHMETIC_FIELDS)}")
+    for plan in [attempts["default"], *attempts["by_label"].values(), arithmetic["attempts"]]:
+        if not isinstance(plan, list) or not plan or any(not valid_step(a) for a in plan):
+            raise ValueError("시도 목록의 항목은 prompt 문자열 또는 engine 이름과 1 이상의 정수 dpi여야 합니다.")
+    if not isinstance(config["text_ocr"], dict) or set(config["text_ocr"]) != TEXT_OCR_FIELDS:
+        raise ValueError(f"text_ocr 필드를 확인하세요: {sorted(TEXT_OCR_FIELDS)}")
     prompts = config["prompts"]
     if (not isinstance(prompts, dict) or set(prompts) != {"default", "by_label"}
             or not isinstance(prompts["default"], str) or not isinstance(prompts["by_label"], dict)):
         raise ValueError("prompts에는 default 문자열과 by_label 객체가 필요합니다.")
+    for key, fields in (("expand", EXPAND_FIELDS), ("raster", RASTER_FIELDS), ("tiles", TILE_FIELDS)):
+        if not isinstance(config[key], dict) or set(config[key]) != fields:
+            raise ValueError(f"{key} 필드를 확인하세요: {sorted(fields)}")
+    if type(config["tiles"]["max_split_depth"]) is not int or config["tiles"]["max_split_depth"] < 0:
+        raise ValueError("tiles.max_split_depth는 0 이상의 정수여야 합니다(0이면 나누지 않음).")
     for key in ("unsupported_labels", "rejection_rules"):
         if not isinstance(config[key], list) or not all(isinstance(v, str) for v in config[key]):
             raise ValueError(f"{key}는 문자열 목록이어야 합니다.")
+    recall = config["table_number_recall"]
+    if (not isinstance(recall, dict) or set(recall) != TABLE_NUMBER_RECALL_FIELDS
+            or not isinstance(recall["min_recall"], (int, float)) or not 0 < recall["min_recall"] <= 1):
+        raise ValueError("table_number_recall.min_recall은 0 초과 1 이하의 수여야 합니다.")
     base = path.parent
     paths = {"input_run": (base / config["input_run"]).resolve(),
              "output_root": (base / config["output_root"]).resolve(),
-             "model_dir": Path(config["model"]["model_dir"]).expanduser().resolve()}
+             "model_dir": Path(config["model"]["model_dir"]).expanduser().resolve(),
+             "text_ocr_root": Path(config["text_ocr"]["model_root"]).expanduser().resolve()}
     return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}
+
+
+def valid_step(step) -> bool:
+    """시도 항목 하나: {"prompt", "dpi"}(VLM) 또는 {"engine", "dpi"}(VLM 밖 인식기)."""
+    if not isinstance(step, dict) or type(step.get("dpi")) is not int or step["dpi"] < 1:
+        return False
+    if set(step) == {"prompt", "dpi"}:
+        return isinstance(step["prompt"], str)
+    return set(step) == {"engine", "dpi"} and step["engine"] in ENGINES
 
 
 class TokenCounter:
@@ -124,17 +186,66 @@
         return len(self.tokenizer.encode(text, add_special_tokens=False).ids)
 
 
-def prompt_for(label: str, config: dict) -> str | None:
-    """라벨의 VLM 프롬프트다. 전처리를 재현하지 않는 라벨은 None이다."""
-    if label in config["unsupported_labels"]:
+def resize_factor(model_dir: Path) -> int | None:
+    """모델 입력 크기를 맞추는 배수(patch_size × merge_size)다. 전처리 설정이 없으면 None(크기 비교를 하지 않음)."""
+    path = model_dir / PREPROCESSOR_FILE
+    if not path.is_file():
         return None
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
     return config["prompts"]["by_label"].get(label, config["prompts"]["default"])
 
 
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
+def number_recall(content: str, layer_numbers: list[str]) -> float:
+    """텍스트층 숫자(다중집합) 중 표 출력에도 있는 비율이다. 같은 숫자가 여러 번 나오면 횟수까지 맞춰 센다."""
+    layer = Counter(layer_numbers)
+    total = sum(layer.values())
+    return sum((layer & table_output_numbers(content)).values()) / total if total else 1.0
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
 def find_targets(input_run: Path, config: dict, counter: TokenCounter) -> list[dict]:
-    """선정 페이지의 블록 중 출력이 생성 한도에 닿은 블록을 찾는다. 파일은 읽기만 한다."""
+    """선정 페이지의 블록 중 대상 규칙에 걸린 블록을 찾고 시도 계획을 만든다. 파일은 읽기만 한다."""
     selection = load_selection(input_run / SELECTION_FILE)
     threshold = config["generation_limit_tokens"] - config["limit_margin_tokens"]
+    enabled = set(config["targets"])
     targets = []
     for item in selection["documents"]:
         doc_id = document_id(item["document_name"])
@@ -143,22 +254,81 @@
             if not path.is_file():
                 continue
             record = read_json(path)
+            findings = {}
+            if enabled - {"generation_limit"}:
+                try:
+                    for finding in inspect_page(record)["findings"]:
+                        findings.setdefault((finding["element_id"], finding["rule"]), finding["evidence"])
+                except (KeyError, TypeError, ValueError):
+                    findings = {}
+            words = text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if text_layer.has_text_layer(record) else []
+            page_rect = (record.get("geometry") or {}).get("cropbox") or [0, 0, math.inf, math.inf]
+            parse_dpi = (record.get("render") or {}).get("dpi")
             for block in (record.get("parsing") or {}).get("blocks", []):
+                label, eid, box = block["label"], block["element_id"], block["bbox_pdf_points"]
                 tokens = counter.count(block["content"])
-                if tokens < threshold:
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
+                    notes["original_expected_present"] = present_words(block["content"], notes["expected_words"])
+                    plan.append({"prompt": prompt_for(label, config), "dpi": parse_dpi, "mode": "block",
+                                 "region_points": expand_region(box, cut_words, config["expand"]["margin_points"], page_rect)})
+                if "cjk_in_latin_block" in enabled and (eid, "cjk_in_latin_block") in findings:
+                    source = raster_dpi(record, box, config["raster"]["min_coverage"])
+                    notes["source_raster_dpi"] = source
+                    if source and parse_dpi and source >= parse_dpi * config["raster"]["min_ratio"]:
+                        rules.append("cjk_in_latin_block")
+                        notes["original_cjk_characters"] = cjk_count(block["content"])
+                        plan.append({"prompt": prompt_for(label, config), "mode": "block", "region_points": list(box),
+                                     "dpi": int(min(round(source), config["raster"]["max_render_dpi"]))})
+                if ("table_number_recall" in enabled and label == TABLE_LABEL
+                        and (eid, "table_number_mismatch") in findings):
+                    layer_numbers = sorted(n for w in words if text_layer.center_inside(w["bbox"], box)
+                                           for n in text_layer.numbers(w["text"]))
+                    recall = number_recall(block["content"], layer_numbers)
+                    if recall < config["table_number_recall"]["min_recall"]:
+                        rules.append("table_number_recall")
+                        notes["text_layer_numbers"] = layer_numbers
+                        notes["original_number_recall"] = recall
+                        # 잘린 단어 대상이 이미 같은 프롬프트·DPI 시도(넓힌 영역)를 만들었으면 그 시도로 함께 판정한다.
+                        if not any(s.get("prompt") == prompt_for(label, config) and s["dpi"] == parse_dpi for s in plan):
+                            plan.append({"prompt": prompt_for(label, config), "dpi": parse_dpi, "mode": "block",
+                                         "region_points": list(box)})
+                arithmetic = config["arithmetic_sequence_rows"]
+                if ("arithmetic_sequence_rows" in enabled and label in arithmetic["labels"]
+                        and (eid, "arithmetic_sequence_rows") in findings):
+                    rules.append("arithmetic_sequence_rows")
+                    notes["original_arithmetic_rows"] = arithmetic_count(block["content"], label)
+                    for step in arithmetic["attempts"]:
+                        if step not in [{k: s[k] for k in step if k in s} for s in plan]:
+                            plan.append({**step, "mode": "block", "region_points": list(box)})
+                if not rules:
                     continue
+                skip = None
+                if label in config["unsupported_labels"]:
+                    skip = "unsupported_label"
+                elif label == TABLE_LABEL and any(text_layer.center_inside(i["bbox"], box)
+                                                  for i in (record.get("images") or {}).get("items") or []):
+                    # 파이프라인은 표 안 그림을 토큰으로 바꿔 넣는다(tokenize_figure_of_table). 재현하지 않으므로 건너뛴다.
+                    skip = "table_with_pdf_images"
                 targets.append({
-                    "element_id": block["element_id"], "page_id": record["page_id"],
-                    "document_id": record["document_id"], "document_name": record["document_name"],
-                    "page_number": record["page_number"], "page_index": record["page_index"],
-                    "label": block["label"], "bbox_pdf_points": block["bbox_pdf_points"],
-                    "bbox_image_pixels": block.get("bbox_image_pixels"),
+                    "element_id": eid, "page_id": record["page_id"], "document_id": record["document_id"],
+                    "document_name": record["document_name"], "page_number": record["page_number"],
+                    "page_index": record["page_index"], "label": label, "bbox_pdf_points": box,
+                    "bbox_image_pixels": block.get("bbox_image_pixels"), "targets": rules, "notes": notes,
                     "page_json": path.relative_to(input_run).as_posix(), "page_json_sha256": file_hash(path),
-                    "source_sha256": record["source_sha256"],
+                    "source_sha256": record["source_sha256"], "skip": skip, "plan": plan,
+                    "source_raster_dpi": raster_dpi(record, box, config["raster"]["min_coverage"]),
                     "original": {"content_sha256": digest(block["content"].encode("utf-8")), "tokens": tokens,
                                  "characters": len(block["content"]),
-                                 "findings": [rule for rule, _ in content_findings(block["content"], block["label"])]},
-                    "prompt": prompt_for(block["label"], config),
+                                 "findings": [rule for rule, _ in content_findings(block["content"], label)]},
                 })
     return targets
 
@@ -174,6 +344,21 @@
         return np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, 3).copy()
 
 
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
 def load_model(config: dict, model_dir: Path):
     """PaddleX 인식 모델 하나만 불러온다. 지연 import로 --check와 테스트는 모델 라이브러리를 읽지 않는다."""
     from paddlex import create_model
@@ -181,9 +366,43 @@
                         device=config["model"]["device"])
 
 
+def load_text_ocr(config: dict):
+    """문자 검출·인식 파이프라인(PaddleOCR)을 불러온다. PP-OCR 시도가 처음 필요할 때만 부른다.
+
+    모델 이름은 Structure 파서(structure_parser.py)와 같은 PP-OCRv6 medium이다. 문서 방향 분류·펴기는 끈다.
+    재인식 영역은 이미 PDF에서 바로 렌더링한 것이라 회전·휨 보정이 필요 없고, 좌표 역변환도 하지 않는다.
+    oneDNN은 Structure 파서와 같은 이유(Windows 실행 오류 기록)로 끈다.
+    """
+    from paddleocr import PaddleOCR
+    settings = config["text_ocr"]
+    ocr = PaddleOCR(text_detection_model_name=settings["text_detection_model_name"],
+                    text_recognition_model_name=settings["text_recognition_model_name"],
+                    textline_orientation_model_name=settings["textline_orientation_model_name"],
+                    use_doc_orientation_classify=False, use_doc_unwarping=False,
+                    use_textline_orientation=settings["use_textline_orientation"], enable_mkldnn=False,
+                    device=config["model"]["device"], cpu_threads=settings["cpu_threads"])
+    # 줄 방향 판정 규칙은 Structure 파서와 같은 함수로 건다(textline_orientation_rule, structure_parser.TEXTLINE_ORIENTATION_MODES).
+    apply_textline_orientation(ocr.paddlex_pipeline, settings["textline_orientation_rule"])
+    return ocr
+
+
+def read_text_ocr(ocr, image_rgb: np.ndarray, settings: dict) -> str:
+    """영역 이미지를 PP-OCR로 읽고 줄을 regroup으로 묶어 줄바꿈으로 잇는다.
+
+    PaddleOCR은 numpy 배열을 OpenCV 관례인 BGR로 받으므로 채널을 뒤집어 넣는다.
+    """
+    result = next(iter(ocr.predict(image_rgb[..., ::-1].copy())))
+    lines = [{"text": text, "box": list(map(float, box))}
+             for text, box in zip(result["rec_texts"], result["rec_boxes"]) if text.strip()]
+    return "\n".join(group["text"] for group in regroup(lines, settings["regroup"])) if lines else ""
+
+
 def recognize(model, image_rgb: np.ndarray, prompt: str, config: dict) -> str:
-    """영역 이미지를 파이프라인과 같은 채널 순서·픽셀 범위로 모델에 넣고 생성 글자를 받는다."""
-    # 파이프라인은 BGR 페이지 배열에서 자른 블록을 변환 없이 넘긴다. 같은 입력을 만들려면 채널을 뒤집는다.
+    """영역 이미지를 설정한 채널 순서·픽셀 범위로 모델에 넣고 생성 글자를 받는다.
+
+    channel_order는 파싱 실행과 맞춘다. 파싱의 VLM 입력 보정(project_vlm_input_channel_order)과 같은 값을 써야
+    재인식만 다른 조건이 되지 않는다.
+    """
     image = image_rgb[..., ::-1].copy() if config["channel_order"] == "bgr" else image_rgb
     result = next(iter(model.predict([{"image": image, "query": prompt}],
                                      max_new_tokens=config["max_new_tokens"], min_pixels=config["min_pixels"],
@@ -191,18 +410,79 @@
     return result["result"]
 
 
-def judge(text: str, label: str, counter: TokenCounter, config: dict) -> dict:
-    """한도 전에 끝났는지와 반복·길이 신호를 판정한다. 둘 다 통과해야 채택한다."""
+def table_html(text: str) -> str:
+    """표 출력(OTSL)을 파이프라인과 같은 함수로 HTML로 바꾼다. 바꾸지 못하면 원래 글자를 둔다."""
+    from paddlex.inference.pipelines.paddleocr_vl.uilts import convert_otsl_to_html
+    html = convert_otsl_to_html(text)
+    return html if html else text
+
+
+def present_words(text: str, words: list[str]) -> int:
+    present = set(text_layer.word_tokens(text))
+    return sum(w in present for w in words)
+
+
+def cjk_count(text: str) -> int:
+    return sum(text_layer.is_cjk(ch) for ch in text)
+
+
+def arithmetic_count(text: str, label: str) -> int:
+    """같은 차로 늘어나는 행·열 수다(규칙 검사의 arithmetic_sequence_rows와 같은 함수)."""
+    return len(arithmetic_rows(text, label)) + len(arithmetic_columns(text, label))
+
+
+def grade(done: bool, value: float, original: float, higher_is_better: bool = True) -> str:
+    """대상 신호 하나의 판정. done이면 해소, 아니면 원래 출력과 비교해 나쁘지 않음·나빠짐이다."""
+    if done:
+        return RESOLVED
+    return NOT_WORSE if (value >= original if higher_is_better else value <= original) else WORSE
+
+
+def judge(text: str, label: str, counter: TokenCounter, config: dict, target: dict) -> dict:
+    """한도 전에 끝났는지, 반복·길이 신호, 대상 신호별 해소 여부를 판정한다(모듈 설명의 채택 판정)."""
     tokens = counter.count(text)
     ended = tokens < config["generation_limit_tokens"] - config["limit_margin_tokens"]
     findings = [rule for rule, _ in content_findings(text, label) if rule in config["rejection_rules"]]
-    return {"output_tokens": tokens, "ended_before_limit": ended, "findings": findings,
-            "accepted": ended and not findings}
+    notes, grades = target["notes"], {}
+    if "generation_limit" in target["targets"]:
+        grades["generation_limit"] = RESOLVED if ended else WORSE
+    if "truncated_text_layer_word" in target["targets"]:
+        found = present_words(text, notes["expected_words"])
+        grades["truncated_text_layer_word"] = grade(found == len(notes["expected_words"]), found,
+                                                    notes["original_expected_present"])
+    if "cjk_in_latin_block" in target["targets"]:
+        count = cjk_count(text)
+        grades["cjk_in_latin_block"] = grade(count == 0, count, notes["original_cjk_characters"], higher_is_better=False)
+    if "table_number_recall" in target["targets"]:
+        recall = number_recall(text, notes["text_layer_numbers"])
+        grades["table_number_recall"] = grade(recall >= config["table_number_recall"]["min_recall"], recall,
+                                              notes["original_number_recall"])
+    if "arithmetic_sequence_rows" in target["targets"]:
+        count = arithmetic_count(text, label)
+        grades["arithmetic_sequence_rows"] = grade(count == 0, count, notes["original_arithmetic_rows"],
+                                                   higher_is_better=False)
+    accepted = (ended and not findings and WORSE not in grades.values() and RESOLVED in grades.values())
+    return {"output_tokens": tokens, "ended_before_limit": ended, "findings": findings, "target_grades": grades,
+            "accepted": accepted}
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
 
 
 def code_hashes() -> dict:
     root = Path(__file__).resolve().parents[1]
-    files = [Path(__file__), Path(__file__).parent / "quality_checks.py", Path(__file__).parent / "pdf_source.py"]
+    files = [Path(__file__), Path(__file__).parent / "quality_checks.py", Path(__file__).parent / "pdf_source.py",
+             Path(__file__).parent / "text_layer.py", Path(__file__).parent / "table_text_layer.py",
+             Path(__file__).parent / "enrich.py"]
     files += sorted(Path(common.__file__).parent.glob("*.py"))
     return {path.relative_to(root).as_posix(): file_hash(path) for path in files}
 
@@ -229,6 +509,119 @@
             stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
 
 
+class Runner:
+    """대상 하나의 시도들을 실행하고 기록한다. 모델·측정기·출력 폴더를 묶는다.
+
+    PP-OCR은 필요한 시도가 있을 때 text_ocr_loader로 한 번만 불러온다.
+    """
+
+    def __init__(self, model, counter, config, output, factor, text_ocr_loader=None):
+        self.model, self.counter, self.config, self.output, self.factor = model, counter, config, output, factor
+        self.text_ocr_loader, self.text_ocr = text_ocr_loader, None
+
+    def attempt(self, target, pdf_path, step, seen_inputs, suffix):
+        """시도 하나. 건너뛸 조건이면 모델을 부르지 않고 사유만 남긴다."""
+        image = render_region(pdf_path, target["page_index"], step["region_points"], step["dpi"])
+        engine = step.get("engine")
+        # PP-OCR은 VLM의 smart_resize를 거치지 않아 입력 크기·유효 해상도 비교를 하지 않는다.
+        size = None if engine else model_input_size(image.shape[0], image.shape[1], self.factor, self.config)
+        region_width = step["region_points"][2] - step["region_points"][0]
+        effective_dpi = size[0] / (region_width / POINTS_PER_INCH) if size and region_width > 0 else None
+        record = {"mode": step["mode"], "prompt": step.get("prompt"), "engine": engine, "dpi": step["dpi"],
+                  "region_points": step["region_points"], "input_size": [int(image.shape[1]), int(image.shape[0])],
+                  "model_input_size": size, "effective_dpi": effective_dpi, "accepted": False}
+        key = (step.get("prompt") or engine, step["mode"], tuple(size) if size else None, tuple(step["region_points"]))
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
+        if engine:
+            if self.text_ocr is None:
+                self.text_ocr = self.text_ocr_loader()
+            text = read_text_ocr(self.text_ocr, image, self.config["text_ocr"])
+        else:
+            text = recognize(self.model, image, step["prompt"], self.config)
+        if target["label"] == TABLE_LABEL and step.get("prompt") == prompt_for(TABLE_LABEL, self.config):
+            text = table_html(text)
+        verdict = judge(text, target["label"], self.counter, self.config, target)
+        print(json.dumps({"element_id": target["element_id"], "suffix": suffix,
+                          **{k: verdict[k] for k in ("output_tokens", "ended_before_limit", "findings", "target_grades",
+                                                    "accepted")}},
+                         ensure_ascii=False), flush=True)
+        return {**record, "crop": f"{CROPS_DIRECTORY}/{crop_name}", "seconds": perf_counter() - began,
+                "text_sha256": digest(text.encode("utf-8")), "characters": len(text), "text": text, **verdict}, text
+
+    def tile(self, target, pdf_path, region, name, depth, records):
+        """타일 하나를 인식하고, 통과하지 못하면 깊이 한도까지 4등분해 다시 인식한다. (통과 여부, 글자 목록)을 반환한다."""
+        settings = self.config["tiles"]
+        image = render_region(pdf_path, target["page_index"], region, settings["dpi"])
+        ink = float((image.min(axis=2) < settings["ink_threshold"]).mean())
+        if ink < settings["min_ink_ratio"]:
+            records.append({"mode": "tile", "region_points": region, "dpi": settings["dpi"], "ink_ratio": ink,
+                            "split_depth": depth, "skipped": "blank_tile", "accepted": True})
+            return True, []
+        step = {"prompt": prompt_for(target["label"], self.config), "dpi": settings["dpi"], "mode": "tile",
+                "region_points": region}
+        record, text = self.attempt(target, pdf_path, step, set(), f"{name}_{settings['dpi']}dpi")
+        record.update(ink_ratio=ink, split_depth=depth)
+        records.append(record)
+        if record["accepted"]:
+            return True, [text or ""]
+        if depth >= settings["max_split_depth"]:
+            return False, []
+        # 가로·세로 절반으로 4등분한다. 겹침 없이 나누므로 경계에 걸친 글자는 잘릴 수 있다(dedupe_tiles가 겹침 줄만 정리).
+        x0, y0, x1, y1 = region
+        xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
+        texts, accepted = [], True
+        for index, part in enumerate([[x0, y0, xm, ym], [xm, y0, x1, ym], [x0, ym, xm, y1], [xm, ym, x1, y1]]):
+            ok, part_texts = self.tile(target, pdf_path, part, f"{name}.{index}", depth + 1, records)
+            accepted = accepted and ok
+            texts += part_texts
+        return accepted, texts
+
+    def tiles(self, target, pdf_path):
+        """큰 그림을 타일로 나눠 인식한다. 거의 빈 타일(잉크 비율 미만)은 모델에 넣지 않는다."""
+        texts, records, accepted = [], [], True
+        for index, region in enumerate(tile_regions(target["bbox_pdf_points"], self.config["tiles"])):
+            ok, tile_texts = self.tile(target, pdf_path, region, f"tile{index}", 0, records)
+            accepted = accepted and ok
+            texts += tile_texts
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
+                       accepted_prompt=record.get("prompt"), accepted_engine=record.get("engine"))
+        else:
+            row["status"] = UNRESOLVED if "generation_limit" in target["targets"] else KEPT
+        return row
+
+
 def rerecognize(input_run: Path, config: dict, context: dict, counter: TokenCounter, model) -> dict:
     """대상 블록을 다시 인식해 새 폴더에 저장하고 요약을 반환한다."""
     started = perf_counter()
@@ -236,62 +629,58 @@
     output = context["paths"]["output_root"] / f"rerecognition_{SUPPORTED_PARSER}_{stamp}"
     (output / CROPS_DIRECTORY).mkdir(parents=True, exist_ok=False)
     model_dir = context["paths"]["model_dir"]
+    factor = resize_factor(model_dir)
     write_json(output / RUN_FILE, {
         "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
         "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
         "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE),
-        "model": {**config["model"], "resolved_model_dir": str(model_dir), "files": model_files(model_dir)},
-        "tokenizer": counter.record, "quality_rule_version": RULE_VERSION,
+        "model": {**config["model"], "resolved_model_dir": str(model_dir), "files": model_files(model_dir),
+                  "resize_factor": factor},
+        # PP-OCR 시도에 쓰는 모델 폴더의 파일 해시다. 실제로 불렀는지는 blocks.jsonl의 시도 기록(engine)으로 본다.
+        "text_ocr": {name: model_files(context["paths"]["text_ocr_root"] / name)
+                     for name in (config["text_ocr"]["text_detection_model_name"],
+                                  config["text_ocr"]["text_recognition_model_name"],
+                                  config["text_ocr"]["textline_orientation_model_name"])
+                     if (context["paths"]["text_ocr_root"] / name).is_dir()},
+        "tokenizer": counter.record, "quality_rule_version": RULE_VERSION, "quality_checks": LIMITS_RECORD,
         "code_sha256": code_hashes(), "environment": environment()})
 
+    runner = Runner(model, counter, config, output, factor, text_ocr_loader=lambda: load_text_ocr(config))
     rows = []
     for target in find_targets(input_run, config, counter):
-        row = {**target, "id_origin": "project_generated", "attempts": [], "status": None,
-               "content": None, "content_sha256": None}
-        if target["prompt"] is None:
-            row["status"] = SKIPPED
-            rows.append(row)
+        if target["skip"] is not None:
+            rows.append({**target, "id_origin": "project_generated", "attempts": [],
+                         "status": SKIPPED if "generation_limit" in target["targets"] else KEPT,
+                         "mode": None, "content": None, "content_sha256": None})
             continue
         pdf_path = input_run / document_path(target["document_id"], SOURCE_PDF_FILE)
         if file_hash(pdf_path) != target["source_sha256"]:
             raise ValueError(f"원본 PDF 사본의 해시가 페이지 기록과 다릅니다: {pdf_path}")
-        for dpi in config["render_dpis"]:
-            image = render_region(pdf_path, target["page_index"], target["bbox_pdf_points"], dpi)
-            crop_name = f"{target['element_id'].replace(':', '_')}_{dpi}dpi.png"
-            Image.fromarray(image).save(output / CROPS_DIRECTORY / crop_name)
-            began = perf_counter()
-            text = recognize(model, image, target["prompt"], config)
-            verdict = judge(text, target["label"], counter, config)
-            row["attempts"].append({"dpi": dpi, "input_size": [int(image.shape[1]), int(image.shape[0])],
-                                    "crop": f"{CROPS_DIRECTORY}/{crop_name}", "seconds": perf_counter() - began,
-                                    "text_sha256": digest(text.encode("utf-8")), "characters": len(text),
-                                    "text": text, **verdict})
-            print(json.dumps({"element_id": target["element_id"], "dpi": dpi,
-                              **{k: verdict[k] for k in ("output_tokens", "ended_before_limit", "findings", "accepted")}},
-                             ensure_ascii=False), flush=True)
-            if verdict["accepted"]:
-                row.update(status=ACCEPTED, content=text, content_sha256=digest(text.encode("utf-8")))
-                break
-        if row["status"] is None:
-            row["status"] = UNRESOLVED
-        rows.append(row)
+        rows.append(runner.run(target, pdf_path))
 
     write_jsonl(output / BLOCKS_FILE, rows)
-    counts = {status: sum(r["status"] == status for r in rows) for status in (ACCEPTED, UNRESOLVED, SKIPPED)}
+    counts = {status: sum(r["status"] == status for r in rows) for status in (ACCEPTED, UNRESOLVED, SKIPPED, KEPT)}
+    by_target = {}
+    for row in rows:
+        for rule in row["targets"]:
+            by_target.setdefault(rule, {}).setdefault(row["status"], 0)
+            by_target[rule][row["status"]] += 1
     summary = {"schema_version": CONFIG_SCHEMA, "status": "completed",
                "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                "elapsed_seconds": perf_counter() - started, "input_run": str(input_run), "output_dir": str(output),
-               "targets": len(rows), **counts,
-               "blocks": [{"element_id": r["element_id"], "label": r["label"], "status": r["status"],
-                           "original_tokens": r["original"]["tokens"],
-                           "attempts": [{k: a[k] for k in ("dpi", "output_tokens", "ended_before_limit", "findings")}
+               "targets": len(rows), **counts, "by_target": by_target,
+               "blocks": [{"element_id": r["element_id"], "label": r["label"], "targets": r["targets"],
+                           "status": r["status"], "mode": r["mode"], "original_tokens": r["original"]["tokens"],
+                           "attempts": [{k: a.get(k) for k in ("mode", "prompt", "engine", "dpi", "output_tokens",
+                                                               "ended_before_limit", "findings", "target_grades", "skipped",
+                                                               "accepted")}
                                         for a in r["attempts"]]} for r in rows]}
     write_json(output / SUMMARY_FILE, summary)
     return summary
 
 
 def main(argv: list[str] | None = None) -> int:
-    cli = argparse.ArgumentParser(description="VL 생성 한도 블록의 고해상도 재인식")
+    cli = argparse.ArgumentParser(description="VL 문제 신호 블록의 조건을 바꾼 재인식")
     cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="재인식 설정 JSON")
     cli.add_argument("--input-run", type=Path, help="설정의 input_run 대신 처리할 VL 파싱 실행 폴더")
     cli.add_argument("--check", action="store_true", help="설정·입력·대상 확인만. 모델 로딩·파일 생성 없음")
@@ -309,13 +698,15 @@
         if options.check:
             targets = find_targets(input_run, config, counter)
             print(json.dumps({"status": "configuration_valid", "input_run": str(input_run),
-                              "targets": [{k: t[k] for k in ("element_id", "label", "prompt")}
-                                          | {"original_tokens": t["original"]["tokens"]} for t in targets]},
+                              "targets": [{k: t[k] for k in ("element_id", "label", "targets", "skip")}
+                                          | {"original_tokens": t["original"]["tokens"],
+                                             "plan": [(s.get("prompt") or s.get("engine"), s["dpi"]) for s in t["plan"]]}
+                                          for t in targets]},
                              ensure_ascii=False, indent=2))
             return 0
         model = load_model(config, context["paths"]["model_dir"])
         summary = rerecognize(input_run, config, context, counter, model)
-        print(json.dumps({k: summary[k] for k in ("output_dir", "targets", ACCEPTED, UNRESOLVED, SKIPPED)},
+        print(json.dumps({k: summary[k] for k in ("output_dir", "targets", ACCEPTED, UNRESOLVED, SKIPPED, KEPT)},
                          ensure_ascii=False))
         return 0 if not summary[UNRESOLVED] else 1
     except (OSError, ValueError, TypeError, KeyError) as exc:

```

### parsing/resume.py

changed / verified

```diff
--- before/parsing/resume.py
+++ after/parsing/resume.py
@@ -93,6 +93,8 @@
         selection=root / SELECTION_FILE, base_url=base_url, pdf_directory=pdf_directory,
         output_dir=root, parser=parser, device=options.get("device"),
         cpu_threads=options.get("cpu_threads"), dpi=metadata.get("dpi"),
+        # 이 기록이 없는 이전 실행은 규칙 없이 렌더링했으므로 None이다.
+        scan_max_dpi=metadata.get("scan_max_render_dpi"),
         formula_model=options.get("formula_recognition_model_name") if parser == "structure" else None,
         timeout=metadata.get("http_timeout_seconds"), all_pages=bool(metadata.get("all_pages")))
     return args, metadata, selection

```

### parsing/run.py

changed / verified

```diff
--- before/parsing/run.py
+++ after/parsing/run.py
@@ -112,6 +112,9 @@
     cli.add_argument("--device", default=DEFAULT_DEVICE, help="예: cpu 또는 gpu:0")
     cli.add_argument("--cpu-threads", type=positive_int, default=DEFAULT_CPU_THREADS)
     cli.add_argument("--dpi", type=positive_int, default=DEFAULT_DPI)
+    # 기본값 None은 규칙을 쓰지 않는다는 뜻이다(이전 실행과 같은 렌더링). 값은 run.json의 scan_max_render_dpi에 남는다.
+    cli.add_argument("--scan-max-dpi", type=positive_int, default=None,
+                     help="텍스트층 없는 페이지를 그림 원본 해상도로 렌더링할 때의 DPI 상한. 생략하면 모든 페이지를 --dpi로 렌더링")
     cli.add_argument("--formula-model", help="structure 경로에서 사용할 수식 모델 ID")
     cli.add_argument(
         "--timeout",
@@ -238,7 +241,8 @@
 
         page_stage = "prepare_page"
         with measure(recorder, "page_prepare", page_id=page_id):
-            prepared, image, png = prepare_page(document[number - 1], context.args.dpi)
+            prepared, image, png = prepare_page(document[number - 1], context.args.dpi,
+                                                getattr(context.args, "scan_max_dpi", None))
         record.update(prepared)
 
         if png is not None:
@@ -557,6 +561,8 @@
         "parser": args.parser,
         "parser_options": options,
         "dpi": args.dpi,
+        # 텍스트층 없는 페이지의 렌더링 DPI 상한이다. null이면 모든 페이지를 dpi로 렌더링했다. 페이지별 실제 DPI는 페이지 JSON render.dpi다.
+        "scan_max_render_dpi": getattr(args, "scan_max_dpi", None),
         "http_timeout_seconds": args.timeout,
         "all_pages": args.all_pages,
         "base_url": args.base_url,

```

### parsing/structure_parser.py

changed / verified

```diff
--- before/parsing/structure_parser.py
+++ after/parsing/structure_parser.py
@@ -1,7 +1,7 @@
 """
 PP-StructureV3 비교 경로의 설정·모델 로딩·페이지 추론을 담당한다.
 run.py가 전달한 BGR 페이지 이미지를 model_result.py의 저장 규칙으로 정리한다.
-문자 OCR은 PP-OCRv6 medium, 수식 인식은 실행 시 지정한 모델을 사용한다.
+OCR은 PP-OCRv6 medium, 수식 인식은 실행 시 지정한 모델을 사용한다.
 모델 원본 출력과 영역을 반환하며 PDF 좌표 변환·저장은 run.py에 맡긴다.
 모델 초기화 시 다운로드와 캐시 생성이 발생할 수 있다.
 생성자 설정은 parser_options(), 페이지별 predict 설정은 predict_options()가 정하며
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
@@ -54,7 +62,7 @@
         # v6를 그 옵션에 넣지 않고 설치된 구현이 받는 모델 이름을 직접 지정한다.
         "text_detection_model_name": "PP-OCRv6_medium_det",
         "text_recognition_model_name": "PP-OCRv6_medium_rec",
-        # 수식 인식 모델은 문자 OCR과 별개다. 실행에서 선택한 ID를 기록한다.
+        # 수식 인식 모델은 OCR과 별개다. 실행에서 선택한 ID를 기록한다.
         "formula_recognition_model_name": formula_model,
         "use_formula_recognition": True,
         # 선정 페이지의 표·차트 정보를 보존하려는 설정이며 정확성은 원본과 대조한다.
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
@@ -148,29 +160,95 @@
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
+    # OCRPipeline은 병렬 래퍼이고 실제 모델은 안쪽 _pipeline(_OCRPipeline)에 있다. 경로가 없으면 버전이 바뀐 것이라 멈춘다.
+    core = getattr(ocr_pipeline, "_pipeline", ocr_pipeline)
+    if not getattr(core, "use_textline_orientation", False):
+        return
+    try:
+        classifier, recognizer = core.textline_orientation_model, core.text_rec_model
+    except AttributeError as exc:
+        raise RuntimeError("OCR 파이프라인의 방향 분류·인식 모델 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc
+    if isinstance(classifier, _Delegate):
+        return
+
+    def classify(original, images, *args, **kwargs):
+        images = list(images)
+        results = list(original(images, *args, **kwargs))
+        flagged = [i for i, r in enumerate(results) if int(np.asarray(r["class_ids"]).ravel()[0]) == ROTATED_180]
+        if not flagged:
+            return results
+        # 그대로인 줄과 180도 돌린 줄을 한 번에 인식한다. rot90(k=2)는 PaddleX rotate_image(180)와 같은 픽셀 배치다.
+        reads = list(recognizer([images[i] for i in flagged] + [np.rot90(images[i], 2).copy() for i in flagged]))
+        for k, i in enumerate(flagged):
+            upright, rotated = float(reads[k]["rec_score"]), float(reads[len(flagged) + k]["rec_score"])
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
+        ocr_pipelines = [pipeline.general_ocr_pipeline,
+                         getattr(pipeline.table_recognition_pipeline, "general_ocr_pipeline", None)]
+    except AttributeError as exc:
+        raise RuntimeError("OCR 하위 파이프라인 경로를 찾지 못했습니다. PaddleX 버전을 확인하세요.") from exc
+    for ocr_pipeline in ocr_pipelines:
+        if ocr_pipeline is not None:
+            apply_textline_orientation(ocr_pipeline, orientation, parser.project_textline_orientation_log)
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
@@ -178,3 +256,8 @@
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

added / verified

```diff
--- before/parsing/table_resplit.py
+++ after/parsing/table_resplit.py
@@ -0,0 +1,519 @@
+"""Structure 실행에서 구조가 깨진 표만 흰 여백에서 나눠 다시 인식하는 후처리 단계다(P-12 행 분할, P-02 표 분할).
+
+전체 위치: PDF → 파싱(outputs/parsing_structure_*) → 표 재분할〔현재〕(outputs/table_resplit_structure_*) → 청킹
+입력: configs/table_resplit.json(입력 실행·분할 수·흰 여백 기준·벡터 그래픽 분할 기준·표 인식 옵션), 입력 실행의 run.json(파서 설정)·
+      페이지 JSON·페이지 PNG·documents/<문서 ID>/source.pdf(벡터 그래픽, sha256 확인).
+출력: 새 폴더 outputs/table_resplit_structure_<UTC 시각>/
+  run.json      설정 내용·해시, 입력 실행 run.json 해시, 코드 해시
+  blocks.jsonl  채택한 표마다 replace 한 줄(표 분할은 나머지 조각마다 add 한 줄 더). 보강(enrich.py)과 같은
+                형식이라 청킹이 enrichment_runs로 읽는다.
+  summary.json  대상·채택 수와 분할별 결과
+
+왜 필요한가(docs/parsing/log/2026-11-13_structure.md 5.2절)
+- 표 구조 모델(SLANet_plus·SLANeXt_wired)은 구조 토큰을 501개까지만 낸다. 상한은 내보낸 모델 그래프에 고정돼 바꿀 수 없다.
+- 상한에 닿은 RAG p6 표는 63행에서 잘렸고 남은 글자가 마지막 칸에 몰렸다. 표를 3조각으로 나눠 다시 인식하자 72행이 됐다.
+
+처리 A: 행 분할(rows, P-12)
+1. 규칙 검사(quality_checks)가 table_structure_limit 신호를 낸 표만 대상이다.
+2. 저장된 페이지 PNG에서 표 영역을 자르고, 표 너비 전체가 흰색인 가로 여백을 분할 후보로 찾는다.
+3. 조각 수 2..max_pieces마다 높이를 고르게 나누는 흰 여백에서 자르고, 파싱 때와 같은 Structure 파서의 OCR·표 인식
+   하위 파이프라인으로 조각마다 인식한다. 조각의 행을 순서대로 이어 하나의 표로 만든다.
+4. 채택 후보: 모든 조각의 구조 토큰이 상한 미만이고, 이은 표의 셀이 없는 자리(unfilled_slots)가 0이며, 행 수가 텍스트층 줄 수를
+   넘지 않는다(텍스트층이 있을 때). 후보 중 행이 가장 많은 분할을 고르고, 같으면 조각이 적은 쪽을 고른다.
+   행이 많을수록 여러 행이 한 칸에 몰리지 않았다는 뜻이고, 텍스트층 줄 수는 행을 잘못 쪼갠 경우를 막는 상한이다.
+
+처리 B: 표 분할(structures, P-02)
+1. 상한 신호는 없고 표 격자에 셀이 없는 자리가 있는(table_grid) 표가 대상이다. 레이아웃 모델이 서로 다른 구조(연표 표와 두 목록)를
+   상자 하나로 낸 경우다. 나누는 방법은 설정 structures.methods 순서로 시도하고 처음 채택된 방법을 쓴다.
+B-1 벡터 그래픽 분할(vector_graphics, docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 3.3절)
+   원본 사본에서 표 상자와 겹치는 그리기 경로를 읽어 link_gap_points 이내로 닿는 것끼리 덩어리로 잇고(vector_graphics.py),
+   덩어리 범위에 XY-cut을 적용해 자를 위치를 정한다. 자를 위치를 가로지르는 텍스트층 단어가 있으면 그 위치는 쓰지 않는다
+   (두 근거가 같은 위치를 가리킬 때만 자른다). 벡터 그래픽이 없는 표는 텍스트층 단어 상자에 XY-cut을 적용하되, 빈 간격이
+   단어 높이 중앙값의 text_min_gap_ratio배 이상인 곳만 자른다. 텍스트층도 벡터 그래픽도 없는 스캔 페이지는 나누지 않는다
+   (픽셀에서 선을 찾는 방법은 구현하지 않았다, 계획 3.4절).
+   채택: 조각 표들의 셀이 없는 자리 합이 원래보다 늘지 않고, 표 영역 텍스트층 숫자가 조각 표에 모두 들어간다.
+   텍스트층만으로 나눈 경우는 조각 표마다 열이 text_min_piece_columns개 이상이어야 한다. 선 없는 표의 열 사이 빈 간격에서
+   잘라 한 열짜리 조각 표를 만드는 것을 막기 위해서다. 레이아웃 모델의 낮은 점수 안쪽 후보와의 비교(계획 3.2절)는 하지 않았다.
+B-2 흰 여백 분할(white_bands, docs/planning/PARSING_REMAINING_ISSUES_PLAN.md 2.3절)
+2. 표 너비 전체가 흰 가로 여백에서 모두 자르되, 위·아래 조각이 min_piece_pixels보다 얇아지는 여백은 쓰지 않는다(범례 한 줄 같은
+   조각을 표로 인식하지 않기 위해서다). 조각마다 높이 전체가 흰 세로 여백 중 가장 넓은 것 하나(min_vertical_band_pixels 이상,
+   가장자리에 붙은 여백 제외)에서 한 번만 나눈다. 세로 선이 없는 표는 열 사이가 모두 흰 세로 여백이라 여러 번 나누면 열마다 쪼개진다.
+3. 채택: 조각들의 셀이 없는 자리 합이 원래보다 적고, 조각 HTML에 든 텍스트층 단어 재현율이 원래 표보다 낮지 않다.
+4. 출력: 첫 조각은 원래 블록 내용을 바꾸고(content_bbox_pdf_points에 조각 영역), 나머지 조각은 바로 뒤 파생 표 블록(add)이다.
+원래 페이지 JSON은 읽기만 한다. 실행 부작용: Structure 모델 로딩과 조각당 수십 초의 CPU 추론.
+"""
+
+# 표준 라이브러리: argparse는 CLI, Counter는 단어 다중집합, datetime은 UTC 실행 이름, json은 JSONL, re는 표 행 추출,
+# statistics는 텍스트층 단어 높이 중앙값, Path는 경로, perf_counter는 시간이다.
+import argparse
+from collections import Counter
+from datetime import datetime, timezone
+import json
+from pathlib import Path
+import re
+import statistics
+from time import perf_counter
+
+# 외부 라이브러리: numpy는 흰 여백 계산과 모델 입력 배열, PIL(Pillow)은 저장된 페이지 PNG 읽기다.
+import numpy as np
+from PIL import Image
+
+# 내부 모듈: common은 JSON·해시, pdf_source·result_store는 선정 목록과 실행 폴더 규칙, quality_checks는 대상 신호·표 격자·구조 토큰,
+# text_layer는 텍스트층 줄 수·단어 토큰·XY-cut 영역 나누기, enrich.to_pdf는 조각 픽셀 좌표를 PDF point로 바꾸고,
+# vector_graphics는 원본 사본의 그리기 경로와 덩어리, table_text_layer는 표 숫자 다중집합이다.
+# structure_parser는 파싱 때와 같은 설정으로 Structure 파서를 만든다.
+import common
+from common.files import digest, file_hash, read_json, write_json
+from .pdf_source import load_selection
+from .result_store import SELECTION_FILE, document_id, document_path, page_stem
+from .enrich import to_pdf
+from .quality_checks import LIMITS, LIMITS_RECORD, TableGrid, inspect_page, structure_token_count
+from . import table_text_layer, text_layer, vector_graphics
+
+DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "table_resplit.json"
+CONFIG_SCHEMA = "project.table_resplit.v3"
+CONFIG_FIELDS = frozenset({"schema_version", "input_run", "output_root", "device", "cpu_threads", "max_pieces",
+                           "white_threshold", "min_band_pixels", "structures", "table_options"})
+STRUCTURE_FIELDS = frozenset({"methods", "min_piece_pixels", "min_vertical_band_pixels", "link_gap_points",
+                              "text_min_gap_ratio", "text_min_piece_columns"})
+ROWS, STRUCTURES = "rows", "structures"
+# 표 분할 방법 이름이다. vector_graphics는 벡터 그래픽(없으면 텍스트층) 간격, white_bands는 흰 여백이다.
+VECTOR_GRAPHICS, WHITE_BANDS = "vector_graphics", "white_bands"
+STRUCTURE_METHODS = (VECTOR_GRAPHICS, WHITE_BANDS)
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
+    settings = config["structures"]
+    if not isinstance(settings, dict) or set(settings) != STRUCTURE_FIELDS:
+        raise ValueError(f"structures 필드를 확인하세요: {sorted(STRUCTURE_FIELDS)}")
+    if (not isinstance(settings["methods"], list) or not settings["methods"]
+            or not set(settings["methods"]) <= set(STRUCTURE_METHODS) or len(set(settings["methods"])) != len(settings["methods"])):
+        raise ValueError(f"structures.methods는 {STRUCTURE_METHODS} 중에서 겹치지 않게 고른 목록이어야 합니다.")
+    for key in ("min_piece_pixels", "min_vertical_band_pixels", "text_min_piece_columns"):
+        if type(settings[key]) is not int or settings[key] < 1:
+            raise ValueError(f"structures.{key}는 1 이상의 정수여야 합니다.")
+    for key in ("link_gap_points", "text_min_gap_ratio"):
+        if type(settings[key]) not in (int, float) or settings[key] <= 0:
+            raise ValueError(f"structures.{key}는 0보다 큰 수여야 합니다.")
+    if config["max_pieces"] < 2:
+        raise ValueError("max_pieces는 2 이상이어야 합니다.")
+    base = path.parent
+    paths = {"input_run": (base / config["input_run"]).resolve(), "output_root": (base / config["output_root"]).resolve()}
+    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}
+
+
+def white_runs(white: np.ndarray, min_size: int) -> list[tuple[int, int]]:
+    """참(흰색)이 min_size 이상 이어진 구간 [시작, 끝)이다. 양 끝에 붙은 구간은 뺀다(표 바깥 가장자리라 두 구조를 가르는 흰 여백이 아니다)."""
+    runs, start = [], None
+    for index, is_white in enumerate(list(white) + [False]):
+        if is_white and start is None:
+            start = index
+        elif not is_white and start is not None:
+            if index - start >= min_size and start > 0 and index < len(white):
+                runs.append((start, index))
+            start = None
+    return runs
+
+
+def white_bands(gray: np.ndarray, threshold: int, min_height: int) -> list[int]:
+    """표 너비 전체가 threshold 이상(흰색)인 가로 여백의 가운데 행 번호다. 위·아래 끝에 붙은 여백은 뺀다."""
+    return [(a + b - 1) // 2 for a, b in white_runs((gray >= threshold).all(axis=1), min_height)]
+
+
+def structure_pieces(gray: np.ndarray, config: dict) -> list[list[int]]:
+    """표 분할 조각의 [x0, y0, x1, y1](자른 이미지 픽셀)이다. 나눌 여백이 없으면 원래 영역 하나다(처리 B의 2)."""
+    settings = config["structures"]
+    height, width = gray.shape
+    rows, top = [], 0
+    for center in white_bands(gray, config["white_threshold"], config["min_band_pixels"]):
+        if center - top >= settings["min_piece_pixels"] and height - center >= settings["min_piece_pixels"]:
+            rows.append((top, center))
+            top = center
+    rows.append((top, height))
+    pieces = []
+    for y0, y1 in rows:
+        columns = white_runs((gray[y0:y1] >= config["white_threshold"]).all(axis=0), settings["min_vertical_band_pixels"])
+        if columns:
+            a, b = max(columns, key=lambda run: run[1] - run[0])
+            middle = (a + b) // 2
+            pieces += [[0, y0, middle, y1], [middle, y0, width, y1]]
+        else:
+            pieces.append([0, y0, width, y1])
+    return pieces
+
+
+def choose_cuts(bands: list[int], height: int, pieces: int) -> list[int] | None:
+    """높이를 pieces 등분하는 위치에 가장 가까운 흰 여백을 고른다. 서로 다른 여백이 모자라면 None이다."""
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
+def find_targets(input_run: Path) -> list[tuple[Path, dict, dict, str]]:
+    """처리할 Structure 표 블록과 방식이다. 상한 신호가 있으면 행 분할, 없고 셀이 없는 자리만 있으면 표 분할이다.
+
+    반환: [(페이지 경로, 페이지 기록, 블록, 방식)].
+    """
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
+            findings = inspect_page(record)["findings"]
+            limited = {f["element_id"] for f in findings if f["rule"] == "table_structure_limit"}
+            irregular = {f["element_id"] for f in findings if f["rule"] == "table_grid" and f["status"] == "suspected"}
+            for b in record["parsing"]["blocks"]:
+                if b["element_id"] in limited:
+                    targets.append((path, record, b, ROWS))
+                elif b["element_id"] in irregular:
+                    targets.append((path, record, b, STRUCTURES))
+    return targets
+
+
+def word_recall(content: str, words: list[str]) -> float:
+    """표 영역 텍스트층 단어 토큰(다중집합) 중 표 HTML에도 있는 비율이다. 단어가 없으면 1."""
+    layer = Counter(words)
+    output = Counter(text_layer.word_tokens(re.sub(r"<[^>]*>", " ", content)))
+    total = sum(layer.values())
+    return sum((layer & output).values()) / total if total else 1.0
+
+
+def unfilled(content: str) -> int | None:
+    try:
+        return TableGrid().measure(content)["unfilled_slots"]
+    except ValueError:
+        return None
+
+
+def resplit(input_run: Path, config: dict, context: dict, pipeline) -> dict:
+    started = perf_counter()
+    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
+    output = context["paths"]["output_root"] / f"table_resplit_structure_{stamp}"
+    output.mkdir(parents=True, exist_ok=False)
+    root = Path(__file__).resolve().parents[1]
+    code = [Path(__file__).parent / name for name in ("table_resplit.py", "quality_checks.py", "text_layer.py",
+                                                       "table_text_layer.py", "enrich.py", "structure_parser.py",
+                                                       "vector_graphics.py", "result_store.py", "pdf_source.py")]
+    code += sorted(Path(common.__file__).parent.glob("*.py"))
+    write_json(output / RUN_FILE, {
+        "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
+        "config": config, "config_path": context["path"], "config_sha256": context["sha256"],
+        "input_run": str(input_run), "input_run_json_sha256": file_hash(input_run / RUN_FILE),
+        "quality_checks": LIMITS_RECORD, "code_sha256": {p.relative_to(root).as_posix(): file_hash(p) for p in code}})
+    rows, attempts_summary = [], []
+    # 원본 사본은 문서마다 한 번만 확인·연다(벡터 그래픽 분할). 없거나 해시가 다르면 그 방법만 건너뛰고 사유를 남긴다.
+    with vector_graphics.SourceCache(input_run) as sources:
+        for path, record, block, mode in find_targets(input_run):
+            rows, attempts_summary = resplit_block(pipeline, sources, input_run, path, record, block, mode, config,
+                                                   rows, attempts_summary)
+    return finish(output, input_run, rows, attempts_summary, started)
+
+
+def resplit_block(pipeline, sources: vector_graphics.SourceCache, input_run: Path, path: Path, record: dict, block: dict,
+                  mode: str, config: dict, rows: list, attempts_summary: list) -> tuple[list, list]:
+    """대상 표 하나를 처리해 채택 행과 요약 항목을 더한 목록을 돌려준다(처리 A 또는 B)."""
+    image = np.array(Image.open(input_run / record["page_image"]["path"]).convert("RGB"))
+    x0, y0, x1, y1 = (int(round(v)) for v in block["bbox_image_pixels"])
+    # 파싱 단계는 BGR 배열을 넘긴다(pdf_parser.prepare_page). 같은 입력을 만들려고 채널을 뒤집는다.
+    crop = image[y0:y1, x0:x1][..., ::-1].copy()
+    gray = crop.mean(axis=2)
+    common_fields = {"page_id": record["page_id"], "page_json": path.relative_to(input_run).as_posix(),
+                     "page_json_sha256": file_hash(path), "id_origin": "project_generated"}
+    if mode == STRUCTURES:
+        found, summary_item = [], {"element_id": block["element_id"], "mode": STRUCTURES, "methods": []}
+        for method in config["structures"]["methods"]:
+            if method == VECTOR_GRAPHICS:
+                found, item = split_by_vector_graphics(pipeline, sources, record, block, crop, config, common_fields)
+            else:
+                found, item = split_structures(pipeline, record, block, crop, gray, config, common_fields)
+            summary_item["methods"].append(item)
+            if found:
+                break
+        summary_item["accepted"] = bool(found)
+        attempts_summary.append(summary_item)
+        return rows + found, attempts_summary
+    bands = white_bands(gray, config["white_threshold"], config["min_band_pixels"])
+    layer_rows = None
+    if text_layer.has_text_layer(record):
+        words = [w for w in text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if text_layer.center_inside(w["bbox"], block["bbox_pdf_points"])]
+        layer_rows = len(text_layer.group_rows(words, LIMITS["table_row_y_tolerance"])) if words else None
+    tried = []
+    for pieces in range(2, config["max_pieces"] + 1):
+        cuts = choose_cuts(bands, crop.shape[0], pieces)
+        if cuts is None:
+            tried.append({"pieces": pieces, "skipped": "not_enough_white_bands"})
+            continue
+        edges = [0, *cuts, crop.shape[0]]
+        began = perf_counter()
+        htmls = [recognize_piece(pipeline, crop[a:b].copy(), config["table_options"]) for a, b in zip(edges, edges[1:])]
+        merged = merge_rows(htmls)
+        tokens = [structure_token_count(h) for h in htmls]
+        try:
+            grid = TableGrid().measure(merged)
+        except ValueError as exc:
+            grid = {"error": str(exc)}
+        ok = (all(t < LIMITS["table_structure_tokens"] for t in tokens) and grid.get("unfilled_slots") == 0
+              and (layer_rows is None or grid.get("rows", 0) <= layer_rows))
+        tried.append({"pieces": pieces, "cuts": cuts, "structure_tokens": tokens, "grid": grid, "candidate": ok,
+                      "seconds": perf_counter() - began, "content": merged})
+        print(json.dumps({"element_id": block["element_id"], "pieces": pieces, "tokens": tokens, "grid": grid,
+                          "candidate": ok}, ensure_ascii=False), flush=True)
+    candidates = [t for t in tried if t.get("candidate")]
+    best = max(candidates, key=lambda t: (t["grid"]["rows"], -t["pieces"]), default=None)
+    attempts_summary.append({"element_id": block["element_id"], "mode": ROWS, "text_layer_rows": layer_rows,
+                             "original_grid": TableGrid().measure(block["content"]),
+                             "tried": [{k: v for k, v in t.items() if k != "content"} for t in tried],
+                             "chosen_pieces": best["pieces"] if best else None})
+    if best is None:
+        return rows, attempts_summary
+    rows.append({**common_fields, "kind": "replace",
+                 "rule": "table_resplit", "element_id": block["element_id"], "label": "table",
+                 "content": best["content"], "content_sha256": digest(best["content"].encode("utf-8")),
+                 "content_origin": "table_resplit_rerecognized",
+                 "original_content_sha256": digest(block["content"].encode("utf-8")),
+                 "evidence": {"pieces": best["pieces"], "cuts_pixels": best["cuts"],
+                              "structure_tokens": best["structure_tokens"], "grid": best["grid"],
+                              "text_layer_rows": layer_rows}})
+    return rows, attempts_summary
+
+
+def finish(output: Path, input_run: Path, rows: list, attempts_summary: list, started: float) -> dict:
+    """blocks.jsonl·summary.json을 쓰고 요약을 돌려준다."""
+    with (output / BLOCKS_FILE).open("x", encoding="utf-8") as stream:
+        for row in rows:
+            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
+    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "input_run": str(input_run),
+               "output_dir": str(output), "targets": len(attempts_summary),
+               "accepted": sum(row["kind"] == "replace" for row in rows), "added_tables": sum(row["kind"] == "add" for row in rows),
+               "tables": attempts_summary, "blocks_jsonl_sha256": file_hash(output / BLOCKS_FILE),
+               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": perf_counter() - started}
+    write_json(output / SUMMARY_FILE, summary)
+    return summary
+
+
+def split_structures(pipeline, record: dict, block: dict, crop: np.ndarray, gray: np.ndarray, config: dict,
+                     common_fields: dict) -> tuple[list[dict], dict]:
+    """표 분할 B-2(흰 여백)를 시도하고 (채택 행 목록, 요약 항목)을 돌려준다. 채택하지 않으면 행 목록이 비어 있다."""
+    pieces = structure_pieces(gray, config)
+    item = {"method": WHITE_BANDS, "pieces": [[int(v) for v in piece] for piece in pieces], "accepted": False}
+    if len(pieces) < 2:
+        item["skipped"] = "no_white_band"
+        return [], item
+    began = perf_counter()
+    htmls = [recognize_piece(pipeline, crop[a:d, x:c].copy(), config["table_options"]) for x, a, c, d in pieces]
+    words = []
+    if text_layer.has_text_layer(record):
+        words = [t for w in text_layer.text_words(record, LIMITS["span_join_max_gap_em"]) if text_layer.center_inside(w["bbox"], block["bbox_pdf_points"])
+                 for t in text_layer.word_tokens(w["text"])]
+    original = {"unfilled_slots": unfilled(block["content"]), "word_recall": word_recall(block["content"], words)}
+    split = {"unfilled_slots": [unfilled(h) for h in htmls], "word_recall": word_recall(" ".join(htmls), words)}
+    item.update(original=original, split=split, seconds=perf_counter() - began)
+    if (original["unfilled_slots"] is None or None in split["unfilled_slots"] or not all(htmls)
+            or sum(split["unfilled_slots"]) >= original["unfilled_slots"]
+            or split["word_recall"] < original["word_recall"]):
+        return [], item
+    item["accepted"] = True
+    evidence = {"mode": STRUCTURES, "method": WHITE_BANDS, "pieces": len(pieces), "original": original, "split": split}
+    return piece_rows(record, block, pieces, htmls, evidence, common_fields), item
+
+
+def piece_rows(record: dict, block: dict, pieces: list[list[int]], htmls: list[str], evidence: dict,
+               common_fields: dict) -> list[dict]:
+    """채택한 표 분할의 출력 행이다. 첫 조각은 원래 블록 내용을 바꾸고, 나머지 조각은 바로 뒤 파생 표 블록(add)이다.
+
+    pieces는 표 상자를 자른 이미지 픽셀 좌표 [x0, y0, x1, y1]이다.
+    """
+    matrix = record["render"]["pixel_to_pdf_matrix"]
+    left, top = block["bbox_image_pixels"][0], block["bbox_image_pixels"][1]
+    boxes = [[left + x, top + a, left + c, top + d] for x, a, c, d in pieces]
+    rows = [{**common_fields, "kind": "replace", "rule": "table_resplit", "element_id": block["element_id"],
+             "label": "table", "content": htmls[0], "content_sha256": digest(htmls[0].encode("utf-8")),
+             "content_origin": "table_resplit_structure_piece",
+             "original_content_sha256": digest(block["content"].encode("utf-8")),
+             # 원래 블록 상자 중 이 내용이 다루는 부분이다. 보강의 텍스트층 대조는 이 영역의 단어만 본다.
+             "content_bbox_pdf_points": to_pdf(boxes[0], matrix), "evidence": evidence}]
+    previous = block["element_id"]
+    for index, (html, box) in enumerate(zip(htmls[1:], boxes[1:]), start=1):
+        # 한 페이지에서 표 둘 이상을 나눠도 겹치지 않게 원래 블록의 원시 순번(source_list_index)을 넣는다.
+        derived = f"{record['page_id']}:pp_structure_v3:derived:table_resplit:{block['source_list_index']}.{index - 1}"
+        rows.append({**common_fields, "kind": "add", "rule": "table_resplit", "after_element_id": previous,
+                     "block": {"element_id": derived, "label": "table", "content": html, "bbox_image_pixels": box,
+                               "bbox_pdf_points": to_pdf(box, matrix), "content_origin": "table_resplit_structure_piece",
+                               "table_element_id": block["element_id"]},
+                     "evidence": evidence})
+        previous = derived
+    return rows
+
+
+def to_crop_pixels(box_pdf: list, block: dict, matrix: list, shape: tuple) -> list[int]:
+    """PDF point 사각형을 표 상자를 자른 이미지의 픽셀 좌표로 바꾼다. 페이지 행렬(pixel_to_pdf)의 역변환을 쓰고 이미지 안으로 자른다."""
+    a, b, c, d, e, f = matrix
+    det = a * d - b * c
+    points = []
+    for x, y in ((box_pdf[0], box_pdf[1]), (box_pdf[2], box_pdf[1]), (box_pdf[2], box_pdf[3]), (box_pdf[0], box_pdf[3])):
+        # x = a*u + c*v + e, y = b*u + d*v + f를 (u, v)에 대해 푼 값이다.
+        u = (d * (x - e) - c * (y - f)) / det
+        v = (a * (y - f) - b * (x - e)) / det
+        points.append((u - block["bbox_image_pixels"][0], v - block["bbox_image_pixels"][1]))
+    height, width = shape[:2]
+    return [max(0, int(round(min(p[0] for p in points)))), max(0, int(round(min(p[1] for p in points)))),
+            min(width, int(round(max(p[0] for p in points)))), min(height, int(round(max(p[1] for p in points))))]
+
+
+def cut_regions(boxes: list[list[float]], words: list[dict], region: list, min_gap: float) -> list[list[float]]:
+    """상자(벡터 그래픽 덩어리 또는 텍스트층 단어)에 XY-cut을 적용한 조각 영역(PDF point)이다.
+
+    자를 위치를 가로지르는 텍스트층 단어(그 조각 영역 안에 중심이 있는 단어)가 있으면 그 위치는 자르지 않는다.
+    단어 상자로 자를 때는 단어끼리 가로지르지 않으므로 이 검사가 영향을 주지 않는다.
+    """
+    def allowed(axis, position, area):
+        return not any(w["bbox"][axis] < position < w["bbox"][axis + 2] for w in words
+                       if text_layer.center_inside(w["bbox"], area))
+
+    return [piece for piece, _ in text_layer.xycut_regions([{"box": b} for b in boxes], region, min_gap, allowed)]
+
+
+def split_by_vector_graphics(pipeline, sources: vector_graphics.SourceCache, record: dict, block: dict, crop: np.ndarray,
+                             config: dict, common_fields: dict) -> tuple[list[dict], dict]:
+    """표 분할 B-1(벡터 그래픽, 없으면 텍스트층 간격)을 시도하고 (채택 행 목록, 요약 항목)을 돌려준다.
+
+    조각 하나라도 가로·세로가 min_piece_pixels보다 작으면(표 테두리에서 떨어진 선 하나가 따로 덩어리가 된 경우)
+    그 조각을 표로 인식하지 않도록 나누지 않는다. 흰 여백 분할과 같은 하한이다.
+    원본 사본을 쓸 수 없으면(없음·해시 다름) 사유를 남기고 나누지 않는다.
+    """
+    settings = config["structures"]
+    region = block["bbox_pdf_points"]
+    item = {"method": VECTOR_GRAPHICS, "accepted": False}
+    if not text_layer.has_text_layer(record):
+        item["skipped"] = "no_text_layer"
+        return [], item
+    words = [w for w in text_layer.text_words(record, LIMITS["span_join_max_gap_em"])
+             if text_layer.center_inside(w["bbox"], region)]
+    page, reason = sources.page(record)
+    if page is None:
+        item["skipped"] = f"source_pdf_unavailable: {reason}"
+        return [], item
+    paths = vector_graphics.drawing_boxes(page, region)
+    if paths:
+        groups = vector_graphics.clusters(paths, settings["link_gap_points"])
+        regions = cut_regions(groups, words, region, settings["link_gap_points"])
+        item.update(evidence="vector_graphics", paths=len(paths), clusters=[[round(v, 1) for v in g] for g in groups])
+    elif words:
+        gap = settings["text_min_gap_ratio"] * statistics.median(w["bbox"][3] - w["bbox"][1] for w in words)
+        regions = cut_regions([w["bbox"] for w in words], words, region, gap)
+        item.update(evidence="text_layer", min_gap_points=round(gap, 2))
+    else:
+        item["skipped"] = "no_vector_graphics_or_words"
+        return [], item
+    item["regions_pdf_points"] = [[round(v, 1) for v in r] for r in regions]
+    if len(regions) < 2:
+        item["skipped"] = "no_gap"
+        return [], item
+    matrix = record["render"]["pixel_to_pdf_matrix"]
+    pieces = [to_crop_pixels(r, block, matrix, crop.shape) for r in regions]
+    if any(min(c - x, d - a) < settings["min_piece_pixels"] for x, a, c, d in pieces):
+        item["skipped"] = "thin_piece"
+        item["pieces"] = pieces
+        return [], item
+    began = perf_counter()
+    htmls = [recognize_piece(pipeline, crop[a:d, x:c].copy(), config["table_options"]) for x, a, c, d in pieces]
+    grids = []
+    for html in htmls:
+        try:
+            grids.append(TableGrid().measure(html))
+        except ValueError:
+            grids.append(None)
+    layer = table_text_layer.layer_numbers(words)
+    missing = layer - table_text_layer.output_numbers(" ".join(htmls))
+    # 원래 모델 표도 텍스트층 숫자를 놓칠 수 있다(Toyota p32 원래 표는 64개 중 18개). 처음 조건 "누락 0"은 텍스트층으로 다시 만든
+    # 표 후보(숫자를 모두 담음)의 조건을 가져온 것이라, 모델이 다시 인식한 조각에는 원래 표도 넘지 못하는 기준이었다.
+    # 2026-11-22 27쪽 실행 뒤 "누락 수가 원래 표보다 많지 않음"으로 바꿨다. 조각이 놓친 숫자는 table_unplaced_ocr가 보존한다.
+    original_missing = layer - table_text_layer.output_numbers(block["content"])
+    original = unfilled(block["content"])
+    split = {"unfilled_slots": [g["unfilled_slots"] if g else None for g in grids],
+             "columns": [g["columns"] if g else None for g in grids], "missing_numbers": sorted(missing.elements())}
+    item.update(pieces=pieces, original={"unfilled_slots": original, "missing_numbers": sorted(original_missing.elements())},
+                split=split, seconds=perf_counter() - began)
+    narrow = item["evidence"] == "text_layer" and any(g and g["columns"] < settings["text_min_piece_columns"] for g in grids)
+    if (original is None or None in grids or not all(htmls) or narrow
+            or sum(missing.values()) > sum(original_missing.values())
+            or sum(split["unfilled_slots"]) > original):
+        return [], item
+    item["accepted"] = True
+    evidence = {"mode": STRUCTURES, "method": VECTOR_GRAPHICS, "evidence": item["evidence"], "pieces": len(pieces),
+                "regions_pdf_points": item["regions_pdf_points"], "original": item["original"], "split": split}
+    return piece_rows(record, block, pieces, htmls, evidence, common_fields), item
+
+
+def main(argv: list[str] | None = None) -> int:
+    cli = argparse.ArgumentParser(description="구조가 깨진 Structure 표의 흰 여백 기준 분할 재인식")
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
+                              "targets": [{"element_id": b["element_id"], "mode": mode}
+                                          for _, _, b, mode in find_targets(input_run)]}, ensure_ascii=False))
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

### parsing/table_text_layer.py

added / unavailable

수집이 보류되거나 실패한 소스
### parsing/text_layer.py

added / unavailable

수집이 보류되거나 실패한 소스
### parsing/validate_run.py

changed / verified

```diff
--- before/parsing/validate_run.py
+++ after/parsing/validate_run.py
@@ -26,7 +26,7 @@
 # 내부 공통 모듈은 엄격한 JSON 읽기·해시, 검사 모듈은 페이지별 측정값·검토 항목을 맡는다.
 from common import files as common_files
 from common.files import file_hash, read_json
-from .quality_checks import LIMITS, RULE_VERSION, inspect_page, review_status
+from .quality_checks import LIMITS, LIMITS_RECORD, RULE_VERSION, inspect_page, review_status
 # pdf_source는 선정 목록의 필드·번호 기준 검증을, result_store는 실행 폴더의 ID·파일 이름 규칙을 맡는다.
 from . import pdf_source, result_store
 from .pdf_source import load_selection
@@ -217,6 +217,7 @@
     return {
         "schema_version": "project.parsing_quality.v1",
         "rule_version": RULE_VERSION, "limits": dict(LIMITS),
+        "limits_config": {"path": LIMITS_RECORD["path"], "sha256": LIMITS_RECORD["sha256"]},
         "input_run": str(root), "selection": str(selection_path),
         "selection_sha256": file_hash(selection_path),
         "pdf_directory": str(pdf_dir) if pdf_dir is not None else None,

```

### parsing/vector_graphics.py

added / verified

```diff
--- before/parsing/vector_graphics.py
+++ after/parsing/vector_graphics.py
@@ -0,0 +1,131 @@
+"""파싱 실행에 복사해 둔 원본 PDF에서 벡터 그래픽(선·사각형 그리기 명령)과 선 기준 표를 읽는 모듈이다.
+
+전체 위치: 파싱(outputs/parsing_*) → 표 재분할(table_resplit.py)·보강(enrich.py)이 표 상자 안 벡터 그래픽을 읽을 때 부른다.
+입력: 파싱 실행 폴더의 documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본)와 페이지 JSON의 source_sha256, 영역(PDF point).
+출력: 경로(path) 범위 목록, 그 범위를 이은 덩어리 범위 목록, 선 기준 표 추출(lattice)의 칸 글자 행 목록.
+
+왜 필요한가(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 3.3·3.4절)
+- 모델에는 렌더링한 PNG만 들어가 그리기 명령이 남지 않는다. 파싱 단계는 텍스트층과 이미지 위치만 저장하고 벡터 그래픽은
+  저장하지 않는다. 그래서 후처리 단계가 원본 PDF를 다시 연다. 다시 파싱하지 않아도 되는 대신, 연 PDF가 파싱한 PDF와 같은지
+  sha256으로 확인한다.
+- 한 표나 한 그림의 칸 배경·구분선은 서로 닿아 한 덩어리가 되고, 따로 놓인 표끼리는 사이에 빈 간격이 남아 다른 덩어리가 된다
+  (Toyota p32 표 상자 안 경로 315개가 세 덩어리로 갈렸다).
+
+한계
+- 스캔 페이지(그림 한 장)에는 그리기 명령이 없다. 픽셀에서 선을 찾는 방법(계획 3.4절)은 구현하지 않았다.
+- 덩어리는 경로 범위(사각형)를 합친 범위로 잇는다. 대각선 하나가 넓은 범위를 차지하면 실제로 떨어진 그림도 한 덩어리가 된다.
+"""
+
+# 표준 라이브러리: Path는 원본 사본 경로다.
+from pathlib import Path
+
+# 외부 라이브러리: PyMuPDF(pymupdf)는 원본 PDF를 열어 그리기 명령(get_drawings)과 선 기준 표 추출(find_tables)을 제공한다.
+# 파싱 단계가 텍스트층·렌더링에 쓰는 같은 라이브러리라 좌표계(회전 전 PDF point, 왼쪽 위 원점)가 같다.
+import pymupdf
+
+# 내부 모듈: common.files는 원본 사본의 sha256, result_store는 실행 폴더 안 원본 사본 경로 규칙이다.
+from common.files import file_hash
+from .result_store import SOURCE_PDF_FILE, document_path
+
+
+def open_source(input_run: Path, record: dict) -> pymupdf.Document:
+    """파싱 실행에 복사한 원본 PDF를 연다. 페이지 JSON의 source_sha256과 다르면 다른 PDF라 멈춘다. 닫기는 호출부가 한다."""
+    path = Path(input_run) / document_path(record["document_id"], SOURCE_PDF_FILE)
+    if file_hash(path) != record["source_sha256"]:
+        raise ValueError(f"원본 사본의 sha256이 페이지 JSON과 다릅니다: {path}")
+    return pymupdf.open(path)
+
+
+class SourceCache:
+    """문서마다 원본 사본을 한 번만 확인·열어 두는 묶음이다. with 문을 벗어나면 모두 닫는다.
+
+    원본 사본이 없거나(재개 중 사본을 못 만든 실행, 사본 저장 전의 옛 실행) 해시가 다르면 예외를 내지 않고 None과 사유를 돌려준다.
+    벡터 그래픽은 표 후보·표 분할의 보조 근거라, 없을 때는 그 근거만 빼고 나머지 처리는 계속한다. 사유는 호출부가 기록에 남긴다.
+    """
+
+    def __init__(self, input_run: Path):
+        self.input_run = Path(input_run)
+        self.documents: dict[str, tuple] = {}
+
+    def page(self, record: dict) -> tuple[pymupdf.Page | None, str | None]:
+        """페이지 기록의 원본 사본 페이지와 실패 사유(성공이면 None)다."""
+        key = record["document_id"]
+        if key not in self.documents:
+            try:
+                self.documents[key] = (open_source(self.input_run, record), None)
+            except (OSError, ValueError, RuntimeError) as exc:
+                self.documents[key] = (None, f"{type(exc).__name__}: {exc}")
+        document, reason = self.documents[key]
+        return (document[record["page_index"]], None) if document is not None else (None, reason)
+
+    def failures(self) -> dict[str, str]:
+        return {key: reason for key, (_, reason) in self.documents.items() if reason}
+
+    def __enter__(self):
+        return self
+
+    def __exit__(self, *exc):
+        for document, _ in self.documents.values():
+            if document is not None:
+                document.close()
+
+
+def drawing_boxes(page: pymupdf.Page, region: list) -> list[list[float]]:
+    """영역과 겹치는 그리기 경로의 범위다(PDF point). 선은 높이나 너비가 0인 범위라 선 굵기의 절반만큼 넓힌다.
+
+    영역 경계에 걸친 경로도 넣는다(Toyota p32의 칠한 경로 2개). 넓힌 뒤 영역 밖으로 나간 부분은 자르지 않는다.
+    굵기 0인 선(hairline)은 넓혀도 높이나 너비가 0이라, 넓이가 0이면 거짓이 되는 pymupdf.Rect.intersects 대신 좌표로 겹침을 본다.
+    """
+    boxes = []
+    for path in page.get_drawings():
+        rect = path["rect"]
+        # width: 선 굵기(point). 칠하기만 한 경로는 None이다.
+        half = (path.get("width") or 0) / 2
+        grown = [rect.x0 - half, rect.y0 - half, rect.x1 + half, rect.y1 + half]
+        if grown[0] <= region[2] and region[0] <= grown[2] and grown[1] <= region[3] and region[1] <= grown[3]:
+            boxes.append(grown)
+    return boxes
+
+
+def clusters(boxes: list[list[float]], link_gap: float) -> list[list[float]]:
+    """서로 link_gap 이내로 닿거나 겹치는 범위끼리 합친 덩어리 범위다. 합친 범위가 새로 닿으면 다시 합친다.
+
+    반환은 위 → 아래, 왼쪽 → 오른쪽 순서다. 한 번 훑을 때마다 닿는 쌍을 서로소 집합(union-find)으로 묶고, 묶음 수가
+    더 줄지 않을 때까지 되풀이한다. 표 상자 하나의 경로 수(수백~수천)는 쌍 비교로 충분해 공간 색인을 쓰지 않는다.
+    """
+    def near(a, b):
+        return (a[0] - link_gap <= b[2] and b[0] - link_gap <= a[2]
+                and a[1] - link_gap <= b[3] and b[1] - link_gap <= a[3])
+
+    groups = [list(box) for box in boxes]
+    while True:
+        parent = list(range(len(groups)))
+
+        def root(i):
+            while parent[i] != i:
+                parent[i] = parent[parent[i]]
+                i = parent[i]
+            return i
+
+        for i in range(len(groups)):
+            for j in range(i + 1, len(groups)):
+                if near(groups[i], groups[j]):
+                    parent[root(j)] = root(i)
+        merged: dict[int, list[float]] = {}
+        for i, box in enumerate(groups):
+            r = root(i)
+            m = merged.get(r)
+            merged[r] = list(box) if m is None else [min(m[0], box[0]), min(m[1], box[1]),
+                                                     max(m[2], box[2]), max(m[3], box[3])]
+        if len(merged) == len(groups):
+            return sorted(groups, key=lambda g: (g[1], g[0]))
+        groups = list(merged.values())
+
+
+def line_tables(page: pymupdf.Page, region: list) -> list[list[list]]:
+    """영역 안을 선 기준 표 추출(PyMuPDF find_tables, strategy="lines", Camelot lattice와 같은 원리)로 읽은 표들이다.
+
+    반환: 표마다 칸 글자 행 목록. 병합으로 덮인 자리는 None이다. 칸 테두리 선이 없는 열은 빠진다(계획 2.3절).
+    """
+    found = page.find_tables(clip=pymupdf.Rect(region), strategy="lines")
+    return [table.extract() for table in found.tables]

```


## 품질

상태: unmeasured

원문 확인한 정답 파일이 전달되지 않음

## 비용·모델·입력 근거

상세 관측값·모델 파일 목록·출력 차이·매칭 근거는 같은 폴더의 comparison.json에 보존한다.
RSS 최대값은 관측 최대값이며 블록 위치 점수는 문장 위치의 정밀 검증과 구분한다.
