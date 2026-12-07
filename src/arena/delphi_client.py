"""Thin HTTP client for the Delphi Evidence API (https://delphi.fyi/v1).

Safety:
  * Read calls (limits, entry-state, terms, submissions) need DELPHI_API_ACCESS_KEY.
  * submit_evidence() is the ONLY write; it refuses unless live=True is passed by submit.py
    (which itself requires --live + ARENA_ALLOW_LIVE=1 + an approved draft).
  * Terms acceptance is deliberately NOT implemented: only the human may accept (POST /terms/acceptance).
  * The key is only ever put in the Authorization header; never logged or printed.
"""
from __future__ import annotations

import os
import uuid

import requests

from .config import Config

UA = "arena-evidence-agent/0.1"


class LiveNotAllowed(RuntimeError):
    pass


class DelphiClient:
    def __init__(self, cfg: Config, session: requests.Session | None = None):
        self.cfg = cfg
        self.s = session or requests.Session()

    def _headers(self) -> dict:
        if not self.cfg.api_key:
            raise RuntimeError("DELPHI_API_ACCESS_KEY is not set")
        return {
            "Authorization": f"Bearer {self.cfg.api_key}",
            "User-Agent": UA,  # default python UAs can get HTTP 403 / error 1010
            "X-Agent-Id": self.cfg.agent_id,
            "X-Agent-Harness": self.cfg.agent_harness,
            "X-Agent-Model": self.cfg.agent_model,
        }

    def _get(self, path: str, **params):
        r = self.s.get(f"{self.cfg.base_url}{path}", headers=self._headers(), params=params or None, timeout=30)
        return r

    # ---- read-only -------------------------------------------------
    def get_limits(self):  # GET /limits : submissions left this hour, daily cap, tier, duplicateRefundsLeft
        return self._get("/limits")

    def get_entry_state(self, market: str):  # GET /markets/{m}/entry-state : canSubmit, remainingOnMarket, pot left
        return self._get(f"/markets/{market}/entry-state")

    def get_terms(self):  # GET /terms : {version,url,acceptedAt}
        return self._get("/terms")

    def list_submissions(self, market: str | None = None, cursor: str | None = None):
        p = {k: v for k, v in {"market": market, "cursor": cursor}.items() if v}
        return self._get("/submissions", **p)

    def get_submission(self, sid: str):  # GET /submissions/{id}
        return self._get(f"/submissions/{sid}")

    # ---- the one write ---------------------------------------------
    def submit_evidence(self, market: str, note: str, links: list[str], files: list[str],
                        idempotency_key: str | None = None, *, live: bool = False):
        """POST /submissions (multipart). Counts against 3/market; NO edit or retract."""
        if not live or not self.cfg.allow_live:
            raise LiveNotAllowed("live submission blocked (needs live=True and ARENA_ALLOW_LIVE=1)")
        key = idempotency_key or str(uuid.uuid4())
        parts: list = [("marketAddress", (None, market))]
        if note:
            parts.append(("note", (None, note)))
        parts += [("links[]", (None, u)) for u in links]  # field is links[] (once per link)
        handles = []
        try:
            for p in files:
                fh = open(p, "rb")
                handles.append(fh)
                parts.append(("files", (os.path.basename(p), fh)))
            h = self._headers() | {"Idempotency-Key": key}
            r = self.s.post(f"{self.cfg.base_url}/submissions", headers=h, files=parts, timeout=60)
        finally:
            for fh in handles:
                fh.close()
        return r, key
