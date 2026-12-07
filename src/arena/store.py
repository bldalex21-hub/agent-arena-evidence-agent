"""Stage 6 - local JSONL logging / dedupe memory. Never logs the API key."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

LOG = os.environ.get("ARENA_LOG", "logs/arena-log.jsonl")


def _file_sig(path: str) -> str:
    """name + content hash, so changing an attachment changes the fingerprint."""
    try:
        with open(path, "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest()[:16]
    except OSError:
        h = "missing"
    return f"{os.path.basename(path)}:{h}"


def fingerprint(market: str, note: str, links: list[str], files: list[str] | None = None) -> str:
    sigs = "|".join(_file_sig(p) for p in (files or []))
    raw = f"{market.lower()}|{note.strip()}|{'|'.join(links)}|{sigs}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def idempotency_key(fp: str) -> str:
    """Deterministic: a retry of the same draft re-uses the same key (server returns the first answer)."""
    return f"arena-{fp}"


def append(event: str, path: str | None = None, **fields) -> dict:
    path = path or LOG
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
    with open(path, "a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def read(path: str | None = None) -> list[dict]:
    path = path or LOG
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(x) for x in f if x.strip()]


def seen(fp: str, path: str | None = None) -> bool:
    """True only if this exact draft was really submitted. Dry-runs never block anything."""
    return any(r.get("fingerprint") == fp and r.get("event") == "submitted" for r in read(path))


def market_count(market: str, path: str | None = None, exclude_fp: str | None = None,
                 include_attempts: bool = False) -> int:
    """Our own count of DISTINCT drafts really sent to a market (3 max; a resend burns a slot).
    include_attempts also counts POSTs whose outcome we never saw (timeout: it may have landed)."""
    events = ("submitted", "attempt") if include_attempts else ("submitted",)
    fps = {r.get("fingerprint") for r in read(path)
           if r.get("event") in events and r.get("market", "").lower() == market.lower()}
    fps.discard(exclude_fp)
    return len(fps)
