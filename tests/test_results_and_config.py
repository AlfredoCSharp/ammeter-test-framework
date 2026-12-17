import pytest

from ammeter_framework.testing.results import ResultStore, new_run_id
from ammeter_framework.utils.config import DEFAULT_CONFIG, ConfigError, deep_merge, load_config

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
    from ammeter_framework.utils.config import KNOWN_PLOT_TYPES
    assert set(DEFAULT_CONFIG["analysis"]["visualization"]["plot_types"]) == set(KNOWN_PLOT_TYPES)
    for t in KNOWN_PLOT_TYPES:
        load_config(None, {"analysis": {"visualization": {"plot_types": [t]}}})


def test_shipped_configs_are_valid():
    from pathlib import Path
    for f in Path(__file__).resolve().parent.parent.joinpath("config").glob("*.yaml"):
        load_config(f)


# ------------------------------------------------ environment variables and --set
from ammeter_framework.utils.config import env_overrides, parse_value, set_overrides  # noqa: E402


@pytest.mark.parametrize("text, expected", [
    ("5", 5), ("0.5", 0.5), ("true", True), ("false", False), ("null", None), ("[1, 2.5]", [1, 2.5]),
    ("localhost", "localhost"), ("C:/data/results", "C:/data/results"), ("", ""), ("[unclosed", "[unclosed"),
])
def test_parse_value(text, expected):
    assert parse_value(text) == expected


def test_set_overrides_nest_and_later_wins():
    assert set_overrides(["testing.request.retries=5", "testing.request.host=h", "testing.request.retries=7"]) == \
        {"testing": {"request": {"retries": 7, "host": "h"}}}
    assert set_overrides(None) == {} and set_overrides([]) == {}


def test_set_value_may_contain_equals_sign():
    assert set_overrides(["ammeters.x.command=A=B"]) == {"ammeters": {"x": {"command": "A=B"}}}


@pytest.mark.parametrize("item", ["oops", "=5", ".x=1", "a..b=1", "novalue"])
def test_set_overrides_reject_malformed(item):
    with pytest.raises(ConfigError, match="section.key=value"):
        set_overrides([item])


def test_set_overrides_reject_value_and_section_clash():
    with pytest.raises(ConfigError, match="both as a value and as a section"):
        set_overrides(["testing=1", "testing.request.retries=2"])
    with pytest.raises(ConfigError, match="both as a value and as a section"):
        set_overrides(["testing.request.retries=2", "testing=1"])


def test_env_overrides_parse_nest_and_ignore_other_variables():
    env = {"AMMETER__TESTING__REQUEST__RETRIES": "4", "ammeter__analysis__outlier_z_threshold": "2.5",
           "AMMETER__AMMETERS__ENTES__EXPECTED_RANGE_A": "[1, 9]",
           "AMMETER_TEST_TIMEOUT": "10", "PATH": "x", "AMMETER": "y"}
    assert env_overrides(env) == {"testing": {"request": {"retries": 4}},
                                  "analysis": {"outlier_z_threshold": 2.5},
                                  "ammeters": {"entes": {"expected_range_a": [1, 9]}}}


def test_env_override_rejects_empty_segment():
    with pytest.raises(ConfigError, match="expected AMMETER__SECTION__KEY"):
        env_overrides({"AMMETER__TESTING____RETRIES": "1"})


def test_precedence_defaults_file_env_overrides(tmp_path):
    f = tmp_path / "c.yaml"
    f.write_text("testing:\n  request:\n    retries: 1\n    timeout_seconds: 1.5\n    retry_delay_seconds: 0.5\n",
                 encoding="utf-8")
    env = {"AMMETER__TESTING__REQUEST__RETRIES": "3", "AMMETER__TESTING__REQUEST__TIMEOUT_SECONDS": "2.5"}
    cfg = load_config(f, {"testing": {"request": {"timeout_seconds": 9.0}}}, environ=env)
    req = cfg["testing"]["request"]
    assert req["retries"] == 3                      # env beats file
    assert req["timeout_seconds"] == 9.0            # overrides (--set) beat env
    assert req["retry_delay_seconds"] == 0.5        # file beats defaults
    assert req["host"] == "localhost"               # default untouched


def test_env_overrides_are_validated_and_named_in_the_error():
    with pytest.raises(ConfigError, match="retries.*AMMETER__TESTING__REQUEST__RETRIES"):
        load_config(None, environ={"AMMETER__TESTING__REQUEST__RETRIES": "-2"})


def test_load_config_reads_the_real_environment_by_default(monkeypatch):
    monkeypatch.setenv("AMMETER__TESTING__REQUEST__RETRIES", "6")
    assert load_config(None)["testing"]["request"]["retries"] == 6
    monkeypatch.delenv("AMMETER__TESTING__REQUEST__RETRIES")
    assert load_config(None)["testing"]["request"]["retries"] == 2


@pytest.mark.parametrize("acceptance, msg", [
    ({"min_success_rate": 2}, "ammeters.entes.acceptance.min_success_rate.*probability"),
    ({"max_out_of_range": -1}, "ammeters.entes.acceptance.max_out_of_range"),
    ({"min_success_rat": 0.5}, "unknown config key 'ammeters.entes.acceptance.min_success_rat'.*did you mean"),
    ("strict", "'ammeters.entes.acceptance' must be a mapping"),
])
def test_invalid_per_ammeter_acceptance_rejected(acceptance, msg):
    with pytest.raises(ConfigError, match=msg):
        load_config(None, {"ammeters": {"entes": {"acceptance": acceptance}}})


def test_per_ammeter_acceptance_may_set_a_subset():
    cfg = load_config(None, {"ammeters": {"entes": {"acceptance": {"max_out_of_range": 3}}}})
    assert cfg["ammeters"]["entes"]["acceptance"] == {"max_out_of_range": 3}


def test_per_ammeter_acceptance_via_set_and_env():
    cfg = load_config(None, set_overrides(["ammeters.entes.acceptance.min_success_rate=0.8"]),
                      environ={"AMMETER__AMMETERS__CIRCUTOR__ACCEPTANCE__MAX_OUT_OF_RANGE": "4"})
    assert cfg["ammeters"]["entes"]["acceptance"] == {"min_success_rate": 0.8}
    assert cfg["ammeters"]["circutor"]["acceptance"] == {"max_out_of_range": 4}
