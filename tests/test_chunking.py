"""구조 기반 청킹의 경계 조건을 검증한다.

토크나이저 다운로드 없이 단어 수 기반 모의 측정기를 쓴다. 실제 토큰 수가 아니라 분할 규칙을 검사한다.
페이지 JSON·파싱 실행 폴더는 테스트 안에서 만들고, 실제 결과 경로·개수를 고정하지 않는다.
"""

# 표준 라이브러리: copy는 설정 변형, json은 결과 JSONL 읽기·쓰기, Path·tempfile은 임시 실행 폴더,
# unittest·mock은 테스트와 측정기 대체다.
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

# 내부 모듈: common은 JSON·해시, chunking은 표 변환·페이지 청킹·실행 진입점이다.
from common.files import digest, file_hash, read_json, write_json
from chunking.structure import build_page_chunks
from chunking.tables import HEADER_RULES, html_table_rows, pipe_table_rows

# 모의 측정기의 끝 토큰 수다. 실제 Qwen 토크나이저도 문서 입력 끝에 토큰 하나를 붙인다.
FAKE_SPECIAL_TOKENS = 1


class WordCounter:
    """공백 단위 단어 수 + 끝 토큰을 토큰 수로 본다. 분할 규칙만 확인하려는 모의 객체다."""

    model_position_limit = None
    record = {"repo_id": "synthetic", "revision": "synthetic", "weights_downloaded": False}

    def count(self, text):
        return len(text.split()) + FAKE_SPECIAL_TOKENS

    def split(self, text, limit):
        words = text.split()
        size = max(1, limit - FAKE_SPECIAL_TOKENS)
        return [" ".join(words[i:i + size]) for i in range(0, len(words), size)]


def settings(max_tokens=50, overlap_tokens=0, **rules):
    """새 규칙(C-08·C-09·C-12·C-14)은 기본으로 꺼 두고, 그 규칙을 보는 테스트만 rules로 켠다."""
    return {"max_tokens": max_tokens, "overlap_tokens": overlap_tokens, "caption_max_gap_points": 20,
            "table_header_rows_without_th": 1,
            "table_header_rules": rules.get("table_header_rules", []),
            "caption_min_horizontal_overlap": rules.get("caption_min_horizontal_overlap", 0.0),
            "title_rules": {"stack_unused_same_level": rules.get("stack", False), "reanchor": rules.get("reanchor", False),
                            "column_overlap_ratio": 0.5, "vertical_margin_points": 2},
            "kind_markers": {"table": "[Table]", "chart": "[Chart]", "visual": "[Figure]", "caption": "Caption:"},
            "labels": {"title_levels": [["doc_title"], ["paragraph_title"]], "text": ["text"],
                       "table": ["table"], "chart": ["chart"], "visual": ["image"], "caption": ["figure_title"],
                       "excluded": ["header", "number"]}}


def block(index, label, content, top=0, bottom=10, left=0, right=100):
    return {"element_id": f"doc:p1:vl:{index}", "label": label, "content": content,
            "bbox_pdf_points": [left, top, right, bottom], "bbox_image_pixels": [left * 2, top * 2, right * 2, bottom * 2]}


def page(blocks, status="ok"):
    return {"page_id": "doc:p1", "document_id": "doc", "document_name": "synthetic", "page_number": 1,
            "status": status, "parsing": {"status": status, "blocks": blocks}}


