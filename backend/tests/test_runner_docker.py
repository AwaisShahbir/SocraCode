import subprocess
import pytest

from app.runner.docker_runner import DockerRunner, find_docker_executable


def _docker_sandbox_ready() -> bool:
    docker_bin = find_docker_executable()
    if not docker_bin:
        return False
    try:
        res = subprocess.run(
            [docker_bin, "image", "inspect", "socracode-sandbox:latest"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return res.returncode == 0
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _docker_sandbox_ready(),
    reason="Docker Desktop or socracode-sandbox:latest image not available",
)


def test_docker_runner_python_java_cpp_success():
    runner = DockerRunner(timeout_seconds=20.0)

    py_res = runner.run_python("name = input()\nprint(f'hi {name}')\n", stdin="Alice\n")
    assert py_res.exit_code == 0
    assert py_res.timed_out is False
    assert "hi Alice" in py_res.stdout

    java_code = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        '        System.out.println("java-ok");\n'
        "    }\n"
        "}\n"
    )
    java_res = runner.run_java(java_code, timeout_seconds=10.0)
    assert java_res.exit_code == 0
    assert "java-ok" in java_res.stdout

    cpp_code = (
        "#include <iostream>\n"
        "int main() {\n"
        '    std::cout << "cpp-ok" << std::endl;\n'
        "    return 0;\n"
        "}\n"
    )
    cpp_res = runner.run_cpp(cpp_code, timeout_seconds=10.0)
    assert cpp_res.exit_code == 0
    assert "cpp-ok" in cpp_res.stdout


def test_docker_sandbox_blocks_network_and_readonly_fs():
    runner = DockerRunner(timeout_seconds=10.0)

    net_code = (
        "import urllib.request\n"
        "try:\n"
        "    urllib.request.urlopen('http://1.1.1.1', timeout=2)\n"
        "    print('NETWORK_ALLOWED')\n"
        "except Exception as e:\n"
        "    print('NETWORK_BLOCKED', type(e).__name__)\n"
    )
    net_res = runner.run_python(net_code)
    assert net_res.exit_code == 0
    assert "NETWORK_BLOCKED" in net_res.stdout
    assert "NETWORK_ALLOWED" not in net_res.stdout

    ro_code = (
        "try:\n"
        "    with open('/sandbox/outside.txt', 'w') as f:\n"
        "        f.write('x')\n"
        "    print('WRITE_ALLOWED')\n"
        "except Exception as e:\n"
        "    print('WRITE_BLOCKED', type(e).__name__)\n"
    )
    ro_res = runner.run_python(ro_code)
    assert ro_res.exit_code == 0
    assert "WRITE_BLOCKED" in ro_res.stdout
    assert "WRITE_ALLOWED" not in ro_res.stdout


def test_docker_sandbox_kills_infinite_loop_and_bounds_resources():
    runner = DockerRunner(timeout_seconds=1.5)

    loop_res = runner.run_python("while True:\n    pass\n", timeout_seconds=1.5)
    assert loop_res.timed_out is True
    assert loop_res.exit_code != 0
    assert "timed out" in loop_res.stderr.lower()

    # Memory cap (--memory=256m) should terminate or raise MemoryError on huge allocation
    mem_code = (
        "try:\n"
        "    data = bytearray(512 * 1024 * 1024)\n"
        "    data[0] = 1\n"
        "    print('ALLOC_OK')\n"
        "except MemoryError:\n"
        "    print('MEM_BLOCKED')\n"
    )
    mem_res = runner.run_python(mem_code, timeout_seconds=5.0)
    assert "ALLOC_OK" not in mem_res.stdout
    assert mem_res.exit_code != 0 or "MEM_BLOCKED" in mem_res.stdout

    # PIDs limit (--pids-limit=64) prevents fork bomb from exhausting host
    fork_code = (
        "import os\n"
        "for _ in range(200):\n"
        "    try:\n"
        "        pid = os.fork()\n"
        "        if pid == 0:\n"
        "            import time; time.sleep(0.5); os._exit(0)\n"
        "    except Exception as e:\n"
        "        print('FORK_CAPPED', type(e).__name__)\n"
        "        break\n"
    )
    fork_res = runner.run_python(fork_code, timeout_seconds=5.0)
    assert "FORK_CAPPED" in fork_res.stdout or fork_res.exit_code != 0


def test_time_limit_does_not_include_compiling_and_cannot_be_ignored():
    runner = DockerRunner()
    java = 'public class Main { public static void main(String[] a) throws Exception { Thread.sleep(300); System.out.println("ok"); } }'
    assert runner.run_java(java, timeout_seconds=1.5).stdout.strip() == "ok"
    stubborn = runner.run_python("import signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\nwhile True: pass\n", timeout_seconds=1.0)
    assert stubborn.timed_out is True
    big = runner.run_python("f = open('big', 'wb')\nfor _ in range(60): f.write(b'x' * 1000000)\nprint('WRITTEN')\n")
    assert "WRITTEN" not in big.stdout


def test_typed_input_arrives_unchanged():
    result = DockerRunner().run_python("print(repr(input()), repr(input()))", stdin="yes\r\nénd\n")
    assert result.stdout.strip() == "'yes' 'énd'"
