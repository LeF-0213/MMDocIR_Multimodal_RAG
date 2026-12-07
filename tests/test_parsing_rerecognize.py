"""재인식(parsing/rerecognize.py)의 대상 선택·채택·거부·건너뛰기·타일 경계를 검증한다.

모델은 호출마다 정해 둔 글자를 돌려주는 모의 객체로 바꾸고, 토큰 수는 테스트 안에서 만든
단어 단위 tokenizer.json으로 센다. 실제 PaddleOCR-VL 가중치·출력은 쓰지 않는다.
실행 폴더·원본 PDF·설정은 임시 폴더에 만들며 실제 결과 경로·해시·개수를 고정하지 않는다.
"""

# 표준 라이브러리: json은 결과 JSONL 읽기, Path·tempfile은 임시 실행 폴더, SimpleNamespace는 모의 결과,
# patch는 모델 로딩 교체, unittest는 테스트 구성을 맡는다.
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

# 외부 라이브러리: pymupdf는 원본 PDF 사본, tokenizers는 단어 단위 모의 tokenizer.json을 만든다.
import pymupdf
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import Whitespace

# 내부 모듈: common은 해시·JSON, rerecognize는 검증 대상, quality_checks는 반복 신호의 최소 단어 수다.
from common.files import digest, file_hash, read_json, write_json
from parsing import rerecognize
from parsing.quality_checks import LIMITS

# 테스트용 최대 생성 길이다. 실제 모델 한도와 무관하게 작게 잡되, 반복 신호를 계산하는 최소 단어 수
# (quality_checks.LIMITS["minimum_tokens"])보다 크게 둬서 한도 전에 끝난 반복 출력도 만들 수 있게 한다.
LIMIT = LIMITS["minimum_tokens"] * 2
DOCUMENT = "fixture-document"
WORDS = ("loop", "real", "text", "table", "cell", "short", "answer", "body")


