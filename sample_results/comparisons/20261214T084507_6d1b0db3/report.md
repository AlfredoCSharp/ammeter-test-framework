# Ammeter test session

### greenlee  (run 20261214T084450_greenlee_b834affe)

- Samples: 100/100 succeeded (success rate 100.0%)
- Sampling: planned 20 Hz over 5 s, achieved 19.998 Hz, elapsed 4.9514 s, interval jitter 0.00023521 s

| mean [A] | median [A] | std dev [A] | min [A]  | max [A] | CV     | 95% CI             | outliers | out of range |
|----------|------------|-------------|----------|---------|--------|--------------------|----------|--------------|
| 0.37056  | 0.11795    | 0.83836     | 0.013143 | 5.7023  | 2.2624 | 0.20456 .. 0.53656 | 3        | 0            |

- Drift: no significant drift (permutation test p = 0.562); half-to-half median shift +12.5%, Theil-Sen slope -0.00010338 A/sample (-8.7% of median over the run)

### entes  (run 20261214T084456_entes_4478a206)

- Samples: 100/100 succeeded (success rate 100.0%)
- Sampling: planned 20 Hz over 5 s, achieved 19.999 Hz, elapsed 4.9521 s, interval jitter 0.00022413 s

| mean [A] | median [A] | std dev [A] | min [A] | max [A] | CV      | 95% CI           | outliers | out of range |
|----------|------------|-------------|---------|---------|---------|------------------|----------|--------------|
| 68.149   | 57.033     | 41.689      | 11.277  | 164.24  | 0.61173 | 59.895 .. 76.404 | 0        | 0            |

- Drift: no significant drift (permutation test p = 0.985); half-to-half median shift +0.1%, Theil-Sen slope -0.1485 A/sample (-25.8% of median over the run)

### circutor  (run 20261214T084502_circutor_e9f6e44f)

- Samples: 100/100 succeeded (success rate 100.0%)
- Sampling: planned 20 Hz over 5 s, achieved 19.999 Hz, elapsed 4.9629 s, interval jitter 0.00019744 s

| mean [A] | median [A] | std dev [A] | min [A]   | max [A]  | CV      | 95% CI               | outliers | out of range |
|----------|------------|-------------|-----------|----------|---------|----------------------|----------|--------------|
| 0.028633 | 0.028013   | 0.013701    | 0.0048546 | 0.056772 | 0.47851 | 0.025921 .. 0.031346 | 0        | 0            |

- Drift: no significant drift (permutation test p = 0.660); half-to-half median shift -8.2%, Theil-Sen slope -5.6e-05 A/sample (-19.8% of median over the run)

## Cross-ammeter comparison

| ammeter  | mean_a   | std_dev_a | cv      | success_rate | jitter_s   | score |
|----------|----------|-----------|---------|--------------|------------|-------|
| greenlee | 0.37056  | 0.83836   | 2.2624  | 1            | 0.00023521 | 65.33 |
| entes    | 68.149   | 41.689    | 0.61173 | 1            | 0.00022413 | 81.02 |
| circutor | 0.028633 | 0.013701  | 0.47851 | 1            | 0.00019744 | 83.82 |

- Most reliable (score): **circutor**  - ranking: circutor, entes, greenlee
- Most precise (lowest CV): **circutor**

| pair                 | mean_ratio | welch_t | cohens_d | means_agree_95 |
|----------------------|------------|---------|----------|----------------|
| greenlee vs entes    | 0.0054375  | -16.255 | -2.2988  | no             |
| greenlee vs circutor | 12.942     | 4.0779  | 0.57671  | no             |
| entes vs circutor    | 2380.1     | 16.34   | 2.3108   | no             |