"""Write results/summary.md and two bar charts from the raw CSV files."""

import csv
from pathlib import Path
from xml.sax.saxutils import escape

from loadgen.metrics import balanced, summarize, verdicts

RUN_ORDER = ["S1", "S2", "S3", "S4", "S5a", "S5b"]
POOL_DEPLOYMENTS = ["load-s3", "load-s4", "load-s5a"]
PROFILES = ["small", "normal", "large"]
COLORS = ["#1f4e79", "#b85c00", "#2e7d32"]


def _seconds(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f}"


def _backend_lines(backends: list[dict]) -> list[str]:
    totals: dict[tuple[str, str], int] = {}
    for row in backends:
        key = (row["deployment"], row["account"])
        totals[key] = totals.get(key, 0) + int(float(row["requests"]))
    lines = []
    for deployment in POOL_DEPLOYMENTS:
        x, y = totals.get((deployment, "x"), 0), totals.get((deployment, "y"), 0)
        if x or y:
            flag = "" if balanced(x, y) else " (skewed)"
            lines.append(f"- {deployment}: x {x}, y {y}{flag}")
    return lines


def render_markdown(
    repetitions: dict[int, dict[str, list]], backends: list[dict], duration_s: float = 600
) -> str:
    lines = [
        "# Results",
        "",
        "Success, 429 and latency refer to requests scheduled inside the measured window. Goodput counts the",
        "tokens of requests that finished inside it. 'Late' are successful requests answered after the load",
        "had stopped.",
        "",
    ]
    for number, runs in sorted(repetitions.items()):
        summaries = {name: summarize(runs[name], duration_s=duration_s) for name in RUN_ORDER if name in runs}
        lines += [
            f"## Repetition {number}",
            "",
            "| Run | Requests | Success | 429 | Expired | Errors | Goodput TPM "
            "| p50 s | p95 s | Late | Send lag p95 s "
            "| Valid | Cached tokens |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|",
        ]
        for name, s in summaries.items():
            lines.append(
                f"| {name} | {s.requests} | {s.success_rate:.1%} | {s.throttled_rate:.1%} | "
                f"{s.expired_rate:.1%} | {s.error_rate:.1%} | {s.goodput_tpm:,.0f} | {_seconds(s.p50_s)} | "
                f"{_seconds(s.p95_s)} | {s.late_successes} | {s.send_lag_p95_s:.2f} | "
                f"{'yes' if s.valid else 'NO'} | "
                f"{s.cached_tokens} |"
            )
        lines += [
            "",
            "| Run | " + " | ".join(f"{p} success" for p in PROFILES) + " |",
            "|---|---:|---:|---:|",
        ]
        for name, s in summaries.items():
            cells = [
                f"{s.by_profile[p].succeeded}/{s.by_profile[p].requests}" if p in s.by_profile else "n/a"
                for p in PROFILES
            ]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        lines += ["", "| Hypothesis | Holds | Evidence |", "|---|---|---|"]
        lines += [f"| {v.id} | {'yes' if v.holds else 'no'} | {v.evidence} |" for v in verdicts(summaries)]
        lines.append("")
    if pool_lines := _backend_lines(backends):
        lines += ["## Requests per backend (Azure Monitor)", "", *pool_lines, ""]
    return "\n".join(lines)


def bar_chart(title: str, labels: list[str], series: dict[str, list[float]]) -> str:
    width, height, left, bottom, top = 900, 420, 80, 60, 70
    peak = max((value for values in series.values() for value in values), default=0) or 1
    group = (width - left - 20) / len(labels)
    bar = group * 0.8 / len(series)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
        f'font-family="sans-serif" font-size="14">',
        f"<title>{escape(title)}</title>",
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{left}" y="28" font-size="20" fill="#111111">{escape(title)}</text>',
    ]
    for index, name in enumerate(series):
        x = left + index * 130
        parts.append(f'<rect x="{x}" y="42" width="14" height="14" fill="{COLORS[index]}"/>')
        parts.append(f'<text x="{x + 20}" y="54" fill="#111111">{escape(name)}</text>')
    for position, label in enumerate(labels):
        start = left + position * group
        for index, values in enumerate(series.values()):
            size = (height - top - bottom) * values[position] / peak
            x, y = start + index * bar, height - bottom - size
            parts.append(
                f'<rect class="bar" x="{x:.1f}" y="{y:.1f}" width="{bar - 3:.1f}" height="{size:.1f}" '
                f'fill="{COLORS[index]}"/>'
            )
            parts.append(
                f'<text x="{x + bar / 2:.1f}" y="{y - 6:.1f}" text-anchor="middle" font-size="12" '
                f'fill="#111111">{values[position]:,.0f}</text>'
            )
        parts.append(
            f'<text x="{start + group * 0.4:.1f}" y="{height - bottom + 22}" text-anchor="middle" '
            f'fill="#111111">{escape(label)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def _charts(repetitions: dict[int, dict[str, list]], out: Path) -> None:
    goodput, short = {}, {}
    for number, runs in sorted(repetitions.items()):
        summaries = [summarize(runs.get(name, [])) for name in RUN_ORDER]
        goodput[f"run {number}"] = [s.goodput_tpm / 1000 for s in summaries]
        short[f"run {number}"] = [
            100
            * sum(s.by_profile[p].succeeded for p in ("small", "normal") if p in s.by_profile)
            / (sum(s.by_profile[p].requests for p in ("small", "normal") if p in s.by_profile) or 1)
            for s in summaries
        ]
    (out / "goodput.svg").write_text(
        bar_chart("Successful tokens per minute (thousands)", RUN_ORDER, goodput)
    )
    (out / "short-success.svg").write_text(
        bar_chart("Success rate of small and normal requests (%)", RUN_ORDER, short)
    )


def main(results: Path = Path("results")) -> None:
    from loadgen.run import read_csv

    repetitions: dict[int, dict[str, list]] = {}
    for path in sorted((results / "raw").glob("*.csv")):
        number, run = path.stem.split("-", 1)
        repetitions.setdefault(int(number), {})[run] = read_csv(path)
    backends_file = results / "backends.csv"
    backends = list(csv.DictReader(backends_file.open())) if backends_file.exists() else []
    (results / "summary.md").write_text(render_markdown(repetitions, backends))
    _charts(repetitions, results)
    print(f"wrote {results / 'summary.md'}")


if __name__ == "__main__":
    main()
