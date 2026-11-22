"""PDF 텍스트층 단어로 표 격자를 만들고 모델이 낸 표와 대조·수정하는 순수 함수 모음이다.

전체 위치: 파싱 결과(page_N.json) → 보강(enrich.py)의 table_text_layer 규칙과 규칙 검사(quality_checks.py)의
행 정렬 신호가 부른다. 모델을 부르거나 파일을 쓰지 않는다.
입력: 표 영역 안 텍스트층 단어([{"text", "bbox"}], PDF point), 모델 표 HTML, 설정(줄·칸 간격 기준).
출력: 텍스트층으로 다시 만든 표(열 범위, 머리글 줄, 데이터 행)와 그 HTML, 모델 표와의 대조 값, 칸 단위로 고친 HTML.

왜 필요한가(docs/planning/PARSING_REMAINING_ISSUES_PLAN.md 2.1·2.2절)
- 모델은 표의 열 수를 처음에 정하고 그 틀대로 생성하거나(VL, P-10), 칸 상자가 어긋나 값을 다음 행 칸에 배정한다
  (Structure, P-11). 디지털 PDF의 텍스트층에는 원문 글자와 좌표가 있으므로 줄·칸 위치로 표 격자를 다시 만들 수 있다.
- 칸 하나짜리 기호(✓, -)는 OCR이 비슷한 글자(J, 一)로 읽기 쉽다(P-13). 텍스트층에는 원래 기호가 그 자리에 있다.

한계
- 단어 좌표는 span 폭을 글자 수로 나눈 어림값이다(text_layer.py). 칸 간격 기준보다 좁게 붙은 열은 한 칸으로 합쳐진다.
- 칸마다 여러 줄 글이 든 글 위주 표는 줄과 행을 구분할 근거가 부족하다. clean_grid 검사에서 탈락시켜 바꾸지 않는다.
- 텍스트층이 없는 표(스캔 PDF)에는 쓸 수 없다.
"""

# 표준 라이브러리: html은 칸 글자 이스케이프·복원, itertools.count는 칸 번호 세기, re는 숫자 칸 판별과 태그 제거,
# Counter는 숫자 다중집합, HTMLParser는 모델 표의 행·칸·병합 범위를 읽는다.
import html
from itertools import count
import re
from collections import Counter
from html.parser import HTMLParser

# 내부 모듈: text_layer는 줄 묶기·숫자 토큰·단어 토큰·사각형 계산을 맡는다.
from . import text_layer

