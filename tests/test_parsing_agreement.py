"""인식기 일치 판정(ocr_agreement·보강 규칙), 그림 페이지 렌더링 채점(render_check), 캡션 근거 검사의 경계 조건 테스트다.

입력은 모두 테스트 안에서 만든다(작은 PDF, 가짜 인식기 출력). 실제 실행 결과 파일·모델을 읽지 않는다.
"""

# 표준 라이브러리: io는 JPEG bytes, json은 인식기 기록 행, tempfile·Path는 임시 실행 폴더, unittest는 테스트 실행기다.
import io
import json
from pathlib import Path
import tempfile
import unittest

# 외부 라이브러리: PIL은 JPEG 양자화 표 확인, pymupdf는 시험용 PDF 페이지를 만든다.
from PIL import Image
import pymupdf

# 내부 모듈: 시험 대상 모듈들과, 시험용 실행 폴더의 페이지 번호 기준(result_store)이다.
from parsing import caption, enrich, ocr_agreement, render_check, result_store

SETTINGS = {"min_similarity": 0.5, "min_support": 1}
IDENTITY = [1, 0, 0, 1, 0, 0]


def agreement_row(index, text, similarities, words=()):
    return {"index": index, "text": text, "score": 0.3, "box": [0, 0, 10, 10], "box_pdf": [0, 0, 10, 10], "region": 0,
            "text_layer_words": list(words), "readers": {k: {"similarity": v, "matched": ""} for k, v in similarities.items()}}


class SimilarityTests(unittest.TestCase):
    def test_similarity_ignores_case_width_and_spaces(self):
        self.assertEqual(ocr_agreement.similarity("Ｑuick  Menu", "quickmenu"), 1.0)
        self.assertEqual(ocr_agreement.similarity("", ""), 1.0)
        self.assertEqual(ocr_agreement.similarity("圆", ""), 0.0)

    def test_best_substring_finds_a_line_inside_a_longer_reading(self):
        score, window = ocr_agreement.best_substring("Swap", "PIP Swap Zoom")
        self.assertEqual((score, window), (1.0, "swap"))
        # 아이콘 글자는 다른 인식기 출력 어디에도 없으면 낮게 나온다.
        self.assertLess(ocr_agreement.best_substring("圆", "PIP Swap Zoom")[0], 0.5)

    def test_crop_pixels_map_back_to_page_points(self):
        # 영역 [100, 200, ...]을 144 DPI로 렌더링한 이미지의 (144, 288) 픽셀은 영역 왼쪽 위에서 (72, 144) point 떨어진 곳이다.
        self.assertEqual(ocr_agreement.crop_to_pdf([144, 288, 288, 432], [100, 200, 400, 500], 144), [172, 344, 244, 416])


