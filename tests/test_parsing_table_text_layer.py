"""텍스트층 표 대조(parsing/table_text_layer.py)와 이를 쓰는 규칙 검사·보강의 경계 조건을 검증한다.

모델·파일 없이 테스트 안에서 만든 단어 좌표(PDF point)와 표 HTML만 쓴다. 실제 실행 결과를 정답처럼 고정하지 않는다.
경계 조건은 docs/planning/PARSING_REMAINING_ISSUES_PLAN.md 2.1·2.2·2.4·2.5·2.8절의 채택·탈락 조건이다.
"""

# 표준 라이브러리: unittest는 테스트 실행이다.
import unittest

# 외부 라이브러리: numpy는 표 재분할 흰 여백 계산에 넣을 작은 흑백 이미지를 만든다.
import numpy as np

# 내부 모듈: table_text_layer는 검증 대상, enrich·quality_checks는 이 함수를 쓰는 규칙, table_resplit은 표 분할 조각 계산,
# chunking.run의 chain_replacement는 앞 단계 결과 위에 계산한 대체를 이어서 적용하는 규칙이다.
# test_parsing_enrich의 block·record·span은 작은 페이지 기록을 만드는 테스트 도우미다.
from chunking.run import chain_replacement
from parsing import enrich, table_resplit, table_text_layer
from parsing.quality_checks import LIMITS, inspect_page
from tests.test_parsing_enrich import REGROUP, TABLE_TEXT_LAYER, block, record, span

GRID = {"row_y_tolerance": 3.0, "cell_gap": 6.0}
YEARS = LIMITS["year_range"]
COVERAGE = LIMITS["table_candidate_min_word_coverage"]


def word(text, x0, y0, x1, y1):
    return {"text": text, "bbox": [x0, y0, x1, y1]}


def three_column_words():
    """머리글 한 줄과 데이터 두 줄의 3열 표. 열 사이 간격은 칸 기준(6pt)보다 넓다."""
    return [word("Item", 10, 10, 40, 20), word("2018", 100, 10, 130, 20), word("2017", 200, 10, 230, 20),
            word("Sales", 10, 30, 40, 40), word("$", 90, 30, 95, 40), word("1.25", 105, 30, 130, 40),
            word("0.85", 205, 30, 230, 40),
            word("Cost", 10, 50, 40, 60), word("(0.54)", 100, 50, 130, 60), word("0.47", 205, 50, 230, 60)]


