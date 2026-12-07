"""파서 어댑터·결과 변환·그림 저장이 모델 결과를 잃지 않는지 검증한다.

모델을 로딩하지 않고, 결과 객체와 PDF는 테스트 안에서 만든다.
검증하는 경계는 병합 설정의 기록·덮어쓰기, 병합 그룹 번호 보존,
그림 참조 경로의 폴더 이탈 거부, 그림 수집 실패가 문자 결과를 지우지 않는지,
run.py가 저장한 그림을 validate_run.py가 참조와 해시로 다시 찾는지다.
2026-11-15에 프로젝트 보정(VLM 입력 RGB, 표 인식 입력의 수식 영역 복원)과 검토 PDF 경계 허용 오차 경계를 더했다.
인식 품질이나 실제 PaddleX 결과의 정확성을 확인하는 테스트는 아니다.
"""

# 표준 라이브러리: tempfile은 검사 뒤 지워지는 임시 폴더, unittest는 테스트와 단언,
# mock.patch는 모델 로딩·HTTP를 대체하고, SimpleNamespace는 결과 객체의 속성만 흉내 낸다.
# Path는 임시 파일 경로를 다룬다.
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

# NumPy(별칭 np)는 모델 입력 배열을, Pillow의 Image는 PaddleX가 반환하는 그림 객체를 만든다.
# PyMuPDF는 테스트용 한 페이지 PDF를 메모리에서 만든다.
import numpy as np
import pymupdf
from PIL import Image

# 내부 모듈: 검증 대상인 어댑터 설정·결과 변환·저장·실행 진입점·검사기를 가져온다.
from common.files import file_hash, read_json, write_json
from parsing import structure_parser, vl_parser
from parsing.review_pdf import add_review_page, pixel_size_points
from parsing.model_result import normalize_result_blocks, predict_page, result_images
from parsing.result_store import save_bytes_under
from parsing.run import main as parsing_main
from parsing.validate_run import inspect_run


def raw_result(content="문장", group_id=0):
    """parsing_res_list 한 블록짜리 모델 JSON이다."""
    block = {"block_label": "text", "block_content": content, "block_bbox": [0, 0, 10, 10],
             "block_id": 0, "block_order": 1}
    if group_id is not None:
        block["group_id"] = group_id
    return {"res": {"parsing_res_list": [block]}}


def fake_result(raw, images=None, markdown_error=None):
    """json·markdown 속성만 가진 결과 객체다. markdown_error가 있으면 속성 접근이 실패한다."""
    class Result:
        json = raw

        @property
        def markdown(self):
            if markdown_error:
                raise markdown_error
            return {"markdown_texts": "", "markdown_images": images or {}}
    return Result()


def fake_parser(result):
    return SimpleNamespace(predict=MagicMock(side_effect=lambda **kwargs: iter([result])))


IMAGE = np.zeros((4, 4, 3), dtype=np.uint8)


def ocr_core(classifier, recognizer):
    """PaddleX _OCRPipeline 대신 쓰는 가짜 객체다. rotate_image는 받은 각도 목록을 기록하고 180도 돌린다."""
    core = SimpleNamespace(use_textline_orientation=True, textline_orientation_model=classifier,
                           text_rec_model=recognizer, rotated_calls=[])
    core.rotate_image = lambda images, angles: core.rotated_calls.append(list(angles)) or [np.rot90(i, 2).copy()
                                                                                         for i in images]
    return core


class OptionTests(unittest.TestCase):
    def test_merge_is_disabled_by_default_and_can_be_overridden(self):
        # cpu_threads는 이 검사와 무관해 가장 작은 유효값 1을 넘긴다.
        self.assertIs(vl_parser.parser_options("cpu", 1)["merge_layout_blocks"], False)
        overridden = vl_parser.parser_options("cpu", 1, overrides={"merge_layout_blocks": True})
        self.assertIs(overridden["merge_layout_blocks"], True)