class PageTargetTests(unittest.TestCase):
    def test_lines_join_only_the_first_matching_region_and_labels_are_filtered(self):
        raw = {"overall_ocr_res": {"rec_texts": ["A", "", "B", "C"], "rec_boxes": [[0, 0, 10, 10]] * 2 + [[50, 50, 60, 60],
                                                                                                       [200, 200, 210, 210]],
                                   "rec_scores": [0.9, 0.9, 0.2, 0.9]},
               "layout_det_res": {"boxes": [{"label": "image", "score": 0.9, "coordinate": [0, 0, 100, 100]},
                                            {"label": "chart", "score": 0.9, "coordinate": [0, 0, 100, 100]},
                                            {"label": "text", "score": 0.9, "coordinate": [190, 190, 220, 220]}]}}
        record = {"parsing": {"source": enrich.STRUCTURE_SOURCE, "raw": {"res": raw}},
                  "render": {"pixel_to_pdf_matrix": IDENTITY}}
        regions = ocr_agreement.page_targets(record, {"region_labels": ["image", "chart"], "min_layout_score": 0.5})
        self.assertEqual(len(regions), 1)
        # 빈 줄(index 1)은 빠지고 원래 위치 번호(index)는 그대로다.
        self.assertEqual([l["index"] for l in regions[0]["lines"]], [0, 2])

    def test_boxed_reader_compares_only_overlapping_lines(self):
        region = {"box_pdf": [0, 0, 100, 100], "lines": [
            {"index": 0, "text": "Swap", "score": 0.9, "box": [0, 0, 20, 10], "box_pdf": [0, 0, 20, 10]},
            {"index": 1, "text": "圆", "score": 0.2, "box": [50, 50, 60, 60], "box_pdf": [50, 50, 60, 60]}]}
        outputs = {"text_ocr": {"lines": [{"text": "Swap", "box": [0, 0, 40, 20]}, {"text": "Zoom", "box": [160, 160, 180, 180]}]},
                   "vlm": {"text": "Swap Zoom"}}
        rows = ocr_agreement.compare(region, outputs, 144, 0.6)
        self.assertEqual(rows[0]["readers"]["text_ocr"]["similarity"], 1.0)
        self.assertEqual(rows[1]["readers"]["text_ocr"]["matched"], "")
        self.assertEqual(enrich.agreement_support(rows[1], 0.5), 0)

    def test_each_reader_reads_every_region_once_and_a_stopped_run_resumes_only_unread_regions(self):
        # 메모리 부족 대응으로 인식기마다 한 번에 모든 영역을 읽힌다. 영역 둘이 있는 페이지에서
        # 인식기별 호출이 한 번씩이고, 합친 출력이 영역을 바꿔 붙지 않는지 본다. 자식 프로세스 대신 가짜 run_reader를 쓴다.
        raw = {"overall_ocr_res": {"rec_texts": ["Swap", "Zoom"], "rec_boxes": [[10, 10, 40, 20], [110, 110, 140, 120]],
                                   "rec_scores": [0.9, 0.9]},
               "layout_det_res": {"boxes": [{"label": "image", "score": 0.9, "coordinate": [0, 0, 100, 100]},
                                            {"label": "image", "score": 0.9, "coordinate": [100, 100, 200, 200]}]}}
        config = {"region_labels": ["image"], "min_layout_score": 0.5, "dpi": 72, "max_dpi": 72,
                  "raster_min_coverage": 0.5, "line_overlap_ratio": 0.6, "readers": ["text_ocr", "vlm"]}
        calls = []

        def fake_reader(name, settings, targets, path):
            calls.append((name, [t["key"] for t in targets]))
            with Path(path).open("a", encoding="utf-8") as out:
                for t in targets:
                    word = ["Swap", "Zoom"][t["key"]]
                    output = ({"lines": [{"text": word, "box": [10, 10, 40, 20], "score": 0.9}]} if name == "text_ocr"
                              else {"text": word})
                    out.write(json.dumps({"key": t["key"], "size": [100, 100], "output": {**output, "seconds": 1.0}}) + "\n")

        with tempfile.TemporaryDirectory() as folder:
            run, outputs = Path(folder) / "run", Path(folder) / "outputs"
            doc_id = ocr_agreement.document_id("doc")
            pages = run / ocr_agreement.document_path(doc_id)
            pages.mkdir(parents=True)
            with pymupdf.open() as document:
                document.new_page(width=200, height=200)
                document.save(pages / "source.pdf")
            (run / "run.json").write_text(json.dumps({"parser": "structure"}))
            (run / "selection.json").write_text(json.dumps({"page_numbering": result_store.PAGE_NUMBERING,
                                                            "documents": [{"document_name": "doc", "page_numbers": [1]}]}))
            from common.files import file_hash
            record = {"document_id": doc_id, "page_index": 0, "source_sha256": file_hash(pages / "source.pdf"),
                      "parsing": {"source": enrich.STRUCTURE_SOURCE, "raw": {"res": raw}},
                      "render": {"pixel_to_pdf_matrix": IDENTITY}}
            (pages / f"{ocr_agreement.page_stem(1)}.json").write_text(json.dumps(record))
            context = {"path": "config.json", "sha256": "", "paths": {"output_root": outputs}}
            summary = ocr_agreement.agreement_run(run, config, context, run_reader=fake_reader)
            self.assertEqual(calls, [("text_ocr", [0, 1]), ("vlm", [0, 1])])
            self.assertEqual((summary["regions"], summary["reader_seconds"]), (2, {"text_ocr": 2.0, "vlm": 2.0}))
            lines = [json.loads(l) for l in (Path(summary["output_dir"]) / "lines.jsonl").read_text().splitlines()]
            # 두 영역 모두 자기 영역의 출력과 비교돼 유사도 1이다. 영역이 바뀌어 붙으면 Swap과 Zoom이 엇갈려 1보다 작아진다.
            self.assertEqual([[r["similarity"] for r in l["readers"].values()] for l in lines], [[1.0, 1.0], [1.0, 1.0]])

            # 이어 읽기: vlm이 첫 영역만 쓰고 강제 종료된 것처럼 멈춘 뒤, --resume으로 남은 영역만 다시 넘기는지 본다.
            def killed_reader(name, settings, targets, path):
                if name == "text_ocr":
                    return fake_reader(name, settings, targets, path)
                fake_reader(name, settings, targets[:1], path)
                raise ValueError("인식기 vlm 프로세스가 종료 코드 -9로 끝났습니다.")
            calls.clear()
            with self.assertRaisesRegex(ValueError, "-9"):
                ocr_agreement.agreement_run(run, config, context, run_reader=killed_reader)
            stopped = sorted(p for p in outputs.iterdir() if p.name != Path(summary["output_dir"]).name)[0]
            calls.clear()
            other = {**config, "line_overlap_ratio": 0.5}
            with self.assertRaisesRegex(ValueError, r"\(config\)"):
                ocr_agreement.agreement_run(run, other, context, run_reader=fake_reader, resume=stopped)
            resumed = ocr_agreement.agreement_run(run, config, context, run_reader=fake_reader, resume=stopped)
            self.assertEqual(calls, [("vlm", [1])])
            self.assertEqual((resumed["output_dir"], resumed["regions"]), (str(stopped), 2))
            self.assertEqual(len((stopped / "resumes.jsonl").read_text().splitlines()), 1)
            # 다 끝난 폴더는 다시 이어 읽지 않는다.
            with self.assertRaisesRegex(ValueError, "이미 마무리"):
                ocr_agreement.agreement_run(run, config, context, run_reader=fake_reader, resume=stopped)


