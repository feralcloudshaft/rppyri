#!/usr/bin/env python3
# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
Kalshi 15-minute Bitcoin markets test (v4-kalshi15m).

Rules and pass/fail criteria are frozen in docs/preregistration-kalshi15m.md,
committed before any price history was downloaded.

Read-only public market data. No account, no orders.

Usage:
    python3 kalshi15m.py --self-test     # offline
    python3 kalshi15m.py --fetch         # download to data/kalshi/ (~15 min)
    python3 kalshi15m.py                 # run the test on the cached data
"""
import argparse
import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

API = "https://api.elections.kalshi.com/trade-api/v2"
SERIES = "KXBTC15M"
CACHE = Path("data/kalshi")

P = {
    "start": "2026-06-22T00:00:00Z",       # first window open (inclusive)
    "end": "2026-09-20T23:45:00Z",         # last window open (inclusive)
    "fee_rate": 0.07,
    "s1_minute": 10,
    "s2_minute": 13, "s2_lo": 0.90, "s2_hi": 0.97,
    "s3_minute": 5, "s3_max_ask": 0.30, "s3_take_profit": 0.15,
    "b0_minute": 1,
    "last_minute": 14,
    "min_trades": 300,
    "z": 2.4,
    "b0_suspect_z": 2.0,
}


def fee(price):
    """Kalshi taker fee per contract, unrounded (favors the strategy)."""
    return P["fee_rate"] * price * (1 - price)


# ------------------------------------------------------------- quotes

def side_quotes(q, side):
    """(bid, ask) for 'yes' or 'no' from a (yes_bid, yes_ask) pair."""
    yb, ya = q
    return (yb, ya) if side == "yes" else (1 - ya, 1 - yb)


def usable(q):
    return q is not None and q[1] < 0.99 and q[0] > 0.01


def settle(side, result):
    return 1.0 if side == result else 0.0


# ------------------------------------------------------------- strategies
# Each takes a market dict {"quotes": {minute: (yes_bid, yes_ask)},
# "result": "yes"|"no"} and returns net P&L per contract, or None (no trade).

def s1_leader(m):
    q = m["quotes"].get(P["s1_minute"])
    if not usable(q):
        return None
    ya, na = side_quotes(q, "yes")[1], side_quotes(q, "no")[1]
    if ya == na:
        return None
    side, ask = ("yes", ya) if ya > na else ("no", na)
    return settle(side, m["result"]) - ask - fee(ask)


def s2_snipe(m):
    q = m["quotes"].get(P["s2_minute"])
    if not usable(q):
        return None
    ya, na = side_quotes(q, "yes")[1], side_quotes(q, "no")[1]
    side, ask = ("yes", ya) if ya > na else ("no", na)
    if not (P["s2_lo"] <= ask <= P["s2_hi"]) or ya == na:
        return None
    return settle(side, m["result"]) - ask - fee(ask)


def s3_cheap_bounce(m):
    q = m["quotes"].get(P["s3_minute"])
    if not usable(q):
        return None
    ya, na = side_quotes(q, "yes")[1], side_quotes(q, "no")[1]
    side, ask = ("yes", ya) if ya <= na else ("no", na)
    if ask > P["s3_max_ask"]:
        return None
    cost = ask + fee(ask)
    for k in range(P["s3_minute"] + 1, P["last_minute"] + 1):
        qk = m["quotes"].get(k)
        if not usable(qk):
            continue
        bid = side_quotes(qk, side)[0]
        if bid >= ask + P["s3_take_profit"]:
            return bid - fee(bid) - cost
    return settle(side, m["result"]) - cost


def b0_baseline(m):
    q = m["quotes"].get(P["b0_minute"])
    if not usable(q):
        return None
    ask = q[1]
    return settle("yes", m["result"]) - ask - fee(ask)


STRATEGIES = {"S1 buy the leader": s1_leader,
              "S2 late snipe": s2_snipe,
              "S3 buy cheap, sell +15c": s3_cheap_bounce}


# ------------------------------------------------------------- evaluation

def trades(markets, fn):
    rows = []
    for m in markets:
        pnl = fn(m)
        if pnl is not None:
            rows.append((m["open"].normalize(), pnl))
    return pd.DataFrame(rows, columns=["day", "pnl"])


def judge(t):
    n = len(t)
    if n == 0:
        return {"n": 0, "verdict": "INCONCLUSIVE"}
    daily = t.groupby("day")["pnl"].sum()
    mean, se = daily.mean(), daily.std(ddof=1) / math.sqrt(len(daily))
    days = daily.index
    mid = days[0] + (days[-1] - days[0]) / 2
    h1, h2 = daily[days <= mid].mean(), daily[days > mid].mean()
    lower = mean - P["z"] * se
    if n < P["min_trades"]:
        v = "INCONCLUSIVE"
    elif lower > 0 and h1 > 0 and h2 > 0:
        v = "PASS"
    else:
        v = "REJECT"
    return {"n": n, "per_trade": t["pnl"].mean(), "win": (t["pnl"] > 0).mean(),
            "daily": mean, "lower": lower, "h1": h1, "h2": h2,
            "days": len(daily), "verdict": v}


def report(markets, out=print):
    out("=" * 72)
    out("  KALSHI 15-MIN BTC — pre-registered test (v4-kalshi15m)")
    out("  rules: docs/preregistration-kalshi15m.md")
    first, last = min(m["open"] for m in markets), max(m["open"] for m in markets)
    out(f"  {len(markets)} settled windows, {first:%Y-%m-%d} to {last:%Y-%m-%d}")
    out("  P&L per 1 contract ($1 payout), after Kalshi taker fees")
    out("=" * 72)

    b = trades(markets, b0_baseline)
    bs = b["pnl"].std(ddof=1) / math.sqrt(len(b))
    b_ok = not (b["pnl"].mean() > P["b0_suspect_z"] * bs)
    out(f"\n  B0 calibration (buy YES at minute 1): n={len(b)}  "
        f"mean {b['pnl'].mean()*100:+.2f}c/trade  (se {bs*100:.2f}c)  "
        f"{'ok' if b_ok else 'SUSPECT'}")
    if not b_ok:
        out("  Baseline is suspiciously positive. No verdicts reported.")
        return None

    out(f"\n  {'strategy':26}{'trades':>7}{'win%':>7}{'c/trade':>9}"
        f"{'$/day':>8}{'lower':>8}{'half1':>7}{'half2':>7}  verdict")
    verdicts = {}
    for name, fn in STRATEGIES.items():
        r = judge(trades(markets, fn))
        verdicts[name] = r
        if r["n"] == 0:
            out(f"  {name:26}{0:>7}  no trades  INCONCLUSIVE")
            continue
        out(f"  {name:26}{r['n']:>7}{r['win']*100:>6.0f}%"
            f"{r['per_trade']*100:>+8.2f}c{r['daily']:>+8.2f}{r['lower']:>+8.2f}"
            f"{r['h1']:>+7.2f}{r['h2']:>+7.2f}  {r['verdict']}")
    out("\n  lower = mean daily P&L - 2.4 x standard error; must be > 0 to pass.")
    out("  Minute-close quotes; real fills against faster bots are likely worse.")
    out("  No result here authorizes live money.\n")
    return verdicts


# ------------------------------------------------------------- data

def get(path, params):
    url = f"{API}{path}?" + "&".join(f"{k}={v}" for k, v in params.items())
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(2 ** attempt)
    raise SystemExit(f"failed: {url}")


def ts(s):
    return int(pd.Timestamp(s).timestamp())


def fetch():
    CACHE.mkdir(parents=True, exist_ok=True)
    listing = CACHE / "markets.json"
    if listing.exists():
        markets = json.loads(listing.read_text())
    else:
        # Kalshi serves markets settled before its historical cutoff from
        # /historical/*, and newer ones from the live endpoints.
        by_ticker = {}
        for path, extra in (("/historical/markets", {}),
                            ("/markets", {"status": "settled"})):
            cursor = None
            while True:
                params = {"series_ticker": SERIES, "limit": 1000,
                          "min_close_ts": ts(P["start"]) + 900,
                          "max_close_ts": ts(P["end"]) + 900, **extra}
                if cursor:
                    params["cursor"] = cursor
                d = get(path, params)
                for m in d["markets"]:
                    row = {k: m[k] for k in ("ticker", "open_time",
                                             "close_time", "result")}
                    row["historical"] = path.startswith("/historical")
                    by_ticker.setdefault(m["ticker"], row)
                cursor = d.get("cursor")
                if not cursor or not d["markets"]:
                    break
        # the historical endpoint ignores the close_ts filters; apply them here
        lo, hi = pd.Timestamp(P["start"]), pd.Timestamp(P["end"])
        markets = [m for m in by_ticker.values()
                   if lo <= pd.Timestamp(m["open_time"]) <= hi]
        listing.write_text(json.dumps(markets))
    print(f"{len(markets)} markets listed")

    candles = CACHE / "candles"
    candles.mkdir(exist_ok=True)
    todo = [m for m in markets
            if not (candles / f"{m['ticker']}.json").exists()]

    def one(m):
        path = (f"/historical/markets/{m['ticker']}/candlesticks"
                if m.get("historical") else
                f"/series/{SERIES}/markets/{m['ticker']}/candlesticks")
        try:
            d = get(path, {"start_ts": ts(m["open_time"]),
                           "end_ts": ts(m["close_time"]), "period_interval": 1})
        except SystemExit:
            return m["ticker"]          # retried out; rerun --fetch to resume
        (candles / f"{m['ticker']}.json").write_text(
            json.dumps(d.get("candlesticks", [])))

    # 4 workers stays well under Kalshi's public read rate limit
    from concurrent.futures import ThreadPoolExecutor
    failed = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, bad in enumerate(pool.map(one, todo)):
            if bad:
                failed.append(bad)
            if i % 500 == 0:
                print(f"  {i}/{len(todo)}")
    if failed:
        print(f"{len(failed)} markets failed; rerun --fetch to retry them")
    print("fetch complete")


def load():
    markets = json.loads((CACHE / "markets.json").read_text())
    lo, hi = pd.Timestamp(P["start"]), pd.Timestamp(P["end"])
    out = []
    for m in markets:
        opened = pd.Timestamp(m["open_time"])
        if not (lo <= opened <= hi) or m["result"] not in ("yes", "no"):
            continue
        f = CACHE / "candles" / f"{m['ticker']}.json"
        if not f.exists():
            continue
        t0 = ts(m["open_time"])
        quotes = {}
        for c in json.loads(f.read_text()):
            k, rem = divmod(c["end_period_ts"] - t0, 60)
            try:
                # live endpoint: "close_dollars"; historical: "close" (dollars)
                yb, ya = c["yes_bid"], c["yes_ask"]
                quotes[k] = (float(yb.get("close_dollars", yb.get("close"))),
                             float(ya.get("close_dollars", ya.get("close"))))
            except (KeyError, TypeError, ValueError):
                continue
        out.append({"open": opened.tz_convert(None), "quotes": quotes,
                    "result": m["result"]})
    return out


# ------------------------------------------------------------- self-test

def _fair_markets(n, seed, half_spread=0.01):
    """Synthetic markets priced at the TRUE probability +/- half_spread.
    With fair prices no taker strategy should make money."""
    rng = np.random.default_rng(seed)
    out = []
    start = pd.Timestamp("2026-01-01")
    for i in range(n):
        steps = rng.normal(0, 1, 15)
        path = np.cumsum(steps)
        quotes = {}
        for k in range(1, 15):
            left = 15 - k
            p = 0.5 * (1 + math.erf(path[k - 1] / math.sqrt(2 * left)))
            p = min(max(p, 0.02), 0.98)
            quotes[k] = (p - half_spread, p + half_spread)
        out.append({"open": start + pd.Timedelta(minutes=15 * i),
                    "quotes": quotes,
                    "result": "yes" if path[-1] > 0 else "no"})
    return out


def self_test():
    print("\n[1] Fee formula")
    assert abs(fee(0.50) - 0.0175) < 1e-12 and fee(0.0) == 0 and fee(1.0) == 0
    print("    0.07 x P x (1-P): 1.75c at 50c, 0 at the edges ...... PASS")

    print("\n[2] Hand-built market, every strategy")
    m = {"open": pd.Timestamp("2026-01-01"), "result": "yes",
         "quotes": {1: (0.49, 0.51), 5: (0.72, 0.74), 6: (0.80, 0.82),
                    10: (0.60, 0.62), 13: (0.93, 0.95)}}
    assert abs(b0_baseline(m) - (1 - 0.51 - fee(0.51))) < 1e-12
    assert abs(s1_leader(m) - (1 - 0.62 - fee(0.62))) < 1e-12
    assert abs(s2_snipe(m) - (1 - 0.95 - fee(0.95))) < 1e-12
    # minute 5: NO ask = 1 - 0.72 = 0.28 <= 0.30, buy NO. Minute 6: NO bid =
    # 1 - 0.82 = 0.18 < 0.43, no exit; later minutes: minute 10 NO bid 0.38,
    # minute 13 NO bid 0.05 -> hold to settlement, YES wins, NO pays 0.
    assert abs(s3_cheap_bounce(m) - (0 - 0.28 - fee(0.28))) < 1e-12
    m2 = dict(m, quotes={**m["quotes"], 6: (0.40, 0.42)})   # NO bid 0.58
    assert abs(s3_cheap_bounce(m2) - (0.58 - fee(0.58) - 0.28 - fee(0.28))) < 1e-12
    print("    B0, S1, S2, S3 hold and S3 take-profit exact ....... PASS")

    print("\n[3] Fairly priced synthetic markets -> no taker edge")
    mk = _fair_markets(20000, 7)
    for name, fn in {"B0": b0_baseline, **STRATEGIES}.items():
        t = trades(mk, fn)
        if len(t) < 200:
            continue
        mean, se = t["pnl"].mean(), t["pnl"].std(ddof=1) / math.sqrt(len(t))
        assert mean < 3 * se, f"{name}: {mean:.4f} > 3se on fair prices"
        print(f"    {name:26} n={len(t):>6}  {mean*100:+.2f}c  (se {se*100:.2f}c)")
    print("    no strategy beats fair prices ...................... PASS")
    print("\nAll self-tests passed.\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    elif a.fetch:
        fetch()
    else:
        report(load())


if __name__ == "__main__":
    main()
