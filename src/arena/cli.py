"""CLI:  python -m arena <command>

  markets   list + rank open markets (read-only, public)
  check     run the quality gate on a draft file
  submit    dry-run a draft (add --live only after human approval + env gates)
  research  build dry-run drafts from official sources (approved=false)
  limits    GET /limits (needs key; read-only)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from . import config, markets, quality, selector
from .research import Draft, DraftError


def _load_draft(path: str) -> Draft:
    with open(path) as f:
        return Draft.from_dict(json.load(f))


def cmd_markets(a, cfg) -> int:
    ms = markets.fetch_markets(cfg.markets_url) if not a.file else markets.parse_markets(json.load(open(a.file)))
    now = datetime.now(timezone.utc)
    ranked = selector.rank(ms, now, a.min_lead, a.sort)
    open_n = sum(1 for m in ms if m.status == "open")
    print(f"{len(ms)} markets, {open_n} open, {len(ranked)} eligible (odds 20-80%, evidence open, cutoff >= {a.min_lead}h away)")
    print(f"{'cutoff(UTC)':16} {'hrs':>6} {'yes':>5} {'pot$':>6} {'score':>6}  {'category':22} question / address")
    for r in ranked[: a.top]:
        m = r.market
        print(f"{m.cutoff_at:%m-%d %H:%M}Z    {r.hours_left:6.1f} {m.yes:5.2f} {m.judgement_left_usdc:6.2f} {r.score:6.1f}  "
              f"{m.category[:22]:22} {m.question[:70]}\n{'':63}{m.address}")
    return 0


def cmd_check(a, cfg) -> int:
    rep = quality.check(_load_draft(a.draft), check_links=a.links)
    for e in rep.errors:
        print("ERROR  ", e)
    for w in rep.warnings:
        print("WARNING", w)
    print("OK" if rep.ok else "FAILED")
    return 0 if rep.ok else 1


def cmd_submit(a, cfg) -> int:
    from .submit import submit

    o = submit(_load_draft(a.draft), cfg, live=a.live)
    print(f"[{o.mode}] {o.detail}")
    return 0 if o.mode != "blocked" else 2


def cmd_research(a, cfg) -> int:
    """Gather evidence from official sources and write DRY-RUN drafts (approved=false). No Delphi calls."""
    import os
    from .research import NOT_COVERED, REGISTRY, Http, research_market, write_index

    ms = markets.fetch_markets(cfg.markets_url) if not a.file else markets.parse_markets(json.load(open(a.file)))
    wanted = [x.lower() for x in (a.market or [])]
    now = datetime.now(timezone.utc)
    http, total = Http(), 0
    os.makedirs(a.out, exist_ok=True)
    for m in sorted(ms, key=lambda m: m.cutoff_at or now):
        k = m.address[:10].lower()
        if wanted and not any(m.address.lower().startswith(w) for w in wanted):
            continue
        if not wanted and (k not in REGISTRY and k not in NOT_COVERED):
            continue
        h = m.hours_to_cutoff(now)
        if not wanted and (m.status != "open" or not m.evidence_open or h is None or h < a.min_lead):
            print(f"- {m.address[:10]} skipped: not open / cutoff in {h if h is None else round(h, 1)}h")
            continue
        drafts, notes = research_market(m, http, now)
        print(f"## {m.address[:10]} {m.question[:80]}  (cutoff {m.cutoff_at:%m-%d %H:%MZ})  -> {len(drafts)} draft(s)")
        for n in notes:
            print("   note:", n)
        for i, d in enumerate(drafts, 1):
            path = os.path.join(a.out, f"{m.address[:10]}_{i}.json")
            d.meta = {**d.meta, "question": m.question, "cutoff_utc": f"{m.cutoff_at:%Y-%m-%dT%H:%MZ}"}
            with open(path, "w") as f:
                json.dump(d.to_dict(), f, indent=2, ensure_ascii=False)
            print(f"   wrote {path} side={d.side} items={d.items} approved={d.approved} priority={d.meta.get('priority')} files={d.files}")
            total += 1
    idx = write_index(a.out)
    print(f"{total} draft(s) written to {a.out}/ (all approved=false); index {idx}")
    return 0


def cmd_limits(a, cfg) -> int:
    from .delphi_client import DelphiClient

    if not cfg.has_key:
        print("DELPHI_API_ACCESS_KEY not set (user must create a Mainnet key); nothing called.")
        return 1
    r = DelphiClient(cfg).get_limits()
    print(r.status_code, r.text[:1500])
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="arena", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("markets")
    m.add_argument("--top", type=int, default=25)
    m.add_argument("--sort", choices=["score", "cutoff"], default="score")
    m.add_argument("--min-lead", type=float, default=2.0, help="min hours before evidence cutoff")
    m.add_argument("--file", help="use a local markets.json instead of fetching")
    c = sp.add_parser("check"); c.add_argument("draft"); c.add_argument("--links", action="store_true", help="HEAD-check links (network)")
    s = sp.add_parser("submit"); s.add_argument("draft"); s.add_argument("--live", action="store_true", help="REAL submission (also needs ARENA_ALLOW_LIVE=1, key, approved draft)")
    r = sp.add_parser("research", help="build dry-run drafts from official sources (no Delphi calls)")
    r.add_argument("--market", action="append", help="address prefix (repeatable); default: every market with a collector")
    r.add_argument("--out", default="drafts")
    r.add_argument("--min-lead", type=float, default=2.0)
    r.add_argument("--file", help="local markets.json")
    sp.add_parser("limits")
    a = p.parse_args(argv)
    cfg = config.load()
    try:
        return {"markets": cmd_markets, "check": cmd_check, "submit": cmd_submit, "research": cmd_research, "limits": cmd_limits}[a.cmd](a, cfg)
    except (DraftError, json.JSONDecodeError, FileNotFoundError) as ex:
        print(f"ERROR: bad draft: {ex}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
