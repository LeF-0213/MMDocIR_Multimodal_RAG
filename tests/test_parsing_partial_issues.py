"""부분 해결·한계 파싱 이슈 대응(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 2~6절)의 경계 조건을 검증한다.

- 표 칸 글자 교정(단어열 정렬)과 후보 표 채택 검사(2절, P-23)
- 벡터 그래픽 덩어리·XY-cut 조각 영역과 표 분할 채택 조건(3절, P-02)
- 아이콘으로 보이는 OCR 글자 거르기(4절, P-24)
- 스캔 페이지 렌더링 해상도와 낮은 점수 OCR 줄 신호(5절)
- 그림 설명 단계의 채택 판정과 청킹 연결(6절, P-09)
모델은 부르지 않는다. PDF가 필요한 검사는 PyMuPDF로 테스트 안에서 만든 PDF를 임시 폴더에 쓴다. 실제 실행 결과를 정답처럼 고정하지 않는다.
"""

# 표준 라이브러리: unittest는 테스트 실행, tempfile은 임시 실행 폴더, json은 JSONL 읽기, Path는 경로, mock은 표 인식 대역,
# copy는 양자화 전 모델의 float32 사본, weakref는 양자화 중 원래 층이 메모리에서 풀렸는지 세는 데 쓴다.
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import weakref

# 외부 라이브러리: numpy는 표 상자 이미지 대역(빈 배열), pymupdf(PyMuPDF)는 벡터 그래픽·글자가 든 작은 PDF를 만든다.
import numpy as np
import pymupdf

# 내부 모듈: 검증 대상(table_text_layer·enrich·vector_graphics·table_resplit·pdf_parser·caption·quality_checks·text_layer)과
# 그림 설명 행을 청크로 만드는 청킹 모듈(run.add_enrichment_row, structure.build_page_chunks)이다.
# common.files는 원본 사본 해시, result_store는 실행 폴더 경로 규칙, test_parsing_enrich의 도우미는 작은 페이지 기록을 만든다.
from chunking import run as chunking_run
from chunking.structure import build_page_chunks
from common.files import digest, write_json
from parsing import caption, enrich, table_resplit, table_text_layer, text_layer, vector_graphics
from parsing.pdf_parser import prepare_page, render_dpi, source_image_dpi
from parsing.quality_checks import LIMITS, inspect_page
from parsing.result_store import SOURCE_PDF_FILE, document_id, document_path, page_identifier, page_stem
from tests.test_parsing_enrich import MATRIX, block, record, span

MIN_MATCH = LIMITS["table_cell_fix_min_match_tokens"]
MIN_SIMILARITY = LIMITS["table_cell_fix_min_edge_similarity"]


def word(text, x0, y0, x1, y1):
    return {"text": text, "bbox": [x0, y0, x1, y1]}


def line_words(texts, x0, y, step=12, height=6):
    """한 줄의 단어 목록. 단어마다 폭 10pt, 간격 2pt다."""
    return [word(t, x0 + i * step, y, x0 + i * step + 10, y + height) for i, t in enumerate(texts)]


class CellTextFixTests(unittest.TestCase):
    def fixes(self, content, boxes, words):
        return table_text_layer.cell_text_fixes(content, boxes, words, LIMITS["table_row_y_tolerance"], MIN_MATCH,
                                                MIN_SIMILARITY)

    def test_misread_end_of_cell_is_replaced_with_text_layer_words(self):
        words = line_words(["Nikkei", "average:", "18,917", "yen"], 10, 10)
        fixes = self.fixes("<table><tr><td>Nikkei average: 81en</td></tr></table>", [[5, 5, 70, 20]], words)
        self.assertEqual(fixes[0]["text"], "Nikkei average: 18,917 yen")

    def test_too_few_matching_neighbours_keep_model_words(self):
        # 다른 구간 옆에 일치 단어가 하나뿐이면(for) 바꾸지 않는다.
        words = line_words(["for", "Toyota's", "growth"], 10, 10)
        self.assertEqual(self.fixes("<table><tr><td>for Tovota's growth</td></tr></table>", [[5, 5, 60, 20]], words), {})

    def test_model_only_words_are_kept(self):
        words = line_words(["the", "share", "price", "of", "Toyota"], 10, 10)
        fixes = self.fixes("<table><tr><td>the share price of Tovota</td></tr></table>", [[5, 5, 80, 20]], words)
        self.assertEqual(fixes[0]["text"], "the share price of Toyota")
        words = line_words(["the", "price", "of", "Toyota"], 10, 10)
        self.assertEqual(self.fixes("<table><tr><td>the share price of Toyota</td></tr></table>", [[5, 5, 80, 20]], words), {})

    def test_neighbouring_column_and_row_words_are_not_pulled(self):
        # 왼쪽 칸 상자와 오른쪽 칸 상자가 나란하고, 각 칸 바로 아래에 다음 행 칸이 있다.
        boxes = [[0, 0, 60, 20], [70, 0, 130, 20], [0, 22, 60, 40], [70, 22, 130, 40]]
        words = (line_words(["alpha", "beta", "gamma"], 2, 10) + line_words(["right", "side"], 72, 10)
                 + line_words(["next", "row", "text"], 2, 24))
        content = "<table><tr><td>alpha beta gamna</td><td>right side</td></tr><tr><td>next row text</td><td></td></tr></table>"
        fixes = self.fixes(content, boxes, words)
        self.assertEqual(fixes[0]["text"], "alpha beta gamma")
        self.assertEqual(set(fixes), {0})

    def test_end_of_cell_replacement_with_unrelated_words_is_rejected(self):
        # 칸 끝 넓힌 범위에서 끌어온 줄이 모델 글자와 거의 겹치지 않는다(Toyota p32 in their ↔ 다음 글머리 항목).
        words = line_words(["regional", "chief", "officers"], 10, 10) + line_words(["Newly", "established", "fellow", "system"], 10, 17)
        content = "<table><tr><td>regional chief officers in their</td></tr></table>"
        self.assertEqual(self.fixes(content, [[5, 5, 60, 16]], words), {})

    def test_cell_with_tags_is_left_alone(self):
        words = line_words(["see", "figure", "one"], 10, 10)
        self.assertEqual(self.fixes('<table><tr><td>see figure <img alt="x" /></td></tr></table>', [[5, 5, 60, 20]], words), {})


