"""모델을 쓰는 단계를 정해 둔 시간대(예: 한국 시각 0시~6시)에만 차례로 실행하고, 시간대가 끝나 멈춘 단계는 다음 시간대에 이어 하는 도구다.

전체 위치: 파이프라인 단계 자체가 아니다. 인식기 일치·캡션·표 재분할·임베딩·검색 같은 단계 명령을 받아 실행 시각만 관리한다.
왜 필요한가(2026-12-02)
- 컨테이너 메모리 한도(16GiB)를 다른 작업과 나눠 써서 낮에 모델을 돌리면 강제 종료(OOM kill)됐다. 모델 실행은 밤에만 하기로 했다.
- 이 컨테이너에는 cron·at이 없다. 그래서 이 프로세스가 시간대 시작까지 기다렸다가 단계를 실행하고, 끝 시각에 멈추게 한다.

입력(실행 인자): 시간대 시작·끝 시각과 시간대 이름, 단계 명령(--step, 실행 순서대로 여러 번), 끝 시각에 보낸 종료 신호 뒤 기다릴 초,
                단계마다 허용할 실패 횟수.
출력: 표준 출력에 JSON 한 줄씩(이 도구의 기록)과 단계가 출력한 줄을 그대로 낸다. 띄울 때 로그 파일 하나에 덧붙이도록(>>) 돌린다.
      이 도구가 만드는 파일은 없다. 단계 결과는 각 단계가 outputs/에 만든다.

동작
1. 띄우자마자 단계마다 명령에 --check를 붙여 돌려 본다. 설정 오류를 시간대가 시작한 뒤에야 알지 않기 위해서다(모델을 올리지 않는 확인).
2. 시간대 시작까지 기다린 뒤 단계를 순서대로 하나씩 실행한다. 앞 단계가 끝나야 다음 단계를 시작한다(모델 둘을 동시에 올리지 않는다).
3. 단계는 이어 하기에 필요한 중간 결과 파일을 만든 뒤 {"output_dir": ...} 한 줄을 출력한다(common/resume.announce_output).
   그 경로를 기억해 둔다. 그 줄 전에 멈춘 단계는 이어 할 폴더가 없어 다음 시간대에 새로 시작한다.
4. 끝 시각이 되면 단계의 프로세스 그룹 전체에 SIGTERM을 보내고, grace_seconds 안에 끝나지 않으면 SIGKILL을 보낸다.
   인식기 일치 단계는 인식기를 자식 프로세스로 띄우므로 그룹 전체에 보낸다. 단계는 처리 단위마다 결과를 바로 써 두므로 잃는 것은
   처리 중이던 단위 하나뿐이다.
5. 다음 시간대에는 멈춘 단계를 --resume <기억한 폴더>로 이어 하고, 끝난 단계는 건너뛴다.
6. 단계가 오류로 끝나면(종료 코드가 0이 아님) 그 시간대는 멈추고 다음 시간대에 이어 한다. 메모리 부족처럼 다시 하면 될 수 있는 오류를
   기다려 보기 위해서다. 한 단계가 연달아 max_failures번을 넘게 실패하면 도구를 끝낸다(설정 오류처럼 반복되는 실패를 매일 되풀이하지 않게).
   다만 출력 폴더에 요약 파일(summary.json)이 있으면 단계는 끝까지 간 것이다(빠진 항목이 있어 종료 코드 1을 내는 임베딩 등). 끝난 것으로 본다.
7. 이 도구가 SIGTERM·SIGINT를 받으면 실행 중인 단계의 프로세스 그룹을 먼저 끝낸 뒤 멈춘다. 단계는 새 세션이라 신호를 함께 받지 않는다.

한계
- 이 프로세스가 기억한 폴더는 메모리에만 있다. 컨테이너가 다시 시작되면 기억이 사라지므로, 다시 띄울 때 멈춘 단계 명령에
  --resume <폴더>를 직접 붙인다(로그의 output_dir 줄에 경로가 있다).
- 한 단계가 출력 폴더를 둘 이상 만들고 끝나지 못하면(임베딩을 채널 여럿이나 청킹 실행 여럿으로 돌릴 때) 어느 폴더로 이어 할지
  정할 수 없어 멈춘다. 임베딩은 --channel과 설정의 청킹 실행을 하나씩 두어 단계를 나눈다.
- 띄울 때의 --check는 설정·입력만 확인한다. --resume <폴더>를 붙여 다시 띄운 단계가 그 폴더를 이어 할 수 있는지(설정이 같은지)는
  시간대가 시작해 단계를 실행해야 알 수 있다.
- 시간대 안에서 단계가 일찍 끝나면 다음 단계를 바로 시작한다. 마지막 단계가 끝나면 도구도 끝난다.
"""

