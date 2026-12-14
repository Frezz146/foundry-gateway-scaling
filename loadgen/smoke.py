"""Gates before the measurement: reachable paths, calibrated sizes and a short rehearsal."""

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

from loadgen.client import Response, wait_seconds
from loadgen.metrics import MAX_SEND_LAG_S, Summary, summarize
from loadgen.payload import SIZE_THRESHOLD_CHARS, TARGET_TOKENS, adjust_chars, build_body
from loadgen.report import render_markdown
from loadgen.run import PAUSE_S, RUNS, SEED, execute_all, execute_run, gateway_sender
from loadgen.schedule import build_schedule

TOLERANCE = 0.05
START_CHARS = {"small": 1_200, "normal": 11_400, "large": 75_000}
ROLE_WAIT_S = 600


def _send_waiting(send: Callable, body: dict) -> Response:
    """Calibration shares one deployment, so wait out a 429 instead of failing."""
    for attempt in range(1, 8):
        response = send(body)
        if response.status != 429:
            break
        time.sleep(wait_seconds(response.headers, attempt))
    return response


def calibrate_profile(
    profile: str, target: int, chars: int, send: Callable, attempts: int = 5
) -> tuple[int, int]:
    """Find the filler length for which the service counts the wanted prompt tokens."""
    for attempt in range(attempts):
        body = build_body(profile, RUNS["S1"].model, "calibration", attempt, {profile: chars})
        response = _send_waiting(send, body)
        if response.status != 200:
            raise RuntimeError(f"calibration failed with {response.status}: {response.error}")
        tokens = response.usage["prompt_tokens"]
        # With no filler left the instructions and tools alone set the size.
        if abs(tokens - target) <= target * TOLERANCE or (chars == 0 and tokens > target):
            return chars, tokens
        chars = adjust_chars(chars, tokens, target)
    raise RuntimeError(f"{profile}: {tokens} tokens after {attempts} attempts, wanted {target}")


def check_routing_threshold(chars: dict[str, int]) -> None:
    """The size policy of the gateway only works if the large profile alone is above its threshold."""
    for profile, length in chars.items():
        body = build_body(profile, RUNS["S5b"].model, "check", 0, {profile: length})
        sent = len(json.dumps(body))
        if (sent > SIZE_THRESHOLD_CHARS) != (profile == "large"):
            raise RuntimeError(f"{profile}: {sent} characters are on the wrong side of the routing threshold")


def rehearsal_problems(alone: Summary, together: dict[str, Summary]) -> list[str]:
    problems = []
    every = [alone, *together.values()]
    if not any(s.throttled_rate for s in every):
        problems.append("no 429 occurred, the load does not reach the limit")
    if any(s.send_lag_p95_s >= MAX_SEND_LAG_S for s in every):
        problems.append("send lag of the load generator is 1 s or more")
    if any(s.error_rate > 0.05 for s in every):
        problems.append("more than 5 % errors other than 429")
    ratio = together["S1"].goodput_tpm / alone.goodput_tpm if alone.goodput_tpm else 0.0
    if not 0.9 <= ratio <= 1.1:
        problems.append(f"parallel runs interfere: S1 goodput is {ratio:.2f} of S1 alone")
    return problems


def check_paths() -> None:
    sender_for = gateway_sender()
    deadline = time.monotonic() + ROLE_WAIT_S
    failed = False
    probes = [(name, "small", 0) for name in RUNS] + [("S5b", "large", START_CHARS["large"])]
    for name, profile, chars in probes:
        config = RUNS[name]
        body = build_body(profile, config.model, "smoke", 0, {profile: chars})
        while True:
            response = _send_waiting(sender_for(config.path), body)
            if response.status == 200 or time.monotonic() > deadline:
                break
            print(f"{name}: {response.status}, waiting for role assignments", flush=True)
            time.sleep(30)
        failed |= response.status != 200
        print(
            f"{name} /{config.path} {profile}: {response.status} "
            f"limit-tokens={response.headers.get('x-ratelimit-limit-tokens')} "
            f"usage={(response.usage or {}).get('prompt_tokens')} {response.error[:300]}"
        )
    sys.exit(1 if failed else 0)


def calibrate(out: Path) -> None:
    send = gateway_sender()(RUNS["S1"].path)
    chars, measured = {}, {}
    for profile, target in TARGET_TOKENS.items():
        chars[profile], measured[profile] = calibrate_profile(profile, target, START_CHARS[profile], send)
        print(f"{profile}: {measured[profile]} tokens with {chars[profile]} filler characters")
    check_routing_threshold(chars)
    out.write_text(json.dumps({"filler_chars": chars, "measured_tokens": measured}, indent=2))


def rehearse(out: Path) -> None:
    """Five minutes S1 alone, then five minutes all six. Exit 2 means: run them one by one."""
    filler_chars = json.loads(Path("results/calibration.json").read_text())["filler_chars"]
    sender_for = gateway_sender()
    config = RUNS["S1"]
    records = execute_run(
        config, build_schedule(config.mix, 5, SEED), sender_for(config.path), filler_chars, "alone-S1"
    )
    alone = summarize(records, duration_s=300)
    time.sleep(PAUSE_S)
    runs = execute_all(5, sender_for, filler_chars, "rehearsal")
    together = {name: summarize(rows, duration_s=300) for name, rows in runs.items()}
    problems = rehearsal_problems(alone, together)
    lines = [
        "# Rehearsal",
        "",
        f"S1 alone: goodput {alone.goodput_tpm:,.0f} TPM, 429 {alone.throttled_rate:.1%}",
        f"S1 parallel: goodput {together['S1'].goodput_tpm:,.0f} TPM",
        f"Problems: {problems or 'none'}",
        "",
        render_markdown({0: runs}, backends=[], duration_s=300),
    ]
    out.write_text("\n".join(lines))
    print("\n".join(lines[2:5]))
    if problems:
        sys.exit(2 if all("interfere" in p for p in problems) else 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["paths", "calibrate", "rehearsal"])
    mode = parser.parse_args().mode
    if mode == "paths":
        check_paths()
    elif mode == "calibrate":
        calibrate(Path("results/calibration.json"))
    else:
        rehearse(Path("results/rehearsal.md"))


if __name__ == "__main__":
    main()