class AgreementRuleTests(unittest.TestCase):
    def test_unsupported_line_is_dropped_unless_text_layer_backs_it(self):
        lines = [{"index": 0, "text": "Swap", "box": [0, 0, 10, 10], "score": 0.9},
                 {"index": 1, "text": "圆", "box": [20, 0, 30, 10], "score": 0.2},
                 {"index": 2, "text": "股", "box": [40, 0, 50, 10], "score": 0.4},
                 {"index": 3, "text": "new", "box": [60, 0, 70, 10], "score": 0.4}]
        agreement = {0: agreement_row(0, "Swap", {"text_ocr": 1.0, "vlm": 1.0}),
                     1: agreement_row(1, "圆", {"text_ocr": 0.0, "vlm": 0.0}),
                     2: agreement_row(2, "股", {"text_ocr": 0.0, "vlm": 0.0})}
        words = [{"text": "股", "bbox": [41, 1, 49, 9]}]
        kept, dropped = enrich.agreement_tokens(lines, agreement, words, IDENTITY, SETTINGS)
        # 圆만 뺀다. 股는 그 자리에 텍스트층 글자가 있고, new는 기록이 없어 판정하지 않는다.
        self.assertEqual([l["text"] for l in kept], ["Swap", "股", "new"])
        self.assertEqual(dropped[0]["text"], "圆")
        self.assertEqual(dropped[0]["similarity"], {"text_ocr": 0.0, "vlm": 0.0})

    def test_check_counts_text_layer_lines_the_rule_would_drop_without_the_text_layer(self):
        record = {"render": {"pixel_to_pdf_matrix": IDENTITY}}
        agreement = {0: agreement_row(0, "Revenue", {"text_ocr": 1.0}, words=["Revenue"]),
                     1: agreement_row(1, "股", {"text_ocr": 0.0}, words=["股"]),
                     2: agreement_row(2, "圆", {"text_ocr": 0.0})}
        counts = enrich.agreement_check([(record, agreement)], {"Latin"}, SETTINGS)
        self.assertEqual(counts["judged_lines"], 3)
        self.assertEqual(counts["text_layer_lines"], 2)
        self.assertEqual(counts["text_layer_unsupported"], 1)

    def test_both_icon_rules_together_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            config = {"schema_version": enrich.CONFIG_SCHEMA, "input_run": folder, "base_runs": [], "output_root": folder,
                      "rules": ["region_ocr", "ocr_agreement"],
                      "regroup": {"line_overlap_ratio": 0.6, "same_line_gap_ratio": 1.5, "paragraph_gap_ratio": 0.8,
                                  "xycut_gap_ratio": 1.0},
                      "dropped_layout": {"labels": ["image"], "min_score": 0.5, "match_iou": 0.5},
                      "uncovered_text_layer": {"min_lines": 1}, "table_text_layer": {"cell_image_min_coverage": 0.5},
                      "ocr_agreement": {"run": folder, **SETTINGS}}
            path = Path(folder) / "enrichment.json"
            path.write_text(json.dumps(config))
            enrich.load_config(path)  # 하나만 켜면 받는다.
            path.write_text(json.dumps({**config, "rules": ["region_ocr", "icon_ocr_tokens", "ocr_agreement"]}))
            with self.assertRaisesRegex(ValueError, "함께 켤 수 없습니다"):
                enrich.load_config(path)

    def test_cut_or_stopped_reader_only_supports_and_otherwise_leaves_lines_unjudged(self):
        lines = [{"index": 0, "text": "圆", "score": 0.2, "box": [0, 0, 10, 10], "box_pdf": [0, 0, 10, 10]},
                 {"index": 1, "text": "Audit", "score": 0.4, "box": [0, 20, 10, 30], "box_pdf": [0, 20, 10, 30]}]
        region = {"box_pdf": [0, 0, 100, 100], "lines": lines}
        for flag in ("reached_max_new_tokens", "stopped_by_repetition"):
            rows = ocr_agreement.compare(region, {"vlm": {"text": "Audit\nAudit\nAud", flag: True}}, 72, 0.6)
            self.assertTrue(rows[0]["readers"]["vlm"]["partial"])
            kept, dropped = enrich.agreement_tokens([{k: l[k] for k in ("index", "text", "box", "score")} for l in lines],
                                                    {r["index"]: r for r in rows}, [], IDENTITY, SETTINGS)
            # 잘린 출력에서 못 찾은 圆은 판정하지 않고 남기고, 찾은 Audit은 지지로 센다.
            self.assertEqual([(l["text"], l.get("unjudged", False)) for l in kept], [("圆", True), ("Audit", False)])
            self.assertEqual(dropped, [])
        # 예전 실행 기록(잘린 출력의 유사도 None)도 판정하지 않은 줄로 읽는다.
        old = {0: agreement_row(0, "圆", {"vlm": None})}
        self.assertTrue(enrich.agreement_tokens(lines[:1], old, [], IDENTITY, SETTINGS)[0][0]["unjudged"])

    def test_repeating_tail_finds_repeated_line_groups_but_not_short_or_unfinished_runs(self):
        self.assertTrue(ocr_agreement.repeating_tail("Title\nAudit\nAudit\nAudit\nAudit\n", 3, 4))
        self.assertTrue(ocr_agreement.repeating_tail("A\nVOL+\nVOL-\nVOL+\nVOL-\nVOL+\nVOL-\nVOL+\nVOL-\n", 3, 4))
        # 세 번만 되풀이했거나, 네 번째 줄이 아직 끝나지 않았으면 멈추지 않는다.
        self.assertFalse(ocr_agreement.repeating_tail("Audit\nAudit\nAudit\n", 3, 4))
        self.assertFalse(ocr_agreement.repeating_tail("Audit\nAudit\nAudit\nAudit", 3, 4))
        # 묶음 길이가 max_period_lines보다 길면 보지 않는다.
        self.assertFalse(ocr_agreement.repeating_tail("a\nb\nc\nd\n" * 4, 3, 4))

    def test_neighbouring_line_that_barely_touches_is_not_joined(self):
        lines = [{"text": "Swap", "box_pdf": [0, 0, 40, 10]}, {"text": "Picture in Picture", "box_pdf": [0, 9.7, 80, 20]}]
        self.assertEqual(ocr_agreement.overlapping_text([0, 0, 30, 10], lines, 0.6), "Swap")

    def test_load_agreement_refuses_an_unfinished_run(self):
        with tempfile.TemporaryDirectory() as folder:
            run, agreement = Path(folder) / "run", Path(folder) / "agreement"
            run.mkdir()
            agreement.mkdir()
            (run / "run.json").write_text("{}")
            from common.files import file_hash
            (agreement / "run.json").write_text(json.dumps({"input_run_json_sha256": file_hash(run / "run.json")}))
            (agreement / "lines.jsonl").write_text("")
            with self.assertRaisesRegex(ValueError, "끝나지 않은"):
                enrich.load_agreement(run, agreement)


