# Architecture and build plan

Pipeline (each stage = one module in `src/arena/`; later stages never run unless earlier gates pass):

| # | Stage | Module | Network | Status |
|---|---|---|---|---|
| 1 | Market discovery | `markets.py` | public markets.json | **done, verified live** |
| 2 | Prioritise (cutoff + pot + odds + readable-source category) | `selector.py` | none | **done** |
| 3 | Evidence search / drafting | `research.py` (collectors + `./arena research`) | public official sources, no key | **done for 10 markets (10 drafts)**; extend per market type |
| 4 | Citation / quality gate | `quality.py` | link fetch (required on --live) | done: items<=3, note<=8000, side, source date, fetchable links, per-link quote check, files 10 MB total / 20 PDF pages, no steering phrases |
| 5 | Submission (dry-run default) | `submit.py`, `delphi_client.py` | Delphi API (gated) | done, mocked/untested live |
| 6 | Logging / dedupe memory | `store.py` | none | done (`logs/arena-log.jsonl`, git-ignored) |

CLI: `./arena markets [--sort cutoff] | check <draft> | submit <draft> [--live] | limits`.

## Safety design (non-negotiable)
- Default = dry-run; logs what *would* be sent. A real POST needs `--live` AND `ARENA_ALLOW_LIVE=1` AND `DELPHI_API_ACCESS_KEY` AND the draft's `"approved": true` AND a passing quality gate AND live `entry-state.canSubmit`.
- Never accepts terms, creates accounts/keys, signs, or touches private keys. Key only in env.
- Human approval gate on every draft (`approved` flag) — the operator decides whether to run fully automatic later.
- Every sent note is cited and real; never reuse text across markets; one claim per submission; never address the judge.

## Prioritisation logic
Earlier = more pot (a submission takes <= half of what's left) and cutoffs are staggered, so: filter `status=open`, `evidenceOpen`, odds 20-80%, cutoff >= 2h away, pot left > 0; score = pot_left x odds-balance x category bonus x urgency(1 + 2/hours_left). `--sort cutoff` gives pure deadline order. Snapshot (6 Dec): 55 eligible; cutoffs (Bucharest) by day: 7 Dec 11, 8 Dec 23, 9 Dec 7, 10 Dec 13, 11 Dec 1 (it's the same set that closes tonight/tomorrow first).

## Milestones (Bucharest time)
| When | Milestone | Needs |
|---|---|---|
| Sun 6 Dec eve | Scaffold + discovery (done). **User unblock**: Delphi account, DoraHacks registration with Delphi wallet, Mainnet API key as env var, read + accept terms | the operator (human-only) |
| Sun 6 Dec night | Dry-run research on the **7 Dec** cutoffs (Canada by-elections cut off 7 Dec 04:30 - likely too late unless key arrives tonight; VerfGH NRW 12:00, China PPI 14:00). Draft + `check`. After key: `limits`, `entry-state`, first approved live submissions | key, approval |
| Mon 7 Dec | **Qualification sprint**: >= 10 judged submissions across >= 3 markets, using 3-4 distinct fact types (official data calc, local-language, tracker/docket). Review verdicts + `zeroPayReason`; stop categories that earn 0 (avoid Restricted tier) | key |
| Tue 8 - Wed 9 Dec | Research stage (M3): semi-automatic `find_evidence` (fetch resolution `dataSources`, compute thresholds, draft note). Daily `markets` refresh for new listings; poll results; backoff on 429 | - |
| Thu 10 Dec | Last big batch before final cutoffs (latest Dec 11 01:59); use remaining slots only for NEW facts (3/market) | - |
| Fri 11 Dec | Cutoffs mostly passed; submit feedback/bug reports (5 x $250), final README/writeup, repo cleanup. Competition hard-closes 19:00 | - |
| 16 Dec | Winners; KYC if placed | the operator |

## Build order (next steps)
1. (M2, today) Result poller + `limits`/`entry-state` CLI wrappers, `list` for dedupe vs server state (needs key; test with mocked responses).
2. (M3) Per-category research helpers for readable primary data: PEGELONLINE/weather gauges, official stats release calendars, election result feeds, court dockets, gazettes. Each helper returns a Draft with inputs + working.
3. (M3) LLM drafting step constrained by the note template (fact+date / source / bearing on criteria / working) with no-judge-steering lint.
4. (M4) Attachment support (screenshot/PDF of unfetchable pages with URL+date) + link fetchability pre-check.
5. (M4) Feedback sender (feedback endpoint documented in `reference/feedback.md`) for bounty reports.

## Risks
Racing on public feeds yields duplicates (zero pay); wrong side hedging nets out; judge can't fetch X/Reddit; Restricted tier from low yield; deliverable on DoraHacks unknown; ~1k competitors already ahead.

## Status after milestone 2 (6 Dec 2026, ~20:10 Bucharest)
- 10 dry-run drafts across 8 markets (local `drafts/INDEX.md`, not published), all `approved:false`, all pass `./arena check --links`. Live-API drafts carry a dated snapshot; INDEX has a high/med/low priority column (PPI, wheat, Elexon first). They use only public official sources (NBS, Elexon, REE + BOE, PEGELONLINE, NOAA/NWS NWPS, aviationweather.gov, USDA WASDE, ABARES, TN reporting BCBA).
- Cutoffs (Bucharest): Moscow 7 Dec 10:00; Elexon/PPI/Spain 7 Dec 14:00; Kaub/St. Louis/Vicksburg 8 Dec 14:00; WASDE AU/AR 9 Dec 19:00. Data are time-sensitive: **re-run `./arena research` right before approving** (numbers, issue times and forecasts change; a collector skips a market whose numbers stop being decisive).
- Deliberately not drafted: VerfGH NRW, Canadian by-elections, Central Park (forecast min == line). Honest limit: several drafts restate public official feeds with a computation; the forecaster may already know them (risk: accepted but 0 reward / duplicate).
- Ideas not built yet: Wikipedia article-count growth (needs a redirect-excluding growth estimate), Warsaw/other METAR (no official forecast reaches the target time), INEGI/Fipe inflation, EIA storage, Swiss Federal Council / Bundestag / Senate procedure facts, REE day-ahead *forecasted* demand for 8 Dec once published (the REData API has a 'Forecasted' series).

## Next milestones
1. (M3) Key arrives -> `./arena limits`, entry-state check per draft, first approved live submissions in cutoff order; then result poller + `GET /submissions` reconcile into the log.
2. (M3) More collectors for markets cutting off 8-10 Dec (INEGI CPI, Fipe, EIA, Swiss/Bundestag/Senate scheduling records, Kilauea HVO, Parana INA).
3. (M4) Refresh loop: re-run `research` daily for newly listed markets; keep max 3 distinct facts per market.
