#!/usr/bin/env python3
# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Monthly dual momentum test (v5-dual-momentum).

Rules and pass/fail criteria are frozen in docs/preregistration-dual-momentum.md,
committed before the EFA/AGG/SHY data was downloaded.

  Each month-end close: if SPY 12m return > SHY 12m return, hold the better of
  SPY/EFA by 12m return; otherwise hold AGG. Trade at the next open.

Usage:
    python3 dual_momentum.py --self-test    # offline
    python3 dual_momentum.py                # downloads SPY, EFA, AGG, SHY
"""
import argparse

import numpy as np
import pandas as pd

P = {
    "lookback": 252,
    "neighbors": (126, 189),
    "neighbors_required": 1,
    "cost_bps": 10.0,
    "stress_cost_bps": 50.0,
    "max_dd_ratio": 0.6,
    "min_switches": 6,
    "primary": ("2015-01-01", "2026-08-31"),
    "replication": ("2004-01-01", "2014-12-31"),
    "periods_per_year": 252,
}
ASSETS = ("SPY", "EFA", "AGG", "SHY")


# ------------------------------------------------------------- engine

def month_end_days(index):
    """Last trading day of each calendar month present in the index."""
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby(index.to_period("M")).max().values)


def targets(closes, lookback):
    """Holding chosen at each month-end close: 'SPY', 'EFA' or 'AGG'."""
    mom = closes / closes.shift(lookback) - 1
    out = {}
    for d in month_end_days(closes.index):
        m = mom.loc[d]
        if m[["SPY", "EFA", "SHY"]].isna().any():
            continue
        if m["SPY"] > m["SHY"]:
            out[d] = "SPY" if m["SPY"] >= m["EFA"] else "EFA"
        else:
            out[d] = "AGG"
    return pd.Series(out, dtype=object)


def simulate(opens, closes, start, end, lookback, cost_bps):
    """Open-to-open simulation. A month-end signal takes effect at the next
    day's open. Returns (strategy equity, SPY benchmark equity, switches)."""
    cost = cost_bps / 10_000.0
    tg = targets(closes, lookback)
    idx = opens.index
    # holding over [open_t, open_t+1] = latest signal dated strictly before t
    hold = tg.reindex(idx).shift(1).ffill()
    days = idx[(idx >= pd.Timestamp(start)) & (idx <= pd.Timestamp(end))]
    days = days[days < idx[-1]]                   # need a next open
    if len(days) == 0 or pd.isna(hold.loc[days[0]]):
        raise SystemExit("No signal available at the start of the period.")

    oo = opens.shift(-1) / opens - 1.0
    eq, prev, switches, v = [], None, 0, 1.0
    for d in days:
        h = hold.loc[d]
        if prev is None:
            v *= (1 - cost)
        elif h != prev:
            v *= (1 - cost) ** 2
            switches += 1
        r = oo.at[d, h]
        if pd.isna(r):
            raise SystemExit(f"No price for {h} on {d.date()}.")
        v *= 1 + r
        eq.append(v)
        prev = h
    eq = pd.Series(eq, index=days)
    bench = (1 + oo.loc[days, "SPY"]).cumprod() * (1 - cost)
    return eq, bench, switches


def stats(eq):
    r = pd.concat([pd.Series([eq.iloc[0] - 1], index=[eq.index[0]]),
                   eq.pct_change().dropna()])
    yrs = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    sd = r.std()
    return {"total": eq.iloc[-1] - 1,
            "cagr": eq.iloc[-1] ** (1 / yrs) - 1,
            "sharpe": r.mean() / sd * np.sqrt(P["periods_per_year"]) if sd > 0 else 0.0,
            "maxdd": (eq / eq.cummax().clip(lower=1.0) - 1).min()}


def run(opens, closes, period, lookback=None, cost_bps=None):
    eq, bench, sw = simulate(opens, closes, *period,
                             lookback or P["lookback"],
                             P["cost_bps"] if cost_bps is None else cost_bps)
    return stats(eq), stats(bench), sw, eq, bench


# ------------------------------------------------------------- verdict

