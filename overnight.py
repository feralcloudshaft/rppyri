#!/usr/bin/env python3
# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""
Buy the close, sell the open (v9-overnight).

Rules and pass/fail criteria are frozen in docs/preregistration-overnight.md,
committed before this test's data was downloaded.

Usage:
    python3 overnight.py --self-test    # offline
    python3 overnight.py                # downloads SPY, QQQ
"""
import argparse

import numpy as np
import pandas as pd

P = {
    "end": "2026-08-31",
    "cost_bps": 2.0,
    "stress_cost_bps": 5.0,
    "split": "2010-01-01",
    "min_return_share": 0.5,
    "periods_per_year": 252,
}


def split_returns(df):
    """overnight_t = open_t / close_{t-1} - 1 ; intraday_t = close_t / open_t - 1"""
    on = df["open"] / df["close"].shift(1) - 1
    intra = df["close"] / df["open"] - 1
    return on.iloc[1:], intra.iloc[1:]


def overnight_equity(df, cost_bps):
    """Buy each close, sell the next open, paying cost_bps on both sides."""
    c = cost_bps / 10_000.0
    on, _ = split_returns(df)
    return ((1 - c) * (1 + on) * (1 - c)).cumprod()


def hold_equity(df, cost_bps):
    c = cost_bps / 10_000.0
    r = df["close"].pct_change().iloc[1:]
    return (1 + r).cumprod() * (1 - c)


def stats(eq):
    r = pd.concat([pd.Series([eq.iloc[0] - 1], index=[eq.index[0]]),
                   eq.pct_change().dropna()])
    yrs = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    sd = r.std()
    return {"total": eq.iloc[-1] - 1, "cagr": eq.iloc[-1] ** (1 / yrs) - 1,
            "sharpe": r.mean() / sd * np.sqrt(P["periods_per_year"]) if sd > 0 else 0.0,
            "maxdd": (eq / eq.cummax().clip(lower=1.0) - 1).min()}


def evaluate(df, name, out):
    on_net, hold = stats(overnight_equity(df, P["cost_bps"])), stats(hold_equity(df, P["cost_bps"]))
    on_gross = stats(overnight_equity(df, 0))
    on, intra = split_returns(df)
    intra_s = stats((1 + intra).cumprod())
    stress = stats(overnight_equity(df, P["stress_cost_bps"]))
    out(f"\n  {name}  {df.index[1].date()} to {df.index[-1].date()}"
        f"  ({(df.index[-1] - df.index[0]).days / 365.25:.1f}y)")
    cols = (("overnight net", on_net), ("overnight gross", on_gross),
            ("intraday gross", intra_s), ("hold", hold))
    out("  " + " " * 16 + "".join(f"{c:>17}" for c, _ in cols))
    out("  " + f"{'annual return':16}" + "".join(f"{d['cagr']*100:>16.1f}%" for _, d in cols))
    out("  " + f"{'Sharpe':16}" + "".join(f"{d['sharpe']:>17.2f}" for _, d in cols))
    out("  " + f"{'max drawdown':16}" + "".join(f"{d['maxdd']*100:>16.1f}%" for _, d in cols))
    out(f"  (net = after {P['cost_bps']:.0f}bp per side)")
    out(f"  at {P['stress_cost_bps']:.0f}bp per side: annual {stress['cagr']*100:.1f}%, "
        f"Sharpe {stress['sharpe']:.2f}")
    return on_net, hold, stress


def report(frames, out=print):
    out("=" * 70)
    out("  BUY THE CLOSE, SELL THE OPEN — pre-registered test (v9)")
    out("  rules: docs/preregistration-overnight.md")
    out("=" * 70)
    spy = frames["SPY"].loc[:P["end"]]
    s_on, s_hold, s_stress = evaluate(spy, "SPY", out)
    first = spy.loc[:P["split"]].iloc[:-1]
    second = spy.loc[P["split"]:]
    h1 = stats(overnight_equity(first, P["cost_bps"]))["sharpe"]
    h2 = stats(overnight_equity(second, P["cost_bps"]))["sharpe"]
    out(f"  halves (net): Sharpe {h1:.2f} (1993–2009) / {h2:.2f} (2010–2026)")

    qqq = frames["QQQ"].loc[:P["end"]]
    q_on, q_hold, _ = evaluate(qqq, "QQQ (replication)", out)

    checks = {
        "Sharpe >= hold": s_on["sharpe"] >= s_hold["sharpe"],
        f"return >= {P['min_return_share']:.0%} of hold's":
            s_on["cagr"] >= P["min_return_share"] * s_hold["cagr"],
        f"Sharpe >= hold at {P['stress_cost_bps']:.0f}bp": s_stress["sharpe"] >= s_hold["sharpe"],
        "both halves Sharpe > 0": h1 > 0 and h2 > 0,
        "QQQ Sharpe >= QQQ hold": q_on["sharpe"] >= q_hold["sharpe"],
    }
    out("\n  checks")
    for k, v in checks.items():
        out(f"    {k:32} {'ok' if v else 'FAIL'}")
    v = "PASS" if all(checks.values()) else "REJECT"
    out("\n" + "=" * 70)
    out(f"  VERDICT: {v}")
    out("  A PASS earns automated paper trading, not real money.")
    out("=" * 70 + "\n")
    return v


# ------------------------------------------------------------- self-test

def self_test():
    idx = pd.bdate_range("2020-01-01", periods=4)
    df = pd.DataFrame({"open": [100, 102, 101, 105], "close": [101, 100, 104, 106]},
                      index=idx, dtype=float)
    print("\n[1] Overnight and intraday split")
    on, intra = split_returns(df)
    assert np.allclose(on.values, [102 / 101 - 1, 101 / 100 - 1, 105 / 104 - 1])
    assert np.allclose(intra.values, [100 / 102 - 1, 104 / 101 - 1, 106 / 105 - 1])
    print("    open/prev-close and close/open, exact ............. PASS")

    print("\n[2] Overnight x intraday = close-to-close")
    total = ((1 + on) * (1 + intra)).prod()
    assert abs(total - df["close"].iloc[-1] / df["close"].iloc[0]) < 1e-12
    print("    the two halves multiply back to the full return ... PASS")

    print("\n[3] Costs: 2 sides per night")
    eq = overnight_equity(df, 10)
    want = np.prod([(1 - 0.001) ** 2 * (1 + x) for x in on.values])
    assert abs(eq.iloc[-1] - want) < 1e-12
    flat = pd.DataFrame({"open": 100.0, "close": 100.0}, index=pd.bdate_range("2020-01-01", periods=253))
    assert abs(overnight_equity(flat, 2).iloc[-1] - (1 - 0.0002) ** 504) < 1e-12
    print("    252 flat nights at 2bp cost exactly 504 sides ..... PASS")

    print("\n[4] No lookahead: a night uses only that night's prices")
    df2 = df.copy()
    df2.iloc[3] *= 1e6
    assert np.allclose(overnight_equity(df, 2).iloc[:2], overnight_equity(df2, 2).iloc[:2])
    print("    corrupting a later day leaves earlier nights alone . PASS")
    print("\nAll self-tests passed.\n")


def fetch():
    import yfinance as yf
    out = {}
    for t in ("SPY", "QQQ"):
        d = yf.download(t, period="max", auto_adjust=True, progress=False,
                        multi_level_index=False)
        d = d.rename(columns=str.lower)[["open", "close"]].dropna()
        d.index = pd.to_datetime(d.index).tz_localize(None)
        out[t] = d
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    if ap.parse_args().self_test:
        self_test()
        return
    report(fetch())


if __name__ == "__main__":
    main()
