"""Store requests and input tokens per deployment from Azure Monitor, without resource names."""

import csv
import json
import subprocess
from pathlib import Path

METRICS = {
    "AzureOpenAIRequests": "ModelDeploymentName eq '*' and StatusCode eq '*'",
    "InputTokens": "ModelDeploymentName eq '*'",
}
COLUMNS = ["account", "deployment", "status", "requests", "input_tokens"]


def parse_metric(data: dict, account: str, metric: str) -> list[dict]:
    rows = []
    for series in data["value"][0]["timeseries"]:
        dimensions = {m["name"]["value"].lower(): m["value"] for m in series["metadatavalues"]}
        total = int(sum(point.get("total") or 0 for point in series["data"]))
        rows.append(
            {
                "account": account,
                "deployment": dimensions.get("modeldeploymentname", ""),
                "status": dimensions.get("statuscode", ""),
                "requests": total if metric == "AzureOpenAIRequests" else 0,
                "input_tokens": total if metric == "InputTokens" else 0,
            }
        )
    return rows


def _az(*args: str):
    return json.loads(subprocess.check_output(["az", *args, "-o", "json"], text=True))


def main(resource_group: str = "contoso-sc-rg-gwscale-dev", results: Path = Path("results")) -> None:
    accounts = _az("cognitiveservices", "account", "list", "-g", resource_group)
    windows = [line.split(",") for line in (results / "windows.csv").read_text().split()]
    rows = []
    for account in accounts:
        label = "x" if "-gwscale-x-" in account["name"] else "y"
        for _, start, end in windows:
            for metric, dimension_filter in METRICS.items():
                data = _az(
                    "monitor", "metrics", "list", "--resource", account["id"], "--metric", metric,
                    "--filter", dimension_filter, "--start-time", start, "--end-time", end,
                    "--interval", "PT1M", "--aggregation", "Total", "--top", "200",
                )  # fmt: skip
                rows += parse_metric(data, label, metric)
    with (results / "backends.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {results / 'backends.csv'} with {len(rows)} series")


if __name__ == "__main__":
    main()
