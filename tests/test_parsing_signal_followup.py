"""남은 신호 수정(docs/planning/PARSING_SIGNAL_FOLLOWUP_PLAN.md)의 경계 조건을 검증한다.

텍스트층 단어 만들기(span 잇기·같은 span 칸), 그림 재현율의 글꼴 하한, 깨진 글 블록의 신호·교체, 반복 머리말·꼬리말 제외를 본다.
모델·파일 없이 테스트 안에서 만든 span과 블록만 쓴다. 실제 실행 결과를 정답처럼 고정하지 않는다.
"""

# 표준 라이브러리: unittest는 테스트 실행이다.
import unittest

# 내부 모듈: text_layer·quality_checks·enrich는 검증 대상, margins는 청킹의 반복 머리말·꼬리말 판정이다.
# test_parsing_enrich의 block·record는 작은 페이지 기록을 만드는 테스트 도우미다.
from chunking.margins import repeated_margin_blocks
from parsing import enrich, text_layer
from parsing.quality_checks import LIMITS, inspect_page
from tests.test_parsing_enrich import REGROUP, TABLE_TEXT_LAYER, block, record

JOIN = LIMITS["span_join_max_gap_em"]
FLOOR = LIMITS["visual_text_layer_min_font_points"]
# 글꼴 하한보다 충분히 큰 보통 글자 크기다(테스트 입력).
BODY = FLOOR * 2
PAGE_HEIGHT = 800


def span(text, x0, x1, top=0, size=BODY):
    return {"text": text, "bbox": [x0, top, x1, top + 10], "size": size}


def page(lines, blocks=(), number=1):
    """줄마다 span 여러 개를 둘 수 있는 페이지 기록이다. lines: [[span, ...], ...]."""
    result = record(list(blocks), [])
    result["page_number"] = number
    result["geometry"]["rotated_page_rect"] = [0, 0, 600, PAGE_HEIGHT]
    result["native"]["raw"]["blocks"] = [{"type": 0, "bbox": [0, 0, 1, 1], "lines": [
        {"bbox": [min(s["bbox"][0] for s in spans), spans[0]["bbox"][1], max(s["bbox"][2] for s in spans),
                  spans[0]["bbox"][3]], "spans": spans} for spans in lines]}]
    return result


class WordTests(unittest.TestCase):
    def test_touching_spans_without_space_form_one_word(self):
        # 작은 대문자: 첫 글자만 큰 글꼴 span이고 나머지가 바로 붙은 span이다.
        size = BODY
        touching = page([[span("S", 10, 16, size=size), span("UMMARY", 16, 50, size=size * 0.8)]])
        apart = page([[span("S", 10, 16, size=size), span("UMMARY", 16 + size * JOIN * 2, 50, size=size * 0.8)]])
        spaced = page([[span("S ", 10, 20, size=size), span("UMMARY", 20, 50, size=size * 0.8)]])
        self.assertEqual([w["text"] for w in text_layer.text_words(touching, JOIN)], ["SUMMARY"])
        self.assertEqual([w["text"] for w in text_layer.text_words(apart, JOIN)], ["S", "UMMARY"])
        self.assertEqual([w["text"] for w in text_layer.text_words(spaced, JOIN)], ["S", "UMMARY"])

    def test_words_in_one_span_are_one_cell_even_when_estimated_gap_is_wide(self):
        # 공백 두 칸이 든 span 하나: 글자 수 비례로 어림하면 단어 사이가 칸 간격보다 넓어 보인다.
        gap = LIMITS["table_cell_gap"]
        one = page([[span("Open  OSD", 0, 9 * gap)]])
        two = page([[span("Open", 0, 4 * gap), span("OSD", 6 * gap, 9 * gap)]])
        for record_, cells in ((one, 1), (two, 2)):
            row = text_layer.group_rows(text_layer.text_words(record_, JOIN), LIMITS["table_row_y_tolerance"])[0]
            self.assertEqual(text_layer.row_cells(row, gap), cells)


