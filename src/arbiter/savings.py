"""Token estimates and the counterfactual frontier cost.

Arbiter ships with no prices. Rates change, and a default would quietly go stale, so
the cost line stays ``None`` until you set your provider's current published rates in
``arbiter.toml`` (see ``arbiter.example.toml``). Token counts are always reported.
"""

from __future__ import annotations

import math
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


def estimate_tokens(text: str) -> int:
    """Rough estimate: about 4 characters per token for English and code."""
    return math.ceil(len(text) / 4) if text else 0


@dataclass(frozen=True)
class Rates:
    """US dollars per million tokens for the frontier model you would otherwise use."""

    model: str
    input_per_mtok: float
    output_per_mtok: float


def load_rates(path: str | os.PathLike[str] | None = None) -> Rates | None:
    candidate = Path(path or os.environ.get("ARBITER_CONFIG", "arbiter.toml"))
    if not candidate.is_file():
        return None
    with candidate.open("rb") as f:
        data = tomllib.load(f)
    frontier = data.get("frontier")
    if not frontier:
        return None
    return Rates(
        model=str(frontier["model"]),
        input_per_mtok=float(frontier["input_per_mtok"]),
        output_per_mtok=float(frontier["output_per_mtok"]),
    )


def frontier_cost(input_tokens: int, output_tokens: int, rates: Rates | None) -> float | None:
    """Estimated cost had the host's frontier model done this work. ``None`` if unpriced."""
    if rates is None:
        return None
    cost = (
        input_tokens / 1_000_000 * rates.input_per_mtok
        + output_tokens / 1_000_000 * rates.output_per_mtok
    )
    return round(cost, 6)
