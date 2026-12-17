### greenlee  (run 20261217T150430_greenlee_7d8d6e4b)

- Samples: 49/60 succeeded (success rate 81.7%), errors: {'InvalidResponseError': 6, 'AmmeterTimeoutError': 5}
- Sampling: planned 20 Hz over 3 s, achieved 18.397 Hz, elapsed 3.2221 s, interval jitter 0.088367 s

| mean [A] | median [A] | std dev [A] | min [A]  | max [A] | CV     | 95% CI            | outliers | out of range |
|----------|------------|-------------|----------|---------|--------|-------------------|----------|--------------|
| 2.867    | 0.15909    | 17.55       | 0.016478 | 123.09  | 6.1217 | -2.1475 .. 7.8814 | 1        | 1            |

- Drift: no significant drift (permutation test p = 0.106); half-to-half median shift +43.7%, Theil-Sen slope 0.001871 A/sample (+56.5% of median over the run)