class CandidateTests(unittest.TestCase):
    def test_candidate_missing_a_wordy_column_fails_word_coverage(self):
        words = (line_words(["Item", "Weight", "Method", "Result"], 10, 10, step=40)
                 + line_words(["Income", "50%", "compare", "growth", "against", "reference"], 10, 30, step=40))
        complete = ("<table><tr><td>Item</td><td>Weight</td><td>Method</td><td>Result</td></tr>"
                    "<tr><td>Income</td><td>50%</td><td>compare growth against</td><td>reference</td></tr></table>")
        partial = table_text_layer.rows_html([["Item", "Weight"], ["Income", "50%"]])
        coverage = LIMITS["table_candidate_min_word_coverage"]
        self.assertTrue(table_text_layer.candidate_check(complete, words, None, coverage)["accepted"])
        check = table_text_layer.candidate_check(partial, words, None, coverage)
        self.assertEqual(check["missing_numbers"], [])
        self.assertFalse(check["accepted"])

    def test_rows_html_writes_covered_cells_as_empty(self):
        self.assertEqual(table_text_layer.rows_html([["a\nb", None]]),
                         "<table><tbody><tr><td>a b</td><td></td></tr></tbody></table>")


class GeometryTests(unittest.TestCase):
    def test_separate_groups_stay_apart_and_touching_ones_join(self):
        boxes = [[0, 0, 10, 10], [11, 0, 20, 10], [0, 30, 10, 40]]
        self.assertEqual(vector_graphics.clusters(boxes, 2.0), [[0, 0, 20, 10], [0, 30, 10, 40]])
        self.assertEqual(len(vector_graphics.clusters(boxes, 25.0)), 1)

    def test_regions_follow_cut_positions_not_group_extent(self):
        # 오른쪽 아래 덩어리는 날짜 열(x 60~70)만 차지하지만 조각은 영역 오른쪽 끝(100)까지다.
        boxes = [[0, 0, 100, 30], [0, 40, 40, 80], [60, 40, 70, 80]]
        regions = table_resplit.cut_regions(boxes, [], [0, 0, 100, 80], 2.0)
        self.assertEqual(regions, [[0, 0, 100, 35.0], [0, 35.0, 50.0, 80], [50.0, 35.0, 100, 80]])

    def test_text_crossing_a_gap_blocks_that_cut(self):
        boxes = [[0, 0, 40, 30], [60, 0, 100, 30]]
        crossing = [word("spanning", 30, 10, 70, 16)]
        self.assertEqual(table_resplit.cut_regions(boxes, crossing, [0, 0, 100, 30], 2.0), [[0, 0, 100, 30]])

    def test_xycut_order_is_unchanged_for_reading_order(self):
        items = [{"box": [0, 0, 10, 10], "text": "a"}, {"box": [50, 0, 60, 10], "text": "c"},
                 {"box": [0, 20, 10, 30], "text": "b"}]
        self.assertEqual([i["text"] for i in enrich.xycut(items, 5.0)], ["a", "b", "c"])


def make_pdf(path: Path, draw) -> None:
    """한 쪽짜리 PDF를 만든다. draw(page)가 글자·그림을 넣는다."""
    with pymupdf.open() as document:
        page = document.new_page(width=300, height=300)
        draw(page)
        document.save(path)


