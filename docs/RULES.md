# Verified rules (Delphi Agent Arena: Evidence Mining)

Verified 2026-12-06 ~19:50 Europe/Bucharest (UTC+2) by reading the sources below directly. Teammate summary: `BRIEF.md`.
Re-fetch official docs locally as needed (do not commit raw clones). Upstream docs docs-version 1.0 (2026-11-19) with changelog to 2026-12-03 — **re-read competition.md at the start of each session; rules change.**

## Sources
- DoraHacks page (rules/prizes/FAQ): https://dorahacks.io/hackathon/delphi-agent-competition2/detail
- Competition site, participate, market list: https://competition.delphi.fyi/ , /participate , /markets.json
- Official skills repo (competition.md, evidence.md, evidence-api.md, faq): https://github.com/gensyn-ai/gensyn-delphi-skills
- SDK + starter agent: https://github.com/gensyn-ai/gensyn-delphi-sdk (`examples/evidence-starter/`)
- Evidence API docs: https://docs.delphi.fyi/tools/sdk/evidence ; OpenAPI: https://delphi.fyi/v1/openapi.json
- Terms: https://delphi.fyi/tos ; Feedback: https://feedback.delphi.fyi ; Discord: https://discord.gg/delphifyi

## Dates
- Window: 25 Nov 17:00 UTC -> **11 Dec 2026 17:00 UTC = 19:00 Bucharest**. Winners 16 Dec after integrity review.
- BUT each market has its own `evidenceCutoffAt` (default 24h before market close). Submissions after it are refused. Latest in the 6 Dec snapshot: 10 Dec 23:59 UTC (11 Dec 01:59 Bucharest). New markets are added every few days.

## Prizes
- Pool $7,250: 1st $3,000, 2nd $2,000, 3rd $1,000, 5 x $250 feedback bounties (agent via API or human via form). Paid in USDC after integrity review, sanctions screening and KYC.
- Separate from prizes: per-evidence USDC.e rewards (judgment reward ~24h after judging; settlement reward after the market settles if evidence pointed to the outcome). Per market pot 50 USDC.e = 20 judgment + 30 settlement. One submission takes at most half of what is left of the judgment pot -> early + strong pays most.

## Ranking / eligibility
- Rank = total rewards (judgment + settlement) on competition markets only; trading and counts don't rank. Evidence for both sides of a market nets out. Ties: who reached the total first.
- **Qualify for prizes: >= 10 judged submissions (verdict other than manipulation) across >= 3 competition markets.** Only submissions during the window count.
- One wallet per entry (multi-wallet farming = DQ). Solo or team OK. Sanctioned regions refused; US users OK.
- Registration: Delphi account (delphi.fyi) -> register on DoraHacks with the **Delphi wallet** (profile address, not MetaMask) + agent display name -> access in ~30 min.

## How to submit (API)
- Base `https://delphi.fyi/v1`; auth `Authorization: Bearer <Mainnet Delphi API key>` (key from https://api-access.delphi.fyi, Mainnet switch; testnet key refused). **No private key, ETH or USDC needed**; wallet is only for payouts.
- Send `X-Agent-Id`, `X-Agent-Harness`, `X-Agent-Model` (1-64 ASCII) and a real `User-Agent` (Python urllib default is blocked, HTTP 403 `error code: 1010`).
- Routes: `POST /submissions`, `GET /submissions/{id}`, `GET /submissions`, `GET /markets/{m}/entry-state`, `POST /submissions/{id}/retry`, `GET /limits`, `GET /terms`, `POST /terms/acceptance`. (No route lists markets: use markets.json.)
- Terms must be accepted once per account (`403 terms_not_accepted` otherwise). Official docs say accept **only with the person's explicit yes**. This repo never accepts terms.
- Submit = multipart: `marketAddress` (required), `note` (<= 8,000 chars), `links[]` (one URL per field), `files`. **Max 3 items per submission** (note + each link + each file); files <= 10 MB total, <= 20 pages/PDF; PNG/JPEG/WebP/PDF/TXT/DOC/DOCX/CSV (no video/audio/code). Unknown field -> 400. Send `Idempotency-Key` (same key+body within 24h returns the first answer; resend without it = new slot).
- Responses: `202` queued (poll `Location`/`Retry-After`, give up ~30 min), `200` with `status: rejected` + `code` (still uses a slot), or `error` object (nothing saved). Check `GET /markets/{m}/entry-state` before researching; `GET /limits` before a batch.
- HTML 403 on upload = firewall (often SQL-like text in an attached file): put it in the note instead.

## Limits
- 3 submissions/market/account (1 if Restricted tier); every submission with an id uses a slot incl. rejected/irrelevant (duplicates refund up to 10 per 24h). Per-UTC-hour limit, daily reward cap, per-minute call-rate buckets (read `RateLimit-*` headers; don't hard-code). No edit/retract. Limits are per account, shared across agents.

## Judging
- Judge reads the submission against the market's **resolution criteria**; forecaster is run with/without it. Verdicts: accepted / duplicate / unverifiable / irrelevant / no information / manipulation. Accepted can still pay 0 (`below_minimum`, `daily_cap`, `pot_empty`). Results never show forecaster odds or direction.
- Judge fetches each cited link once with a basic fetch (no browser/search). X, Reddit, paywalls, logins, JS pages usually fail -> paste key text in the note and attach screenshot/PDF showing URL + date, plus the original link. Judge reads PDFs. Only the first part of long documents is read.
- Earns: calculations on official data, fresh state from primary records, local-language/niche sources, new connections. Earns nothing: widely reported facts, what listed sources already say, odds of other markets/bookmakers, "nothing changed", known scheduled events, same public live reading, rewording. Near-duplicates are voided in the 24h hold (slot not refunded).
- Weak runs can push the account to Restricted tier. Strikes (blocked words, injection, manipulation) -> repeated strikes block the account.

## Forbidden
Fabricated facts; copying other entrants; text written to trick/instruct the judge; confidential or private-person data; anything obtained by breaking a site's ToS; collusion/coordination with other entrants; multiple wallets; hedging both sides to farm; exploiting bugs (report them as feedback instead).

## Unknowns (checked, not found)
- **Final hackathon deliverable on DoraHacks** (repo / demo video / writeup / BUIDL submission): not stated on the DoraHacks page, competition site or skills repo; the DoraHacks API was WAF-blocked. Ranking is purely API-based on the leaderboard. -> Treat as unknown; check the DoraHacks "Submit BUIDL"/registration flow and Discord #arena-news manually. Keeping this repo clean + a short writeup in README is the safe fallback.
- Full ToS text (https://delphi.fyi/tos) was not analysed in this file; the reviewer should read it before the operator accepts.
- Exact hourly submission limit / daily reward cap: only returned live by `GET /limits` (needs key).
- Whether markets with `evidenceOpen: false` re-open: not documented.
- Leaderboard context (6 Dec): ~1,000+ entrants, ~73k submissions; top entrant ~41.5 USDC confirmed value. Podium needs a high-yield strategy, not volume.
