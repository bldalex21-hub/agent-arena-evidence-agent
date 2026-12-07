"""Stage 1 - market discovery. READ-ONLY, public, no key needed.

Source: https://competition.delphi.fyi/markets.json (list of market cards).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import requests

UA = "arena-evidence-agent/0.1 (+read-only market list)"
USDC = 1_000_000  # pots are strings in USDC.e base units (6 decimals)


def _ts(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


@dataclass(frozen=True)
class Market:
    address: str
    question: str
    category: str
    status: str
    yes: float
    closes_at: datetime | None
    cutoff_at: datetime | None
    evidence_open: bool
    judgement_pot_usdc: float
    judgement_left_usdc: float
    settlement_pot_usdc: float
    resolution_criteria: str
    data_sources: tuple[str, ...]
    url: str

    def hours_to_cutoff(self, now: datetime | None = None) -> float | None:
        if not self.cutoff_at:
            return None
        now = now or datetime.now(timezone.utc)
        return (self.cutoff_at - now).total_seconds() / 3600


def parse_market(d: dict) -> Market:
    pots = d.get("pots") or {}
    left = d.get("potsRemaining") or {}
    jp = float(pots.get("judgement") or 0) / USDC
    return Market(
        address=d["address"],
        question=d.get("question", ""),
        category=d.get("category", ""),
        status=d.get("status", ""),
        yes=float((d.get("odds") or {}).get("yes", 0.5)),
        closes_at=_ts(d.get("closesAt")),
        cutoff_at=_ts(d.get("evidenceCutoffAt")),
        evidence_open=bool(d.get("evidenceOpen")),
        judgement_pot_usdc=jp,
        judgement_left_usdc=float(left.get("judgement", pots.get("judgement") or 0)) / USDC,
        settlement_pot_usdc=float(pots.get("settlement") or 0) / USDC,
        resolution_criteria=d.get("resolutionCriteria", ""),
        data_sources=tuple(d.get("dataSources") or ()),
        url=d.get("delphiUrl", ""),
    )


def parse_markets(body) -> list[Market]:
    items = body if isinstance(body, list) else body.get("markets", [])
    return [parse_market(x) for x in items]


def fetch_markets(url: str, timeout: float = 30) -> list[Market]:
    r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout)
    r.raise_for_status()
    return parse_markets(r.json())
