import time
from typing import Optional

from app.config import settings
from app.runner.base import CodeRunner, RunResult, SandboxBusy
from app.runner.docker_runner import DockerRunner
from app.runner.local_runner import LocalSubprocessRunner


# Factory function to obtain the appropriate runner
def get_runner() -> CodeRunner:
    # Anything but an exact "local" means the sandbox, so a typing mistake cannot switch it off.
    if settings.runner_type == "local":
        return LocalSubprocessRunner()
    return DockerRunner()


_ready_until = 0.0


def sandbox_problem() -> Optional[str]:
    """Why programs cannot run now, or None. Student code never runs outside the sandbox instead."""
    global _ready_until
    if settings.runner_type == "local" or time.monotonic() < _ready_until:
        return None
    if DockerRunner().is_ready():
        _ready_until = time.monotonic() + 20
        return None
    return (
        "The code sandbox is not ready, so programs cannot run now. "
        "Whoever runs this server must start Docker and build the sandbox image (see README)."
    )


__all__ = ["CodeRunner", "RunResult", "SandboxBusy", "LocalSubprocessRunner", "DockerRunner", "get_runner", "sandbox_problem"]
