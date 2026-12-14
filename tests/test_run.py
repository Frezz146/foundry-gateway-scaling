from datetime import UTC, datetime, timedelta

from fakes import FakeSend, record

from loadgen.run import (
    RUNS,
    abort_reason,
    execute_run,
    pending_repetitions,
    read_csv,
    write_csv,
)
from loadgen.schedule import Arrival

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)
CHARS = {"small": 100, "normal": 200, "large": 300}


def test_every_run_has_its_own_deployment():
    assert len({config.model for config in RUNS.values()}) == 6


def test_runs_match_the_plan():
    assert [(c.path, c.retry, c.mix) for c in RUNS.values()] == [
        ("one", False, "base"),
        ("one", True, "base"),
        ("s3", False, "base"),
        ("s4", False, "base"),
        ("s5a", False, "burst"),
        ("size", False, "burst"),
    ]


def test_repetition_with_a_missing_run_is_repeated(tmp_path):
    *done, last = RUNS
    for name in done:
        (tmp_path / f"1-{name}.csv").write_text("x")
    (tmp_path / f"1-{last}.csv.partial").write_text("x")
    assert pending_repetitions(tmp_path) == [1, 2]


def test_complete_repetition_is_skipped(tmp_path):
    for name in RUNS:
        (tmp_path / f"1-{name}.csv").write_text("x")
    assert pending_repetitions(tmp_path) == [2]


def test_csv_round_trip_keeps_values_and_missing_headers(tmp_path):
    original = [record(remaining_requests=None, status=429, finished_s=201.25)]
    write_csv(tmp_path / "1-S1.csv", original)
    assert read_csv(tmp_path / "1-S1.csv") == original
    assert not (tmp_path / "1-S1.csv.partial").exists()


def test_csv_holds_no_url_or_key(tmp_path):
    write_csv(tmp_path / "1-S1.csv", [record()])
    text = (tmp_path / "1-S1.csv").read_text()
    assert "http" not in text and "key" not in text.lower()


def test_abort_on_errors_budget_or_deadline():
    failed = [record(status=500)] * 6 + [record(status=200)] * 94
    throttled = [record(status=429)] * 50 + [record(status=200)] * 50
    healthy = [record(status=200)] * 1_000
    assert abort_reason({"S1": failed, "S2": healthy}, 0, NOW, LATER) == "errors"
    assert abort_reason({"S1": throttled}, 0, NOW, LATER) is None
    assert abort_reason({}, 40_000_001, NOW, LATER) == "budget"
    assert abort_reason({}, 0, LATER, NOW) == "deadline"


def test_execute_run_sends_every_arrival_with_the_model_of_the_run():
    schedule = [Arrival(0.0, "small", 0), Arrival(0.01, "large", 1)]
    bodies = []
    send = FakeSend([200, 200])

    def capture(body):
        bodies.append(body)
        return send(body)

    records = execute_run(RUNS["S3"], schedule, capture, CHARS, run_id="1-S3")
    assert [(r.seq, r.status) for r in records] == [(0, 200), (1, 200)]
    assert {body["model"] for body in bodies} == {"load-s3"}
