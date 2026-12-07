"""MMDocIR 평가 정답 파일에서 선정 문서의 질문·정답 페이지를 꺼내, 문서 단위 개발용·평가용 질의 파일과 정답 파일로 나누는 단계다.

전체 위치: 데이터셋 정답(data/mmdocir_eval/<revision>/MMDocIR_annotations.jsonl) → 질의·정답 파일〔현재〕(outputs/questions_*)
          → 검색(retrieval/run.py가 queries_*.jsonl만 읽음) → 평가(evaluation/retrieval.py가 qrels_*.jsonl을 읽음)
입력: configs/questions.json(정답 파일 경로·선정 목록·PDF 폴더·개발용 문서 수·출력 위치)
출력: 새 폴더 outputs/questions_<UTC 시각>/
  queries_dev.jsonl·queries_test.jsonl  한 줄에 {"query_id", "document_name", "question"}. 정답·답변·유형을 넣지 않는다.
  qrels_dev.jsonl·qrels_test.jsonl      한 줄에 {"query_id", "page_id", "relevance"}. page_id는 프로젝트 페이지 ID다.
  split.json                            개발용·평가용 문서 목록과 나눈 규칙
  run.json·summary.json                 입력 해시, 문서별 질문 수, 페이지 번호 확인 결과

질문과 정답을 나누는 이유: 검색 단계가 정답을 볼 수 없게 한다(AGENTS.md 데이터 규칙, retrieval/run.py는 queries만 읽는다).
문서 단위로 나누는 이유(2026-11-22 결정): 결합 가중치·리랭킹 설정 같은 개선은 개발용 문서 질문으로만 하고, 평가용 문서 점수는
한 번만 잰다. 같은 문서의 질문이 양쪽에 들어가면 그 문서에 맞춘 설정이 평가 점수를 부풀린다.
나누는 규칙: 문서 이름의 SHA-256(프로젝트 문서 ID) 순으로 정렬해 앞의 dev_documents개를 개발용으로 둔다. 결과를 보고 고르지 않는다.

페이지 번호(2026-11-22 확인): 공식 평가 코드(github.com/MMDocRAG/MMDocIR search.py·metric_eval.py)는 page_id를 문서 페이지 목록의
0부터 세는 위치와 바로 비교한다. 문서에 규칙이 적혀 있지는 않다. 그래서 이 단계는 page_id를 0부터 센 위치로 보고 프로젝트 페이지 번호
(PDF 보기 프로그램 기준 1부터)로 page_id + 1을 쓴다. 대신 문서마다 page_indices 범위의 쪽수가 PDF 쪽수와 같은지, 모든 page_id가
0 이상 쪽수 미만인지 확인하고 다르면 멈춘다.

한계: 9개 문서·54문항(2026-11-22 선정 범위)은 공식 313문서·1,658문항의 일부라 점수를 공식 결과와 바로 비교할 수 없다.
실행 부작용: 새 출력 폴더만 만든다. 정답 파일·PDF는 읽기만 한다.
"""

# 표준 라이브러리: argparse는 CLI, datetime은 UTC 실행 이름, json은 JSONL, Path는 경로다.
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

# 외부 라이브러리: PyMuPDF(pymupdf)는 PDF 쪽수를 세어 정답의 페이지 범위와 맞는지 확인한다.
import pymupdf

# 내부 모듈: common.files는 엄격한 JSON·배타적 저장·해시, parsing.pdf_source는 선정 목록 검증,
# parsing.result_store는 문서 ID(문서명 SHA-256)와 프로젝트 페이지 ID 규칙이다(파싱·청킹·임베딩과 같은 ID).
from common.files import file_hash, read_json, write_json
from parsing.pdf_source import load_selection
from parsing.result_store import document_id, page_identifier

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "questions.json"
CONFIG_SCHEMA = "project.questions.v1"
CONFIG_FIELDS = frozenset({"schema_version", "annotations", "selection", "pdf_directory", "output_root", "dev_documents"})
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
SPLITS = ("dev", "test")
# 정답 파일의 문서 이름은 PDF 파일 이름(확장자 포함)이다. 선정 목록은 확장자 없는 이름을 쓴다.
PDF_SUFFIX = ".pdf"


