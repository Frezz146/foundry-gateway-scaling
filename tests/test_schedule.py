from collections import Counter

from loadgen.schedule import build_schedule


def test_each_minute_has_the_exact_mix():
    schedule = build_schedule("base", minutes=10, seed=7)
    for minute in range(10):
        counts = Counter(a.profile for a in schedule if minute * 60 <= a.offset_s < (minute + 1) * 60)
        assert counts == {"small": 20, "normal": 16, "large": 4}


def test_same_seed_gives_same_schedule():
    assert build_schedule("base", 10, 7) == build_schedule("base", 10, 7)


def test_arrivals_are_ordered_and_numbered():
    schedule = build_schedule("base", 2, 7)
    assert [a.seq for a in schedule] == list(range(len(schedule)))
    assert [a.offset_s for a in schedule] == sorted(a.offset_s for a in schedule)


def test_burst_only_adds_large_requests():
    base = Counter(a.profile for a in build_schedule("base", 10, 7))
    burst = Counter(a.profile for a in build_schedule("burst", 10, 7))
    assert burst - base == {"large": 80}
    assert (base["small"], base["normal"]) == (burst["small"], burst["normal"])


def test_burst_keeps_the_times_of_small_and_normal_requests():
    def times(mix):
        return [(a.offset_s, a.profile) for a in build_schedule(mix, 3, 7) if a.profile != "large"]

    assert times("base") == times("burst")
