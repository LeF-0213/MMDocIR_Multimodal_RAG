"""파싱 실행에 복사해 둔 원본 PDF에서 벡터 그래픽(선·사각형 그리기 명령)과 선 기준 표를 읽는 모듈이다.

전체 위치: 파싱(outputs/parsing_*) → 표 재분할(table_resplit.py)·보강(enrich.py)이 표 상자 안 벡터 그래픽을 읽을 때 부른다.
입력: 파싱 실행 폴더의 documents/<문서 ID>/source.pdf(파싱 때 복사한 원본 사본)와 페이지 JSON의 source_sha256, 영역(PDF point).
출력: 경로(path) 범위 목록, 그 범위를 이은 덩어리 범위 목록, 선 기준 표 추출(lattice)의 칸 글자 행 목록.

왜 필요한가(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 3.3·3.4절)
- 모델에는 렌더링한 PNG만 들어가 그리기 명령이 남지 않는다. 파싱 단계는 텍스트층과 이미지 위치만 저장하고 벡터 그래픽은
  저장하지 않는다. 그래서 후처리 단계가 원본 PDF를 다시 연다. 다시 파싱하지 않아도 되는 대신, 연 PDF가 파싱한 PDF와 같은지
  sha256으로 확인한다.
- 한 표나 한 그림의 칸 배경·구분선은 서로 닿아 한 덩어리가 되고, 따로 놓인 표끼리는 사이에 빈 간격이 남아 다른 덩어리가 된다
  (Toyota p32 표 상자 안 경로 315개가 세 덩어리로 갈렸다).

한계
- 스캔 페이지(그림 한 장)에는 그리기 명령이 없다. 픽셀에서 선을 찾는 방법(계획 3.4절)은 구현하지 않았다.
- 덩어리는 경로 범위(사각형)를 합친 범위로 잇는다. 대각선 하나가 넓은 범위를 차지하면 실제로 떨어진 그림도 한 덩어리가 된다.
"""

# 표준 라이브러리: Path는 원본 사본 경로다.
from pathlib import Path

# 외부 라이브러리: PyMuPDF(pymupdf)는 원본 PDF를 열어 그리기 명령(get_drawings)과 선 기준 표 추출(find_tables)을 제공한다.
# 파싱 단계가 텍스트층·렌더링에 쓰는 같은 라이브러리라 좌표계(회전 전 PDF point, 왼쪽 위 원점)가 같다.
import pymupdf

# 내부 모듈: common.files는 원본 사본의 sha256, result_store는 실행 폴더 안 원본 사본 경로 규칙이다.
from common.files import file_hash
from .result_store import SOURCE_PDF_FILE, document_path


def open_source(input_run: Path, record: dict) -> pymupdf.Document:
    """파싱 실행에 복사한 원본 PDF를 연다. 페이지 JSON의 source_sha256과 다르면 다른 PDF라 멈춘다. 닫기는 호출부가 한다."""
    path = Path(input_run) / document_path(record["document_id"], SOURCE_PDF_FILE)
    if file_hash(path) != record["source_sha256"]:
        raise ValueError(f"원본 사본의 sha256이 페이지 JSON과 다릅니다: {path}")
    return pymupdf.open(path)