def block(name, s, b, sw, eq, out):
    out(f"\n  {name}  {eq.index[0].date()} to {eq.index[-1].date()}"
        f"  ({(eq.index[-1] - eq.index[0]).days / 365.25:.1f}y)")
    out(f"  {'':22}{'DUAL MOM':>12}{'SPY':>12}")
    out(f"  {'total return':22}{s['total']*100:>11.0f}%{b['total']*100:>11.0f}%")
    out(f"  {'CAGR':22}{s['cagr']*100:>11.1f}%{b['cagr']*100:>11.1f}%")
    out(f"  {'Sharpe':22}{s['sharpe']:>12.2f}{b['sharpe']:>12.2f}")
    out(f"  {'max drawdown':22}{s['maxdd']*100:>11.1f}%{b['maxdd']*100:>11.1f}%")
    out(f"  {'switches':22}{sw:>12}")


def report(opens, closes, out=print):
    out("=" * 60)
    out("  MONTHLY DUAL MOMENTUM — pre-registered test (v5)")
    out("  rules: docs/preregistration-dual-momentum.md")
    out(f"  lookback {P['lookback']}d, {P['cost_bps']:.0f}bp per side")
    out("=" * 60)

    s, b, sw, eq, _ = run(opens, closes, P["primary"])
    block("PRIMARY (post-publication)", s, b, sw, eq, out)
    sharpe_ok = s["sharpe"] >= b["sharpe"]
    dd_ok = s["maxdd"] >= P["max_dd_ratio"] * b["maxdd"]

    out("\n  robustness")
    ss, sb, *_ = run(opens, closes, P["primary"], cost_bps=P["stress_cost_bps"])
    cost_ok = ss["sharpe"] >= sb["sharpe"]
    out(f"    {P['stress_cost_bps']:.0f}bp/side: Sharpe {ss['sharpe']:.2f} vs SPY "
        f"{sb['sharpe']:.2f}  {'ok' if cost_ok else 'FAIL'}")
    n_ok = 0
    for lb in P["neighbors"]:
        ns, nb, *_ = run(opens, closes, P["primary"], lookback=lb)
        ok = ns["sharpe"] >= nb["sharpe"]
        n_ok += ok
        out(f"    lookback {lb}d: Sharpe {ns['sharpe']:.2f} vs SPY "
            f"{nb['sharpe']:.2f}  {'ok' if ok else 'no'}")
    nb_ok = n_ok >= P["neighbors_required"]
    out(f"    neighbors passing: {n_ok}/{len(P['neighbors'])}  "
        f"{'ok' if nb_ok else 'FAIL'}")
    mid = eq.index[0] + (eq.index[-1] - eq.index[0]) / 2
    h1, h2 = eq[eq.index <= mid], eq[eq.index > mid]
    s1, s2 = stats(h1 / h1.iloc[0])["sharpe"], stats(h2 / h1.iloc[-1])["sharpe"]
    halves_ok = s1 > 0 and s2 > 0
    out(f"    halves: Sharpe {s1:.2f} / {s2:.2f}  {'ok' if halves_ok else 'FAIL'}")

    rs, rb, rsw, req, _ = run(opens, closes, P["replication"])
    block("REPLICATION (overlaps the book's research period)", rs, rb, rsw, req, out)
    rep_ok = rs["sharpe"] >= rb["sharpe"]
    out(f"  replication: {'ok' if rep_ok else 'REJECT'}")

    if sw < P["min_switches"]:
        v = "INCONCLUSIVE"
    elif not sharpe_ok:
        v = "REJECT"
    elif not (cost_ok and nb_ok and halves_ok and rep_ok):
        v = "FRAGILE"
    elif not dd_ok:
        v = "PARTIAL"
    else:
        v = "PASS"
    out(f"\n  main rule: Sharpe {'ok' if sharpe_ok else 'FAIL'}, drawdown "
        f"{'ok' if dd_ok else 'FAIL'} (needs <= {P['max_dd_ratio']:.0%} of SPY's)")
    out("\n" + "=" * 60)
    out(f"  VERDICT: {v}")
    out("  A PASS earns automated paper trading, not real money.")
    out("=" * 60 + "\n")
    return v


