# Findings

Read from the raw data on top of the tables in [summary.md](summary.md). Both repetitions agree.

## The limit

- S1 delivered 151,500 tokens per minute on a 150,000 limit while 30 % of the requests got a 429.
- Every 429 still had request budget left and no token budget. A sample: 144 of 150 requests remaining,
  tokens at -28,947, `retry-after-ms` around 11,600 ([sample-429.json](sample-429.json)).
- Large requests were not rejected more often than small ones. S1: small 71 %, normal 70 %, large 67 %.
  The negative token balance suggests that a request is admitted while budget is left, whatever its size.
  This is an inference, not documented behaviour.
- In the first two minutes S1 and S2 served more than their limit, up to about 230,000 tokens in a minute.
  Those minutes are not counted.

## The client queue (S2)

- Same throughput as S1. p95 rose from 2 s to 116 s.
- The higher success rate (88 to 93 % against 70 %) is mostly a matter of when the load stops: the queue
  is full only after several minutes and 54 to 59 successful requests were answered after the load had ended.
  For requests arriving in the last minute S2 succeeded as often as S1 (26 and 28 of 40 against 27 and 25).
- A queue helps with a peak that passes. It adds no capacity under a sustained overload.
- With `retry-after-ms` and 8 workers the service rejected about 4.5 calls for every successful one.

## The gateway

- S3: splitting 150k into two 75k deployments from the same quota pool changed almost nothing (+4 %).
- S4: a second pool (Data Zone Standard) took the whole offered load, 221,000 tokens per minute without a
  single 429. The ratio of 1.46 is limited by the load offered, not by the 300,000 capacity.
- APIM round robin split the requests exactly in half in S3, S4 and S5a.

## Routing by size (S5a against S5b)

- At three times the load, round robin used both pools fully (304,000 tokens per minute) and failed about a
  third of all requests of every size.
- Routing large requests to the second account kept small and normal requests at 100 %.
- The price: large requests succeeded 42 % of the time instead of about 66 %, and total throughput fell by
  17 % to 251,500 because the first account was only two thirds used.

## Limits of this test

- One model, one region, one laptop as load generator, ten minutes per run.
- The load is synthetic. It shows the mechanics, not the numbers of a particular product.
- Provisioned throughput, spillover and gateway retries were not tested.
