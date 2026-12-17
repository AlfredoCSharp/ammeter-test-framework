"""
Configuration loading.

The YAML file is merged over DEFAULT_CONFIG, so a config only needs to state
what differs from the defaults. Validation errors raise ConfigError with a
message that names the offending key.
"""
import copy
import difflib
import logging
import os
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional, Union

import yaml

logger = logging.getLogger(__name__)

ENV_PREFIX = "AMMETER__"   # AMMETER__TESTING__REQUEST__HOST=10.0.0.5  ->  testing.request.host


class ConfigError(ValueError):
    """Raised when the configuration is missing, malformed or inconsistent."""


KNOWN_PLOT_TYPES = ("time_series", "histogram", "timing", "comparison", "dashboard")
ACCEPTANCE_KEYS = ("min_success_rate", "max_out_of_range")
AMMETER_KEYS = ("port", "command", "expected_range_a", "host", "acceptance")

DEFAULT_CONFIG: Dict[str, Any] = {
    "testing": {
        "sampling": {
            "measurements_count": 20,
            "total_duration_seconds": None,
            "sampling_frequency_hz": 10.0,
        },
        "request": {
            "host": "localhost",
            "timeout_seconds": 2.0,
            "retries": 2,
            "retry_delay_seconds": 0.05,
        },
    },
    "emulators": {
        "autostart": True,
        "startup_timeout_seconds": 5.0,
    },
    "ammeters": {
        "greenlee": {
            "port": 5000,
            "command": "MEASURE_GREENLEE -get_measurement",
            "expected_range_a": [0.01, 100.0],
        },
        "entes": {
            "port": 5001,
            "command": "MEASURE_ENTES -get_data",
            "expected_range_a": [5.0, 200.0],
        },
        "circutor": {
            "port": 5002,
            "command": "MEASURE_CIRCUTOR -get_measurement",
            "expected_range_a": [0.001, 0.1],
        },
    },
    "analysis": {
        "outlier_z_threshold": 3.0,
        "reference_current_a": None,
        "acceptance": {
            "min_success_rate": 1.0,
            "max_out_of_range": 0,
        },
        "visualization": {
            "enabled": True,
            "plot_types": list(KNOWN_PLOT_TYPES),
        },
    },
    "result_management": {
        "results_dir": "results",
        "save_raw_samples": True,
    },
    "error_simulation": {
        "enabled": False,
        "seed": None,
        "drop_probability": 0.0,
        "corrupt_probability": 0.0,
        "delay_probability": 0.0,
        "delay_seconds": 0.0,
        "spike_probability": 0.0,
        "spike_factor": 10.0,
    },
}


