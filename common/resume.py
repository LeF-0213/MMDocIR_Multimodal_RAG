"""도중에 멈춘 단계 실행을 같은 출력 폴더에서 이어 하기 위한 공통 함수다.

모델을 쓰는 후처리·임베딩·검색 단계(ocr_agreement, table_resplit, caption, embedding, retrieval)가 같은 규칙을 쓴다.
- 단계는 처리 단위(영역·표·그림·배치·쌍)마다 결과를 JSONL에 한 줄씩 바로 덧붙인다. 줄이 있으면 그 단위는 끝난 것이다.
- --resume <출력 폴더>로 다시 실행하면 처음 실행의 run.json과 지금 설정·입력이 같은지 확인하고, 줄이 없는 단위만 처리한다.
- 이어 한 시각과 그때까지 끝난 단위 수, 그때의 코드 해시는 resumes.jsonl에 덧붙인다. 처음 실행의 run.json은 바꾸지 않는다.
- 최종 결과 파일(요약 등)이 이미 있는 폴더는 이어 하지 않는다. 끝난 실행의 결과를 바꾸지 않기 위해서다.
- 한 줄을 쓰는 도중 강제 종료되면 마지막 줄이 줄바꿈 없이 잘려 남는다(긴 줄은 여러 번에 나눠 디스크로 간다). 이어 할 때
  그 잘린 줄만 잘라 내고, 잘라 낸 바이트 수를 resumes.jsonl에 남긴다. 그 단위는 결과가 없는 것으로 보고 다시 처리한다.

2026-12-02 추가. 컨테이너 메모리 한도(16GiB)에서 다른 작업 때문에 모델 실행이 강제 종료되고(OOM kill),
새벽 0~6시에만 모델을 돌리기로 해 6시에 끊긴 실행을 다음 날 이어 가야 하기 때문이다.
입력은 출력 폴더 경로와 비교할 run.json 필드, 출력은 읽은 행 목록이다. 모델은 import하지 않는다.
단계는 이어 하기에 필요한 중간 결과 파일을 만든 뒤 announce_output으로 출력 폴더 경로를 한 줄 출력한다. 야간 실행(tools/night_run.py)이 이 줄을 읽어 6시에 끊긴
단계를 다음 날 어느 폴더로 이어 할지 안다. 출력 폴더는 모델을 올린 뒤에 만들어지는 단계도 있어 실행 시작 전에는 알 수 없다.
"""

# 표준 라이브러리: datetime은 이어 한 시각(UTC), json은 JSONL, Path는 경로다.
from datetime import datetime, timezone
import json
from pathlib import Path

# 내부 모듈: common.files.read_json은 처음 실행의 run.json을 엄격하게 읽는다.
from .files import read_json

RESUMES_FILE = "resumes.jsonl"


def read_rows(path: Path) -> list[dict]:
    """처리 단위 결과 JSONL의 행이다. 파일이 없으면 빈 목록이다.

    마지막 줄이 줄바꿈 없이 끝났으면 쓰는 도중 강제 종료된 것이다. 그 뒤에 덧붙이면 깨진 줄이 중간에 남으므로 멈추고 알린다.
    """
    path = Path(path)
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    if text and not text.endswith("\n"):
        raise ValueError(f"마지막 줄이 끝나지 않은 중간 결과입니다(쓰는 도중 종료): {path}")
    return [json.loads(line) for line in text.splitlines()]


def append_row(stream, row: dict) -> None:
    """한 줄을 덧붙이고 바로 디스크로 내보낸다. 강제 종료돼도 그때까지 쓴 줄은 남는다."""
    stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    stream.flush()


def announce_output(output: Path) -> None:
    """출력 폴더 경로를 {"output_dir": ...} JSON 한 줄로 바로 출력한다(버퍼에 남지 않게 flush)."""
    print(json.dumps({"output_dir": str(output)}, ensure_ascii=False), flush=True)


def check_resume(output: Path, run_file: str, expected: dict, final_files: list[str],
                 required: tuple[str, ...] = ()) -> dict:
    """output이 이어 할 수 있는 폴더인지 확인하고 처음 실행의 run.json을 돌려준다. 파일을 바꾸지 않는다.

    expected: run.json에서 지금 값과 같아야 하는 필드(설정, 입력 실행 경로·해시 등). 하나라도 다르면 거부한다.
    final_files: 실행이 끝까지 가야 생기는 파일 이름. 하나라도 있으면 이미 끝났거나 마무리 도중 멈춘 폴더라 거부한다.
    required: 이어 하기에 필요한 중간 결과 경로(output 기준). 없으면 이어 하기 기능 이전 코드로 만든 폴더라 거부한다.
    """
    output = Path(output)
    first = read_json(output / run_file)
    different = sorted(key for key, value in expected.items() if first.get(key) != value)
    if different:
        raise ValueError(f"이어 할 폴더의 run.json이 지금과 다릅니다({', '.join(different)}): {output}")
    finished = [name for name in final_files if (output / name).exists()]
    if finished:
        raise ValueError(f"이미 마무리를 시작했거나 끝난 폴더라 이어 하지 않습니다({', '.join(finished)}): {output}")
    absent = [name for name in required if not (output / name).exists()]
    if absent:
        raise ValueError(f"이어 하기에 필요한 중간 결과가 없습니다({', '.join(absent)}). 이어 하기 이전 코드로 만든 폴더입니다: {output}")
    return first


def drop_unfinished_line(path: Path) -> int:
    """마지막 줄이 줄바꿈 없이 끝났으면 그 줄을 잘라 내고 잘라 낸 바이트 수를 돌려준다. 파일이 없거나 온전하면 0이다."""
    path = Path(path)
    if not path.exists():
        return 0
    data = path.read_bytes()
    if not data or data.endswith(b"\n"):
        return 0
    keep = data.rfind(b"\n") + 1
    with path.open("r+b") as stream:
        stream.truncate(keep)
    return len(data) - keep


def record_resume(output: Path, row_files: list[str], done, code_sha256: dict) -> None:
    """row_files(output 기준 JSONL)의 잘린 마지막 줄을 잘라 낸 뒤, 이어 한 시각·잘라 낸 바이트 수·끝난 단위 수(done 함수가
    잘라 낸 뒤 센 값)·지금 코드 해시를 resumes.jsonl에 덧붙인다. done은 인자 없는 함수다(잘라 낸 뒤에 세야 하므로)."""
    output = Path(output)
    dropped = {name: drop_unfinished_line(output / name) for name in row_files}
    with (output / RESUMES_FILE).open("a", encoding="utf-8") as stream:
        append_row(stream, {"resumed_at_utc": datetime.now(timezone.utc).isoformat(),
                            "dropped_unfinished_line_bytes": {k: v for k, v in dropped.items() if v}, "done": done(),
                            "code_sha256": code_sha256})
