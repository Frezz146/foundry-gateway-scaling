"""Turn the records of a run into numbers and check the hypotheses stated before the run."""

import math
from dataclasses import dataclass

from loadgen.client import EXPIRED, Record

MAX_SEND_LAG_S = 1.0


@dataclass
class ProfileSummary:
    requests: int
    succeeded: int
    p95_s: float | None


@dataclass
class Summary:
    requests: int
    success_rate: float
    throttled_rate: float
    expired_rate: float
    error_rate: float
    goodput_tpm: float
    late_successes: int
    p50_s: float | None
    p95_s: float | None
    send_lag_p95_s: float
    valid: bool
    throttled_with_requests_left: float | None
    cached_tokens: int
    by_profile: dict[str, ProfileSummary]


@dataclass(frozen=True)
class Verdict:
    id: str
    holds: bool
    evidence: str


def percentile(values: list[float], q: float) -> float | None:
    """Nearest rank percentile."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def _latencies(records: list[Record]) -> list[float]:
    return [r.finished_s - r.scheduled_s for r in records if r.status == 200]


def summarize(records: list[Record], warmup_s: float = 120, duration_s: float = 600) -> Summary:
    """Success and latency refer to requests scheduled in the window, goodput to tokens finished in it.

    A queue answers many requests only after the load has stopped. Counting those tokens by their
    scheduled time would report more throughput than the deployment ever delivered.
    """
    finished = [r for r in records if r.status == 200 and warmup_s <= r.finished_s < duration_s]
    measured = [r for r in records if warmup_s <= r.scheduled_s < duration_s]
    total = len(measured) or 1
    ok = [r for r in measured if r.status == 200]
    throttled = [r for r in measured if r.status == 429]
    expired = sum(r.status == EXPIRED for r in measured)
    lag = percentile([r.send_lag_s for r in measured], 0.95) or 0.0
    with_requests_left = [r for r in throttled if r.remaining_requests is not None]
    by_profile = {}
    for profile in sorted({r.profile for r in measured}):
        rows = [r for r in measured if r.profile == profile]
        by_profile[profile] = ProfileSummary(
            len(rows), sum(r.status == 200 for r in rows), percentile(_latencies(rows), 0.95)
        )
    return Summary(
        requests=len(measured),
        success_rate=len(ok) / total,
        throttled_rate=len(throttled) / total,
        expired_rate=expired / total,
        error_rate=(len(measured) - len(ok) - len(throttled) - expired) / total,
        goodput_tpm=sum(r.prompt_tokens + r.completion_tokens for r in finished)
        / ((duration_s - warmup_s) / 60),
        late_successes=sum(r.finished_s >= duration_s for r in ok),
        p50_s=percentile(_latencies(measured), 0.5),
        p95_s=percentile(_latencies(measured), 0.95),
        send_lag_p95_s=lag,
        valid=lag < MAX_SEND_LAG_S,
        throttled_with_requests_left=(
            sum(r.remaining_requests > 0 for r in with_requests_left) / len(with_requests_left)
            if with_requests_left
            else None
        ),
        cached_tokens=sum(r.cached_tokens for r in measured),
        by_profile=by_profile,
    )


def balanced(first: int, second: int) -> bool:
    total = first + second
    return total > 0 and 0.4 <= first / total <= 0.6


def _short_success(summary: Summary) -> float:
    rows = [summary.by_profile[p] for p in ("small", "normal") if p in summary.by_profile]
    return sum(p.succeeded for p in rows) / (sum(p.requests for p in rows) or 1)


def _ratio(value: float, base: float) -> float:
    return value / base if base else 0.0


def verdicts(summaries: dict[str, Summary]) -> list[Verdict]:
    """Check V1 to V5 for every hypothesis whose runs are present."""
    result = []
    s1 = summaries.get("S1")
    if s1:
        left = s1.throttled_with_requests_left
        result.append(
            Verdict(
                "V1",
                135_000 <= s1.goodput_tpm <= 165_000 and left == 1.0,
                f"S1 goodput {s1.goodput_tpm:,.0f} TPM, share of 429 with requests left: "
                f"{'no 429 with that header' if left is None else f'{left:.0%}'}",
            )
        )
    if s1 and (s2 := summaries.get("S2")):
        ratio = _ratio(s2.goodput_tpm, s1.goodput_tpm)
        slower = bool(s1.p95_s and s2.p95_s and s2.p95_s >= 3 * s1.p95_s)
        result.append(
            Verdict(
                "V2",
                0.9 <= ratio <= 1.1 and slower,
                f"goodput S2/S1 {ratio:.2f}, p95 {s1.p95_s or 0:.1f} s to {s2.p95_s or 0:.1f} s",
            )
        )
    if s1 and (s3 := summaries.get("S3")):
        ratio = _ratio(s3.goodput_tpm, s1.goodput_tpm)
        result.append(Verdict("V3", 0.9 <= ratio <= 1.1, f"goodput S3/S1 {ratio:.2f}"))
    if s1 and (s4 := summaries.get("S4")):
        ratio = _ratio(s4.goodput_tpm, s1.goodput_tpm)
        result.append(
            Verdict(
                "V4",
                ratio >= 1.35 and s4.success_rate >= 0.95,
                f"goodput S4/S1 {ratio:.2f}, success {s4.success_rate:.1%}",
            )
        )
    if (s5a := summaries.get("S5a")) and (s5b := summaries.get("S5b")):
        shared, routed = _short_success(s5a), _short_success(s5b)
        result.append(
            Verdict(
                "V5",
                routed >= 0.98 and routed >= shared + 0.15 and s5b.goodput_tpm <= s5a.goodput_tpm,
                f"small and normal success {shared:.1%} to {routed:.1%}, goodput "
                f"{s5a.goodput_tpm:,.0f} to {s5b.goodput_tpm:,.0f} TPM",
            )
        )
    return result
