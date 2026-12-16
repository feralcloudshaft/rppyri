#!/usr/bin/env python3
# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Crypto trend-filter test (v3-crypto-trend).

Rules and pass/fail criteria are frozen in docs/preregistration-crypto.md,
committed before any crypto data was loaded. Do not edit P after a run.

  Signal:    close > SMA(200) at the daily close -> hold, else cash
  Execution: next daily open, 100% in or out
  Cost:      100 bp per side at each switch; benchmark pays one entry cost

Usage:
    python3 crypto_trend.py --self-test     # offline
    python3 crypto_trend.py                 # downloads BTC-USD, ETH-USD
"""
import argparse

import numpy as np
import pandas as pd

P = {
    "sma": 200,
    "cost_bps": 100.0,
    "stress_cost_bps": 200.0,
    "neighbor_smas": (100, 150, 250),
    "neighbors_required": 2,
    "max_dd_ratio": 0.6,
    "min_round_trips": 20,
    "periods_per_year": 365,
}


# ------------------------------------------------------------- engine

def simulate(df, sma, cost_bps):
    """Open-to-open simulation. Position held over [open_t, open_t+1] is the
    signal from close_{t-1}. Returns (strategy equity, benchmark equity,
    round trips), both equity series starting at 1.0 on the first day the
    SMA is valid."""
    cost = cost_bps / 10_000.0
    signal = df["close"] > df["close"].rolling(sma).mean()
    valid = df["close"].rolling(sma).mean().notna()
    first = valid.idxmax()
    if not valid.any():
        raise SystemExit("Not enough history for the SMA.")

    # position during the interval starting at open_t = signal at close_{t-1}
    pos = signal.shift(1).fillna(False).astype(float)
    oo = df["open"].shift(-1) / df["open"] - 1.0   # open_t -> open_t+1

    idx = df.index[df.index > first][:-1]          # need a next open
    pos, oo = pos.loc[idx], oo.loc[idx]
    prev = pos.shift(1).fillna(0.0)
    switches = (pos != prev).astype(float)

    strat = (1 + pos * oo) * (1 - cost * switches)
    eq = strat.cumprod()
    bench = (1 + oo).cumprod() * (1 - cost)
    round_trips = int(((pos == 0) & (prev == 1)).sum())
    return eq, bench, round_trips


def stats(eq, bench_start=1.0):
    r = eq.pct_change().dropna()
    r = pd.concat([pd.Series([eq.iloc[0] / bench_start - 1],
                             index=[eq.index[0]]), r])
    yrs = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    sd = r.std()
    return {
        "total": eq.iloc[-1] - 1,
        "cagr": eq.iloc[-1] ** (1 / yrs) - 1,
        "sharpe": r.mean() / sd * np.sqrt(P["periods_per_year"]) if sd > 0 else 0.0,
        "maxdd": (eq / eq.cummax().clip(lower=1.0) - 1).min(),
    }


def evaluate(df, sma=None, cost_bps=None):
    eq, bench, rt = simulate(df, sma or P["sma"],
                             P["cost_bps"] if cost_bps is None else cost_bps)
    s, b = stats(eq), stats(bench)
    s["round_trips"] = rt
    return s, b, eq, bench


# ------------------------------------------------------------- verdict

def verdict(df, name, out):
    s, b, eq, bench = evaluate(df)
    out(f"\n  {name}  {eq.index[0].date()} to {eq.index[-1].date()}"
        f"  ({(eq.index[-1] - eq.index[0]).days / 365.25:.1f}y)")
    out(f"  {'':22}{'TREND':>12}{'HOLD':>12}")
    out(f"  {'total return':22}{s['total']*100:>11.0f}%{b['total']*100:>11.0f}%")
    out(f"  {'CAGR':22}{s['cagr']*100:>11.1f}%{b['cagr']*100:>11.1f}%")
    out(f"  {'Sharpe':22}{s['sharpe']:>12.2f}{b['sharpe']:>12.2f}")
    out(f"  {'max drawdown':22}{s['maxdd']*100:>11.1f}%{b['maxdd']*100:>11.1f}%")
    out(f"  {'round trips':22}{s['round_trips']:>12}")

    sharpe_ok = s["sharpe"] >= b["sharpe"]
    dd_ok = s["maxdd"] >= P["max_dd_ratio"] * b["maxdd"]   # both negative

    ss, sb, _, _ = evaluate(df, cost_bps=P["stress_cost_bps"])
    cost_ok = ss["sharpe"] >= sb["sharpe"]
    out(f"\n  robustness")
    out(f"    {P['stress_cost_bps']:.0f}bp/side: Sharpe {ss['sharpe']:.2f} vs "
        f"hold {sb['sharpe']:.2f}  {'ok' if cost_ok else 'FAIL'}")

    n_ok = 0
    for n in P["neighbor_smas"]:
        ns, nb, _, _ = evaluate(df, sma=n)
        ok = ns["sharpe"] >= nb["sharpe"]
        n_ok += ok
        out(f"    SMA {n:>3}: Sharpe {ns['sharpe']:.2f} vs hold "
            f"{nb['sharpe']:.2f}  {'ok' if ok else 'no'}")
    neighbors_ok = n_ok >= P["neighbors_required"]
    out(f"    neighbors passing: {n_ok}/{len(P['neighbor_smas'])}  "
        f"{'ok' if neighbors_ok else 'FAIL'}")

    mid = eq.index[0] + (eq.index[-1] - eq.index[0]) / 2
    h1, h2 = eq[eq.index <= mid], eq[eq.index > mid]
    s1 = stats(h1 / h1.iloc[0])["sharpe"]
    s2 = stats(h2 / h1.iloc[-1], bench_start=1.0)["sharpe"]
    halves_ok = s1 > 0 and s2 > 0
    out(f"    halves: Sharpe {s1:.2f} / {s2:.2f}  {'ok' if halves_ok else 'FAIL'}")

    if s["round_trips"] < P["min_round_trips"]:
        v = "INCONCLUSIVE"
    elif not sharpe_ok:
        v = "REJECT"
    elif not (cost_ok and neighbors_ok and halves_ok):
        v = "FRAGILE"
    elif not dd_ok:
        v = "PARTIAL"
    else:
        v = "PASS"
    out(f"\n  main rule: Sharpe {'ok' if sharpe_ok else 'FAIL'}, drawdown "
        f"{'ok' if dd_ok else 'FAIL'} (needs <= {P['max_dd_ratio']:.0%} of hold's)")
    out(f"  => {name}: {v}")
    return v, eq, bench


# ------------------------------------------------------------- self-test

def _synth(seed, n=3000):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2015-01-01", periods=n, freq="D")
    c = 100 * np.exp(np.cumsum(rng.normal(0.001, 0.04, n)))
    o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.002, n))
    return pd.DataFrame({"open": o, "close": c}, index=idx)


def self_test():
    print("\n[1] Future-data invariance (lookahead detector)")
    df = _synth(1)
    cutoff = pd.Timestamp("2020-01-01")
    bad = df.copy()
    bad.loc[bad.index >= cutoff, ["open", "close"]] *= 1e6
    a, _, _ = simulate(df, 200, 100)
    b, _, _ = simulate(bad, 200, 100)
    # the interval starting the day before the cutoff uses the cutoff open
    keep = a.index < cutoff - pd.Timedelta(days=1)
    pd.testing.assert_series_equal(a[keep], b[keep])
    print(f"    {int(keep.sum())} pre-cutoff equity points identical ... PASS")

    print("\n[2] Cost accounting")
    idx = pd.date_range("2020-01-01", periods=400, freq="D")
    flat = pd.DataFrame({"open": 100.0, "close": 100.0}, index=idx)
    flat.iloc[250:, flat.columns.get_loc("close")] = 101.0  # one entry signal
    flat.iloc[251:, flat.columns.get_loc("open")] = 101.0
    eq, bench, rt = simulate(flat, 200, 100)
    assert abs(eq.iloc[-1] - 0.99) < 1e-12, f"one entry should cost 1%, got {eq.iloc[-1]}"
    assert rt == 0, "no exit happened"
    print("    one switch on a flat price costs exactly 100bp ... PASS")

    print("\n[3] Always-in reduces to buy-and-hold")
    up = pd.DataFrame({"open": np.linspace(100, 300, 500),
                       "close": np.linspace(100.2, 300.2, 500)},
                      index=pd.date_range("2020-01-01", periods=500, freq="D"))
    eq, bench, _ = simulate(up, 200, 100)
    assert abs(eq.iloc[-1] - bench.iloc[-1]) < 1e-9, (eq.iloc[-1], bench.iloc[-1])
    print("    steady uptrend: trend == hold after one entry cost . PASS")
    print("\nAll self-tests passed.\n")


# ------------------------------------------------------------- data

def fetch(symbol):
    import yfinance as yf
    df = yf.download(symbol, period="max", auto_adjust=True, progress=False,
                     multi_level_index=False)
    df = df.rename(columns=str.lower)[["open", "close"]].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
        return

    print("=" * 60)
    print("  CRYPTO TREND FILTER — pre-registered test (v3-crypto-trend)")
    print("  rules: docs/preregistration-crypto.md")
    print(f"  SMA {P['sma']}, {P['cost_bps']:.0f}bp per side")
    print("=" * 60)
    results = {}
    for sym in ("BTC-USD", "ETH-USD"):
        results[sym], _, _ = verdict(fetch(sym), sym, print)

    btc, eth = results["BTC-USD"], results["ETH-USD"]
    final = btc
    if btc == "PASS" and eth in ("REJECT", "FRAGILE"):
        final = "FRAGILE (ETH replication failed)"
    print("\n" + "=" * 60)
    print(f"  OVERALL: {final}")
    print("  BTC/ETH are survivors chosen with hindsight. No result here")
    print("  authorizes live money; a PASS earns paper trading only.")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
