"""같은 문서의 여러 페이지 위·아래 여백에 반복되는 블록(목차 탭·머리말)을 찾는다.

전체 위치: 파싱 결과(page_N.json) → 청킹(run.py)이 청크를 만들기 전에 문서별로 부른다. 찾은 블록은 청크에서 빼고
excluded.jsonl에 사유 repeated_margin으로 남긴다(지우지 않음).

왜 필요한가(docs/planning/PARSING_SIGNAL_FOLLOWUP_PLAN.md 2.1절, P-22)
- 레이아웃 모델은 페이지마다 반복되는 상단 목차 탭을 페이지에 따라 header·text·table로 다르게 낸다. header가 아닌 페이지에서는
  같은 글이 청크로 들어가 검색에서 엉뚱한 페이지가 걸린다.
- 라벨 대신 "여백 위치 + 다른 페이지에도 같은 글"로 판정한다. 위치만 보면 위쪽의 진짜 제목이 빠지고, 글만 보면 본문 속 반복 문구가 빠진다.

입력: 한 문서의 페이지 기록 목록과 설정 {margin_ratio, min_pages, min_line_share}. 출력: {요소 ID: 근거}.
한계: PDF 텍스트층이 없는 페이지는 줄을 비교할 수 없어 판정하지 않는다. 문서의 페이지가 적으면 반복을 놓칠 수 있다.
"""

# 표준 라이브러리: re는 줄 글자의 공백 정규화, defaultdict는 줄 글자별 등장 페이지 집합이다.
import re
from collections import defaultdict

# 내부 모듈: text_layer는 페이지 텍스트층의 줄·사각형 계산을 맡는다(규칙 검사·파생 보정과 같은 함수).
from parsing import text_layer

# 공백 묶음이다. 줄 글자를 비교할 때 공백 차이(전각 공백·줄 끝 공백)를 하나로 접는다.
SPACES = re.compile(r"\s+")


def normalized(text: str) -> str:
    return SPACES.sub(" ", text).strip().casefold()


def repeated_margin_blocks(records: list[dict], settings: dict) -> dict[str, dict]:
    """여백 안 블록 중 텍스트층 줄의 min_line_share 이상이 다른 페이지 min_pages곳 이상에도 있는 블록이다.

    - 여백: 블록 전체가 페이지 높이의 위쪽 margin_ratio 안(아래 끝 ≤ 높이×비율)이거나 아래쪽 margin_ratio 안이다.
    - 줄 비교는 같은 문서의 모든 페이지 텍스트층 줄(위치와 관계없이)과 한다. 목차 탭 글이 다른 페이지 본문 목차에도 나오기 때문이다.
    반환: {요소 ID: {"page_number", "lines", "repeated_lines", "position"}}.
    """
    pages = [r for r in records if text_layer.has_text_layer(r)]
    seen = defaultdict(set)
    page_lines = {}
    for record in pages:
        lines = text_layer.text_lines(record)
        page_lines[record["page_number"]] = lines
        for line in lines:
            seen[normalized(line["text"])].add(record["page_number"])
    found = {}
    for record in pages:
        height = record["geometry"]["rotated_page_rect"][3]
        for block in (record.get("parsing") or {}).get("blocks", []):
            box = block.get("bbox_pdf_points")
            if not box:
                continue
            if box[3] <= height * settings["margin_ratio"]:
                position = "top"
            elif box[1] >= height * (1 - settings["margin_ratio"]):
                position = "bottom"
            else:
                continue
            inside = [l for l in page_lines[record["page_number"]] if text_layer.center_inside(l["bbox"], box)]
            if not inside:
                continue
            repeated = [l for l in inside
                        if len(seen[normalized(l["text"])] - {record["page_number"]}) >= settings["min_pages"]]
            if len(repeated) / len(inside) >= settings["min_line_share"]:
                found[block["element_id"]] = {"page_number": record["page_number"], "lines": len(inside),
                                              "repeated_lines": len(repeated), "position": position}
    return found
