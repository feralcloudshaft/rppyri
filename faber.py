#!/usr/bin/env python3
# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Faber 10-month trend-following allocation (v10-faber).

Rules and pass/fail criteria are frozen in docs/preregistration-faber.md,
committed before this test's data was downloaded.

  Month-end: each of SPY, EFA, IEF, VNQ, DBC is "on" if its close > its
  10-month average of month-end closes; on -> 20% in it, off -> 20% in BIL.
  Rebalance at the next open. Benchmark: the same five, 20% each, no timing.

Usage:
    python3 faber.py --self-test   # offline
    python3 faber.py               # downloads the six ETFs
"""
import argparse

import numpy as np
import pandas as pd

P = {
    "risky": ("SPY", "EFA", "IEF", "VNQ", "DBC"),
    "cash": "BIL",
    "months": 10,
    "neighbors": (8, 12),
    "neighbors_required": 1,
    "cost_bps": 10.0,
    "stress_cost_bps": 50.0,
    "max_dd_ratio": 0.6,
    "start": "2008-01-01",
    "end": "2026-08-31",
    "periods_per_year": 252,
}


def month_ends(index):
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby(index.to_period("M")).max().values)


def target_weights(closes, months, timing=True):
    """Target weights decided at each month-end close (DataFrame by date)."""
    me = month_ends(closes.index)
    mc = closes.loc[me, list(P["risky"])]
    sma = mc.rolling(months).mean()
    rows = {}
    for d in me:
        w = pd.Series(0.0, index=list(P["risky"]) + [P["cash"]])
        if timing:
            if sma.loc[d].isna().any():
                continue
            on = mc.loc[d] > sma.loc[d]
            for a in P["risky"]:
                w[a if on[a] else P["cash"]] += 0.2
        else:
            for a in P["risky"]:
                w[a] = 0.2
        rows[d] = w
    return pd.DataFrame(rows).T


def simulate(opens, closes, months, cost_bps, timing=True):
    """Daily open-to-open simulation; weights drift within the month and are
    reset at the first open after each month-end signal."""
    cost = cost_bps / 10_000.0
    tw = target_weights(closes, months, timing)
    idx = opens.index
    oo = (opens.shift(-1) / opens - 1).iloc[:-1]
    # the target set at month-end d takes effect at the next day's open
    effective = {}
    for d, w in tw.iterrows():
        i = idx.searchsorted(d, side="right")
        if i < len(idx) - 1:
            effective[idx[i]] = w
    days = oo.index[(oo.index >= P["start"]) & (oo.index <= P["end"])]
    first = [d for d in days if d in effective]
    if not first:
        raise SystemExit("no signal at start")
    days = days[days >= first[0]]
    cols = list(tw.columns)
    v, cur = 1.0, pd.Series(0.0, index=cols)
    eq = []
    for d in days:
        if d in effective:
            tgt = effective[d]
            v *= 1 - cost * (tgt - cur).abs().sum()
            cur = tgt.copy()
        r = oo.loc[d, cols]
        if r[cur > 0].isna().any():
            raise SystemExit(f"missing price on {d.date()}")
        growth = (cur * (1 + r.fillna(0))).sum()
        v *= growth
        cur = cur * (1 + r.fillna(0)) / growth
        eq.append(v)
    return pd.Series(eq, index=days)


def stats(eq):
    r = pd.concat([pd.Series([eq.iloc[0] - 1], index=[eq.index[0]]),
                   eq.pct_change().dropna()])
    yrs = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    sd = r.std()
    return {"cagr": eq.iloc[-1] ** (1 / yrs) - 1,
            "sharpe": r.mean() / sd * np.sqrt(P["periods_per_year"]) if sd > 0 else 0.0,
            "maxdd": (eq / eq.cummax().clip(lower=1.0) - 1).min(), "total": eq.iloc[-1] - 1}


def report(opens, closes, out=print):
    out("=" * 66)
    out("  FABER 10-MONTH TREND ALLOCATION — pre-registered test (v10)")
    out("  rules: docs/preregistration-faber.md")
    out("=" * 66)
    strat = simulate(opens, closes, P["months"], P["cost_bps"])
    bench = simulate(opens, closes, P["months"], P["cost_bps"], timing=False)
    spy = (opens["SPY"].shift(-1) / opens["SPY"] - 1).loc[strat.index]
    spy = (1 + spy).cumprod() * (1 - P["cost_bps"] / 10_000)
    s, b, x = stats(strat), stats(bench), stats(spy)
    out(f"\n  {strat.index[0].date()} to {strat.index[-1].date()}"
        f"  ({(strat.index[-1] - strat.index[0]).days / 365.25:.1f}y), post-publication")
    out(f"  {'':18}{'FABER':>11}{'SAME 5, HELD':>14}{'SPY*':>9}")
    out(f"  {'annual return':18}{s['cagr']*100:>10.1f}%{b['cagr']*100:>13.1f}%{x['cagr']*100:>8.1f}%")
    out(f"  {'Sharpe':18}{s['sharpe']:>11.2f}{b['sharpe']:>14.2f}{x['sharpe']:>9.2f}")
    out(f"  {'max drawdown':18}{s['maxdd']*100:>10.1f}%{b['maxdd']*100:>13.1f}%{x['maxdd']*100:>8.1f}%")
    out("  * SPY is context only; the verdict compares against the same 5 ETFs held.")

    ss = stats(simulate(opens, closes, P["months"], P["stress_cost_bps"]))
    sb = stats(simulate(opens, closes, P["months"], P["stress_cost_bps"], timing=False))
    n_ok = 0
    out("\n  robustness")
    out(f"    {P['stress_cost_bps']:.0f}bp: Sharpe {ss['sharpe']:.2f} vs {sb['sharpe']:.2f}")
    for m in P["neighbors"]:
        ns = stats(simulate(opens, closes, m, P["cost_bps"]))
        ok = ns["sharpe"] >= b["sharpe"]
        n_ok += ok
        out(f"    {m}-month average: Sharpe {ns['sharpe']:.2f}  {'ok' if ok else 'no'}")
    mid = strat.index[0] + (strat.index[-1] - strat.index[0]) / 2
    h1, h2 = strat[strat.index <= mid], strat[strat.index > mid]
    s1, s2 = stats(h1 / h1.iloc[0])["sharpe"], stats(h2 / h1.iloc[-1])["sharpe"]
    out(f"    halves: Sharpe {s1:.2f} / {s2:.2f}")

    checks = {
        "Sharpe >= same-5 held": s["sharpe"] >= b["sharpe"],
        f"drawdown <= {P['max_dd_ratio']:.0%} of held": s["maxdd"] >= P["max_dd_ratio"] * b["maxdd"],
        f"Sharpe >= held at {P['stress_cost_bps']:.0f}bp": ss["sharpe"] >= sb["sharpe"],
        "lookback neighbors": n_ok >= P["neighbors_required"],
        "both halves Sharpe > 0": s1 > 0 and s2 > 0,
    }
    out("\n  checks")
    for k, v in checks.items():
        out(f"    {k:30} {'ok' if v else 'FAIL'}")
    v = "PASS" if all(checks.values()) else "REJECT"
    out("\n" + "=" * 66)
    out(f"  VERDICT: {v}")
    out("  A PASS earns automated paper trading, not real money.")
    out("=" * 66 + "\n")
    return v, strat, bench, spy


# ------------------------------------------------------------- self-test

def _frame(n=900, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2005-01-03", periods=n)
    cols = list(P["risky"]) + [P["cash"]]
    c = pd.DataFrame({a: 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, n))) for a in cols},
                     index=idx)
    return c.shift(1).bfill(), c


def self_test():
    saved = P["start"]
    P["start"] = "2006-01-01"
    print("\n[1] Signal: above the 10-month average -> on")
    idx = pd.bdate_range("2005-01-03", periods=400)
    c = pd.DataFrame({a: np.linspace(100, 200, 400) for a in list(P["risky"]) + [P["cash"]]},
                     index=idx)
    c["DBC"] = np.linspace(200, 100, 400)           # falling -> off
    tw = target_weights(c, 10)
    last = tw.iloc[-1]
    assert last["DBC"] == 0 and abs(last["BIL"] - 0.2) < 1e-12 and last["SPY"] == 0.2
    print("    rising assets on, falling asset -> its 20% in cash .. PASS")

    print("\n[2] All on == benchmark (same weights, same costs)")
    o = c.shift(1).bfill()
    c2 = c.copy(); c2["DBC"] = np.linspace(100, 200, 400)
    o2 = c2.shift(1).bfill()
    a = simulate(o2, c2, 10, 10)
    b = simulate(o2, c2, 10, 10, timing=False)
    pd.testing.assert_series_equal(a, b.loc[a.index] / b.loc[a.index].iloc[0] * a.iloc[0],
                                   check_names=False, rtol=1e-9)
    print("    identical paths when every asset stays on ........ PASS")

    print("\n[3] Future-data invariance (lookahead detector)")
    o, c = _frame()
    cut = pd.Timestamp("2007-06-01")
    o3, c3 = o.copy(), c.copy()
    m = c.index >= cut
    c3.loc[m] = c3.loc[m] * np.linspace(1, 50, m.sum())[:, None]
    o3.loc[m] = o3.loc[m] * np.linspace(1, 50, m.sum())[:, None]
    e1, e2 = simulate(o, c, 10, 10), simulate(o3, c3, 10, 10)
    keep = e1.index < cut - pd.Timedelta(days=4)
    pd.testing.assert_series_equal(e1[keep], e2[keep])
    print(f"    {int(keep.sum())} pre-cutoff equity points identical ... PASS")

    print("\n[4] Cost: first allocation pays 10bp on 100% traded")
    flat = pd.DataFrame(100.0, index=idx, columns=list(P["risky"]) + [P["cash"]])
    e = simulate(flat, flat, 10, 10, timing=False)
    assert abs(e.iloc[0] - (1 - 0.001)) < 1e-12 and abs(e.iloc[-1] - (1 - 0.001)) < 1e-12
    print("    flat prices: one 10bp charge, then no drift or cost  PASS")
    P["start"] = saved
    print("\nAll self-tests passed.\n")


def fetch():
    import yfinance as yf
    tickers = list(P["risky"]) + [P["cash"]]
    raw = yf.download(tickers, start="2005-01-01", auto_adjust=True, progress=False)
    opens, closes = raw["Open"][tickers], raw["Close"][tickers]
    opens = opens.dropna(subset=["SPY"])
    closes = closes.loc[opens.index]
    for df in (opens, closes):
        df.index = pd.to_datetime(df.index).tz_localize(None)
    return opens, closes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    if ap.parse_args().self_test:
        self_test()
        return
    report(*fetch())


if __name__ == "__main__":
    main()
