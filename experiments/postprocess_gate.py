"""같은 파싱 입력의 두 청킹 실행(이전·이후)을 비교해 27쪽 후처리 만족 기준 B1·B2를 재는 CLI다.

전체 위치: 파싱 → 후처리(표 재분할·보강·캡션) → 청킹(outputs/chunking_*) → 기준 확인〔현재〕 → (통과하면) 404쪽에 같은 후처리 적용
기준(docs/planning/PARSING_PARTIAL_ISSUES_PLAN.md 7.1절, 2026-11-22 확정)
- B1: 이후 실행에서 품질 신호가 붙은 청크 수가 이전보다 늘지 않는다. 이전 실행에 없던 신호 규칙(new_rules)은 따로 센다.
- B2: 텍스트층 있는 페이지에서 최종 청크 글에 든 텍스트층 단어 비율이 이전보다 낮지 않다.
  표 블록 영역 안 텍스트층 숫자 중 그 페이지 청크 글에 없는 숫자가 0개다.
입력: 두 청킹 실행 폴더의 chunks.jsonl·summary.json·run.json, 그 입력 파싱 실행의 페이지 JSON(텍스트층·블록).
두 입력 파싱 실행은 같지 않아도 되지만 선정 목록(selection.json, 문서·페이지)은 같아야 한다. 2026-11-23 줄 방향 판정 수정으로
파싱 자체가 바뀌어, 이전 결과와 파싱+후처리 전체를 같은 페이지에서 비교하기 위해서다. 이때 파싱 몫과 후처리 몫은 이 비교로 나눌 수 없다.
출력: 표준 출력 JSON(파일을 만들지 않는다). 결과는 파싱 기록에 옮겨 적는다.

계산
- 텍스트층 단어·숫자는 규칙 검사와 같은 함수(text_layer.text_words·word_tokens·numbers, 단어 잇기 기준 LIMITS)로 뽑는다.
- 보존률 = 영역 기준으로 찾은 텍스트층 단어 수 합 ÷ 텍스트층 단어 수 합(마이크로 평균). 영역 기준 찾기는 region_matches에 있다.
  텍스트층 단어는 그 단어 중심을 담은 청크 블록 상자의 청크 글에서만 찾고, 청크 글 단어 하나는 텍스트층 단어 하나만 채운다.
  어느 청크 블록 상자에도 들지 않은 단어(제목·꼬리말 등)만 페이지에서 쓰고 남은 청크 글 단어로 찾는다.
- 2026-11-23 측정 변경: 처음에는 페이지 단위 다중집합 겹침이었다. 이 방식은 한 블록에서 반복된 글(병합 칸 값을 칸마다
  되풀이한 표 등)이 다른 블록에서 빠진 같은 단어를 대신 채웠다. 27쪽 판정에서 Toyota p32가 표 영역 안(461/461)과 밖(825/901)
  모두 전후가 같은데 페이지 수치만 6단어 줄어 드러났다. 결과를 본 뒤 바꾼 측정이라 기록에 그 사실을 남기고,
  예전 수치도 page_multiset으로 함께 낸다.
- 표 숫자 누락은 이후 실행 기준으로만 센다(표 블록은 이후 실행의 입력 파싱 페이지 JSON의 table 라벨 블록이다).
  표 재분할 조각처럼 파생 블록이 표를 나눠도 같은 페이지 청크 글에서 찾으므로 누락으로 세지 않는다.
한계: 단어가 청크에 있는지만 보고 순서·표 칸 위치가 맞는지는 보지 않는다.
"""

# 표준 라이브러리: argparse는 CLI, Counter는 단어 다중집합, json은 입출력, Path는 경로다.
import argparse
from collections import Counter
import json
from pathlib import Path

# 내부 모듈: common.files는 엄격한 JSON 읽기, parsing.text_layer는 텍스트층 단어·숫자와 사각형 계산,
# parsing.quality_checks.LIMITS는 단어 잇기 기준(규칙 검사와 같은 값), parsing.result_store.SELECTION_FILE은 실행 폴더의 선정 목록 파일 이름이다.
from common.files import read_json
from parsing.result_store import SELECTION_FILE
from parsing import text_layer
from parsing.quality_checks import LIMITS

