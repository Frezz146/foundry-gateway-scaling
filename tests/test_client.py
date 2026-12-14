import http.client

from fakes import ARRIVAL, BODY, FakeClock, FakeSend

from loadgen.client import EXPIRED, NETWORK_ERROR, http_sender, run_request, wait_seconds


def run(send, retry=False, clock=None):
    return run_request(ARRIVAL, BODY, send, retry=retry, clock=clock or FakeClock())


def test_wait_prefers_retry_after_ms():
    assert wait_seconds({"retry-after-ms": "2500"}, attempt=1) == 2.5


def test_wait_backs_off_without_header():
    assert [wait_seconds({}, n) for n in (1, 2, 3, 9)] == [2, 4, 8, 30]


def test_successful_request_records_tokens_and_limit_headers():
    headers = {
        "x-ratelimit-limit-tokens": "150000",
        "x-ratelimit-remaining-tokens": "1234",
        "x-ratelimit-remaining-requests": "7",
    }
    record = run(FakeSend([200], headers=headers))
    assert (record.status, record.prompt_tokens, record.completion_tokens) == (200, 900, 100)
    assert (record.limit_tokens, record.remaining_tokens, record.remaining_requests) == (150000, 1234, 7)


def test_single_attempt_client_does_not_retry():
    record = run(FakeSend([429, 200]))
    assert (record.status, record.attempts) == (429, 1)


def test_retrying_client_succeeds_on_second_attempt():
    record = run(FakeSend([429, 200]), retry=True)
    assert (record.status, record.attempts, record.throttled_attempts) == (200, 2, 1)


def test_retrying_client_respects_the_deadline():
    record = run(FakeSend([429] * 100, headers={"retry-after-ms": "30000"}), retry=True)
    assert record.status == 429 and record.finished_s - record.scheduled_s <= 120


def test_request_that_waited_past_the_deadline_is_not_sent():
    send = FakeSend([200])
    record = run(send, retry=True, clock=FakeClock(start=121))
    assert (record.status, record.attempts, send.calls) == (EXPIRED, 0, 0)


def test_network_error_is_not_throttling():
    record = run(FakeSend([TimeoutError()]))
    assert (record.status, record.throttled_attempts) == (0, 0)


def test_missing_usage_counts_as_zero_tokens():
    record = run(FakeSend([200], usage=None))
    assert record.prompt_tokens + record.completion_tokens == 0


def test_http_sender_turns_a_broken_reply_into_a_network_error(monkeypatch):
    def broken(*args, **kwargs):
        raise http.client.IncompleteRead(b"")

    monkeypatch.setattr("urllib.request.urlopen", broken)
    send = http_sender("https://gateway.invalid/one/chat/completions", "secret")
    assert send(BODY).status == NETWORK_ERROR


def test_unexpected_number_formats_in_headers_do_not_stop_the_run():
    headers = {"x-ratelimit-remaining-tokens": "12.0", "retry-after-ms": "1500.5"}
    result = run(FakeSend([429, 200], headers=headers), retry=True)
    assert (result.status, result.remaining_tokens) == (200, 12)
