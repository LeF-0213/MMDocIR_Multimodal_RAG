"""기존 선정 목록의 문서를 그대로 두고, 각 문서의 모든 페이지를 담은 새 선정 목록을 만든다.

전체 위치: 선정 목록(configs/selection*.json) → 파싱(main.py) → 후처리·청킹·임베딩이 같은 목록을 읽는다.
이 도구는 전체 페이지 평가(문서 9개 전체)에 쓸 선정 목록을 손으로 쓰지 않고 PDF 쪽수에서 만들기 위해 있다.
파싱의 --all-pages는 파싱만 전체 페이지로 넓히고 실행 폴더의 선정 목록 사본은 그대로라, 그 목록을 읽는 후처리·청킹이
선정 페이지만 처리한다. 그래서 목록 자체를 전체 페이지로 만든다.

입력: 기존 선정 목록(문서 이름의 출처), 원본 PDF 폴더. 출력: 새 선정 목록 JSON(page_numbering은 기존과 같다).
부작용: 출력 파일 하나를 만든다. 이미 있으면 덮어쓰지 않고 실패한다. 모델·네트워크를 쓰지 않는다.
실행: python -B -m tools.full_selection --selection configs/selection.json --pdf-directory data/doc_pdfs --output configs/selection_full.json
"""

# 표준 라이브러리: argparse는 실행 인자, pathlib은 경로다.
import argparse
from pathlib import Path

# 외부 라이브러리: PyMuPDF(pymupdf)는 PDF를 열어 쪽수를 읽는다. 파싱 단계와 같은 라이브러리라 쪽수 기준이 같다.
import pymupdf

# 내부 모듈: write_json은 이미 있는 파일을 덮어쓰지 않는 저장, load_selection은 선정 목록 형식 검사다.
from common.files import write_json
from parsing.pdf_source import PAGE_NUMBERING, load_selection

# 원본 PDF 파일 확장자다. 선정 목록의 문서 이름에 붙여 파일을 찾는다(파싱 단계의 로컬 입력과 같은 규칙).
PDF_SUFFIX = ".pdf"


def full_selection(selection: dict, pdf_directory: Path) -> dict:
    """선정 목록의 문서마다 1쪽부터 마지막 쪽까지의 번호 목록을 만든다. 문서 순서는 그대로다."""
    documents = []
    for item in selection["documents"]:
        with pymupdf.open(pdf_directory / f"{item['document_name']}{PDF_SUFFIX}") as document:
            documents.append({"document_name": item["document_name"],
                              "page_numbers": list(range(1, document.page_count + 1))})
    return {"page_numbering": PAGE_NUMBERING, "documents": documents}


def main() -> None:
    cli = argparse.ArgumentParser(description="선정 목록의 문서 전체 페이지 목록 만들기")
    cli.add_argument("--selection", type=Path, required=True, help="문서 이름을 가져올 기존 선정 목록")
    cli.add_argument("--pdf-directory", type=Path, required=True, help="원본 PDF 폴더")
    cli.add_argument("--output", type=Path, required=True, help="새 선정 목록 경로(이미 있으면 실패)")
    args = cli.parse_args()
    result = full_selection(load_selection(args.selection), args.pdf_directory)
    write_json(args.output, result)
    load_selection(args.output)
    print({"output": str(args.output), "documents": len(result["documents"]),
           "pages": sum(len(d["page_numbers"]) for d in result["documents"])})


if __name__ == "__main__":
    main()