class GridTests(unittest.TestCase):
    def test_grid_joins_currency_and_treats_year_row_as_header(self):
        grid = table_text_layer.build_grid(three_column_words(), GRID, YEARS)
        self.assertEqual(len(grid["bands"]), 3)
        self.assertEqual(grid["header"], [[(0, 0, "Item"), (1, 1, "2018"), (2, 2, "2017")]])
        self.assertEqual(grid["body"], [["Sales", "$ 1.25", "0.85"], ["Cost", "(0.54)", "0.47"]])

    def test_misaligned_model_table_is_replaced_by_clean_grid(self):
        # 모델이 0.85를 다음 행으로 옮겼다(P-11 모양). 열 수·숫자는 맞지만 행 정렬이 틀린다.
        model = ("<table><tr><td>Item</td><td>2018</td><td>2017</td></tr>"
                 "<tr><td>Sales</td><td>$ 1.25</td><td></td></tr>"
                 "<tr><td>Cost</td><td>(0.54)</td><td>0.85 0.47</td></tr></table>")
        assessed = table_text_layer.assess(model, 3, three_column_words(), GRID, YEARS, COVERAGE)
        self.assertEqual(assessed["reasons"], ["row_alignment"])
        self.assertTrue(assessed["replace"])
        self.assertIn("<th>2018</th>", assessed["grid_html"])

    def test_aligned_model_table_with_rowspan_is_not_replaced(self):
        # rowspan을 펼쳐 세면 두 행 모두 0.85를 가진다. 펼치지 않고 세면 행 정렬이 틀린 것으로 잘못 나온다.
        words = [word("Item", 10, 10, 40, 20), word("2018", 100, 10, 130, 20), word("2017", 200, 10, 230, 20),
                 word("Sales", 10, 30, 40, 40), word("1.25", 105, 30, 130, 40), word("0.85", 205, 40, 230, 50),
                 word("Cost", 10, 52, 40, 62), word("3.10", 105, 52, 130, 62)]
        model = ("<table><tr><td>Item</td><td>2018</td><td>2017</td></tr>"
                 "<tr><td>Sales</td><td>1.25</td><td rowspan=\"2\">0.85</td></tr>"
                 "<tr><td>Cost</td><td>3.10</td></tr></table>")
        self.assertFalse(table_text_layer.assess(model, 3, words, GRID, YEARS, COVERAGE)["replace"])

    def test_text_heavy_grid_is_not_used(self):
        # 둘째 열에 여러 줄 글이 이어져 한 열만 찬 데이터 행이 생긴다. clean_grid 검사를 통과하지 못해 바꾸지 않는다.
        words = [word("Name", 10, 10, 40, 20), word("Note", 100, 10, 130, 20),
                 word("Kim", 10, 30, 30, 40), word("12", 60, 30, 70, 40), word("long", 100, 30, 130, 40),
                 word("text", 100, 42, 130, 52)]
        model = "<table><tr><td>Name</td><td>Note</td></tr><tr><td>Kim</td><td>long text</td></tr></table>"
        assessed = table_text_layer.assess(model, 2, words, GRID, YEARS, COVERAGE)
        self.assertIn("missing_numbers", assessed["reasons"])
        self.assertFalse(assessed["replace"])

    def test_continued_row_name_is_merged(self):
        lines = [["Income tax rate, excluding", "", ""], ["period adjustment", "0.05", "0.61"],
                 ["Current period, excluding", "", ""], ["", "2.31", "10.46"], ["resolution and others", "", ""]]
        self.assertEqual(table_text_layer.merge_continuations(lines),
                         [["Income tax rate, excluding period adjustment", "0.05", "0.61"],
                          ["Current period, excluding resolution and others", "2.31", "10.46"]])


