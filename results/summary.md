# Results

Success, 429 and latency refer to requests scheduled inside the measured window. Goodput counts the
tokens of requests that finished inside it. 'Late' are successful requests answered after the load
had stopped.

## Repetition 1

| Run | Requests | Success | 429 | Expired | Errors | Goodput TPM | p50 s | p95 s | Late | Send lag p95 s | Valid | Cached tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| S1 | 320 | 69.7% | 30.3% | 0.0% | 0.0% | 151,503 | 1.3 | 2.0 | 2 | 0.10 | yes | 0 |
| S2 | 320 | 88.1% | 11.9% | 0.0% | 0.0% | 151,709 | 88.2 | 116.9 | 59 | 0.10 | yes | 0 |
| S3 | 320 | 69.4% | 30.6% | 0.0% | 0.0% | 158,316 | 1.4 | 2.1 | 1 | 0.10 | yes | 0 |
| S4 | 320 | 100.0% | 0.0% | 0.0% | 0.0% | 221,125 | 1.3 | 2.0 | 2 | 0.10 | yes | 0 |
| S5a | 384 | 68.2% | 31.8% | 0.0% | 0.0% | 304,395 | 1.3 | 2.1 | 2 | 0.10 | yes | 0 |
| S5b | 384 | 85.4% | 14.6% | 0.0% | 0.0% | 251,661 | 1.3 | 1.9 | 2 | 0.10 | yes | 0 |

| Run | small success | normal success | large success |
|---|---:|---:|---:|
| S1 | 114/160 | 87/128 | 22/32 |
| S2 | 146/160 | 109/128 | 27/32 |
| S3 | 113/160 | 85/128 | 24/32 |
| S4 | 160/160 | 128/128 | 32/32 |
| S5a | 107/160 | 93/128 | 62/96 |
| S5b | 160/160 | 128/128 | 40/96 |

| Hypothesis | Holds | Evidence |
|---|---|---|
| V1 | yes | S1 goodput 151,503 TPM, share of 429 with requests left: 100% |
| V2 | yes | goodput S2/S1 1.00, p95 2.0 s to 116.9 s |
| V3 | yes | goodput S3/S1 1.04 |
| V4 | yes | goodput S4/S1 1.46, success 100.0% |
| V5 | yes | small and normal success 69.4% to 100.0%, goodput 304,395 to 251,661 TPM |

## Repetition 2

| Run | Requests | Success | 429 | Expired | Errors | Goodput TPM | p50 s | p95 s | Late | Send lag p95 s | Valid | Cached tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| S1 | 320 | 71.2% | 28.7% | 0.0% | 0.0% | 151,514 | 1.2 | 1.8 | 2 | 0.01 | yes | 0 |
| S2 | 320 | 92.8% | 7.2% | 0.0% | 0.0% | 152,594 | 75.8 | 115.6 | 54 | 0.01 | yes | 0 |
| S3 | 320 | 73.4% | 26.6% | 0.0% | 0.0% | 158,005 | 1.2 | 2.0 | 0 | 0.01 | yes | 0 |
| S4 | 320 | 100.0% | 0.0% | 0.0% | 0.0% | 220,876 | 1.1 | 1.7 | 2 | 0.01 | yes | 0 |
| S5a | 384 | 64.8% | 35.2% | 0.0% | 0.0% | 303,338 | 1.2 | 1.8 | 2 | 0.01 | yes | 0 |
| S5b | 384 | 85.4% | 14.6% | 0.0% | 0.0% | 251,166 | 1.3 | 1.9 | 1 | 0.01 | yes | 0 |

| Run | small success | normal success | large success |
|---|---:|---:|---:|
| S1 | 114/160 | 93/128 | 21/32 |
| S2 | 155/160 | 117/128 | 25/32 |
| S3 | 124/160 | 88/128 | 23/32 |
| S4 | 160/160 | 128/128 | 32/32 |
| S5a | 105/160 | 80/128 | 64/96 |
| S5b | 160/160 | 128/128 | 40/96 |

| Hypothesis | Holds | Evidence |
|---|---|---|
| V1 | yes | S1 goodput 151,514 TPM, share of 429 with requests left: 100% |
| V2 | yes | goodput S2/S1 1.01, p95 1.8 s to 115.6 s |
| V3 | yes | goodput S3/S1 1.04 |
| V4 | yes | goodput S4/S1 1.46, success 100.0% |
| V5 | yes | small and normal success 64.2% to 100.0%, goodput 303,338 to 251,166 TPM |

## Requests per backend (Azure Monitor)

- load-s3: x 400, y 400
- load-s4: x 400, y 400
- load-s5a: x 480, y 480
