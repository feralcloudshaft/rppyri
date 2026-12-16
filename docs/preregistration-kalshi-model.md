# Pre-registration: searching for a working Kalshi 15-minute model (v8-kalshi-model)

**Written and committed before downloading any Kalshi data from before 2026-06-22
and before downloading any BTC spot price history.** The only data looked at: the
count and date range of archived markets (2025-12-10 → 2026-07-24 in the archive).

## Why this design

"Find a model that works" is how most fake trading edges are made: try enough
ideas on the same data, and one will look good by luck. So the **search itself**
is fixed here, in advance:

1. **Search set** (data already seen in experiment 3): markets opening
   2026-06-22 → 2026-09-20. Try every configuration in the grid below and pick
   exactly one winner by a fixed rule.
2. **Holdout** (never downloaded): markets opening **2025-12-10 → 2026-06-21**.
   Run the single winner once. Only the holdout decides the verdict.

## The model family: "fair value vs the quote"

This is what the successful bots describe: estimate the true probability from
Bitcoin's live price, and buy when Kalshi's price is cheap relative to it.

At minute *k* of a window (strike *K* = the market's `floor_strike`, spot *S* =
Coinbase BTC-USD 1-minute close at the same minute, *τ* = 15 − *k* minutes left):

    p_yes = Φ( ln(S/K) / (σ · √τ) )

σ = standard deviation of the previous *W* one-minute Coinbase log returns.

- edge_yes = p_yes − YES ask − fee(YES ask)
- edge_no = (1 − p_yes) − NO ask − fee(NO ask)

If the larger edge exceeds threshold θ, buy that side (one contract), hold to
settlement. At most one trade per market. Fees, quotes and "usable quote" rules are
identical to experiment 3 (0.07·P·(1−P), unrounded).

**Grid (105 configurations):**
- entry minute k ∈ {2, 4, 6, 8, 10, 12, 13}
- vol window W ∈ {30, 60, 240} minutes
- threshold θ ∈ {0, 2, 4, 6, 8} cents

## Selection rule (search set)

Score each configuration by **lower = mean daily P&L − 2.4 × its standard error**
(daily P&L as in experiment 3), among configurations with ≥ 300 trades. The winner is
the highest score; ties go to the larger θ, then larger k, then larger W.

If the winner's score is **≤ 0**, no configuration works even in-sample. The verdict
is then **Reject**, and the holdout is **not** downloaded, which keeps it unused for a
future idea.

## Holdout test (decides the verdict)

Run the winner once on the holdout. **Pass** only if all hold:
1. at least 300 trades;
2. mean daily P&L − **2.0** × SE > 0 (one pre-chosen model, so no multiple-testing penalty);
3. mean daily P&L > 0 in both halves of the holdout.

## Data

- Kalshi: same endpoints and minute-close quotes as experiment 3, plus each market's `floor_strike`.
- BTC spot: Coinbase Exchange public 1-minute candles (BTC-USD), read-only, no account.
  Kalshi settles on the CF Benchmarks BRTI index; Coinbase is one of its inputs and a
  close proxy.

## Known limits

- **Latency:** both prices are snapshots at the same minute close. Real bots react in
  milliseconds, so an edge that shows up here may be gone before a real order arrives.
  That's why a pass earns only **paper trading on live quotes**, never real money.
- Quoted size is ignored, and so is Coinbase-vs-BRTI basis risk.
