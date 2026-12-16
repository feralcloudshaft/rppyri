# trading-lab — Claude Code handoff

You are picking up a project already in progress. Read this whole file before doing anything.

## What this is

A $250 experiment on a Robinhood **Agentic** account (separate from the owner's main portfolio). The goal is **evidence, not returns**:

1. Does a simple deterministic mean-reversion strategy have positive expectancy?
2. Later: does an LLM filter improve it? If not, the LLM gets removed from trade selection.

A result where the strategy is shown to have no edge is a success. It means we found out cheaply.

## Hard rules — never break these

1. **Never place, modify, or cancel an order.** Never call `place_equity_order`, `place_option_order`, `cancel_equity_order`, `cancel_option_order`, `exercise_option`, `cancel_option_exercise`, or any watchlist/scan write tool. This applies through MCP, through the MCP Inspector CLI, through scripts, and through any other route. If a task seems to need it, stop and ask.
2. **Never run the MCP Inspector yourself.** Its stored OAuth token can call order tools. The owner runs Inspector commands; you prepare them.
3. **Never set or use `ANTHROPIC_API_KEY`.** This project runs on the owner's Claude subscription only.
4. **Never commit secrets.** No tokens, OAuth state, `.env`, or `~/.mcp-inspector/` contents. Check every staged file.
5. **Never change strategy parameters after seeing results.** Parameters in `backtest.py` (`P = {...}`) are frozen. If a change seems justified, write it as a proposal in `docs/proposals.md` and stop. A change creates a new version, not an edit.
6. **Never edit `.claude/settings.json` or this file.**
7. **Evidence outranks every model**, including you. The raw artifacts in `artifacts/` are the source of truth. If something you "know" about Robinhood's MCP conflicts with `artifacts/`, the artifact wins.

## Current state (as of 2026-08-26, last session)

**Done:**
- Robinhood Agentic account created via Claude Desktop connector.
- Stage -1 capability probe complete. `artifacts/mcp-tools-list.json` (raw `tools/list` dump, MCP Inspector v2.4.0) and `artifacts/SHA256SUMS`. Findings summarized in `artifacts/CAPABILITIES.md`.
- `backtest.py` written, patched for 7 bugs, self-tests passing (RSI correctness, future-data invariance, random-walk sanity).

**Not done:**
- The real backtest has **never been run**. No results exist yet.
- No GitHub repo yet.
- Nothing else built. No daemon, no scheduler, no live trading code.

**About a month has passed since Stage -1.** Robinhood's MCP, OpenTrade, and Anthropic's subscription policy all changed several times in 2026. Re-verify before relying on anything (Task 4).

## Key Stage -1 findings (see `artifacts/CAPABILITIES.md` for detail)

- `place_equity_order` has `ref_id` (UUID idempotency key, deduplicated upstream). Solves crash recovery.
- `stop_market` / `stop_limit` exist but are regular-hours only — no overnight protection.
- Fractional shares: market orders, regular hours, ≤6 decimals. At $250 almost every position is fractional, so entries use `dollar_amount` + `type=market`. The backtest already models this.
- `review_equity_order` simulates without placing. Has no `ref_id` field.
- Historicals are split-adjusted by default — usable for backtesting.
- Earnings history only goes back 8 quarters, so the earnings filter can't be backtested historically. The fast-pass backtest omits it.
- The MCP exposes its full tool surface (options, exercise, etc.) regardless of account settings. Tool-level permissions are the only restriction.

## The strategy (frozen — do not modify)

Long-only short-horizon mean reversion. Regime: SPY > SMA200 and ticker > SMA200. Entry: RSI(2) < 10, close < SMA5, close > 0.85×SMA200, ATR14/close < 0.06. Exit: close > SMA5, stop at entry − 2.5×ATR14 (close-based), 10-bar time stop, or regime break. Sizing: min(1% equity risk, 20% equity). Max 3 positions, ≥40% cash, ≤2 entries/day.

## Tasks, in order. Stop after each and report.

### Task 1 — Repo structure

In `~/trading-lab` (git already initialized):

```
trading-lab/
├── CLAUDE.md
├── README.md
├── .gitignore
├── .claude/settings.json      # owner creates this, not you
├── backtest.py
├── artifacts/
│   ├── mcp-tools-list.json
│   ├── SHA256SUMS
│   └── CAPABILITIES.md
└── docs/
    ├── results/               # backtest outputs go here
    └── proposals.md           # parameter change ideas, never applied
```

`.gitignore` must include at minimum:
```
.env
*.env
.venv/
__pycache__/
*.pyc
.mcp-inspector/
*token*
*oauth*
*.db
data/
logs/
.DS_Store
```

`README.md`: short. What the project is, that it's an experiment, that the backtest is a fast-pass rejection screen, how to run the self-test. No performance claims.

Verify `artifacts/mcp-tools-list.json` against `artifacts/SHA256SUMS` with `shasum -a 256 -c artifacts/SHA256SUMS`. Then grep it for anything token-like (`bearer`, `access_token`, `refresh_token`, `eyJ`). Report what you find before committing it.

Commit. Do not push yet.

### Task 2 — GitHub (created private)

The owner authenticates `gh` themselves (`gh auth login`). You do not handle credentials.

Once they confirm, run:
```bash
gh repo create trading-lab --private --source=. --push
```

**Visibility.** The owner approved publishing this repo (2026-09-28), but only after the remaining publication checks are complete: the README fixes reach the GitLab mirror, the pre-publication re-scan of the GitLab copy comes back clean, and the owner confirms. Until then it stays private. Changing visibility is the owner's action only; never change it yourself.

### Task 3 — Run the backtest

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install pandas numpy yfinance
python3 backtest.py --self-test
python3 backtest.py | tee docs/results/fastpass-$(date +%F).txt
python3 backtest.py --slippage-sweep | tee docs/results/slippage-$(date +%F).txt
```

If the self-test fails, **stop.** Do not run the real backtest on a failing engine.

Report the output verbatim, then interpret it against these pre-set rules (decided before seeing any data — do not reinterpret):

| Result | Meaning |
|---|---|
| Profit factor ≤ 1, or clearly negative expectancy | **Stop the project.** Strategy has no edge. |
| Edge disappears at 25bp slippage | **Stop.** Too fragile to trade. |
| Mediocre Sharpe despite a favorable universe | Probably stop. |
| Sharpe ~0.8–1.0+, PF > 1, hundreds of trades, not concentrated in one year | Worth a proper point-in-time test. **Not** a reason to trade. |
| < 100 trades | Inconclusive. Report the funnel counts. |

The universe is today's mega-caps, chosen with hindsight. That inflates results. No number from this test authorizes putting money in. Say so in your report.

Also report the candidate funnel (candidate-days, raw candidates, shortlisted). That answers whether RSI(2)<10 fires often enough, **without** looking at returns.

### Task 4 — Robinhood re-verification (owner runs the commands)

Prepare these for the owner to run. Do not run them yourself.

**4a. Schema drift check.** Owner runs:
```bash
npx @modelcontextprotocol/inspector --cli \
  --server-url https://agent.robinhood.com/mcp/trading \
  --transport http --method tools/list --format json \
  > artifacts/mcp-tools-list-$(date +%F).json
```
Then you diff the tool names and the `place_equity_order` / `review_equity_order` input schemas against the original. Report every change. Update `CAPABILITIES.md` with a dated "changes since 2026-08-26" section. Never overwrite the original artifact.

**4b. Survivorship check.** Owner runs `get_equity_historicals` via Inspector for a delisted ticker (e.g. `TWTR`). You record whether Robinhood returns data for delisted symbols. This decides whether a proper point-in-time backtest can use Robinhood data at all.

**4c. Connector permissions.** Remind the owner to confirm, in Claude Desktop → Settings → Connectors → Robinhood, that all `place_*`, `cancel_*`, and `exercise_*` tools are **off**.

### After Task 4 — stop

Do not start building a trading daemon, scheduler, OpenTrade integration, or anything that places orders. The next step depends entirely on Task 3's result, and the owner decides it.

## Later roadmap (context only — do not start)

Stage 0 proper backtest (point-in-time universe) → Stage 1 paper trading 4 weeks → Stage 2 live with manual approval → Stage 3 unattended. Execution will live in a separate Python daemon that alone holds the order credential; the LLM only ever writes accept/reject/rank. Full design docs exist from earlier sessions but are not in this repo yet.

## How to work with the owner

Plain language. One step at a time. Show commands they can paste. Don't ask them to make decisions that the rules above already make.
