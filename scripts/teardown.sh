#!/usr/bin/env bash
# Delete the resource group of this experiment and purge what would stay soft deleted.
set -euo pipefail

RG=contoso-sc-rg-gwscale-dev
LOCATION=swedencentral

if [[ "${1:-}" != "$RG" ]]; then
  echo "Usage: $0 $RG   (deletes this resource group for good)" >&2
  exit 2
fi

ACCOUNTS=$(az cognitiveservices account list -g "$RG" --query "[].name" -o tsv)
GATEWAYS=$(az apim list -g "$RG" --query "[].name" -o tsv)

az group delete -n "$RG" --yes

for account in $ACCOUNTS; do
  az cognitiveservices account purge -l "$LOCATION" -g "$RG" -n "$account"
  echo "purged one Foundry account"
done
for gateway in $GATEWAYS; do
  if az apim deletedservice show --service-name "$gateway" --location "$LOCATION" >/dev/null 2>&1; then
    az apim deletedservice purge --service-name "$gateway" --location "$LOCATION"
    echo "purged the gateway"
  fi
done

echo "resource group still exists: $(az group exists -n "$RG")"
