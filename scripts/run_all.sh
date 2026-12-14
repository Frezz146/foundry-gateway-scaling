#!/usr/bin/env bash
# Deploy, check the gates, measure and report. Safe to start again: finished work is skipped.
set -euo pipefail
cd "$(dirname "$0")/.."

RG=contoso-sc-rg-gwscale-dev
LOCATION=swedencentral
export PYTHONUNBUFFERED=1
# Finished runs are skipped, so old results would mean new resources and no new measurement.
if [[ -f results/env.md ]]; then
  echo "results/ holds a finished measurement. Move it away to measure again: mv results results-old" >&2
  exit 1
fi
: "${SUBSCRIPTION:?set SUBSCRIPTION to the name of your Azure subscription}"
mkdir -p results/raw

journal() { printf -- '- %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a results/journal.md; }

[[ "$(az account show --query name -o tsv)" == "$SUBSCRIPTION" ]] || { echo "Wrong subscription" >&2; exit 1; }

journal "G0: tests"
uv run pytest -q

if [[ "$(az group exists -n $RG)" == "false" ]]; then
  journal "G0: quota"
  az cognitiveservices usage list -l $LOCATION -o json | python3 -c '
import json, sys
usage = {u["name"]["value"].lower(): u["limit"] - u["currentValue"] for u in json.load(sys.stdin)}
for sku, needed in (("globalstandard", 900), ("datazonestandard", 450)):
    free = usage.get(f"openai.{sku}.gpt-6-luna", usage.get(f"aiservices.{sku}.gpt-6-luna", 0))
    print(f"{sku}: {free:.0f} free, {needed} needed")
    if free < needed:
        sys.exit("not enough quota")
'
  az group create -n $RG -l $LOCATION --tags owner=adierkes purpose=gateway-scaling-blogtest \
    delete-after="$(date -u +%F)" -o none
  az deployment group what-if -g $RG -f infra/main.bicep --no-pretty-print \
    --query "changes[].changeType" -o tsv | sort | uniq -c
fi

[[ -f results/deadline.txt ]] || python3 -c '
from datetime import UTC, datetime, timedelta
print((datetime.now(UTC) + timedelta(hours=10)).isoformat(timespec="seconds"))' > results/deadline.txt
journal "delete deadline $(cat results/deadline.txt)"

journal "deploy started"
az deployment group create -g $RG -n gwscale -f infra/main.bicep -o none
journal "deploy finished"

APIM_ID=$(az deployment group show -g $RG -n gwscale --query properties.outputs.apimId.value -o tsv)
GATEWAY_URL=$(az deployment group show -g $RG -n gwscale --query properties.outputs.gatewayUrl.value -o tsv)
GATEWAY_KEY=$(az rest --method post \
  --url "https://management.azure.com${APIM_ID}/subscriptions/loadtest/listSecrets?api-version=2024-05-01" \
  --query primaryKey -o tsv)
export GATEWAY_URL GATEWAY_KEY

journal "G1: paths"
uv run python -m loadgen.smoke paths

if [[ ! -f results/calibration.json ]]; then
  journal "G2: calibration"
  uv run python -m loadgen.smoke calibrate
  sleep 120
fi

if [[ ! -f results/mode.txt ]]; then
  journal "G3: rehearsal"
  set +e
  caffeinate -i uv run python -m loadgen.smoke rehearsal
  code=$?
  set -e
  case $code in
    0) echo parallel > results/mode.txt ;;
    2) echo sequential > results/mode.txt ;;
    *) journal "G3 failed with exit code $code"; exit 1 ;;
  esac
  sleep 120
fi

MODE=()
[[ "$(cat results/mode.txt)" == "sequential" ]] && MODE=(--sequential)
journal "measurement started, $(cat results/mode.txt)"
caffeinate -i uv run python -m loadgen.run --deadline "$(cat results/deadline.txt)" ${MODE[@]+"${MODE[@]}"}
journal "measurement finished"

sleep 300 # Azure Monitor needs a few minutes to show the last requests
uv run python -m loadgen.backends || journal "backend metrics could not be read"
uv run python -m loadgen.report

cat > results/env.md <<ENV
# Environment

- Date (UTC): $(date -u +%F)
- Model: gpt-6-luna, version 2026-09-22
- Region: $LOCATION
- Deployments: see infra/main.bicep
- Gateway: Azure API Management Basic v2, 1 unit
- Load generator: one laptop, Python standard library
- Git commit: $(git rev-parse --short HEAD)
ENV
journal "report written"