class CorrectionTests(unittest.TestCase):
    """모델을 대신하는 가짜 객체로 보정이 입력만 바꾸고 원래 배열·속성 경로를 지키는지 본다."""

    def test_vlm_inputs_are_reversed_to_rgb_without_touching_original(self):
        bgr = np.zeros((2, 2, 3), dtype=np.uint8)
        bgr[..., 0] = 255  # BGR의 B 채널
        seen = []
        model = SimpleNamespace(predict=lambda inputs, **kwargs: seen.append(inputs) or iter([]))
        parser = SimpleNamespace(paddlex_pipeline=SimpleNamespace(_pipeline=SimpleNamespace(vl_rec_model=model)))
        vl_parser.apply_vlm_channel_order(parser, "rgb")
        list(model.predict([{"image": bgr, "query": "OCR:"}]))
        self.assertEqual(int(seen[0][0]["image"][0, 0, 2]), 255)
        self.assertEqual(int(bgr[0, 0, 0]), 255)
        with self.assertRaises(TypeError):
            vl_parser.rgb_vlm_inputs([{"image": "path.png", "query": "OCR:"}])
        library, project = vl_parser.split_project_options(vl_parser.parser_options("cpu", 1))
        self.assertNotIn("project_vlm_input_channel_order", library)
        self.assertEqual(project, {"project_vlm_input_channel_order": "rgb"})

    def test_table_recognition_receives_page_before_formula_painting(self):
        received = {}

        def formula(images, **kwargs):
            # 라이브러리처럼 수식 인식 뒤 호출부가 수식 영역을 흰색으로 칠한다고 가정한다.
            return [{"formula_res_list": []}]

        table = MagicMock(side_effect=lambda image, **kwargs: received.setdefault("image", image.copy()))
        table.table_cls_model = "binding"
        pipeline = SimpleNamespace(formula_recognition_pipeline=formula, table_recognition_pipeline=table)
        parser = SimpleNamespace(paddlex_pipeline=SimpleNamespace(_pipeline=pipeline))
        structure_parser.apply_table_input_image(parser, "restore_formula_regions")
        page = np.zeros((4, 4, 3), dtype=np.uint8)
        pipeline.formula_recognition_pipeline([page])
        page[0:2, 0:2, :] = 255
        pipeline.table_recognition_pipeline(page, use_ocr_model=False)
        self.assertEqual(int(received["image"].max()), 0)
        # 실행 기록이 읽는 하위 모델 속성 경로는 그대로 남는다.
        self.assertEqual(pipeline.table_recognition_pipeline.table_cls_model, "binding")

    def test_180_degree_line_is_rotated_only_when_rotated_reading_scores_higher(self):
        # 줄 이미지 세 개: 왼쪽 위 픽셀 값으로 구분한다. 분류기는 0번만 0도, 1·2번은 180도라고 한다.
        lines = [np.full((2, 4, 3), value, dtype=np.uint8) for value in (10, 20, 30)]
        for line in lines:
            line[0, 0, 0] = 1  # 180도 돌리면 이 픽셀이 오른쪽 아래로 간다

        def recognize(images):
            # 1번 줄은 돌린 쪽이, 2번 줄은 그대로인 쪽이 점수가 높다고 가정한다. 경계: 같은 점수면 돌리지 않는다.
            scores = {(20, True): 0.9, (20, False): 0.2, (30, True): 0.4, (30, False): 0.4}
            return [{"rec_score": scores[(int(i[0, 1, 0]), bool(i[0, 0, 0] != 1))]} for i in images]

        classifier = MagicMock(side_effect=lambda images: [{"class_ids": np.array([0 if i[0, 1, 0] == 10 else 1])}
                                                            for i in images])
        classifier.model_name = "binding"
        batches = []
        core = ocr_core(classifier, lambda images: batches.append(len(images)) or recognize(images))
        log = []
        structure_parser.apply_textline_orientation(SimpleNamespace(_pipeline=core), "recognition_score", log)
        angles = [int(r["class_ids"][0]) for r in core.textline_orientation_model(lines)]
        self.assertEqual(angles, [0, 1, 0])
        self.assertEqual([d["rotated"] for d in log], [True, False])
        self.assertEqual(core.textline_orientation_model.model_name, "binding")
        # 돌린 이미지는 파이프라인의 rotate_image로 만들고, 두 방향을 한 번의 인식 호출에 짝으로 넣는다.
        self.assertEqual(core.rotated_calls, [[1, 1]])
        self.assertEqual(batches, [4])
        # 다시 걸어도 두 번 감싸지 않는다. library_default는 아무것도 바꾸지 않는다.
        wrapped = core.textline_orientation_model
        structure_parser.apply_textline_orientation(SimpleNamespace(_pipeline=core), "recognition_score")
        self.assertIs(core.textline_orientation_model, wrapped)
        plain = ocr_core(classifier, recognize)
        structure_parser.apply_textline_orientation(plain, "library_default")
        self.assertIs(plain.textline_orientation_model, classifier)
        with self.assertRaises(ValueError):
            structure_parser.apply_textline_orientation(plain, "unknown")
        # 경로가 바뀐 버전이면 보정을 조용히 빼지 않고 멈춘다.
        with self.assertRaises(RuntimeError):
            structure_parser.apply_textline_orientation(SimpleNamespace(), "recognition_score")

    def test_build_parser_applies_rule_to_page_ocr_and_lazily_created_table_ocr(self):
        page_ocr = ocr_core(MagicMock(), MagicMock())
        later_ocr = ocr_core(MagicMock(), MagicMock())
        table = SimpleNamespace(general_ocr_pipeline=None, create_pipeline=lambda config, **kwargs: later_ocr)
        pipeline = SimpleNamespace(general_ocr_pipeline=SimpleNamespace(_pipeline=page_ocr),
                                   table_recognition_pipeline=SimpleNamespace(_pipeline=table),
                                   formula_recognition_pipeline=MagicMock())
        fake = SimpleNamespace(PPStructureV3=lambda **kwargs: SimpleNamespace(paddlex_pipeline=SimpleNamespace(_pipeline=pipeline)))
        with patch.dict("sys.modules", {"paddleocr": fake}):
            parser = structure_parser.build_parser("cpu", "formula", 1)
        self.assertIsInstance(page_ocr.textline_orientation_model, structure_parser._Delegate)
        table.create_pipeline({"pipeline_name": "OCR"})
        self.assertIsInstance(later_ocr.textline_orientation_model, structure_parser._Delegate)
        # 페이지마다 기록을 비우고, 그 페이지의 판정만 결과에 남긴다.
        parser.project_textline_orientation_log.append({"rotated": True})

        def predict(*args, **kwargs):
            parser.project_textline_orientation_log.append({"upright_score": 0.9, "rotated_score": 0.1, "rotated": False})
            return {"status": "ok"}

        with patch.object(structure_parser, "predict_page", side_effect=predict):
            output = structure_parser.parse_image(parser, np.zeros((2, 2, 3), dtype=np.uint8), "p")
        self.assertEqual((output["project_textline_orientation"]["classified_180"],
                          output["project_textline_orientation"]["kept_upright"]), (1, 1))

    def test_old_run_without_orientation_option_is_reproduced_as_library_default(self):
        from parsing.render_check import parser_settings
        recorded = {k: v for k, v in structure_parser.parser_options("cpu", "formula", 1).items()
                    if k != "project_textline_orientation"}
        arguments, _ = parser_settings({"parser_options": recorded, "predict_options": {}})
        self.assertEqual(arguments["overrides"], {"project_textline_orientation": "library_default"})

    def test_review_tolerates_one_render_pixel_but_not_more(self):
        matrix = [0.5, 0, 0, 0.5, 0, 0]
        self.assertEqual(pixel_size_points(matrix), 0.5)
        with pymupdf.open() as source, pymupdf.open() as review:
            source.new_page(width=100, height=100)

            def report(x1):
                block = {"element_id": "e", "label": "text", "content": "", "source_list_index": 0,
                         "bbox_pdf_points": [10, 10, x1, 20]}
                return add_review_page(review, source, 1, {"status": "ok", "blocks": [block]}, "p.json",
                                       boundary_tolerance_points=pixel_size_points(matrix))

            rounded = report(100.11)
            self.assertEqual(rounded["status"], "ok")
            self.assertAlmostEqual(rounded["boundary_rounding"][0]["overshoot_points"], 0.11, places=6)
            self.assertEqual(report(101)["status"], "warning")