def make_run(root: Path, draw, blocks_for) -> tuple[Path, dict, Path]:
    """PDF 한 쪽짜리 파싱 실행 폴더를 만든다. 페이지 기록은 prepare_page가 만든 텍스트층·렌더링 정보에 blocks_for(record)의 블록을 붙인다.

    반환: (실행 폴더, 페이지 기록, 페이지 JSON 경로).
    """
    name = "doc"
    doc_id = document_id(name)
    folder = root / document_path(doc_id)
    folder.mkdir(parents=True)
    pdf = folder / SOURCE_PDF_FILE
    make_pdf(pdf, draw)
    with pymupdf.open(pdf) as document:
        page_record, _, _ = prepare_page(document[0], 144)
    page_record.update(page_id=page_identifier(doc_id, 1), document_id=doc_id, document_name=name, page_number=1,
                       page_index=0, source_sha256=digest(pdf.read_bytes()), status="ok")
    blocks = blocks_for(page_record)
    page_record["parsing"] = {"source": "pp_structure_v3", "status": "ok", "blocks": blocks,
                              "raw": {"res": {"parsing_res_list": [{"block_content": b["content"],
                                                                    "block_bbox": b["bbox_image_pixels"]} for b in blocks]}}}
    page_path = folder / f"{page_stem(1)}.json"
    write_json(page_path, page_record)
    write_json(root / "run.json", {"parser": "structure"})
    write_json(root / "selection.json", {"page_numbering": "pdf_viewer_1_based",
                                         "documents": [{"document_name": name, "page_numbers": [1]}]})
    return root, page_record, page_path


def table_block(record_, box):
    scale = 144 / 72
    return {"element_id": f"{record_['page_id']}:structure:0", "label": "table", "source_list_index": 0,
            "content": "<table><tr><td>x</td></tr><tr><td>1</td><td>2</td></tr></table>",
            "bbox_pdf_points": box, "bbox_image_pixels": [v * scale for v in box]}


class ReviewFixTests(unittest.TestCase):
    """코드 리뷰(2026-11-22)에서 찾은 경계 조건이다."""

    def test_zero_width_hairline_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hairline.pdf"
            make_pdf(path, lambda page: page.draw_line((20, 50), (200, 50), width=0))
            with pymupdf.open(path) as document:
                self.assertEqual(len(vector_graphics.drawing_boxes(document[0], [10, 10, 250, 100])), 1)

    def test_missing_source_copy_skips_only_vector_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            run, page_record, _ = make_run(Path(folder), VectorSplitTests.draw, lambda r: [table_block(r, [15, 15, 285, 115])])
            (run / document_path(page_record["document_id"], SOURCE_PDF_FILE)).unlink()
            with vector_graphics.SourceCache(run) as sources:
                page, reason = sources.page(page_record)
                rows, item = table_resplit.split_by_vector_graphics(None, sources, page_record,
                                                                    page_record["parsing"]["blocks"][0],
                                                                    np.zeros((10, 10, 3), dtype=np.uint8),
                                                                    VectorSplitTests.SETTINGS, {})
        self.assertIsNone(page)
        self.assertIn("FileNotFoundError", reason)
        self.assertEqual(rows, [])
        self.assertTrue(item["skipped"].startswith("source_pdf_unavailable"))

    def test_fullwidth_and_modifier_letters_do_not_become_scripts(self):
        self.assertEqual(text_layer.scripts("Ａｂ"), {"LATIN"})
        self.assertEqual(text_layer.scripts("ー々"), set())
        self.assertEqual(text_layer.scripts("圆"), {"CJK"})

    def test_escaped_table_text_still_matches_low_score_line(self):
        table = block(0, "table", "<table><tr><td>R&amp;D cost</td></tr></table>", [0, 0, 100, 50], source="pp_structure_v3")
        raw = {"overall_ocr_res": {"rec_texts": ["R&D cost"], "rec_scores": [0.3], "rec_boxes": [[10, 10, 80, 20]]}}
        found = [f for f in inspect_page(record([table], [], raw=raw, source="pp_structure_v3"))["findings"]
                 if f["rule"] == "low_ocr_score"]
        self.assertEqual(len(found), 1)

    def test_missing_new_setting_key_equals_null_in_comparison(self):
        from experiments.compare import differences, setting_view
        old, new = setting_view({"dpi": 144})[0], setting_view({"dpi": 144, "scan_max_render_dpi": None})[0]
        self.assertEqual(differences(old, new), [])


