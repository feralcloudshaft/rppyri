# Pre-registration: monthly dual momentum (v5-dual-momentum)

**Written and committed before downloading any EFA, AGG or SHY data.** Disclosure:
SPY daily prices for 2013–2026 were already downloaded for experiment 1 (as the
regime filter and benchmark). This strategy has never been run on any period.
Nothing below may change after the first run.

## Why this test

Every strategy so far died on trading costs. This one trades about once a month,
so costs barely matter. That's also the only kind of strategy that makes sense for
hands-off automation on a $250 account.

The rules are taken from a **published** method (Gary Antonacci's Global Equities
Momentum, from the 2014 book *Dual Momentum Investing*) rather than invented here.
That leaves no rule choices of ours to overfit, and the main test period is **after**
the publication date.

## Rules (frozen)

| | |
|---|---|
| Assets | SPY (US stocks), EFA (developed ex-US stocks), AGG (US bonds), SHY (1–3yr Treasuries, cash proxy for the signal only) |
| Data | Yahoo Finance daily bars, prices adjusted for dividends and splits |
| Signal | on the **last trading day of each month**, at the close, compute 12-month total return for SPY, EFA and SHY |
| Absolute momentum | if SPY's 12-month return > SHY's, stocks are "on" |
| Relative momentum | if stocks are on, hold whichever of SPY or EFA has the higher 12-month return |
| Defensive | if stocks are off, hold AGG |
| Execution | at the **next trading day's open**, 100% in the chosen ETF |
| Cost | **10 bp per side**. A switch pays 10 bp to sell and 10 bp to buy; the first purchase pays 10 bp |
| Benchmark | SPY buy-and-hold over the same dates, paying one 10 bp entry |
| Annualization | 252 trading days |

Lookback = 12 months = 252 trading days. The "12-month return" is
`close_t / close_(t−252) − 1`.

EFA stands in for "all non-US stocks" (the published version uses an ACWI ex-US index,
whose ETF only starts in 2007), so emerging markets are excluded.

## Periods

- **Primary (decides the verdict):** first execution in Jan 2015 → last complete month, Aug 2026. This is post-publication data.
- **Replication:** first execution in Jan 2004 → Dec 2014. This overlaps the book's own research period, so it checks our implementation against the published results rather than testing the idea.

## Pass/fail rules (decided now)

On the **primary** period at 10 bp per side unless stated:

| Outcome | Condition |
|---|---|
| **Pass** | Sharpe ≥ SPY's **and** max drawdown ≤ 0.6 × SPY's, **and** all robustness checks pass, **and** the replication is not a Reject |
| **Partial** | Sharpe ≥ SPY's and robustness passes, but drawdown misses 0.6× |
| **Reject** | Sharpe < SPY's |
| **Fragile** | Sharpe passes but a robustness check fails (treated as Reject) |
| **Inconclusive** | fewer than 6 switches in the primary period |

Robustness (primary period):
1. **Costs:** Sharpe still ≥ SPY's at **50 bp** per side.
2. **Lookback neighbors:** with 6-month and 9-month lookbacks in place of 12, at least 1 of the 2 meets the Sharpe condition. This is a stability check only; the 12-month rule is the one under test.
3. **Halves:** split at the midpoint; strategy Sharpe > 0 in both halves.

Replication (2004–2014) is judged **Reject** if its Sharpe < SPY's over that period.

## What a pass means

A pass earns **automated paper trading**: a scheduled job that computes the signal
each month from live prices and logs simulated trades for at least 3 monthly signals.
It does **not** earn real money. After paper trading, the owner decides.

## Known limits (accepted up front)

- **Small sample:** about 140 monthly decisions and perhaps 10–25 switches. Even a pass is weak evidence.
- **Popularity:** the published strategy is widely followed, which may have eroded it. That's part of what the post-2014 test measures.
- **Assets chosen with hindsight:** US and developed markets are among the markets that survived and did well, as in every experiment here.
- **Taxes are ignored.** Monthly switching in a taxable account creates short-term gains.


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
