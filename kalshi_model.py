#!/usr/bin/env python3
# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""
Pre-registered search for a Kalshi 15-minute model (v8-kalshi-model).

Rules, grid, selection rule and pass/fail are frozen in
docs/preregistration-kalshi-model.md, committed before the holdout Kalshi data
or any BTC spot history was downloaded.

  fair p_yes = Phi( ln(S/K) / (sigma * sqrt(tau)) )   (S: Coinbase BTC-USD)
  buy the side whose (fair - ask - fee) exceeds theta; hold to settlement

Usage:
    python3 kalshi_model.py --self-test   # offline
    python3 kalshi_model.py --search      # fetch spot + strikes, search (~5 min)
    python3 kalshi_model.py --holdout     # only if the search winner scored > 0
"""
import argparse
import itertools
import json
import math
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import kalshi15m as k15

P = {
    "search": ("2026-06-22T00:00:00Z", "2026-09-20T23:45:00Z"),
    "holdout": ("2025-12-10T00:00:00Z", "2026-06-21T23:45:00Z"),
    "minutes": (2, 4, 6, 8, 10, 12, 13),
    "vol_windows": (30, 60, 240),
    "thresholds": (0.00, 0.02, 0.04, 0.06, 0.08),
    "min_trades": 300,
    "search_z": 2.4,
    "holdout_z": 2.0,
}
CACHE = {"search": Path("data/kalshi"), "holdout": Path("data/kalshi_holdout")}
SPOT = Path("data/btc")
COINBASE = "https://api.exchange.coinbase.com/products/BTC-USD/candles"


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def fair_yes(spot, strike, sigma, tau):
    if not (sigma > 0 and tau > 0 and spot > 0 and strike > 0):
        return None
    return phi(math.log(spot / strike) / (sigma * math.sqrt(tau)))


# ------------------------------------------------------------- data

def list_markets(start, end):
    """Settled KXBTC15M markets opening in [start, end], with floor_strike."""
    lo, hi = pd.Timestamp(start), pd.Timestamp(end)
    by_ticker = {}
    for path, extra in (("/historical/markets", {}), ("/markets", {"status": "settled"})):
        cursor = None
        while True:
            params = {"series_ticker": k15.SERIES, "limit": 1000,
                      "min_close_ts": k15.ts(start) + 900,
                      "max_close_ts": k15.ts(end) + 900, **extra}
            if cursor:
                params["cursor"] = cursor
            d = k15.get(path, params)
            for m in d["markets"]:
                if lo <= pd.Timestamp(m["open_time"]) <= hi:
                    by_ticker.setdefault(m["ticker"], {
                        "ticker": m["ticker"], "open_time": m["open_time"],
                        "close_time": m["close_time"], "result": m["result"],
                        "floor_strike": m.get("floor_strike"),
                        "historical": path.startswith("/historical")})
            cursor = d.get("cursor")
            if not cursor or not d["markets"]:
                break
    return list(by_ticker.values())


def fetch_kalshi(which):
    cache = CACHE[which]
    (cache / "candles").mkdir(parents=True, exist_ok=True)
    meta = cache / "meta.json"
    if not meta.exists():
        meta.write_text(json.dumps(list_markets(*P[which])))
    markets = json.loads(meta.read_text())
    todo = [m for m in markets if not (cache / "candles" / f"{m['ticker']}.json").exists()]

    def one(m):
        path = (f"/historical/markets/{m['ticker']}/candlesticks" if m["historical"]
                else f"/series/{k15.SERIES}/markets/{m['ticker']}/candlesticks")
        try:
            d = k15.get(path, {"start_ts": k15.ts(m["open_time"]),
                               "end_ts": k15.ts(m["close_time"]), "period_interval": 1})
        except SystemExit:
            return m["ticker"]
        (cache / "candles" / f"{m['ticker']}.json").write_text(
            json.dumps(d.get("candlesticks", [])))

    failed = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, bad in enumerate(pool.map(one, todo)):
            if bad:
                failed.append(bad)
            if i % 1000 == 0:
                print(f"  kalshi {which}: {i}/{len(todo)}", flush=True)
    print(f"  kalshi {which}: {len(markets)} markets, {len(failed)} failed")


def fetch_spot(which):
    """Coinbase BTC-USD 1-minute closes, indexed by minute-CLOSE epoch seconds."""
    SPOT.mkdir(parents=True, exist_ok=True)
    f = SPOT / f"coinbase_1m_{which}.csv"
    if f.exists():
        return
    start = pd.Timestamp(P[which][0]) - pd.Timedelta(days=1)
    end = pd.Timestamp(P[which][1]) + pd.Timedelta(hours=1)
    chunks = pd.date_range(start, end, freq="300min")

    def one(t0):
        t1 = t0 + pd.Timedelta(minutes=299)
        url = f"{COINBASE}?granularity=60&start={t0.isoformat()}&end={t1.isoformat()}"
        for attempt in range(6):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "trading-lab"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    return json.load(r)
            except (urllib.error.URLError, TimeoutError):
                time.sleep(2 ** attempt)
        raise SystemExit(f"coinbase failed: {url}")

    rows = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, data in enumerate(pool.map(one, chunks)):
            rows += [(c[0] + 60, c[4]) for c in data]     # bucket start -> close time
            if i % 200 == 0:
                print(f"  coinbase {which}: {i}/{len(chunks)}", flush=True)
    df = pd.DataFrame(rows, columns=["t", "close"]).drop_duplicates("t").sort_values("t")
    df.to_csv(f, index=False)
    print(f"  coinbase {which}: {len(df)} minutes")


def load(which):
    """Markets with quotes (minute -> (yes_bid, yes_ask)), strike, result,
    and the spot series (minute-close epoch -> close, forward-filled)."""
    cache = CACHE[which]
    spot = pd.read_csv(SPOT / f"coinbase_1m_{which}.csv").set_index("t")["close"]
    grid = np.arange(spot.index.min(), spot.index.max() + 60, 60)
    spot = spot.reindex(grid).ffill()
    markets = []
    for m in json.loads((cache / "meta.json").read_text()):
        f = cache / "candles" / f"{m['ticker']}.json"
        if m["result"] not in ("yes", "no") or not f.exists() or not m["floor_strike"]:
            continue
        t0 = k15.ts(m["open_time"])
        quotes = {}
        for c in json.loads(f.read_text()):
            kk = (c["end_period_ts"] - t0) // 60
            try:
                yb, ya = c["yes_bid"], c["yes_ask"]
                quotes[kk] = (float(yb.get("close_dollars", yb.get("close"))),
                              float(ya.get("close_dollars", ya.get("close"))))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        markets.append({"t0": t0, "open": pd.Timestamp(m["open_time"]).tz_convert(None),
                        "strike": float(m["floor_strike"]), "quotes": quotes,
                        "result": m["result"]})
    return markets, spot


# ------------------------------------------------------------- model

def features(markets, spot, k, w):
    """For each market: (day, p_yes, yes_bid, yes_ask, result) at minute k."""
    lr = np.log(spot).diff()
    vol = lr.rolling(w).std()           # uses returns ending at or before t only
    rows = []
    for m in markets:
        q = m["quotes"].get(k)
        t = m["t0"] + 60 * k
        if not k15.usable(q) or t not in spot.index:
            continue
        p = fair_yes(spot.at[t], m["strike"], vol.at[t], 15 - k)
        if p is None:
            continue
        rows.append((m["t0"], m["open"].normalize(), p, q[0], q[1], m["result"]))
    return pd.DataFrame(rows, columns=["t0", "day", "p", "yb", "ya", "result"])


def trades(f, theta):
    """Net P&L per contract for markets where the best edge exceeds theta."""
    if f.empty:
        return pd.DataFrame(columns=["day", "pnl"])
    fee = lambda x: 0.07 * x * (1 - x)
    na = 1 - f["yb"]
    e_yes = f["p"] - f["ya"] - fee(f["ya"])
    e_no = (1 - f["p"]) - na - fee(na)
    buy_yes = e_yes >= e_no
    edge = np.where(buy_yes, e_yes, e_no)
    ask = np.where(buy_yes, f["ya"], na)
    won = np.where(buy_yes, f["result"] == "yes", f["result"] == "no")
    sel = edge > theta
    pnl = won.astype(float) - ask - fee(ask)
    return pd.DataFrame({"day": f["day"][sel].values, "pnl": pnl[sel]})


def score(t, z):
    if len(t) == 0:
        return {"n": 0, "lower": -np.inf}
    daily = t.groupby("day")["pnl"].sum()
    se = daily.std(ddof=1) / math.sqrt(len(daily)) if len(daily) > 1 else np.inf
    days = daily.index
    mid = days[0] + (days[-1] - days[0]) / 2
    return {"n": len(t), "per_trade": t["pnl"].mean(), "win": (t["pnl"] > 0).mean(),
            "daily": daily.mean(), "lower": daily.mean() - z * se,
            "h1": daily[days <= mid].mean(), "h2": daily[days > mid].mean()}


def search(markets, spot, out=print):
    results = []
    for k, w in itertools.product(P["minutes"], P["vol_windows"]):
        f = features(markets, spot, k, w)
        for th in P["thresholds"]:
            s = score(trades(f, th), P["search_z"])
            results.append({"k": k, "w": w, "theta": th, **s})
    r = pd.DataFrame(results)
    ok = r[r["n"] >= P["min_trades"]]
    best = ok.sort_values(["lower", "theta", "k", "w"],
                          ascending=[False, False, False, False]).iloc[0]
    out(f"\n  searched {len(r)} configurations; {len(ok)} had >= {P['min_trades']} trades")
    top = ok.sort_values("lower", ascending=False).head(5)
    out(f"  {'k':>3}{'W':>5}{'theta':>7}{'trades':>8}{'win%':>7}{'c/trade':>9}"
        f"{'$/day':>8}{'lower':>8}")
    for _, x in top.iterrows():
        out(f"  {int(x.k):>3}{int(x.w):>5}{x.theta*100:>6.0f}c{int(x.n):>8}"
            f"{x.win*100:>6.0f}%{x.per_trade*100:>+8.2f}c{x.daily:>+8.2f}{x.lower:>+8.2f}")
    out(f"  positive lower bound: {(ok['lower'] > 0).sum()} of {len(ok)} configurations")
    return best, r


# ------------------------------------------------------------- self-test

def _synth_world(n_markets, mispricing, seed):
    """Spot random walk + markets quoted at the model's own fair value minus
    `mispricing` (cents) on the side the model favors."""
    rng = np.random.default_rng(seed)
    t_start = 1_700_000_000 - (1_700_000_000 % 900)
    n_min = n_markets * 15 + 300
    sig = 0.0008
    closes = 50_000 * np.exp(np.cumsum(rng.normal(0, sig, n_min)))
    t = t_start - 300 * 60 + 60 * np.arange(1, n_min + 1)
    spot = pd.Series(closes, index=t)
    lr = np.log(spot).diff()
    markets = []
    for i in range(n_markets):
        t0 = t_start + 900 * i
        strike = spot.at[t0]
        res = "yes" if spot.at[t0 + 900] >= strike else "no"
        quotes = {}
        for kk in range(1, 15):
            tt = t0 + 60 * kk
            p = fair_yes(spot.at[tt], strike, lr.loc[:tt].tail(60).std(), 15 - kk)
            p = min(max(p, 0.03), 0.97)
            if p >= 0.5:
                quotes[kk] = (p - 0.01 - mispricing, p + 0.01 - mispricing)
            else:
                quotes[kk] = (p - 0.01 + mispricing, p + 0.01 + mispricing)
        markets.append({"t0": t0, "open": pd.Timestamp(t0, unit="s"), "strike": strike,
                        "quotes": quotes, "result": res})
    return markets, spot


def self_test():
    print("\n[1] Fair-value formula")
    assert abs(fair_yes(100, 100, 0.001, 5) - 0.5) < 1e-12
    assert fair_yes(101, 100, 0.001, 5) > 0.99 and fair_yes(99, 100, 0.001, 5) < 0.01
    assert fair_yes(100, 100, 0, 5) is None
    print("    at-the-money = 0.5, deep in/out -> 1/0, bad input -> None . PASS")

    print("\n[2] Fairly priced markets: no edge found")
    mk, spot = _synth_world(1500, 0.0, 11)
    t = trades(features(mk, spot, 8, 60), 0.02)
    assert len(t) < 30, len(t)
    print(f"    {len(t)} trades at 2c threshold on fair quotes ............. PASS")

    print("\n[3] Planted 6c mispricing: found, and it pays")
    mk, spot = _synth_world(1500, 0.06, 12)
    t = trades(features(mk, spot, 8, 60), 0.02)
    s = score(t, 2.0)
    assert s["n"] > 500 and s["per_trade"] > 0.02, s
    print(f"    {s['n']} trades, {s['per_trade']*100:+.2f}c/trade ....................... PASS")

    print("\n[4] Future spot can't change a minute-k decision")
    mk, spot = _synth_world(300, 0.03, 13)
    cut = mk[150]["t0"] + 360                     # market 150, minute 6
    spot2 = spot.copy()
    spot2.loc[spot2.index > cut] *= 1.5 * np.exp(np.linspace(0, 1, (spot2.index > cut).sum()))
    f1, f2 = features(mk, spot, 6, 30), features(mk, spot2, 6, 30)
    keep1, keep2 = f1[f1["t0"] <= mk[150]["t0"]], f2[f2["t0"] <= mk[150]["t0"]]
    pd.testing.assert_frame_equal(keep1, keep2)
    assert not f1[f1["t0"] > mk[150]["t0"]]["p"].equals(f2[f2["t0"] > mk[150]["t0"]]["p"])
    print(f"    {len(keep1)} decisions unchanged when every later price is corrupted . PASS")
    print("\nAll self-tests passed.\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--search", action="store_true")
    ap.add_argument("--holdout", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
        return
    if a.search:
        fetch_kalshi("search")
        fetch_spot("search")
        mk, spot = load("search")
        print("=" * 72)
        print("  KALSHI MODEL SEARCH — pre-registered (v8), SEARCH SET")
        print("  rules: docs/preregistration-kalshi-model.md")
        print(f"  {len(mk)} markets {P['search'][0][:10]} to {P['search'][1][:10]}")
        print("=" * 72)
        best, _ = search(mk, spot)
        print(f"\n  WINNER: minute {int(best.k)}, vol window {int(best.w)}, "
              f"threshold {best.theta*100:.0f}c   lower bound {best.lower:+.3f}")
        if best.lower <= 0:
            print("  No configuration has a positive lower bound even in-sample.")
            print("  VERDICT: REJECT (holdout not downloaded, per pre-registration)")
        else:
            print("  Positive in-sample. Next: python3 kalshi_model.py --holdout")
        (CACHE["search"] / "winner.json").write_text(json.dumps(
            {"k": int(best.k), "w": int(best.w), "theta": float(best.theta),
             "lower": float(best.lower)}))
        print()
        return
    if a.holdout:
        win = json.loads((CACHE["search"] / "winner.json").read_text())
        if win["lower"] <= 0:
            raise SystemExit("Search winner was not positive; holdout stays unused.")
        fetch_kalshi("holdout")
        fetch_spot("holdout")
        mk, spot = load("holdout")
        s = score(trades(features(mk, spot, win["k"], win["w"]), win["theta"]),
                  P["holdout_z"])
        ok = (s["n"] >= P["min_trades"] and s["lower"] > 0
              and s["h1"] > 0 and s["h2"] > 0)
        print("=" * 72)
        print("  KALSHI MODEL — HOLDOUT (decides the verdict)")
        print(f"  model: minute {win['k']}, vol window {win['w']}, threshold "
              f"{win['theta']*100:.0f}c   {len(mk)} markets "
              f"{P['holdout'][0][:10]} to {P['holdout'][1][:10]}")
        print("=" * 72)
        print(f"  trades {s['n']}  win {s['win']*100:.0f}%  "
              f"{s['per_trade']*100:+.2f}c/trade  ${s['daily']:+.2f}/day")
        print(f"  lower bound (mean - 2 se) {s['lower']:+.3f}   halves "
              f"{s['h1']:+.2f} / {s['h2']:+.2f}")
        print(f"\n  VERDICT: {'PASS' if ok else 'REJECT'}")
        print("  A PASS earns paper trading on live quotes, never real money.\n")


if __name__ == "__main__":
    main()
