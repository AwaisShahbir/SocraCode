import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from typing import Any, List, Optional, Union

from app.config import settings
from app.runner.base import UNBUFFERED_CPP, CodeRunner, LiveCommand, RunResult, SandboxBusy, java_class_name
from app.text import unix_lines


# Shared by all requests, so that many students together cannot use up the memory of the server.
_free_places = threading.BoundedSemaphore(settings.max_programs)
WAIT_FOR_PLACE_SECONDS = 20.0


def _run_as() -> List[str]:
    """On Linux only the account that made the program's folder can open it, so the program runs as that account."""
    if os.name == "nt" or os.getuid() == 0:  # never as root
        return []
    return ["--user", f"{os.getuid()}:{os.getgid()}"]


def find_docker_executable() -> Optional[str]:
    """Locate the docker CLI on PATH or standard Windows Docker Desktop install paths."""
    found = shutil.which("docker")
    if found:
        return found

    if os.name == "nt":
        candidates = [
            os.path.join(
                os.environ.get("ProgramFiles", r"C:\Program Files"),
                "Docker",
                "Docker",
                "resources",
                "bin",
                "docker.exe",
            ),
            os.path.join(
                os.environ.get("LOCALAPPDATA", ""),
                "Programs",
                "DockerDesktop",
                "resources",
                "bin",
                "docker.exe",
            ),
            os.path.join(
                os.environ.get("LOCALAPPDATA", ""),
                "Programs",
                "Docker",
                "Docker",
                "resources",
                "bin",
                "docker.exe",
            ),
            os.path.join(
                os.environ.get("LOCALAPPDATA", ""),
                "Docker",
                "resources",
                "bin",
                "docker.exe",
            ),
        ]
        for path in candidates:
            if path and os.path.isfile(path):
                return path
    return None


