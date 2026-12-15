"""
The hang guard itself is tested the only way it can be: by running a hanging
test in a separate pytest process and checking that the process is ended fast,
with a clear message and the stack of the stuck code.
"""
import os
import subprocess
import sys
import textwrap
import time

import pytest

from tests.conftest import ROOT

pytestmark = pytest.mark.e2e

HANGING = textwrap.dedent("""
    import socket, time

    def test_quick():
        assert True

    def test_waits_for_a_silent_device():
        server = socket.socket(); server.bind(("localhost", 0)); server.listen()
        client = socket.create_connection(server.getsockname())
        client.recv(10)        # nobody ever answers: the original bug of this project

    @pytest.mark.hang_limit(0.5)
    def test_marker_limit_wins_over_the_default():
        time.sleep(30)
""").replace("import socket, time", "import socket, time\nimport pytest")


def run_pytest(tmp_path, source, timeout_env=None, extra=()):
    test_file = tmp_path / "test_sample.py"
    test_file.write_text(source, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(ROOT / "tests"), PYTHONUTF8="1")
    env.pop("AMMETER_TEST_TIMEOUT", None)
    if timeout_env is not None:
        env["AMMETER_TEST_TIMEOUT"] = str(timeout_env)
    started = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "hang_guard", "-p", "no:cacheprovider", "--rootdir", str(tmp_path),
         "-c", os.devnull, str(test_file), *extra],
        cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    return proc, time.perf_counter() - started


def test_hanging_test_aborts_the_run_quickly_with_evidence(tmp_path):
    proc, elapsed = run_pytest(tmp_path, HANGING, timeout_env=1, extra=("-k", "silent_device"))
    assert proc.returncode == 1
    assert elapsed < 20  # not the 60 s default, and certainly not forever
    assert "HANG GUARD" in proc.stderr and "test_waits_for_a_silent_device" in proc.stderr
    assert "ran longer than 1 s" in proc.stderr
    assert "recv" in proc.stderr or "test_sample.py" in proc.stderr  # the stack points at the stuck line


def test_marker_overrides_the_default_limit(tmp_path):
    proc, elapsed = run_pytest(tmp_path, HANGING, extra=("-k", "marker_limit"))  # default would be 60 s
    assert proc.returncode == 1 and "ran longer than 0.5 s" in proc.stderr
    assert elapsed < 20


def test_tests_within_the_limit_are_not_disturbed(tmp_path):
    proc, _ = run_pytest(tmp_path, HANGING, timeout_env=5, extra=("-k", "quick"))
    assert proc.returncode == 0 and "1 passed" in proc.stdout
    assert "HANG GUARD" not in proc.stderr
