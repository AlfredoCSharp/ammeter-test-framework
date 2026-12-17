"""
Command-line entry point.

    python run_tests.py run                          # all ammeters + comparison
    python run_tests.py run -a greenlee -n 100 -f 20 # one ammeter, 100 samples @ 20 Hz
    python run_tests.py run -d 5 -f 10               # 5 s at 10 Hz (= 50 samples)
    python run_tests.py --config config/error_simulation.yaml run
    python run_tests.py run --set testing.request.timeout_seconds=0.5 --set analysis.acceptance.min_success_rate=0.9
    AMMETER__TESTING__REQUEST__HOST=10.0.0.5 python run_tests.py run   # environment override
    python run_tests.py list [-a entes]              # archived runs, newest first
    python run_tests.py show <run_id>                # one run's report
    python run_tests.py compare <run_id> <run_id>... # historical runs side by side
"""
import argparse
import logging
import sys

from ammeter_framework.reporting import report
from ammeter_framework.testing.ammeter_client import MeasurementError
from ammeter_framework.testing.emulators import EmulatorStartupError
from ammeter_framework.testing.results import ResultStore
from ammeter_framework.testing.sampler import SamplingConfigError
from ammeter_framework.testing.test_framework import AmmeterTestFramework
from ammeter_framework.utils.config import ConfigError, deep_merge, load_config, set_overrides


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Ammeter test framework")
    p.add_argument("--config", default="config/config.yaml", help="YAML config file")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-s", "--set", dest="overrides", action="append", metavar="KEY=VALUE", default=[],
                        help="override any config value, e.g. --set testing.request.timeout_seconds=0.5 "
                             "(repeatable; beats the file and AMMETER__* environment variables)")
    sub = p.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="run tests", parents=[common])
    run.add_argument("-a", "--ammeter", action="append",
                     help="ammeter to test (repeatable); default: all configured")
    run.add_argument("-n", "--count", type=int, help="number of measurements")
    run.add_argument("-d", "--duration", type=float, help="total duration [s]")
    run.add_argument("-f", "--frequency", type=float, help="sampling frequency [Hz]")
    run.add_argument("-t", "--tag", action="append", default=[], help="tag the run(s)")
    run.add_argument("--no-plots", action="store_true")

    ls = sub.add_parser("list", help="list archived runs", parents=[common])
    ls.add_argument("-a", "--ammeter")
    ls.add_argument("--tag")
    ls.add_argument("--limit", type=int, default=20)

    show = sub.add_parser("show", help="show one archived run", parents=[common])
    show.add_argument("run_id")

    cmp_ = sub.add_parser("compare", help="compare archived runs", parents=[common])
    cmp_.add_argument("run_ids", nargs="+")
    return p


def cmd_run(args) -> int:
    overrides = set_overrides(args.overrides)
    if args.no_plots:
        overrides = deep_merge(overrides, {"analysis": {"visualization": {"enabled": False}}})
    sampling = dict(measurements_count=args.count, total_duration_seconds=args.duration,
                    sampling_frequency_hz=args.frequency)
    with AmmeterTestFramework(args.config, overrides) as fw:
        types = args.ammeter or fw.ammeter_types
        if len(types) == 1:
            record = fw.run_test(types[0], tags=args.tag, **sampling)
            print("\n" + report.run_summary(record))
            print(f"\nVerdict: {record['verdict']['status']} {record['verdict']['reasons'] or ''}")
            print(f"Saved to: {record['directory']}")
            return 0 if record["verdict"]["status"] == "PASS" else 1
        summary = fw.run_all(types, tags=args.tag, **sampling)
        for record in summary["records"].values():
            print("\n" + report.run_summary(record))
        print("\n" + report.comparison_summary(summary))
        print(f"\nVerdicts: {summary['verdicts']}")
        print(f"Session report: {summary['directory']}/report.md")
        return 0 if all(v == "PASS" for v in summary["verdicts"].values()) else 1


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    if not args.verbose:  # the emulators log every request at DEBUG/INFO; keep output readable
        logging.getLogger("Ammeters").setLevel(logging.WARNING)
    try:
        if args.cmd == "run":
            return cmd_run(args)
        store = ResultStore(load_config(args.config, set_overrides(args.overrides))["result_management"]["results_dir"])
        if args.cmd == "list":
            print(report.table(store.list_runs(args.ammeter, args.tag, args.limit)))
        elif args.cmd == "show":
            print(report.run_summary(store.load_run(args.run_id)))
        elif args.cmd == "compare":
            print(report.table(store.compare_runs(args.run_ids)))
        return 0
    except (ConfigError, SamplingConfigError, EmulatorStartupError, MeasurementError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