class VectorSplitTests(unittest.TestCase):
    SETTINGS = {"structures": {"methods": ["vector_graphics"], "min_piece_pixels": 20, "min_vertical_band_pixels": 20,
                               "link_gap_points": 2.0, "text_min_gap_ratio": 2.0, "text_min_piece_columns": 2},
                "table_options": {}}

    @staticmethod
    def draw(page):
        # 위 덩어리(칠한 사각형 두 개가 맞닿음)와 아래 덩어리 사이에 10pt 간격이 있다. 숫자 12, 34가 각 덩어리에 있다.
        page.draw_rect(pymupdf.Rect(20, 20, 140, 60), fill=(0.8, 0.8, 0.8), color=None)
        page.draw_rect(pymupdf.Rect(140, 20, 280, 60), fill=(0.6, 0.6, 0.6), color=None)
        page.draw_rect(pymupdf.Rect(20, 70, 280, 110), fill=(0.8, 0.8, 0.8), color=None)
        page.insert_text((30, 45), "Top 12", fontsize=8)
        page.insert_text((30, 95), "Bottom 34", fontsize=8)

    def split(self, htmls, content=None):
        def blocks(r):
            found = table_block(r, [15, 15, 285, 115])
            return [{**found, "content": content} if content else found]

        with tempfile.TemporaryDirectory() as folder:
            run, page_record, _ = make_run(Path(folder), self.draw, blocks)
            crop = np.zeros((200, 540, 3), dtype=np.uint8)
            with mock.patch.object(table_resplit, "recognize_piece", side_effect=htmls), \
                    vector_graphics.SourceCache(run) as sources:
                return table_resplit.split_by_vector_graphics(None, sources, page_record,
                                                              page_record["parsing"]["blocks"][0], crop, self.SETTINGS, {})

    def test_two_clusters_are_split_and_accepted_when_grids_are_whole(self):
        rows, item = self.split(["<table><tr><td>Top</td><td>12</td></tr></table>",
                                 "<table><tr><td>Bottom</td><td>34</td></tr></table>"])
        self.assertTrue(item["accepted"])
        self.assertEqual(len(item["regions_pdf_points"]), 2)
        self.assertEqual([r["kind"] for r in rows], ["replace", "add"])

    def test_thin_piece_from_a_stray_line_stops_the_split(self):
        settings = {**self.SETTINGS, "structures": {**self.SETTINGS["structures"], "min_piece_pixels": 200}}
        with tempfile.TemporaryDirectory() as folder:
            run, page_record, _ = make_run(Path(folder), self.draw, lambda r: [table_block(r, [15, 15, 285, 115])])
            with vector_graphics.SourceCache(run) as sources:
                rows, item = table_resplit.split_by_vector_graphics(None, sources, page_record,
                                                                    page_record["parsing"]["blocks"][0],
                                                                    np.zeros((200, 540, 3), dtype=np.uint8), settings, {})
        self.assertEqual((rows, item["skipped"]), ([], "thin_piece"))

    def test_split_is_rejected_when_unfilled_slots_grow_or_numbers_are_lost(self):
        _, item = self.split(["<table><tr><td>Top</td></tr><tr><td>12</td><td>a</td><td>b</td></tr></table>",
                              "<table><tr><td>Bottom</td><td>34</td></tr></table>"])
        self.assertFalse(item["accepted"])
        # 원래 표가 12·34를 모두 담는데 조각이 12를 놓치면 원래보다 나빠져 탈락한다.
        whole = "<table><tr><td>Top</td><td>12</td></tr><tr><td>Bottom</td><td>34</td></tr></table>"
        _, item = self.split(["<table><tr><td>Top</td></tr></table>", "<table><tr><td>Bottom</td><td>34</td></tr></table>"],
                             content=whole)
        self.assertEqual(item["split"]["missing_numbers"], ["12"])
        self.assertFalse(item["accepted"])

    def test_split_missing_no_more_numbers_than_the_original_is_accepted(self):
        # 원래 표(기본 시험 블록 내용)가 12·34를 둘 다 놓치면, 12 하나만 놓친 조각은 원래보다 나빠지지 않아 채택한다.
        _, item = self.split(["<table><tr><td>Top</td></tr></table>", "<table><tr><td>Bottom</td><td>34</td></tr></table>"])
        self.assertEqual(item["original"]["missing_numbers"], ["12", "34"])
        self.assertTrue(item["accepted"])


