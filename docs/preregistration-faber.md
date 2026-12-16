# Pre-registration: Faber 10-month trend-following allocation (v10-faber)

**Written and committed before downloading any EFA, IEF, VNQ, DBC or BIL data for this
test.** SPY and EFA daily prices were loaded for earlier experiments, but this rule was
never computed on them. The only thing looked at: a published summary reporting that the
strategy earned about 6% a year with a max drawdown near 12% from 2006 to Mar 2025.

## Why this test

Research found one retail-friendly strategy with a real post-publication record: Mebane
Faber's *A Quantitative Approach to Tactical Asset Allocation* (SSRN 2006, *Journal of
Wealth Management* 2007). It trades monthly, can be split into five fractional ETF
positions on $250, and is fully rule-based, which suits automation. Its rules are copied
from the paper, and **only post-publication data (2008 onward) is used.**

## Rules (frozen)

| | |
|---|---|
| Assets (20% each) | SPY (US stocks), EFA (developed ex-US), IEF (7–10yr Treasuries), VNQ (US REITs), DBC (commodities) |
| Cash | BIL (1–3 month T-bills), for any sleeve that is "off" |
| Data | Yahoo Finance daily, adjusted for dividends and splits |
| Signal | at each month's last close: an asset is "on" if its close > the average of its last 10 month-end closes (including this one) |
| Holdings | each "on" asset gets 20%; each "off" asset's 20% goes to BIL |
| Execution | next trading day's open; weights are reset to target every month |
| Cost | **10 bp** on every dollar traded (sum of absolute weight changes at each rebalance, including the first) |
| Period | first execution in **Jan 2008** → 2026-08-31 |
| Annualization | 252 |

## Benchmark (the fair one, and Faber's own)

**Buy-and-hold of the same five ETFs**, 20% each, reset monthly at the same open with
the same 10 bp cost. This isolates the question: *does the timing rule add value over
simply owning the same assets?*

SPY buy-and-hold is reported for context. It is **not** part of the verdict, because a
diversified 5-asset portfolio isn't trying to beat US stocks alone.

## Pass/fail (decided now)

**Pass** only if all hold:
1. Sharpe ≥ the benchmark's Sharpe;
2. max drawdown ≤ **0.6 ×** the benchmark's;
3. at **50 bp** cost, Sharpe still ≥ the benchmark's (also at 50 bp);
4. lookback neighbors: with 8- and 12-month averages, at least 1 of the 2 meets condition 1;
5. strategy Sharpe > 0 in **both halves** of the period.

Otherwise **reject**. A pass earns an **automated paper-trading bot**, not real money.

## Known limits

- This is the 10th strategy tested in this repo. The more strategies tested, the more
  likely one passes by luck, so a pass here is encouraging but not proof, and paper
  trading is required before any money moves.
- One regime-changing year (2008, 2020, 2022) can dominate an 18-year sample.
- Taxes ignored.


---

📡 free trading signals — daily picks → [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
