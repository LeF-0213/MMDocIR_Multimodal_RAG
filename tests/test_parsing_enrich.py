"""텍스트층 대조 신호(quality_checks 0.4.0)와 보강(parsing/enrich.py)의 경계 조건을 검증한다.

모델·파일 없이 테스트 안에서 만든 작은 페이지 기록만 쓴다. 좌표는 PDF point이고 렌더링 배율은 2(144 DPI 가정)다.
"""

# 표준 라이브러리: unittest는 테스트 실행이다.
import unittest

# 내부 모듈: text_layer는 텍스트층 단어·숫자, quality_checks는 신호, enrich는 보강 규칙,
# chunking.run은 대체 글자를 넣은 페이지로 신호를 다시 계산하는 page_flags다.
from parsing import enrich, text_layer
from chunking import run as chunking_run
from parsing.quality_checks import LIMITS, arithmetic_columns, arithmetic_rows, content_findings, inspect_page

MATRIX = [0.5, 0, 0, 0.5, 0, 0]
REGROUP = {"line_overlap_ratio": 0.6, "same_line_gap_ratio": 1.5, "paragraph_gap_ratio": 0.8, "xycut_gap_ratio": 1.0}
TABLE_TEXT_LAYER = {"cell_image_min_coverage": 0.5}


def span(text, x0, y0, x1, y1):
    return {"text": text, "bbox": [x0, y0, x1, y1]}


def native(lines):
    """텍스트층 줄 목록을 page.get_text("dict") 모양으로 만든다. 줄마다 span 하나다."""
    return {"status": "ok", "raw": {"blocks": [{"type": 0, "bbox": [0, 0, 1, 1], "lines": [
        {"bbox": s["bbox"], "spans": [s]} for s in lines]}]}}


def block(index, label, content, box, source="paddleocr_vl"):
    return {"element_id": f"doc:p1:x:{index}", "label": label, "content": content, "source_list_index": index,
            "bbox_pdf_points": box, "bbox_image_pixels": [v * 2 for v in box]}


def record(blocks, lines, raw=None, source="paddleocr_vl"):
    raw = raw or {}
    raw.setdefault("parsing_res_list", [{"block_content": b["content"], "block_bbox": b["bbox_image_pixels"]}
                                        for b in blocks])
    return {"page_id": "doc:p1", "status": "ok", "native": native(lines),
            "geometry": {"rotation_degrees": 0, "cropbox": [0, 0, 600, 800]},
            "render": {"pixel_to_pdf_matrix": MATRIX, "width": 1200, "height": 1600, "dpi": 144},
            "images": {"items": []},
            "parsing": {"source": source, "status": "ok", "blocks": blocks, "raw": {"res": raw}}}


def rules(result):
    return {(f["rule"], f["element_id"]) for f in result["findings"]}


