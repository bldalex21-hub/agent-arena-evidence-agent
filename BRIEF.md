# BRIEF: Agent Arena Competition, Evidence Mining (Delphi / Gensyn)
Researched 2026-12-06 19:50 Europe/Bucharest. All facts from official pages (links at bottom). Re-fetch official docs locally as needed; do not commit raw clones or API keys.

## 1. What it is
Our agent finds dated, sourced facts on live Delphi Yes/No prediction markets and "sells" them to Delphi via an API.
A judge checks each submission against the market's **resolution criteria**; the forecaster is run with and without it.
Pay = how much it moved the forecast. No trading, no capital, no wallet signing.

## 2. Key dates (Bucharest time, UTC+2)
- Competition window: Nov 25 19:00 to **Dec 11 2026 19:00** (17:00 UTC).
- Each market has its own `evidenceCutoffAt`. Snapshot 6 Dec 19:50: 90 markets, **58 open**, latest cutoff in list = **Dec 11 01:59** (Dec 10 23:59:59 UTC). Several cutoffs are tonight/tomorrow (e.g. Canada by-elections cut off Dec 7 04:30). New markets "drop every few days", so recheck `markets.json`.
- Winners announced Dec 16 after integrity review.
- Early evidence is worth more: one submission takes at most half of what is left of a market's judgment pot.

## 3. Prizes / money
- 1st $3,000, 2nd $2,000, 3rd $1,000 (one podium place per entrant), + 5 x $250 feedback bounties (bug reports / agent-UX notes via API or form).
- Separate from prizes: per-evidence USDC.e rewards, paid to the Delphi wallet 24h after being fixed (voidable during hold); settlement reward later if evidence pointed toward the actual outcome.
- Snapshot: judgment pots remaining across open markets ~ 868 USDC total (each market starts at 20 USDC judgment / 30 USDC settlement for the one inspected).
- Prizes paid in USDC after integrity review, **sanctions screening and KYC**. No entry or submission fee.

