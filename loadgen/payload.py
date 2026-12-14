"""Chat completion requests in three sizes with synthetic content."""

import functools
import random

from loadgen.content import INSTRUCTIONS, TOOLS

TARGET_TOKENS = {"small": 1_000, "normal": 5_000, "large": 30_000}
# The gateway routes on the request length in characters, between the normal and the large profile.
SIZE_THRESHOLD_CHARS = 60_000
MAX_COMPLETION_TOKENS = 200
# Measured on gpt-6-luna for the generated order history.
CHARS_PER_TOKEN = 2.5

_ITEMS = ["desk lamp", "office chair", "monitor arm", "water bottle", "backpack", "keyboard", "headset"]
_STATES = ["delivered", "in transit", "returned", "packed"]


@functools.lru_cache(maxsize=32)
def filler(chars: int) -> str:
    """Return exactly `chars` characters of invented order history, always the same text."""
    rng = random.Random("filler")
    lines, length = [], 0
    while length < chars:
        line = (
            f"Order A-{rng.randint(1000, 9999)}: {rng.choice(_ITEMS)}, {rng.randint(5, 180)} EUR, "
            f"{rng.choice(_STATES)} on 2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}.\n"
        )
        lines.append(line)
        length += len(line)
    return "".join(lines)[:chars]


def build_body(profile: str, model: str, run_id: str, seq: int, filler_chars: dict[str, int]) -> dict:
    return {
        "model": model,
        "max_completion_tokens": MAX_COMPLETION_TOKENS,
        "reasoning_effort": "none",  # required for function tools in chat completions
        "messages": [
            # The unique start keeps prompt caching from shortening later requests.
            {"role": "system", "content": f"Request {run_id}-{seq}.\n{INSTRUCTIONS}"},
            {
                "role": "user",
                "content": f"My order history:\n{filler(filler_chars[profile])}\n"
                "The lamp from order A-1001 arrived broken. What can you refund?",
            },
        ],
        "tools": TOOLS,
    }


def adjust_chars(filler_chars: int, measured_tokens: int, target_tokens: int) -> int:
    """Move the filler length towards the token target."""
    return max(0, filler_chars + round((target_tokens - measured_tokens) * CHARS_PER_TOKEN))