class TextLayerTests(unittest.TestCase):
    def test_numbers_keep_negative_sign_but_not_range_dash(self):
        self.assertEqual(text_layer.numbers("2010-2015 -6.5 1,234 −1.4"), ["2010", "2015", "-6.5", "1234", "-1.4"])

    def test_cut_word_and_missing_table_number_and_column_are_flagged(self):
        # 머리글 단어가 블록 위로 반쯤 나가 있고, 표 출력은 마지막 열(숫자 5개)을 잃었다.
        lines = [span("Elected", 10, 0, 50, 10)]
        lines += [span(f"{a}  {b}  {c}", 10, 20 + 10 * i, 110, 28 + 10 * i) for i, (a, b, c) in enumerate(
            [("1.0", "2.0", "-6.5"), ("1.1", "2.1", "-1.6"), ("1.2", "2.2", "-0.9"), ("1.3", "2.3", "-1.4"),
             ("1.4", "2.4", "-2.0")])]
        html = "<table>" + "".join(f"<tr><td>1.{i}</td><td>2.{i}</td></tr>" for i in range(5)) + "</table>"
        table = block(0, "table", html, [5, 5, 120, 80])
        found = rules(inspect_page(record([table], lines)))
        self.assertIn(("truncated_text_layer_word", table["element_id"]), found)
        self.assertIn(("table_number_mismatch", table["element_id"]), found)

    def test_visual_recall_counts_repeated_words_and_uncovered_lines(self):
        words = " ".join(["Economics"] * 4 + [f"word{i}" for i in range(20)])
        lines = [span(words, 10, 10, 500, 20)] + [span(f"outside {i}", 10, 300 + 12 * i, 80, 308 + 12 * i)
                                                  for i in range(LIMITS["uncovered_text_lines"])]
        # 출력에 Economics가 한 번만 있으면, 단어 종류로는 다 있어도 횟수로는 3개가 빠진다.
        content = " ".join(["Economics"] + [f"word{i}" for i in range(20)])
        figure = block(0, "image", content, [0, 0, 520, 30])
        found = rules(inspect_page(record([figure], lines)))
        self.assertIn(("visual_text_layer_recall", figure["element_id"]), found)
        self.assertIn(("uncovered_text_layer_lines", None), found)

    def test_content_signals_without_text_layer(self):
        latin = " ".join(["text"] * LIMITS["cjk_min_latin_tokens"])
        self.assertIn("cjk_in_latin_block", [r for r, _ in content_findings(latin + " 原始", "image")])
        japanese = "トヨタ技術センター" * 10 + " " + latin
        self.assertNotIn("cjk_in_latin_block", [r for r, _ in content_findings(japanese, "image")])
        run = " | ".join(str(58 + i) for i in range(LIMITS["arithmetic_run_length"]))
        self.assertIn("long_arithmetic_run", [r for r, _ in content_findings(run, "chart")])
        # 생성된 값처럼 같은 차로만 느는 행은 잡고, 연도 머리 행은 정상으로 둔다.
        chart = "Country | 2006 | 2007 | 2008 | 2009 | 2010\nKolumbien | 1500000 | 1600000 | 1700000 | 1800000 | 1900000"
        rows = arithmetic_rows(chart, "chart")
        self.assertEqual([r["row"].split(" |")[0] for r in rows], ["Kolumbien"])
        # 열 방향: 연도 열과 1씩 느는 번호 열은 정상, 같은 차가 5번 이상 이어지는 값 열만 잡는다.
        lines = ["No | Year | Value"] + [f"{i + 1} | {2000 + i} | {3100000 + 100000 * i}" for i in range(6)]
        self.assertEqual([c["column"] for c in arithmetic_columns("\n".join(lines), "chart")], [2])
        table = "<table>" + "".join(f"<tr><td>{v}</td></tr>" for v in (1.0, 2.5, 4.0, 5.5, 7.0)) + "</table>"
        self.assertEqual(len(arithmetic_columns(table, "table")), 1)
        self.assertEqual(arithmetic_columns(table.replace("5.5", "6.0"), "table"), [])


