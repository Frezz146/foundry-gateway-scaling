from fakes import record

from loadgen.client import EXPIRED
from loadgen.metrics import balanced, percentile, summarize, verdicts


def summary(goodput_tpm=150_000, p95_s=5.0, small_ok=20, small_n=20, large_ok=4, large_n=4):
    records = (
        [record(profile="small", finished_s=200 + p95_s)] * small_ok
        + [record(profile="small", status=429)] * (small_n - small_ok)
        + [record(profile="large", finished_s=200 + p95_s)] * large_ok
        + [record(profile="large", status=429)] * (large_n - large_ok)
    )
    result = summarize(records)
    result.goodput_tpm = goodput_tpm
    return result


def holds(summaries):
    return {v.id: v.holds for v in verdicts(summaries)}


def test_warmup_is_ignored():
    assert summarize([record(scheduled_s=30), record(scheduled_s=200)]).requests == 1


def test_goodput_counts_only_successful_tokens():
    ok = record(scheduled_s=200, status=200, prompt_tokens=900, completion_tokens=100)
    rejected = record(scheduled_s=201, status=429, prompt_tokens=0, completion_tokens=0)
    assert summarize([ok, rejected]).goodput_tpm == 1_000 / 8


def test_outcomes_are_split_into_throttled_expired_and_errors():
    result = summarize([record(), record(status=429), record(status=EXPIRED), record(status=500)])
    shares = (result.success_rate, result.throttled_rate, result.expired_rate, result.error_rate)
    assert shares == (0.25, 0.25, 0.25, 0.25)


def test_latency_is_measured_from_the_scheduled_start_of_successful_requests():
    records = [record(finished_s=203), record(finished_s=290, status=429)]
    assert summarize(records).p95_s == 3.0


def test_percentile_uses_the_nearest_rank():
    assert percentile(list(range(1, 101)), 0.95) == 95
    assert percentile([], 0.95) is None


def test_run_is_invalid_when_the_load_generator_lags():
    assert summarize([record(send_lag_s=2.0)]).valid is False
    assert summarize([record(send_lag_s=0.1)]).valid is True


def test_skewed_pool_is_flagged():
    assert balanced(55, 45) and not balanced(70, 30)
    assert not balanced(0, 0)


def test_v1_needs_the_expected_goodput_and_a_token_limit():
    token_bound = summarize([record(status=429, remaining_requests=50)])
    token_bound.goodput_tpm = 150_000
    request_bound = summarize([record(status=429, remaining_requests=0)])
    request_bound.goodput_tpm = 150_000
    assert holds({"S1": token_bound})["V1"] is True
    assert holds({"S1": request_bound})["V1"] is False


def test_v2_needs_equal_goodput_and_much_higher_latency():
    assert holds({"S1": summary(p95_s=4), "S2": summary(p95_s=20)})["V2"] is True
    assert holds({"S1": summary(p95_s=4), "S2": summary(p95_s=6)})["V2"] is False


def test_v3_fails_when_same_pool_beats_the_baseline():
    assert holds({"S1": summary(150_000), "S3": summary(200_000)})["V3"] is False


def test_v4_needs_more_goodput_and_high_success():
    assert holds({"S1": summary(150_000), "S4": summary(225_000)})["V4"] is True
    assert holds({"S1": summary(150_000), "S4": summary(225_000, small_ok=10)})["V4"] is False


def test_v5_needs_protected_small_requests_without_extra_goodput():
    shared = summary(300_000, small_ok=10)
    routed = summary(250_000, small_ok=20, large_ok=1)
    assert holds({"S5a": shared, "S5b": routed})["V5"] is True
    assert holds({"S5a": summary(300_000), "S5b": routed})["V5"] is False


def test_only_verdicts_with_all_runs_present_are_returned():
    assert holds({"S3": summary()}) == {}


def test_goodput_counts_only_tokens_finished_inside_the_window():
    inside = record(scheduled_s=200, finished_s=201)
    drained = record(scheduled_s=590, finished_s=700)
    queued_from_warm_up = record(scheduled_s=100, finished_s=130)
    summary = summarize([inside, drained, queued_from_warm_up])
    assert summary.goodput_tpm == 2 * 1_000 / 8
    assert summary.late_successes == 1
