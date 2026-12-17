"""
End-to-end tests of the command line: `python run_tests.py ...` is started as a
real subprocess, exactly as a user or a CI job would, and we check the exit
code (0 = all PASS, 1 = a run FAILED, 2 = configuration/infrastructure error),
the text output and the files written.

Every subprocess has a hard timeout, so a hang fails the test instead of
blocking the suite.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.conftest import ROOT, ephemeral_overrides

pytestmark = [pytest.mark.e2e, pytest.mark.slow]  # each subprocess costs about 1.4 s (interpreter + matplotlib import)
TIMEOUT_S = 60


def write_config(tmp_path, name="cfg.yaml", plots=False, **extra):
    """A config on ephemeral ports with results in tmp_path/results."""
    overrides = ephemeral_overrides(tmp_path, **extra)
    overrides["analysis"]["visualization"]["enabled"] = plots
    path = tmp_path / name
    path.write_text(yaml.safe_dump(overrides), encoding="utf-8")
    return path


def cli(*args, config=None, env=None):
    """Run `python run_tests.py [--config X] args...` and return the finished process."""
    cmd = [sys.executable, str(ROOT / "run_tests.py")]
    if config is not None:
        cmd += ["--config", str(config)]
    cmd += [str(a) for a in args]
    env = dict(os.environ, PYTHONUTF8="1", MPLBACKEND="Agg", **(env or {}))
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=TIMEOUT_S)


def result_files(tmp_path):
    return sorted((tmp_path / "results" / "runs").glob("*/result.json"))


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """One full `run` of all three ammeters, shared by the read-only tests below."""
    tmp = tmp_path_factory.mktemp("cli_session")
    config = write_config(tmp)
    proc = cli("run", "-n", 6, "-f", 100, "-t", "smoke", config=config)
    return {"tmp": tmp, "config": config, "proc": proc}


# ------------------------------------------------------------------ exit 0
def test_run_all_exits_0_and_prints_comparison(session):
    proc = session["proc"]
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "Cross-ammeter comparison" in proc.stdout
    assert "Traceback" not in proc.stderr


def test_run_all_writes_runs_comparison_and_index(session):
    tmp = session["tmp"]
    assert len(result_files(tmp)) == 3
    comparisons = list((tmp / "results" / "comparisons").glob("*/comparison.json"))
    assert len(comparisons) == 1
    assert (comparisons[0].parent / "report.md").exists()
    index = (tmp / "results" / "index.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(index) == 3
    record = json.loads(result_files(tmp)[0].read_text(encoding="utf-8"))
    assert record["verdict"]["status"] == "PASS" and record["tags"] == ["smoke"]


def test_run_single_ammeter_with_count_and_frequency(tmp_path):
    proc = cli("run", "-a", "greenlee", "-n", 5, "-f", 100, config=write_config(tmp_path))
    assert proc.returncode == 0, proc.stderr
    assert "Verdict: PASS" in proc.stdout and "Saved to:" in proc.stdout
    (path,) = result_files(tmp_path)
    plan = json.loads(path.read_text(encoding="utf-8"))["metadata"]["sampling_plan"]
    assert plan["count"] == 5 and plan["frequency_hz"] == 100


def test_run_with_duration_and_frequency_derives_count(tmp_path):
    proc = cli("run", "-a", "entes", "-d", 0.2, "-f", 25, config=write_config(tmp_path))
    assert proc.returncode == 0, proc.stderr
    (path,) = result_files(tmp_path)
    plan = json.loads(path.read_text(encoding="utf-8"))["metadata"]["sampling_plan"]
    assert plan["count"] == 5 and plan["duration_s"] == pytest.approx(0.2)


def test_run_with_count_and_duration_derives_frequency(tmp_path):
    proc = cli("run", "-a", "circutor", "-n", 10, "-d", 0.1, config=write_config(tmp_path))
    assert proc.returncode == 0, proc.stderr
    (path,) = result_files(tmp_path)
    plan = json.loads(path.read_text(encoding="utf-8"))["metadata"]["sampling_plan"]
    assert plan["count"] == 10 and plan["frequency_hz"] == pytest.approx(100)


def test_run_subset_of_ammeters(tmp_path):
    proc = cli("run", "-a", "entes", "-a", "circutor", "-n", 4, "-f", 100, config=write_config(tmp_path))
    assert proc.returncode == 0, proc.stderr
    assert {json.loads(p.read_text(encoding="utf-8"))["ammeter"] for p in result_files(tmp_path)} \
        == {"entes", "circutor"}
    assert "greenlee" not in proc.stdout


def test_no_plots_flag_and_default_plots(tmp_path):
    pytest.importorskip("matplotlib")
    config = write_config(tmp_path, plots=True)
    assert cli("run", "-a", "greenlee", "-n", 5, "-f", 100, "--no-plots", config=config).returncode == 0
    run_dir = result_files(tmp_path)[0].parent
    assert not list(run_dir.glob("*.png"))
    assert cli("run", "-a", "entes", "-n", 5, "-f", 100, config=config).returncode == 0
    with_plots = [p.parent for p in result_files(tmp_path) if "entes" in p.parent.name][0]
    assert (with_plots / "time_series.png").stat().st_size > 0
    assert (with_plots / "histogram.png").stat().st_size > 0


# ------------------------------------------------- list / show / compare
def test_list_shows_runs_and_filters(session):
    config = session["config"]
    out = cli("list", config=config)
    assert out.returncode == 0
    assert all(name in out.stdout for name in ("greenlee", "entes", "circutor"))
    only = cli("list", "-a", "entes", config=config)
    assert "entes" in only.stdout and "greenlee" not in only.stdout
    assert "smoke" not in cli("list", "--tag", "nope", config=config).stdout.replace("tags", "")
    limited = cli("list", "--limit", 1, config=config)
    assert limited.returncode == 0 and sum(n in limited.stdout for n in ("greenlee", "entes", "circutor")) == 1


def _run_ids(session):
    return [json.loads(p.read_text(encoding="utf-8"))["run_id"] for p in result_files(session["tmp"])]


def test_show_valid_run_by_full_id_and_by_8_char_suffix(session):
    run_id = _run_ids(session)[0]
    for ref in (run_id, run_id[-8:]):
        proc = cli("show", ref, config=session["config"])
        assert proc.returncode == 0, proc.stderr
        assert run_id in proc.stdout and "mean [A]" in proc.stdout


def test_compare_two_runs(session):
    ids = _run_ids(session)[:2]
    proc = cli("compare", *ids, config=session["config"])
    assert proc.returncode == 0, proc.stderr
    assert all(i in proc.stdout for i in ids)


# ------------------------------------------------------------------ exit 1
def test_failed_verdict_exits_1(tmp_path):
    config = write_config(
        tmp_path,
        testing={"request": {"retries": 0, "timeout_seconds": 0.2}},
        error_simulation={"enabled": True, "seed": 1, "drop_probability": 1.0})
    proc = cli("run", "-a", "greenlee", "-n", 3, "-f", 100, config=config)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "Verdict: FAIL" in proc.stdout
    assert "Traceback" not in proc.stderr
    (path,) = result_files(tmp_path)  # a failed run is still archived
    assert json.loads(path.read_text(encoding="utf-8"))["verdict"]["status"] == "FAIL"


def test_one_failing_ammeter_makes_session_exit_1(tmp_path):
    config = write_config(
        tmp_path,
        testing={"request": {"retries": 0, "timeout_seconds": 0.2}},
        error_simulation={"enabled": True, "seed": 1, "spike_probability": 1.0, "spike_factor": 1000.0})
    proc = cli("run", "-n", 3, "-f", 100, config=config)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "FAIL" in proc.stdout


# ------------------------------------------------------------------ exit 2
def assert_clean_error(proc, text):
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "error:" in proc.stderr and text in proc.stderr
    assert "Traceback" not in proc.stderr  # one line, no stack trace


def test_missing_config_file_exits_2(tmp_path):
    assert_clean_error(cli("run", config=tmp_path / "nope.yaml"), "not found")


def test_malformed_yaml_exits_2(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("testing: [unclosed", encoding="utf-8")
    assert_clean_error(cli("run", config=bad), "Invalid YAML")


def test_invalid_config_value_exits_2(tmp_path):
    config = write_config(tmp_path, testing={"request": {"retries": -1}})
    assert_clean_error(cli("run", config=config), "retries")


def test_unknown_ammeter_exits_2(tmp_path):
    assert_clean_error(cli("run", "-a", "fluke", config=write_config(tmp_path)), "Unknown ammeter")


def test_inconsistent_sampling_arguments_exit_2(tmp_path):
    proc = cli("run", "-a", "greenlee", "-n", 100, "-d", 1, "-f", 10, config=write_config(tmp_path))
    assert_clean_error(proc, "Inconsistent")


def test_invalid_frequency_exits_2(tmp_path):
    proc = cli("run", "-a", "greenlee", "-n", 10, "-f", 0, config=write_config(tmp_path))
    assert_clean_error(proc, "positive")


def test_show_unknown_run_exits_2(tmp_path):
    assert_clean_error(cli("show", "does-not-exist", config=write_config(tmp_path)), "No unique run")


def test_compare_unknown_run_exits_2(tmp_path):
    assert_clean_error(cli("compare", "nope", "nope2", config=write_config(tmp_path)), "No unique run")


# --------------------------------------------------------------- usage
def test_help_exits_0_and_lists_commands():
    proc = cli("--help")
    assert proc.returncode == 0
    for word in ("run", "list", "show", "compare"):
        assert word in proc.stdout


def test_no_command_is_a_usage_error():
    proc = cli()
    assert proc.returncode == 2 and "usage:" in proc.stderr


# ------------------------------------------------------------ the original demo
def test_original_main_py_returns_data_from_all_three_ammeters():
    """Assignment step zero: 'make the main.py script work and return data from the ammeters'.

    main.py uses the fixed ports 5000-5002 on purpose (as the README documents), so the test
    is skipped if something already listens there, for example a demo you started by hand.
    """
    from src.testing.emulators import port_is_listening
    busy = [p for p in (5000, 5001, 5002) if port_is_listening("localhost", p)]
    if busy:
        pytest.skip(f"ports {busy} are in use")
    env = dict(os.environ, PYTHONUTF8="1")
    proc = subprocess.run([sys.executable, str(ROOT / "main.py")], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=TIMEOUT_S)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    for port in (5000, 5001, 5002):
        assert f"Received current measurement from port {port}:" in proc.stdout
    assert "No data received" not in proc.stdout and "Invalid response" not in proc.stdout


# ------------------------------------------------ --set and AMMETER__* overrides
def test_set_overrides_beat_the_config_file(tmp_path):
    config = write_config(tmp_path)
    other = tmp_path / "elsewhere"
    proc = cli("run", "-a", "greenlee", "-n", 4, "-f", 100, "--set", f"result_management.results_dir={other.as_posix()}",
               config=config)
    assert proc.returncode == 0, proc.stderr
    assert list((other / "runs").glob("*/result.json"))
    assert not result_files(tmp_path)               # nothing went to the file's results_dir


def test_set_changes_the_verdict_threshold(tmp_path):
    """An impossible expected range makes every reading out of range (FAIL); relaxing max_out_of_range gives PASS."""
    config = write_config(tmp_path)
    strict = cli("run", "-a", "greenlee", "-n", 4, "-f", 100, "--set", "ammeters.greenlee.expected_range_a=[1000, 2000]",
                 config=config)
    assert strict.returncode == 1
    relaxed = cli("run", "-a", "greenlee", "-n", 4, "-f", 100, "--set", "ammeters.greenlee.expected_range_a=[1000, 2000]",
                  "--set", "analysis.acceptance.max_out_of_range=99", config=config)
    assert relaxed.returncode == 0


def test_environment_variable_override_and_set_beats_it(tmp_path):
    config = write_config(tmp_path)
    env_dir = tmp_path / "from_env"
    cli_dir = tmp_path / "from_set"
    env = {"AMMETER__RESULT_MANAGEMENT__RESULTS_DIR": str(env_dir)}
    assert cli("run", "-a", "entes", "-n", 4, "-f", 100, config=config, env=env).returncode == 0
    assert list((env_dir / "runs").glob("*/result.json"))
    assert cli("run", "-a", "entes", "-n", 4, "-f", 100, "--set", f"result_management.results_dir={cli_dir.as_posix()}",
               config=config, env=env).returncode == 0
    assert list((cli_dir / "runs").glob("*/result.json"))
    assert len(list((env_dir / "runs").glob("*/result.json"))) == 1   # --set won the second time


def test_list_honours_set(tmp_path):
    config = write_config(tmp_path)
    cli("run", "-a", "entes", "-n", 4, "-f", 100, config=config)
    other = tmp_path / "empty_dir"
    listing = cli("list", "--set", f"result_management.results_dir={other.as_posix()}", config=config)
    assert listing.returncode == 0 and "entes" not in listing.stdout


@pytest.mark.parametrize("args, env, msg", [
    (["--set", "oops"], {}, "section.key=value"),
    (["--set", "analysis.acceptance.min_success_rat=1"], {}, "did you mean 'min_success_rate'"),
    (["--set", "testing.request.retries=-1"], {}, "retries"),
    ([], {"AMMETER__TESTING__SAMPLING__MEASUREMENTS_COUNT": "x"}, "AMMETER__TESTING__SAMPLING__MEASUREMENTS_COUNT"),
    ([], {"AMMETER__TESTING__NOPE": "1"}, "unknown config key 'testing.nope'"),
], ids=["no-equals", "typo", "bad-value", "bad-env-value", "bad-env-key"])
def test_bad_overrides_exit_2(tmp_path, args, env, msg):
    proc = cli("run", "-a", "entes", "-n", 4, "-f", 100, *args, config=write_config(tmp_path), env=env)
    assert proc.returncode == 2 and msg in proc.stderr