# 표준 라이브러리: argparse는 CLI, datetime·zoneinfo는 시간대가 있는 시각 계산, json은 기록 줄, os·signal은 프로세스 그룹 종료,
# shlex는 단계 명령 문자열을 셸 없이 인자 목록으로 나누기, subprocess는 단계 실행, sys는 표준 출력, threading은 단계 출력을
# 읽으면서 끝 시각을 기다리기, time.sleep은 시간대 시작까지 기다리기다.
import argparse
from datetime import datetime, timedelta, time as clock
import json
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from zoneinfo import ZoneInfo

# 기본값(실행 인자로 바꿀 수 있다)
# GRACE_SECONDS: SIGTERM 뒤 SIGKILL까지 기다리는 초. 단계는 줄 단위로 바로 써 두므로 길게 기다릴 이유가 없다.
#   다만 자식 프로세스가 정리될 시간을 조금 준다.
# MAX_FAILURES: 한 단계가 오류로 끝나도 다음 시간대에 다시 해 보는 횟수. 2026-11-27·11-30에 메모리 부족 종료가 두 번 있었다.
GRACE_SECONDS = 60
MAX_FAILURES = 2
RESUME_OPTION, CHECK_OPTION = "--resume", "--check"
# 단계가 끝까지 가면 출력 폴더에 쓰는 요약 파일 이름이다(모든 모델 단계가 같은 이름을 쓴다).
SUMMARY_FILE = "summary.json"
# 지금 실행 중인 단계 프로세스다. 이 도구가 종료 신호를 받으면 이 프로세스의 그룹을 끝낸다.
RUNNING = []


def log(event: str, **fields) -> None:
    """이 도구의 기록 한 줄이다. 단계 출력과 구분하도록 "night_run" 키를 둔다."""
    print(json.dumps({"night_run": event, "at": datetime.now().astimezone().isoformat(), **fields}, ensure_ascii=False),
          flush=True)


def parse_clock(text: str) -> clock:
    """"HH:MM" 형식의 시각이다."""
    return datetime.strptime(text, "%H:%M").time()


def window(now: datetime, start: clock, end: clock) -> tuple[datetime, datetime]:
    """now가 속한 시간대, 없으면 다음 시간대의 (시작, 끝) 시각이다. now는 시간대 정보가 있는 시각이다.

    끝이 시작보다 이르거나 같으면 자정을 넘는 시간대다(예: 22:00~04:00). 어제·오늘·내일 시작하는 시간대를 차례로 보고
    끝이 now보다 뒤인 첫 시간대를 고른다. now가 그 시작보다 앞이면 다음 시간대, 시작과 끝 사이면 지금 시간대다.
    """
    overnight = end <= start
    for offset in (-1, 0, 1):
        day = now.date() + timedelta(days=offset)
        begin = datetime.combine(day, start, tzinfo=now.tzinfo)
        finish = datetime.combine(day + timedelta(days=1 if overnight else 0), end, tzinfo=now.tzinfo)
        if now < finish:
            return begin, finish
    raise AssertionError("내일 시작하는 시간대의 끝은 항상 now보다 뒤다.")


def split_resume(command: list[str]) -> tuple[list[str], str | None]:
    """명령에 --resume <폴더>가 있으면 떼어 내 (나머지 명령, 폴더)로 돌려준다. 컨테이너 재시작 뒤 다시 띄울 때 쓴다."""
    if RESUME_OPTION not in command:
        return command, None
    at = command.index(RESUME_OPTION)
    if at + 1 >= len(command):
        raise ValueError(f"{RESUME_OPTION} 뒤에 폴더가 없습니다: {shlex.join(command)}")
    return command[:at] + command[at + 2:], command[at + 1]