class CellTests(unittest.TestCase):
    MODEL = "<table><tr><td>class</td><td>AP</td></tr><tr><td>J</td><td>40.6</td></tr><tr><td></td><td>一</td></tr></table>"
    BOXES = [[0, 0, 20, 10], [30, 0, 60, 10], [0, 10, 20, 20], [30, 10, 60, 20], [0, 20, 20, 30], [30, 20, 60, 30]]
    WORDS = [word("class", 2, 2, 18, 8), word("AP", 35, 2, 50, 8), word("✓", 5, 12, 10, 18),
             word("40.6", 35, 12, 55, 18), word("-", 40, 22, 45, 28)]

    def test_single_glyph_cells_follow_text_layer(self):
        changes = table_text_layer.cell_glyphs(self.MODEL, self.BOXES, self.WORDS)
        self.assertEqual({i: c["text_layer"] for i, c in changes.items()}, {2: "✓", 5: "-"})
        fixed = table_text_layer.replace_cells(self.MODEL, {i: c["text_layer"] for i, c in changes.items()})
        self.assertIn("<td>✓</td>", fixed)
        self.assertNotIn("一", fixed)

    def test_cell_boxes_are_not_used_when_count_differs(self):
        self.assertEqual(table_text_layer.cell_glyphs(self.MODEL, self.BOXES[:-1], self.WORDS), {})

    def test_icon_cell_uses_image_coverage_not_center(self):
        model = "<table><tr><td>Icon</td><td>Response</td></tr><tr><td></td><td>Enter</td></tr></table>"
        boxes = [[0, 0, 50, 10], [50, 0, 100, 10], [0, 10, 50, 30], [50, 10, 100, 30]]
        # 이미지 상자가 칸보다 넓어 중심이 옆 칸(Enter)에 있지만 빈 칸 넓이의 대부분을 덮는다.
        images = [{"xref": 7, "bbox": [5, 10, 95, 30]}]
        found = table_text_layer.cell_images(model, boxes, images, TABLE_TEXT_LAYER["cell_image_min_coverage"])
        self.assertEqual(list(found), [2])

    def test_missing_header_goes_to_empty_header_cell_of_same_column(self):
        words = [word("Name", 10, 10, 40, 20), word("Age", 60, 10, 75, 20), word("Role", 100, 10, 130, 20),
                 word("Kim", 10, 30, 30, 40), word("65", 60, 30, 70, 40), word("Chair", 100, 30, 130, 40)]
        model = ("<table><tr><td>Name</td><td></td><td>Role</td></tr>"
                 "<tr><td>Kim</td><td>65</td><td>Chair</td></tr></table>")
        grid = table_text_layer.build_grid(words, GRID, YEARS)
        fills = table_text_layer.header_fills(model, grid, 3, YEARS)
        self.assertEqual({i: f["text"] for i, f in fills.items()}, {1: "Age"})
        self.assertEqual(table_text_layer.header_fills(model, grid, 4, YEARS), {})

    def test_upper_header_line_is_prepended_to_lower_header_cell(self):
        # 머리글 세 줄(Year Elected / to Present / Position) 중 모델이 아래 두 줄만 옮겼다. 위쪽 빈 행이 아니라
        # 아래 머리글 칸 앞에 붙여야 청킹이 아래 행을 머리글로 읽는다.
        words = [word("Year", 100, 0, 115, 8), word("Elected", 117, 0, 135, 8),
                 word("Name", 10, 10, 40, 20), word("to", 100, 10, 105, 20), word("Present", 107, 10, 130, 20),
                 word("Kim", 10, 30, 30, 40), word("2018", 100, 30, 120, 40), word("65", 60, 30, 70, 40)]
        model = ("<table><tr><td colspan=\"3\"></td></tr><tr><td>Name</td><td></td><td>to Present</td></tr>"
                 "<tr><td>Kim</td><td>65</td><td>2018</td></tr></table>")
        grid = table_text_layer.build_grid(words, GRID, YEARS)
        fills = table_text_layer.header_fills(model, grid, 3, YEARS)
        self.assertEqual({i: (f["text"], f["mode"]) for i, f in fills.items()}, {3: ("Year Elected", "prepend")})

    def test_header_word_broken_by_line_end_hyphen_is_not_missing(self):
        # 텍스트층 머리글은 두 줄(compensa- / tion)이고 모델은 이어 썼다. 소프트 하이픈·일반 하이픈 모두 빠진 글자가 아니다.
        model = ("<table><tr><td>Name</td><td>Share-based compensation</td></tr>"
                 "<tr><td>Kim</td><td>2,018</td></tr></table>")
        for hyphen in ("\u00ad", "-"):
            words = [word(f"compensa{hyphen}", 100, 0, 130, 8), word("Name", 10, 10, 40, 20),
                     word("tion", 100, 10, 115, 20), word("Kim", 10, 30, 30, 40), word("2,018", 100, 30, 120, 40)]
            grid = table_text_layer.build_grid(words, GRID, YEARS)
            self.assertEqual(table_text_layer.header_fills(model, grid, 2, YEARS), {})


