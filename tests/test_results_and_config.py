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
