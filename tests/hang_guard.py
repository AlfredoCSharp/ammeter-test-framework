"""
Hang guard: no single test may run longer than a time limit.

The original bug of this project was a client that waited forever for a silent
device, so the test suite must never be able to do the same. If a test exceeds
its limit, a watchdog thread prints which test it was plus the stack of every
thread, then ends the whole pytest process with exit code 1. (A hung test
cannot be interrupted safely from inside, and this works on every OS, with no
extra dependency.) CI then fails fast, with the evidence in the log, instead
of hanging until the job time limit.

Limit per test: 60 s by default; set AMMETER_TEST_TIMEOUT=<seconds> to change
it for the whole run, or mark one test with @pytest.mark.hang_limit(<seconds>).
"""
import faulthandler
import os
import sys
import threading

import pytest

DEFAULT_LIMIT_S = 60.0
ENV_VAR = "AMMETER_TEST_TIMEOUT"
EXIT_CODE = 1


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "hang_limit(seconds): abort the whole run if this test takes longer (default 60 s)")


def limit_for(item) -> float:
    marker = item.get_closest_marker("hang_limit")
    if marker is not None:
        return float(marker.args[0])
    return float(os.environ.get(ENV_VAR, DEFAULT_LIMIT_S))


def _abort(config, nodeid: str, limit_s: float) -> None:
    capture = config.pluginmanager.getplugin("capturemanager")
    if capture is not None:  # pytest redirects stderr during a test; undo that or the message is lost
        try:
            capture.suspend_global_capture(in_=False)
        except Exception:  # noqa: BLE001 - never let the guard fail before it can exit
            pass
    err = sys.__stderr__
    err.write(f"\n\nHANG GUARD: {nodeid} ran longer than {limit_s:g} s - aborting the whole run.\n"
              f"Stack of every thread at this moment:\n\n")
    err.flush()
    faulthandler.dump_traceback(file=err, all_threads=True)
    err.flush()
    os._exit(EXIT_CODE)


@pytest.fixture(autouse=True)
def hang_guard(request):
    limit_s = limit_for(request.node)
    watchdog = threading.Timer(limit_s, _abort, args=(request.config, request.node.nodeid, limit_s))
    watchdog.daemon = True
    watchdog.start()
    try:
        yield
    finally:
        watchdog.cancel()
