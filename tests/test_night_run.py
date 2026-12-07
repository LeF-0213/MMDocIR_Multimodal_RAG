"""야간 실행 도구(tools/night_run.py)의 시간대 계산, 끝 시각 종료, 다음 시간대 이어 하기 테스트다.

실제 단계·모델을 실행하지 않는다. 종료 확인은 테스트 안에서 만든 작은 Python 명령(자식 프로세스를 하나 더 띄우고 기다림)으로 한다.
시계와 대기는 가짜 함수로 바꿔 몇 초 안에 끝난다.
"""

# 표준 라이브러리: datetime·zoneinfo는 시간대가 있는 시각, json은 명령 출력,
# sys는 이 Python 실행 파일 경로, tempfile·Path는 자식 프로세스 번호를 남길 임시 파일, unittest는 테스트 실행기다.
from datetime import datetime, timedelta, time as clock
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

# 내부 모듈: 시험 대상인 야간 실행 도구다.
from tools import night_run

SEOUL = ZoneInfo("Asia/Seoul")


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=SEOUL)


class WindowTests(unittest.TestCase):
    def test_before_inside_and_after_a_same_day_window(self):
        start, end = clock(0), clock(6)
        self.assertEqual(night_run.window(at(2, 11), start, end), (at(3, 0), at(3, 6)))  # 낮: 다음 날 0시
        self.assertEqual(night_run.window(at(3, 3), start, end), (at(3, 0), at(3, 6)))   # 시간대 안: 지금 시간대
        self.assertEqual(night_run.window(at(3, 6), start, end), (at(4, 0), at(4, 6)))   # 끝 시각 정각: 다음 시간대

    def test_window_crossing_midnight(self):
        start, end = clock(22), clock(4)
        self.assertEqual(night_run.window(at(3, 1), start, end), (at(2, 22), at(3, 4)))  # 어제 22시에 시작한 시간대 안
        self.assertEqual(night_run.window(at(3, 12), start, end), (at(3, 22), at(4, 4)))

    def test_resume_option_is_taken_out_of_a_relaunched_step(self):
        command, folder = night_run.split_resume(["python", "-m", "x", "--resume", "/o/run", "--config", "c.json"])
        self.assertEqual((command, folder), (["python", "-m", "x", "--config", "c.json"], "/o/run"))
        with self.assertRaises(ValueError):
            night_run.split_resume(["python", "--resume"])


class RunStepTests(unittest.TestCase):
    def test_end_time_stops_the_step_and_its_child_process_and_keeps_the_announced_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            pid_file = Path(folder) / "child.pid"
            # 출력 폴더를 알린 뒤 자식 프로세스를 띄우고 오래 기다리는 단계 흉내다. 자식 번호를 파일에 남긴다.
            script = ("import json, subprocess, sys, time, pathlib\n"
                      f"print(json.dumps({{'output_dir': '/o/run'}}), flush=True)\n"
                      "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                      f"pathlib.Path({str(pid_file)!r}).write_text(str(child.pid))\n"
                      "time.sleep(60)\n")
            until = datetime.now(SEOUL) + timedelta(seconds=2)
            status, code, folders = night_run.run_step([sys.executable, "-c", script], until, grace_seconds=5)
            self.assertEqual((status, folders), ("stopped_at_end", ["/o/run"]))
            self.assertLess(code, 0)  # 신호로 끝났다(-15는 SIGTERM).
            child = int(pid_file.read_text())
            # 자식도 같은 프로세스 그룹이라 신호를 받는다. 부모(단계)가 먼저 끝나면 자식은 거둘 프로세스가 없어 좀비(Z)로 남을 수
            # 있다. 좀비는 이미 끝난 프로세스라 끝난 것으로 본다(/proc/<pid>/stat의 셋째 칸이 상태다).
            for _ in range(50):
                stat = Path(f"/proc/{child}/stat")
                if not stat.exists() or stat.read_text().rsplit(")", 1)[1].split()[0] == "Z":
                    break
                night_run.time.sleep(0.1)
            else:
                self.fail("자식 프로세스가 끝나지 않았습니다.")

    def test_child_left_holding_the_output_pipe_is_killed_when_the_step_ends(self):
        # 단계(부모)만 먼저 끝나고 자식이 출력 파이프를 쥔 채 남은 경우다. 정리하지 않으면 출력 읽기가 끝나지 않는다.
        script = "import subprocess, sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])"
        until = datetime.now(SEOUL) + timedelta(seconds=30)
        started = datetime.now(SEOUL)
        self.assertEqual(night_run.run_step([sys.executable, "-c", script], until, 1)[:2], ("completed", 0))
        self.assertLess((datetime.now(SEOUL) - started).total_seconds(), 10)

    def test_exit_code_decides_completed_or_failed(self):
        until = datetime.now(SEOUL) + timedelta(seconds=30)
        self.assertEqual(night_run.run_step([sys.executable, "-c", "pass"], until, 1)[:2], ("completed", 0))
        self.assertEqual(night_run.run_step([sys.executable, "-c", "raise SystemExit(3)"], until, 1)[:2], ("failed", 3))


