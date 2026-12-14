# Code snippets of the post

Companion to the post "More Backends, Same Quota: What an AI Gateway Changes When a Model in Microsoft
Foundry Hits Its Limit" on [blog.frezz-tech.de](https://blog.frezz-tech.de).

The snippets are shortened for reading and do not run on their own. Each section names the file with the
full code.

## 1. Which limit was hit: response headers

Full sample: [results/sample-429.json](../results/sample-429.json)

```http
retry-after-ms: 11578
x-ratelimit-limit-requests: 150
x-ratelimit-remaining-requests: 144
x-ratelimit-limit-tokens: 150000
x-ratelimit-remaining-tokens: -28947
```

144 of 150 requests were still free while the token balance was negative: the token limit rejected the call.

## 2. Requests and tokens per deployment: Azure CLI

```bash
az monitor metrics list --resource <foundry-resource-id> \
  --metric AzureOpenAIRequests \
  --filter "ModelDeploymentName eq '*' and StatusCode eq '*'" \
  --offset 24h --interval PT1H --aggregation Total --top 100

az monitor metrics list --resource <foundry-resource-id> \
  --metric InputTokens \
  --filter "ModelDeploymentName eq '*'" \
  --offset 24h --interval PT1H --aggregation Total --top 100
```

Replace `<foundry-resource-id>` with the resource ID of your Foundry resource. Without `--offset` the command
covers only the last hour and without `--top` it returns at most ten series.
[loadgen/backends.py](../loadgen/backends.py) reads the same two metrics for each run window.

## 3. Queue and retry: Python

Full code: [loadgen/client.py](../loadgen/client.py), functions `run_request` and `wait_seconds`

```python
deadline = arrived + 120  # queueing time counts too
attempt = 0
while time.monotonic() < deadline:
    attempt += 1
    response = send(body)
    if response.status != 429:
        break
    header = response.headers.get("retry-after-ms")
    delay = float(header) / 1000 if header else min(2**attempt, 30)
    if time.monotonic() + delay >= deadline:
        break
    time.sleep(delay)
```

How the repo differs:

- A clock is passed in, so the tests can control time
- The 120 seconds count from the planned arrival of the request
- Eight requests are worked on at the same time (`QUEUE_WORKERS` in [loadgen/run.py](../loadgen/run.py))

## 4. A backend pool with two members: Bicep

Full code: [infra/main.bicep](../infra/main.bicep)

```bicep
resource pool 'Microsoft.ApiManagement/service/backends@2024-05-01' = {
  parent: apim
  name: 'pool-luna'
  properties: {
    type: 'Pool'
    pool: {
      services: [
        { id: backendOne.id, priority: 1, weight: 1 }
        { id: backendTwo.id, priority: 1, weight: 1 }
      ]
    }
  }
}
```

In the repo the members are called `acc-x` and `acc-y` and the pools `pool-s3`, `pool-s4` and `pool-s5a`.
Each member is a backend whose URL ends in `/openai/v1`. Both Foundry resources need a deployment with the
same name, because the `model` field of the request selects the deployment.

## 5. Use the pool without keys: API Management policy

Full code: [infra/policies/s4.xml](../infra/policies/s4.xml)

```xml
<inbound>
  <base />
  <set-backend-service backend-id="pool-luna" />
  <authentication-managed-identity resource="https://cognitiveservices.azure.com" />
</inbound>
```

The managed identity of the gateway needs the role Cognitive Services OpenAI User on both Foundry resources
(`roles` in [infra/main.bicep](../infra/main.bicep)). Key authentication is switched off there
(`disableLocalAuth`).

## 6. Route by request size: API Management policy

Full code: [infra/policies/size.xml](../infra/policies/size.xml)

```xml
<choose>
  <when condition="@(context.Request.Body.As<string>(preserveContent: true).Length > 60000)">
    <set-backend-service backend-id="datazone" />
  </when>
  <otherwise>
    <set-backend-service backend-id="global" />
  </otherwise>
</choose>
```

In the repo the backends are `acc-y` (Data Zone Standard) and `acc-x` (Global Standard) and the
authentication line follows the `choose` block. 60,000 characters are about 24,000 tokens at the 2.5
characters per token measured here, which lies between the normal requests (5,000 tokens) and the large
ones (30,000 tokens). Your ratio will differ.
