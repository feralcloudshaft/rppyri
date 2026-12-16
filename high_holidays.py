#!/usr/bin/env python3
# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
"Sell Rosh Hashanah, buy Yom Kippur" test (v7-high-holidays).

Rules and pass/fail criteria are frozen in docs/preregistration-rosh-hashanah.md,
committed before this test's data was downloaded.

Usage:
    python3 high_holidays.py --self-test    # offline
    python3 high_holidays.py                # downloads ^GSPC 1949-2026
"""
import argparse
import datetime as dt
import math

import numpy as np
import pandas as pd
from convertdate import hebrew

P = {
    "first_year": 1950,
    "last_year": 2026,
    "split_year": 1988,           # halves: 1950-1987, 1988-2026
    "n_perm": 10_000,
    "seed": 5787,
    "alpha": 0.05,
    "cost_bps": 10.0,
}


def holidays(year):
    """(Rosh Hashanah, Yom Kippur) Gregorian dates for the fall of `year`."""
    h = year + 3761
    rh = dt.date(*hebrew.to_gregorian(h, 7, 1))
    yk = dt.date(*hebrew.to_gregorian(h, 7, 10))
    return pd.Timestamp(rh), pd.Timestamp(yk)


def windows(close):
    """One row per year: sell date, buy date, trading days, window return."""
    idx = close.index
    rows = []
    for y in range(P["first_year"], P["last_year"] + 1):
        rh, yk = holidays(y)
        before = idx[idx < rh]
        after = idx[idx >= yk]
        if len(before) == 0 or len(after) == 0:
            continue
        s, b = before[-1], after[0]
        n = idx.get_loc(b) - idx.get_loc(s)
        rows.append((y, s, b, n, close.at[b] / close.at[s] - 1))
    return pd.DataFrame(rows, columns=["year", "sell", "buy", "days", "ret"])


def null_means(close, w, n_perm, seed):
    """Mean return of n_perm random window sets: each year's window moved to
    a random start in the same calendar year, same trading-day length."""
    rng = np.random.default_rng(seed)
    c = close.values
    years = close.index.year
    sims = np.zeros(n_perm)
    for _, r in w.iterrows():
        pos = np.flatnonzero(years == r["year"])
        pos = pos[pos + r["days"] < len(c)]
        starts = rng.choice(pos, size=n_perm)
        sims += c[starts + r["days"]] / c[starts] - 1
    return sims / len(w)


def strategy_vs_hold(close, w, cost_bps):
    """Total return of holding the index vs stepping out for each window."""
    seg = close.loc[pd.Timestamp(f"{P['first_year']}-01-01"):]
    hold = seg.iloc[-1] / seg.iloc[0]
    cost = cost_bps / 10_000.0
    strat = hold / np.prod(1 + w["ret"].values) * (1 - cost) ** (2 * len(w))
    yrs = (seg.index[-1] - seg.index[0]).days / 365.25
    return hold - 1, strat - 1, hold ** (1 / yrs) - 1, strat ** (1 / yrs) - 1


def report(close, out=print):
    w = windows(close)
    out("=" * 64)
    out('  "SELL ROSH HASHANAH, BUY YOM KIPPUR" — pre-registered test (v7)')
    out("  rules: docs/preregistration-rosh-hashanah.md")
    out(f"  S&P 500 price index, {w['year'].min()}–{w['year'].max()}, {len(w)} years")
    out("=" * 64)

    mean = w["ret"].mean()
    se = w["ret"].std(ddof=1) / math.sqrt(len(w))
    sims = null_means(close, w, P["n_perm"], P["seed"])
    p = (sims <= mean).mean()
    out(f"\n  window length: {w['days'].min()}–{w['days'].max()} trading days "
        f"(median {int(w['days'].median())})")
    out(f"  mean window return      {mean*100:+.2f}%  (se {se*100:.2f}%)")
    out(f"  random windows, same yr {sims.mean()*100:+.2f}%  on average")
    out(f"  windows that fell       {(w['ret'] < 0).mean()*100:.0f}% of years")
    out(f"  p-value (one-sided)     {p:.3f}   needs < {P['alpha']}")

    h1 = w[w["year"] < P["split_year"]]["ret"].mean()
    h2 = w[w["year"] >= P["split_year"]]["ret"].mean()
    out(f"  halves: {P['first_year']}–{P['split_year']-1} {h1*100:+.2f}%   "
        f"{P['split_year']}–{P['last_year']} {h2*100:+.2f}%   (both must be < 0)")

    ht, st, hc, sc = strategy_vs_hold(close, w, P["cost_bps"])
    out(f"\n  strategy vs holding, {P['cost_bps']:.0f}bp per side:")
    out(f"    hold      total {ht*100:>9.0f}%   annual {hc*100:.2f}%")
    out(f"    strategy  total {st*100:>9.0f}%   annual {sc*100:.2f}%")

    ok1, ok2, ok3 = p < P["alpha"], h1 < 0 and h2 < 0, st > ht
    v = "PASS" if (ok1 and ok2 and ok3) else "REJECT"
    out(f"\n  checks: p-value {'ok' if ok1 else 'FAIL'}, halves "
        f"{'ok' if ok2 else 'FAIL'}, beats holding {'ok' if ok3 else 'FAIL'}")
    out("\n" + "=" * 64)
    out(f"  VERDICT: {v}")
    out("=" * 64 + "\n")
    return v, w


# ------------------------------------------------------------- self-test

def self_test():
    print("\n[1] Holiday dates")
    assert holidays(2023) == (pd.Timestamp("2023-09-16"), pd.Timestamp("2023-09-25"))
    assert holidays(2024) == (pd.Timestamp("2024-10-03"), pd.Timestamp("2024-10-12"))
    assert holidays(2025) == (pd.Timestamp("2025-09-23"), pd.Timestamp("2025-10-02"))
    print("    RH/YK 2023-2025 match the published calendar ..... PASS")

    print("\n[2] Window edges (weekends, holiday on a trading day)")
    idx = pd.bdate_range("2024-09-01", "2024-10-31")
    close = pd.Series(np.arange(len(idx), dtype=float) + 100, index=idx)
    saved = P["first_year"], P["last_year"]
    P["first_year"] = P["last_year"] = 2024
    w = windows(close)
    P["first_year"], P["last_year"] = saved
    # RH 2024-10-03 (Thu): sell at close Wed 10-02. YK 2024-10-12 (Sat): buy Mon 10-14.
    assert w.iloc[0]["sell"] == pd.Timestamp("2024-10-02"), w
    assert w.iloc[0]["buy"] == pd.Timestamp("2024-10-14"), w
    assert w.iloc[0]["days"] == 8
    print("    sell Wed 10-02, buy Mon 10-14 (YK on Sat) ........ PASS")

    print("\n[3] Permutation test detects a planted effect, not a null one")
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("1950-01-01", "2026-12-31")
    r = rng.normal(0.0003, 0.01, len(idx))
    base = pd.Series(100 * np.exp(np.cumsum(r)), index=idx)
    w0 = windows(base)
    p_null = (null_means(base, w0, 2000, 7) <= w0["ret"].mean()).mean()
    rr = r.copy()
    for _, x in w0.iterrows():                       # push every window down 3%
        rr[idx.get_loc(x["buy"])] -= 0.03
    planted = pd.Series(100 * np.exp(np.cumsum(rr)), index=idx)
    w1 = windows(planted)
    p_plant = (null_means(planted, w1, 2000, 7) <= w1["ret"].mean()).mean()
    assert p_plant < 0.01, p_plant
    assert p_null > 0.01, p_null
    print(f"    planted -3%: p={p_plant:.3f}   no effect: p={p_null:.3f} ... PASS")

    print("\n[4] Strategy accounting")
    wt = pd.DataFrame({"ret": [-0.10, 0.10]})
    seg_idx = pd.bdate_range(f"{P['first_year']}-01-02", periods=3)
    s = pd.Series([100.0, 100.0, 121.0], index=seg_idx)
    ht, st, *_ = strategy_vs_hold(s, wt, 0)
    assert abs(ht - 0.21) < 1e-12
    assert abs((1 + st) - 1.21 / (0.9 * 1.1)) < 1e-12
    print("    stepping out of -10% and +10% windows, exact ...... PASS")
    print("\nAll self-tests passed.\n")


def fetch():
    import yfinance as yf
    df = yf.download("^GSPC", start="1949-06-01", auto_adjust=False,
                     progress=False, multi_level_index=False)
    close = df["Close"].dropna()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    return close


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    if ap.parse_args().self_test:
        self_test()
        return
    report(fetch())


if __name__ == "__main__":
    main()