class EnrichTests(unittest.TestCase):
    def test_regroup_splits_far_pieces_on_same_height(self):
        lines = [{"text": "Query box", "box": [0, 0, 100, 20]}, {"text": "User", "box": [600, 0, 660, 20]},
                 {"text": "continues", "box": [0, 22, 100, 42]}]
        groups = enrich.regroup(lines, REGROUP)
        self.assertEqual([g["text"] for g in groups], ["Query box continues", "User"])

    def test_structure_rules_replace_add_and_preserve_text(self):
        chart = block(0, "chart", "ID|Name|Year\n1|Lunar Vinyus|58", [0, 0, 200, 100], "pp_structure_v3")
        table = block(1, "table", "<table><tr><td>Name</td></tr><tr><td>Kim</td></tr></table>", [0, 200, 200, 300],
                      "pp_structure_v3")
        raw = {"overall_ocr_res": {"rec_texts": ["ICBM 1957", "Lunar Flyby", "orphan text"],
                                   "rec_boxes": [[10, 10, 120, 30], [10, 34, 120, 54], [10, 700, 120, 720]]},
               "layout_det_res": {"boxes": [{"label": "image", "score": 0.9, "coordinate": [0, 680, 300, 760]}]},
               "table_res_list": [{"pred_html": table["content"],
                                   "table_ocr_pred": {"rec_texts": ["Name", "Kim", "Age", "Manager"],
                                                      "rec_boxes": [[0, 400, 50, 420]] * 4}}]}
        page = record([chart, table], [], raw, "pp_structure_v3")
        page["native"] = {"status": "empty"}
        config = {"rules": list(enrich.RULES), "regroup": REGROUP,
                  "dropped_layout": {"labels": ["image"], "min_score": 0.5, "match_iou": 0.5},
                  "uncovered_text_layer": {"min_lines": 1}, "table_text_layer": TABLE_TEXT_LAYER}
        rows = {r["rule"]: r for r in enrich.page_rows(page, "p.json", "hash", config)}
        self.assertEqual(rows["region_ocr"]["content"], "ICBM 1957 Lunar Flyby")
        self.assertEqual(rows["dropped_layout"]["block"]["content"], "orphan text")
        # Age와 Manager는 표에 없다. 단어 단위로 비교해 Name·Kim만 표에 있는 것으로 본다.
        self.assertEqual(rows["table_unplaced_ocr"]["block"]["content"], "Age\nManager")
        self.assertEqual(rows["table_unplaced_ocr"]["after_element_id"], table["element_id"])
        self.assertNotIn("uncovered_text_layer", rows)

    def test_ocr_item_counts_as_read_into_table_only_when_its_words_are_adjacent_in_the_table(self):
        # 텍스트층 "2018: Sustainability Meeting"의 단어가 표의 다른 칸에 흩어져만 있으면 표에 들어간 글이 아니다.
        words = [{"text": t, "bbox": box} for t, box in
                 (("2018:", [10, 10, 20, 14]), ("Sustainability", [22, 10, 50, 14]), ("Meeting", [52, 10, 66, 14]))]
        scattered = "<table><tr><td>2018: 9</td><td>Compensation Sustainability</td><td>Governance Meeting</td></tr></table>"
        self.assertFalse(enrich.read_into_table([0, 0, 80, 20], words, scattered))
        self.assertTrue(enrich.read_into_table([0, 0, 80, 20], words, scattered.replace("2018: 9", "2018: Sustainability Meeting")))
        # OCR 상자 하나가 두 칸에 걸치고 칸 글이 두 줄로 감기면, 줄·칸으로 나눈 조각마다 표에서 찾는다.
        wrapped = [{"text": t, "bbox": box} for t, box in
                   (("2018:", [10, 10, 20, 14]), ("Sustainability", [22, 10, 50, 14]), ("Annual", [70, 10, 90, 14]),
                    ("Meeting", [10, 16, 25, 20]), ("report", [70, 16, 85, 20]))]
        two_cells = "<table><tr><td>2018: Sustainability Meeting</td><td>Annual report</td></tr></table>"
        self.assertTrue(enrich.read_into_table([0, 0, 100, 30], wrapped, two_cells))
        # 텍스트층 단어가 스트림 순서로 오른쪽 단어부터 와도, 같은 글자를 두 번 그린 굵은 글씨여도 표에 들어간 글로 본다.
        reversed_order = [{"text": "Revenue", "bbox": [32, 10, 60, 14]}, {"text": "Total", "bbox": [10, 10, 30, 14]}]
        self.assertTrue(enrich.read_into_table([0, 0, 80, 20], reversed_order, "<table><tr><td>Total Revenue</td></tr></table>"))
        bold = [{"text": "Total", "bbox": [10, 10, 30, 14]}, {"text": "Total", "bbox": [10.5, 10, 30.5, 14]},
                {"text": "assets", "bbox": [32, 10, 50, 14]}, {"text": "assets", "bbox": [32.5, 10, 50.5, 14]}]
        self.assertTrue(enrich.read_into_table([0, 0, 80, 20], bold, "<table><tr><td>Total assets</td></tr></table>"))
        # 텍스트층 대조가 칸을 기호로 고친 경우(J→✓)는 기호가 표에 있으면 표에 들어간 글로 본다.
        self.assertTrue(enrich.read_into_table([0, 0, 30, 20], [{"text": "✓", "bbox": [10, 10, 14, 14]}],
                                               "<table><tr><td>✓</td></tr></table>"))

    def test_chunking_reinspects_replaced_content_and_skips_structure_limit_for_derived_tables(self):
        # 모델 한 번의 출력이 상한에 닿은 표는 신호가 붙고, 조각을 이어 붙인 파생 표로 바꾸면 새 글자로 다시 검사해 사라진다.
        rows = "".join("<tr><td>a</td><td>b</td></tr>" for _ in range(LIMITS["table_structure_tokens"] // 4 + 1))
        table = block(0, "table", f"<table>{rows}</table>", [0, 0, 200, 300], "pp_structure_v3")
        page = record([table], [], source="pp_structure_v3")
        page["native"] = {"status": "empty"}
        flags, _ = chunking_run.page_flags(page, {"table_structure_limit"})
        self.assertEqual(flags, {table["element_id"]: {"table_structure_limit"}})
        override = {table["element_id"]: {"content": table["content"],
                                          "source": {"stage": "enrichment", "content_origin": "table_resplit_rerecognized"}}}
        flags, _ = chunking_run.page_flags(page, {"table_structure_limit"}, override)
        self.assertEqual(flags, {})


if __name__ == "__main__":
    unittest.main()
