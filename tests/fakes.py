"""Test doubles for the clock and the HTTP sender, plus builders for records."""

from loadgen.client import Record, Response
from loadgen.schedule import Arrival

ARRIVAL = Arrival(offset_s=0.0, profile="small", seq=1)
BODY = {"model": "load-s1"}
USAGE = {"prompt_tokens": 900, "completion_tokens": 100, "prompt_tokens_details": {"cached_tokens": 0}}


class FakeClock:
    def __init__(self, start: float = 0.0):
        self.time = start

    def now(self) -> float:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.time += max(0.0, seconds)


class FakeSend:
    """Answer with the given statuses in order, an exception in the list is raised."""

    def __init__(self, statuses, headers=None, usage=USAGE):
        self.statuses = list(statuses)
        self.headers = headers or {}
        self.usage = usage
        self.calls = 0

    def __call__(self, body):
        status = self.statuses[self.calls]
        self.calls += 1
        if isinstance(status, BaseException):
            raise status
        return Response(status, self.headers, self.usage if status == 200 else None)


def record(**overrides) -> Record:
    values = {
        "seq": 1,
        "profile": "small",
        "scheduled_s": 200.0,
        "finished_s": 201.0,
        "status": 200,
        "attempts": 1,
        "throttled_attempts": 0,
        "prompt_tokens": 900,
        "completion_tokens": 100,
        "cached_tokens": 0,
        "limit_tokens": 150_000,
        "remaining_tokens": 100_000,
        "remaining_requests": 100,
        "send_lag_s": 0.0,
    }
    return Record(**{**values, **overrides})
