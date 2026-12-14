from fakes import record

from loadgen.report import bar_chart, render_markdown


def test_markdown_lists_every_run_and_its_verdicts():
    repetitions = {1: {"S1": [record()], "S3": [record()]}}
    text = render_markdown(repetitions, backends=[])
    assert "| S1 |" in text and "| S3 |" in text
    assert "V3" in text


def test_markdown_flags_a_skewed_pool():
    backends = [
        {"account": "x", "deployment": "load-s3", "status": "200", "requests": "90"},
        {"account": "y", "deployment": "load-s3", "status": "200", "requests": "10"},
    ]
    text = render_markdown({1: {"S3": [record()]}}, backends=backends)
    assert "load-s3: x 90, y 10 (skewed)" in text


def test_bar_chart_draws_one_bar_per_value():
    svg = bar_chart("Goodput", ["S1", "S3"], {"run 1": [150, 160], "run 2": [151, 161]})
    assert svg.startswith("<svg") and svg.count('class="bar"') == 4
    assert "Goodput" in svg


def test_goodput_uses_the_length_of_the_run():
    rows = [record(scheduled_s=200, prompt_tokens=2_700, completion_tokens=300)]
    text = render_markdown({0: {"S1": rows}}, backends=[], duration_s=300)
    assert "| 1,000 |" in text