def run_step(command: list[str], until: datetime, grace_seconds: float) -> tuple[str, int | None, list[str]]:
    """command를 실행하고 (상태, 종료 코드, 출력한 output_dir 목록)을 돌려준다. 상태는 completed·failed·stopped_at_end다.

    start_new_session=True: 단계를 새 프로세스 그룹의 대표로 띄운다. 단계가 띄운 자식 프로세스(인식기)도 같은 그룹이라
    os.killpg 한 번으로 모두에 신호를 보낼 수 있다. 이 도구 자신은 그룹 밖이라 신호를 받지 않는다.
    stderr=STDOUT: 오류 출력도 같은 줄 흐름으로 받아 로그에 순서대로 남긴다.
    errors="replace": 단계나 그 안의 C++ 라이브러리가 UTF-8이 아닌 바이트를 내도 읽기가 멈추지 않게 한다. 읽기가 멈추면 파이프가 차서
    단계가 출력에서 막힌다.
    """
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                               errors="replace", start_new_session=True)
    RUNNING.append(process)
    folders = []

    def forward():
        # 단계 출력을 한 줄씩 그대로 내보내고, {"output_dir": ...} 줄의 경로를 모은다(요약 줄에도 같은 키가 있다).
        # 경로는 실제 경로로 바꿔 모은다. 다시 띄울 때 상대 경로로 준 --resume 폴더와 같은 폴더인지 비교하기 위해서다.
        for line in process.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict) and isinstance(item.get("output_dir"), str):
                folder = os.path.realpath(item["output_dir"])
                if folder not in folders:
                    folders.append(folder)

    reader = threading.Thread(target=forward, daemon=True)
    reader.start()
    remaining = (until - datetime.now(until.tzinfo)).total_seconds()
    try:
        code = process.wait(timeout=max(remaining, 0))
        status = "completed" if code == 0 else "failed"
    except subprocess.TimeoutExpired:
        stop_group(process, grace_seconds)
        code = process.returncode
        # 끝 시각과 거의 같은 때 스스로 끝났으면(종료 코드 0) 끝난 것으로 본다.
        status = "completed" if code == 0 else "stopped_at_end"
    # 단계가 끝났어도 그룹에 남은 자식(부모만 강제 종료된 경우의 인식기 프로세스, 신호를 무시한 프로세스)이 출력 파이프를 쥐고 있으면
    # 읽기가 끝나지 않고 그 자식은 시간대 밖에서도 돈다. 그래서 상태와 상관없이 그룹 전체에 SIGKILL을 보낸다.
    kill_group(process)
    reader.join()
    process.stdout.close()
    RUNNING.remove(process)
    return status, code, folders


def kill_group(process) -> None:
    """process의 프로세스 그룹 전체에 SIGKILL을 보낸다. 남은 프로세스가 없으면 ProcessLookupError가 나므로 넘긴다."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def stop_group(process, grace_seconds: float) -> None:
    """그룹 전체에 SIGTERM을 보내고 grace_seconds 기다린 뒤 SIGKILL을 보내고 끝날 때까지 기다린다."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        pass
    kill_group(process)
    process.wait()


def check_steps(steps: list[dict]) -> None:
    """단계마다 --check로 설정·입력만 확인한다. 하나라도 실패하면 기다리기 전에 멈춘다."""
    for step in steps:
        command = step["command"] + [CHECK_OPTION]
        result = subprocess.run(command, capture_output=True, text=True)
        log("checked", step=step["name"], returncode=result.returncode)
        if result.returncode != 0:
            raise ValueError(f"단계 확인(--check)이 실패했습니다: {shlex.join(command)}\n{result.stdout}{result.stderr}")