# 통화 기호다. 재무 표는 기호를 숫자와 떨어진 왼쪽 칸에 찍는다(3M p15의 "$ ... 0.85").
# 기호만 있는 칸은 오른쪽 값 칸의 앞글자로 붙인다. 글자 정의라 설정값이 아니다.
CURRENCY_SYMBOLS = frozenset("$€£¥")
# 데이터 값 칸의 모양이다. 괄호 음수 (0.54), 부호, 통화 기호, 천 단위 쉼표·소수점, 끝의 %·*를 허용한다.
NUMERIC_CELL = re.compile(r"^[(\-−]?[$€£¥]?\d[\d,.]*\)?[%*]?$")
CELL = re.compile(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>")
CELL_ELEMENT = re.compile(r"(?is)<t[dh][^>]*>.*?</t[dh]>")
TAG = re.compile(r"<[^>]*>")
# 줄 끝에서 하이픈(일반 하이픈·소프트 하이픈 U+00AD)으로 끊긴 단어의 끊긴 자리다. 여러 줄 머리글(compensa- / tion)을
# 이어 읽은 글자는 "compensa- tion"이 되어, 모델이 이어 쓴 "compensation"과 단어 토큰이 달라진다.
LINE_BREAK_HYPHENS = "-\u00ad"
LINE_BREAK_HYPHEN = re.compile(rf"[{LINE_BREAK_HYPHENS}]\s+")


def is_data_value(text: str, year_range: list) -> bool:
    """데이터 값 칸인지 본다. 연도 범위의 정수는 열 머리(2018, 2017)로 보고 값으로 세지 않는다."""
    token = text.replace(" ", "")
    if not NUMERIC_CELL.match(token):
        return False
    return not (token.isdigit() and year_range[0] <= int(token) <= year_range[1])


def ordered_words(words: list[dict], y_tolerance: float) -> str:
    """칸 하나의 단어를 줄 단위로 위→아래, 줄 안은 왼쪽→오른쪽으로 이은 글자다.

    여러 줄 칸(Takeshi Uchiyamada / (Director))을 x 순서로만 이으면 두 줄의 단어가 섞인다.
    """
    lines = text_layer.group_rows(words, y_tolerance)
    return " ".join(w["text"] for line in lines for w in line)


def row_cells(row: list[dict], settings: dict) -> list[dict]:
    """한 줄의 단어를 가로 간격으로 칸으로 나눈다. 통화 기호만 있는 칸은 오른쪽 칸에 붙인다. 반환: [{"text", "x0", "x1"}]."""
    groups: list[list[dict]] = []
    for word in sorted(row, key=lambda w: w["bbox"][0]):
        # 같은 span 안의 이웃 단어는 간격과 관계없이 같은 칸이다(text_layer.row_cells와 같은 규칙).
        if groups and (word["bbox"][0] - max(w["bbox"][2] for w in groups[-1]) < settings["cell_gap"]
                       or text_layer.same_span(groups[-1][-1], word)):
            groups[-1].append(word)
        else:
            groups.append([word])
    cells = []
    for group in groups:
        cell = {"text": ordered_words(group, settings["row_y_tolerance"]),
                "x0": min(w["bbox"][0] for w in group), "x1": max(w["bbox"][2] for w in group)}
        if cells and set(cells[-1]["text"].replace(" ", "")) <= CURRENCY_SYMBOLS:
            cell = {"text": f"{cells[-1]['text']} {cell['text']}", "x0": cells[-1]["x0"], "x1": cell["x1"]}
            cells[-1] = cell
        else:
            cells.append(cell)
    return cells


def column_bands(rows: list[list[dict]]) -> list[list[float]]:
    """데이터 행 칸들의 x 범위를 겹치는 것끼리 합친 열 범위다. 왼쪽→오른쪽 순서."""
    bands: list[list[float]] = []
    for x0, x1 in sorted((c["x0"], c["x1"]) for row in rows for c in row):
        if bands and x0 <= bands[-1][1]:
            bands[-1][1] = max(bands[-1][1], x1)
        else:
            bands.append([x0, x1])
    return bands


def overlap(cell: dict, band: list[float]) -> float:
    return min(band[1], cell["x1"]) - max(band[0], cell["x0"])


def nearest_band(cell: dict, bands: list[list[float]]) -> int:
    return max(range(len(bands)), key=lambda i: overlap(cell, bands[i]))


def merge_continuations(lines: list[list[str]]) -> list[list[str]]:
    """여러 줄로 쓴 행 이름을 한 행으로 합친다.

    - 이름만 있는 줄 다음에 값만 있는 줄: 값이 이름 줄 사이 높이에 찍힌 경우라 합친다.
    - 이름만 있는 줄 다음 줄의 이름이 소문자로 시작: 이름이 다음 줄로 이어진 것이라 합친다(값은 아래 줄 것).
    - 소문자로 시작하는 이름만 있는 줄: 윗줄 이름의 나머지라 윗줄에 붙인다.
    대문자로 시작하는 이름만 있는 줄(구획 이름)은 그대로 둔다.
    """
    merged: list[list[str]] = []
    for line in lines:
        name, values = line[0], line[1:]
        if merged:
            previous = merged[-1]
            previous_name_only = previous[0] and not any(previous[1:])
            if not name and any(values) and previous_name_only:
                merged[-1] = [previous[0], *values]
                continue
            if name[:1].islower() and previous_name_only:
                merged[-1] = [f"{previous[0]} {name}", *values]
                continue
            if name[:1].islower() and not any(values):
                merged[-1] = [f"{previous[0]} {name}", *previous[1:]]
                continue
        merged.append(list(line))
    return merged


def build_grid(words: list[dict], settings: dict, year_range: list) -> dict | None:
    """표 영역 텍스트층 단어로 표를 다시 만든다(열 범위·머리글·데이터 행). 데이터 값이 있는 줄이 없으면 None.

    반환: {"bands": 열 범위, "header": [[(시작 열, 끝 열, 글자)]], "body": [[칸 글자]]}.
    머리글은 연도가 아닌 숫자가 처음 나오는 줄 앞의 줄들이다. 열 범위는 데이터 줄로만 만든다.
    머리글 글자는 가운데 정렬로 열 범위 여러 개를 덮을 수 있어 열 범위를 넓히지 않게 하기 위해서다.
    """
    rows = [row_cells(row, settings) for row in text_layer.group_rows(words, settings["row_y_tolerance"])]
    first = next((i for i, row in enumerate(rows) if any(is_data_value(c["text"], year_range) for c in row)), None)
    if first is None:
        return None
    header_rows, data_rows = rows[:first], rows[first:]
    bands = column_bands(data_rows)
    body = []
    for row in data_rows:
        line = [""] * len(bands)
        for cell in row:
            index = nearest_band(cell, bands)
            line[index] = f"{line[index]} {cell['text']}".strip()
        body.append(line)
    header = []
    for row in header_rows:
        spans = []
        for cell in row:
            covered = [i for i, band in enumerate(bands) if overlap(cell, band) > 0] or [nearest_band(cell, bands)]
            low, high = min(covered), max(covered)
            # 같은 열 범위에 떨어져 찍힌 머리글 조각(Year ended / December 31,)은 한 칸으로 합친다.
            if spans and low <= spans[-1][1]:
                spans[-1] = (spans[-1][0], max(high, spans[-1][1]), f"{spans[-1][2]} {cell['text']}")
            else:
                spans.append((low, high, cell["text"]))
        header.append(spans)
    return {"bands": bands, "header": header, "body": merge_continuations(body)}


def clean_grid(grid: dict) -> bool:
    """텍스트층으로 다시 만든 표로 바꿔도 되는지 본다. 열 범위가 둘 이상이고, 데이터 행마다 비지 않은 칸이 둘 이상이거나
    첫 열만 있는 구획 행이어야 한다. 칸마다 여러 줄 글이 든 표는 이어진 줄이 한 열에만 남아 여기서 탈락한다."""
    if len(grid["bands"]) < 2:
        return False
    for line in grid["body"]:
        filled = sum(bool(v) for v in line)
        if filled < 2 and not (filled == 1 and line[0]):
            return False
    return True


def grid_html(grid: dict) -> str:
    """텍스트층으로 다시 만든 표를 HTML로 쓴다. 머리글 줄은 <th>, 열 범위 여러 개를 덮는 머리글은 colspan이다."""
    width = len(grid["bands"])
    parts = ["<table><thead>"]

    def blank(count):
        return "" if count <= 0 else ("<th></th>" if count == 1 else f'<th colspan="{count}"></th>')

    for spans in grid["header"]:
        parts.append("<tr>")
        column = 0
        for low, high, text in spans:
            parts.append(blank(low - column))
            span = high - low + 1
            attribute = f' colspan="{span}"' if span > 1 else ""
            parts.append(f"<th{attribute}>{html.escape(text, quote=False)}</th>")
            column = high + 1
        parts.append(blank(width - column))
        parts.append("</tr>")
    parts.append("</thead><tbody>")
    for line in grid["body"]:
        parts.append("<tr>" + "".join(f"<td>{html.escape(v, quote=False)}</td>" for v in line) + "</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


class _Cells(HTMLParser):
    """표 HTML의 행별 칸(글자 원문, rowspan, colspan, 태그 위치)을 모은다. 칸 글자를 바꿔 다시 쓰는 데도 쓴다."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.rows: list[list[dict]] = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            if not self.rows:
                self.rows.append([])
            values = dict(attrs)
            self.rows[-1].append({"tag": tag, "rowspan": int(values.get("rowspan") or 1),
                                  "colspan": int(values.get("colspan") or 1)})


def expanded_rows(content: str) -> list[list[str]]:
    """rowspan·colspan을 펼친 행별 칸 글자다. 병합 칸의 글자는 덮은 자리마다 반복한다."""
    parser = _Cells()
    parser.feed(content)
    texts = [html.unescape(TAG.sub(" ", t)).strip() for t in CELL.findall(content)]
    grid: dict[tuple[int, int], str] = {}
    index = 0
    for r, row in enumerate(parser.rows):
        column = 0
        for cell in row:
            while (r, column) in grid:
                column += 1
            text = texts[index] if index < len(texts) else ""
            index += 1
            for dr in range(cell["rowspan"]):
                for dc in range(cell["colspan"]):
                    grid[(r + dr, column + dc)] = text
            column += cell["colspan"]
    height = max((r for r, _ in grid), default=-1) + 1
    width = max((c for _, c in grid), default=-1) + 1
    return [[grid.get((r, c), "") for c in range(width)] for r in range(height)]


def row_alignment(content: str, grid: dict) -> tuple[int, int]:
    """텍스트층 데이터 행 중 숫자가 둘 이상인 행이, 그 숫자를 모두 한 행에 담은 모델 행을 가진 수다. 반환: (맞음, 대상)."""
    model_rows = [Counter(text_layer.numbers(" ".join(row))) for row in expanded_rows(content)]
    aligned = total = 0
    for line in grid["body"]:
        numbers = Counter(n for value in line for n in text_layer.numbers(value))
        if sum(numbers.values()) < 2:
            continue
        total += 1
        aligned += any(not (numbers - row) for row in model_rows)
    return aligned, total


def output_numbers(content: str) -> Counter:
    return Counter(text_layer.numbers(TAG.sub(" ", content)))


def assess(content: str, model_columns: int | None, words: list[dict], settings: dict, year_range: list) -> dict:
    """모델 표를 텍스트층으로 다시 만든 표와 대조한다(계획 2.1절의 대상·채택 조건).

    반환: 텍스트층으로 다시 만든 표, 대조 값, 대상 사유(reasons), 그 표로 바꿀지(replace).
    """
    grid = build_grid(words, settings, year_range)
    if grid is None:
        return {"grid": None, "reasons": [], "replace": False}
    layer = Counter(n for w in words for n in text_layer.numbers(w["text"]))
    missing = layer - output_numbers(content)
    aligned, total = row_alignment(content, grid)
    reasons = []
    if model_columns is not None and model_columns != len(grid["bands"]):
        reasons.append("column_count")
    if missing:
        reasons.append("missing_numbers")
    if aligned < total:
        reasons.append("row_alignment")
    built = grid_html(grid)
    grid_missing = layer - output_numbers(built)
    grid_aligned, grid_total = row_alignment(built, grid)
    acceptable = clean_grid(grid) and not grid_missing and grid_aligned == grid_total
    return {"grid": grid, "grid_html": built, "reasons": reasons, "replace": bool(reasons) and acceptable,
            "evidence": {"text_layer_columns": len(grid["bands"]), "model_columns": model_columns,
                         "missing_numbers": sorted(missing.elements()), "row_alignment": [aligned, total],
                         "grid_clean": clean_grid(grid), "grid_missing_numbers": sorted(grid_missing.elements())}}


def table_tokens(content: str) -> list[str]:
    return text_layer.word_tokens(html.unescape(TAG.sub(" ", content)))


def contains_sequence(tokens: list[str], words: list[str]) -> bool:
    size = len(words)
    return bool(words) and any(tokens[i:i + size] == words for i in range(len(tokens) - size + 1))


def replace_cells(content: str, changes: dict[int, str]) -> str:
    """HTML 칸 번호(나온 순서)별로 칸 안 글자를 바꾼다. 태그와 병합 속성은 그대로 둔다."""
    numbers = count()

    def swap(match):
        index = next(numbers)
        if index not in changes:
            return match.group(0)
        opening = re.match(r"(?is)<t[dh][^>]*>", match.group(0)).group(0)
        closing = match.group(0)[match.group(0).rfind("</"):]
        return f"{opening}{changes[index]}{closing}"

    return CELL_ELEMENT.sub(swap, content)


def cell_glyphs(content: str, cell_boxes: list[list[float]], words: list[dict]) -> dict[int, dict]:
    """칸 상자 안 텍스트층 글자가 한 글자인데 모델 칸이 비었거나 다른 한 글자인 칸이다(P-13).

    칸 상자 수와 HTML 칸 수가 같을 때만 상자와 칸을 순서대로 맞춘다. 다르면 빈 사전을 돌려준다.
    반환: {칸 번호: {"model", "text_layer"}}.
    """
    texts = [html.unescape(TAG.sub("", t)).strip() for t in CELL.findall(content)]
    if len(texts) != len(cell_boxes):
        return {}
    changes = {}
    for index, (text, box) in enumerate(zip(texts, cell_boxes)):
        inside = "".join(w["text"] for w in words if text_layer.center_inside(w["bbox"], box)).strip()
        if len(inside) == 1 and len(text) <= 1 and text != inside:
            changes[index] = {"model": text, "text_layer": inside}
    return changes


def cell_images(content: str, cell_boxes: list[list[float]], images: list[dict], min_coverage: float) -> dict[int, dict]:
    """빈 칸 상자를 PDF 래스터 이미지가 min_coverage 이상 덮는 칸이다(P-09). 칸 상자와 HTML 칸 수가 같을 때만 본다.

    이미지 중심으로 판정하지 않는 이유: UHD 설명서 p8의 아이콘 이미지는 PDF에 칸보다 훨씬 넓은 상자로 놓여
    중심이 옆 칸에 떨어진다. 칸 넓이 중 이미지가 덮는 비율로 본다.
    반환: {칸 번호: {"xref", "bbox"}}. 아이콘의 뜻은 글자로 알 수 없어 그림 표시와 위치만 넣는다.
    """
    texts = [html.unescape(TAG.sub("", t)).strip() for t in CELL.findall(content)]
    if len(texts) != len(cell_boxes):
        return {}
    found = {}
    for index, (text, box) in enumerate(zip(texts, cell_boxes)):
        if text:
            continue
        cell_area = text_layer.area(box)
        image = next((i for i in images
                      if cell_area and text_layer.intersection(i["bbox"], box) / cell_area >= min_coverage), None)
        if image is not None:
            found[index] = {"xref": image.get("xref"), "bbox": image["bbox"]}
    return found


def header_fills(content: str, grid: dict, model_columns: int | None, year_range: list) -> dict[int, dict]:
    """텍스트층 머리글 칸 중 모델 표에 없는 글자를 넣을 자리다(P-14).

    모델 열 수가 텍스트층 열 범위 수와 같을 때만 열 번호로 대응한다. 한 열만 덮는 머리글 칸만 다룬다.
    넣는 곳은 모델의 가장 아래 머리글 행(데이터 값이 처음 나오는 행 바로 위)의 같은 열 칸이다.
    - 그 칸이 비었으면 채운다(fill).
    - 글자가 있고 빠진 글자가 텍스트층에서 더 위 줄에 있으면 앞에 붙인다(prepend). 여러 줄 머리글(Year Elected /
      to Present Position)을 모델이 아래 줄만 옮긴 경우다. 위쪽 빈 행에 따로 넣으면 청킹이 그 행만 머리글로 읽고
      아래 머리글 행을 데이터로 읽는다.
    반환: {HTML 칸 번호: {"text", "column", "mode"}}.
    """
    if model_columns is None or model_columns != len(grid["bands"]) or not grid["header"]:
        return {}
    parser = _Cells()
    parser.feed(content)
    texts = [html.unescape(TAG.sub(" ", t)).strip() for t in CELL.findall(content)]
    # 칸 번호마다 (행, 시작 열, 끝 열)을 펼친 격자 위치로 계산한다.
    occupied: set[tuple[int, int]] = set()
    positions: list[tuple[int, int, int]] = []
    for r, row in enumerate(parser.rows):
        column = 0
        for cell in row:
            while (r, column) in occupied:
                column += 1
            positions.append((r, column, column + cell["colspan"] - 1))
            for dr in range(cell["rowspan"]):
                for dc in range(cell["colspan"]):
                    occupied.add((r + dr, column + dc))
            column += cell["colspan"]
    rows = expanded_rows(content)
    bottom = next((i for i, row in enumerate(rows) if any(is_data_value(v, year_range) for v in row)), len(rows)) - 1
    if bottom < 0:
        return {}
    tokens = table_tokens(content)
    # 텍스트층 머리글 줄을 위→아래로 펼친다. depth는 가장 아래 머리글 줄에서 몇 줄 위인지다.
    pieces = [[depth, low, high, text] for depth, spans in zip(range(len(grid["header"]) - 1, -1, -1), grid["header"])
              for low, high, text in spans]
    # 줄 끝 하이픈으로 끊긴 조각은 같은 열의 다음 줄 조각 앞에 붙인다. 줄마다 따로 보면 "compensa"만으로는 모델 표에서 찾지 못한다.
    for i, piece in enumerate(pieces):
        if not piece[3].rstrip().endswith(tuple(LINE_BREAK_HYPHENS)):
            continue
        below = next((other for other in pieces[i + 1:] if other[0] < piece[0] and other[1:3] == piece[1:3]), None)
        if below is not None:
            below[3] = f"{piece[3].rstrip()} {below[3]}"
            piece[3] = ""
    fills: dict[int, dict] = {}
    # 같은 칸에 위 줄 글자가 여럿이면 위 줄이 앞에 오도록 차례로 붙인다.
    for depth, low, high, text in pieces:
        words = text_layer.word_tokens(text)
        # 줄 끝 하이픈을 이은 형태로도 찾는다. 둘 중 하나라도 모델 표에 있으면 빠진 글자가 아니다.
        joined = text_layer.word_tokens(LINE_BREAK_HYPHEN.sub("", text))
        if low != high or not words or contains_sequence(tokens, words) or contains_sequence(tokens, joined):
            continue
        index = next((i for i, (row, start, end) in enumerate(positions)
                      if row == bottom and start == low and end == low), None)
        if index is None:
            continue
        if index in fills:
            fills[index]["text"] = f"{fills[index]['text']} {text}"
        elif not texts[index]:
            fills[index] = {"text": text, "column": low, "mode": "fill"}
        elif depth > 0:
            fills[index] = {"text": text, "column": low, "mode": "prepend"}
    return fills