class SignalTests(unittest.TestCase):
    def test_truncated_word_that_model_read_is_not_flagged(self):
        # 단어가 블록 상자에 절반만 걸쳤다. 모델 출력에 그 단어가 있으면 신호를 내지 않는다(0.5.0).
        lines = [span("Elected", 100, 10, 140, 20)]
        read = block(0, "table", "<table><tr><td>Year Elected</td></tr></table>", [0, 0, 120, 30])
        cut = block(0, "table", "<table><tr><td>Year Executed</td></tr></table>", [0, 0, 120, 30])
        rule = ("truncated_text_layer_word", read["element_id"])
        self.assertNotIn(rule, {(f["rule"], f["element_id"]) for f in inspect_page(record([read], lines))["findings"]})
        self.assertIn(rule, {(f["rule"], f["element_id"]) for f in inspect_page(record([cut], lines))["findings"]})

    def test_missing_visual_line_is_found_even_when_words_repeat(self):
        # 같은 단어(Economics)가 다른 줄에 있어 단어 다중집합으로는 묻히는 누락이다. 줄 단위로 이어서 찾는다.
        names = ["Primary Major", "- Applied Business Analytics", "- Business Economics", "Minor",
                 "- Economics", "Second Major", "- Marketing", "Two Minors", "- Finance", "- Statistics",
                 "Some illustrations of options"]
        lines = [span(text, 10, 10 + 12 * i, 200, 20 + 12 * i) for i, text in enumerate(names)]
        output = "\n".join(text for text in names if text != "- Business Economics")
        figure = block(0, "image", output, [0, 0, 300, 200])
        found = [f for f in inspect_page(record([figure], lines))["findings"]
                 if f["rule"] == "visual_text_layer_missing_lines"]
        self.assertEqual(found[0]["evidence"]["lines"], ["- Business Economics"])

    def test_subscript_digit_matches_plain_digit(self):
        # 모델은 아래 첨자(CO₂), 텍스트층은 일반 숫자(CO2)로 썼다. 같은 줄로 보아 빠진 줄이 아니다.
        names = [f"label {i} of the figure" for i in range(6)] + ["CO2-free fuel"]
        lines = [span(text, 10, 10 + 12 * i, 200, 20 + 12 * i) for i, text in enumerate(names)]
        figure = block(0, "image", "\n".join(names[:-1] + ["CO\u2082-free fuel"]), [0, 0, 300, 200])
        rules = {f["rule"] for f in inspect_page(record([figure], lines))["findings"]}
        self.assertNotIn("visual_text_layer_missing_lines", rules)

    def test_lines_below_legible_font_size_are_not_missing_lines(self):
        # 그림 안 섬네일처럼 글꼴이 하한보다 작은 줄은 출력에 없어도 빠진 줄로 세지 않는다. 하한 이상이면 센다.
        floor = LIMITS["visual_text_layer_min_font_points"]
        names = [f"label {i} of the figure" for i in range(6)]
        lines = [{**span(text, 10, 10 + 12 * i, 200, 20 + 12 * i), "size": floor + 1} for i, text in enumerate(names)]
        tiny = {**span("thumbnail article sentence", 10, 90, 60, 92), "size": floor / 2}
        legible = {**tiny, "size": floor}
        figure = block(0, "image", "\n".join(names), [0, 0, 300, 200])
        for line, expected in ((tiny, []), (legible, ["thumbnail article sentence"])):
            found = [f["evidence"]["lines"] for f in inspect_page(record([figure], lines + [line]))["findings"]
                     if f["rule"] == "visual_text_layer_missing_lines"]
            self.assertEqual(found[0] if found else [], expected)


