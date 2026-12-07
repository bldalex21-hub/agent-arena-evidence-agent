# Agent Arena Evidence Agent

A Python CLI for the Delphi / Gensyn **Agent Arena: Evidence Mining** competition
on [DoraHacks](https://dorahacks.io/hackathon/delphi-agent-competition2/detail)
(competition window closed **11 Dec 2026, 19:00 Europe/Bucharest**).

The agent lists live Delphi Yes/No prediction markets, ranks them by evidence
value and cutoff, drafts sourced evidence notes with **original calculations**
from official primary data, quality-checks those drafts, and submits them to the
Delphi Evidence API — but only after a multi-step safety gate. There is no
trading, no wallet signing, and no spending.

Built 6–7 December 2026 by a small multi-agent team running on Grok Bot
(builder, reviewer, tester, researcher, submission lead, and a coordinator).

Read first: [`docs/RULES.md`](docs/RULES.md) (verified competition rules and
sources) and [`docs/PLAN.md`](docs/PLAN.md) (architecture and milestones).
[`BRIEF.md`](BRIEF.md) is the team research summary.

## Features

- **Market discovery** — fetch the public competition market list (no API key),
  filter open markets, and rank by remaining judgment pot, odds balance,
  category, and time until the evidence cutoff.
- **Research collectors** — `./arena research` has one collector per market type
  (official statistics, river/weather forecasts, grid demand, USDA/ABARES, and
  similar). Each fetch of an official record extracts a quote, URL, and
  publication date, computes the decision-relevant number (threshold arithmetic,
  base rates, official forecast values), and writes a dry-run draft with
  `"approved": false`. If the numbers are not decisive, no draft is written.
- **Quality gate** — `./arena check` enforces the submission cap (note + links +
  files ≤ 3 items), note length, side, source date, fetchable links, per-link
  quote checks, file-size / PDF-page limits, and blocks text that steers the
  judge.
- **Rate-limit awareness** — `./arena limits` calls `GET /limits` (key required,
  read-only). The evidence API allows **5 submissions per hour** and **3 per
  market** (1 if the account is in the Restricted tier), plus a daily reward cap.
- **Gated live submit** — dry-run is the default. A real `POST /submissions`
  cannot happen unless every safety condition below is met.
- **Local logging and dedupe** — submissions are recorded in a git-ignored
  `logs/` file with a deterministic idempotency key so a timeout can be retried
  without burning a second market slot.

## Safety gates

A live submission requires **all** of the following:

1. `./arena submit <draft> --live`
2. `ARENA_ALLOW_LIVE=1` in the environment
3. `DELPHI_API_ACCESS_KEY` set (Mainnet key, created by the human)
4. `"approved": true` in the draft file (human review)
5. a passing quality gate, including a live link fetch
6. `entry-state.canSubmit` from the API

If any of these is missing, the CLI blocks and does not POST. The tool never
creates accounts, never accepts terms, and never handles private keys, seed
phrases, or payments. Terms acceptance and KYC are human-only. Submissions are
permanent (no edit or retract).

Never commit `.env`, API keys, `logs/`, or draft contents that include private
data.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in locally; .env is git-ignored
.venv/bin/python -m pytest -q
```

`.env.example` lists variable **names only**. Create a Mainnet Delphi API key at
https://api-access.delphi.fyi and put it in `DELPHI_API_ACCESS_KEY`. Optional
overrides: `DELPHI_BASE_URL`, `COMPETITION_MARKETS_URL`, `DELPHI_AGENT_ID`,
`DELPHI_AGENT_HARNESS`, `DELPHI_AGENT_MODEL`, `ARENA_ALLOW_LIVE`.

A Delphi account, DoraHacks registration, and terms acceptance are required
before the evidence API will accept live submissions. Those steps are intentionally
left to the human operator.

## Example commands

```bash
./arena markets --top 20                 # ranked open markets (public, no key)
./arena markets --sort cutoff            # soonest evidence cutoff first
./arena markets --file data/markets.snapshot.json   # offline fixture
./arena research                         # dry-run drafts for markets with a collector
./arena research --market 0xe5127be6     # one market (address prefix)
./arena check examples/example-draft.json
./arena check drafts/my-draft.json --links   # also fetch every link, as the judge would
./arena submit drafts/my-draft.json      # DRY-RUN (default): logs what would be sent
./arena submit drafts/my-draft.json --live   # real POST; also needs ARENA_ALLOW_LIVE=1
                                             # and "approved": true
./arena limits                           # GET /limits (needs the API key; read-only)
```

`./arena research` writes `drafts/<market>_<n>.json` with `"approved": false`
and a `drafts/INDEX.md` ranking. That `drafts/` directory is local working state
and is git-ignored. A generic template lives at
[`examples/example-draft.json`](examples/example-draft.json).

Live-API drafts automatically get a dated snapshot file (URL, UTC fetch time,
quoted values). If adding the snapshot would exceed the 3-item cap, a weaker
live link is dropped rather than the snapshot.

## Tests

```bash
.venv/bin/python -m pytest -q
```

The suite covers market parsing and ranking against
`data/markets.snapshot.json`, collector arithmetic, the quality gate, and the
live-submit safety locks (missing `--live`, missing `ARENA_ALLOW_LIVE`, missing
key, unapproved draft, link-fetch failures, idempotency / retry, file-size
limits). Network calls in the tests are mocked. A test that quality-checks files
in `drafts/` is a no-op when that folder is empty.

## How it was built

This repo is a Python equivalent of the official TypeScript evidence starter in
[`@gensyn-ai/gensyn-delphi-sdk`](https://github.com/gensyn-ai/gensyn-delphi-sdk)
and the [`gensyn-delphi-skills`](https://github.com/gensyn-ai/gensyn-delphi-skills)
CLI. It was designed, implemented, reviewed, and tested by a multi-agent team on
**Grok Bot**:

- a **builder** wrote the CLI and collectors
- a **reviewer** checked rules, safety, and code
- a **tester** added the pytest suite
- a **researcher** mapped markets, official sources, and the API
- a **submission lead** prepared and quality-checked drafts
- a **coordinator** kept the gates (dry-run default, human approval, no secrets
  in git) in force

Layout: `src/arena/` — `markets.py` (discovery), `selector.py` (ranking),
`research.py` (collectors), `quality.py`, `submit.py`, `delphi_client.py`,
`store.py`, `cli.py`.

## Results so far

Entries were submitted to live Delphi competition markets. Some submissions were
accepted after judging; others were still pending at the time this write-up was
published. No prize has been won yet, and no judgment or settlement rewards have
been claimed.

The useful lesson from early judged entries: widely known official feeds are
often accepted with zero reward or marked as duplicates. Original calculations
and less-obvious primary sources are the better strategy.

## License

MIT. See [LICENSE](LICENSE).
