"""
Minimal example of the framework's Python API (run from the repository root:
`python -m examples.run_tests`). For everyday use prefer the CLI: run_tests.py.

Fix vs. the original: run_test() was called without the ammeter type, the
results were never printed, and the framework class was an empty stub.
"""
from ammeter_framework.testing.test_framework import AmmeterTestFramework


def main():
    with AmmeterTestFramework("config/config.yaml") as framework:
        results = {}
        for ammeter_type in ["greenlee", "entes", "circutor"]:
            print(f"Testing {ammeter_type} ammeter...")
            results[ammeter_type] = framework.run_test(ammeter_type, measurements_count=10,
                                                       sampling_frequency_hz=20)

        for ammeter_type, result in results.items():
            m = result["analysis"]["measurement"]
            print(f"\nResults for {ammeter_type}: {result['verdict']['status']}")
            print(f"  mean={m['mean']:.5g} A  median={m['median']:.5g} A  std={m['std_dev']:.3g} A  "
                  f"min={m['min']:.5g} A  max={m['max']:.5g} A")


if __name__ == "__main__":
    main()
