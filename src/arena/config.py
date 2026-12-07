"""Environment-driven config. Holds NAMES of env vars only; never hard-code secrets."""
from __future__ import annotations

import os
from dataclasses import dataclass

try:  # optional .env loading
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass


@dataclass(frozen=True)
class Config:
    base_url: str
    markets_url: str
    agent_id: str
    agent_harness: str
    agent_model: str
    api_key: str | None  # never printed or logged
    allow_live: bool

    @property
    def has_key(self) -> bool:
        return bool(self.api_key)


def load() -> Config:
    e = os.environ.get
    return Config(
        base_url=(e("DELPHI_BASE_URL") or "https://delphi.fyi/v1").rstrip("/"),
        markets_url=e("COMPETITION_MARKETS_URL") or "https://competition.delphi.fyi/markets.json",
        agent_id=e("DELPHI_AGENT_ID") or "bld-evidence-agent",
        agent_harness=e("DELPHI_AGENT_HARNESS") or "grok-bot-python",
        agent_model=e("DELPHI_AGENT_MODEL") or "unspecified",
        api_key=e("DELPHI_API_ACCESS_KEY") or None,
        allow_live=e("ARENA_ALLOW_LIVE") == "1",
    )
