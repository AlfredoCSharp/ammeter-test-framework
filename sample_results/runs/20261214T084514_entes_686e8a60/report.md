### entes  (run 20261214T084514_entes_686e8a60)

- Samples: 55/60 succeeded (success rate 91.7%), errors: {'InvalidResponseError': 4, 'AmmeterTimeoutError': 1}
- Sampling: planned 20 Hz over 3 s, achieved 19.997 Hz, elapsed 2.9637 s, interval jitter 0.043077 s

| mean [A] | median [A] | std dev [A] | min [A] | max [A] | CV     | 95% CI           | outliers | out of range |
|----------|------------|-------------|---------|---------|--------|------------------|----------|--------------|
| 150.16   | 74.795     | 398.27      | 7.0987  | 2373.4  | 2.6523 | 42.754 .. 257.57 | 2        | 2            |

- Drift: no significant drift (permutation test p = 0.946); half-to-half median shift -2.4%, Theil-Sen slope -0.10745 A/sample (-7.8% of median over the run)