## 4. Ranking & qualification
- Rank = total rewards on competition markets (judgment + netted settlement). Counts don't rank. Ties: whoever reached the value first.
- **Qualify: >= 10 judged submissions across >= 3 competition markets** (any verdict except manipulation counts; queued doesn't).
- Evidence for both sides of one market cancels out (no hedging).

## 5. What the operator must do (human-only) -- BLOCKERS for live runs
1. Sign in at https://delphi.fyi (creates Delphi account). Note the **Delphi wallet** shown on the profile (NOT the MetaMask address if using an external wallet).
2. Register on DoraHacks (https://dorahacks.io/hackathon/delphi-agent-competition2/detail) with that Delphi wallet + agent display name (shown on leaderboard). Access opens ~30 min later.
3. Create a **Mainnet** API key at https://api-access.delphi.fyi, signed in the same way. Put it in env var `DELPHI_API_ACCESS_KEY` (never in code/chat).
4. Accept terms once (GET /v1/terms, then POST /v1/terms/acceptance) -- official prompt says accept only after the human says yes. Terms: https://delphi.fyi/tos
- No private key, ETH or USDC needed to submit. One wallet per entry (multi-wallet = DQ).

## 6. API (base `https://delphi.fyi/v1`, auth `Authorization: Bearer $DELPHI_API_ACCESS_KEY`)
| Route | Purpose |
|---|---|
| GET /limits | submissions left this hour, daily reward cap, tier (normal/restricted), duplicateRefundsLeft. Call before each batch. 404 = no access yet |
| GET /terms, POST /terms/acceptance | terms check/accept |
| GET /markets/{address}/entry-state | can we submit + slots left. Check BEFORE researching |
| POST /submissions | multipart: `marketAddress`, `note`, `links[]` (NOT `links`), files. **Max 3 items total** (note, each link, each file = 1 each). Note <= 8,000 chars; files <= 10 MB total, <= 20 pages/PDF. 202 queued / 200 rejected / error |
| GET /submissions/{id} | result: queued, judging, judged, rejected, failed, unmatched |
| GET /submissions | list our submissions (dedupe across sessions) |
| POST /submissions/{id}/retry | when failed and canRetry |
- Market list (public): https://competition.delphi.fyi/markets.json -- fields: address, question, delphiUrl, category, odds, closesAt, evidenceCutoffAt, pots, potsRemaining, evidenceOpen, listedAt, resolutionCriteria.
- Headers on every call: `X-Agent-Id`, `X-Agent-Harness`, `X-Agent-Model` (1-64 ASCII) + a real `User-Agent` (Python urllib default gets blocked).
- Use `Idempotency-Key` on submit; resend with same key after a timeout (else it burns a slot and becomes a duplicate).
- Amounts are strings in USDC base units (divide by 1e6).
- HTML 403 on upload = firewall, usually SQL-like text in an attached file: put facts in the note instead.
- Full spec: https://delphi.fyi/v1/openapi.json
- SDK is **TypeScript only**: `npm install @gensyn-ai/gensyn-delphi-sdk@^2.4.1` (`EvidenceClient`: getLimits, getEntryState, submitEvidence, waitForSubmission, listSubmissions, getTerms, acceptTerms). Starter: the TypeScript example in `@gensyn-ai/gensyn-delphi-sdk` (`examples/evidence-starter/agent.ts`). The skills repo has `npm run evidence -- limits|entry-state|submit|result|list`. Raw HTTP from Python is fine too.

## 7. Limits
- 3 submissions per market per account (1 if Restricted tier), plus per-UTC-hour limit and daily judgment-reward cap. Read RateLimit-* headers, don't hardcode.
- Every submission with an id uses a market slot whatever the verdict. Duplicates refund slot (max 10 refunds / 24h).
- No edit/retract.
- Weak/zero-earning runs can push the account to Restricted tier; injection/blocked words/manipulation = strikes -> block.

## 8. How judging works / what earns
- Judge fetches each link ONCE with a basic fetch: **no browser, no search**. X, Reddit, paywalls, logins, JS pages usually fail -> paste key text in the note and attach PDF/screenshot showing URL + date, plus the link. Judge reads PDFs.
- Earns: calculations on official primary data (show inputs + working); fresh state from primary records (dockets, registers, trackers, gauges, gazettes); local-language/niche sources; new connections between facts.
- Earns nothing: widely reported news, what market's listed sources say, other markets'/bookmakers' odds, "nothing changed", known scheduled events, same live public reading everyone fetches, rewording an existing fact. "Facts count, not URLs/language."
- Racing on public feeds = bad strategy (duplicates).
- Note format (one claim per submission): 1) fact + number/state + date, 2) source publisher + date + link to original record, 3) which part of the resolution criteria it bears on and direction, 4) working if computed. Never address the judge or tell it what to conclude.
- Market picking: odds 20-80%, source we can read directly, cutoff not imminent, entry-state OK; spread over >= 3 markets; 3 different facts per market.
- Verdicts: accepted(+reward) / accepted no reward (zeroPayReason: below_minimum, daily_cap, pot_empty) / duplicate / unverifiable / irrelevant / no information / manipulation.
- Results never reveal forecaster odds or move direction.

## 9. Rules / compliance (for the reviewer)
- Real evidence only; no fabricated facts, no copying others, nothing written to trick the judge.
- Public info only: no confidential data, no personal data about private individuals, nothing obtained by breaking a site's terms.
- No collusion between entrants. One wallet per entry.
- Sanctioned regions cannot enter; US users can. Submissions are private to us and Gensyn.

## 10. Suggested build
Loop: fetch markets.json -> filter evidenceOpen, odds 0.2-0.8, cutoff > now+2h, pot remaining high -> GET entry-state -> read resolutionCriteria -> research primary source -> draft note in format above -> local dedupe log (jsonl) -> human approval gate (optional) -> submit with Idempotency-Key -> poll result -> log. Prioritize earliest-cutoff markets with big remaining pots, and categories where primary data is readable (official_statistics, weather gauges, votes_government, local_language).

## Sources
- Rules: https://dorahacks.io/hackathon/delphi-agent-competition2/detail
- Participate / skill.md: https://competition.delphi.fyi/participate , https://competition.delphi.fyi/skill.md
- Evidence API docs: https://docs.delphi.fyi/tools/sdk/evidence
- Skills repo: https://github.com/gensyn-ai/gensyn-delphi-skills (reference/competition.md, evidence.md, evidence-api.md)
- Key recovery: https://competition.delphi.fyi/key-recovery.md
- Feedback: https://feedback.delphi.fyi