class ResplitResumeTests(unittest.TestCase):
    def test_stopped_resplit_redoes_only_unfinished_tables_and_keeps_target_order(self):
        # 표 인식은 대역으로 바꾸고, 둘째 표에서 강제 종료된 것처럼 멈춘 뒤 이어 한다.
        with tempfile.TemporaryDirectory() as folder:
            run, outputs = Path(folder) / "run", Path(folder) / "outputs"
            run.mkdir()
            (run / "run.json").write_text("{}")
            targets = [(run / "documents" / "d" / f"page_0000{i}.json", {"document_id": "d"}, {"element_id": f"t{i}"}, "rows")
                       for i in (1, 2)]
            context = {"path": "table_resplit.json", "sha256": "0", "paths": {"output_root": outputs}}
            calls = []

            def recognized(pipeline, sources, input_run, path, record, block, mode, config):
                calls.append(block["element_id"])
                if pipeline == "stop" and block["element_id"] == "t2":
                    raise KeyboardInterrupt
                return [{"element_id": block["element_id"], "kind": "replace"}], {"element_id": block["element_id"]}

            with mock.patch.object(table_resplit, "find_targets", return_value=targets), \
                    mock.patch.object(table_resplit, "resplit_block", side_effect=recognized):
                with self.assertRaises(KeyboardInterrupt):
                    table_resplit.resplit(run, {}, context, "stop")
                stopped = next(outputs.iterdir())
                # 둘째 표의 줄을 쓰는 도중 멈춘 것처럼 줄바꿈 없는 조각을 붙인다. 이어 할 때 잘라 내고 그 표를 다시 처리한다.
                with (stopped / table_resplit.PROGRESS_FILE).open("a") as progress:
                    progress.write('{"page_json": "documents/d/page_00002.json", "element_id": "t2", "ro')
                calls.clear()
                summary = table_resplit.resplit(run, {}, context, None, resume=stopped)
            self.assertEqual(calls, ["t2"])
            resumed = json.loads((stopped / "resumes.jsonl").read_text())
            self.assertEqual((resumed["done"], list(resumed["dropped_unfinished_line_bytes"])), ({"tables": 1}, ["progress.jsonl"]))
            self.assertEqual([t["element_id"] for t in summary["tables"]], ["t1", "t2"])
            blocks = (stopped / table_resplit.BLOCKS_FILE).read_text().splitlines()
            self.assertEqual([json.loads(b)["element_id"] for b in blocks], ["t1", "t2"])


class IconTokenTests(unittest.TestCase):
    """조건마다 하나씩 빠진 입력은 남고, 모두 만족하면 빠진다(계획 4.3절)."""

    LATIN = {"LATIN"}

    def drop(self, lines, words=(), scripts=None):
        _, dropped = enrich.icon_tokens(lines, list(words), MATRIX, self.LATIN if scripts is None else scripts)
        return [d["text"] for d in dropped]

    @staticmethod
    def line(text, score, box=(100, 100, 120, 120)):
        return {"text": text, "score": score, "box": list(box)}

    def test_all_conditions_drop_the_token(self):
        self.assertEqual(self.drop([self.line("圆", 0.17)]), ["圆"])

    def test_each_missing_condition_keeps_the_token(self):
        self.assertEqual(self.drop([self.line("圆", 0.17)], words=[word("x", 52, 52, 56, 56)]), [])  # 텍스트층 단어가 있는 자리
        self.assertEqual(self.drop([self.line("圆园次", 0.17)]), [])                                 # 3글자
        self.assertEqual(self.drop([self.line("圆", LIMITS["icon_token_max_score"])]), [])           # 점수가 기준 이상
        self.assertEqual(self.drop([self.line("圆", 0.17)], scripts={"LATIN", "CJK"}), [])           # 문서 텍스트층에 있는 문자 체계
        self.assertEqual(self.drop([self.line("✓", 0.2)]), [])                                       # 문자 체계 없는 기호

    def test_same_script_read_confidently_in_the_picture_keeps_fragments(self):
        lines = [self.line("股", 0.45), self.line("需要者の支持", 0.87, (0, 0, 60, 10))]
        self.assertEqual(self.drop(lines), [])

    def test_document_without_text_layer_drops_nothing(self):
        self.assertEqual(self.drop([self.line("圆", 0.17)], scripts=set()), [])


class ScanRenderTests(unittest.TestCase):
    def test_source_dpi_uses_largest_image_and_ignores_rotation(self):
        items = [{"bbox": [0, 0, 595, 335], "width": 2000, "height": 1126},
                 {"bbox": [0, 0, 10, 10], "width": 100, "height": 100}]
        self.assertAlmostEqual(source_image_dpi(items), 72 * (2000 * 1126 / (595 * 335)) ** 0.5)
        rotated = [{"bbox": [0, 0, 335, 595], "width": 1126, "height": 2000}]
        self.assertAlmostEqual(source_image_dpi(rotated), source_image_dpi(items[:1]))

    def test_only_pages_without_text_are_raised_and_capped(self):
        scan = {"native": {"status": "empty"}, "images": {"status": "ok", "items": [
            {"bbox": [0, 0, 72, 72], "width": 400, "height": 400}]}}
        self.assertEqual(render_dpi(scan, 144, 300)[0], 300)
        self.assertEqual(render_dpi(scan, 144, None), (144, None))
        low = {**scan, "images": {"status": "ok", "items": [{"bbox": [0, 0, 72, 72], "width": 96, "height": 96}]}}
        self.assertEqual(render_dpi(low, 144, 300)[0], 144)
        digital = {**scan, "native": {"status": "ok"}}
        self.assertEqual(render_dpi(digital, 144, 300), (144, None))


