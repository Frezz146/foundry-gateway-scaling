"""Run all six scenarios at the same time, twice, and store one CSV file per run."""

import argparse
import csv
import json
import os
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime
from pathlib import Path

from loadgen.client import EXPIRED, Record, http_sender, run_request
from loadgen.payload import build_body
from loadgen.schedule import Arrival, build_schedule


@dataclass(frozen=True)
class RunConfig:
    path: str
    model: str
    retry: bool
    mix: str


RUNS = {
    "S1": RunConfig("one", "load-s1", False, "base"),
    "S2": RunConfig("one", "load-s2", True, "base"),
    "S3": RunConfig("s3", "load-s3", False, "base"),
    "S4": RunConfig("s4", "load-s4", False, "base"),
    "S5a": RunConfig("s5a", "load-s5a", False, "burst"),
    "S5b": RunConfig("size", "load-s5b", False, "burst"),
}
SEED = 20261214
MINUTES = 10
QUEUE_WORKERS = 8
TOKEN_BUDGET = 40_000_000
MAX_ERROR_SHARE = 0.05
PAUSE_S = 120

_FLOATS = {"scheduled_s", "finished_s", "send_lag_s"}


class RealClock:
    """Seconds since the start of a run."""

    def __init__(self):
        self._start = time.monotonic()

    def now(self) -> float:
        return time.monotonic() - self._start

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


def execute_run(
    config: RunConfig,
    schedule: list[Arrival],
    send: Callable,
    filler_chars: dict[str, int],
    run_id: str,
    clock=None,
) -> list[Record]:
    """Open loop: requests start on schedule, only the retrying client queues them."""
    clock = clock or RealClock()
    with ThreadPoolExecutor(max_workers=QUEUE_WORKERS if config.retry else 256) as pool:
        futures = []
        for arrival in schedule:
            clock.sleep(arrival.offset_s - clock.now())
            body = build_body(arrival.profile, config.model, run_id, arrival.seq, filler_chars)
            dispatch_lag = max(0.0, clock.now() - arrival.offset_s)

            def task(arrival=arrival, body=body, dispatch_lag=dispatch_lag):
                # Waiting in the client queue is part of the scenario, not a lag of the load generator.
                lag = dispatch_lag if config.retry else max(0.0, clock.now() - arrival.offset_s)
                return run_request(arrival, body, send, config.retry, clock, send_lag_s=lag)

            futures.append(pool.submit(task))
        return [future.result() for future in futures]


def execute_all(
    minutes: int,
    sender_for: Callable,
    filler_chars: dict[str, int],
    run_id: str,
    sequential: bool = False,
    on_done: Callable = lambda name, records: None,
) -> dict[str, list[Record]]:
    def one(name: str) -> list[Record]:
        config = RUNS[name]
        schedule = build_schedule(config.mix, minutes, SEED)
        records = execute_run(config, schedule, sender_for(config.path), filler_chars, f"{run_id}-{name}")
        on_done(name, records)
        return records

    if sequential:
        results = {}
        for name in RUNS:
            results[name] = one(name)
            time.sleep(PAUSE_S)
        return results
    with ThreadPoolExecutor(max_workers=len(RUNS)) as pool:
        return dict(zip(RUNS, pool.map(one, RUNS), strict=True))


def write_csv(path: Path, records: list[Record]) -> None:
    partial = path.with_name(path.name + ".partial")
    with partial.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, [field.name for field in fields(Record)])
        writer.writeheader()
        writer.writerows(asdict(record) for record in records)
    partial.replace(path)


def _value(name: str, text: str):
    if name == "profile":
        return text
    if text == "":
        return None
    return float(text) if name in _FLOATS else int(text)


def read_csv(path: Path) -> list[Record]:
    with path.open(newline="") as handle:
        return [Record(**{k: _value(k, v) for k, v in row.items()}) for row in csv.DictReader(handle)]


def pending_repetitions(out_dir: Path, repetitions: int = 2) -> list[int]:
    """A repetition is repeated as a whole, so all six runs saw the same conditions."""
    return [
        number
        for number in range(1, repetitions + 1)
        if not all((out_dir / f"{number}-{name}.csv").exists() for name in RUNS)
    ]


def abort_reason(
    records_by_run: dict[str, list[Record]], billed_tokens: int, now: datetime, deadline: datetime
) -> str | None:
    if now >= deadline:
        return "deadline"
    if billed_tokens > TOKEN_BUDGET:
        return "budget"
    for records in records_by_run.values():
        errors = sum(r.status not in (200, 429, EXPIRED) for r in records)
        if records and errors / len(records) > MAX_ERROR_SHARE:
            return "errors"
    return None


def billed_tokens(out_dir: Path) -> int:
    return sum(
        r.prompt_tokens + r.completion_tokens for path in out_dir.glob("*.csv") for r in read_csv(path)
    )


def _utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def gateway_sender() -> Callable:
    url = os.environ["GATEWAY_URL"].rstrip("/")
    key = os.environ["GATEWAY_KEY"]
    return lambda path: http_sender(f"{url}/{path}/chat/completions", key)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deadline", required=True, help="delete deadline, ISO 8601 in UTC")
    parser.add_argument("--sequential", action="store_true", help="one run after the other")
    parser.add_argument("--out", type=Path, default=Path("results/raw"))
    args = parser.parse_args()
    deadline = datetime.fromisoformat(args.deadline)
    filler_chars = json.loads(Path("results/calibration.json").read_text())["filler_chars"]
    sender_for = gateway_sender()
    args.out.mkdir(parents=True, exist_ok=True)

    pending = pending_repetitions(args.out)
    for number in pending:
        if reason := abort_reason({}, billed_tokens(args.out), datetime.now(UTC), deadline):
            sys.exit(f"abort before repetition {number}: {reason}")
        start = _utc()
        print(f"repetition {number} started {start}", flush=True)
        records = execute_all(
            MINUTES,
            sender_for,
            filler_chars,
            str(number),
            args.sequential,
            on_done=lambda name, rows, n=number: write_csv(args.out / f"{n}-{name}.csv", rows),
        )
        with (args.out.parent / "windows.csv").open("a") as handle:
            handle.write(f"{number},{start},{_utc()}\n")
        print(f"repetition {number} finished, billed tokens {billed_tokens(args.out):,}", flush=True)
        if reason := abort_reason(records, billed_tokens(args.out), datetime.now(UTC), deadline):
            sys.exit(f"abort after repetition {number}: {reason}")
        if number != pending[-1]:
            time.sleep(PAUSE_S)


if __name__ == "__main__":
    main()
