"""End-to-end tests: config -> emulators -> sampling -> analysis -> archive."""
import json
from pathlib import Path

import pytest

import run_tests
from ammeter_framework.testing.test_framework import AmmeterTestFramework
from ammeter_framework.utils.config import ConfigError
from tests.conftest import ROOT, ephemeral_overrides


@pytest.mark.integration
@pytest.mark.parametrize("ammeter", ["greenlee", "entes", "circutor"])
def test_run_test_passes_and_is_archived(framework, ammeter):
    record = framework.run_test(ammeter)
    assert record["verdict"]["status"] == "PASS", record["verdict"]
    m = record["analysis"]["measurement"]
    assert m["count"] == 10
    assert m["min"] <= m["median"] <= m["max"]
    assert m["min"] <= m["mean"] <= m["max"]
    assert len(record["samples"]) == 10

    loaded = framework.store.load_run(record["run_id"])
    assert loaded["analysis"] == json.loads(json.dumps(record["analysis"]))
    assert loaded["metadata"]["sampling_plan"]["count"] == 10
    assert Path(record["directory"], "report.md").exists()


@pytest.mark.integration
def test_sampling_overrides(framework):
    record = framework.run_test("greenlee", total_duration_seconds=0.2, sampling_frequency_hz=25)
    assert record["metadata"]["sampling_plan"]["count"] == 5


@pytest.mark.integration
def test_run_all_produces_comparison(framework):
    summary = framework.run_all()
    assert set(summary["verdicts"]) == {"greenlee", "entes", "circutor"}
    cmp_ = summary["comparison"]
    assert cmp_["most_reliable"] in summary["verdicts"]
    assert len(cmp_["pairwise"]) == 3
    assert Path(summary["directory"], "comparison.json").exists()
    assert len(framework.store.list_runs()) == 3


@pytest.mark.integration
def test_unknown_ammeter(framework):
    with pytest.raises(ConfigError, match="Unknown ammeter"):
        framework.run_test("fluke")


@pytest.mark.integration
def test_error_simulation_fails_verdict_and_classifies_errors(tmp_path):
    overrides = ephemeral_overrides(
        tmp_path,
        testing={"request": {"retries": 0, "timeout_seconds": 0.2},
                 "sampling": {"measurements_count": 20}},
        error_simulation={"enabled": True, "seed": 3, "drop_probability": 0.3, "corrupt_probability": 0.2},
    )
    with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
        record = fw.run_test("entes")
    rel = record["analysis"]["reliability"]
    assert record["verdict"]["status"] == "FAIL"
    assert 0 < rel["success_rate"] < 1
    assert rel["error_types"].get("InvalidResponseError", 0) == rel["failed"]
    assert record["metadata"]["error_simulation"]["profile"]["drop_probability"] == 0.3


@pytest.mark.integration
def test_spikes_are_flagged_out_of_range(tmp_path):
    overrides = ephemeral_overrides(
        tmp_path, error_simulation={"enabled": True, "spike_probability": 1.0, "spike_factor": 1000.0})
    with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
        record = fw.run_test("entes")
    assert record["analysis"]["measurement"]["out_of_range_count"] == 10
    assert record["verdict"]["status"] == "FAIL"


@pytest.mark.integration
def test_reference_current_enables_accuracy(tmp_path):
    overrides = ephemeral_overrides(tmp_path, analysis={"reference_current_a": 100.0})
    with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
        record = fw.run_test("entes")
    assert "bias_a" in record["analysis"]["accuracy"]


@pytest.mark.e2e
def test_cli_end_to_end(tmp_path, capsys):
    import yaml
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text(yaml.safe_dump(ephemeral_overrides(tmp_path)), encoding="utf-8")
    assert run_tests.main(["--config", str(cfg), "run", "-n", "5", "-f", "50"]) == 0
    out = capsys.readouterr().out
    assert "Cross-ammeter comparison" in out
    assert run_tests.main(["--config", str(cfg), "list"]) == 0
    assert "greenlee" in capsys.readouterr().out
    assert run_tests.main(["--config", str(cfg), "show", "nope"]) == 2


@pytest.mark.integration
def test_per_ammeter_acceptance_gives_different_verdicts_in_one_session(tmp_path):
    """Impossible ranges put every reading out of range; only greenlee is allowed to tolerate that."""
    impossible = {"expected_range_a": [1000.0, 2000.0]}
    overrides = ephemeral_overrides(tmp_path, ammeters={
        "greenlee": {**impossible, "acceptance": {"max_out_of_range": 99}},
        "entes": impossible,
    })
    with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
        summary = fw.run_all(["greenlee", "entes"])
    assert summary["verdicts"] == {"greenlee": "PASS", "entes": "FAIL"}
    meta = {t: r["metadata"]["acceptance"] for t, r in summary["records"].items()}
    assert meta["greenlee"] == {"min_success_rate": 1.0, "max_out_of_range": 99}   # recorded in the archive
    assert meta["entes"] == {"min_success_rate": 1.0, "max_out_of_range": 0}