def load_config(path: Path) -> tuple[dict, dict]:
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"질문 파일 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    if type(config["dev_documents"]) is not int or config["dev_documents"] < 0:
        raise ValueError("dev_documents는 0 이상의 정수여야 합니다.")
    base = path.parent
    paths = {key: (base / config[key]).resolve() for key in ("annotations", "selection", "pdf_directory", "output_root")}
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def split_documents(names: list[str], dev_count: int) -> dict:
    """문서 ID(문서명 SHA-256) 순으로 정렬해 앞의 dev_count개를 개발용, 나머지를 평가용으로 나눈다."""
    if dev_count >= len(names):
        raise ValueError("개발용 문서 수가 선정 문서 수 이상이면 평가용 문서가 남지 않습니다.")
    ordered = sorted(names, key=document_id)
    return {"dev": ordered[:dev_count], "test": ordered[dev_count:]}


def convert(annotations: list[dict], selection: dict, pdf_directory: Path, dev_count: int) -> dict:
    """선정 문서의 질문을 질의·정답 행으로 바꾸고 분할한다. 반환: {"queries": {분할: [행]}, "qrels": {...}, "split", "documents"}."""
    by_name = {item["doc_name"]: item for item in annotations}
    names = [item["document_name"] for item in selection["documents"]]
    split = split_documents(names, dev_count)
    queries = {name: [] for name in SPLITS}
    qrels = {name: [] for name in SPLITS}
    documents = {}
    for part, members in split.items():
        for name in members:
            item = by_name.get(name + PDF_SUFFIX)
            if item is None:
                raise ValueError(f"정답 파일에 선정 문서가 없습니다: {name}")
            with pymupdf.open(pdf_directory / f"{name}{PDF_SUFFIX}") as document:
                page_count = len(document)
            start, end = item["page_indices"]
            if end - start + 1 != page_count:
                raise ValueError(f"정답 파일의 페이지 범위({end - start + 1}쪽)가 PDF 쪽수({page_count})와 다릅니다: {name}")
            doc_id = document_id(name)
            for index, qa in enumerate(item["questions"]):
                pages = qa["page_id"]
                if not pages or any(type(p) is not int or not 0 <= p < page_count for p in pages):
                    raise ValueError(f"page_id가 0부터 센 쪽 위치 범위를 벗어납니다: {name} 질문 {index}")
                # 프로젝트가 만든 질의 ID다. 원본 데이터셋에는 질문 ID가 없다.
                query_id = f"{doc_id}:q{index}"
                queries[part].append({"query_id": query_id, "document_name": name, "question": qa["Q"]})
                qrels[part] += [{"query_id": query_id, "page_id": page_identifier(doc_id, p + 1), "relevance": 1}
                                for p in sorted(set(pages))]
            documents[name] = {"split": part, "questions": len(item["questions"]), "pages": page_count,
                               "domain": item["domain"]}
    return {"queries": queries, "qrels": qrels, "split": split, "documents": documents}


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def questions_run(config: dict, context: dict) -> dict:
    paths = context["paths"]
    annotations = [json.loads(line) for line in paths["annotations"].read_text(encoding="utf-8").splitlines() if line.strip()]
    selection = load_selection(paths["selection"])
    result = convert(annotations, selection, paths["pdf_directory"], config["dev_documents"])
    stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
    output = paths["output_root"] / f"questions_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "run.json", {"schema_version": CONFIG_SCHEMA, "config": config, "config_path": context["path"],
                                     "config_sha256": context["sha256"], "annotations": str(paths["annotations"]),
                                     "annotations_sha256": file_hash(paths["annotations"]),
                                     "selection_sha256": file_hash(paths["selection"]),
                                     "page_id_convention": "zero_based_position_in_document",
                                     "created_at_utc": datetime.now(timezone.utc).isoformat()})
    files = {}
    for part in SPLITS:
        for kind in ("queries", "qrels"):
            path = output / f"{kind}_{part}.jsonl"
            write_jsonl(path, result[kind][part])
            files[path.name] = file_hash(path)
    write_json(output / "split.json", {"rule": "sort_by_document_id_sha256_take_first_dev_documents",
                                       "dev_documents": config["dev_documents"], **result["split"]})
    summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "output_dir": str(output),
               "documents": result["documents"],
               "questions": {part: len(result["queries"][part]) for part in SPLITS},
               "qrels": {part: len(result["qrels"][part]) for part in SPLITS}, "files_sha256": files}
    write_json(output / "summary.json", summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="MMDocIR 질문·정답 페이지를 문서 단위 개발·평가 파일로 변환")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="질문 파일 설정 JSON")
    options = cli.parse_args(argv)
    try:
        config, context = load_config(options.config)
        summary = questions_run(config, context)
        print(json.dumps({k: summary[k] for k in ("output_dir", "questions", "qrels")}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        cli.exit(2, f"질문 파일 변환 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