def write_tokenizer(path: Path):
    """공백으로 단어를 나누고 단어 하나를 토큰 하나로 세는 tokenizer.json이다."""
    vocab = {"[UNK]": 0, **{word: i + 1 for i, word in enumerate(WORDS)}}
    tokenizer = Tokenizer(WordLevel(vocab, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = Whitespace()
    tokenizer.save(str(path))


def repeated(word: str, count: int) -> str:
    return " ".join([word] * count)


class Fixture:
    """한 페이지 VL 실행: 한도에 닿은 image·table 블록과 정상 text 블록을 담는다."""

    def __init__(self, root: Path):
        self.root = root
        self.run = root / "runs" / "parsing_vl_fixture"
        doc_id = digest(DOCUMENT.encode("utf-8"))
        self.doc = self.run / "documents" / doc_id
        self.doc.mkdir(parents=True)
        with pymupdf.open() as document:
            document.new_page().insert_text((20, 30), "real text body")
            (self.doc / "source.pdf").write_bytes(document.tobytes())
        write_json(self.run / "run.json", {"parser": "vl"})
        write_json(self.run / "selection.json", {"page_numbering": "pdf_viewer_1_based",
                                                 "documents": [{"document_name": DOCUMENT, "page_numbers": [1]}]})
        page_id = f"{doc_id}:p1"

        def block(index, label, content):
            return {"element_id": f"{page_id}:vl:{index}", "label": label, "content": content,
                    "bbox_pdf_points": [10, 10, 200, 60], "bbox_image_pixels": [20, 20, 400, 120]}

        self.page = self.doc / "page_00001.json"
        write_json(self.page, {
            "page_id": page_id, "document_id": doc_id, "document_name": DOCUMENT, "page_number": 1,
            "page_index": 0, "source_sha256": file_hash(self.doc / "source.pdf"),
            "parsing": {"blocks": [block(0, "image", repeated("loop", LIMIT)),
                                   block(1, "text", "short answer"),
                                   block(2, "table", repeated("cell", LIMIT))]}})
        self.model_dir = root / "model"
        self.model_dir.mkdir()
        write_tokenizer(self.model_dir / "tokenizer.json")
        self.output = root / "outputs"
        self.config = root / "config.json"
        write_json(self.config, {
            "schema_version": rerecognize.CONFIG_SCHEMA, "input_run": str(self.run), "output_root": str(self.output),
            "model": {"model_name": "fixture-model", "model_dir": str(self.model_dir), "device": "cpu"},
            "generation_limit_tokens": LIMIT, "limit_margin_tokens": 0, "max_new_tokens": LIMIT,
            "min_pixels": 1, "max_pixels": 10_000_000, "channel_order": "bgr",
            "targets": ["generation_limit"],
            "attempts": {"default": [{"prompt": "OCR:", "dpi": 72}, {"prompt": "OCR:", "dpi": 144}], "by_label": {}},
            "prompts": {"default": "OCR:", "by_label": {"chart": "Chart Recognition:"}},
            "expand": {"margin_points": 2},
            "raster": {"min_ratio": 1.2, "max_render_dpi": 576, "max_effective_ratio": 2.0, "min_coverage": 0.5},
            "tiles": {"labels": ["image"], "size_points": 120, "overlap_ratio": 0.2, "dpi": 72,
                      "min_ink_ratio": 0.01, "ink_threshold": 200, "max_split_depth": 1},
            "unsupported_labels": ["table"],
            "rejection_rules": ["dominant_token", "repeated_trigrams", "long_number_sequence", "output_length"],
            "table_number_recall": {"min_recall": 0.5},
            "arithmetic_sequence_rows": {"labels": ["chart"], "attempts": [{"engine": "text_ocr", "dpi": 72}]},
            "text_ocr": {"model_root": str(root / "ocr_models"), "text_detection_model_name": "fixture-det",
                         "text_recognition_model_name": "fixture-rec", "use_textline_orientation": False,
                         "textline_orientation_model_name": "fixture-ori", "textline_orientation_rule": "library_default",
                         "cpu_threads": 1,
                         "regroup": {"line_overlap_ratio": 0.6, "same_line_gap_ratio": 1.5,
                                     "paragraph_gap_ratio": 0.8, "xycut_gap_ratio": 1.0}}})

    def run_with(self, outputs: list[str]):
        """모델이 호출 순서대로 outputs를 돌려준다. 받은 입력 배열도 기록한다."""
        calls = []

        def predict(inputs, **kwargs):
            calls.append({"image": inputs[0]["image"], "query": inputs[0]["query"], **kwargs})
            return iter([{"result": outputs[len(calls) - 1]}])

        with patch.object(rerecognize, "load_model", return_value=SimpleNamespace(predict=predict)):
            code = rerecognize.main(["--config", str(self.config)])
        folder = next(self.output.glob("rerecognition_vl_*"))
        rows = [json.loads(line) for line in (folder / "blocks.jsonl").read_text(encoding="utf-8").splitlines()]
        return code, calls, rows, folder


class RerecognizeTests(unittest.TestCase):
    def test_second_resolution_is_accepted_and_input_run_is_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory))
            before = {p: file_hash(p) for p in fixture.run.rglob("*") if p.is_file()}
            code, calls, rows, folder = fixture.run_with([repeated("loop", LIMIT), "real text body"])
            self.assertEqual(code, 0)
            # 정상 text 블록은 대상이 아니고, 표는 전처리를 재현하지 않으므로 모델에 넣지 않는다.
            by_label = {row["label"]: row for row in rows}
            self.assertEqual(set(by_label), {"image", "table"})
            self.assertEqual(by_label["table"]["status"], rerecognize.SKIPPED)
            image = by_label["image"]
            self.assertEqual(image["status"], rerecognize.ACCEPTED)
            self.assertEqual(image["content"], "real text body")
            # 첫 DPI는 한도에 닿아 거부, 두 번째 DPI를 채택한다. 두 번째 입력이 더 크다.
            self.assertEqual([a["accepted"] for a in image["attempts"]], [False, True])
            self.assertFalse(image["attempts"][0]["ended_before_limit"])
            self.assertGreater(calls[1]["image"].shape[1], calls[0]["image"].shape[1])
            self.assertEqual(calls[0]["query"], "OCR:")
            self.assertEqual(calls[0]["max_new_tokens"], LIMIT)
            self.assertTrue((folder / image["attempts"][1]["crop"]).is_file())
            self.assertEqual(read_json(folder / "summary.json")["accepted"], 1)
            self.assertEqual(before, {p: file_hash(p) for p in fixture.run.rglob("*") if p.is_file()})

    def test_text_ocr_is_last_attempt_for_chart_that_loops(self):
        # 차트 프롬프트가 한도까지 반복하면 PP-OCR로 인쇄된 글자를 읽어 채택한다(P-04). PP-OCR 모델은 모의 객체다.
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory))
            page = read_json(fixture.page)
            page["parsing"]["blocks"][0]["label"] = "chart"
            fixture.page.unlink()
            write_json(fixture.page, page)
            config = read_json(fixture.config)
            config["attempts"]["by_label"] = {"chart": [{"prompt": "Chart Recognition:", "dpi": 72},
                                                        {"engine": "text_ocr", "dpi": 72}]}
            fixture.config.unlink()
            write_json(fixture.config, config)
            seen = []

            def ocr_predict(image):
                seen.append(image.shape)
                return iter([{"rec_texts": ["real text", "body"], "rec_boxes": [[0, 0, 40, 10], [0, 12, 40, 22]]}])

            with patch.object(rerecognize, "load_text_ocr", return_value=SimpleNamespace(predict=ocr_predict)):
                code, calls, rows, _ = fixture.run_with([repeated("loop", LIMIT)])
            chart = next(row for row in rows if row["label"] == "chart")
            self.assertEqual(chart["status"], rerecognize.ACCEPTED)
            self.assertEqual(chart["accepted_engine"], "text_ocr")
            self.assertIsNone(chart["accepted_prompt"])
            self.assertEqual(chart["content"], "real text body")
            self.assertEqual(len(calls), 1)
            self.assertEqual(len(seen), 1)

    def test_bgr_channel_order_reverses_rendered_rgb(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory))
            _, calls, rows, folder = fixture.run_with(["real text body"])
            crop = rows[0]["attempts"][0]["crop"]
            from PIL import Image
            import numpy as np
            rgb = np.array(Image.open(folder / crop))
            self.assertTrue((calls[0]["image"] == rgb[..., ::-1]).all())

    def test_repetition_without_reaching_limit_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory))
            # 한도보다 짧게 끝났지만 한 단어가 대부분이면 반복 신호로 거부한다.
            short_loop = repeated("loop", LIMIT // 2)
            code, _, rows, _ = fixture.run_with([short_loop, short_loop])
            image = next(row for row in rows if row["label"] == "image")
            self.assertEqual(code, 1)
            self.assertEqual(image["status"], rerecognize.UNRESOLVED)
            self.assertTrue(all(a["ended_before_limit"] for a in image["attempts"]))
            self.assertIn("dominant_token", image["attempts"][0]["findings"])
            self.assertIsNone(image["content"])

    def test_changed_source_pdf_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory))
            with pymupdf.open() as document:
                document.new_page().insert_text((20, 30), "changed")
                (fixture.doc / "source.pdf").write_bytes(document.tobytes())
            with patch.object(rerecognize, "load_model", return_value=SimpleNamespace(predict=None)):
                with self.assertRaises(SystemExit) as raised:
                    rerecognize.main(["--config", str(fixture.config)])
            self.assertEqual(raised.exception.code, 2)

    def test_same_model_input_is_skipped_without_calling_model(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory))
            # 두 DPI의 모델 입력 크기가 같다고 보면(상한에 묶인 경우) 두 번째 시도는 모델을 부르지 않는다.
            with patch.object(rerecognize, "model_input_size", return_value=[100, 50]):
                code, calls, rows, _ = fixture.run_with([repeated("loop", LIMIT)])
            image = next(row for row in rows if row["label"] == "image")
            self.assertEqual(len(calls), 1)
            self.assertEqual(image["attempts"][1]["skipped"], "same_model_input")
            self.assertEqual(image["status"], rerecognize.UNRESOLVED)

    def test_large_image_is_tiled_and_tile_text_is_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory))
            config = read_json(fixture.config)
            # 모델이 줄여 넣는 크기로 상한을 낮춰 타일 조건을 만든다. 첫 블록 시도는 채택된다.
            # 블록 폭 190pt를 120pt 타일, 20% 겹침으로 나누면 가로 타일 2개다.
            config.update(max_pixels=100, attempts={"default": [{"prompt": "OCR:", "dpi": 72}], "by_label": {}},
                          tiles={**config["tiles"], "size_points": 120, "min_ink_ratio": 0.0})
            # write_json은 기존 파일을 덮어쓰지 않는다. 테스트 안에서 만든 설정이라 지우고 다시 쓴다.
            fixture.config.unlink()
            write_json(fixture.config, config)
            code, calls, rows, _ = fixture.run_with(["real text", "real text\nbody", "body\nanswer"])
            image = next(row for row in rows if row["label"] == "image")
            self.assertEqual(image["status"], rerecognize.ACCEPTED)
            self.assertEqual(image["mode"], "tiles")
            self.assertEqual(image["content"], "real text\nbody\nanswer")
            self.assertEqual([a["mode"] for a in image["attempts"]], ["block", "tile", "tile"])

    def test_failed_tile_is_split_once_and_parts_replace_it(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory))
            config = read_json(fixture.config)
            config.update(max_pixels=100, attempts={"default": [{"prompt": "OCR:", "dpi": 72}], "by_label": {}},
                          tiles={**config["tiles"], "size_points": 120, "min_ink_ratio": 0.0})
            fixture.config.unlink()
            write_json(fixture.config, config)
            # 둘째 타일은 한도까지 반복한다 → 4등분한 조각 4개가 대신 들어간다. 조각은 더 나누지 않는다(깊이 1).
            outputs = ["real text", "left", repeated("loop", LIMIT), "a", "b", "c", "d"]
            code, calls, rows, _ = fixture.run_with(outputs)
            image = next(row for row in rows if row["label"] == "image")
            self.assertEqual(image["status"], rerecognize.ACCEPTED)
            self.assertEqual(image["content"], "left\na\nb\nc\nd")
            self.assertEqual([a.get("split_depth") for a in image["attempts"]], [None, 0, 0, 1, 1, 1, 1])

    def test_check_lists_targets_without_loading_model(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory))
            with patch.object(rerecognize, "load_model") as load:
                self.assertEqual(rerecognize.main(["--config", str(fixture.config), "--check"]), 0)
            load.assert_not_called()
            self.assertFalse(fixture.output.exists())