TABLE_LABEL = "table"


def load_chunks(run: Path) -> dict:
    """청킹 실행의 {page_json: [청크 글]}, {page_json: [청크(글·블록 ID·블록 상자)]}와 요약·입력 실행 경로다."""
    pages, chunks = {}, {}
    for line in (run / "chunks.jsonl").read_text(encoding="utf-8").splitlines():
        chunk = json.loads(line)
        page_json = chunk["source"]["page_json"]
        pages.setdefault(page_json, []).append(chunk["text"])
        chunks.setdefault(page_json, []).append({
            "text": chunk["text"], "element_ids": [b["element_id"] for b in chunk["blocks"]],
            "boxes": [b["bbox_pdf_points"] for b in chunk["blocks"] if b.get("bbox_pdf_points")]})
    summary = read_json(run / "summary.json")
    return {"pages": pages, "chunks": chunks, "summary": summary, "input_run": Path(summary["input_run"])}


def flag_counts(summary: dict) -> dict:
    """요약의 신호 규칙별 청크 수와 신호가 붙은 청크 수다."""
    chunks = summary["chunks"]
    return {"flagged": chunks["flagged"], "by_flag": chunks.get("by_flag", {})}


def page_words(record: dict) -> tuple[list[str], list[dict]]:
    """텍스트층 단어 토큰 목록과 단어 기록이다. 텍스트층 없는 페이지는 빈 목록이다."""
    if not text_layer.has_text_layer(record):
        return [], []
    words = text_layer.text_words(record, LIMITS["span_join_max_gap_em"])
    return [token for word in words for token in text_layer.word_tokens(word["text"])], words


def chunk_groups(chunks: list[dict]) -> list[dict]:
    """같은 블록을 나눠 가진 청크(길이 맞추기로 나뉜 조각)를 한 묶음으로 합친다. 묶음은 블록 상자와 글 단어 다중집합이다."""
    groups: list[dict] = []
    for chunk in chunks:
        ids = set(chunk["element_ids"])
        joined = [g for g in groups if g["ids"] & ids]
        merged = {"ids": ids, "boxes": list(chunk["boxes"]), "pool": Counter(text_layer.word_tokens(chunk["text"]))}
        for g in joined:
            merged["ids"] |= g["ids"]
            merged["boxes"] += g["boxes"]
            merged["pool"] += g["pool"]
            groups.remove(g)
        groups.append(merged)
    return groups


def region_matches(words: list[dict], chunks: list[dict]) -> tuple[int, int]:
    """(텍스트층 단어 토큰 수, 찾은 수)다. words는 {"text","bbox"}, chunks는 {"text","element_ids","boxes"}다.

    단어마다 중심을 담은 블록 상자의 묶음에서 먼저 찾고, 찾으면 그 묶음 단어 하나를 쓴다. 어느 상자에도 들지 않는 단어는
    모든 묶음의 남은 단어에서 찾는다. 단어 순서대로 처리하므로 상자가 겹치면 앞 단어가 먼저 쓴다.
    """
    groups = chunk_groups(chunks)
    total = found = 0
    outside = []
    for word in words:
        homes = [g for g in groups if any(text_layer.center_inside(word["bbox"], box) for box in g["boxes"])]
        for token in text_layer.word_tokens(word["text"]):
            total += 1
            if not homes:
                outside.append(token)
                continue
            home = next((g for g in homes if g["pool"][token] > 0), None)
            if home is not None:
                home["pool"][token] -= 1
                found += 1
    rest = sum((g["pool"] for g in groups), Counter())
    for token in outside:
        if rest[token] > 0:
            rest[token] -= 1
            found += 1
    return total, found


