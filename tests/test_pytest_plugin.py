"""
The pytest plugin (ammeter_framework/pytest_plugin.py): fixtures for writing ammeter tests in pytest.

Each test runs pytest *inside* pytest (the `pytester` fixture) on a small test file, with a config
that puts every emulator on a free port, so nothing here depends on ports 5000-5002 being free.
"""
import shutil
import xml.etree.ElementTree as ET

import pytest
import yaml

from ammeter_framework.pytest_plugin import assert_run_passed
from tests.conftest import ROOT, ephemeral_overrides

PLUGIN = ("-p", "ammeter_framework.pytest_plugin")


@pytest.fixture
def ammeter_yaml(pytester, tmp_path):
    """config.yaml with ephemeral ports, small sampling plan and no plots, written next to the test file."""
    from ammeter_framework.utils.config import deep_merge

    base = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
    config = deep_merge(base, ephemeral_overrides(tmp_path))
    path = pytester.path / "ammeter.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return path


def run_inner(pytester, *args):
    return pytester.runpytest(*PLUGIN, "--ammeter-config", "ammeter.yaml", "-p", "no:cacheprovider", *args)


@pytest.mark.integration
def test_ammeter_run_returns_a_judged_record(pytester, ammeter_yaml):
    pytester.makepyfile("""
        def test_greenlee(ammeter_run):
            record = ammeter_run("greenlee", measurements_count=5, sampling_frequency_hz=50)
            assert record["ammeter"] == "greenlee"
            assert record["verdict"]["status"] == "PASS"
            assert record["analysis"]["reliability"]["succeeded"] == 5
    """)
    run_inner(pytester).assert_outcomes(passed=1)


@pytest.mark.integration
def test_ammeter_name_runs_the_test_once_per_configured_ammeter(pytester, ammeter_yaml):
    pytester.makepyfile("""
        def test_each(ammeter_name, ammeter_run):
            assert ammeter_run(ammeter_name, measurements_count=3, sampling_frequency_hz=50)["verdict"]["status"] == "PASS"
    """)
    result = run_inner(pytester, "-v")
    result.assert_outcomes(passed=3)
    result.stdout.fnmatch_lines(["*test_each?greenlee? PASSED*", "*test_each?entes? PASSED*",
                                 "*test_each?circutor? PASSED*"])


@pytest.mark.integration
def test_ammeter_name_includes_an_ammeter_added_in_the_config_file(pytester, ammeter_yaml):
    config = yaml.safe_load(ammeter_yaml.read_text(encoding="utf-8"))
    config["ammeters"]["bench_meter"] = {"port": 0, "command": "MEASURE -x", "expected_range_a": [0, 1]}
    ammeter_yaml.write_text(yaml.safe_dump(config), encoding="utf-8")
    pytester.makepyfile("""
        def test_each(ammeter_name):
            pass
    """)
    result = run_inner(pytester, "-v")
    result.assert_outcomes(passed=4)
    result.stdout.fnmatch_lines(["*test_each?bench_meter? PASSED*"])


@pytest.mark.integration
def test_an_explicit_parametrize_of_ammeter_name_wins(pytester, ammeter_yaml):
    pytester.makepyfile("""
        import pytest

        @pytest.mark.parametrize("ammeter_name", ["entes"])
        def test_one(ammeter_name):
            assert ammeter_name == "entes"
    """)
    run_inner(pytester).assert_outcomes(passed=1)


@pytest.mark.integration
def test_ammeter_client_measures_in_amperes(pytester, ammeter_yaml):
    pytester.makepyfile("""
        def test_client(ammeter_client):
            client = ammeter_client("circutor")
            value = client.measure()
            assert isinstance(value, float)
            assert 0.001 <= value <= 0.1
    """)
    run_inner(pytester).assert_outcomes(passed=1)


@pytest.mark.integration
def test_the_framework_is_shared_by_the_whole_session(pytester, ammeter_yaml):
    pytester.makepyfile("""
        seen = []

        def test_a(ammeter_test_framework):
            seen.append(ammeter_test_framework)

        def test_b(ammeter_test_framework):
            assert seen == [ammeter_test_framework]
    """)
    run_inner(pytester).assert_outcomes(passed=2)