class LowScoreSignalTests(unittest.TestCase):
    def page(self, content):
        figure = block(0, "image", content, [0, 0, 100, 50], source="pp_structure_v3")
        raw = {"overall_ocr_res": {"rec_texts": ["2081/08 51S", "Clear text"], "rec_scores": [0.46, 0.98],
                                   "rec_boxes": [[10, 10, 80, 20], [10, 40, 80, 50]]}}
        return record([figure], [], raw=raw, source="pp_structure_v3"), figure["element_id"]

    def test_low_score_line_still_in_content_is_flagged(self):
        page, eid = self.page("2081/08 51S\nClear text")
        found = [f for f in inspect_page(page)["findings"] if f["rule"] == "low_ocr_score"]
        self.assertEqual([(f["element_id"], [l["text"] for l in f["evidence"]["lines"]]) for f in found],
                         [(eid, ["2081/08 51S"])])

    def test_line_replaced_out_of_content_is_not_flagged(self):
        page, _ = self.page("1981 STS-1\nClear text")
        self.assertFalse([f for f in inspect_page(page)["findings"] if f["rule"] == "low_ocr_score"])


class FakeCaptioner:
    """정해진 글을 돌려주는 모델 대역이다. describe(image)의 반환 형식은 caption.CaptionModel과 같다."""

    def __init__(self, texts):
        self.texts = list(texts)

    def describe(self, image, prompt):
        self.prompt = prompt
        return {"text": self.texts.pop(0), "input_tokens": 10, "output_tokens": 5, "image_grid_thw": [1, 2, 2],
                "reached_max_new_tokens": False, "seconds": 0.0}


def caption_json(description, visible=(), figure_type="photo"):
    """캡션 모델이 내야 하는 JSON 출력이다."""
    return json.dumps({"figure_type": figure_type, "visible_text": list(visible), "description": description})


