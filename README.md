# foundry-gateway-scaling

A load test for one model in Microsoft Foundry under many concurrent requests: what does a client queue,
an Azure API Management gateway, a second quota pool and routing by request size actually change?

All content is synthetic. The requests reuse the instructions and tools of the refund agent from
[foundry-gpt62-agent-eval](https://github.com/Frezz146/foundry-gpt62-agent-eval).

This is the code to the post "More Backends, Same Quota" on [blog.frezz-tech.de](https://blog.frezz-tech.de).
Its code snippets are explained in [docs/post-snippets.md](docs/post-snippets.md).

## Scenarios

| Run | Setup | Client | Load |
|---|---|---|---|
| S1 | one deployment, 150k TPM | one attempt | 1.5 x limit |
| S2 | one deployment, 150k TPM | queue and `retry-after-ms` | 1.5 x limit |
| S3 | pool of two 75k deployments, same quota pool | one attempt | 1.5 x limit |
| S4 | pool of Global Standard and Data Zone Standard, 150k each | one attempt | 1.5 x limit |
| S5a | as S4 | one attempt | 3 x limit |
| S5b | routing by request size instead of round robin | one attempt | 3 x limit |

All six run at the same time against their own deployments, twice for ten minutes each. The first two
minutes of a run are not counted.

## Run

You need:

- an Azure subscription, the Azure CLI (signed in), `uv` and macOS (`caffeinate`)
- free quota for GPT-6 Luna in Sweden Central: 900,000 TPM Global Standard and 450,000 TPM Data Zone Standard

The script creates resources that cost money: less than 5 USD for one pass at list prices, mostly tokens
(estimate).

```bash
SUBSCRIPTION="<your subscription name>" scripts/run_all.sh
```

```bash
scripts/teardown.sh contoso-sc-rg-gwscale-dev
```

The repository already holds the results of one measurement. Move `results/` away before you measure again.
An interrupted run can simply be started again.

The resource names are examples with a `contoso` prefix. Change them in `scripts/`, `infra/main.bicep` and
`loadgen/backends.py` if your naming differs.

## Tests

```bash
docker build -f Dockerfile.test -t foundry-gateway-scaling-test . && docker run --rm foundry-gateway-scaling-test
```

## Results

`results/summary.md` holds the tables and the verdicts on the hypotheses stated before the run.
`results/findings.md` adds what the raw data shows beyond those tables.
`results/raw/` holds one row per request, without URLs, keys or resource names.
