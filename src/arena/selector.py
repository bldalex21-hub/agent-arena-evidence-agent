"""Stage 2 - market selection / prioritisation (pure functions, no network).

Why: earlier evidence earns more (one submission takes <= half of what's left of the
judgment pot) and every market has its own evidence cutoff. We also need >= 10 judged
submissions on >= 3 markets, so spread, and take the soonest-closing markets first.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .markets import Market

# Categories where the answer hangs on a primary record an agent can read directly.
# (Slugs seen in markets.json; refine as new ones appear.)
READABLE_BONUS = {"official_statistics": 1.3, "weather_energy_crops": 1.2, "votes_government": 1.2}


@dataclass(frozen=True)
class Ranked:
    market: Market
    score: float
    hours_left: float


def eligible(m: Market, now: datetime, min_lead_h: float = 2.0, lo: float = 0.2, hi: float = 0.8) -> bool:
    h = m.hours_to_cutoff(now)
    return (
        m.status == "open"
        and m.evidence_open
        and h is not None
        and h >= min_lead_h
        and lo <= m.yes <= hi
        and m.judgement_left_usdc > 0
    )


def score(m: Market, hours_left: float) -> float:
    """Evidence value x urgency. Higher = research it sooner."""
    balance = 1.0 - abs(m.yes - 0.5) * 2 * 0.5  # 1.0 at 50%, 0.7 at 20%/80%
    pot = m.judgement_left_usdc
    bonus = READABLE_BONUS.get(m.category, 1.0)
    urgency = 1.0 + 2.0 / max(hours_left, 1.0)  # boosts markets about to close
    return pot * balance * bonus * urgency


def rank(markets: list[Market], now: datetime | None = None, min_lead_h: float = 2.0,
         sort: str = "score") -> list[Ranked]:
    now = now or datetime.now(timezone.utc)
    out = []
    for m in markets:
        if eligible(m, now, min_lead_h):
            h = m.hours_to_cutoff(now)
            out.append(Ranked(m, score(m, h), h))
    key = (lambda r: r.hours_left) if sort == "cutoff" else (lambda r: -r.score)
    return sorted(out, key=key)
