"""
추출 영역을 원본 PDF의 복사본에 표시하는 검토 모듈이다.
run.py가 원본 문서·페이지 번호·PDF 좌표가 붙은 파싱 결과를 전달한다.
검토 문서에 페이지를 복사하고 영역 테두리·목록 번호·내용 주석을 추가한 뒤
표시 개수와 경고를 반환한다. 원본 문서와 모델 결과를 수정하지 않는다.
PDF bytes 생성은 run.py, 파일 저장은 result_store.py가 맡는다.

좌표 근거: PyMuPDF Page 문서의 회전 전 좌표 규칙과 rotation_matrix.
https://pymupdf.readthedocs.io/en/latest/page.html
"""

# PyMuPDF는 페이지 복사·PDF 주석·선 그리기를 제공한다.
# 이미 사용하는 PDF 라이브러리로 원문을 유지하며 별도 래스터 PDF 변환을 피한다.
import pymupdf

# 검토 PDF 표시값이다. 화면 확인용이라 파싱 결과와 검색 품질에는 영향을 주지 않는다.
# 원문을 가리지 않으면서 눈에 띄도록 정한 값이며 실측한 값은 아니다. 좌표·크기 단위는 PDF point다.
NOTE_POSITION = (10, 10)
# PyMuPDF 색상은 0~1 범위의 RGB다. 테두리와 번호가 같은 색을 쓰도록 하나로 둔다.
BOX_COLOR = (0.05, 0.25, 0.85)
BOX_BORDER_WIDTH = 0.7
LABEL_FONT_SIZE = 7
# 번호를 테두리 왼쪽 위 안쪽에 넣고, 페이지 아래로 잘리지 않게 여백을 둔다.
LABEL_OFFSET_X = 1
LABEL_OFFSET_Y = 7
LABEL_BOTTOM_MARGIN = 2


def pixel_size_points(pixel_to_pdf_matrix: list | None) -> float:
    """렌더링 이미지 1픽셀이 PDF에서 차지하는 길이(point)다. 행렬이 없으면 0(허용 오차 없음)이다.

    행렬 (a, b, c, d, e, f)에서 x로 1픽셀 움직이면 (a, b), y로 1픽셀 움직이면 (c, d)만큼 PDF 좌표가 바뀐다.
    회전이 있어도 두 벡터 길이 중 큰 값을 쓰면 어느 방향의 1픽셀도 덮는다.
    """
    if not pixel_to_pdf_matrix:
        return 0.0
    a, b, c, d = pixel_to_pdf_matrix[:4]
    return max((a * a + b * b) ** 0.5, (c * c + d * d) ** 0.5)


def boundary_overshoot(rect: pymupdf.Rect, bounds: pymupdf.Rect) -> float:
    """상자가 페이지 경계 밖으로 나간 최대 길이(point)다. 안에 있으면 0이다."""
    return max(0.0, bounds.x0 - rect.x0, bounds.y0 - rect.y0, rect.x1 - bounds.x1, rect.y1 - bounds.y1)


