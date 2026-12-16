# Pre-registration: crypto trend filter (v3-crypto-trend)

**Written and committed before any crypto price data was loaded or looked at.**
The git history of this file is the proof. Nothing below may change after the
first run. Any change becomes a new, separately named version.

## Why this test

The stock mean-reversion strategy failed because trading costs ate a thin
edge (it was gone by 0.25% per trade). Robinhood crypto costs are higher still:
its fee schedule shows ~0.95% of notional collected via the spread. The
strategy only has a chance if it trades rarely, so the question is:

> **Does a slow trend filter (hold the coin above its 200-day average, cash
> below) beat simply holding the coin, after realistic Robinhood costs?**

## Rules (frozen)

| | |
|---|---|
| Assets | BTC-USD (primary), ETH-USD (replication) |
| Data | Yahoo Finance daily bars, full available history |
| Signal | at each daily close: `close > SMA(200)` → hold, otherwise cash |
| Execution | at the next daily open, 100% in or 100% out |
| Cost | **100 bp per side** (buy and sell each), deducted at each switch |
| Cash | earns 0% |
| Benchmark | buy and hold the same coin from the same start date, paying one entry cost |
| Annualization | 365 days (crypto trades every day) |

Evaluation starts at the first day SMA(200) is valid; the benchmark starts the same day.

## Pass/fail rules (decided now)

All at 100 bp per side unless stated.

| Outcome | Condition | Meaning |
|---|---|---|
| **Pass** | BTC: Sharpe ≥ buy-and-hold Sharpe **and** max drawdown ≤ 0.6 × buy-and-hold's, **and** all robustness checks pass, **and** ETH is not a Reject | Earns a paper-trading test. **Not** live money. |
| **Reject** | BTC Sharpe < buy-and-hold Sharpe | The filter adds nothing over holding. Stop. |
| **Fragile** | Main rule passes, but a robustness check fails | Treat as Reject. |
| **Inconclusive** | Fewer than 20 round trips on BTC | Not enough switches to judge. |
| **Partial** | Sharpe passes but drawdown doesn't reach 0.6× | Report as Partial. Not a pass. |

Robustness checks (BTC):
1. **Costs:** Sharpe still ≥ buy-and-hold Sharpe at **200 bp** per side.
2. **Neighbors:** with SMA 100, 150 and 250 in place of 200, at least 2 of those 3 also meet the Sharpe condition. This is a stability check only. The 200 rule is the one being tested, and no neighbor can replace it.
3. **Halves:** split the evaluation period at its midpoint; strategy Sharpe > 0 in both halves.

## Known biases (accepted up front)

- **Survivorship:** BTC and ETH were picked because they are the two coins that
  survived and became the largest. Thousands of coins went to zero. This flatters
  any long-crypto result, in the same way the mega-cap stock universe did.
- **Fills:** assumes a fill at the daily open (00:00 UTC in Yahoo's data). Real fills
  depend on when an order is actually sent.
- **No result authorizes live money.** A pass earns 4 weeks of paper trading on
  read-only quotes, and then the owner decides.


---

📡 free trading signals — daily picks → [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
