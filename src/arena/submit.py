"""Stage 5 - submission. DRY-RUN BY DEFAULT.

A real POST happens only if ALL are true:
  1. --live flag passed
  2. env ARENA_ALLOW_LIVE=1
  3. env DELPHI_API_ACCESS_KEY set
  4. draft has "approved": true (human sign-off)
  5. quality gate passes WITH link fetch check (the judge fetches each link once)
  6. this exact draft was not already really submitted; < 3 distinct drafts sent to that market
  7. live entry-state says canSubmit
Anything else => logs what WOULD be sent and returns without touching Delphi.

Retries: the Idempotency-Key is derived from the draft fingerprint, so a retry after a timeout re-uses the
same key and the server returns the first answer instead of burning another slot. An `attempt` event
is logged BEFORE the POST; timeouts/exceptions are logged as `attempt_error`.
"""
from __future__ import annotations

from dataclasses import dataclass

import requests

from . import quality, store
from .config import Config
from .delphi_client import DelphiClient
from .research import Draft


@dataclass
class Outcome:
    mode: str  # dry_run | blocked | submitted | error
    detail: str
    fingerprint: str = ""
    response_status: int | None = None
    idempotency_key: str = ""


def submit(d: Draft, cfg: Config, live: bool = False, client: DelphiClient | None = None,
           log_path: str | None = None, fetch=None) -> Outcome:
    fp = store.fingerprint(d.market_address, d.note, d.links, d.files)
    key = store.idempotency_key(fp)
    rep = quality.check(d, check_links=live, fetch=fetch)
    if not rep.ok:
        store.append("blocked", log_path, fingerprint=fp, market=d.market_address, errors=rep.errors)
        return Outcome("blocked", "quality gate: " + "; ".join(rep.errors), fp, idempotency_key=key)
    if store.seen(fp, log_path):
        return Outcome("blocked", "this exact draft was already submitted (would burn a slot as duplicate)", fp, idempotency_key=key)
    if store.market_count(d.market_address, log_path, exclude_fp=fp, include_attempts=True) >= 3:
        return Outcome("blocked", "already 3 local submissions/attempts on this market", fp, idempotency_key=key)

    if not live:
        store.append("dry_run", log_path, fingerprint=fp, market=d.market_address, side=d.side, note=d.note,
                     links=d.links, files=d.files, warnings=rep.warnings)
        return Outcome("dry_run", "DRY-RUN: nothing sent. warnings=" + "; ".join(rep.warnings or ["none"]), fp, idempotency_key=key)

    # ---- live path: every gate must pass ----
    if not cfg.allow_live:
        return Outcome("blocked", "--live given but ARENA_ALLOW_LIVE != 1", fp, idempotency_key=key)
    if not cfg.has_key:
        return Outcome("blocked", "--live given but DELPHI_API_ACCESS_KEY not set", fp, idempotency_key=key)
    if not d.approved:
        return Outcome("blocked", "draft not approved (set \"approved\": true after human review)", fp, idempotency_key=key)
    client = client or DelphiClient(cfg)
    es = client.get_entry_state(d.market_address)
    if es.status_code != 200 or not _json(es).get("canSubmit"):
        return Outcome("blocked", f"entry-state: {es.status_code} {es.text[:200]}", fp, es.status_code, key)

    retry = any(r.get("event") == "attempt" and r.get("fingerprint") == fp for r in store.read(log_path))
    store.append("attempt", log_path, fingerprint=fp, market=d.market_address, idempotency_key=key, retry=retry)
    try:
        resp, _ = client.submit_evidence(d.market_address, d.note, d.links, d.files, idempotency_key=key, live=True)
    except requests.RequestException as ex:  # timeout etc.: it MAY have landed; resend re-uses the same key
        store.append("attempt_error", log_path, fingerprint=fp, market=d.market_address, idempotency_key=key,
                     error=f"{type(ex).__name__}: {ex}"[:300])
        return Outcome("error", f"{type(ex).__name__}: unknown whether it landed; re-run the same command (same Idempotency-Key {key})", fp, None, key)

    body = _json(resp)
    if resp.status_code in (200, 202):  # got an id (queued, or saved as rejected): a slot is used
        store.append("submitted", log_path, fingerprint=fp, market=d.market_address, side=d.side,
                     status=resp.status_code, submission_id=body.get("id"), result_status=body.get("status"),
                     idempotency_key=key, unparsed=not body)
        return Outcome("submitted", f"HTTP {resp.status_code} id={body.get('id')} status={body.get('status')} (key {key})", fp, resp.status_code, key)
    store.append("attempt_error", log_path, fingerprint=fp, market=d.market_address, idempotency_key=key,
                 status=resp.status_code, error=str(body.get("error", resp.text[:200]))[:300])
    return Outcome("error", f"HTTP {resp.status_code}: nothing saved by server (usually no slot used)", fp, resp.status_code, key)


def _json(resp) -> dict:
    """Never trust a body to be JSON (a 200 can be an HTML firewall page)."""
    try:
        j = resp.json()
    except ValueError:
        return {}
    return j if isinstance(j, dict) else {}
