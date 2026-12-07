"""MMDocIR 질문·정답 변환(evaluation/mmdocir_questions.py)의 경계 조건 테스트다.

정답 행과 PDF는 테스트 안에서 만든다. 실제 데이터셋 파일을 읽지 않는다.
"""

# 표준 라이브러리: tempfile·Path는 임시 PDF 폴더, unittest는 테스트 실행기다.
from pathlib import Path
import tempfile
import unittest

# 외부 라이브러리: pymupdf는 쪽수가 정해진 시험용 PDF를 만든다.
import pymupdf

# 내부 모듈: 시험 대상과 문서 ID 규칙이다.
from evaluation import mmdocir_questions as questions
from parsing.result_store import document_id


def make_pdf(folder: Path, name: str, pages: int) -> None:
    with pymupdf.open() as document:
        for _ in range(pages):
            document.new_page()
        document.save(folder / f"{name}.pdf")


def annotation(name, start, end, page_lists):
    return {"doc_name": f"{name}.pdf", "domain": "d", "page_indices": [start, end], "layout_indices": [0, 0],
            "questions": [{"Q": f"q{i}", "A": "secret answer", "type": "Text", "page_id": pages, "layout_mapping": []}
                          for i, pages in enumerate(page_lists)]}


class QuestionTests(unittest.TestCase):
    def convert(self, annotations, pages, dev_count=1):
        with tempfile.TemporaryDirectory() as folder:
            for name, count in pages.items():
                make_pdf(Path(folder), name, count)
            selection = {"documents": [{"document_name": name, "page_numbers": list(range(1, count + 1))}
                                       for name, count in pages.items()]}
            return questions.convert(annotations, selection, Path(folder), dev_count)

    def test_zero_based_page_ids_become_one_based_project_pages_and_answers_are_left_out(self):
        result = self.convert([annotation("a", 10, 12, [[0, 2, 2]]), annotation("b", 0, 1, [[1]])], {"a": 3, "b": 2})
        split = result["split"]
        part = "dev" if "a" in split["dev"] else "test"
        query = result["queries"][part][0]
        self.assertEqual(set(query), {"query_id", "document_name", "question"})
        self.assertEqual([r["page_id"] for r in result["qrels"][part]],
                         [f"{document_id('a')}:p1", f"{document_id('a')}:p3"])

    def test_split_follows_document_id_order(self):
        names = ["a", "b", "c"]
        expected = sorted(names, key=document_id)
        self.assertEqual(questions.split_documents(names, 1), {"dev": expected[:1], "test": expected[1:]})
        with self.assertRaises(ValueError):
            questions.split_documents(names, 3)

    def test_page_range_or_page_id_mismatch_stops(self):
        with self.assertRaisesRegex(ValueError, "PDF 쪽수"):
            self.convert([annotation("a", 0, 3, [[0]]), annotation("b", 0, 1, [[0]])], {"a": 3, "b": 2})
        # 1부터 센 번호라면 마지막 쪽이 쪽수와 같아진다. 0부터 센 범위를 벗어나 멈춘다.
        with self.assertRaisesRegex(ValueError, "page_id"):
            self.convert([annotation("a", 0, 2, [[3]]), annotation("b", 0, 1, [[0]])], {"a": 3, "b": 2})


if __name__ == "__main__":
    unittest.main()
