# Pre-registration: Kalshi 15-minute Bitcoin markets (v4-kalshi15m)

**Written and committed before any Kalshi price history was downloaded.** Only
the API's response *shape* was checked, using one market. Nothing below may
change after the first run.

## Why this test

People online describe AI bots trading Kalshi and Polymarket 15-minute
"Bitcoin up or down" markets. Every 15 minutes a new contract opens; it pays
$1 if Bitcoin (CF Benchmarks BRTI) ends the window higher than it started, else $0.
The question here:

> **Do the simple strategies people describe make money as a taker after Kalshi's fee,
> using real historical Kalshi quotes?**

"Taker" means buying at the ask and selling at the bid, which is what a simple
bot or a person clicking "buy" does.

## Data

- Kalshi public market-data API (no account, read-only): series `KXBTC15M`, every
  settled market with a window opening from **2026-06-22 00:00 UTC** to
  **2026-09-20 23:45 UTC** (~8,600 windows).
- Per market: 1-minute candlesticks (closing YES bid and YES ask each minute) and
  the settlement result.
- "Minute k" means the quote at the close of the k-th minute after the window opens.
  NO ask = 1 − YES bid; NO bid = 1 − YES ask.
- A quote is **unusable** if ask ≥ $0.99 or bid ≤ $0.01 (empty book), or if the
  candle is missing. A strategy skips that market.

## Cost

Kalshi taker fee per contract = **0.07 × P × (1 − P)**, charged on every buy and
every sell (none at settlement). Kalshi rounds each order's fee up to the cent;
we do **not** round, which slightly favors the strategies.

## Strategies (frozen). One contract per trade.

| ID | Name | Rule |
|---|---|---|
| S1 | Buy the leader | At minute 10, buy whichever side has the higher ask (if tied, skip). Hold to settlement. |
| S2 | Late snipe | At minute 13, if the leading side's ask is between $0.90 and $0.97 inclusive, buy it. Hold to settlement. |
| S3 | Buy cheap, sell when up | At minute 5, if either side's ask ≤ $0.30, buy the cheaper one. At each later minute close through minute 14, sell at the bid as soon as bid ≥ entry + $0.15. Otherwise hold to settlement. |
| B0 | Calibration baseline | At minute 1, buy YES at the ask. Hold to settlement. **Not a strategy.** It's expected to lose about the spread plus the fee, and exists to sanity-check the data. |

Not tested: buying YES + NO for under $1. On one Kalshi order book,
YES ask + NO ask = 1 + spread, which is always at least $1, so that arbitrage
can't exist there. The profitable version people describe spans two platforms
and needs sub-second speed.

Not tested: resting limit (maker) orders. Whether they fill depends on queue position,
which candlestick data can't show.

## Pass/fail (decided now)

P&L is per contract, in dollars, after fees. Trades are grouped by UTC day, since
windows on the same day are correlated, and the unit of evidence is **daily P&L**.

A strategy **passes** only if all of these hold:
1. at least 300 trades;
2. mean daily P&L − **2.4 ×** its standard error > 0. The 2.4, rather than 2.0, corrects for testing three strategies at once;
3. mean daily P&L > 0 in **both halves** of the date range.

Otherwise it is **rejected**. With fewer than 300 trades the result is **inconclusive**.

**Sanity gate:** if B0's mean P&L per trade is *positive* by more than 2 standard
errors, the data or the engine is suspect. In that case no strategy verdict is
reported until that's explained.

## Known limits (accepted up front)

- Minute-close quotes. Real fills happen within the minute and can be worse
  (other bots move first) or better.
- Quoted size is ignored. A $250 account trades small, so this matters less.
- 90 days is one market regime.
- **No result authorizes live money.** Kalshi isn't connected to this project, and a
  pass would only earn a paper-trading test on live quotes.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