def deep_merge(base: Dict[str, Any], override: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return a new dict: `override` merged recursively over `base`."""
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def parse_value(text: str) -> Any:
    """'5' -> 5, 'true' -> True, '[1, 2]' -> [1, 2], 'null' -> None, anything else stays a string."""
    if not text.strip():
        return ""
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError:
        return text


def _set_path(target: Dict[str, Any], path: list, value: Any, source: str) -> None:
    node = target
    for i, part in enumerate(path[:-1]):
        child = node.setdefault(part, {})
        if not isinstance(child, dict):
            raise ConfigError(f"{source}: '{'.'.join(path[:i + 1])}' is set both as a value and as a section")
        node = child
    if isinstance(node.get(path[-1]), dict):
        raise ConfigError(f"{source}: '{'.'.join(path)}' is set both as a value and as a section")
    node[path[-1]] = value


def set_overrides(items: Optional[Iterable[str]]) -> Dict[str, Any]:
    """Parse repeated `--set section.key=value` options into a nested dict (later ones win)."""
    result: Dict[str, Any] = {}
    for item in items or []:
        key, sep, text = item.partition("=")
        path = [p.strip() for p in key.split(".")]
        if not sep or not all(path):
            raise ConfigError(f"--set expects section.key=value, got {item!r}")
        _set_path(result, path, parse_value(text), f"--set {item!r}")
    return result


def env_overrides(environ: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """
    Overrides from AMMETER__SECTION__KEY=value environment variables ("__" nests,
    names are case-insensitive). Example: AMMETER__TESTING__REQUEST__HOST=10.0.0.5.
    """
    environ = os.environ if environ is None else environ
    result: Dict[str, Any] = {}
    for name in sorted(environ):
        if not name.upper().startswith(ENV_PREFIX):
            continue
        path = name[len(ENV_PREFIX):].lower().split("__")
        if not all(path):
            raise ConfigError(f"environment variable {name!r}: expected {ENV_PREFIX}SECTION__KEY")
        _set_path(result, path, parse_value(environ[name]), f"environment variable {name}")
        logger.info("config override from environment: %s = %r", ".".join(path), environ[name])
    return result


def load_config(config_path: Optional[Union[str, Path]] = None,
                overrides: Optional[Dict[str, Any]] = None,
                environ: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """
    Load the YAML config (if given) and merge it over the defaults; then apply
    AMMETER__* environment variables, then `overrides` (e.g. from --set);
    validate and return it. Precedence, lowest to highest:
    defaults < YAML file < environment < overrides.
    """
    user_config: Dict[str, Any] = {}
    if config_path is not None:
        path = Path(config_path)
        if not path.is_file():
            raise ConfigError(f"Config file not found: {path}")
        try:
            with open(path, "r", encoding="utf-8") as f:
                user_config = yaml.safe_load(f) or {}
        except yaml.YAMLError as exc:
            raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
        if not isinstance(user_config, dict):
            raise ConfigError(f"Top level of {path} must be a mapping")

    env = env_overrides(environ)
    config = deep_merge(DEFAULT_CONFIG, user_config)
    config = deep_merge(config, env)
    config = deep_merge(config, overrides)
    try:
        validate_config(config)
    except ConfigError as exc:
        if env:
            raise ConfigError(f"{exc} (environment overrides in effect: "
                              f"{', '.join(n for n in sorted(os.environ if environ is None else environ) if n.upper().startswith(ENV_PREFIX))})") from exc
        raise
    return config


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _number(value: Any, key: str, minimum: Optional[float] = None, exclusive: bool = False,
            maximum: Optional[float] = None, allow_none: bool = False) -> None:
    """A finite number, optionally bounded; bool, strings and NaN/inf are rejected."""
    if value is None and allow_none:
        return
    ok = _is_number(value) and value == value and abs(value) != float("inf")
    if ok and minimum is not None:
        ok = value > minimum if exclusive else value >= minimum
    if ok and maximum is not None:
        ok = value <= maximum
    if not ok:
        if minimum is not None and exclusive and maximum is None:
            need = "a positive number" if minimum == 0 else f"a number > {minimum}"
        elif minimum is not None and maximum is not None:
            need = f"a number in [{minimum}, {maximum}]"
        elif minimum is not None:
            need = "a non-negative number" if minimum == 0 else f"a number >= {minimum}"
        else:
            need = "a number"
        raise ConfigError(f"'{key}' must be {need}, got {value!r}")


def _integer(value: Any, key: str, minimum: int, allow_none: bool = False) -> None:
    if value is None and allow_none:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        need = "a positive integer" if minimum == 1 else f"an integer >= {minimum}"
        raise ConfigError(f"'{key}' must be {need}, got {value!r}")


def _boolean(value: Any, key: str) -> None:
    if not isinstance(value, bool):
        raise ConfigError(f"'{key}' must be true or false (unquoted), got {value!r}")


def _text(value: Any, key: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"'{key}' must be a non-empty string, got {value!r}")


def _probability(value: Any, key: str) -> None:
    if not _is_number(value) or not 0.0 <= value <= 1.0:
        raise ConfigError(f"'{key}' must be a probability in [0, 1], got {value!r}")


def _check_keys(actual: Any, allowed: Any, path: str) -> None:
    """Reject non-mapping sections and unknown keys (typos), suggesting the closest valid key."""
    if not isinstance(actual, dict):
        raise ConfigError(f"'{path}' must be a mapping, got {actual!r}")
    for key in actual:
        if key not in allowed:
            hint = difflib.get_close_matches(str(key), [str(a) for a in allowed], n=1)
            where = f"{path}.{key}" if path else str(key)
            raise ConfigError(f"unknown config key '{where}'" +
                              (f" - did you mean '{hint[0]}'?" if hint else
                               f" (valid keys here: {', '.join(map(str, allowed))})"))


def _check_structure(actual: Dict[str, Any], defaults: Dict[str, Any], path: str = "") -> None:
    """Walk the config against DEFAULT_CONFIG; 'ammeters' is free-form and checked separately."""
    _check_keys(actual, defaults, path)
    for key, default in defaults.items():
        if isinstance(default, dict) and key != "ammeters":
            _check_structure(actual[key], default, f"{path}.{key}" if path else key)


def validate_config(config: Dict[str, Any]) -> None:
    _check_structure(config, DEFAULT_CONFIG)

    sampling = config["testing"]["sampling"]
    _integer(sampling["measurements_count"], "testing.sampling.measurements_count", 1, allow_none=True)
    _number(sampling["total_duration_seconds"], "testing.sampling.total_duration_seconds",
            0, exclusive=True, allow_none=True)
    _number(sampling["sampling_frequency_hz"], "testing.sampling.sampling_frequency_hz",
            0, exclusive=True, allow_none=True)
    if all(sampling[k] is not None for k in
           ("measurements_count", "total_duration_seconds", "sampling_frequency_hz")):
        from ammeter_framework.testing.sampler import (  # lazy: avoids a package cycle
            SamplingConfigError,
            SamplingPlan,
        )
        try:
            SamplingPlan.resolve(sampling["measurements_count"], sampling["total_duration_seconds"],
                                 sampling["sampling_frequency_hz"])
        except SamplingConfigError as exc:
            raise ConfigError(f"testing.sampling: {exc}") from exc

    request = config["testing"]["request"]
    _text(request["host"], "testing.request.host")
    _number(request["timeout_seconds"], "testing.request.timeout_seconds", 0, exclusive=True)
    _integer(request["retries"], "testing.request.retries", 0)
    _number(request["retry_delay_seconds"], "testing.request.retry_delay_seconds", 0)

    emulators = config["emulators"]
    _boolean(emulators["autostart"], "emulators.autostart")
    _number(emulators["startup_timeout_seconds"], "emulators.startup_timeout_seconds", 0, exclusive=True)

    _validate_ammeters(config["ammeters"], request["host"])

    an = config["analysis"]
    _number(an["outlier_z_threshold"], "analysis.outlier_z_threshold", 0, exclusive=True)
    _number(an["reference_current_a"], "analysis.reference_current_a", 0, exclusive=True, allow_none=True)
    _validate_acceptance(an["acceptance"], "analysis.acceptance")
    viz = an["visualization"]
    _boolean(viz["enabled"], "analysis.visualization.enabled")
    types = viz["plot_types"]
    if not isinstance(types, (list, tuple)):
        raise ConfigError(f"'analysis.visualization.plot_types' must be a list, got {types!r}")
    for t in types:
        if t not in KNOWN_PLOT_TYPES:
            raise ConfigError(f"unknown plot type {t!r} in 'analysis.visualization.plot_types' "
                              f"(valid: {', '.join(KNOWN_PLOT_TYPES)})")

    rm = config["result_management"]
    _text(rm["results_dir"], "result_management.results_dir")
    _boolean(rm["save_raw_samples"], "result_management.save_raw_samples")

    faults = config["error_simulation"]
    _boolean(faults["enabled"], "error_simulation.enabled")
    _integer(faults["seed"], "error_simulation.seed", -2 ** 63, allow_none=True)
    for key in ("drop_probability", "corrupt_probability", "delay_probability", "spike_probability"):
        _probability(faults[key], f"error_simulation.{key}")
    _number(faults["delay_seconds"], "error_simulation.delay_seconds", 0)
    _number(faults["spike_factor"], "error_simulation.spike_factor", 0, exclusive=True)


def _validate_acceptance(acc: Any, path: str) -> None:
    """Acceptance criteria; a per-ammeter block may set any subset (the rest comes from analysis.acceptance)."""
    _check_keys(acc, ACCEPTANCE_KEYS, path)
    if "min_success_rate" in acc:
        _probability(acc["min_success_rate"], f"{path}.min_success_rate")
    if "max_out_of_range" in acc:
        _integer(acc["max_out_of_range"], f"{path}.max_out_of_range", 0)


def _validate_ammeters(ammeters: Any, default_host: str) -> None:
    if not isinstance(ammeters, dict) or not ammeters:
        raise ConfigError("'ammeters' must define at least one ammeter")
    seen: Dict[tuple, str] = {}
    for name, spec in ammeters.items():
        if not isinstance(spec, dict) or "port" not in spec or "command" not in spec:
            raise ConfigError(f"ammeter '{name}' needs 'port' and 'command'")
        _check_keys(spec, AMMETER_KEYS, f"ammeters.{name}")
        port = spec["port"]
        if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
            raise ConfigError(f"ammeter '{name}': invalid port {port!r}")
        _text(spec["command"], f"ammeters.{name}.command")
        if "acceptance" in spec:
            _validate_acceptance(spec["acceptance"], f"ammeters.{name}.acceptance")
        if "host" in spec:
            _text(spec["host"], f"ammeters.{name}.host")
        if port:   # port 0 = "pick a free port" (used by the tests), so it can repeat
            endpoint = (spec.get("host", default_host), port)
            if endpoint in seen:
                raise ConfigError(f"ammeters '{seen[endpoint]}' and '{name}' use the same port {port}")
            seen[endpoint] = name
        rng = spec.get("expected_range_a")
        if rng is not None:
            if (not isinstance(rng, (list, tuple)) or len(rng) != 2
                    or not all(_is_number(x) for x in rng) or rng[0] >= rng[1]):
                raise ConfigError(f"ammeter '{name}': expected_range_a must be [low, high] "
                                  f"numbers with low < high, got {rng!r}")