def preservation(run: dict) -> dict:
    """텍스트층 있는 페이지의 단어 보존률(영역 기준, 마이크로 평균)과 예전 페이지 단위 다중집합 수치다."""
    total = matched = pages = page_multiset = 0
    for path in sorted(run["input_run"].glob("documents/*/page_*.json")):
        record = read_json(path)
        truth, words = page_words(record)
        if not truth:
            continue
        page_json = path.relative_to(run["input_run"]).as_posix()
        count, found = region_matches(words, run["chunks"].get(page_json, []))
        total += count
        matched += found
        text = [t for chunk in run["pages"].get(page_json, []) for t in text_layer.word_tokens(chunk)]
        page_multiset += sum((Counter(truth) & Counter(text)).values())
        pages += 1
    return {"pages": pages, "text_layer_words": total, "matched": matched, "rate": matched / total if total else None,
            "page_multiset": {"matched": page_multiset, "rate": page_multiset / total if total else None}}


def missing_table_numbers(run: dict) -> list[dict]:
    """표 블록 영역 안 텍스트층 숫자 중 그 페이지 청크 글에 없는 숫자(다중집합 차이)다."""
    missing = []
    for path in sorted(run["input_run"].glob("documents/*/page_*.json")):
        record = read_json(path)
        _, words = page_words(record)
        if not words:
            continue
        page_json = path.relative_to(run["input_run"]).as_posix()
        chunk_numbers = Counter(n for text in run["pages"].get(page_json, []) for n in text_layer.numbers(text))
        for block in (record.get("parsing") or {}).get("blocks", []):
            box = block.get("bbox_pdf_points")
            if block["label"] != TABLE_LABEL or not box:
                continue
            numbers = Counter(n for w in words if text_layer.center_inside(w["bbox"], box)
                              for n in text_layer.numbers(w["text"]))
            lost = numbers - chunk_numbers
            if lost:
                missing.append({"page_json": page_json, "element_id": block["element_id"], "numbers": sorted(lost.elements())})
    return missing


def gate(before: Path, after: Path, new_rules: list[str]) -> dict:
    """B1·B2 판정이다. 두 입력 파싱 실행의 선정 목록(문서·페이지)이 다르면 페이지 비교가 뜻이 없어 멈춘다."""
    old, new = load_chunks(before), load_chunks(after)
    if read_json(old["input_run"] / SELECTION_FILE) != read_json(new["input_run"] / SELECTION_FILE):
        raise ValueError("두 청킹 실행의 입력 파싱 실행이 다룬 문서·페이지가 다릅니다.")
    old_flags, new_flags = flag_counts(old["summary"]), flag_counts(new["summary"])
    new_only = {rule: count for rule, count in new_flags["by_flag"].items() if rule in new_rules}
    old_kept = {rule: count for rule, count in new_flags["by_flag"].items() if rule not in new_rules}
    kept_old, kept_new = preservation(old), preservation(new)
    lost_numbers = missing_table_numbers(new)
    return {"before": str(before), "after": str(after),
            "input_runs": {"before": str(old["input_run"]), "after": str(new["input_run"])},
            "B1": {"before": old_flags, "after": new_flags, "new_rules": new_only,
                   "after_without_new_rules": old_kept,
                   # 신호 규칙별 청크 수의 합이 늘지 않아야 한다(새 규칙 제외). 한 청크에 신호가 여럿이면 여러 번 센다.
                   "pass": sum(old_kept.values()) <= sum(old_flags["by_flag"].values())},
            "B2": {"before": kept_old, "after": kept_new, "missing_table_numbers": lost_numbers,
                   "pass": (kept_new["rate"] or 0) >= (kept_old["rate"] or 0) and not lost_numbers}}


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="27쪽 후처리 만족 기준 B1·B2")
    cli.add_argument("--before", type=Path, required=True, help="이전 청킹 실행 폴더")
    cli.add_argument("--after", type=Path, required=True, help="이후 청킹 실행 폴더")
    cli.add_argument("--new-rule", action="append", default=[], help="이전 실행에 없던 신호 규칙(따로 센다, 여러 번 줄 수 있음)")
    options = cli.parse_args(argv)
    try:
        print(json.dumps(gate(options.before, options.after, options.new_rule), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        cli.exit(2, f"기준 확인 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
