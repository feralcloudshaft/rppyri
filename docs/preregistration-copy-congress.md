# Pre-registration: copy-trading members of Congress (v6-copy-congress)

**Written and committed before any price data for this test was downloaded.**
Disclosure of what was looked at beforehand: the Senate dataset's field names and
the number of filings per year; the NANC ETF's first and last trading dates; and the
fact that KRUZ (the Republican-trades ETF) is delisted. No returns were computed.

## Why this test

"Copy Pelosi" is one of the most popular retail ideas. The trap in most backtests of
it: they enter on the **transaction date**, but the public only learns of a trade on
the **disclosure date**, which can be up to 45 days later. This test enters only
when the public could have.

## Part A: real-world copy trading (primary)

NANC is an ETF that has bought Democratic members' disclosed stock trades with real
money since Feb 7, 2023. Its price already includes its fees and real execution.
It's the cleanest possible test: live and out of sample.

| | |
|---|---|
| Period | NANC's first full trading day after launch → 2026-08-31 |
| Data | Yahoo Finance daily, adjusted for dividends |
| Benchmark | SPY, same dates |
| Context only | QQQ (NANC leans heavily toward large tech; not part of the verdict) |

**Pass** only if all hold: NANC Sharpe > SPY Sharpe; NANC total return > SPY's;
NANC beats SPY's return in **both halves** of the period.

## Part B: historical Senate copy trading (replication)

| | |
|---|---|
| Data | Senate periodic transaction reports, 2014-01-01 → 2020-12-31 by filing date (`date_recieved`), from the public senate-stock-watcher mirror |
| Trades copied | every transaction with type `Purchase`, asset type `Stock` and a ticker |
| Entry | open of the first trading day **after** the filing date |
| Exit | open 126 trading days (~6 months) later |
| Measure | excess return per trade = trade return − SPY return over the identical open-to-open dates − 0.20% (round-trip cost) |
| Grouping | trades are clustered by filing month for the standard error |

**Pass** only if all hold: at least 300 trades; mean excess return − 2.0 × clustered
standard error > 0; mean excess > 0 in both halves (filings 2014–2017 and 2018–2020).

**Illustration only, not part of the verdict:** the same calculation entering on the
*transaction* date, to show how much the common backtest trap inflates results.

## Overall

**Pass** requires both parts to pass. A pass earns paper trading, not real money.

## Known limits (accepted up front)

- **No House data**, so no Pelosi specifically in Part B. Part A (NANC) covers
  Democratic members, including House members.
- **Survivorship:** tickers Yahoo no longer has (delisted, acquired) drop out of Part B.
  That usually flatters the result. The count of dropped trades is reported.
- Trade sizes are disclosed as ranges; every copied purchase is weighted equally.
- NANC has about 3.5 years of history, a short sample for Sharpe comparisons.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
