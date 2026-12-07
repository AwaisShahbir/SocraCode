from app.config import settings
from app.runner.base import CodeRunner, RunResult
from app.runner.docker_runner import DockerRunner
from app.runner.local_runner import LocalSubprocessRunner


# Factory function to obtain the appropriate runner
def get_runner() -> CodeRunner:
    if settings.runner_type.lower().strip() == "docker":
        return DockerRunner()
    return LocalSubprocessRunner()


__all__ = ["CodeRunner", "RunResult", "LocalSubprocessRunner", "DockerRunner", "get_runner"]