class RenderCheckTests(unittest.TestCase):
    def test_score_counts_repeated_words_up_to_the_smaller_count(self):
        result = render_check.score(["the", "the", "cat"], ["the", "cat", "cat", "dog"])
        self.assertEqual((result["matched"], result["recall"], result["precision"]), (2, 2 / 3, 2 / 4))
        pooled = render_check.pooled([result, render_check.score(["a"], [])])
        self.assertEqual((pooled["truth_words"], pooled["matched"]), (4, 2))

    def test_image_page_has_no_text_layer_and_reuses_the_jpeg_tables(self):
        with pymupdf.open() as document:
            page = document.new_page(width=200, height=100)
            page.insert_text((10, 50), "Hello image page", fontsize=12)
            source = Image.new("RGB", (64, 32), (200, 50, 50))
            buffer = io.BytesIO()
            source.save(buffer, format="JPEG", quality=30)
            original = Image.open(io.BytesIO(buffer.getvalue()))
            condition = {"source_image_dpi": 96.0,
                         "jpeg": {"qtables": {str(k): list(v) for k, v in original.quantization.items()},
                                  "subsampling": 2}}
            with render_check.image_page(page, condition) as made:
                self.assertEqual(made[0].get_text().strip(), "")
                info = made[0].get_image_info(xrefs=True)[0]
                # 페이지 200 point 폭을 96 DPI로 렌더링하면 약 267픽셀이다.
                self.assertEqual(info["width"], round(200 * 96 / 72))
                extracted = made.extract_image(info["xref"])
                tables = Image.open(io.BytesIO(extracted["image"])).quantization
                self.assertEqual({k: list(v) for k, v in tables.items()},
                                 {int(k): v for k, v in condition["jpeg"]["qtables"].items()})


