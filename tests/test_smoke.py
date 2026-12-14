from fakes import record

from loadgen.client import Response
from loadgen.metrics import summarize
from loadgen.smoke import calibrate_profile, rehearsal_problems


def summary(goodput_tpm=150_000, **overrides):
    result = summarize([record(**overrides)], warmup_s=120, duration_s=300)
    result.goodput_tpm = goodput_tpm
    return result


def test_rehearsal_passes_when_parallel_runs_do_not_slow_the_baseline():
    together = {"S1": summary(152_000), "S3": summary(status=429)}
    assert rehearsal_problems(summary(150_000), together) == []


def test_rehearsal_reports_interference():
    problems = rehearsal_problems(summary(150_000), {"S1": summary(100_000, status=429)})
    assert any("interfere" in p for p in problems)


def test_rehearsal_reports_missing_throttling_and_a_lagging_generator():
    problems = rehearsal_problems(summary(150_000), {"S1": summary(150_000, send_lag_s=2.0)})
    assert any("429" in p for p in problems) and any("lag" in p for p in problems)


def test_calibration_adjusts_the_filler_until_the_target_is_met():
    def send(body):
        tokens = 800 + len(body["messages"][1]["content"]) // 4
        return Response(200, {}, {"prompt_tokens": tokens})

    chars, tokens = calibrate_profile("normal", 5_000, 1_000, send)
    assert abs(tokens - 5_000) <= 250
    assert chars > 1_000


def test_calibration_accepts_the_measured_size_when_the_target_is_too_small():
    def send(body):
        return Response(200, {}, {"prompt_tokens": 1_300 + len(body["messages"][1]["content"]) // 4})

    chars, tokens = calibrate_profile("small", 1_000, 400, send)
    assert chars == 0 and tokens > 1_050