class RunNightsTests(unittest.TestCase):
    def setUp(self):
        self.clock = [at(2, 11)]
        self.calls = []

    def now(self):
        return self.clock[0]

    def sleep(self, seconds):
        self.clock[0] += timedelta(seconds=seconds)

    def steps(self, *names):
        return [{"name": n, "command": [n], "output_dir": None, "failures": 0, "done": False} for n in names]

    def runner(self, results):
        """결과 목록을 차례로 돌려주는 가짜 실행이다. 멈춤이면 시계를 끝 시각으로 옮긴다."""
        def run(command, until, grace):
            self.calls.append((list(command), self.clock[0]))
            status, folders = results.pop(0)
            if status == "stopped_at_end":
                self.clock[0] = until
            return status, (0 if status == "completed" else -15), folders
        return run

    def test_stopped_step_resumes_next_night_with_its_folder_and_later_steps_wait(self):
        steps = self.steps("a", "b")
        runner = self.runner([("stopped_at_end", ["/o/a"]), ("completed", ["/o/a"]), ("completed", ["/o/b"])])
        code = night_run.run_nights(steps, clock(0), clock(6), SEOUL, 1, 2, runner=runner, sleep=self.sleep, now=self.now)
        self.assertEqual(code, 0)
        self.assertEqual([c for c, _ in self.calls], [["a"], ["a", "--resume", "/o/a"], ["b"]])
        self.assertEqual([t for _, t in self.calls][:2], [at(3, 0), at(4, 0)])  # 첫날 0시, 다음 날 0시

    def test_failed_step_waits_for_next_night_and_gives_up_after_the_limit(self):
        runner = self.runner([("failed", ["/o/a"])] * 3)
        code = night_run.run_nights(self.steps("a"), clock(0), clock(6), SEOUL, 1, 2, runner=runner, sleep=self.sleep,
                                    now=self.now)
        self.assertEqual(code, 1)
        self.assertEqual([t for _, t in self.calls], [at(3, 0), at(4, 0), at(5, 0)])  # 같은 밤에 바로 다시 하지 않는다.
        self.assertEqual(self.calls[1][0], ["a", "--resume", "/o/a"])

    def test_nonzero_exit_after_writing_the_summary_counts_as_finished(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / night_run.SUMMARY_FILE).write_text("{}")
            runner = self.runner([("failed", [folder]), ("completed", ["/o/b"])])
            code = night_run.run_nights(self.steps("a", "b"), clock(0), clock(6), SEOUL, 1, 2, runner=runner,
                                        sleep=self.sleep, now=self.now)
        self.assertEqual(code, 0)
        self.assertEqual([c for c, _ in self.calls], [["a"], ["b"]])  # 같은 밤에 다음 단계로 넘어간다.

    def test_a_night_that_ran_until_the_end_resets_the_failure_count(self):
        runner = self.runner([("failed", ["/o/a"]), ("failed", []), ("stopped_at_end", []), ("failed", []),
                              ("failed", []), ("completed", [])])
        code = night_run.run_nights(self.steps("a"), clock(0), clock(6), SEOUL, 1, 2, runner=runner, sleep=self.sleep,
                                    now=self.now)
        self.assertEqual(code, 0)

    def test_a_step_that_makes_two_folders_cannot_be_resumed(self):
        runner = self.runner([("stopped_at_end", ["/o/text", "/o/image"])])
        code = night_run.run_nights(self.steps("a"), clock(0), clock(6), SEOUL, 1, 2, runner=runner, sleep=self.sleep,
                                    now=self.now)
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