def run_nights(steps: list[dict], start: clock, end: clock, zone: ZoneInfo, grace_seconds: float, max_failures: int,
               runner=run_step, sleep=time.sleep, now=None) -> int:
    """모든 단계가 끝날 때까지 시간대마다 남은 단계를 실행한다. 종료 코드(0: 모두 끝남, 1: 실패 한도 초과·이어 할 수 없음)를 돌려준다.

    runner·sleep·now는 테스트에서 실제 실행·대기·시계 대신 넣는다.
    """
    now = now or (lambda: datetime.now(zone))
    not_before = now()
    while not all(step["done"] for step in steps):
        begin, finish = window(not_before, start, end)
        wait = (begin - now()).total_seconds()
        if wait > 0:
            log("waiting", until=begin.isoformat(), seconds=round(wait))
            sleep(wait)
        for step in steps:
            if step["done"]:
                continue
            if now() >= finish:
                break
            command = step["command"] + ([RESUME_OPTION, step["output_dir"]] if step["output_dir"] else [])
            log("started", step=step["name"], command=shlex.join(command), until=finish.isoformat())
            status, code, folders = runner(command, finish, grace_seconds)
            known = [os.path.realpath(step["output_dir"])] if step["output_dir"] else []
            new = [f for f in folders if f not in known]
            if new:
                step["output_dir"] = new[0]
            if status == "failed" and step["output_dir"] and os.path.exists(os.path.join(step["output_dir"], SUMMARY_FILE)):
                # 요약까지 쓰고 0이 아닌 종료 코드를 낸 단계다(빠진 항목이 있는 임베딩 등). 이어 할 수 없고 다시 할 필요도 없다.
                status = "completed_with_nonzero_exit"
            log(status, step=step["name"], returncode=code, output_dir=step["output_dir"])
            if status.startswith("completed"):
                step["done"] = True
                step["failures"] = 0
                continue
            if len(known + new) > 1:
                log("cannot_resume", step=step["name"], output_dirs=known + new,
                    reason="한 단계가 출력 폴더를 둘 이상 만들었습니다. 단계를 폴더 하나씩 나누세요.")
                return 1
            if status == "failed":
                step["failures"] += 1
                if step["failures"] > max_failures:
                    log("gave_up", step=step["name"], failures=step["failures"])
                    return 1
            else:
                # 끝 시각까지 진행한 밤이 있으면 연속 실패 수를 다시 센다.
                step["failures"] = 0
            break
        # 다음 반복은 이 시간대가 끝난 뒤의 시간대를 본다(실패로 일찍 멈춰도 같은 시간대에 바로 다시 하지 않는다).
        not_before = finish
    log("all_done", steps=[{"name": s["name"], "output_dir": s["output_dir"]} for s in steps])
    return 0


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="모델 단계를 정해 둔 시간대에만 실행하고, 멈춘 단계는 다음 시간대에 이어 한다")
    cli.add_argument("--start", required=True, help="시간대 시작 시각 HH:MM(--timezone 기준)")
    cli.add_argument("--end", required=True, help="시간대 끝 시각 HH:MM. 시작보다 이르면 자정을 넘는 시간대다")
    cli.add_argument("--timezone", required=True, help="IANA 시간대 이름(예: Asia/Seoul). 컨테이너 시계는 UTC다")
    cli.add_argument("--step", action="append", required=True,
                     help="단계 명령(셸 없이 실행). 실행 순서대로 여러 번 지정. 이어 할 폴더가 있으면 --resume <폴더>를 붙인다")
    cli.add_argument("--grace-seconds", type=float, default=GRACE_SECONDS, help="끝 시각 SIGTERM 뒤 SIGKILL까지 기다리는 초")
    cli.add_argument("--max-failures", type=int, default=MAX_FAILURES, help="한 단계의 오류 종료를 다음 시간대에 다시 해 보는 횟수")
    options = cli.parse_args(argv)
    try:
        zone = ZoneInfo(options.timezone)
        start, end = parse_clock(options.start), parse_clock(options.end)
        if options.grace_seconds < 0 or options.max_failures < 0:
            raise ValueError("--grace-seconds와 --max-failures는 0 이상이어야 합니다.")
        steps = []
        for number, text in enumerate(options.step, 1):
            command, folder = split_resume(shlex.split(text))
            steps.append({"name": f"{number}:{shlex.join(command)}", "command": command, "output_dir": folder,
                          "failures": 0, "done": False})
        # 실제로 적용한 값을 첫 줄에 남긴다.
        log("launched", start=options.start, end=options.end, timezone=options.timezone, grace_seconds=options.grace_seconds,
            max_failures=options.max_failures, steps=[{"name": s["name"], "output_dir": s["output_dir"]} for s in steps])
        check_steps(steps)

        def stop(signum, frame):
            # 이 도구가 멈추면 단계도 함께 멈춘다. 그렇지 않으면 단계가 시간대 밖에서도 돈다.
            for process in list(RUNNING):
                stop_group(process, options.grace_seconds)
            log("terminated", signal=signal.Signals(signum).name)
            raise SystemExit(128 + signum)

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        return run_nights(steps, start, end, zone, options.grace_seconds, options.max_failures)
    except (OSError, ValueError, KeyError) as exc:
        log("error", reason=str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
