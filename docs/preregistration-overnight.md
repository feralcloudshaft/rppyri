# Pre-registration: buy the close, sell the open (v9-overnight)

**Written and committed before this test's data was downloaded.** Disclosure: SPY
daily opens and closes from 2002 on were loaded for experiment 4 (open-to-open returns
only). Overnight and intraday returns were never computed.

## The claim

A well-known pattern: almost all of the US stock market's long-run gain has happened
**overnight**, between one day's close and the next day's open, not during trading
hours. The strategy tries to capture it by buying at the close every day and selling at
the next open.

## Rules (frozen)

| | |
|---|---|
| Primary asset | SPY, Yahoo Finance daily, adjusted for dividends and splits |
| Replication asset | QQQ |
| Period | full history: SPY 1993-02 → 2026-08-31; QQQ 1999-03 → 2026-08-31 |
| Trade | every trading day: buy at the close, sell at the next day's open, 100% of the account |
| Cost | **2 bp per side** (buy and sell each), so ~504 sides a year |
| Stress cost | 5 bp per side |
| Benchmark | buy and hold the same ETF over the same dates (one 2 bp entry) |
| Annualization | 252 |

Why 2 bp: SPY's quoted spread is about 1 cent on a ~$600 price (<0.1 bp), but fills
right at the close and at the open are worse than the quote. A $250 account can only
buy fractional shares with market orders. 2 bp per side is deliberately generous to
the strategy; 5 bp is the stress case.

Reported for context (not part of the verdict): the same returns **before** costs, and
the intraday half (open → close).

## Pass/fail (decided now)

**Pass** only if all hold, on SPY at 2 bp:
1. strategy Sharpe ≥ buy-and-hold Sharpe;
2. strategy annual return ≥ 50% of buy-and-hold's. The strategy is out of the market
   during every trading session, so it shouldn't be expected to match holding in
   total, but it can't be negligible;
3. Sharpe still ≥ buy-and-hold's at **5 bp**;
4. strategy Sharpe > 0 in **both halves** (1993–2009, 2010–2026);
5. QQQ replication: strategy Sharpe ≥ QQQ buy-and-hold Sharpe at 2 bp.

Otherwise **reject**.

## What a pass would mean

A pass would earn an **automated paper-trading bot**: buy at 3:59 pm and sell at 9:30 am
on paper, using live quotes, to measure the real fill costs. That's the number that
decides this strategy. Never real money until the owner decides.

## Known limits

- Robinhood fractional orders are market orders. Near the close, the order may fill
  before the official closing auction price; at the open, it fills after the opening
  auction. Real costs are probably worse than 2 bp.
- Taxes: every overnight hold is a short-term trade.


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
