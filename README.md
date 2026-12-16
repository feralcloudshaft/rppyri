> 📡 **free trading signals — daily picks** · [open →](https://194-242-56-10.sslip.io/m/gh)

# trading-lab

**Do the trading strategies people actually use have an edge—and would any be worth automating in an AI-agent brokerage account?** For each idea, I wrote the pass/fail rules before any results existed, built a backtest designed to catch its own bugs, and let the rules make the call. **Nothing passed, so no money ever traded.** That is the intended outcome when the strategies don't hold up.

> Status: **Nine experiments, every strategy rejected, $0 lost.** The nearest miss was a published trend-following allocation that passed 4 of 5 checks. No live trading code exists in this repo.

| Experiment | What was tested | Result |
|---|---|---|
| [Stock mean reversion](#experiment-1-stock-mean-reversion-rejected) | RSI(2) dip-buying on 50 large caps, 2015–2026 | **Rejected** — edge gone by 0.25% cost per trade |
| [Crypto trend filter](#experiment-2-crypto-trend-filter-rejected) | BTC/ETH above 200-day average, 2015–2026 | **Rejected** — didn't beat just holding Bitcoin |
| [Kalshi 15-minute markets](#experiment-3-kalshi-15-minute-bitcoin-markets-all-rejected) | 3 popular bot strategies, 8,623 real markets | **Rejected** — all three lose money after fees |
| [Monthly dual momentum](#experiment-4-monthly-dual-momentum-rejected) | A published ETF strategy, tested after its publication date | **Rejected** — worked before the book came out, lagged SPY after |
| [Copy-trading Congress](#experiment-5-copy-trading-congress-rejected) | The NANC "copy Congress" ETF, plus 2,190 Senate purchases copied at disclosure | **Rejected** — no reliable edge over SPY, and the ETF trailed QQQ |
| ["Sell Rosh Hashanah, buy Yom Kippur"](#experiment-6-sell-rosh-hashanah-buy-yom-kippur-rejected) | The old Wall Street saying, S&P 500 1950–2026 | **Rejected** — not significant; the whole effect is one year (2008) |
| [A Kalshi 15-minute model](#experiment-7-searching-for-a-kalshi-15-minute-model-rejected) | Pre-registered search over 105 "fair value" model settings | **Rejected** — none worked even in-sample; Kalshi's own price was more accurate |
| [Buy the close, sell the open](#experiment-8-buy-the-close-sell-the-open-rejected) | Hold SPY only overnight, every night, 1993–2026 | **Rejected** — the overnight effect is real, but 504 trades a year eat all of it |
| [Faber 10-month trend allocation](#experiment-9-faber-10-month-trend-allocation-rejected-nearest-miss) | Published 5-ETF trend rule, tested only after publication (2008–2026) | **Rejected, narrowly** — cut the worst drop from −47% to −15%, but failed the high-cost stress check |

For every experiment, the pass/fail rules were in git **before** the results existed.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/method-dark.svg">
  <img alt="How every experiment was run: 1 write the rules, 2 commit to git, 3 build and self-test, 4 get data and run, 5 verdict by the rules" src="docs/img/method-light.svg">
</picture>

### Proof the rules came first

Git records when each file was committed, so the order is visible in the history (verify any row with `git log` or `git show <id>`):

| | Rules committed | Engine committed | Results committed |
|---|---|---|---|
| Stock mean reversion | `4fee93e` Sep 20, 22:40 (decision table in `CLAUDE.md`) | `f907d18` 22:41 | `0a9afb7` 22:48 |
| Crypto trend filter | `ddb0b41` 00:44 | `fbc8894` 00:45 | `b9651a6` 00:45 |
| Dual momentum | `03613d7` 03:16 | `f2874d2` 03:17 | `5b86549` 03:18 |
| Copy Congress / High Holidays / Kalshi model | `cb93397` Sep 23, 21:00 | `c263f67` 21:02, `aca10d1` 21:05 | `80d754b` 21:08 |
| Buy the close, sell the open | `2e32bb9` Sep 23, 23:11 (rules and engine together, before its data) | same | `83c2c1b` 23:12 |
| Faber allocation | `71acf05` Sep 23, 23:17 (rules and engine together, before its data) | same | `b29d5c4` 23:18 |
| Kalshi 15-minute | `df46bc9` 01:13 | `fcb192a` 01:14 | `f476564` 01:52 |

Times are US Eastern; experiments 2–4 ran on Sep 21, 2026. Between the Kalshi
engine and its results, two commits changed only the downloader (`29ef0cf`,
`7281b2d`); no strategy or rule
changed. For experiment 1, the rules were settled in earlier planning sessions and
first entered git with the project itself. For experiment 5, the first real run was
invalid (tickers were wrapped in HTML links). Its output was deleted unread, and the
parser fix (`b3b4f7f`) was committed
before the real run.

## Background

In 2026 Robinhood released an MCP server that lets AI agents (like Claude) read
market data and place orders in a dedicated "Agentic" brokerage account. I opened
one with $250 to answer two questions, in order:

1. Does a deterministic, rules-based strategy have positive expectancy?
2. Only if yes: does an LLM filtering its trade candidates improve it?

The second question never came up, because the first answer was no.

## Approach

### 1. Probe the platform before designing anything
I dumped the raw MCP `tools/list` schema (`artifacts/mcp-tools-list.json`,
checksummed in `SHA256SUMS`) and wrote down what it actually supports,
instead of trusting any model's description of it. Findings are in
[`artifacts/CAPABILITIES.md`](artifacts/CAPABILITIES.md). They include:

- `place_equity_order` supports a `ref_id` idempotency key, which makes crash-safe order retry simple
- Fractional shares are **market-order only**, which rules out limit-order entries at a $250 account size
- Stop orders are regular-hours only, so they give no protection against overnight gaps
- The account's settings don't limit which tools the MCP exposes. The only restriction is client-side tool permissions

### 2. Freeze the strategy and the decision rules first
Long-only short-horizon mean reversion on large caps:

| | Rule |
|---|---|
| Regime | SPY > 200-day SMA and ticker > 200-day SMA |
| Entry | RSI(2) < 10, close < 5-day SMA, ATR14/close < 6% |
| Exit | close > 5-day SMA, stop at entry − 2.5×ATR, 10-day time stop, or regime break |
| Sizing | 1% account risk per trade, max 20% per position, max 3 positions, ≥40% cash |

The go/no-go rules were written down **before any results existed**. For example:
*"If the edge disappears at 25bp slippage, stop."* The parameters are frozen in
code. Proposed changes go to [`docs/proposals.md`](docs/proposals.md) and are never applied in place.

### 3. Make the backtest prove it isn't cheating
[`backtest.py`](backtest.py) includes an offline self-test:

- **Lookahead detector:** it multiplies every price after a cutoff date by 1,000,000
  and checks that every decision, entry and equity value *before* the cutoff is
  identical. If future data leaked into past decisions, this fails.
- **Risk invariants:** every simulated fill is checked against the 1% risk, 20% position cap,
  40% cash floor and 3-position limits.
- **RSI correctness** and a random-walk sanity check.

Two AI models (Claude and ChatGPT) reviewed the engine against each other, which
found about a dozen issues before the real run. Examples: indicators with no warm-up
data, position size computed from the previous close instead of the actual fill,
and a NaN RSI that silently passed as a valid entry signal.

The simulated entries are dollar-amount market orders at the next open, matching
Robinhood's fractional-share rules.

## Experiment 1: stock mean reversion (rejected)

50 large-cap stocks, Jan 2015 – Sep 2026, $250 start
([full output](docs/results/fastpass-2026-09-20.txt)):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/equity-dark.png">
  <img alt="Equity curve: the strategy grows $250 to about $306 while SPY buy-and-hold grows it to about $1,125" src="docs/img/equity-light.png">
</picture>

| | Strategy | SPY buy & hold |
|---|---|---|
| Trades | 1,225 | — |
| Win rate | 61.1% | — |
| Profit factor | 1.10 | — |
| Annual return | 1.7% | ~13.7% |
| Sharpe | 0.31 | 0.82 |
| Max drawdown | −16.5% | −33.7% |

Sensitivity to execution cost ([sweep](docs/results/slippage-2026-09-20.txt)):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/slippage-dark.png">
  <img alt="Total return by slippage: +54% at 5bp, +23% at 10bp, -41% at 25bp, -81% at 50bp" src="docs/img/slippage-light.png">
</picture>

| Slippage per side | Return | Sharpe | Profit factor |
|---|---|---|---|
| 5 bp | +53.5% | 0.62 | 1.23 |
| 10 bp | +22.5% | 0.31 | 1.10 |
| **25 bp** | **−40.9%** | **−0.68** | **0.76** |
| 50 bp | −81.4% | −2.18 | 0.40 |

**Verdict: rejected.** The edge disappears at realistic trading costs, and the Sharpe
is weak even on a universe that flatters it. The universe was today's mega-caps,
chosen with hindsight, which inflates results, and the strategy still failed.
The signal fired often enough (6,475 candidates on 1,650 days), so the problem
wasn't frequency. Per the pre-registered rules, the project stopped here.

(Data note: Yahoo Finance's adjusted prices shift slightly between downloads, so
reruns vary by about half a percentage point of total return. The verdict doesn't change.)

## Experiment 2: crypto trend filter (rejected)

Crypto was the obvious next idea, but Robinhood's crypto costs are higher
(its fee schedule shows about 0.95% of each trade collected via the spread). So
the only reasonable crypto candidate trades rarely: **hold the coin above its
200-day average, cash below**, with 1% cost per trade.

This time the rules and pass/fail criteria were
[committed to GitHub before any crypto data was loaded](docs/preregistration-crypto.md),
and the engine was committed before its first real run. The commit history
shows the order.

| BTC, Apr 2015 – Sep 2026, 1%/side | Trend filter | Buy & hold |
|---|---|---|
| Annual return | 52.1% | 65.3% |
| Sharpe | 1.06 | 1.10 |
| Max drawdown | −71.6% | −83.4% |
| Round trips | 37 | — |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/crypto-dark.png">
  <img alt="Log-scale chart: $250 held in Bitcoin grows to about $79,000; with the 200-day trend filter it grows to about $30,600" src="docs/img/crypto-light.png">
</picture>

**Verdict: rejected** ([full output](docs/results/crypto-trend-2026-09-21.txt)).
On Bitcoin the filter didn't beat simply holding. It fell short on Sharpe, didn't
reduce the drawdown enough (the bar was ≤ 60% of holding's), failed at 2% costs,
and only 1 of 3 neighboring averages agreed. On Ethereum it did better
(Sharpe 0.84 vs 0.64) but still missed the drawdown bar.

The 150-day average happened to beat holding on Bitcoin. Switching to it now
would be exactly the after-the-fact tuning this project exists to avoid, so it
stays a footnote.

## Experiment 3: Kalshi 15-minute Bitcoin markets (all rejected)

Every 15 minutes, Kalshi opens a contract that pays $1 if Bitcoin ends the window
higher than it started. Online, AI "bots" trading these markets are popular, so I
tested the three strategies people most often describe, using **real minute-by-minute
Kalshi quotes for all 8,623 markets from Jun 22 to Sep 20, 2026**. Kalshi's public
API provides these read-only, with no account needed. Each trade buys at the ask,
sells at the bid, and pays Kalshi's taker fee.

[Rules committed before downloading any data](docs/preregistration-kalshi15m.md) ·
[full output](docs/results/kalshi15m-2026-09-21.txt)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/kalshi-dark.png">
  <img alt="Profit per contract after fees: buy the leader -0.92 cents (82% win rate), late snipe -2.19 cents (92% win rate), buy cheap and sell up 15 cents -4.53 cents (32% win rate)" src="docs/img/kalshi-light.png">
</picture>

| Strategy | Trades | Won | Before fees | After fees | Verdict |
|---|---|---|---|---|---|
| **Buy the leader** (minute 10, hold) | 8,315 | 82% | −0.03¢ | −0.92¢ | Rejected |
| **Late snipe** (buy 90–97¢ at minute 13) | 1,485 | 92% | −1.80¢ | −2.19¢ | Rejected |
| **Buy cheap, sell +15¢** (≤30¢ at minute 5) | 3,934 | 32% | −2.96¢ | −4.53¢ | Rejected |

What the data says:
- **A high win rate isn't a profit.** The late snipe won 92% of the time and still
  lost money. Paying 93¢ to win 7¢ means a single loss erases about 13 wins.
- **Prices were already fair.** Even before fees, none of the three strategies had
  an edge, so the market had priced in what these rules look at.
- **This matches an independent measurement.** A separate team measured
  buy-the-leader on 6,298 Kalshi windows and found a gross edge of about +0.67¢
  against a ~1.55¢ fee, roughly −0.9¢ net ([source](https://www.botforkalshi.com/blog/kalshi-bitcoin-bot)).
  This test got −0.92¢.
- **Buying both sides for under $1** (the "arbitrage" often shown) can't happen on
  one Kalshi order book: YES ask + NO ask = $1 + the spread. The profitable
  version spans two platforms and needs sub-second speed. Polymarket has since added
  fees of about 3% on 15-minute markets aimed at those bots.

Pre-registration also caught a data trap. Kalshi serves markets older than about two
months from a separate archive. A naive download would have silently tested only
the recent half of the window.

## Experiment 4: monthly dual momentum (rejected)

Every earlier strategy died on trading costs, so the last candidate trades about once a
month. Rather than invent rules, I tested a **published** strategy exactly as written:
Gary Antonacci's *Global Equities Momentum* (from the 2014 book *Dual Momentum Investing*).
At each month's end, if US stocks' 12-month return beats short-term Treasuries, hold
whichever of US (SPY) or international (EFA) stocks is stronger; otherwise hold bonds (AGG).

Copying published rules leaves nothing to tune. It also means **2015–2026 is genuine
out-of-sample data**: it all comes after the book. 2004–2014 checks that the code
reproduces the published results. [Rules committed first](docs/preregistration-dual-momentum.md) ·
[full output](docs/results/dual-momentum-2026-09-21.txt)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/momentum-dark.png">
  <img alt="Log-scale chart 2004-2026: dual momentum leads SPY until the 2014 publication date, then falls behind; $250 ends at about $1,466 versus $2,572 for SPY" src="docs/img/momentum-light.png">
</picture>

| | 2004–2014 (book's era) | | 2015–2026 (after publication) | |
|---|---|---|---|---|
| | **Dual momentum** | SPY | **Dual momentum** | SPY |
| Annual return | **11.1%** | 7.9% | 5.4% | **13.7%** |
| Sharpe | **0.81** | 0.49 | 0.42 | **0.85** |
| Max drawdown | **−22.8%** | −55.4% | −38.1% | **−32.0%** |
| Switches | 13 | — | 24 | — |

**Verdict: rejected.** The code reproduces the published edge: before 2015 the
strategy beat SPY and avoided most of the 2008 crash. After publication, it earned
less than half of SPY's return, and its worst drawdown was *deeper* than SPY's. The
strategy rode the whole 2020 crash, switched to bonds at the bottom and missed the
rebound. In 2022 it moved to bonds in June, and the "safe" bond fund fell 13% that year. Every robustness check agreed.

This is the most common way published strategies die: an edge that's real in the
research period and then fades once people know about it. Only an out-of-sample test
shows that.

## Experiment 5: copy-trading Congress (rejected)

"Copy Pelosi" is one of the most popular retail ideas. Most backtests of it enter on the
day the politician traded, but the public only finds out on the **disclosure date**, a
median of 19 days later in this data. This test enters only when the public could have.
[Rules](docs/preregistration-copy-congress.md) · [full output](docs/results/copy-congress-2026-09-23.txt)

**Part A: the real thing.** NANC is an ETF that has copied Democratic members' disclosed
trades with real money since February 2023. Its fees and real execution are already in
the price.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/congress-dark.png">
  <img alt="$250 from Feb 2023 to Aug 2026: QQQ grows to about $601, NANC to about $522, SPY to about $488" src="docs/img/congress-light.png">
</picture>

| Feb 2023 – Aug 2026 | NANC | SPY | QQQ (context) |
|---|---|---|---|
| Total return | 108.6% | 95.3% | 140.3% |
| Sharpe | 1.32 | **1.34** | 1.34 |
| Second half | 32.5% | **32.6%** | 43.7% |

NANC beat SPY on total return, but not on risk-adjusted return, and not in the second
half. It also trailed QQQ by a wide margin. Its edge over SPY looks like a tilt toward
big tech rather than skill.

**Part B: copy every Senate stock purchase, 2015–2020.** Buy at the next open after
each filing, hold 6 months, measure against SPY over the same dates, net of costs.
Across 2,190 trades the average excess return was **+1.03%** per trade, but the
uncertainty was ±0.91%, so the lower bound was −0.79%. Only 48% of copied trades beat
SPY. Not a reliable edge. (570 purchases had no price data, mostly stocks delisted since,
and dropping them usually flatters the result.)

**A surprise I'm reporting as it came out:** I expected the common shortcut of entering
on the *trade* date to inflate the results. Here it didn't: +0.32% per trade, lower than
entering at disclosure. On this data, the delay didn't cost copiers anything, because
there was little edge to lose either way.

## Experiment 6: "Sell Rosh Hashanah, buy Yom Kippur" (rejected)

An old Wall Street saying: stocks fall between the Jewish New Year and the Day of
Atonement, so step out for those ~8 trading days. Tested on the S&P 500 for every year
from 1950 to 2026, against 10,000 sets of randomly placed windows of the same length.
[Rules](docs/preregistration-rosh-hashanah.md) · [full output](docs/results/high-holidays-2026-09-23.txt)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/holidays-dark.png">
  <img alt="Bar chart of the S&P 500's return between Rosh Hashanah and Yom Kippur for each year 1950-2026: roughly half up and half down, with one large drop of -17.8% in 2008; average -0.16%" src="docs/img/holidays-light.png">
</picture>

| | Result | Needed to pass |
|---|---|---|
| Average window return | −0.16% (random windows: +0.26%) | — |
| p-value | 0.077 | < 0.05 |
| Both halves negative | yes (−0.07%, −0.24%) | yes |
| Strategy vs holding | 8.33% vs 8.33% a year | beat holding |

**Verdict: rejected, narrowly.** The window was slightly worse than a typical week,
but not by enough to rule out chance, and trading it changed nothing. The chart shows
why: the market fell in 51% of years, and the negative average comes entirely from 2008,
when the window fell in the middle of the financial crisis. Without 2008 the average
window is **+0.07%**.

## Experiment 7: searching for a Kalshi 15-minute model (rejected)

After experiment 3 rejected the simple rules, the natural question was whether a
smarter model could work. "Try models until one works" is how most fake edges get made,
so the **search itself** was pre-registered:
[rules](docs/preregistration-kalshi-model.md) · [full output](docs/results/kalshi-model-search-2026-09-23.txt)

- **The model** is what successful bots describe: estimate the true probability from
  Bitcoin's live price (Coinbase), its recent volatility and the time left, then buy when
  Kalshi's quote is cheaper than that by more than a threshold.
- **The search** covered 105 settings (entry minute × volatility window × threshold) on
  the 90 days from experiment 3, with a single winner chosen by a fixed rule.
- **The final test** would run that winner once on six months of older Kalshi markets
  (Dec 2025 – Jun 2026) that were never downloaded, but only if the winner worked
  in-sample.

**Verdict: rejected at the first step.** None of the 105 settings had a positive lower
bound even on the data they were selected on. The best made +1.5¢ a trade, well within
noise. So the older data stays unused, available for a future idea.

The diagnostic explains why. Kalshi's own price predicted the outcome **more accurately
than the model at every minute tested** (Brier score, lower is better):

| Minute into the window | 2 | 6 | 10 | 13 |
|---|---|---|---|---|
| Model | 0.226 | 0.178 | 0.132 | 0.125 |
| Kalshi's price | **0.224** | **0.175** | **0.125** | **0.111** |

The market already knew more than a textbook model. The bots that profit are faster,
not smarter: they react in milliseconds, which a minute-by-minute test can't reproduce
and a $250 account can't compete with.

## Experiment 8: buy the close, sell the open (rejected)

A well-known pattern: nearly all of the stock market's long-run gain has happened
**overnight**, between one day's close and the next morning's open. The strategy buys
SPY at every close and sells at every open. [Rules](docs/preregistration-overnight.md) ·
[full output](docs/results/overnight-2026-09-23.txt)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/overnight-dark.png">
  <img alt="Log-scale chart 1993-2026: $250 held in SPY grows to about $7,951; held only overnight before costs to about $6,236; held only overnight after 2 basis points per trade, it shrinks to about $212" src="docs/img/overnight-light.png">
</picture>

| SPY, 1993–2026 | Annual return | Sharpe |
|---|---|---|
| Overnight only, **before** costs | 10.1% | **0.96** |
| Trading hours only (open → close) | 0.7% | 0.12 |
| Buy and hold | 10.9% | 0.65 |
| Overnight only, **after** 2 bp per trade | **−0.5%** | 0.01 |

**Verdict: rejected, on every check.** The pattern itself is real, and the cleanest
effect in this repo: holding only overnight earned almost all of the market's return
with lower risk, while the trading session earned almost nothing. But capturing it means
**504 trades a year**, and even 0.02% per trade (generous for fractional market orders
at the open and close) adds up to about 10% a year, the entire effect. At 0.05% per trade
it loses 14% a year. QQQ showed the same thing.

## Experiment 9: Faber 10-month trend allocation (rejected, nearest miss)

After eight rejections I looked for strategies with a real record **after** being
published, since research shows published edges shrink by about half once they're known
([McLean & Pontiff](https://www.researchgate.net/publication/254926004_Does_Academic_Research_Destroy_Stock_Return_Predictability)).
The strongest candidate was Mebane Faber's 2007 rule. Hold five ETFs (US stocks,
international stocks, Treasuries, real estate, commodities), 20% each, but each month
move any ETF trading below its 10-month average into T-bills. Only post-publication
data was used (2008–2026), and the benchmark is **the same five ETFs, simply held**.
[Rules](docs/preregistration-faber.md) · [full output](docs/results/faber-2026-09-23.txt)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/faber-dark.png">
  <img alt="Drawdown chart 2008-2026: the Faber rule's worst drop was -15%, versus -47% for the same five ETFs held and -52% for SPY" src="docs/img/faber-light.png">
</picture>

| 2008–2026 | Faber rule | Same 5 ETFs, held | SPY (context) |
|---|---|---|---|
| Annual return | 4.5% | 6.0% | **11.2%** |
| Sharpe | **0.61** | 0.49 | 0.65 |
| Worst drop | **−14.7%** | −47.4% | −52.6% |

| Check | Result |
|---|---|
| Sharpe ≥ same 5 held | ✅ 0.61 vs 0.49 |
| Worst drop ≤ 60% of held's | ✅ −15% vs −47% |
| 8- and 12-month averages agree | ✅ both |
| Positive in both halves | ✅ |
| Still better at 0.5% cost per trade | ❌ 0.42 vs 0.48 |

**Verdict: rejected by one check.** This is the only strategy here that did what its
author claimed after publication: it sidestepped most of 2008 and 2022 and cut the worst
drop by more than two-thirds. It failed only the high-cost stress test. Loosening that
test now, after seeing the result, would be moving the goalposts, so the verdict stands.
Note also what it *doesn't* do: it earned less than half of SPY's return. Its value is
smaller losses, not bigger gains.

## What the research says actually works

Reddit itself blocks the crawler my research tool uses, so this section draws on
published backtests and studies that cover what retail traders run:

- **Published edges shrink.** Across 82 documented anomalies, returns fell 26% out of
  sample and 58% in the five years after publication
  ([McLean & Pontiff](https://www.researchgate.net/publication/254926004_Does_Academic_Research_Destroy_Stock_Return_Predictability)).
  Experiment 4 is a live example.
- **The Wheel** (selling options, popular on r/thetagang): one 2015–2025 backtest had it at
  1.0% a year vs SPY's 11.4% ([report](https://glama.ai/mcp/servers/@Ademscodeisnotsobad/Quant-Companion-MCP/blob/69bda03318a3adee9cb1ed6be22eee58b031542c/backtest_results/OPTIONS_STRATEGIES_REPORT.md)).
  It also needs thousands of dollars per contract, so it can't be run on $250.
- **Prediction markets:** the reliable profits go to market makers and sub-second
  arbitrage bots, which need infrastructure a small account doesn't have (experiments 3 and 7).
- **Trend-following** has the best post-publication record of the ideas here, as
  experiment 9 shows, but mainly as a way to lose less, not to earn more
  ([Capital Spectator](https://www.capitalspectator.com/tactical-asset-allocation-for-the-real-world/)).

**Across all nine experiments, nothing beat plainly holding a broad index fund on
return.** SPY's 11.2% a year since 2008 was higher than every strategy tested. That isn't
investment advice; it's what this data shows.

## Safety design

The account holds real money, so the setup assumed any AI involved could make mistakes:

- **The AI never placed, changed or cancelled an order.** All authenticated Robinhood
  probes were run by me, not the model.
- **A later audit found a gap in the guardrail.** The client-side block list named the
  Robinhood tools under one prefix, but the desktop connector exposed them under a
  different one, so the rules would not have matched. Nothing was ever called, and the
  fix was structural: the Robinhood connector was disconnected, since no remaining
  step needed it. Lesson: test that a permission rule actually blocks something;
  don't assume it does.
- Strategy parameters could not change after results were seen.
- The raw platform schema was treated as the source of truth over any model's claims.
- The planned architecture (never built) kept the only order credential in a separate
  deterministic process. The LLM could only accept, reject or rank candidates that the
  rules had already produced.

## What I took away

- **Writing the pass/fail rules first is what makes a result believable.** Without them, the 150-day crypto average or a 5bp cost assumption would have been easy to reach for.
- **Finding a dead strategy cheaply is a success.** This cost $0 in trading losses and caught the failure before any automation was built.
- **The best strategy found lost less, not gained more.** Faber's rule cut the worst drop from −47% to −15%.
- **A real pattern isn't a tradable one.** The overnight effect is genuine, and trading costs still erase it.
- **Costs dominate short-horizon strategies.** Going from 5bp to 25bp slippage turned +54% into −41%, and on Kalshi, fees turned roughly break-even into a steady loss.
- **A published edge isn't a current edge.** Dual momentum reproduced its book-era results, then lagged the market for 11 years after publication.
- **One extreme year can manufacture a "pattern."** The Rosh Hashanah effect is entirely 2008.
- **Markets can be smarter than a textbook model.** Kalshi's price beat the fair-value model at predicting its own outcome.
- **A 92% win rate can still lose money.** What matters is how much you win compared with how much you lose.
- **Guardrails need testing too.** A block list that looked right didn't match the real tool names.
- **Cross-checking two models found bugs that each model missed on its own**, but the lookahead and invariant tests are what made the engine trustworthy.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 backtest.py --self-test        # offline, seconds
python3 backtest.py                    # downloads data, full run
python3 backtest.py --slippage-sweep

python3 crypto_trend.py --self-test && python3 crypto_trend.py
python3 kalshi15m.py --self-test
python3 kalshi15m.py --fetch && python3 kalshi15m.py   # ~30 min download
python3 dual_momentum.py --self-test && python3 dual_momentum.py
python3 high_holidays.py --self-test && python3 high_holidays.py
python3 overnight.py --self-test && python3 overnight.py
python3 faber.py --self-test && python3 faber.py
git clone --depth 1 https://github.com/timothycarambat/senate-stock-watcher-data data/congress/senate-repo
python3 copy_congress.py --self-test && python3 copy_congress.py
python3 kalshi_model.py --self-test && python3 kalshi_model.py --search   # needs kalshi15m --fetch first

python3 make_charts.py && python3 make_charts.py --crypto \
  && python3 make_charts.py --kalshi && python3 make_charts.py --momentum \
  && python3 make_charts.py --congress && python3 make_charts.py --holidays \
  && python3 make_charts.py --overnight && python3 make_charts.py --faber
```

## Layout

- `backtest.py` — stock mean-reversion engine, self-tests, reporting
- `crypto_trend.py` — crypto trend-filter test, self-tests
- `kalshi15m.py` — Kalshi 15-minute markets test: downloader, strategies, self-tests
- `dual_momentum.py` — monthly dual momentum test, self-tests
- `copy_congress.py` — copy-Congress test (NANC + Senate disclosures), self-tests
- `high_holidays.py` — Rosh Hashanah–Yom Kippur test, self-tests
- `kalshi_model.py` — pre-registered Kalshi model search, self-tests
- `overnight.py` — buy-the-close/sell-the-open test, self-tests
- `faber.py` — Faber 10-month trend allocation test, self-tests
- `make_charts.py` — renders the README charts
- `artifacts/` — raw Robinhood MCP schema dump (source of truth), checksum, capability notes
- `docs/preregistration-*.md` — rules written before each follow-up test
- `docs/results/` — test outputs
- `docs/proposals.md` — research on what others run, and candidate next versions (not applied)
- `CLAUDE.md` — the working rules given to the AI coding assistant (a snapshot from the start of the project; its status section is out of date by design)

Not investment advice. This is an experiment, and its conclusion is negative.


---

**📡 free trading signals — daily picks** → https://194-242-56-10.sslip.io/m/gh
