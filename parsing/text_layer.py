"""저장된 페이지 JSON의 PDF 텍스트층(native.raw)을 단어·줄·숫자 단위로 꺼내는 순수 함수 모음이다.

전체 위치: 파싱 결과(page_N.json) → 규칙 검사(quality_checks)·파생 보정(enrich)이 모델 출력과 대조할 근거로 읽는다.
입력: page.get_text("dict")가 만든 블록 → 줄 → span 구조. 좌표는 회전 전 PDF point이고 원점은 왼쪽 위다.
출력: 단어·줄의 글자와 사각형(PDF point), 숫자 토큰 목록. 원본 기록은 바꾸지 않는다.

한계
- span 안 단어의 좌표는 span 폭을 글자 수로 나눠 어림한다. 비례폭 글꼴에서는 단어 경계가 몇 point 어긋날 수 있다.
  PyMuPDF "rawdict"의 글자별 좌표는 저장하지 않아 쓸 수 없다.
- 텍스트층은 모델이 아닌 원문 글자이지만, 이미지 속 글자는 없고 읽기 순서·표 구조도 없다.
- 회전이 있는 페이지는 텍스트층 좌표와 블록 좌표의 기준이 같은지 확인하지 않았으므로 호출부가 걸러야 한다.
"""

# 표준 라이브러리: re는 단어·숫자 토큰 분리, unicodedata는 한중일 문자 판별과 단어 토큰의 호환 정규화(NFKC)에 쓴다.
import re
import unicodedata

# 숫자 토큰이다. 천 단위 쉼표·소수점을 한 토큰으로 보고, 앞의 음수 기호(하이픈·유니코드 마이너스)를 함께 잡는다.
# 기호 바로 앞이 글자·숫자면 음수가 아니라 기간·범위 표기(2010-2015)의 연결 기호로 보고 기호를 빼고 읽는다.
NUMBER = re.compile(r"(?:(?<![\w.])[-\u2212])?\d+(?:[.,]\d+)*")
# 단어 비교용 토큰이다. 대소문자를 접어 같은 단어로 본다.
WORD = re.compile(r"\w+")


def has_text_layer(record: dict) -> bool:
    """텍스트층 추출이 성공했고 회전이 없는 페이지인지 본다. 아니면 텍스트층 신호를 계산하지 않는다."""
    native = record.get("native") or {}
    geometry = record.get("geometry") or {}
    return native.get("status") == "ok" and geometry.get("rotation_degrees") == 0


def text_lines(record: dict) -> list[dict]:
    """텍스트층의 줄 목록이다. 빈 줄은 뺀다. 반환: [{"text", "bbox", "size"}].

    size는 줄 안 span 글꼴 크기(PyMuPDF span "size", PDF point)의 최댓값이다. 크기가 없는 span만 있으면 None이다.
    """
    lines = []
    for block in (record.get("native") or {}).get("raw", {}).get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(span.get("text", "") for span in spans)
            sizes = [span["size"] for span in spans if "size" in span]
            if text.strip():
                lines.append({"text": text, "bbox": list(line["bbox"]), "size": max(sizes) if sizes else None})
    return lines


def text_words(record: dict, join_gap_em: float) -> list[dict]:
    """텍스트층의 단어 목록이다. 반환: [{"text", "bbox", "span", "last_span", "size"}].

    줄 안 span을 차례로 이어 글자마다 x 범위를 어림하고(span 폭을 글자 수로 나눔) 공백에서 단어를 나눈다.
    - 앞 span 끝과 뒤 span 시작에 공백이 없고 둘 사이 간격이 글꼴 크기의 join_gap_em배 이하면 한 단어로 잇는다.
      작은 대문자처럼 글꼴이 바뀌는 단어(RAG p6 `S`+`UMMARY`)가 한 span씩 나뉘어 있기 때문이다. 간격이 더 넓으면 다른 단어로 본다.
    - span·last_span은 단어의 첫 글자·끝 글자가 든 span 번호(페이지 안에서 고유)다. 칸 나누기가 같은 span 안에서는 나누지 않는 데 쓴다.
    - size는 단어 글자들의 span 글꼴 크기 최댓값(PDF point)이다. 크기가 없는 span만 있으면 None이다.
    """
    words = []
    span_id = 0
    for block in (record.get("native") or {}).get("raw", {}).get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            # 글자 목록: (글자, x0, x1, y0, y1, span 번호, 글꼴 크기). 이어지지 않는 span 사이에는 공백 글자를 끼운다.
            chars = []
            previous = None
            for span in line.get("spans", []):
                text = span.get("text", "")
                x0, y0, x1, y1 = span["bbox"]
                span_id += 1
                if not text or x1 <= x0:
                    continue
                size = span.get("size")
                if previous is not None and not previous["text"][-1].isspace() and not text[0].isspace():
                    gap = x0 - previous["bbox"][2]
                    sizes = [v for v in (size, previous.get("size")) if v is not None]
                    # 글꼴 크기를 모르면 잇지 않는다(간격의 기준이 없다).
                    if not sizes or gap > join_gap_em * max(sizes):
                        chars.append((" ", x0, x0, y0, y1, span_id, size))
                step = (x1 - x0) / len(text)
                chars += [(ch, x0 + step * i, x0 + step * (i + 1), y0, y1, span_id, size) for i, ch in enumerate(text)]
                previous = span
            word = []
            for item in chars + [(" ", 0, 0, 0, 0, None, None)]:
                if not item[0].isspace():
                    word.append(item)
                    continue
                if word:
                    sizes = [c[6] for c in word if c[6] is not None]
                    words.append({"text": "".join(c[0] for c in word),
                                  "bbox": [word[0][1], min(c[3] for c in word), word[-1][2], max(c[4] for c in word)],
                                  "span": word[0][5], "last_span": word[-1][5], "size": max(sizes) if sizes else None})
                    word = []
    return words


