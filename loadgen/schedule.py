"""Deterministic open-loop arrival schedule shared by every run."""

import random
from dataclasses import dataclass

MIXES = {
    "base": {"small": 20, "normal": 16, "large": 4},
    "burst": {"small": 20, "normal": 16, "large": 12},
}


@dataclass(frozen=True)
class Arrival:
    offset_s: float
    profile: str
    seq: int


def build_schedule(mix: str, minutes: int, seed: int) -> list[Arrival]:
    """Return the requests of a run with an exact number per profile in every minute."""
    arrivals = []
    for minute in range(minutes):
        for profile, count in MIXES[mix].items():
            # One generator per profile, so changing the large rate does not move the other requests.
            rng = random.Random(f"{seed}-{minute}-{profile}")
            arrivals += [(minute * 60 + rng.random() * 60, profile) for _ in range(count)]
    return [Arrival(offset, profile, seq) for seq, (offset, profile) in enumerate(sorted(arrivals))]