class ResultTests(unittest.TestCase):
    def test_group_id_is_kept_and_missing_group_is_not_guessed(self):
        self.assertEqual(normalize_result_blocks(raw_result(group_id=3), "p", "s", "vl")[0]["model_group_id"], 3)
        self.assertIsNone(normalize_result_blocks(raw_result(group_id=None), "p", "s", "vl")[0]["model_group_id"])

    def test_images_are_encoded_as_jpeg(self):
        encoded = result_images(fake_result(raw_result(), {"imgs/a.jpg": Image.new("RGBA", (3, 2))}))
        self.assertEqual(list(encoded), ["imgs/a.jpg"])
        self.assertTrue(encoded["imgs/a.jpg"].startswith(b"\xff\xd8"))

    def test_escaping_or_absolute_references_are_rejected(self):
        for reference in ("../a.jpg", "/tmp/a.jpg", "imgs//a.jpg", "imgs\\a.jpg", ""):
            with self.subTest(reference=reference), self.assertRaises(ValueError):
                result_images(fake_result(raw_result(), {reference: Image.new("RGB", (1, 1))}))

    def test_array_image_is_not_converted_by_guessing_color_order(self):
        with self.assertRaises(TypeError):
            result_images(fake_result(raw_result(), {"imgs/a.jpg": np.zeros((1, 1, 3), np.uint8)}))

    def test_image_failure_keeps_text_result(self):
        output = predict_page(fake_parser(fake_result(raw_result(), markdown_error=RuntimeError("x"))),
                              IMAGE, "p", "s", "vl")
        self.assertEqual(output["status"], "ok")
        self.assertEqual(output["blocks"][0]["content"], "문장")
        self.assertEqual(output["result_images"]["status"], "failed")
        self.assertNotIn("result_image_bytes", output)

    def test_save_under_rejects_escape(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / "page"
            with self.assertRaises(ValueError):
                save_bytes_under(base, "../outside.jpg", b"x")
            self.assertFalse((Path(directory) / "outside.jpg").exists())


class RunImageTests(unittest.TestCase):
    def test_saved_images_resolve_table_references(self):
        content = '<table><tr><td><img src="imgs/icon.jpg" alt="Image"" /></td></tr></table>'
        raw = {"res": {"parsing_res_list": [{"block_label": "table", "block_content": content,
                                             "block_bbox": [0, 0, 10, 10], "block_id": 0}]}}
        parser = fake_parser(fake_result(raw, {"imgs/icon.jpg": Image.new("RGB", (2, 2))}))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with pymupdf.open() as document:
                document.new_page()
                pdf = document.tobytes()
            selection = root / "selection.json"
            write_json(selection, {"page_numbering": "pdf_viewer_1_based", "documents": [
                {"document_name": "synthetic", "page_numbers": [1]}]})
            output = root / "run"
            with patch("parsing.vl_parser.build_parser", return_value=parser), \
                 patch("parsing.run.read_pdf_bytes", return_value=pdf):
                self.assertEqual(parsing_main(["--base-url", "https://example.invalid/", "--selection",
                                               str(selection), "--output-dir", str(output)]), 0)

            page = next(output.glob("documents/*/page_00001.json"))
            record = read_json(page)
            item = record["parsing"]["result_images"]["items"][0]
            self.assertEqual(item["reference"], "imgs/icon.jpg")
            self.assertEqual(file_hash(output / item["path"]), item["sha256"])
            self.assertNotIn("result_image_bytes", record["parsing"])

            # PDF 폴더 없이 실행 폴더의 원본 사본과 저장 그림으로 검사가 끝나야 한다.
            report = inspect_run(output, selection)
            self.assertEqual(report["source_reference"], "run_copy")
            self.assertEqual(report["pages"][0]["findings"], [])

            (output / item["path"]).write_bytes(b"changed")
            findings = inspect_run(output, selection)["pages"][0]["findings"]
            self.assertEqual([(f["rule"], f["evidence"]["reason"]) for f in findings],
                             [("html_image_reference", "그림 파일 해시 불일치")])


if __name__ == "__main__":
    unittest.main()
