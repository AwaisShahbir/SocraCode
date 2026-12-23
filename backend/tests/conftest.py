import sys
import os

# Tests run their own known programs. The sandbox has its own tests (test_runner_docker.py).
os.environ.setdefault("RUNNER_TYPE", "local")
os.environ.setdefault("SOCRA_RATE_LIMIT_SIGNUPS", "10000")

# Ensure backend directory is in sys.path for test discovery
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)
