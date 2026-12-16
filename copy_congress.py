#!/usr/bin/env python3
# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""
Copy-trading members of Congress (v6-copy-congress).

Rules and pass/fail criteria are frozen in docs/preregistration-copy-congress.md,
committed before this test's price data was downloaded.

  Part A: NANC (ETF copying Democratic members' disclosed trades) vs SPY
  Part B: copy every Senate stock purchase at the next open AFTER its filing
          date, hold 126 trading days, measure excess return over SPY

Usage:
    python3 copy_congress.py --self-test   # offline
    python3 copy_congress.py               # needs data/congress/senate-repo
                                           # (git clone of senate-stock-watcher-data)
"""
import argparse
import glob
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

P = {
    "a_start": "2023-02-08",           # NANC's first full day after launch
    "a_end": "2026-08-31",
    "b_start": "2014-01-01",           # filing dates, inclusive
    "b_end": "2020-12-31",
    "b_split": "2018-01-01",           # halves: 2014-2017 / 2018-2020
    "hold_days": 126,
    "round_trip_cost": 0.002,
    "min_trades": 300,
    "z": 2.0,
}
SENATE = Path("data/congress/senate-repo/data")


# ------------------------------------------------------------- part A

def part_a(close, out):
    """close: DataFrame of adjusted closes with NANC, SPY, QQQ."""
    c = close.loc[P["a_start"]:P["a_end"]].dropna()
    r = c.pct_change().dropna()
    tot = c.iloc[-1] / c.iloc[0] - 1
    sharpe = r.mean() / r.std() * np.sqrt(252)
    mid = c.index[0] + (c.index[-1] - c.index[0]) / 2
    h1 = c.loc[:mid].iloc[-1] / c.iloc[0] - 1
    h2 = c.iloc[-1] / c.loc[:mid].iloc[-1] - 1
    out(f"\n  PART A: NANC (live copy-trading ETF)  {c.index[0].date()} to "
        f"{c.index[-1].date()}  ({(c.index[-1]-c.index[0]).days/365.25:.1f}y)")
    out(f"  {'':18}{'NANC':>10}{'SPY':>10}{'QQQ*':>10}")
    out(f"  {'total return':18}" + "".join(f"{tot[k]*100:>9.1f}%" for k in ("NANC", "SPY", "QQQ")))
    out(f"  {'Sharpe':18}" + "".join(f"{sharpe[k]:>10.2f}" for k in ("NANC", "SPY", "QQQ")))
    out(f"  {'first half':18}" + "".join(f"{h1[k]*100:>9.1f}%" for k in ("NANC", "SPY", "QQQ")))
    out(f"  {'second half':18}" + "".join(f"{h2[k]*100:>9.1f}%" for k in ("NANC", "SPY", "QQQ")))
    out("  * QQQ is context only (NANC leans toward big tech); not part of the verdict.")
    ok = (sharpe["NANC"] > sharpe["SPY"] and tot["NANC"] > tot["SPY"]
          and h1["NANC"] > h1["SPY"] and h2["NANC"] > h2["SPY"])
    out(f"  Part A: {'PASS' if ok else 'REJECT'}")
    return ok


# ------------------------------------------------------------- part B

def clean_ticker(raw):
    """Tickers sometimes arrive wrapped in an HTML link: <a href=...>UNP</a>."""
    tk = re.sub(r"<[^>]+>", "", raw or "").strip().upper()
    return tk


def load_filings(root=SENATE):
    """One row per disclosed Senate stock purchase with filing + trade dates."""
    rows = []
    for f in sorted(glob.glob(str(root / "*.json"))):
        for rep in json.load(open(f)):
            filed = pd.to_datetime(rep.get("date_recieved"), errors="coerce")
            for t in rep.get("transactions") or []:
                tk = clean_ticker(t.get("ticker"))
                if (t.get("type") != "Purchase" or t.get("asset_type") != "Stock"
                        or not tk or tk in ("--", "N/A")):
                    continue
                rows.append({"filed": filed, "traded": pd.to_datetime(
                    t.get("transaction_date"), errors="coerce"),
                    "ticker": tk.replace(".", "-")})
    df = pd.DataFrame(rows).dropna()
    return df[(df["filed"] >= P["b_start"]) & (df["filed"] <= P["b_end"])]


def next_trading_day(cal, day):
    """First trading day strictly AFTER `day` (the public can't act same-day)."""
    i = cal.searchsorted(day, side="right")
    return i if i < len(cal) else None


def copy_trades(filings, opens, date_col="filed"):
    """Excess return per copied purchase. opens: DataFrame incl. SPY."""
    cal = opens.index
    out, dropped = [], 0
    for _, f in filings.iterrows():
        i = next_trading_day(cal, f[date_col])
        t = f["ticker"]
        if i is None or i + P["hold_days"] >= len(cal) or t not in opens:
            dropped += 1
            continue
        en, ex = cal[i], cal[i + P["hold_days"]]
        a, b = opens.at[en, t], opens.at[ex, t]
        if pd.isna(a) or pd.isna(b) or a <= 0:
            dropped += 1
            continue
        spy = opens.at[ex, "SPY"] / opens.at[en, "SPY"] - 1
        out.append({"filed": f["filed"], "entry": en,
                    "excess": b / a - 1 - spy - P["round_trip_cost"]})
    return pd.DataFrame(out), dropped


def clustered(x, groups):
    """Mean and cluster-robust standard error of the mean."""
    n, mean = len(x), x.mean()
    u = pd.Series(x.values - mean).groupby(groups.values).sum()
    g = len(u)
    se = math.sqrt((u ** 2).sum() * g / max(g - 1, 1)) / n
    return mean, se


def judge_b(t):
    month = t["filed"].dt.to_period("M")
    mean, se = clustered(t["excess"], month)
    h1 = t[t["filed"] < P["b_split"]]["excess"].mean()
    h2 = t[t["filed"] >= P["b_split"]]["excess"].mean()
    ok = (len(t) >= P["min_trades"] and mean - P["z"] * se > 0 and h1 > 0 and h2 > 0)
    return mean, se, h1, h2, ok


def part_b(filings, opens, out):
    t, dropped = copy_trades(filings, opens)
    mean, se, h1, h2, ok = judge_b(t)
    out(f"\n  PART B: copy Senate purchases at the next open after FILING, "
        f"hold {P['hold_days']} days")
    out(f"  filings {P['b_start'][:4]}–{P['b_end'][:4]}: {len(filings)} purchases, "
        f"{len(t)} priced, {dropped} dropped (no price data, mostly delisted)")
    out(f"  mean excess return vs SPY   {mean*100:+.2f}% per trade  "
        f"(clustered se {se*100:.2f}%)")
    out(f"  lower bound (mean − 2 se)   {(mean - P['z']*se)*100:+.2f}%   needs > 0")
    out(f"  beat SPY                    {(t['excess'] > 0).mean()*100:.0f}% of trades")
    out(f"  halves: 2014–2017 {h1*100:+.2f}%   2018–2020 {h2*100:+.2f}%")
    out(f"  Part B: {'PASS' if ok else 'REJECT'}")

    ti, _ = copy_trades(filings, opens, date_col="traded")
    mi, si, *_ = judge_b(ti)
    out(f"\n  illustration (NOT the test): entering on the TRANSACTION date")
    out(f"  mean excess {mi*100:+.2f}% per trade (se {si*100:.2f}%), "
        f"vs {mean*100:+.2f}% when entering at disclosure")
    return ok, t, ti


def report(close_a, filings, opens_b, out=print):
    out("=" * 66)
    out("  COPY-TRADING CONGRESS — pre-registered test (v6)")
    out("  rules: docs/preregistration-copy-congress.md")
    out("=" * 66)
    a = part_a(close_a, out)
    b, *_ = part_b(filings, opens_b, out)
    v = "PASS" if (a and b) else "REJECT"
    out("\n" + "=" * 66)
    out(f"  VERDICT: {v}")
    out("=" * 66 + "\n")
    return v


# ------------------------------------------------------------- self-test

def self_test():
    print("\n[1] Entry is strictly after the filing date")
    cal = pd.bdate_range("2020-01-01", periods=10)
    assert cal[next_trading_day(cal, pd.Timestamp("2020-01-01"))] == pd.Timestamp("2020-01-02")
    assert cal[next_trading_day(cal, pd.Timestamp("2020-01-04"))] == pd.Timestamp("2020-01-06")
    print("    Wed filing -> Thu open; Sat filing -> Mon open ..... PASS")

    print("\n[2] Trade arithmetic")
    cal = pd.bdate_range("2019-01-01", periods=300)
    opens = pd.DataFrame({"SPY": np.linspace(100, 110, 300),
                          "AAA": np.linspace(50, 60, 300)}, index=cal)
    saved = P["hold_days"]
    P["hold_days"] = 100
    f = pd.DataFrame({"filed": [cal[9]], "traded": [cal[0]], "ticker": ["AAA"]})
    t, dropped = copy_trades(f, opens)
    P["hold_days"] = saved
    en, ex = 10, 110
    want = (opens["AAA"].iloc[ex] / opens["AAA"].iloc[en] - 1
            - (opens["SPY"].iloc[ex] / opens["SPY"].iloc[en] - 1) - P["round_trip_cost"])
    assert dropped == 0 and abs(t["excess"].iloc[0] - want) < 1e-12
    print("    stock return - SPY return - 0.20% cost, exact ..... PASS")

    print("\n[3] Future prices can't leak into an entry decision")
    opens2 = opens.copy()
    opens2.iloc[:10] *= 1e6                  # corrupt everything BEFORE entry
    P["hold_days"] = 100
    t2, _ = copy_trades(f, opens2)
    P["hold_days"] = saved
    assert abs(t2["excess"].iloc[0] - t["excess"].iloc[0]) < 1e-12
    print("    prices on/before the filing date don't matter ..... PASS")

    print("\n[4] Ticker cleaning")
    assert clean_ticker('<a href="https://finance.yahoo.com/q?s=unp" target="_blank">UNP</a>') == "UNP"
    assert clean_ticker(" brk.b ") == "BRK.B" and clean_ticker(None) == ""
    print("    HTML-wrapped and plain tickers ..................... PASS")

    print("\n[5] Clustered standard error")
    x = pd.Series([1.0, 1.0, -1.0, -1.0])
    g = pd.Series(["a", "a", "b", "b"])
    m, se = clustered(x, g)
    # cluster sums of residuals: +2, -2 -> sqrt((4+4)*2/1)/4 = 1.0
    assert m == 0 and abs(se - 1.0) < 1e-12
    print("    two perfectly correlated clusters -> se = 1.0 ..... PASS")
    print("\nAll self-tests passed.\n")


# ------------------------------------------------------------- data

def fetch_prices(filings):
    import yfinance as yf
    a = yf.download(["NANC", "SPY", "QQQ"], start="2023-02-01",
                    auto_adjust=True, progress=False)["Close"]
    tickers = sorted(set(filings["ticker"])) + ["SPY"]
    raw = yf.download(tickers, start="2013-12-01", end="2021-09-01",
                      auto_adjust=True, progress=False, threads=True)
    opens = raw["Open"].dropna(subset=["SPY"])
    for df in (a, opens):
        df.index = pd.to_datetime(df.index).tz_localize(None)
    return a, opens


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    if ap.parse_args().self_test:
        self_test()
        return
    filings = load_filings()
    close_a, opens_b = fetch_prices(filings)
    report(close_a, filings, opens_b)


if __name__ == "__main__":
    main()
