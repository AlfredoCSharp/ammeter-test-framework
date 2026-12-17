import pytest

from src.testing.results import ResultStore, new_run_id
from src.utils.config import DEFAULT_CONFIG, ConfigError, deep_merge, load_config

pytestmark = pytest.mark.unit


# --------------------------------------------------------------- result store
def _record(ammeter, mean, tags=()):
    return {
        "run_id": new_run_id(ammeter), "ammeter": ammeter, "started_at": "2026-01-01T00:00:00",
        "tags": list(tags),
        "analysis": {"measurement": {"count": 3, "mean": mean, "median": mean, "std_dev": 0.1,
                                     "min": mean - 1, "max": mean + 1},
                     "reliability": {"success_rate": 1.0}},
        "samples": [],
    }


def test_run_ids_are_unique():
    assert len({new_run_id("x") for _ in range(500)}) == 500


def test_save_list_load_roundtrip(tmp_path):
    store = ResultStore(tmp_path)
    a, b = _record("greenlee", 1.0, ["nightly"]), _record("entes", 50.0)
    store.save_run(a)
    store.save_run(b)
    assert {r["run_id"] for r in store.list_runs()} == {a["run_id"], b["run_id"]}
    assert [r["ammeter"] for r in store.list_runs(ammeter="entes")] == ["entes"]
    assert [r["run_id"] for r in store.list_runs(tag="nightly")] == [a["run_id"]]
    loaded = store.load_run(a["run_id"])
    assert loaded["analysis"]["measurement"]["mean"] == 1.0
    assert loaded["schema_version"] == 1


def test_load_by_unique_suffix_and_missing(tmp_path):
    store = ResultStore(tmp_path)
    rec = _record("circutor", 0.05)
    store.save_run(rec)
    assert store.load_run(rec["run_id"][-8:])["run_id"] == rec["run_id"]
    with pytest.raises(FileNotFoundError):
        store.load_run("does-not-exist")


def test_compare_runs(tmp_path):
    store = ResultStore(tmp_path)
    ids = []
    for mean in (1.0, 2.0):
        rec = _record("greenlee", mean)
        store.save_run(rec)
        ids.append(rec["run_id"])
    rows = store.compare_runs(ids)
    assert [r["mean_a"] for r in rows] == [1.0, 2.0]


def test_corrupt_index_line_is_skipped(tmp_path):
    store = ResultStore(tmp_path)
    store.save_run(_record("greenlee", 1.0))
    with open(store.index_path, "a", encoding="utf-8") as f:
        f.write("{not json\n")
    assert len(store.list_runs()) == 1


def test_no_temp_files_left(tmp_path):
    store = ResultStore(tmp_path)
    store.save_run(_record("greenlee", 1.0))
    assert not list(tmp_path.rglob("*.tmp"))


# --------------------------------------------------------------------- config
def test_defaults_without_file():
    cfg = load_config(None)
    assert cfg["ammeters"]["greenlee"]["port"] == 5000


def test_repository_config_is_valid():
    cfg = load_config("config/config.yaml")
    assert set(cfg["ammeters"]) == {"greenlee", "entes", "circutor"}


def test_deep_merge_does_not_mutate():
    merged = deep_merge(DEFAULT_CONFIG, {"testing": {"request": {"retries": 9}}})
    assert merged["testing"]["request"]["retries"] == 9
    assert DEFAULT_CONFIG["testing"]["request"]["retries"] == 2
    assert merged["testing"]["request"]["timeout_seconds"] == 2.0


@pytest.mark.parametrize("override, msg", [
    ({"testing": {"sampling": {"measurements_count": -5}}}, "measurements_count"),
    ({"testing": {"request": {"retries": -1}}}, "retries"),
    ({"ammeters": {"greenlee": {"port": 70000}}}, "invalid port"),
    ({"ammeters": {"x": {"port": 1}}}, "needs 'port' and 'command'"),
    ({"ammeters": {"greenlee": {"expected_range_a": [10, 1]}}}, "expected_range_a"),
    ({"error_simulation": {"drop_probability": 1.5}}, "probability"),
], ids=["negative-count", "negative-retries", "port-too-high", "missing-command", "inverted-range", "probability-above-1"])
def test_invalid_config_rejected(override, msg):
    with pytest.raises(ConfigError, match=msg):
        load_config(None, override)