class TableTests(unittest.TestCase):
    def test_merged_cells_and_two_header_rows_keep_value_meaning(self):
        html = ("<table><tr><th rowspan='2'>Item</th><th colspan='2'>Year ended</th></tr>"
                "<tr><th>2018</th><th>2017</th></tr>"
                "<tr><td>Sales</td><td>32</td><td></td></tr><tr><td><img src='a.jpg'></td><td>1</td><td>2</td></tr></table>")
        rows = html_table_rows(html, header_rows_without_th=1)
        self.assertTrue(rows.ok)
        self.assertEqual(rows.headers, ["Item", "Year ended / 2018", "Year ended / 2017"])
        # 빈 칸은 0으로 바꾸지 않고 쌍을 만들지 않는다. 그림 칸은 존재만 표시한다.
        self.assertEqual(rows.row_texts()[0], "Item: Sales; Year ended / 2018: 32")
        self.assertEqual((rows.empty_cells, rows.image_cells), (1, 1))

    def test_table_without_th_uses_configured_header_rows(self):
        rows = html_table_rows("<table><tr><td>Name</td><td>Age</td></tr><tr><td>Kim</td><td>40</td></tr>",
                               header_rows_without_th=1)
        self.assertEqual(rows.row_texts(), ["Name: Kim; Age: 40"])

    def test_header_text_of_column_without_values_is_kept(self):
        # 첫 행의 빈 칸이 세 행을 덮어 rowspan 규칙이 본문 두 행까지 머리글로 본다. 오른쪽 열은 값이 없다.
        html = ("<table><tr><td rowspan='3'></td><td>Topic</td><td>Note</td></tr>"
                "<tr><td>2018</td><td>fellow system</td></tr><tr><td>2019</td><td>new grade</td></tr>"
                "<tr><td>2020</td><td>merged roles</td><td></td></tr></table>")
        rows = html_table_rows(html, 1, ["rowspan"])
        self.assertEqual(rows.headers[2], "Note / fellow system / new grade")
        self.assertEqual(rows.row_texts(), ["2020; Topic / 2018 / 2019: merged roles", "Note / fellow system / new grade"])
        # 모든 열에 값이 있는 표는 줄이 늘지 않는다.
        self.assertEqual(html_table_rows("<table><tr><td>A</td></tr><tr><td>1</td></tr></table>", 1).row_texts(), ["A: 1"])

    def test_pipe_table_and_non_table_text(self):
        rows = pipe_table_rows("Year | Value\n---|---\n2018 | 5")
        self.assertEqual(rows.row_texts(), ["Year: 2018; Value: 5"])
        self.assertFalse(pipe_table_rows("plain chart description").ok)


