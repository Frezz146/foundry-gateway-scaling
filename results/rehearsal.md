# Rehearsal

> A short trial before the measurement. Its goodput was still counted by planned time instead of completion
> time. That overstates the queue run (S2), so the V2 verdict below is wrong. The valid numbers are in
> [summary.md](summary.md).

S1 alone: goodput 153,609 TPM, 429 25.8%
S1 parallel: goodput 156,789 TPM
Problems: none

# Results

## Repetition 0

| Run | Requests | Success | 429 | Expired | Errors | Goodput TPM | p50 s | p95 s | Send lag p95 s | Valid | Cached tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| S1 | 120 | 68.3% | 31.7% | 0.0% | 0.0% | 156,789 | 1.4 | 1.9 | 0.10 | yes | 0 |
| S2 | 120 | 98.3% | 1.7% | 0.0% | 0.0% | 218,337 | 41.4 | 79.2 | 0.10 | yes | 0 |
| S3 | 120 | 70.0% | 30.0% | 0.0% | 0.0% | 164,463 | 1.4 | 2.6 | 0.10 | yes | 0 |
| S4 | 120 | 100.0% | 0.0% | 0.0% | 0.0% | 221,665 | 1.3 | 1.9 | 0.10 | yes | 0 |
| S5a | 144 | 70.1% | 29.9% | 0.0% | 0.0% | 318,888 | 1.3 | 2.0 | 0.10 | yes | 0 |
| S5b | 144 | 85.4% | 14.6% | 0.0% | 0.0% | 251,396 | 1.4 | 1.9 | 0.10 | yes | 0 |

| Run | small success | normal success | large success |
|---|---:|---:|---:|
| S1 | 42/60 | 31/48 | 9/12 |
| S2 | 60/60 | 46/48 | 12/12 |
| S3 | 45/60 | 29/48 | 10/12 |
| S4 | 60/60 | 48/48 | 12/12 |
| S5a | 44/60 | 32/48 | 25/36 |
| S5b | 60/60 | 48/48 | 15/36 |

| Hypothesis | Holds | Evidence |
|---|---|---|
| V1 | yes | S1 goodput 156,789 TPM, share of 429 with requests left: 100% |
| V2 | no | goodput S2/S1 1.39, p95 1.8896199245814955 s to 79.17881283028146 s |
| V3 | yes | goodput S3/S1 1.05 |
| V4 | yes | goodput S4/S1 1.41, success 100.0% |
| V5 | yes | small and normal success 70.4% to 100.0%, goodput 318,888 to 251,396 TPM |