def test_missing_and_malformed_files(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml")
    bad = tmp_path / "bad.yaml"
    bad.write_text("testing: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="Invalid YAML"):
        load_config(bad)


# ------------------------------------------------ strict validation (typos, types, ranges)
@pytest.mark.parametrize("override, msg", [
    # typos and structure
    ({"analisys": {"outlier_z_threshold": 5}}, "unknown config key 'analisys'.*did you mean 'analysis'"),
    ({"testing": {"sampling": {"measurments_count": 5}}},
     "'testing.sampling.measurments_count'.*did you mean 'measurements_count'"),
    ({"ammeters": {"entes": {"expected_range": [1, 2]}}}, "'ammeters.entes.expected_range'.*did you mean"),
    ({"analysis": None}, "'analysis' must be a mapping"),
    ({"testing": {"request": 5}}, "'testing.request' must be a mapping"),
    # plot types
    ({"analysis": {"visualization": {"plot_types": ["pie"]}}}, "unknown plot type 'pie'"),
    ({"analysis": {"visualization": {"plot_types": "histogram"}}}, "plot_types.*must be a list"),
    # numbers and integers
    ({"testing": {"sampling": {"measurements_count": 2.5}}}, "measurements_count.*positive integer"),
    ({"testing": {"sampling": {"measurements_count": True}}}, "measurements_count"),
    ({"testing": {"sampling": {"sampling_frequency_hz": "fast"}}}, "sampling_frequency_hz"),
    ({"testing": {"sampling": {"sampling_frequency_hz": float("nan")}}}, "sampling_frequency_hz"),
    ({"testing": {"request": {"retries": True}}}, "retries"),
    ({"testing": {"request": {"retry_delay_seconds": -1}}}, "retry_delay_seconds"),
    ({"testing": {"request": {"host": ""}}}, "testing.request.host"),
    ({"emulators": {"startup_timeout_seconds": -3}}, "startup_timeout_seconds"),
    ({"emulators": {"autostart": "false"}}, "autostart.*true or false"),
    ({"analysis": {"outlier_z_threshold": -1}}, "outlier_z_threshold"),
    ({"analysis": {"outlier_z_threshold": "x"}}, "outlier_z_threshold"),
    ({"analysis": {"reference_current_a": "abc"}}, "reference_current_a"),
    ({"analysis": {"acceptance": {"min_success_rate": 5}}}, "min_success_rate.*probability"),
    ({"analysis": {"acceptance": {"max_out_of_range": -1}}}, "max_out_of_range"),
    ({"analysis": {"visualization": {"enabled": "yes"}}}, "visualization.enabled"),
    ({"result_management": {"results_dir": ""}}, "results_dir"),
    ({"result_management": {"save_raw_samples": 1}}, "save_raw_samples"),
    # fault simulation
    ({"error_simulation": {"enabled": "no"}}, "error_simulation.enabled"),
    ({"error_simulation": {"seed": "x"}}, "error_simulation.seed"),
    ({"error_simulation": {"delay_seconds": -1}}, "delay_seconds"),
    ({"error_simulation": {"spike_factor": 0}}, "spike_factor"),
    # ammeters
    ({"ammeters": {"entes": {"port": 5000}}}, "same port 5000"),
    ({"ammeters": {"entes": {"port": True}}}, "invalid port"),
    ({"ammeters": {"entes": {"command": ""}}}, "command.*non-empty"),
    ({"ammeters": {"entes": {"expected_range_a": 5}}}, "expected_range_a"),
    ({"ammeters": {"entes": {"expected_range_a": ["a", "b"]}}}, "expected_range_a"),
    ({"ammeters": {"entes": {"expected_range_a": [1, 2, 3]}}}, "expected_range_a"),
    # sampling consistency is checked when the config loads, not mid-run
    ({"testing": {"sampling": {"measurements_count": 10, "total_duration_seconds": 100,
                               "sampling_frequency_hz": 10}}}, "testing.sampling: Inconsistent sampling"),
])
def test_strict_validation_rejects(override, msg):
    with pytest.raises(ConfigError, match=msg):
        load_config(None, override)


def test_same_port_allowed_on_different_hosts_and_port_zero_repeats():
    load_config(None, {"ammeters": {"entes": {"port": 5000, "host": "10.0.0.2"}}})
    load_config(None, {"ammeters": {n: {"port": 0} for n in ("greenlee", "entes", "circutor")}})


def test_a_fourth_ammeter_with_any_name_is_accepted():
    cfg = load_config(None, {"ammeters": {"acme": {"port": 5009, "command": "READ", "expected_range_a": [0, 1]}}})
    assert "acme" in cfg["ammeters"]


def test_consistent_three_way_sampling_is_accepted():
    load_config(None, {"testing": {"sampling": {"measurements_count": 100, "total_duration_seconds": 10,
                                                "sampling_frequency_hz": 10}}})


def test_all_shipped_plot_types_are_known_to_the_validator():
    from src.utils.config import KNOWN_PLOT_TYPES
    assert set(DEFAULT_CONFIG["analysis"]["visualization"]["plot_types"]) == set(KNOWN_PLOT_TYPES)
    for t in KNOWN_PLOT_TYPES:
        load_config(None, {"analysis": {"visualization": {"plot_types": [t]}}})


def test_shipped_configs_are_valid():
    from pathlib import Path
    for f in Path(__file__).resolve().parent.parent.joinpath("config").glob("*.yaml"):
        load_config(f)