class CaptionTests(unittest.TestCase):
    CONFIG = {"labels": ["image"], "block_label": "image", "dpi": 72, "max_dpi": 72, "raster_min_coverage": 0.5,
              "rejection_rules": ["dominant_token"], "prompt": "Text: {visible_text}", "model": {},
              "ocr_agreement": {"run": None, "min_similarity": 0.5, "min_support": 1}, "grounding": {"min_similarity": 0.8}}
    CHUNKING = {"labels": {"title_levels": [["doc_title"]], "text": ["text"], "table": ["table"], "chart": ["chart"],
                           "visual": ["image"], "caption": ["figure_title"], "excluded": []},
                "kind_markers": {"table": "[Table]", "chart": "[Chart]", "visual": "[Figure]", "caption": "Caption:"},
                "max_tokens": 512, "overlap_tokens": 0, "caption_max_gap_points": 72, "caption_min_horizontal_overlap": 0.5,
                "title_rules": {"stack_unused_same_level": True, "reanchor": True, "column_overlap_ratio": 0.5,
                                "vertical_margin_points": 2},
                "table_header_rows_without_th": 1, "table_header_rules": []}

    def test_misspelled_rejection_rule_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "caption.json"
            config = json.loads(Path("configs/caption.json").read_text())
            config["rejection_rules"] = ["repeated_trigram"]
            path.write_text(json.dumps(config))
            with self.assertRaises(ValueError):
                caption.load_config(path)

    def test_quantization_must_be_known_and_dynamic_int8_needs_cpu_float32(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "caption.json"
            config = json.loads(Path("configs/caption.json").read_text())
            for model, accepted in (({"quantization": None, "dtype": "bfloat16"}, True),
                                    ({"quantization": caption.DYNAMIC_INT8, "dtype": "float32", "device": "cpu"}, True),
                                    ({"quantization": caption.DYNAMIC_INT8, "dtype": "bfloat16"}, False),
                                    ({"quantization": caption.DYNAMIC_INT8, "dtype": "float32", "device": "cuda"}, False),
                                    ({"quantization": "int4"}, False)):
                path.write_text(json.dumps({**config, "model": {**config["model"], **model}}))
                if accepted:
                    caption.load_config(path)
                else:
                    with self.assertRaises(ValueError, msg=model):
                        caption.load_config(path)

    def test_dynamic_int8_replaces_only_linear_layers_and_keeps_outputs_close(self):
        # 작은 무작위 모델(실제 가중치 아님)로 층 교체만 확인한다. 실제 모델의 품질 변화는 27쪽 실행 결과로 비교한다.
        import torch
        torch.manual_seed(0)
        model = torch.nn.Sequential(torch.nn.Embedding(50, 64), torch.nn.LayerNorm(64), torch.nn.Linear(64, 128),
                                    torch.nn.GELU(), torch.nn.Linear(128, 50)).to(torch.bfloat16)
        reference = copy.deepcopy(model).float()
        self.assertEqual(caption.quantize_linear_int8(model, torch), 2)
        self.assertEqual({type(m).__name__ for m in model if not isinstance(m, (torch.nn.Embedding, torch.nn.LayerNorm,
                                                                                torch.nn.GELU))}, {"Linear"})
        self.assertFalse(any(type(m) is torch.nn.Linear for m in model))
        self.assertEqual({p.dtype for p in model.parameters()}, {torch.float32})
        tokens = torch.randint(0, 50, (2, 7))
        expected, actual = reference(tokens), model(tokens)
        self.assertLess((expected - actual).abs().max().item(), 0.1 * expected.abs().max().item())

    def test_dynamic_int8_frees_each_original_layer_before_converting_the_next(self):
        # 층을 하나 바꿀 때마다 앞서 바꾼 원래 층(float32로 올린 것)이 몇 개 살아 있는지 weakref로 센다.
        # 남아 있으면 바꾼 층 수만큼 float32 가중치가 쌓여 실제 모델에서는 메모리 한도에 닿을 수 있다.
        import torch
        from torch.ao.nn.quantized.dynamic import Linear as DynamicInt8Linear
        model = torch.nn.Sequential(*[torch.nn.Sequential(torch.nn.Linear(8, 8), torch.nn.Linear(8, 8))
                                      for _ in range(3)]).to(torch.bfloat16)
        originals, alive = [], []
        from_float = DynamicInt8Linear.from_float

        def counting_from_float(cls, module, *args, **kwargs):
            # gc.collect()를 부르지 않는다. 실제 실행에서는 순환 참조 정리가 언제 돌지 모르므로, 참조가 끊기는 즉시 풀리는지 본다.
            alive.append(sum(ref() is not None for ref in originals))
            originals.append(weakref.ref(module))
            return from_float(module, *args, **kwargs)

        # new=로 함수만 바꾼다. side_effect를 쓰면 mock이 호출 인자를 기록해 원래 층을 붙잡으므로 세는 값이 틀어진다.
        with mock.patch.object(DynamicInt8Linear, "from_float", new=classmethod(counting_from_float)):
            self.assertEqual(caption.quantize_linear_int8(model, torch), 6)
        self.assertEqual(alive, [0] * 6)

    def test_trial_run_must_write_outside_the_configured_output_root(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "caption.json"
            config = json.loads(Path("configs/caption.json").read_text())
            path.write_text(json.dumps({**config, "output_root": "kept", "input_run": "missing"}))
            for extra in ([], ["--output-root", str(Path(folder) / "kept" / "trial")]):
                with self.assertRaises(SystemExit) as stopped, mock.patch("sys.stderr"):
                    caption.main(["--config", str(path), "--max-targets", "1", *extra])
                self.assertEqual(stopped.exception.code, 2)
            # 밖의 폴더를 주면 그 검사를 지나 모델 생성(가짜)까지 가고, 없는 입력 실행을 읽다가 멈춘다.
            with mock.patch.object(caption, "CaptionModel") as model, mock.patch("sys.stderr"), \
                    self.assertRaises(SystemExit):
                caption.main(["--config", str(path), "--max-targets", "1", "--output-root", str(Path(folder) / "trial")])
            model.assert_called_once()
            self.assertFalse((Path(folder) / "kept").exists())

    def test_model_error_is_recorded_and_the_next_block_continues(self):
        class Failing(FakeCaptioner):
            def describe(self, image, prompt):
                if not self.texts:
                    raise RuntimeError("out of memory")
                return super().describe(image, prompt)

        def blocks_for(page_record):
            return [{**block(i, "image", "", [20 + 60 * i, 20, 70 + 60 * i, 70]), "element_id": f"{page_record['page_id']}:x:{i}"}
                    for i in range(2)]

        with tempfile.TemporaryDirectory() as folder:
            run, _, _ = make_run(Path(folder) / "run", lambda page: None, blocks_for)
            context = {"path": "caption.json", "sha256": "0", "paths": {"output_root": Path(folder)}}
            summary = caption.caption_run(run, self.CONFIG, context, Failing([caption_json("A grey square.")]))
        self.assertEqual(summary["by_status"], {caption.ACCEPTED: 1, caption.MODEL_ERROR: 1})
        self.assertGreater(summary["peak_rss_kib"], 0)  # 시도마다 남긴 최대 메모리의 최댓값이다.

    def test_stopped_run_resumes_unfinished_and_failed_blocks_and_restores_a_lost_caption_row(self):
        # 첫 그림은 설명, 둘째는 모델 오류(메모리 부족 등), 셋째에서 강제 종료된 것처럼 멈춘 뒤 이어 한다.
        # 첫 그림의 채택 행이 시도 행 뒤에 쓰이기 전에 멈춘 경우도 만든다(채택 행을 지운다).
        class Stopping(FakeCaptioner):
            def describe(self, image, prompt):
                if self.texts:
                    return super().describe(image, prompt)
                self.calls = getattr(self, "calls", 0) + 1
                if self.calls == 1:
                    raise RuntimeError("out of memory")
                raise KeyboardInterrupt

        def blocks_for(page_record):
            return [{**block(i, "image", "", [20 + 40 * i, 20, 50 + 40 * i, 50]), "element_id": f"{page_record['page_id']}:x:{i}"}
                    for i in range(3)]

        with tempfile.TemporaryDirectory() as folder:
            run, _, _ = make_run(Path(folder) / "run", lambda page: None, blocks_for)
            outputs = Path(folder) / "outputs"
            context = {"path": "caption.json", "sha256": "0", "paths": {"output_root": outputs}}
            with self.assertRaises(KeyboardInterrupt):
                caption.caption_run(run, self.CONFIG, context, Stopping([caption_json("A grey square.")]))
            stopped = next(outputs.iterdir())
            first_row = (stopped / caption.BLOCKS_FILE).read_text()
            (stopped / caption.BLOCKS_FILE).write_text("")
            model = FakeCaptioner([caption_json("A second grey square."), caption_json("A third grey square.")])
            summary = caption.caption_run(run, self.CONFIG, context, model, resume=stopped)
            self.assertEqual((summary["targets"], summary["by_status"], summary["resumed"]), (3, {caption.ACCEPTED: 3}, True))
            self.assertEqual(model.texts, [])
            rows = (stopped / caption.BLOCKS_FILE).read_text().splitlines(keepends=True)
            # 다시 만든 첫 행은 처음 실행이 쓴 행과 같다.
            self.assertEqual(rows[0], first_row)
            with self.assertRaisesRegex(ValueError, "이미 마무리"):
                caption.caption_run(run, self.CONFIG, context, model, resume=stopped)

    def test_judge_rejects_empty_and_repeated_output(self):
        self.assertEqual(caption.judge("  ", "image", ["dominant_token"])[0], caption.EMPTY)
        self.assertEqual(caption.judge(" ".join(["power"] * 60), "image", ["dominant_token"])[0], caption.REJECTED)
        self.assertEqual(caption.judge("A power button icon.", "image", ["dominant_token"])[0], caption.ACCEPTED)

    def test_caption_becomes_a_separate_chunk_and_leaves_the_figure_caption_alone(self):
        def draw(page):
            page.draw_rect(pymupdf.Rect(20, 20, 120, 120), fill=(0.2, 0.2, 0.2), color=None)
            page.insert_text((30, 60), "Remote", fontsize=8, color=(1, 1, 1))
            page.insert_text((20, 135), "Figure 1. Remote", fontsize=8)

        def blocks_for(page_record):
            figure = block(0, "image", "", [20, 20, 120, 120])
            title = block(1, "figure_title", "Figure 1. Remote", [20, 128, 120, 138])
            return [{**b, "element_id": f"{page_record['page_id']}:x:{i}"} for i, b in enumerate((figure, title))]

        with tempfile.TemporaryDirectory() as folder:
            run, page_record, page_path = make_run(Path(folder) / "run", draw, blocks_for)
            context = {"path": "caption.json", "sha256": "0", "paths": {"output_root": Path(folder)}}
            model = FakeCaptioner([caption_json("A remote control with a power button. It was made in 1980.",
                                                visible=["Remote", "Zoom"])])
            summary = caption.caption_run(run, self.CONFIG, context, model)
            # 그림 영역 안 텍스트층 글자만 프롬프트에 들어간다. 그림 밖 캡션 줄은 넣지 않는다.
            self.assertIn("Remote", model.prompt)
            self.assertNotIn("Figure 1", model.prompt)
            self.assertEqual(summary["accepted"], 1)
            rows = [json.loads(line) for line in (Path(summary["output_dir"]) / caption.BLOCKS_FILE).read_text().splitlines()]
            replaced, added, annotations = {}, [], {}
            for row in rows:
                chunking_run.add_enrichment_row(row, Path(summary["output_dir"]), replaced, added, annotations)
            self.assertEqual(added[0]["block"]["content_origin"], caption.CONTENT_ORIGIN)
            chunks, _, _ = build_page_chunks(json.loads(page_path.read_text()), self.CHUNKING, WordCounter(), {}, "structure",
                                             additions=added)
        figure_id = page_record["parsing"]["blocks"][0]["element_id"]
        by_block = {c["element_ids"][0]: c for c in chunks}
        self.assertEqual(by_block[figure_id]["caption_element_ids"], [page_record["parsing"]["blocks"][1]["element_id"]])
        described = by_block[added[0]["block"]["element_id"]]
        self.assertIn("power button", described["text"])
        # 페이지에 없는 숫자(1980)가 든 문장과 그림 영역에 없는 글자(Zoom)는 근거 검사에서 빠진다.
        self.assertNotIn("1980", described["text"])
        self.assertNotIn("Zoom", described["text"])
        self.assertIn("Remote", described["text"])
        self.assertEqual(described["blocks"][0]["enrichment"]["content_origin"], caption.CONTENT_ORIGIN)


class WordCounter:
    """공백 단위로 토큰을 세는 측정기 대역이다. 청크 나누기 한도와 관계없는 검사라 실제 토크나이저를 쓰지 않는다."""

    model_position_limit = None

    def count(self, text):
        return len(text.split())

    def split(self, text, budget):
        words = text.split()
        return [" ".join(words[i:i + budget]) for i in range(0, len(words), budget)]


if __name__ == "__main__":
    unittest.main()