class SignalTests(unittest.TestCase):
    def test_visual_recall_ignores_text_below_font_floor(self):
        # 그림 안에 출력에 없는 섬네일 글자가 많아도, 하한 미만 글자는 재현율에 넣지 않는다.
        thumbnail = [[span(" ".join(f"tiny{i}" for i in range(LIMITS["visual_text_layer_min_words"] * 2)),
                           10, 300, top=50, size=FLOOR / 2)]]
        legible = [[span(" ".join(f"word{i}" for i in range(LIMITS["visual_text_layer_min_words"])), 10, 300, top=10)]]
        content = " ".join(f"word{i}" for i in range(LIMITS["visual_text_layer_min_words"]))
        figure = block(0, "image", content, [0, 0, 400, 100])
        rules = {f["rule"] for f in inspect_page(page(legible + thumbnail, [figure]))["findings"]}
        self.assertNotIn("visual_text_layer_recall", rules)
        large = [[{**thumbnail[0][0], "size": BODY}]]
        rules = {f["rule"] for f in inspect_page(page(legible + large, [figure]))["findings"]}
        self.assertIn("visual_text_layer_recall", rules)


class TextBlockTests(unittest.TestCase):
    CONFIG = {"rules": ["text_layer_text"], "regroup": REGROUP,
              "dropped_layout": {"labels": ["image"], "min_score": 0.5, "match_iou": 0.5},
              "uncovered_text_layer": {"min_lines": 100}, "table_text_layer": TABLE_TEXT_LAYER}
    LINE = "during his term of service as Director"

    def test_broken_text_block_is_flagged_and_replaced_with_text_layer(self):
        note = block(0, "text", "No une t.", [0, 0, 400, 30])
        rec = page([[span(self.LINE, 10, 300, top=10)]], [note])
        rules = {f["rule"] for f in inspect_page(rec)["findings"]}
        self.assertIn("text_block_text_layer_recall", rules)
        rows = enrich.page_rows(rec, "p.json", "hash", self.CONFIG)
        self.assertEqual([(r["rule"], r["content"]) for r in rows], [("text_layer_text", self.LINE)])

    def test_readable_block_and_formula_are_not_replaced(self):
        readable = block(0, "text", self.LINE, [0, 0, 400, 30])
        formula = block(0, "formula", "\\sigma", [0, 0, 400, 30])
        for target in (readable, formula):
            rows = enrich.page_rows(page([[span(self.LINE, 10, 300, top=10)]], [target]), "p.json", "hash", self.CONFIG)
            self.assertEqual(rows, [])


class MarginTests(unittest.TestCase):
    SETTINGS = {"margin_ratio": 0.05, "min_pages": 2, "min_line_share": 0.5}

    def pages(self):
        top = PAGE_HEIGHT * self.SETTINGS["margin_ratio"] / 2
        result = []
        for number in (1, 2, 3):
            tab = block(0, "text", "Message from the President", [0, 0, 200, top])
            unique = block(1, "text", f"Page {number} banner", [300, 0, 500, top])
            # 여백 밖 제목이다. 같은 글이 다른 페이지 여백 목차에도 있어도 빼지 않는다.
            title = block(2, "paragraph_title", "Corporate Governance", [0, 100, 200, 120])
            for item in (tab, unique, title):
                item["element_id"] = f"doc:p{number}:x:{item['source_list_index']}"
            lines = [[span("Message from the President", 0, 200, top=0)], [span(f"Page {number} banner", 300, 500, top=0)],
                     [span("Corporate Governance", 0, 200, top=105)]]
            result.append(page(lines, [tab, unique, title], number))
        return result

    def test_only_margin_blocks_repeated_on_other_pages_are_found(self):
        found = repeated_margin_blocks(self.pages(), self.SETTINGS)
        self.assertEqual(sorted(found), ["doc:p1:x:0", "doc:p2:x:0", "doc:p3:x:0"])

    def test_too_few_other_pages_is_not_repeated(self):
        found = repeated_margin_blocks(self.pages()[:2], self.SETTINGS)
        self.assertEqual(found, {})


if __name__ == "__main__":
    unittest.main()