def add_review_page(
    review: pymupdf.Document,
    source: pymupdf.Document,
    page_number: int,
    result: dict,
    json_reference: str,
    boundary_tolerance_points: float = 0.0,
) -> dict:
    """선택 페이지 한 장을 복사하고 PDF 좌표 기준의 영역을 표시한다.

    boundary_tolerance_points: 경계 초과를 경고로 보지 않는 최대 길이(point). 호출부는 렌더링 1픽셀의 PDF 크기를 넘긴다.
    PyMuPDF가 렌더링 크기를 정수 픽셀로 올림해 이미지 오른쪽·아래 끝이 페이지보다 1픽셀 미만 넓다. 모델 상자가
    이미지 끝에 닿으면 PDF 좌표가 그만큼 넘는다(docs/parsing/log/2026-11-13_vl.md 6절, P-19). 이 크기 이하의 초과는
    좌표 오류가 아니므로 경고 대신 `boundary_rounding`에 초과량만 남긴다. 원래 좌표는 자르지 않는다.
    """
    # 원본의 내용·회전·주석을 복사한다. 원본 파일에 save하지 않는다.
    review.insert_pdf(
        source,
        from_page=page_number - 1,
        to_page=page_number - 1,
        links=False,
        annots=True,
    )
    page = review[-1]
    report = {
        "review_page_number": len(review),
        "status": "ok",
        "drawn_count": 0,
        "warnings": [],
        "boundary_rounding": [],
        "boundary_tolerance_points": boundary_tolerance_points,
        "json_path": json_reference,
    }

    # 페이지 상태는 영역이 없거나 파싱에 실패한 페이지도 검토 PDF에 남기기 위한
    # 메모다. 모든 실패 페이지에 가짜 bbox를 만드는 방식은 사용하지 않는다.
    # 뷰어 좌상단 위치를 회전 전 좌표로 옮겨 PDF 회전이 있는 페이지도 배치한다.
    note_point = pymupdf.Point(*NOTE_POSITION) * page.derotation_matrix
    note = page.add_text_annot(note_point, f"JSON: {json_reference}\n상태: {result['status']}")
    note.set_info(title="파싱 실행 정보", subject=json_reference)
    note.update()

    # PDF 내용·주석 API의 좌표는 회전 전 페이지 기준이다. 화면에 보이는 영역을
    # 역회전해 같은 좌표계로 맞춘 뒤 경계 검사를 한다.
    bounds = page.rect * page.derotation_matrix

    for block in result.get("blocks", []):
        element_id = block["element_id"]
        bbox = block.get("bbox_pdf_points")
        if bbox is None:
            report["warnings"].append({"element_id": element_id, "reason": "PDF 좌표 없음"})
            continue

        rect = pymupdf.Rect(bbox)
        if rect.is_empty or rect.is_infinite:
            report["warnings"].append({"element_id": element_id, "reason": "빈 영역 또는 무한 영역"})
            continue

        # 경계 초과는 경고로 남긴다. JSON의 원래 좌표를 잘라 정상처럼 숨기지 않는다.
        visible = rect & bounds
        overshoot = boundary_overshoot(rect, bounds)
        if overshoot > boundary_tolerance_points:
            report["warnings"].append({"element_id": element_id, "reason": "페이지 경계 초과",
                                       "overshoot_points": overshoot})
        elif overshoot > 0:
            report["boundary_rounding"].append({"element_id": element_id, "overshoot_points": overshoot})
        if visible.is_empty:
            continue

        # 렌더링용 테두리만 표시 영역으로 제한한다. 원본 숫자는 JSON에 유지한다.
        annot = page.add_rect_annot(visible)
        annot.set_colors(stroke=BOX_COLOR)
        annot.set_border(width=BOX_BORDER_WIDTH)
        annot.set_info(
            title=element_id,
            subject=f"{block['label']} | {json_reference}",
            content=(
                f"요소 ID: {element_id}\n원본 목록 인덱스: {block['source_list_index']}\n"
                f"모델 읽기 순서: {block.get('model_block_order')}\n"
                f"JSON: {json_reference}\n\n{block['content']}"
            ),
        )
        annot.update()

        # 작은 숫자는 원본 목록의 1부터 시작하는 순번이다. 올바른 읽기 순서의
        # 판정값이 아니다. 전체 ID·추출 내용은 주석 또는 JSON에서 확인한다.
        # 한글 본문을 작은 상자에 욱여넣지 않아 원문 가림을 줄인다.
        label = str(block["source_list_index"] + 1)
        point = pymupdf.Point(visible.x0 + LABEL_OFFSET_X,
                              min(visible.y0 + LABEL_OFFSET_Y, bounds.y1 - LABEL_BOTTOM_MARGIN))
        page.insert_text(point, label, fontsize=LABEL_FONT_SIZE, color=BOX_COLOR, overlay=True)
        report["drawn_count"] += 1

    if report["warnings"]:
        report["status"] = "warning"

    return report
