import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from typing import List, Optional

from app.config import settings
from app.runner.base import CodeRunner, RunResult
from app.text import unix_lines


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

        timeout = timeout_seconds or self.timeout_seconds
        container_name = f"socracode-run-{uuid.uuid4().hex[:12]}"
        cmd = [
            docker_bin,
            "run",
            "--rm",
            "--init",
            "--name",
            container_name,
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--memory=256m",
            "--memory-swap=256m",
            "--cpus=1.0",
            "--pids-limit=64",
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

        start_time = time.perf_counter()
        timed_out = False
        stdout = ""
        stderr = ""
        exit_code = -1

        try:
            proc = subprocess.run(
                cmd,
                input=stdin or "",
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
            exit_code = proc.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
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

        duration_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        return RunResult(
            stdout=self._truncate(stdout),
            stderr=self._truncate(stderr),
            exit_code=exit_code,
            duration_ms=duration_ms,
            timed_out=timed_out,
        )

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
                container_cmd=["python3", "-u", "-I", "/sandbox/work/solution.py"],
                stdin=stdin,
                timeout_seconds=timeout_seconds,
            )

    def run_java(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        class_match = re.search(r"public\s+class\s+([A-Za-z_][A-Za-z0-9_]*)", code)
        class_name = class_match.group(1) if class_match else "Solution"

        with tempfile.TemporaryDirectory(prefix="socra_docker_java_") as tmpdir:
            file_path = os.path.join(tmpdir, f"{class_name}.java")
            with open(file_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(unix_lines(code))
            shell_cmd = f"javac -encoding UTF-8 {class_name}.java && java -Xmx128m {class_name}"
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
            shell_cmd = "g++ -std=c++17 -O2 solution.cpp -o solution && ./solution"
            return self._run_in_container(
                tmpdir=tmpdir,
                container_cmd=["sh", "-c", shell_cmd],
                stdin=stdin,
                timeout_seconds=timeout_seconds,
            )