class StructureTests(unittest.TestCase):
    def test_headings_captions_exclusions_and_block_coverage(self):
        blocks = [block(0, "header", "Running header"), block(1, "doc_title", "Annual Report"),
                  block(2, "paragraph_title", "Risk"), block(3, "text", "Risk text."),
                  block(4, "text", ""), block(5, "figure_title", "Figure 1", top=100, bottom=105),
                  block(6, "image", "chart words", top=106, bottom=200),
                  block(7, "paragraph_title", "Outlook"), block(8, "custom_label", "Outlook text."),
                  block(9, "figure_title", "Far caption", top=900, bottom=905)]
        chunks, excluded, stats = build_page_chunks(page(blocks), settings(), WordCounter(), {}, "vl")
        reasons = {e["element_id"]: e["reason"] for e in excluded}
        self.assertEqual(reasons, {"doc:p1:vl:0": "excluded_label", "doc:p1:vl:4": "empty_content"})
        texts = {c["kind"]: c for c in chunks}
        self.assertTrue(chunks[0]["text"].startswith("Annual Report > Risk\n\nRisk text."))
        self.assertEqual(texts["visual"]["caption_element_ids"], ["doc:p1:vl:5"])
        self.assertIn("Caption: Figure 1", texts["visual"]["text"])
        # 대상과 멀리 떨어진 캡션은 본문으로 남고, 상위 제목은 유지된 채 하위 제목만 바뀐다.
        self.assertEqual(stats["captions_as_text"], 1)
        self.assertEqual(chunks[-1]["heading"], "Annual Report > Outlook")
        self.assertEqual(stats["unmapped_labels"], {"custom_label": 1})
        covered = ({e for c in chunks for e in c["element_ids"] + c["heading_element_ids"]}
                   | set(reasons))
        self.assertEqual(covered, {b["element_id"] for b in blocks})
        self.assertEqual(len({c["chunk_id"] for c in chunks}), len(chunks))

    def test_long_text_splits_by_sentence_then_token_boundary_without_exceeding_limit(self):
        sentence = "word " * 8
        long_sentence = "x " * 40
        blocks = [block(0, "text", f"{sentence.strip()}. {sentence.strip()}. {long_sentence.strip()}")]
        chunks, _, stats = build_page_chunks(page(blocks), settings(max_tokens=20), WordCounter(), {}, "vl")
        self.assertGreater(len(chunks), 2)
        self.assertTrue(all(c["token_count"] <= 20 for c in chunks))
        self.assertGreater(stats["hard_splits"], 0)
        self.assertTrue(any("hard_split" in c["flags"] for c in chunks))
        self.assertEqual([c["split"]["index"] for c in chunks], list(range(len(chunks))))

    def test_table_rows_split_with_repeated_header_and_newlines(self):
        rows = "".join(f"<tr><td>r{i}</td><td>{i}</td></tr>" for i in range(12))
        blocks = [block(0, "paragraph_title", "Data"), block(1, "table", f"<table><tr><td>Name</td><td>Value</td></tr>{rows}</table>")]
        chunks, _, _ = build_page_chunks(page(blocks), settings(max_tokens=20), WordCounter(), {}, "vl")
        tables = [c for c in chunks if c["kind"] == "table"]
        self.assertGreater(len(tables), 1)
        for chunk in tables:
            self.assertTrue(chunk["text"].startswith("Data\n[Table]\n\n"))
            # 행 하나가 한 줄이고, 행마다 열 제목이 붙어 조각만 봐도 값의 의미가 남는다.
            lines = chunk["text"].split("\n\n", 1)[1].split("\n")
            self.assertEqual(len(lines), chunk["table"]["piece_rows"])
            self.assertTrue(all(line.startswith("Name: r") and "; Value: " in line for line in lines))
            self.assertEqual(chunk["table"]["source_content"].count("<tr>"), 13)

    def test_overlap_repeats_tail_but_not_whole_chunk(self):
        text = " ".join(f"Sentence number {i} ends here." for i in range(10))
        chunks, _, _ = build_page_chunks(page([block(0, "text", text)]), settings(max_tokens=16, overlap_tokens=6),
                                         WordCounter(), {}, "vl")
        self.assertGreater(len(chunks), 1)
        for before, after in zip(chunks, chunks[1:]):
            last = before["text"].split(". ")[-1]
            self.assertIn(last.rstrip("."), after["text"])
            self.assertNotEqual(before["text"], after["text"])

    def test_flags_follow_blocks_and_failed_page_is_excluded_as_a_whole(self):
        blocks = [block(0, "text", "repeated repeated repeated")]
        chunks, _, _ = build_page_chunks(page(blocks), settings(), WordCounter(),
                                         {"doc:p1:vl:0": {"dominant_token"}}, "vl")
        self.assertEqual(chunks[0]["flags"], ["dominant_token"])
        chunks, excluded, _ = build_page_chunks(page(blocks, status="failed"), settings(), WordCounter(), {}, "vl")
        self.assertEqual(chunks, [])
        self.assertTrue(excluded[0]["reason"].startswith("page_not_parsed"))

    def test_title_without_following_content_is_kept_and_flagged(self):
        blocks = [block(0, "paragraph_title", "Mission"), block(1, "paragraph_title", "Vision"),
                  block(2, "text", "Vision text.")]
        chunks, _, stats = build_page_chunks(page(blocks), settings(), WordCounter(), {}, "vl")
        self.assertEqual(stats["title_only_chunks"], 1)
        self.assertEqual([c["text"] for c in chunks if "title_only" in c["flags"]], ["Mission"])


