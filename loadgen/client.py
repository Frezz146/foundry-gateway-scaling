"""Send one request, optionally waiting and retrying on 429, and record what happened."""

import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from loadgen.schedule import Arrival

NETWORK_ERROR = 0
EXPIRED = -1  # the deadline passed while the request was still waiting in the client queue
REQUEST_TIMEOUT_S = 120


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    usage: dict | None
    error: str = ""


@dataclass
class Record:
    seq: int
    profile: str
    scheduled_s: float
    finished_s: float
    status: int
    attempts: int
    throttled_attempts: int
    prompt_tokens: int
    completion_tokens: int
    cached_tokens: int
    limit_tokens: int | None
    remaining_tokens: int | None
    remaining_requests: int | None
    send_lag_s: float


def wait_seconds(headers: dict[str, str], attempt: int) -> float:
    """Follow retry-after-ms if the service sends it, otherwise back off exponentially."""
    value = headers.get("retry-after-ms")
    if value:
        return float(value) / 1000
    return min(2**attempt, 30)


def _number(headers: dict[str, str], name: str) -> int | None:
    value = headers.get(name)
    return int(float(value)) if value not in (None, "") else None


def run_request(
    arrival: Arrival,
    body: dict,
    send: Callable[[dict], Response],
    retry: bool,
    clock,
    deadline_s: float = 120,
    send_lag_s: float = 0.0,
) -> Record:
    """The deadline counts from the scheduled arrival, so queueing time is part of it."""
    deadline = arrival.offset_s + deadline_s
    response = Response(EXPIRED, {}, None)
    attempts = throttled = 0
    while clock.now() < deadline:
        attempts += 1
        try:
            response = send(body)
        except (OSError, TimeoutError):
            response = Response(NETWORK_ERROR, {}, None)
            break
        if response.status != 429:
            break
        throttled += 1
        delay = wait_seconds(response.headers, attempts)
        if not retry or clock.now() + delay >= deadline:
            break
        clock.sleep(delay)

    usage = response.usage or {}
    return Record(
        seq=arrival.seq,
        profile=arrival.profile,
        scheduled_s=arrival.offset_s,
        finished_s=clock.now(),
        status=response.status,
        attempts=attempts,
        throttled_attempts=throttled,
        prompt_tokens=usage.get("prompt_tokens") or 0,
        completion_tokens=usage.get("completion_tokens") or 0,
        cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0,
        limit_tokens=_number(response.headers, "x-ratelimit-limit-tokens"),
        remaining_tokens=_number(response.headers, "x-ratelimit-remaining-tokens"),
        remaining_requests=_number(response.headers, "x-ratelimit-remaining-requests"),
        send_lag_s=send_lag_s,
    )


def http_sender(url: str, key: str) -> Callable[[dict], Response]:
    def send(body: dict) -> Response:
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Ocp-Apim-Subscription-Key": key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as reply:
                payload = json.load(reply)
                headers = {name.lower(): value for name, value in reply.headers.items()}
                return Response(reply.status, headers, payload.get("usage"))
        except urllib.error.HTTPError as error:
            headers = {name.lower(): value for name, value in error.headers.items()}
            return Response(error.code, headers, None, error.read(500).decode(errors="replace"))
        except (http.client.HTTPException, ValueError) as error:
            # A cut off or garbled reply must not end a ten minute run.
            return Response(NETWORK_ERROR, {}, None, type(error).__name__)

    return send
