import json

from loadgen.payload import SIZE_THRESHOLD_CHARS, adjust_chars, build_body, filler

CHARS = {"small": 1_000, "normal": 18_000, "large": 125_000}


def body(profile="small", model="load-s1", run_id="r1", seq=1):
    return build_body(profile, model, run_id, seq, CHARS)


def test_every_request_starts_differently():
    first, second = body(seq=1), body(seq=2)
    assert first["messages"][0]["content"][:40] != second["messages"][0]["content"][:40]


def test_only_large_requests_cross_the_routing_threshold():
    size = {p: len(json.dumps(body(p))) for p in CHARS}
    assert size["small"] < size["normal"] < SIZE_THRESHOLD_CHARS < size["large"]


def test_body_uses_the_deployment_of_the_run():
    assert body(model="load-s3")["model"] == "load-s3"


def test_body_limits_the_answer_and_carries_the_agent_tools():
    request = body()
    assert request["max_completion_tokens"] == 200
    names = [tool["function"]["name"] for tool in request["tools"]]
    assert names == ["get_order", "get_delivery_status", "issue_refund", "escalate_to_human"]


def test_filler_has_the_requested_length_and_is_deterministic():
    assert len(filler(5_000)) == 5_000
    assert filler(5_000) == filler(5_000)
    assert filler(0) == ""


def test_adjust_chars_moves_towards_target_and_never_below_zero():
    assert adjust_chars(4_000, measured_tokens=1_250, target_tokens=1_000) == 3_000
    assert adjust_chars(100, measured_tokens=2_000, target_tokens=1_000) == 0


def test_body_switches_reasoning_off_so_tools_are_accepted():
    # gpt-6-luna rejects function tools in chat completions unless reasoning_effort is "none".
    assert body()["reasoning_effort"] == "none"