def same_span(left: dict, right: dict) -> bool:
    """두 이웃 단어가 한 span 안에 있는지 본다. span 번호가 없는 단어(손으로 만든 입력)는 같은 span으로 보지 않는다."""
    return left.get("last_span") is not None and left.get("last_span") == right.get("span")


def area(box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def intersection(a, b) -> float:
    return area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])


def center_inside(box, region) -> bool:
    """box의 중심이 region 안에 있는지 본다. 경계에 걸친 글자를 한 영역에만 넣기 위해 중심을 쓴다."""
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return region[0] <= cx <= region[2] and region[1] <= cy <= region[3]


def numbers(text: str) -> list[str]:
    """숫자 토큰을 정규화해 돌려준다. 유니코드 마이너스는 하이픈으로, 천 단위 쉼표는 지운다."""
    found = []
    for token in NUMBER.findall(text):
        token = token.replace("−", "-")
        # 쉼표 뒤가 정확히 세 자리씩이면 천 단위 구분으로 보고 지운다. 그 밖의 쉼표(소수 쉼표 등)는 둔다.
        if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", token):
            token = token.replace(",", "")
        found.append(token)
    return found


def word_tokens(text: str) -> list[str]:
    """단어 비교용 토큰이다. 유니코드 호환 정규화(NFKC)로 아래 첨자·합자·전각 글자를 기본 글자로 바꾼 뒤 대소문자를 접는다.

    모델은 CO₂처럼 첨자로 쓰고 텍스트층은 CO2로 쓰는 경우가 있어(Toyota p21), 정규화하지 않으면 같은 단어를 다르게 센다.
    """
    return [w.casefold() for w in WORD.findall(unicodedata.normalize("NFKC", text))]


def is_cjk(character: str) -> bool:
    """한중일 문자(한자·히라가나·가타카나·한글)인지 본다. 유니코드 문자 이름으로 판별한다."""
    name = unicodedata.name(character, "")
    return name.startswith(("CJK UNIFIED", "CJK COMPATIBILITY IDEOGRAPH", "HIRAGANA", "KATAKANA", "HANGUL"))


def group_rows(words: list[dict], y_tolerance: float) -> list[list[dict]]:
    """단어를 세로 중심 차가 y_tolerance 이하인 줄로 묶고 줄 안은 x 순서로 둔다."""
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["bbox"][1] + w["bbox"][3]) / 2):
        center = (word["bbox"][1] + word["bbox"][3]) / 2
        if rows and abs(center - rows[-1][-1]["_center"]) <= y_tolerance:
            rows[-1].append({**word, "_center": center})
        else:
            rows.append([{**word, "_center": center}])
    return [sorted(row, key=lambda w: w["bbox"][0]) for row in rows]


def row_cells(row: list[dict], cell_gap: float) -> int:
    """한 줄의 단어를 가로 간격이 cell_gap 미만이면 같은 칸으로 묶어 칸 수를 센다.

    같은 span 안의 이웃 단어는 간격과 관계없이 같은 칸이다. 단어 좌표는 글자 수 비례 어림이라 공백 두 칸이 칸 간격만큼 벌어져 보일 수 있다
    (UHD p8 `Open OSD Menu`, 3M p15 `Year ended  December 31,`).
    """
    cells = 1 if row else 0
    for left, right in zip(row, row[1:]):
        if right["bbox"][0] - left["bbox"][2] >= cell_gap and not same_span(left, right):
            cells += 1
    return cells