class RuleTests(unittest.TestCase):
    """2026-11-15에 더한 청킹 규칙의 경계 조건이다. 입력은 테스트 안에서 만든 작은 페이지다."""

    def build(self, blocks, **rules):
        return build_page_chunks(page(blocks), settings(**rules), WordCounter(), {}, "vl")

    def test_header_rules_extend_rowspan_empty_and_year_rows_but_keep_data(self):
        rowspan = ("<table><tr><td rowspan='2'>Name</td><td colspan='2'>Score</td></tr>"
                   "<tr><td>A</td><td>B</td></tr><tr><td>x</td><td>1</td><td>2</td></tr></table>")
        table = html_table_rows(rowspan, 1, ["rowspan"])
        self.assertEqual(table.headers, ["Name", "Score / A", "Score / B"])
        self.assertEqual(table.rows, [["x", "1", "2"]])
        years = ("<table><tr><td></td><td colspan='2'>Year ended</td></tr><tr><td></td><td>2018</td><td>2017</td></tr>"
                 "<tr><td>EPS</td><td>7.93</td><td>8.16</td></tr></table>")
        self.assertEqual(html_table_rows(years, 1, ["year_row"]).headers, ["", "Year ended / 2018", "Year ended / 2017"])
        empty = "<table><tr><td></td><td></td></tr><tr><td>Name</td><td>Age</td></tr><tr><td>Kim</td><td>50</td></tr></table>"
        self.assertEqual(html_table_rows(empty, 1, ["empty_header"]).headers, ["Name", "Age"])
        # 연도가 하나뿐인 데이터 행은 머리글이 되지 않는다. 마지막 행은 규칙이 늘려도 데이터로 남는다.
        data = "<table><tr><td>Item</td><td>Year</td></tr><tr><td>Launch</td><td>2019</td></tr></table>"
        self.assertEqual(html_table_rows(data, 1, list(HEADER_RULES)).rows, [["Launch", "2019"]])

    def test_caption_attaches_only_to_horizontally_overlapping_target(self):
        blocks = [block(0, "table", "<table><tr><td>a</td></tr><tr><td>1</td></tr></table>", 0, 50, 0, 100),
                  block(1, "table", "<table><tr><td>b</td></tr><tr><td>2</td></tr></table>", 70, 120, 200, 300),
                  block(2, "figure_title", "Table 2", 55, 65, 200, 300)]
        chunks, _, _ = self.build(blocks, caption_min_horizontal_overlap=0.5)
        captioned = [c for c in chunks if c["caption_element_ids"]]
        self.assertEqual([c["element_ids"][0] for c in captioned], ["doc:p1:vl:1"])

    def test_unused_same_level_titles_stack_and_reset_after_content(self):
        blocks = [block(0, "paragraph_title", "Chapter 2", 0, 10), block(1, "paragraph_title", "2.1 Remote", 12, 20),
                  block(2, "text", "body one", 22, 30), block(3, "paragraph_title", "2.2 Menu", 32, 40),
                  block(4, "text", "body two", 42, 50)]
        chunks, _, stats = self.build(blocks, stack=True)
        self.assertEqual([c["heading"] for c in chunks], ["Chapter 2 > 2.1 Remote", "2.2 Menu"])
        self.assertEqual(stats["title_only_chunks"], 0)

    def test_reanchor_moves_title_before_its_own_body_and_after_upper_blocks(self):
        # R1: 제목이 같은 열의 자기 본문 뒤에 왔다. R2: 다른 열 위쪽 블록 앞에 끼어들었다.
        r1 = [block(0, "text", "body", 30, 40), block(1, "paragraph_title", "Head", 10, 20)]
        chunks, _, stats = self.build(r1, reanchor=True)
        self.assertEqual(chunks[0]["heading"], "Head")
        self.assertEqual(stats["titles_reanchored"][0]["rule"], "R1")
        r2 = [block(0, "paragraph_title", "Left", 100, 110, 0, 100), block(1, "text", "upper right", 10, 20, 200, 300),
              block(2, "text", "left body", 120, 130, 0, 100)]
        chunks, _, stats = self.build(r2, reanchor=True)
        self.assertEqual({c["text"].split("\n")[-1]: c["heading"] for c in chunks},
                         {"upper right": None, "left body": "Left"})
        # 뒤에 같은 열 아래 블록이 없으면(열 바닥 제목의 본문이 다음 열에서 이어짐) 옮기지 않는다.
        normal = [block(0, "paragraph_title", "Bottom", 100, 110, 0, 100), block(1, "text", "next column", 10, 20, 200, 300)]
        self.assertEqual(self.build(normal, reanchor=True)[2]["titles_reanchored"], [])


