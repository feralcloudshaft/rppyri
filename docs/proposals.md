# Proposals

Parameter or rule changes go here as proposals. They are never applied to the
frozen `P` in `backtest.py`. An accepted proposal becomes a new, separately
named version with its own pre-registered pass/fail rules.

## Ground rule for any v2: test on data we haven't looked at

We have already seen 2015–2026 results for these 50 stocks. Tuning anything
against that period and then re-testing on it would be curve-fitting: the new
version would look better because we picked what looked better.

So any v2 must be:
1. written down here, with its pass/fail rules, **before** it's run;
2. tested on a held-out period, **2003–2014**. It covers 2008, which is the
   regime where buy-the-dip strategies are known to break;
3. only then checked on 2015–2026 as a consistency check, not as the deciding test.

## What others run (research, 2026-09-20)

- **Classic RSI(2) is usually traded on index ETFs, not single stocks.** Larry
  Connors' original rules (buy SPY when RSI(2) is low, above its 200-day SMA,
  sell on a close above the 5-day SMA) are the version with the long public
  track record. Public backtests report it still works from 2015–2025 but with
  a thinner edge, and that it breaks down in prolonged bear markets
  (2008, March 2020).
- **Costs are the main killer for short-horizon strategies.** This matches our
  result exactly: the edge is ~+50% at 5bp and gone at 25bp.
- **Lower-turnover ETF strategies (dual momentum / tactical allocation)** are the
  common choice for small, hands-off accounts: rebalance monthly, hold 1–3 ETFs,
  sit in bonds or cash when trend is negative. Few trades means costs matter little.
- **People connecting Claude to Robinhood's agentic account** mostly let the model
  decide trades from a loose prompt. Reports describe a handful of trades over weeks,
  no measurable edge, and Claude refusing to place orders at times. That supports
  keeping a deterministic engine in charge rather than the model.

## Candidate versions (not run, not applied)

### v2-etf — same rules, index ETFs instead of mega-caps
Universe: SPY, QQQ, IWM, DIA. Tighter spreads and no single-stock earnings shocks,
which also removes the need for the earnings filter we couldn't backtest.
Expect far fewer trades, so the "< 100 trades = inconclusive" rule may bite.

### v2-nostop — remove the 2.5×ATR stop
Connors' published work found stops hurt RSI(2) returns. Only 89 of our 1,225
exits were stops, so the effect is probably small. Larger tail risk. Low priority.

### v3-crypto-trend — DONE, rejected (2026-09-21)
See `docs/preregistration-crypto.md` and `docs/results/crypto-trend-2026-09-21.txt`.
BTC: filter did not beat buy-and-hold. ETH: Partial. Overall: Reject.

### v4-kalshi15m — DONE, all three rejected (2026-09-21)
See `docs/preregistration-kalshi15m.md` and `docs/results/kalshi15m-2026-09-21.txt`.
No gross edge before fees either. Maker (limit-order) strategies remain untested,
because fills can't be modeled from candlesticks.

### v9-overnight, v10-faber — DONE, rejected (2026-09-23)
Overnight: real effect, erased by costs. Faber: passed 4 of 5 checks and failed only the
50bp stress. Re-testing Faber with a gentler cost on the same data would be goalpost
moving. The honest next step is **forward paper trading** from today, which is new data
nobody has seen.

### v6/v7/v8 — DONE, all rejected (2026-09-23)
Copy Congress (NANC + Senate disclosures), Sell Rosh Hashanah / Buy Yom Kippur, and a
pre-registered Kalshi model search. The Kalshi holdout (markets opening 2025-12-10 →
2026-06-21) is still **unused** and available for a future pre-registered idea.

### v5-dual-momentum — DONE, rejected (2026-09-21)
Ran as the published Antonacci GEM rules. See `docs/preregistration-dual-momentum.md`.
Reproduced the book-era edge (2004–2014); failed after publication (2015–2026).

### v3-momentum — monthly dual-momentum ETF rotation (superseded by v5)
Different strategy, not a tweak: roughly 12 trades a year instead of ~100, so
slippage becomes nearly irrelevant, and it fits "hands-off" far better. Would need
its own engine and pass/fail rules.

### Measurement, not a strategy: what does slippage actually cost?
The whole verdict hinges on 10bp versus 25bp. That can be measured without
trading: log Robinhood's bid/ask (`get_equity_quotes`, read-only) at the open for
the universe over a few weeks and compute the half-spread. The owner runs the
read-only calls; no order tools are involved.

## Sources
- https://www.quantifiedstrategies.com/rsi-2-strategy/
- https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/rsi-2
- https://toptradingstrategy.com/strategy/rsi-2-mean-reversion
- https://quantpedia.com/active-dual-momentum-gtaa-strategy/
- https://www.cxoadvisory.com/momentum-strategy/
- https://savingtoinvest.com/i-let-claude-trade-my-robinhood-agentic-account-heres-what-happened/
- https://coil.trade/guides/robinhood-agentic-trading-setup
