"""
Programs that run while the student talks to them.

The program keeps running on the server. Its output is collected piece by piece, and every line
the student types goes straight to its standard input, just like in a terminal.
"""

import codecs
import ctypes
import io
import os
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from app.config import settings
from app.runner.base import RunResult

CPU_SECONDS = 5.0  # working time; waiting for an answer is free
IDLE_SECONDS = 300.0  # no answer typed for this long
TOTAL_SECONDS = 1200.0
ABANDONED_SECONDS = 30.0  # the page stopped asking for news
KEEP_SECONDS = 60.0  # a finished program can still be read this long
MAX_PER_CLIENT = 3
TOO_LONG = "Execution timed out: the program kept working without finishing. Check for an infinite loop or heavy recursion."


def _cpu_seconds(proc: "subprocess.Popen[bytes]") -> Optional[float]:
    """Processor time this program has used, or None when the system cannot tell."""
    if sys.platform == "win32":
        times = [ctypes.c_ulonglong() for _ in range(4)]
        ok = ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(int(proc._handle)), *map(ctypes.byref, times))  # type: ignore[attr-defined]
        return (times[2].value + times[3].value) / 1e7 if ok else None
    try:
        with open(f"/proc/{proc.pid}/stat", encoding="utf-8") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError):
        return None


