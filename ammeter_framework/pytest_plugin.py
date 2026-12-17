"""
pytest plugin: write ammeter tests as ordinary pytest tests.

    def test_greenlee_is_stable(ammeter_run):
        record = ammeter_run("greenlee", measurements_count=50, sampling_frequency_hz=10)
        assert_run_passed(record)

    def test_every_meter(ammeter_name, ammeter_run):      # one test per configured ammeter
        assert_run_passed(ammeter_run(ammeter_name))

Fixtures
    ammeter_test_framework    the AmmeterTestFramework, shared by the whole session (emulators start once)
    ammeter_run               factory: ammeter_run(name, **sampling) -> run record (sampled, judged, archived)
    ammeter_client            factory: ammeter_client(name) -> AmmeterClient, for single readings
    ammeter_name              parametrizes a test over every ammeter in the config file
    ammeter_config_overrides  config overrides; extend it in a conftest.py to change settings

Options
    --ammeter-config PATH        config file (default: ini option `ammeter_config`, else config/config.yaml
                                 under the rootdir; built-in defaults if that file does not exist)
    --ammeter-results-dir PATH   keep the archived runs there (default: a pytest temporary folder)

Loading: installed copies register it automatically (entry point in pyproject.toml); in a checkout,
`-p ammeter_framework.pytest_plugin` or `pytest_plugins = ["ammeter_framework.pytest_plugin"]` in the
root conftest.py (this repository does the latter).

The framework is imported inside the hooks and fixtures, not at the top: pytest can load a plugin
before pytest-cov starts measuring, and a top-level import would then hide the framework's
import-time lines from the coverage report.
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional

import pytest

if TYPE_CHECKING:
    from ammeter_framework.testing.ammeter_client import AmmeterClient
    from ammeter_framework.testing.test_framework import AmmeterTestFramework

_CONFIG_PATH = pytest.StashKey[Optional[Path]]()
_AMMETER_NAMES = pytest.StashKey[List[str]]()
_RUNS = pytest.StashKey[List[Dict[str, Any]]]()


# --------------------------------------------------------------------- options and set-up
def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("ammeter", "ammeter test framework")
    group.addoption("--ammeter-config", default=None, metavar="PATH",
                    help="ammeter config file (default: the ammeter_config ini option)")
    group.addoption("--ammeter-results-dir", default=None, metavar="PATH",
                    help="archive ammeter runs here instead of a pytest temporary folder")
    parser.addini("ammeter_config", "ammeter config file, relative to the rootdir",
                  default="config/config.yaml")


def _resolve_config_path(config: pytest.Config) -> Optional[Path]:
    explicit = config.getoption("ammeter_config")
    if explicit:
        return Path(explicit)  # given on the command line: must exist (load_config says so if not)
    default = config.rootpath / config.getini("ammeter_config")
    return default if default.is_file() else None


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """Load the config once, up front, so a bad file stops the run before any test starts."""
    from ammeter_framework.utils.config import ConfigError, load_config

    path = _resolve_config_path(config)
    try:
        names = list(load_config(path)["ammeters"])
    except ConfigError as exc:
        raise pytest.UsageError(f"ammeter plugin: {exc}") from exc
    config.stash[_CONFIG_PATH] = path
    config.stash[_AMMETER_NAMES] = names
    config.stash[_RUNS] = []


def _explicitly_parametrized(metafunc: pytest.Metafunc, argname: str) -> bool:
    for marker in metafunc.definition.iter_markers("parametrize"):
        names = marker.args[0]
        if isinstance(names, str):
            names = [n.strip() for n in names.split(",")]
        if argname in names:
            return True
    return False


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """A test that asks for `ammeter_name` runs once per ammeter in the config file."""
    if "ammeter_name" in metafunc.fixturenames and not _explicitly_parametrized(metafunc, "ammeter_name"):
        names = metafunc.config.stash[_AMMETER_NAMES]
        metafunc.parametrize("ammeter_name", names, ids=names)


# ------------------------------------------------------------------------------- fixtures
@pytest.fixture(scope="session")
def ammeter_config_overrides(request: pytest.FixtureRequest,
                             tmp_path_factory: pytest.TempPathFactory) -> Dict[str, Any]:
    """
    Config overrides laid over the config file (highest precedence). By default only the
    results folder: a pytest temporary folder, or --ammeter-results-dir. To change more,
    extend it in a conftest.py:

        @pytest.fixture(scope="session")
        def ammeter_config_overrides(ammeter_config_overrides):
            ammeter_config_overrides["analysis"] = {"acceptance": {"min_success_rate": 0.95}}
            return ammeter_config_overrides
    """
    results_dir = request.config.getoption("ammeter_results_dir")
    if not results_dir:
        results_dir = str(tmp_path_factory.mktemp("ammeter_results"))
    return {"result_management": {"results_dir": results_dir}}


@pytest.fixture(scope="session")
def ammeter_test_framework(request: pytest.FixtureRequest, ammeter_config_overrides: Dict[str, Any]):
    """The AmmeterTestFramework for the whole session; emulators it started are stopped at the end."""
    from ammeter_framework.testing.test_framework import AmmeterTestFramework

    path = request.config.stash[_CONFIG_PATH]
    with AmmeterTestFramework(str(path) if path else None, ammeter_config_overrides) as fw:
        yield fw


@pytest.fixture
def ammeter_run(ammeter_test_framework: AmmeterTestFramework,
                request: pytest.FixtureRequest) -> Callable[..., Dict[str, Any]]:
    """
    ammeter_run(name, measurements_count=None, total_duration_seconds=None,
    sampling_frequency_hz=None, tags=None) -> run record. Sampling arguments left out come from
    the config. Every run is archived; its run_id and verdict are added to the test's
    user_properties (so they appear in --junitxml) and listed at the end of the session.
    """
    runs = request.config.stash[_RUNS]

    def run(ammeter: str, **kwargs: Any) -> Dict[str, Any]:
        record = ammeter_test_framework.run_test(ammeter, **kwargs)
        request.node.user_properties.append(("ammeter_run_id", record["run_id"]))
        request.node.user_properties.append(("ammeter_verdict", record["verdict"]["status"]))
        runs.append({"nodeid": request.node.nodeid, "run_id": record["run_id"],
                     "status": record["verdict"]["status"], "reasons": record["verdict"]["reasons"]})
        return record

    return run


@pytest.fixture
def ammeter_client(ammeter_test_framework: AmmeterTestFramework) -> Callable[[str], AmmeterClient]:
    """ammeter_client(name) -> AmmeterClient; .measure() returns one reading in amperes."""
    return ammeter_test_framework.client


# -------------------------------------------------------------------------------- helpers
def assert_run_passed(record: Dict[str, Any]) -> None:
    """Fail with the run's own reasons (not just 'FAIL != PASS') if the verdict is not PASS."""
    verdict = record["verdict"]
    if verdict["status"] != "PASS":
        reasons = "; ".join(verdict.get("reasons") or ["no reason recorded"])
        raise AssertionError(f"{record['ammeter']} run {record['run_id']} {verdict['status']}: {reasons}")


# ------------------------------------------------------------------------------- reporting
def pytest_terminal_summary(terminalreporter, config: pytest.Config) -> None:
    runs = config.stash.get(_RUNS, [])
    if not runs:
        return
    terminalreporter.section("ammeter runs")
    for r in runs:
        line = f"{r['status']:4}  {r['run_id']}  {r['nodeid']}"
        if r["reasons"]:
            line += "  (" + "; ".join(r["reasons"]) + ")"
        terminalreporter.write_line(line)