# ------------------------------------------------------------- self-test

def _synth(seed, n=2600, drifts=(0.0004, 0.0002, 0.0001, 0.00005)):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2003-01-01", periods=n)
    closes, opens = {}, {}
    for a, mu in zip(ASSETS, drifts):
        c = 100 * np.exp(np.cumsum(rng.normal(mu, 0.01, n)))
        closes[a] = c
        opens[a] = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.001, n))
    return pd.DataFrame(opens, index=idx), pd.DataFrame(closes, index=idx)


def self_test():
    print("\n[1] Month-end selection")
    idx = pd.bdate_range("2020-01-01", "2020-04-30")
    me = month_end_days(idx)
    assert list(me.strftime("%m-%d")) == ["01-31", "02-28", "03-31", "04-30"], me
    print("    last trading day of each month ................. PASS")

    print("\n[2] Future-data invariance (lookahead detector)")
    o, c = _synth(3)
    cutoff = pd.Timestamp("2010-01-01")
    o2, c2 = o.copy(), c.copy()
    m = o.index >= cutoff
    o2.loc[m] *= 1e6
    c2.loc[m] = c2.loc[m] * np.linspace(1e6, 1e-6, m.sum())[:, None]
    a, _, _ = simulate(o, c, "2005-01-01", "2012-12-31", 252, 10)
    b, _, _ = simulate(o2, c2, "2005-01-01", "2012-12-31", 252, 10)
    keep = a.index < cutoff - pd.Timedelta(days=4)
    pd.testing.assert_series_equal(a[keep], b[keep])
    print(f"    {int(keep.sum())} pre-cutoff equity points identical ... PASS")

    print("\n[3] Always-SPY reduces to buy-and-hold")
    idx = pd.bdate_range("2003-01-01", periods=1200)
    up = {a: np.linspace(100, 100 * g, 1200) for a, g in
          zip(ASSETS, (3.0, 2.0, 1.2, 1.1))}
    c = pd.DataFrame(up, index=idx)
    o = c.shift(1).bfill()
    eq, bench, sw = simulate(o, c, "2005-01-01", "2007-12-31", 252, 10)
    assert sw == 0 and abs(eq.iloc[-1] - bench.iloc[-1]) < 1e-9
    print("    SPY strongest throughout: strategy == SPY hold ..... PASS")

    print("\n[4] Cost of one switch")
    flat = {a: np.full(1200, 100.0) for a in ASSETS}
    c = pd.DataFrame(flat, index=idx)
    c.loc[c.index >= "2005-06-15", "EFA"] = 200.0     # EFA overtakes SPY
    o = c.copy()
    o.loc[:, "EFA"] = 100.0                           # flat opens: no P&L
    c.loc[:, "SPY"] = np.linspace(100, 110, 1200)     # SPY beats SHY throughout
    o.loc[:, "SPY"] = 100.0
    eq, _, sw = simulate(o, c, "2005-01-01", "2005-12-31", 252, 10)
    want = (1 - 0.001) * (1 - 0.001) ** 2
    assert sw == 1 and abs(eq.iloc[-1] - want) < 1e-12, (sw, eq.iloc[-1], want)
    print("    entry 10bp + one switch 2x10bp, exact .............. PASS")
    print("\nAll self-tests passed.\n")


# ------------------------------------------------------------- data

def fetch():
    import yfinance as yf
    raw = yf.download(list(ASSETS), start="2002-01-01", auto_adjust=True,
                      progress=False, group_by="ticker")
    # keep each fund's own history (AGG starts 2003-09); rows follow SPY
    opens = pd.DataFrame({a: raw[a]["Open"] for a in ASSETS})
    opens = opens[opens["SPY"].notna()]
    closes = pd.DataFrame({a: raw[a]["Close"] for a in ASSETS}).loc[opens.index]
    opens.index = pd.to_datetime(opens.index).tz_localize(None)
    closes.index = opens.index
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