class LiveRun:
    """One running program."""

    def __init__(self, runner: Any, language: str, code: str, owner: str, answers: str = ""):
        self.id, self.owner = uuid.uuid4().hex, owner
        self.code = code
        self._answers = answers.splitlines()  # typed for the student, one each time the program waits
        self.events: List[Dict[str, str]] = []
        self.result: Optional[RunResult] = None
        self.waiting = False
        self.last_read = self.last_change = self.last_typed = self.started = time.monotonic()
        self.finished_at = 0.0
        self._runner, self._language = runner, language
        self._proc: Optional["subprocess.Popen[bytes]"] = None
        self._lock, self._size = threading.Lock(), 0
        self._stop_reason: Optional[str] = None
        self._input_open = True
        threading.Thread(target=self._work, daemon=True).start()

    # ---------------------------------------------------------------- called by the student's page

    def type(self, text: str) -> bool:
        proc = self._proc
        if self.result or proc is None or not self._input_open:
            return False
        self._add("in", text)
        self.last_typed = time.monotonic()
        self.waiting = False
        try:
            proc.stdin.write(text.encode("utf-8"))  # type: ignore[union-attr]
            proc.stdin.flush()  # type: ignore[union-attr]
        except (OSError, ValueError):
            return False
        return True

    def end_input(self) -> None:
        self._input_open = self.waiting = False
        try:
            if self._proc:
                self._proc.stdin.close()  # type: ignore[union-attr]
        except (OSError, ValueError):
            pass

    def stop(self, reason: str = "Stopped by you.") -> None:
        if not self.result:
            self._stop_reason = self._stop_reason or reason

    # ---------------------------------------------------------------- the program itself

    def _add(self, kind: str, text: str) -> None:
        with self._lock:
            self.last_change = time.monotonic()
            self.events.append({"kind": kind, "text": text})

    def _collect(self, stream: Any, kind: str) -> None:
        decoder = io.IncrementalNewlineDecoder(codecs.getincrementaldecoder("utf-8")(errors="replace"), translate=True)
        while True:
            piece = stream.read1(8192)
            text = decoder.decode(piece, final=not piece)
            if text and self._size <= self._runner.max_output_bytes:
                self._size += len(text)
                self._add(kind, text)
                if self._size > self._runner.max_output_bytes:
                    self._add(kind, "\n... [Output stopped: the program printed too much]")
                    self._stop_reason = "output"
            if not piece:
                return

    def _finish(self, result: RunResult) -> None:
        self.waiting, self.finished_at = False, time.monotonic()
        self.result = result

    def _work(self) -> None:
        with tempfile.TemporaryDirectory(prefix="socra_live_", ignore_cleanup_errors=True) as folder:
            try:
                self._run_in(folder)
            except Exception as exc:
                blocked = getattr(exc, "winerror", None) == 4551 and self._language == "cpp"
                if blocked and self._runner.sandbox_for_blocked_cpp():
                    self._run_in(folder)
                    return
                failure = self._runner.start_failure(exc)
                self._add("err", failure.stderr)
                self._finish(failure)

    def _run_in(self, folder: str) -> None:
        start = time.perf_counter()
        ready = self._runner.prepare_live(self._language, self.code, folder)
        if isinstance(ready, RunResult):
            if ready.stderr:
                self._add("err", ready.stderr)
            self._finish(ready)
            return
        proc = subprocess.Popen(ready.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=folder, env=ready.env)
        self._proc = proc
        readers = [threading.Thread(target=self._collect, args=(s, k), daemon=True) for s, k in ((proc.stdout, "out"), (proc.stderr, "err"))]
        for reader in readers:
            reader.start()

        timed_out, stopped = False, None
        used, quiet_since = 0.0, time.monotonic()
        while proc.poll() is None:
            time.sleep(0.05)
            now = time.monotonic()
            cpu = _cpu_seconds(proc) if ready.measured else None
            if cpu is not None and cpu - used > 0.01:
                used, quiet_since = cpu, now
            quiet = now - max(quiet_since, self.last_change) > 0.25
            starting = not ready.measured and not self.events and now - self.started < 4
            self.waiting = quiet and self._input_open and not starting
            if self.waiting and self._answers:
                self.type(self._answers.pop(0) + "\n")
            if self._stop_reason:
                stopped = self._stop_reason
            elif used > CPU_SECONDS:
                timed_out = True
            elif now - self.last_read > ABANDONED_SECONDS:
                stopped = "The page was closed."
            elif now - max(self.last_typed, self.started) > IDLE_SECONDS or now - self.started > TOTAL_SECONDS:
                stopped = "Stopped, because the program waited too long for an answer."
            if timed_out or stopped:
                ready.kill(proc)
                break
        for reader in readers:
            reader.join(timeout=2)
        try:
            code = proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            code = -1
        timed_out = timed_out or (code in ready.too_long_codes and not stopped)
        if timed_out:
            self._add("err", TOO_LONG)
        elif stopped and stopped != "output":
            self._add("note", stopped)
        text = lambda kind: "".join(e["text"] for e in self.events if e["kind"] == kind)
        self._finish(RunResult(
            stdout=text("out"), stderr=text("err"), exit_code=-1 if timed_out or stopped else code,
            duration_ms=round((time.perf_counter() - start) * 1000, 2), timed_out=timed_out or stopped == "output",
            stopped=bool(stopped) and stopped != "output",
        ))


class LivePrograms:
    """All programs that are running now."""

    def __init__(self) -> None:
        self._all: Dict[str, LiveRun] = {}
        self._lock = threading.Lock()

    def start(self, runner: Any, language: str, code: str, owner: str, answers: str = "") -> Optional[LiveRun]:
        with self._lock:
            now = time.monotonic()
            self._all = {k: r for k, r in self._all.items() if not r.result or now - r.finished_at < KEEP_SECONDS}
            active = [r for r in self._all.values() if not r.result]
            mine = [r for r in active if r.owner == owner]
            for old in mine[: len(mine) - MAX_PER_CLIENT + 1] if len(mine) >= MAX_PER_CLIENT else []:
                old.stop("Stopped, because you started other programs.")
            if len(active) >= settings.max_programs:
                return None
            run = LiveRun(runner, language, code, owner, answers)
            self._all[run.id] = run
            return run

    def get(self, run_id: str) -> Optional[LiveRun]:
        return self._all.get(run_id)

    def stop_all(self) -> None:
        for run in list(self._all.values()):
            run.stop("The server was stopped.")


live_programs = LivePrograms()