class RunTests(unittest.TestCase):
    def make_inputs(self, root):
        """파싱 실행 폴더 하나와 청킹 설정을 임시 폴더에 만든다."""
        run = root / "parsing_vl_run"; doc_id = digest("synthetic".encode("utf-8"))
        (run / "documents" / doc_id).mkdir(parents=True)
        write_json(run / "run.json", {"schema_version": "project.parsing.v1", "parser": "vl"})
        record = page([block(0, "paragraph_title", "Title"), block(1, "text", "Body text.")])
        record.update(page_id=f"{doc_id}:p1", document_id=doc_id)
        for item in record["parsing"]["blocks"]:
            item["element_id"] = item["element_id"].replace("doc:", f"{doc_id}:")
            item["content"] = item["content"]
        record["parsing"]["raw"] = {"res": {"parsing_res_list": [
            {"block_content": b["content"], "block_bbox": b["bbox_image_pixels"]} for b in record["parsing"]["blocks"]]}}
        for index, item in enumerate(record["parsing"]["blocks"]):
            item["source_list_index"] = index
        record["render"] = {"pixel_to_pdf_matrix": [0.5, 0, 0, 0.5, 0, 0], "width": 1000, "height": 1000}
        write_json(run / "documents" / doc_id / "page_00001.json", record)
        write_json(root / "selection.json", {"page_numbering": "pdf_viewer_1_based",
                                             "documents": [{"document_name": "synthetic", "page_numbers": [1, 2]}]})
        config = {"schema_version": "project.chunking.v1", "input_runs": [str(run)], "rerecognition_runs": [],
                  "enrichment_runs": [],
                  "selection": "selection.json",
                  "output_root": "out", "tokenizer": {"repo_id": "synthetic", "revision": "synthetic",
                  "tokenizer_file": "tokenizer.json", "model_config_file": "config.json", "add_special_tokens": True},
                  "flag_rules": ["dominant_token"],
                  "repeated_margin": {"margin_ratio": 0.05, "min_pages": 2, "min_line_share": 0.5},
                  **copy.deepcopy(settings())}
        write_json(root / "chunking.json", config)
        return run

    def test_run_writes_new_folder_and_reports_missing_page_without_touching_input(self):
        from chunking.run import main
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); run = self.make_inputs(root)
            before = {p: file_hash(p) for p in run.rglob("*") if p.is_file()}
            with patch("chunking.tokens.TokenCounter", return_value=WordCounter()):
                self.assertEqual(main(["--config", str(root / "chunking.json")]), 1)
            self.assertEqual(before, {p: file_hash(p) for p in run.rglob("*") if p.is_file()})
            output = next((root / "out").glob("chunking_vl_*"))
            summary = read_json(output / "summary.json")
            # 선정 목록의 2페이지가 입력에 없으므로 숨기지 않고 문제로 보고한다.
            self.assertEqual(summary["status"], "completed_with_problems")
            self.assertEqual(summary["pages"]["missing"], [{"document_name": "synthetic", "page_number": 2}])
            self.assertEqual(summary["blocks"]["unassigned"], [])
            lines = (output / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), summary["chunks"]["total"])
            self.assertEqual(read_json(output / "run.json")["tokenizer"]["weights_downloaded"], False)

    def write_rerecognition(self, root, run, statuses):
        """입력 실행 run.json 해시를 가진 재인식 결과 폴더를 만든다. statuses는 {블록 번호: 상태}다."""
        folder = root / "rerecognition_vl_fixture"; folder.mkdir()
        write_json(folder / "run.json", {"input_run_json_sha256": file_hash(run / "run.json")})
        page_path = next((run / "documents").glob("*/page_00001.json"))
        record = read_json(page_path)
        rows = []
        for index, status in statuses.items():
            block_data = record["parsing"]["blocks"][index]
            accepted = status == "accepted"
            rows.append({"element_id": block_data["element_id"], "label": block_data["label"], "status": status,
                         "page_json": page_path.relative_to(run).as_posix(), "page_json_sha256": file_hash(page_path),
                         "original": {"content_sha256": digest(block_data["content"].encode("utf-8"))},
                         "attempts": [{"dpi": 576, "accepted": accepted}],
                         "content": "Recovered sentence." if accepted else None,
                         "content_sha256": digest(b"Recovered sentence.") if accepted else None})
        (folder / "blocks.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        config = read_json(root / "chunking.json"); (root / "chunking.json").unlink()
        write_json(root / "chunking.json", {**config, "rerecognition_runs": [str(folder)]})
        return folder, page_path

    def run_chunking(self, root):
        from chunking.run import main
        with patch("chunking.tokens.TokenCounter", return_value=WordCounter()):
            code = main(["--config", str(root / "chunking.json")])
        output = next((root / "out").glob("chunking_vl_*"))
        chunks = [json.loads(line) for line in
                  (output / "chunks.jsonl").read_text(encoding="utf-8").splitlines()]
        excluded = [json.loads(line) for line in
                    (output / "excluded.jsonl").read_text(encoding="utf-8").splitlines()]
        return code, chunks, excluded, read_json(output / "summary.json")

    def test_accepted_rerecognition_replaces_text_and_records_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); run = self.make_inputs(root)
            before = {p: file_hash(p) for p in run.rglob("*") if p.is_file()}
            self.write_rerecognition(root, run, {1: "accepted"})
            _, chunks, _, summary = self.run_chunking(root)
            body = next(c for c in chunks if c["kind"] == "text" and "Recovered sentence." in c["text"])
            self.assertNotIn("Body text.", body["text"])
            source = next(b for b in body["blocks"] if b["content_source"] == "rerecognition")
            self.assertEqual(source["rerecognition"]["dpi"], 576)
            self.assertEqual(summary["rerecognition"]["replaced"], 1)
            self.assertEqual(summary["blocks"]["unassigned"], [])
            # 원래 페이지 JSON은 바꾸지 않는다.
            self.assertEqual(before, {p: file_hash(p) for p in run.rglob("*") if p.is_file()})

    def test_unrecovered_block_is_excluded_with_reason_not_dropped(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); run = self.make_inputs(root)
            self.write_rerecognition(root, run, {1: "unresolved"})
            _, chunks, excluded, summary = self.run_chunking(root)
            self.assertFalse(any("Body text." in c["text"] for c in chunks))
            item = next(e for e in excluded if e["reason"] == "generation_limit_unrecovered")
            self.assertEqual(item["rerecognition"]["status"], "unresolved")
            self.assertEqual(summary["rerecognition"]["excluded"], 1)
            self.assertEqual(summary["blocks"]["unassigned"], [])

    def test_rerecognition_of_other_run_or_changed_page_is_not_applied(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); run = self.make_inputs(root)
            folder, page_path = self.write_rerecognition(root, run, {1: "accepted"})
            # 다른 실행의 결과(run.json 해시 불일치)는 적용하지 않는다.
            (folder / "run.json").unlink(); write_json(folder / "run.json", {"input_run_json_sha256": "0" * 64})
            _, chunks, _, summary = self.run_chunking(root)
            self.assertIsNone(summary["rerecognition"])
            self.assertTrue(any("Body text." in c["text"] for c in chunks))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); run = self.make_inputs(root)
            _, page_path = self.write_rerecognition(root, run, {1: "accepted"})
            # 재인식 이후 페이지 JSON이 바뀌면 거부한다.
            record = read_json(page_path); page_path.unlink(); record["status"] = "ok"; record["note"] = "changed"
            write_json(page_path, record)
            from chunking.run import main
            with patch("chunking.tokens.TokenCounter", return_value=WordCounter()):
                with self.assertRaises(SystemExit) as raised:
                    main(["--config", str(root / "chunking.json")])
            self.assertEqual(raised.exception.code, 2)

    def test_check_creates_nothing(self):
        from chunking.run import main
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); self.make_inputs(root)
            with patch("chunking.tokens.TokenCounter") as counter:
                self.assertEqual(main(["--config", str(root / "chunking.json"), "--check"]), 0)
            counter.assert_not_called()
            self.assertFalse((root / "out").exists())


if __name__ == "__main__":
    unittest.main()