class DockerRunner(CodeRunner):
    """
    Executes student code inside an isolated Docker container with:
    - No network access (--network=none)
    - Read-only root filesystem (--read-only) + bounded /tmp tmpfs
    - Dropped Linux capabilities (--cap-drop=ALL, no-new-privileges)
    - Memory (256m), CPU (1.0), and PID (64) limits
    - Strict wall-clock timeout with forced container removal
    """

    def __init__(
        self,
        image: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        max_output_bytes: Optional[int] = None,
    ):
        self.image = image or settings.sandbox_image
        self.timeout_seconds = timeout_seconds or settings.runner_timeout_seconds
        self.max_output_bytes = max_output_bytes or settings.runner_max_output_bytes

    def _truncate(self, text: str) -> str:
        encoded = text.encode("utf-8", errors="replace")
        if len(encoded) > self.max_output_bytes:
            truncated = encoded[: self.max_output_bytes].decode("utf-8", errors="ignore")
            return f"{truncated}\n... [output truncated at {self.max_output_bytes} bytes]"
        return text

    # For starting the container and compiling, which do not count as the student's time.
    PREPARE_SECONDS = 15.0

    def _limit(self, timeout_seconds: Optional[float]) -> float:
        return timeout_seconds or self.timeout_seconds

    def _timed(self, timeout_seconds: Optional[float]) -> str:
        """Put before the student's program: stops it when its own time is over."""
        return f"timeout -k 1 {self._limit(timeout_seconds):.1f}"

    def is_ready(self) -> bool:
        """Is Docker running, and is the sandbox image there?"""
        docker_bin = find_docker_executable()
        if not docker_bin:
            return False
        try:
            return subprocess.run([docker_bin, "image", "inspect", self.image], capture_output=True, timeout=5, check=False).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def _container_command(self, docker_bin: str, container_name: str, tmpdir: str, container_cmd: List[str]) -> List[str]:
        return [
            docker_bin,
            "run",
            "--rm",
            "--init",
            "--name",
            container_name,
            "--network=none",
            "--read-only",
            *_run_as(),
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--memory=256m",
            "--memory-swap=256m",
            "--cpus=1.0",
            "--pids-limit=64",
            "--ulimit",
            "fsize=20000000",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=32m",
            "-v",
            f"{os.path.abspath(tmpdir)}:/sandbox/work:rw",
            "-w",
            "/sandbox/work",
            "-i",
            self.image,
            *container_cmd,
        ]

    def _run_in_container(
        self,
        tmpdir: str,
        container_cmd: List[str],
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        docker_bin = find_docker_executable()
        if not docker_bin:
            return RunResult(
                stdout="",
                stderr="Docker CLI was not found. Ensure Docker Desktop is installed and running.",
                exit_code=-1,
                duration_ms=0.0,
                timed_out=False,
            )

        timeout = self._limit(timeout_seconds)
        container_name = f"socracode-run-{uuid.uuid4().hex[:12]}"
        cmd = self._container_command(docker_bin, container_name, tmpdir, container_cmd)

        if not _free_places.acquire(timeout=WAIT_FOR_PLACE_SECONDS):
            raise SandboxBusy()
        start_time = time.perf_counter()
        timed_out = False
        stdout = ""
        stderr = ""
        exit_code = -1

        try:
            proc = subprocess.run(
                cmd,
                # Bytes: in text mode Windows would end each line with "\r\n", which a Linux program reads as part of the answer.
                input=unix_lines(stdin or "").encode("utf-8"),
                capture_output=True,
                timeout=timeout + self.PREPARE_SECONDS,
            )
            stdout = proc.stdout.decode("utf-8", "replace")
            stderr = proc.stderr.decode("utf-8", "replace")
            exit_code = proc.returncode
            # `timeout` answers 124 when it stopped the program, or 137 when the program ignored that and was killed.
            if exit_code == 124 or (exit_code == 137 and time.perf_counter() - start_time > timeout + 1):
                timed_out = True
                stderr = "\n".join(part for part in [stderr.strip(), f"Execution timed out after {timeout:.1f}s and was stopped."] if part)
                exit_code = -1
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = (exc.stdout or b"").decode("utf-8", "replace")
            stderr = (exc.stderr or b"").decode("utf-8", "replace")
            timeout_note = f"Execution timed out after {timeout:.1f}s and was stopped."
            stderr = "\n".join(part for part in [stderr.strip(), timeout_note] if part)
            exit_code = -1
            # Ensure container is forcibly removed on timeout
            try:
                subprocess.run(
                    [docker_bin, "rm", "-f", container_name],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
            except Exception:
                pass
        except Exception as exc:
            stderr = f"Docker execution failed: {exc}"
            exit_code = -1
        finally:
            _free_places.release()

        duration_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        return RunResult(
            stdout=self._truncate(stdout),
            stderr=self._truncate(stderr),
            exit_code=exit_code,
            duration_ms=duration_ms,
            timed_out=timed_out,
        )

    def prepare_live(self, language: str, code: str, folder: str) -> Union[LiveCommand, RunResult]:
        docker_bin = find_docker_executable()
        if not docker_bin:
            return RunResult(stderr="Docker CLI was not found. Ensure Docker Desktop is installed and running.", exit_code=-1)
        name = f"{java_class_name(code)}.java" if language == "java" else "solution.cpp" if language == "cpp" else "solution.py"
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(unix_lines(code))
        # The limit counts processor time, so waiting for an answer is free. It starts after compiling.
        limit = "ulimit -S -t 5; ulimit -H -t 8; exec "
        if language == "java":
            shell = f"javac -encoding UTF-8 {name} && {{ {limit} java -Xmx128m {name[:-5]}; }}"
        elif language == "cpp":
            with open(os.path.join(folder, "unbuffered.cpp"), "w", encoding="utf-8", newline="\n") as f:
                f.write(UNBUFFERED_CPP)
            shell = f"g++ -std=c++17 -O2 solution.cpp unbuffered.cpp -o solution && {{ {limit} ./solution; }}"
        else:
            shell = f"{limit} python3 -u -I solution.py"
        container = f"socracode-live-{uuid.uuid4().hex[:12]}"

        def kill(proc: Any) -> None:
            subprocess.run([docker_bin, "rm", "-f", container], capture_output=True, timeout=15, check=False)
            proc.kill()

        return LiveCommand(self._container_command(docker_bin, container, folder, ["sh", "-c", shell]), None, kill, measured=False, too_long_codes=(152, 137))

    def run_python(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        with tempfile.TemporaryDirectory(prefix="socra_docker_py_") as tmpdir:
            file_path = os.path.join(tmpdir, "solution.py")
            with open(file_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(unix_lines(code))
            return self._run_in_container(
                tmpdir=tmpdir,
                container_cmd=[*self._timed(timeout_seconds).split(), "python3", "-u", "-I", "/sandbox/work/solution.py"],
                stdin=stdin,
                timeout_seconds=timeout_seconds,
            )

    def run_java(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        class_name = java_class_name(code)

        with tempfile.TemporaryDirectory(prefix="socra_docker_java_") as tmpdir:
            file_path = os.path.join(tmpdir, f"{class_name}.java")
            with open(file_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(unix_lines(code))
            shell_cmd = f"javac -encoding UTF-8 {class_name}.java && {self._timed(timeout_seconds)} java -Xmx128m {class_name}"
            return self._run_in_container(
                tmpdir=tmpdir,
                container_cmd=["sh", "-c", shell_cmd],
                stdin=stdin,
                timeout_seconds=timeout_seconds,
            )

    def run_cpp(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        with tempfile.TemporaryDirectory(prefix="socra_docker_cpp_") as tmpdir:
            file_path = os.path.join(tmpdir, "solution.cpp")
            with open(file_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(unix_lines(code))
            shell_cmd = f"g++ -std=c++17 -O2 solution.cpp -o solution && {self._timed(timeout_seconds)} ./solution"
            return self._run_in_container(
                tmpdir=tmpdir,
                container_cmd=["sh", "-c", shell_cmd],
                stdin=stdin,
                timeout_seconds=timeout_seconds,
            )