class SourceCache:
    """문서마다 원본 사본을 한 번만 확인·열어 두는 묶음이다. with 문을 벗어나면 모두 닫는다.

    원본 사본이 없거나(재개 중 사본을 못 만든 실행, 사본 저장 전의 옛 실행) 해시가 다르면 예외를 내지 않고 None과 사유를 돌려준다.
    벡터 그래픽은 표 후보·표 분할의 보조 근거라, 없을 때는 그 근거만 빼고 나머지 처리는 계속한다. 사유는 호출부가 기록에 남긴다.
    """

    def __init__(self, input_run: Path):
        self.input_run = Path(input_run)
        self.documents: dict[str, tuple] = {}

    def page(self, record: dict) -> tuple[pymupdf.Page | None, str | None]:
        """페이지 기록의 원본 사본 페이지와 실패 사유(성공이면 None)다."""
        key = record["document_id"]
        if key not in self.documents:
            try:
                self.documents[key] = (open_source(self.input_run, record), None)
            except (OSError, ValueError, RuntimeError) as exc:
                self.documents[key] = (None, f"{type(exc).__name__}: {exc}")
        document, reason = self.documents[key]
        return (document[record["page_index"]], None) if document is not None else (None, reason)

    def failures(self) -> dict[str, str]:
        return {key: reason for key, (_, reason) in self.documents.items() if reason}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        for document, _ in self.documents.values():
            if document is not None:
                document.close()


def drawing_boxes(page: pymupdf.Page, region: list) -> list[list[float]]:
    """영역과 겹치는 그리기 경로의 범위다(PDF point). 선은 높이나 너비가 0인 범위라 선 굵기의 절반만큼 넓힌다.

    영역 경계에 걸친 경로도 넣는다(Toyota p32의 칠한 경로 2개). 넓힌 뒤 영역 밖으로 나간 부분은 자르지 않는다.
    굵기 0인 선(hairline)은 넓혀도 높이나 너비가 0이라, 넓이가 0이면 거짓이 되는 pymupdf.Rect.intersects 대신 좌표로 겹침을 본다.
    """
    boxes = []
    for path in page.get_drawings():
        rect = path["rect"]
        # width: 선 굵기(point). 칠하기만 한 경로는 None이다.
        half = (path.get("width") or 0) / 2
        grown = [rect.x0 - half, rect.y0 - half, rect.x1 + half, rect.y1 + half]
        if grown[0] <= region[2] and region[0] <= grown[2] and grown[1] <= region[3] and region[1] <= grown[3]:
            boxes.append(grown)
    return boxes


def clusters(boxes: list[list[float]], link_gap: float) -> list[list[float]]:
    """서로 link_gap 이내로 닿거나 겹치는 범위끼리 합친 덩어리 범위다. 합친 범위가 새로 닿으면 다시 합친다.

    반환은 위 → 아래, 왼쪽 → 오른쪽 순서다. 한 번 훑을 때마다 닿는 쌍을 서로소 집합(union-find)으로 묶고, 묶음 수가
    더 줄지 않을 때까지 되풀이한다. 표 상자 하나의 경로 수(수백~수천)는 쌍 비교로 충분해 공간 색인을 쓰지 않는다.
    """
    def near(a, b):
        return (a[0] - link_gap <= b[2] and b[0] - link_gap <= a[2]
                and a[1] - link_gap <= b[3] and b[1] - link_gap <= a[3])

    groups = [list(box) for box in boxes]
    while True:
        parent = list(range(len(groups)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if near(groups[i], groups[j]):
                    parent[root(j)] = root(i)
        merged: dict[int, list[float]] = {}
        for i, box in enumerate(groups):
            r = root(i)
            m = merged.get(r)
            merged[r] = list(box) if m is None else [min(m[0], box[0]), min(m[1], box[1]),
                                                     max(m[2], box[2]), max(m[3], box[3])]
        if len(merged) == len(groups):
            return sorted(groups, key=lambda g: (g[1], g[0]))
        groups = list(merged.values())


def line_tables(page: pymupdf.Page, region: list) -> list[list[list]]:
    """영역 안을 선 기준 표 추출(PyMuPDF find_tables, strategy="lines", Camelot lattice와 같은 원리)로 읽은 표들이다.

    반환: 표마다 칸 글자 행 목록. 병합으로 덮인 자리는 None이다. 칸 테두리 선이 없는 열은 빠진다(계획 2.3절).
    """
    found = page.find_tables(clip=pymupdf.Rect(region), strategy="lines")
    return [table.extract() for table in found.tables]
