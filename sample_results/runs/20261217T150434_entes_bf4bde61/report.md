### entes  (run 20261217T150434_entes_bf4bde61)

- Samples: 55/60 succeeded (success rate 91.7%), errors: {'InvalidResponseError': 4, 'AmmeterTimeoutError': 1}
- Sampling: planned 20 Hz over 3 s, achieved 19.998 Hz, elapsed 2.9516 s, interval jitter 0.044041 s

| mean [A] | median [A] | std dev [A] | min [A] | max [A] | CV     | 95% CI           | outliers | out of range |
|----------|------------|-------------|---------|---------|--------|------------------|----------|--------------|
| 102.67   | 70.736     | 147.08      | 10.117  | 990.91  | 1.4326 | 63.002 .. 142.33 | 2        | 2            |

- Drift: no significant drift (permutation test p = 0.383); half-to-half median shift -13.5%, Theil-Sen slope -0.25083 A/sample (-19.1% of median over the run)