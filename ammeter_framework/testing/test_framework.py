"""
AmmeterTestFramework - the one entry point that ties everything together:

    config -> (emulators) -> AmmeterClient -> Sampler -> analysis
           -> verdict -> ResultStore (+ plots, report.md)

Typical use:

    with AmmeterTestFramework("config/config.yaml") as fw:
        record = fw.run_test("greenlee")              # one ammeter
        summary = fw.run_all()                        # all + comparison
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ammeter_framework.reporting import plots, report
from ammeter_framework.simulation.faults import FaultInjector, FaultProfile
from ammeter_framework.testing import analysis
from ammeter_framework.testing.ammeter_client import AmmeterClient, AmmeterSpec
from ammeter_framework.testing.emulators import EmulatorManager, port_is_listening
from ammeter_framework.testing.results import ResultStore, environment_metadata, new_run_id
from ammeter_framework.testing.sampler import Sampler, SamplingPlan
from ammeter_framework.utils.config import ConfigError, load_config

logger = logging.getLogger(__name__)


class AmmeterTestFramework:
    __test__ = False  # tell pytest this is not a test class

    def __init__(self, config_path: Optional[str] = "config/config.yaml",
                 overrides: Optional[Dict[str, Any]] = None):
        self.config = load_config(config_path, overrides)
        self.config_path = config_path
        req = self.config["testing"]["request"]
        self.host = req["host"]
        self.store = ResultStore(self.config["result_management"]["results_dir"])
        self.emulators = EmulatorManager(self.host, self.config["emulators"]["startup_timeout_seconds"])
        self._ports: Dict[str, int] = {}

    # ---------------------------------------------------------------- helpers
    @property
    def ammeter_types(self) -> List[str]:
        return list(self.config["ammeters"])

    def _spec(self, ammeter_type: str) -> AmmeterSpec:
        if ammeter_type not in self.config["ammeters"]:
            raise ConfigError(f"Unknown ammeter '{ammeter_type}'. Configured: {self.ammeter_types}")
        spec = AmmeterSpec.from_config(ammeter_type, self.config["ammeters"][ammeter_type], self.host)
        if ammeter_type in self._ports:  # emulator started on a different (e.g. ephemeral) port
            spec = AmmeterSpec(spec.name, self._ports[ammeter_type], spec.command, spec.host, spec.expected_range_a)
        return spec

    def _ensure_emulator(self, ammeter_type: str) -> None:
        if not self.config["emulators"]["autostart"] or ammeter_type in self._ports:
            return
        port = self.config["ammeters"][ammeter_type]["port"]
        if port and port_is_listening(self.host, port):
            logger.warning("%s: something is already listening on port %s - using it "
                           "(error simulation does not apply to external emulators)", ammeter_type, port)
            self._ports[ammeter_type] = port
            return
        injector = None
        faults = self.config["error_simulation"]
        if faults["enabled"]:
            profile = FaultProfile.from_config(faults)
            if profile.seed is not None:  # different but reproducible stream per ammeter
                profile.seed = profile.seed + self.ammeter_types.index(ammeter_type)
            injector = FaultInjector(profile)
        self._ports[ammeter_type] = self.emulators.start(ammeter_type, port, injector)

    def client(self, ammeter_type: str) -> AmmeterClient:
        """A client for one configured ammeter, starting its emulator first if autostart is on."""
        self._spec(ammeter_type)  # fail fast with a clear ConfigError on an unknown name
        self._ensure_emulator(ammeter_type)
        req = self.config["testing"]["request"]
        return AmmeterClient(self._spec(ammeter_type), req["timeout_seconds"], req["retries"],
                             req["retry_delay_seconds"])

    def sampling_plan(self, **overrides) -> SamplingPlan:
        """
        Build the plan from the config. Overrides (e.g. from the CLI) are laid
        over it; if two or more are given they fully define the plan and the
        config values are ignored, so the two sources can never conflict.
        """
        given = {k: v for k, v in overrides.items() if v is not None}
        s = given if len(given) >= 2 else {**self.config["testing"]["sampling"], **given}
        if len(given) == 1:
            # one override: keep it and derive the rest from one other config value
            key = next(iter(given))
            for other in ("sampling_frequency_hz", "measurements_count", "total_duration_seconds"):
                if other != key and self.config["testing"]["sampling"].get(other) is not None:
                    s = {**given, other: self.config["testing"]["sampling"][other]}
                    break
        return SamplingPlan.resolve(s.get("measurements_count"), s.get("total_duration_seconds"),
                                    s.get("sampling_frequency_hz"))

    # ------------------------------------------------------------------- runs
    def run_test(self, ammeter_type: str, measurements_count: Optional[int] = None,
                 total_duration_seconds: Optional[float] = None,
                 sampling_frequency_hz: Optional[float] = None,
                 tags: Optional[List[str]] = None, save: bool = True) -> Dict[str, Any]:
        """Sample one ammeter, analyse, judge and (optionally) archive. Returns the run record."""
        plan = self.sampling_plan(measurements_count=measurements_count,
                                  total_duration_seconds=total_duration_seconds,
                                  sampling_frequency_hz=sampling_frequency_hz)

        client = self.client(ammeter_type)
        spec = client.spec
        req = self.config["testing"]["request"]

        run_id = new_run_id(ammeter_type)
        logger.info("[%s] sampling %d x @ %.3g Hz (%.3g s)", run_id, plan.count, plan.frequency_hz, plan.duration_s)
        started = datetime.now(timezone.utc).isoformat()
        sampled = Sampler(client.measure).run(plan)
        finished = datetime.now(timezone.utc).isoformat()

        an_cfg = self.config["analysis"]
        result_analysis = analysis.analyze(sampled, an_cfg["outlier_z_threshold"], spec.expected_range_a,
                                           an_cfg.get("reference_current_a"))
        acceptance = self.acceptance_for(ammeter_type)
        verdict = self._verdict(result_analysis, ammeter_type)

        record: Dict[str, Any] = {
            "run_id": run_id,
            "ammeter": ammeter_type,
            "started_at": started,
            "finished_at": finished,
            "verdict": verdict,
            "tags": tags or [],
            "metadata": {
                "host": spec.host, "port": spec.port, "command": spec.command.decode(),
                "expected_range_a": spec.expected_range_a,
                "acceptance": acceptance,
                "sampling_plan": {"count": plan.count, "frequency_hz": plan.frequency_hz,
                                  "duration_s": plan.duration_s},
                "request": req,
                "error_simulation": self._fault_info(ammeter_type),
                "config_file": str(self.config_path) if self.config_path else None,
                "environment": environment_metadata(),
            },
            "analysis": result_analysis,
            "samples": [s.to_dict() for s in sampled.samples]
            if self.config["result_management"]["save_raw_samples"] else [],
        }
        logger.info("[%s] %s - mean %.5g A, std %.3g A, %d/%d ok", run_id, verdict["status"],
                    result_analysis["measurement"].get("mean") or float("nan"),
                    result_analysis["measurement"].get("std_dev") or float("nan"),
                    result_analysis["reliability"]["succeeded"], plan.count)
        if save:
            self._archive_run(record)
        return record

    def run_all(self, ammeter_types: Optional[List[str]] = None,
                tags: Optional[List[str]] = None, **sampling) -> Dict[str, Any]:
        """Run every (or the given) ammeter with the same plan and compare them."""
        types = ammeter_types or self.ammeter_types
        records = {t: self.run_test(t, tags=tags, **sampling) for t in types}
        comparison = analysis.compare({t: ([s["value_a"] for s in r["samples"] if s["value_a"] is not None]
                                           if r["samples"] else [], r["analysis"])
                                       for t, r in records.items()})
        summary = {
            "comparison_id": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:8],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "run_ids": {t: r["run_id"] for t, r in records.items()},
            "verdicts": {t: r["verdict"]["status"] for t, r in records.items()},
            "comparison": comparison,
            "note": ("Without a reference current (analysis.reference_current_a) accuracy cannot be "
                     "measured; ranking uses precision (CV), availability and range validity."),
        }
        directory = self.store.save_comparison(summary)
        if self._viz_enabled("comparison"):
            plots.plot_comparison({t: [s["value_a"] for s in r["samples"] if s["value_a"] is not None]
                                   for t, r in records.items()}, directory)
        if self._viz_enabled("dashboard"):
            plots.plot_dashboard(records, comparison, directory)
        md = ["# Ammeter test session", ""] + [report.run_summary(r) + "\n" for r in records.values()]
        md.append(report.comparison_summary(summary))
        (directory / "report.md").write_text("\n".join(md), encoding="utf-8")
        summary["records"] = records
        summary["directory"] = str(directory)
        return summary

    # ------------------------------------------------------------- internals
    def acceptance_for(self, ammeter_type: Optional[str] = None) -> Dict[str, Any]:
        """analysis.acceptance, overridden key by key by ammeters.<name>.acceptance."""
        acc = dict(self.config["analysis"]["acceptance"])
        if ammeter_type is not None:
            acc.update(self.config["ammeters"].get(ammeter_type, {}).get("acceptance") or {})
        return acc

    def _verdict(self, a: Dict[str, dict], ammeter_type: Optional[str] = None) -> Dict[str, Any]:
        acc = self.acceptance_for(ammeter_type)
        failures = []
        if a["reliability"]["success_rate"] < acc["min_success_rate"]:
            failures.append(f"success rate {a['reliability']['success_rate']:.1%} "
                            f"< {acc['min_success_rate']:.0%}")
        oor = a["measurement"].get("out_of_range_count", 0)
        if oor > acc["max_out_of_range"]:
            failures.append(f"{oor} reading(s) outside the expected range")
        if not a["measurement"].get("count"):
            failures.append("no valid measurements")
        return {"status": "FAIL" if failures else "PASS", "reasons": failures}

    def _fault_info(self, ammeter_type: str) -> Optional[Dict[str, Any]]:
        inj = self.emulators.injectors.get(ammeter_type)
        if not inj:
            return None
        return {"profile": vars(inj.profile), "injected_so_far": dict(inj.injected)}

    def _viz_enabled(self, kind: str) -> bool:
        viz = self.config["analysis"]["visualization"]
        return bool(viz.get("enabled")) and kind in (viz.get("plot_types") or [])

    def _archive_run(self, record: Dict[str, Any]) -> None:
        directory = self.store.save_run(record)
        viz = self.config["analysis"]["visualization"]
        if viz.get("enabled") and record["samples"]:
            plots.plot_run(record, directory, viz.get("plot_types") or [],
                           self.config["analysis"].get("outlier_z_threshold", 3.0))
        (directory / "report.md").write_text(report.run_summary(record), encoding="utf-8")
        record["directory"] = str(directory)

    def close(self) -> None:
        self.emulators.stop_all()
        self._ports.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