class CaptionGroundingTests(unittest.TestCase):
    EVIDENCE = [{"text": "US Space Travel 1957 1975 Salyut", "box_pdf": [0, 0, 10, 10], "origin": "ocr"},
                {"text": "豊田綱領 Five Main Principles", "box_pdf": [0, 0, 10, 10], "origin": "text_layer"}]

    def test_parse_output_requires_the_exact_keys(self):
        good = 'Sure: {"figure_type": "chart", "visible_text": ["1957"], "description": "A timeline."}'
        self.assertEqual(caption.parse_output(good)["figure_type"], "chart")
        self.assertIsNone(caption.parse_output('{"figure_type": "chart", "description": "x"}'))
        self.assertIsNone(caption.parse_output('{"figure_type": "chart", "visible_text": [1], "description": "x"}'))
        self.assertIsNone(caption.parse_output('{"figure_type": "chart", "visible_text": ['))

    def test_sentences_with_terms_missing_from_the_page_are_removed(self):
        output = {"figure_type": "chart", "visible_text": ["Salyut", "Space Shuttle"],
                  "description": "A timeline from 1957 to 1975. It ends with the Space Shuttle in 1980. "
                                 "The frame reads 豊田鋼領. The scroll says 豊田綱領."}
        grounded = caption.ground(output, ["Salyut 1957 1975"], self.EVIDENCE, {"min_similarity": 0.8})
        self.assertEqual(grounded["visible_text"], ["Salyut"])
        self.assertEqual(grounded["description"], "A timeline from 1957 to 1975. The scroll says 豊田綱領.")
        self.assertEqual(len(grounded["removed_sentences"]), 2)
        # 사람 이름처럼 대문자 단어지만 문장 첫 단어는 확인하지 않는다(문장 첫 단어 The·A·It).
        self.assertNotIn("The", [m for r in grounded["removed_sentences"] for m in r["missing"]])

    def test_punctuation_does_not_hide_a_present_word(self):
        self.assertEqual(caption.check_terms('The labels "Salyut," and Travel.'), ["Salyut,", "Salyut", "Travel"])
        grounded = caption.ground({"figure_type": "chart", "visible_text": [],
                                   "description": 'The labels "Salyut," and Travel.'}, [], self.EVIDENCE,
                                  {"min_similarity": 0.8})
        self.assertEqual(grounded["removed_sentences"], [])

    def test_vector_figure_renders_at_max_dpi_and_raster_at_native(self):
        config = {"dpi": 144, "max_dpi": 300, "raster_min_coverage": 0.5}
        vector = {"images": {"items": []}}
        raster = {"images": {"items": [{"bbox": [0, 0, 72, 72], "width": 204, "height": 204}]}}
        self.assertEqual(caption.caption_dpi(vector, [0, 0, 72, 72], config), 300)
        self.assertEqual(caption.caption_dpi(raster, [0, 0, 72, 72], config), 204)

    def test_content_is_empty_when_nothing_survives(self):
        empty = {"figure_type": "photo", "visible_text": [], "description": ""}
        self.assertEqual(caption.caption_content(empty), "")


if __name__ == "__main__":
    unittest.main()