class RuleUnitTests(unittest.TestCase):
    def counter(self, root):
        write_tokenizer(root / "tokenizer.json")
        return rerecognize.TokenCounter(root / "tokenizer.json")

    def test_target_signal_must_disappear_to_accept(self):
        with tempfile.TemporaryDirectory() as directory:
            counter = self.counter(Path(directory))
            config = {"generation_limit_tokens": LIMIT, "limit_margin_tokens": 0, "rejection_rules": [],
                      "table_number_recall": {"min_recall": 0.5}}
            truncated = {"targets": ["truncated_text_layer_word"],
                         "notes": {"expected_words": ["elected"], "original_expected_present": 0}}
            self.assertFalse(rerecognize.judge("Year Executed", "table", counter, config, truncated)["accepted"])
            self.assertTrue(rerecognize.judge("Year Elected", "table", counter, config, truncated)["accepted"])
            cjk = {"targets": ["cjk_in_latin_block"], "notes": {"original_cjk_characters": 2}}
            self.assertFalse(rerecognize.judge("sudden 原始 by", "image", counter, config, cjk)["accepted"])
            self.assertTrue(rerecognize.judge("sudden dismissal by", "image", counter, config, cjk)["accepted"])

    def test_arithmetic_chart_values_must_disappear(self):
        # 값 라벨 없는 차트의 지어낸 수치표(P-15)는 등차 행이 사라진 출력만 채택한다.
        with tempfile.TemporaryDirectory() as directory:
            counter = self.counter(Path(directory))
            config = {"generation_limit_tokens": LIMIT, "limit_margin_tokens": 0, "rejection_rules": [],
                      "table_number_recall": {"min_recall": 0.5}}
            invented = "Year | Value\n" + "\n".join(f"{2000 + i} | {3100000 + 100000 * i}" for i in range(8))
            target = {"targets": ["arithmetic_sequence_rows"],
                      "notes": {"original_arithmetic_rows": rerecognize.arithmetic_count(invented, "chart")}}
            self.assertGreater(target["notes"]["original_arithmetic_rows"], 0)
            self.assertFalse(rerecognize.judge(invented, "chart", counter, config, target)["accepted"])
            printed = "Export von Bananen\n5.000.000\n4.500.000\nEcuador\nPanama"
            self.assertTrue(rerecognize.judge(printed, "chart", counter, config, target)["accepted"])

    def test_unresolved_signal_does_not_block_other_resolved_signal_unless_worse(self):
        # 빈 표(숫자 재현율 0)를 다시 인식해 숫자는 돌아왔지만, 원래 출력에도 없던 경계 단어는 여전히 없다.
        with tempfile.TemporaryDirectory() as directory:
            counter = self.counter(Path(directory))
            config = {"generation_limit_tokens": LIMIT, "limit_margin_tokens": 0, "rejection_rules": [],
                      "table_number_recall": {"min_recall": 0.5}}
            target = {"targets": ["truncated_text_layer_word", "table_number_recall"],
                      "notes": {"expected_words": ["current"], "original_expected_present": 0,
                                "text_layer_numbers": ["11", "16", "2017", "9"], "original_number_recall": 0.0}}
            # 표 태그의 속성 값(colspan="2")은 숫자로 세지 않는다.
            table = '<table><tr><td colspan="2">2017: 9</td></tr><tr><td>11</td><td>16</td></tr></table>'
            verdict = rerecognize.judge(table, "table", counter, config, target)
            self.assertEqual(verdict["target_grades"], {"truncated_text_layer_word": "not_worse",
                                                        "table_number_recall": "resolved"})
            self.assertTrue(verdict["accepted"])
            # 원래 출력에 있던 경계 단어를 잃으면 숫자를 되찾아도 채택하지 않는다.
            worse = {**target, "notes": {**target["notes"], "original_expected_present": 1}}
            self.assertFalse(rerecognize.judge(table, "table", counter, config, worse)["accepted"])
            # 어느 신호도 해소하지 못하면(나빠지지 않았어도) 채택하지 않는다.
            self.assertFalse(rerecognize.judge("<table><tr><td>2017</td></tr></table>", "table", counter, config,
                                               target)["accepted"])

    def test_tiles_cover_region_with_overlap_and_expand_stays_on_page(self):
        tiles = rerecognize.tile_regions([0, 0, 250, 100], {"size_points": 100, "overlap_ratio": 0.2})
        self.assertEqual(tiles[0][:2], [0, 0])
        self.assertEqual(tiles[-1][2], 250)
        self.assertTrue(all(b[0] < a[2] for a, b in zip(tiles, tiles[1:])))
        region = rerecognize.expand_region([10, 20, 50, 40], [{"bbox": [12, 5, 30, 22]}], 2, [0, 0, 100, 100])
        self.assertEqual(region, [8, 3, 52, 42])
        self.assertEqual(rerecognize.expand_region([1, 1, 99, 99], [], 5, [0, 0, 100, 100]), [0, 0, 100, 100])


if __name__ == "__main__":
    unittest.main()