class EnrichRuleTests(unittest.TestCase):
    CONFIG = {"rules": list(enrich.RULES), "regroup": REGROUP,
              "dropped_layout": {"labels": ["image"], "min_score": 0.5, "match_iou": 0.5},
              "uncovered_text_layer": {"min_lines": 100}, "table_text_layer": TABLE_TEXT_LAYER}

    def test_xycut_keeps_side_by_side_diagrams_apart(self):
        lines = [{"text": "Left title", "box": [0, 0, 80, 10]}, {"text": "Right title", "box": [200, 0, 280, 10]},
                 {"text": "left body", "box": [0, 30, 80, 40]}, {"text": "right body", "box": [200, 30, 280, 40]}]
        texts = [g["text"] for g in enrich.regroup(lines, REGROUP)]
        self.assertEqual(texts, ["Left title", "left body", "Right title", "right body"])

    def test_table_rule_writes_grid_on_base_content_and_records_base(self):
        words = three_column_words()
        table = block(0, "table", "<table><tr><td>model</td></tr></table>", [0, 0, 300, 70])
        page = record([table], [span(w["text"], *w["bbox"]) for w in words])
        moved = ("<table><tr><td>Item</td><td>2018</td><td>2017</td></tr><tr><td>Sales</td><td>$ 1.25</td><td></td></tr>"
                 "<tr><td>Cost</td><td>(0.54)</td><td>0.85 0.47</td></tr></table>")
        base = {table["element_id"]: {"content": moved, "content_sha256": "base-hash", "stage": "rerecognition",
                                      "run": "rerecognition_vl_fixture"}}
        rows = [r for r in enrich.page_rows(page, "p.json", "hash", self.CONFIG, base) if r["rule"] == "table_text_layer"]
        self.assertEqual(rows[0]["content_origin"], "pdf_text_layer_grid")
        self.assertEqual(rows[0]["base"]["stage"], "rerecognition")
        self.assertNotEqual(rows[0]["original_content_sha256"], enrich.digest(table["content"].encode("utf-8")))

    def test_visual_missing_line_is_added_with_its_paragraph(self):
        names = ["Primary Major", "- Business Economics", "Minor (non-BIZ)", "- Statistics"] + [
            f"Other item {i}" for i in range(8)]
        lines = [span(text, 10, 10 + 12 * i, 200, 20 + 12 * i) for i, text in enumerate(names[:4])]
        lines += [span(text, 400, 10 + 12 * i, 590, 20 + 12 * i) for i, text in enumerate(names[4:])]
        output = "\n".join(text for text in names if text != "- Business Economics")
        figure = block(0, "image", output, [0, 0, 600, 200])
        rows = [r for r in enrich.page_rows(record([figure], lines), "p.json", "hash", self.CONFIG)
                if r["rule"] == "visual_text_layer_lines"]
        self.assertEqual(rows[0]["after_element_id"], figure["element_id"])
        self.assertIn("Primary Major - Business Economics", rows[0]["block"]["content"])
        self.assertNotIn("Other item", rows[0]["block"]["content"])


class ChainTests(unittest.TestCase):
    def item(self, stage, content_hash, original_hash):
        return {"content": stage, "source": {"stage": stage, "content_sha256": content_hash,
                                             "original_content_sha256": original_hash}}

    def test_later_stage_built_on_earlier_content_wins_in_either_order(self):
        earlier, later = self.item("rerecognition", "b", "a"), self.item("enrichment", "c", "b")
        for first, second in ((earlier, later), (later, earlier)):
            chosen = chain_replacement("e", first, second)
            self.assertEqual(chosen["content"], "enrichment")
            self.assertEqual(chosen["source"]["base"]["stage"], "rerecognition")

    def test_replacements_from_different_bases_are_rejected(self):
        with self.assertRaises(ValueError):
            chain_replacement("e", self.item("rerecognition", "b", "a"), self.item("enrichment", "c", "a"))


class StructureSplitTests(unittest.TestCase):
    SETTINGS = {"white_threshold": 245, "min_band_pixels": 2,
                "structures": {"min_piece_pixels": 20, "min_vertical_band_pixels": 20}}

    def test_pieces_follow_full_white_bands_and_one_widest_vertical_gap(self):
        gray = np.full((100, 200), 255.0)
        gray[0:4, 10:190] = 0      # 얇은 범례 줄: 그 아래 여백에서 자르면 위 조각이 너무 얇아 쓰지 않는다
        gray[8:48, 10:190] = 0     # 위 구조
        gray[60:95, 10:80] = 0     # 아래 왼쪽 목록
        gray[60:95, 85:95] = 0     # 좁은 틈(5px) 뒤 같은 목록의 둘째 칸
        gray[60:95, 130:190] = 0   # 넓은 틈(35px) 뒤 오른쪽 목록
        pieces = table_resplit.structure_pieces(gray, self.SETTINGS)
        self.assertEqual(len(pieces), 3)
        self.assertEqual(pieces[0][:2], [0, 0])
        self.assertTrue(95 < pieces[1][2] < 130)

    def test_region_without_band_is_one_piece(self):
        gray = np.zeros((60, 80))
        self.assertEqual(table_resplit.structure_pieces(gray, self.SETTINGS), [[0, 0, 80, 60]])


if __name__ == "__main__":
    unittest.main()