@pytest.mark.integration
def test_run_id_and_verdict_are_recorded_in_the_junit_report(pytester, ammeter_yaml):
    pytester.makepyfile("""
        def test_greenlee(ammeter_run):
            ammeter_run("greenlee", measurements_count=3, sampling_frequency_hz=50)
    """)
    run_inner(pytester, "--junitxml=report.xml").assert_outcomes(passed=1)
    props = {p.get("name"): p.get("value")
             for p in ET.parse(pytester.path / "report.xml").getroot().iter("property")}
    assert props["ammeter_verdict"] == "PASS"
    assert "greenlee" in props["ammeter_run_id"]


@pytest.mark.integration
def test_runs_are_archived_in_a_temporary_folder_by_default(pytester, ammeter_yaml):
    pytester.makepyfile("""
        from pathlib import Path

        def test_greenlee(ammeter_run, ammeter_test_framework, tmp_path_factory):
            record = ammeter_run("greenlee", measurements_count=3, sampling_frequency_hz=50)
            assert Path(record["directory"]).is_relative_to(tmp_path_factory.getbasetemp())
    """)
    run_inner(pytester).assert_outcomes(passed=1)


@pytest.mark.integration
def test_ammeter_results_dir_keeps_the_runs(pytester, ammeter_yaml):
    pytester.makepyfile("""
        def test_greenlee(ammeter_run):
            ammeter_run("greenlee", measurements_count=3, sampling_frequency_hz=50)
    """)
    run_inner(pytester, "--ammeter-results-dir", "kept").assert_outcomes(passed=1)
    assert len(list((pytester.path / "kept" / "runs").iterdir())) == 1
    assert (pytester.path / "kept" / "index.jsonl").is_file()


@pytest.mark.integration
def test_ammeter_config_overrides_can_be_extended_in_a_conftest(pytester, ammeter_yaml):
    pytester.makeconftest("""
        import pytest

        @pytest.fixture(scope="session")
        def ammeter_config_overrides(ammeter_config_overrides):
            ammeter_config_overrides["analysis"] = {"acceptance": {"min_success_rate": 0.5}}
            return ammeter_config_overrides
    """)
    pytester.makepyfile("""
        def test_override(ammeter_test_framework):
            assert ammeter_test_framework.acceptance_for("greenlee")["min_success_rate"] == 0.5
    """)
    run_inner(pytester).assert_outcomes(passed=1)


@pytest.mark.integration
def test_terminal_summary_lists_each_ammeter_run(pytester, ammeter_yaml):
    pytester.makepyfile("""
        def test_greenlee(ammeter_run):
            ammeter_run("greenlee", measurements_count=3, sampling_frequency_hz=50)
    """)
    result = run_inner(pytester)
    result.stdout.fnmatch_lines(["*ammeter runs*", "*PASS*greenlee*"])


@pytest.mark.integration
def test_a_missing_config_file_is_a_clear_usage_error(pytester):
    pytester.makepyfile("def test_x(ammeter_name): pass")
    result = pytester.runpytest(*PLUGIN, "--ammeter-config", "nope.yaml")
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*Config file not found*nope.yaml*"])


@pytest.mark.slow
@pytest.mark.integration
def test_fixtures_are_listed_by_pytest_fixtures(pytester, monkeypatch):
    # a real subprocess: the in-process run does not list fixtures of a plugin the outer run already loaded
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    result = pytester.runpytest_subprocess(*PLUGIN, "--fixtures")
    out = result.stdout.str()
    for name in ("ammeter_run", "ammeter_client", "ammeter_test_framework", "ammeter_config_overrides"):
        assert f"{name} " in out, name


@pytest.mark.integration
def test_example_file_passes(pytester, ammeter_yaml):
    shutil.copy(ROOT / "examples" / "test_with_fixtures.py", pytester.path)
    run_inner(pytester).assert_outcomes(passed=5)


# ------------------------------------------------------------ assert_run_passed (no pytester needed)
@pytest.mark.unit
def test_assert_run_passed_accepts_a_pass():
    assert_run_passed({"run_id": "r1", "ammeter": "entes", "verdict": {"status": "PASS", "reasons": []}})


@pytest.mark.unit
def test_assert_run_passed_explains_a_fail():
    record = {"run_id": "20261217T000000_entes_abcd1234", "ammeter": "entes",
              "verdict": {"status": "FAIL", "reasons": ["success rate 80.0% < 100%"]}}
    with pytest.raises(AssertionError) as exc:
        assert_run_passed(record)
    message = str(exc.value)
    assert "entes" in message and "abcd1234" in message and "success rate 80.0% < 100%" in message
