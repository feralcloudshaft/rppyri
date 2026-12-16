# Robinhood Agentic MCP — Observed Capabilities

**Probed:** 2026-08-26
**Source:** `artifacts/mcp-tools-list.json` (sha256 in `artifacts/SHA256SUMS`)
**Method:** MCP Inspector v2.4.0 CLI, `--method tools/list`, direct — no LLM interpretation
**Orders placed:** none

---

## Headline findings

| Question | Answer | Impact |
|---|---|---|
| Idempotency key? | **Yes — `ref_id` (UUID)** | Crash-recovery design solved; drop the nonce workaround |
| Stop orders? | **Yes — `stop_market`, `stop_limit`** | Catastrophic backstop viable, with limits |
| Fractional shares? | **Market + regular hours only, ≤6 decimals** | Design change needed — see below |
| `review_equity_order` non-executing? | **Yes, confirmed** | Probes are safe |
| Historicals adequate for backtest? | **Yes, split-adjusted default** | No external price source needed |
| Earnings adequate for backtest? | **No — 8 quarters only** | Gap, needs resolution |
| Tool surface restricted by account settings? | **No** | Restriction must come from tool-level permissions |

---

## `place_equity_order`

Required: `account_number`, `symbol`, `side`, `type`

Key fields:
- `type`: `market`, `limit`, `stop_market`, `stop_limit`
- `quantity` **or** `dollar_amount` — exactly one; `dollar_amount` requires `type=market`
- `limit_price` required for limit/stop_limit; `stop_price` required for stop_market/stop_limit
- `time_in_force`: `gfd` (default) or `gtc`
- `market_hours`: `regular_hours` (default), `extended_hours`, `all_day_hours`
- `ref_id`: idempotency key (UUID). Generate once per logical order, re-send on retry; upstream deduplicates. Omitting falls back to a server-generated key and loses client↔gateway idempotency.
- `tax_lots`: specified-lot selling, sell only, ≤30 lots

Account must be `agentic_allowed=true`; non-agentic accounts rejected.

### Session constraints
- Market, stop_market, and stop_limit are **regular-hours only**; rejected if tagged to another session
- Outside regular hours, only limit orders execute
- Market/stop orders placed after hours as `regular_hours` **queue for the next regular open**
- Fractional and dollar-based orders place in regular hours only

---

## `review_equity_order`

Simulates without placing. Returns current quote plus pre-trade alerts (buying power, PDT, instrument halt). Same input schema as `place_equity_order` **minus `ref_id`** — don't send one.

Note: PDT alerts still exist in the response set despite the FINRA rule change, consistent with the phase-in period running to October 2027. Robinhood's actual behavior governs, not the effective date.

---

## Market data

**`get_equity_historicals`** — OHLCV, one or more symbols, explicit time range.
- `adjustment_type` defaults to `split`; `none` for raw, `all` for split+dividend
- `bounds` defaults to `regular` (RTH)
- Intervals fixed, no server-side aggregation — request finer and aggregate client-side
- Server auto-selects interval targeting ~2,500 bars if omitted; explicit intervals are subject to a bar cap
- `interpolated: true` flags synthesized gap-fill bars — **exclude these from signal calculation**

**`get_earnings_results`** — one symbol, trailing **up to 8 quarters**, estimated/actual EPS, report date and am/pm timing.

**`get_earnings_calendar`** — market-wide, date window up to 31 days.

Also available: `get_equity_quotes`, `get_equity_price_book` (L2), `get_equity_fundamentals`, `get_equity_technical_indicators`, `get_financials`, `get_equity_tradability`.

---

## Reconciliation surface

`get_equity_orders`, `get_equity_positions`, `get_portfolio`, `get_equity_tax_lots`, `get_realized_pnl`, `get_pnl_trade_history`, `get_accounts`.

Sufficient for the reconciliation design. Confirm order-status enum values before building the state machine.

---

## Consequences for the design

**1. `ref_id` replaces the entire recovery workaround.**
Write the UUID to the WAL before submitting; on restart, re-send the same `ref_id` rather than querying order history and matching heuristically. Drop the fractional-quantity nonce entirely. Still never resubmit *without* the original `ref_id`.

**2. Fractional shares conflict with limit-order entries.**
The strategy assumed limit orders. Fractional is market-only. At $250 with ~$50 positions, most stocks require fractional. Three options:

- Use market orders for entry, accept slippage, model it in the backtest cost function
- Restrict the universe to stocks cheap enough to buy in whole shares (badly distorts the universe at this account size)
- Use `dollar_amount` with `type=market` — cleanest fit for percentage-of-equity sizing, same slippage tradeoff

Leaning toward `dollar_amount` + market. Decide before Stage 0 and backtest whichever you choose.

**3. Stops don't cover the overnight gap.**
`stop_market` is regular-hours only, so a broker-native backstop is inactive precisely when a gap would hurt most. Still useful against a mid-day `execd` failure. Keep it as a catastrophic backstop only, tagged `exit_reason=catastrophic_backstop`, excluded from strategy statistics.

**4. Account settings do not restrict the tool surface.**
Options, exercise, and watchlist-write tools are all exposed regardless of account configuration. Broker-level restriction is not a control here — tool-level permission scoping in the client is the only thing limiting what an agent can reach.

---

## Open gaps

**Earnings depth.** 8 quarters ≈ 2 years. The ±5-day earnings exclusion can't be backtested to 2010 from this source. Resolve by: external point-in-time earnings data, a shorter backtest window, or dropping the filter and accepting the noise.

**Survivorship bias — untested.** Historicals likely resolve only currently-listed symbols. A backtest blind to delisted names overstates returns in a way that resembles skill. **Test this directly:** request historicals for a delisted ticker and record what comes back.

**Order status enum.** Not yet extracted; needed for the state machine.

**Rate limits.** Not documented in the schema. Observe during paper trading.

**OAuth headless refresh.** Inspector authenticated as an independent client with a browser present — good sign for a standalone `execd`. Does **not** establish that a headless daemon can refresh indefinitely without a browser. That question remains open and decides the Pi split.
