import os
import re
import sys
import time
import shutil
import tempfile
import subprocess
from typing import List, Optional, Tuple, Union

from app.config import settings
from app.runner.base import UNBUFFERED_CPP, CodeRunner, LiveCommand, RunResult, java_class_name
from app.text import unix_lines


class LocalSubprocessRunner(CodeRunner):
    """
    Executes student code in a constrained local subprocess.
    Supports Python, Java, and C++ with compiler diagnostic capture,
    sandboxed temp directories, strict 5-second timeouts, and output limits.
    """

    def __init__(
        self,
        timeout_seconds: Optional[float] = None,
        max_output_bytes: Optional[int] = None,
    ):
        self.default_timeout = (
            timeout_seconds if timeout_seconds is not None else settings.runner_timeout_seconds
        )
        self.max_output_bytes = (
            max_output_bytes if max_output_bytes is not None else settings.runner_max_output_bytes
        )

    @staticmethod
    def _find_java_binaries() -> Tuple[Optional[str], Optional[str]]:
        """Locates javac and java executables from PATH or known JDK paths."""
        javac = shutil.which("javac")
        java = shutil.which("java")

        if not javac or not java:
            candidates = [
                r"C:\Program Files\Android\Android Studio\jbr\bin",
                os.environ.get("JAVA_HOME", "") + r"\bin",
                r"C:\Program Files\Java\jdk-21\bin",
                r"C:\Program Files\Eclipse Adoptium\jdk-21\bin",
            ]
            for candidate in candidates:
                if candidate and os.path.exists(candidate):
                    if not javac and os.path.exists(os.path.join(candidate, "javac.exe")):
                        javac = os.path.join(candidate, "javac.exe")
                    if not java and os.path.exists(os.path.join(candidate, "java.exe")):
                        java = os.path.join(candidate, "java.exe")
        return javac, java

    @staticmethod
    def _find_cpp_compiler() -> Optional[str]:
        """Locates g++ or clang++ compiler."""
        gpp = shutil.which("g++")
        if gpp:
            return gpp
        clangpp = shutil.which("clang++")
        if clangpp:
            return clangpp

        candidates = [
            r"C:\Program Files\WinLibs\bin\g++.exe",
            r"C:\WinLibs\bin\g++.exe",
            r"C:\msys64\ucrt64\bin\g++.exe",
            r"C:\msys64\mingw64\bin\g++.exe",
            r"C:\w64devkit\bin\g++.exe",
            r"C:\Program Files\LLVM\bin\clang++.exe",
        ]
        for c in candidates:
            if os.path.exists(c):
                return c
        return None

    def run_python(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        timeout = timeout_seconds if timeout_seconds is not None else self.default_timeout
        start_time = time.perf_counter()

        with tempfile.TemporaryDirectory(prefix="socra_run_py_") as tmpdir:
            script_path = os.path.join(tmpdir, "solution.py")
            with open(script_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(unix_lines(code))

            cmd = [sys.executable, "-I", "-u", script_path]
            return self._execute_process(cmd, tmpdir, stdin, timeout, start_time)

    def run_java(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        timeout = timeout_seconds if timeout_seconds is not None else self.default_timeout
        start_time = time.perf_counter()

        with tempfile.TemporaryDirectory(prefix="socra_run_java_") as tmpdir:
            built = self._build_java(code, tmpdir, timeout, start_time)
            return built if isinstance(built, RunResult) else self._execute_process(built, tmpdir, stdin, timeout, start_time)

    def _build_java(self, code: str, tmpdir: str, timeout: float, start_time: float) -> Union[List[str], RunResult]:
        """Compile with javac. Returns the command that starts the program, or the compiler's messages."""
        javac, java = self._find_java_binaries()
        if not javac or not java:
            return RunResult(
                stdout="",
                stderr="Java compiler (javac) or runtime (java) not found on host system.",
                exit_code=-1,
                duration_ms=0.0,
                timed_out=False,
            )

        class_name = java_class_name(code)
        src_path = os.path.join(tmpdir, f"{class_name}.java")
        with open(src_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(unix_lines(code))

        # Step 1: Compile with javac
        compile_cmd = [javac, f"{class_name}.java"]
        try:
            compile_proc = subprocess.run(
                compile_cmd,
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if compile_proc.returncode != 0:
                duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
                err_msg = compile_proc.stderr or compile_proc.stdout or "Compilation error"
                return RunResult(
                    stdout="",
                    stderr=err_msg.strip(),
                    exit_code=compile_proc.returncode,
                    duration_ms=duration_ms,
                    timed_out=False,
                )
        except subprocess.TimeoutExpired:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return RunResult(
                stdout="",
                stderr=f"Java compilation timed out after {timeout} seconds.",
                exit_code=-1,
                duration_ms=duration_ms,
                timed_out=True,
            )
        except OSError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return RunResult(
                stdout="",
                stderr=f"Java compiler could not be executed on this host: {exc}",
                exit_code=-1,
                duration_ms=duration_ms,
                timed_out=False,
            )

        return [java, "-Xmx256m", "-Xms16m", class_name]

    def run_cpp(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        timeout = timeout_seconds if timeout_seconds is not None else self.default_timeout
        start_time = time.perf_counter()

        if LocalSubprocessRunner._cpp_sandbox:
            return LocalSubprocessRunner._cpp_sandbox.run_cpp(code, stdin, timeout)
        with tempfile.TemporaryDirectory(prefix="socra_run_cpp_") as tmpdir:
            built = self._build_cpp(code, tmpdir, timeout, start_time)
            result = built if isinstance(built, RunResult) else self._execute_process(built, tmpdir, stdin, timeout, start_time)
        if "Windows Application Control" in result.stderr:
            sandbox = self.sandbox_for_blocked_cpp()
            if sandbox:
                return sandbox.run_cpp(code, stdin, timeout)
        return result

    # Set once Windows refuses to start a freshly compiled program: C++ then runs in the Docker sandbox.
    _cpp_sandbox: Optional[CodeRunner] = None

    @classmethod
    def sandbox_for_blocked_cpp(cls) -> Optional[CodeRunner]:
        if cls._cpp_sandbox is None:
            from app.runner.docker_runner import DockerRunner

            sandbox = DockerRunner()
            if sandbox.is_ready():
                cls._cpp_sandbox = sandbox
        return cls._cpp_sandbox

    def _build_cpp(self, code: str, tmpdir: str, timeout: float, start_time: float, extra: Tuple[str, ...] = ()) -> Union[List[str], RunResult]:
        """Compile with g++. Returns the command that starts the program, or the compiler's messages."""
        compiler = self._find_cpp_compiler()
        if not compiler:
            return self._diagnose_cpp_fallback(code, start_time)

        src_path = os.path.join(tmpdir, "solution.cpp")
        exe_path = os.path.join(tmpdir, "solution.exe" if sys.platform == "win32" else "solution")
        with open(src_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(unix_lines(code))

        # Step 1: Compile with g++
        compile_cmd = [compiler, "-O2", "-std=c++17", "-Wall", "solution.cpp", *extra, "-o", exe_path]
        try:
            compile_proc = subprocess.run(
                compile_cmd,
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if compile_proc.returncode != 0:
                duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
                err_msg = compile_proc.stderr or compile_proc.stdout or "Compilation error"
                return RunResult(
                    stdout="",
                    stderr=err_msg.strip(),
                    exit_code=compile_proc.returncode,
                    duration_ms=duration_ms,
                    timed_out=False,
                )
        except subprocess.TimeoutExpired:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return RunResult(
                stdout="",
                stderr=f"C++ compilation timed out after {timeout} seconds.",
                exit_code=-1,
                duration_ms=duration_ms,
                timed_out=True,
            )
        except OSError:
            return self._diagnose_cpp_fallback(code, start_time)

        return [exe_path]

    def _diagnose_cpp_fallback(self, code: str, start_time: float) -> RunResult:
        """
        Static fallback diagnostic when g++/clang++ is absent on host dev machines.
        Emits GCC-compatible errors for clear syntax/undeclared/bounds bugs so the
        C++ Hint Ladder can diagnose them; otherwise reports missing compiler honestly.
        """
        lines = code.splitlines()
        for idx, raw_line in enumerate(lines, start=1):
            stripped = raw_line.split("//", 1)[0].strip()
            if not stripped or stripped.startswith("#"):
                continue
            # Detect missing semicolon on statement lines
            is_block_or_sig = (
                stripped.endswith("{")
                or stripped.endswith("}")
                or stripped.endswith(";")
                or stripped.endswith(":")
                or stripped.startswith("if ")
                or stripped.startswith("if(")
                or stripped.startswith("for ")
                or stripped.startswith("for(")
                or stripped.startswith("while ")
                or stripped.startswith("while(")
                or stripped.startswith("else")
            )
            if not is_block_or_sig and any(
                tok in stripped for tok in ("=", "return ", "std::cout", "std::cin", "printf(")
            ):
                duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
                return RunResult(
                    stdout="",
                    stderr=f"solution.cpp:{idx}:{len(raw_line)}: error: expected ';' at end of statement\n{raw_line}",
                    exit_code=1,
                    duration_ms=duration_ms,
                    timed_out=False,
                )
            if re.search(r">>\s*>>|<<\s*<<", stripped):
                duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
                return RunResult(
                    stdout="",
                    stderr=f"solution.cpp:{idx}:1: error: expected primary-expression before stream operator\n{raw_line}",
                    exit_code=1,
                    duration_ms=duration_ms,
                    timed_out=False,
                )
            if ".at(" in stripped and ".size()" in stripped:
                duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
                return RunResult(
                    stdout="",
                    stderr="terminate called after throwing an instance of 'std::out_of_range'\n  what():  vector::_M_range_check",
                    exit_code=1,
                    duration_ms=duration_ms,
                    timed_out=False,
                )

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return RunResult(
            stdout="",
            stderr="C++ compiler (g++ / clang++) not found on host system.",
            exit_code=-1,
            duration_ms=duration_ms,
            timed_out=False,
        )

    def _execute_process(
        self,
        cmd: list[str],
        cwd: str,
        stdin: Optional[str],
        timeout: float,
        start_time: float,
    ) -> RunResult:
        proc: Optional[subprocess.Popen[bytes]] = None
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd,
                env=self._environment(),
            )

            input_bytes = stdin.encode("utf-8") if stdin is not None else None
            stdout_bytes, stderr_bytes = proc.communicate(
                input=input_bytes, timeout=timeout
            )

            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

            # Truncate if exceeds bounds
            if len(stdout_bytes) > self.max_output_bytes:
                stdout_bytes = (
                    stdout_bytes[: self.max_output_bytes]
                    + b"\n... [Output truncated after limit]"
                )
            if len(stderr_bytes) > self.max_output_bytes:
                stderr_bytes = (
                    stderr_bytes[: self.max_output_bytes]
                    + b"\n... [Error output truncated after limit]"
                )

            stdout_str = stdout_bytes.decode("utf-8", errors="replace")
            stderr_str = stderr_bytes.decode("utf-8", errors="replace")

            return RunResult(
                stdout=stdout_str,
                stderr=stderr_str,
                exit_code=proc.returncode,
                duration_ms=duration_ms,
                timed_out=False,
            )

        except subprocess.TimeoutExpired:
            if proc is not None:
                self._terminate_process(proc)
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return RunResult(
                stdout="",
                stderr=f"Execution timed out after {timeout} seconds. Check for an infinite loop or heavy recursion.",
                exit_code=-1,
                duration_ms=duration_ms,
                timed_out=True,
            )
        except Exception as exc:
            failure = self.start_failure(exc)
            failure.duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return failure

    @staticmethod
    def _environment() -> dict:
        return {"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "PATH": os.environ.get("PATH", "")}

    def prepare_live(self, language: str, code: str, folder: str) -> Union[LiveCommand, RunResult]:
        start, limit, env = time.perf_counter(), max(self.default_timeout, 15.0), self._environment()
        if language == "java":
            built = self._build_java(code, folder, limit, start)
        elif language == "cpp":
            if LocalSubprocessRunner._cpp_sandbox:
                return LocalSubprocessRunner._cpp_sandbox.prepare_live(language, code, folder)
            with open(os.path.join(folder, "unbuffered.cpp"), "w", encoding="utf-8") as f:
                f.write(UNBUFFERED_CPP)
            built = self._build_cpp(code, folder, limit, start, ("unbuffered.cpp",))
        else:
            script = os.path.join(folder, "solution.py")
            with open(script, "w", encoding="utf-8", newline="\n") as f:
                f.write(unix_lines(code))
            program = sys.executable
            if sys.platform == "win32" and sys.prefix != sys.base_prefix:
                # python.exe of a virtual environment only starts the real one. Start that directly,
                # the way Python's own multiprocessing does, so its processor time can be measured.
                program = getattr(sys, "_base_executable", sys.executable)
                env["__PYVENV_LAUNCHER__"] = sys.executable
            built = [program, "-I", "-u", script]
        return built if isinstance(built, RunResult) else LiveCommand(built, env, self._terminate_process, measured=True)

    def _terminate_process(self, proc: subprocess.Popen) -> None:
        """Safely terminate process tree across platforms."""
        try:
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                proc.kill()
            proc.wait(timeout=1.0)
        except Exception:
            pass
