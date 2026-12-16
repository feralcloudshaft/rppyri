#!/usr/bin/env python3
# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Mean-reversion SIGNAL FAST-PASS backtest.

*** THIS IS NOT THE V1 BACKTEST. ***
Omits: earnings exclusion, sector constraints, daily realized-loss halt,
statistical kill switch, point-in-time universe. It is a cheap REJECTION
screen. It can tell you a strategy is bad. It cannot tell you one is good.

Rules under test:
  Regime:  SPY > SMA200  AND  ticker > SMA200
  Entry:   RSI(2) < 10  AND  close < SMA5  AND  close > 0.85*SMA200
           AND ATR14/close < 0.06
  Exit:    close > SMA5 | close < entry - 2.5*ATR14 | 10 bars | SPY < SMA200
  Sizing:  stop_dist = 2.5 * ATR14_at_signal (known at the signal close)
           at next open, against OPEN equity (after exits):
             notional = min(1% equity / stop_dist * open, 20% equity)
           shares and stop derived from the ACTUAL FILL, not the prior close.
           Slots, cash floor and position cap are re-validated at the open.
  Entry:   dollar-amount market order at next open, matching Robinhood's
           fractional model (market + regular_hours only)

BIAS WARNING: the universe is today's mega-caps, selected with knowledge of
2026. That is worse than ordinary survivorship bias — it is ex-post winner
selection. No Sharpe threshold "clears" it. A strong result earns a proper
point-in-time test; it does not earn capital.

Usage:
    pip install pandas numpy yfinance
    python3 backtest.py --self-test      # no network needed
    python3 backtest.py
    python3 backtest.py --slippage-sweep
"""

import argparse
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

P = {
    "rsi_period": 2, "rsi_entry": 10.0,
    "sma_fast": 5, "sma_slow": 200, "atr_period": 14,
    "stop_atr_mult": 2.5, "max_hold_days": 10,
    "min_pct_of_sma200": 0.85, "max_atr_pct": 0.06,
    "risk_per_trade": 0.01, "max_position_pct": 0.20,
    "max_positions": 3, "min_cash_pct": 0.40, "max_entries_per_day": 2,
    "llm_shortlist": 5,
    "slippage_bps": 10.0, "starting_equity": 250.0,
    "warmup_days": 400,
}

DEFAULT_TICKERS = (
    "AAPL,MSFT,NVDA,AMZN,GOOGL,META,JPM,V,UNH,HD,PG,MA,COST,XOM,JNJ,"
    "WMT,ABBV,MRK,KO,PEP,BAC,AVGO,CVX,LLY,TMO,ADBE,CSCO,ACN,MCD,ABT,"
    "CRM,DHR,LIN,TXN,NEE,PM,UPS,RTX,ORCL,QCOM,HON,LOW,INTU,IBM,CAT,"
    "GS,SPGI,BKNG,DE,AMD"
)


# ------------------------------------------------------------- indicators

def wilder_rsi(close: pd.Series, period: int) -> pd.Series:
    """Wilder's RSI. Zero average loss => 100, not 50. Warm-up stays NaN."""
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    ag = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    al = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()

    rsi = pd.Series(np.nan, index=close.index, dtype=float)
    valid = ag.notna() & al.notna()
    normal = valid & (al > 0)
    no_loss = valid & (al == 0) & (ag > 0)
    flat = valid & (al == 0) & (ag == 0)

    rsi[normal] = 100 - (100 / (1 + ag[normal] / al[normal]))
    rsi[no_loss] = 100.0
    rsi[flat] = 50.0
    return rsi


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["sma5"] = out["close"].rolling(P["sma_fast"]).mean()
    out["sma200"] = out["close"].rolling(P["sma_slow"]).mean()
    out["rsi2"] = wilder_rsi(out["close"], P["rsi_period"])
    pc = out["close"].shift(1)
    tr = pd.concat([out["high"] - out["low"],
                    (out["high"] - pc).abs(),
                    (out["low"] - pc).abs()], axis=1).max(axis=1)
    out["atr14"] = tr.ewm(alpha=1 / P["atr_period"], adjust=False,
                          min_periods=P["atr_period"]).mean()
    return out


# ------------------------------------------------------------- containers

@dataclass
class Position:
    ticker: str
    entry_date: pd.Timestamp
    entry_price: float
    shares: float
    stop_price: float
    bars_held: int = 0


@dataclass
class Trade:
    ticker: str
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    entry_price: float
    exit_price: float
    shares: float
    reason: str

    @property
    def ret(self):
        return self.exit_price / self.entry_price - 1.0

    @property
    def pnl(self):
        return (self.exit_price - self.entry_price) * self.shares


@dataclass
class Stats:
    candidate_days: int = 0
    raw_candidates: int = 0
    shortlisted: int = 0
    entries_attempted: int = 0
    entries_filled: int = 0
    blocked_cash: int = 0           # cash floor at signal time
    blocked_slots: int = 0          # shortlisted but no position slot
    blocked_daily_cap: int = 0      # shortlisted but over max entries/day
    blocked_at_open: int = 0        # failed re-validation at the open
    expired_no_bar: int = 0         # no bar next session; signal expires
    exits_deferred: int = 0


@dataclass
class Book:
    cash: float
    positions: dict = field(default_factory=dict)
    trades: list = field(default_factory=list)
    equity_curve: list = field(default_factory=list)
    decisions: list = field(default_factory=list)
    entries: list = field(default_factory=list)   # sizing audit per fill
    stats: Stats = field(default_factory=Stats)

    def equity(self, prices):
        held = sum(p.shares * prices.get(t, p.entry_price)
                   for t, p in self.positions.items())
        return self.cash + held


# ------------------------------------------------------------- engine

def run_backtest(data, spy, start=None, slippage_bps=None):
    slip = (slippage_bps if slippage_bps is not None
            else P["slippage_bps"]) / 10_000.0

    dates = sorted(set().union(*[set(df.index) for df in data.values()]))
    dates = [d for d in dates if d in spy.index]
    if start is not None:
        start = pd.Timestamp(start)
        dates = [d for d in dates if d >= start]
    if not dates:
        raise SystemExit("No usable dates.")

    book = Book(cash=P["starting_equity"])
    pending_entries = []      # (ticker, stop_dist from ATR14_at_signal)
    pending_exits = {}        # ticker -> reason; PERSISTS until executed

    for date in dates:
        prices = {t: float(df.at[date, "close"])
                  for t, df in data.items() if date in df.index}

        # ---- exits at today's open; intent survives a missing bar
        for t in list(pending_exits):
            if t not in book.positions:
                pending_exits.pop(t)
                continue
            if date not in data[t].index:
                book.stats.exits_deferred += 1
                continue
            reason = pending_exits.pop(t)
            pos = book.positions.pop(t)
            fill = float(data[t].at[date, "open"]) * (1 - slip)
            book.cash += fill * pos.shares
            book.trades.append(Trade(t, pos.entry_date, date,
                                     pos.entry_price, fill,
                                     pos.shares, reason))

        # ---- entries at today's open. Size against OPEN equity (after
        # exits) and the open price, then re-validate every risk limit
        # against the current book — mirrors a fresh quote + pre-trade check
        # immediately before a dollar_amount market order.
        opens = {t: float(df.at[date, "open"])
                 for t, df in data.items() if date in df.index}
        for t, stop_dist in pending_entries:
            if date not in data[t].index:
                book.stats.expired_no_bar += 1
                continue
            open_px = opens[t]
            open_eq = book.equity(opens)
            notional = min(P["risk_per_trade"] * open_eq / stop_dist * open_px,
                           P["max_position_pct"] * open_eq)
            if (t in book.positions or open_px <= 0 or notional < 1.0
                    or len(book.positions) >= P["max_positions"]
                    or book.cash - notional < P["min_cash_pct"] * open_eq):
                book.stats.blocked_at_open += 1
                continue
            fill = open_px * (1 + slip)
            shares = notional / fill
            book.cash -= notional
            book.positions[t] = Position(t, date, fill, shares,
                                         fill - stop_dist)
            book.entries.append((date, t, open_eq, notional,
                                 shares * stop_dist, book.cash,
                                 len(book.positions)))
            book.stats.entries_filled += 1
        pending_entries = []

        equity = book.equity(prices)
        book.equity_curve.append((date, equity))

        spy_ok = (not pd.isna(spy.at[date, "sma200"])
                  and spy.at[date, "close"] > spy.at[date, "sma200"])

        # ---- exit signals on today's close
        for t, pos in book.positions.items():
            if t in pending_exits or date not in data[t].index:
                continue
            r = data[t].loc[date]
            pos.bars_held += 1
            if r["close"] < pos.stop_price:
                pending_exits[t] = "stop"
            elif pos.bars_held >= P["max_hold_days"]:
                pending_exits[t] = "time"
            elif not pd.isna(r["sma5"]) and r["close"] > r["sma5"]:
                pending_exits[t] = "target"
            elif not spy_ok:
                pending_exits[t] = "regime"

        if not spy_ok:
            continue

        # ---- candidates (logged regardless of capacity)
        cands = []
        for t, df in data.items():
            if t in book.positions or date not in df.index:
                continue
            r = df.loc[date]
            if r[["sma5", "sma200", "atr14", "rsi2"]].isna().any():
                continue
            if not (r["close"] > r["sma200"]
                    and r["rsi2"] < P["rsi_entry"]
                    and r["close"] < r["sma5"]
                    and r["close"] > P["min_pct_of_sma200"] * r["sma200"]
                    and r["atr14"] / r["close"] < P["max_atr_pct"]):
                continue
            cands.append((float(r["rsi2"]), t, float(r["close"]),
                          float(r["atr14"])))

        if cands:
            book.stats.candidate_days += 1
            book.stats.raw_candidates += len(cands)
        cands.sort(key=lambda x: x[0])
        shortlist = cands[:P["llm_shortlist"]]
        book.stats.shortlisted += len(shortlist)
        for rsi_v, t, _, _ in shortlist:
            book.decisions.append((date, t, round(rsi_v, 6)))

        slots = max(P["max_positions"] - len(book.positions), 0)
        for i, (_, t, px, atr_at_signal) in enumerate(shortlist):
            if i >= slots:
                book.stats.blocked_slots += 1
                continue
            if i >= P["max_entries_per_day"]:
                book.stats.blocked_daily_cap += 1
                continue
            stop_dist = P["stop_atr_mult"] * atr_at_signal
            if stop_dist <= 0:
                continue
            # Signal-time pre-check at the close; re-validated at the open.
            notional = min((P["risk_per_trade"] * equity) / stop_dist * px,
                           P["max_position_pct"] * equity)
            if notional < 1.0:
                continue
            if book.cash - notional < P["min_cash_pct"] * equity:
                book.stats.blocked_cash += 1
                continue
            book.stats.entries_attempted += 1
            pending_entries.append((t, stop_dist))

    last = dates[-1]
    for t, pos in list(book.positions.items()):
        px = float(data[t].at[last, "close"]) if last in data[t].index \
            else pos.entry_price
        book.cash += px * pos.shares
        book.trades.append(Trade(t, pos.entry_date, last, pos.entry_price,
                                 px, pos.shares, "eod"))
    book.positions.clear()
    return book


# ------------------------------------------------------------- reporting

def metrics(book, spy):
    eq = pd.Series([e for _, e in book.equity_curve],
                   index=[d for d, _ in book.equity_curve])
    r = eq.pct_change().dropna()
    yrs = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    tr = book.trades
    wins = [t for t in tr if t.ret > 0]
    losses = [t for t in tr if t.ret <= 0]
    gw = sum(t.pnl for t in wins)
    gl = -sum(t.pnl for t in losses)
    dn = r[r < 0]
    return {
        "eq": eq,
        "total": eq.iloc[-1] / eq.iloc[0] - 1,
        "cagr": (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1,
        "sharpe": r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else 0.0,
        "sortino": (r.mean() / dn.std() * np.sqrt(252)
                    if len(dn) > 1 and dn.std() > 0 else 0.0),
        "maxdd": (eq / eq.cummax() - 1).min(),
        "pf": gw / gl if gl > 0 else float("inf"),
        "n": len(tr),
        "winrate": len(wins) / len(tr) if tr else 0.0,
        "expectancy": float(np.mean([t.ret for t in tr])) if tr else 0.0,
        "years": yrs,
    }


def report(book, spy):
    m = metrics(book, spy)
    eq, s = m["eq"], book.stats
    sp = spy.loc[eq.index[0]:eq.index[-1], "close"]
    spr = sp.pct_change().dropna()

    print("\n" + "=" * 66)
    print("  SIGNAL FAST-PASS — exploratory rejection screen, NOT V1")
    print(f"  {eq.index[0].date()} to {eq.index[-1].date()}  ({m['years']:.1f}y)")
    print("=" * 66)
    print("  FUNNEL")
    print(f"    days with candidates       {s.candidate_days}")
    print(f"    raw candidates             {s.raw_candidates}")
    print(f"    shortlisted (LLM would see){s.shortlisted:>7}")
    print(f"    entries attempted          {s.entries_attempted}")
    print(f"    entries filled             {s.entries_filled}")
    print(f"    blocked: no slot           {s.blocked_slots}")
    print(f"    blocked: daily entry cap   {s.blocked_daily_cap}")
    print(f"    blocked: cash floor        {s.blocked_cash}")
    print(f"    blocked: re-check at open  {s.blocked_at_open}")
    print(f"    expired: no next bar       {s.expired_no_bar}")
    print(f"    exits deferred (no bar)    {s.exits_deferred}")
    print("\n  TRADES")
    print(f"    closed                     {m['n']}")
    if m["n"]:
        print(f"    win rate                   {m['winrate']*100:.1f}%")
        print(f"    expectancy/trade           {m['expectancy']*100:+.3f}%")
        print(f"    profit factor              {m['pf']:.2f}")
        for k, v in Counter(t.reason for t in book.trades).most_common():
            print(f"      exit {k:<12}         {v}")
    print()
    print(f"  {'':25}{'STRATEGY':>12}{'SPY B&H':>12}")
    print(f"  {'total return':25}{m['total']*100:>11.1f}%"
          f"{(sp.iloc[-1]/sp.iloc[0]-1)*100:>11.1f}%")
    print(f"  {'CAGR':25}{m['cagr']*100:>11.1f}%{'':>12}")
    print(f"  {'Sharpe':25}{m['sharpe']:>12.2f}"
          f"{spr.mean()/spr.std()*np.sqrt(252):>12.2f}")
    print(f"  {'Sortino':25}{m['sortino']:>12.2f}{'':>12}")
    print(f"  {'max drawdown':25}{m['maxdd']*100:>11.1f}%"
          f"{(sp/sp.cummax()-1).min()*100:>11.1f}%")
    print(f"  {'final equity':25}${eq.iloc[-1]:>10.2f}")
    print("=" * 66)

    yearly = eq.resample("YE").last().pct_change().dropna()
    if len(yearly) > 1:
        print("  BY YEAR")
        for d, v in yearly.items():
            print(f"    {d.year}   {v*100:+6.1f}%")
        print("=" * 66)

    if m["n"] < 100:
        print("  WARNING: <100 trades. Not enough to conclude anything.")
    print("  Universe is today's mega-caps chosen with knowledge of 2026.")
    print("  No Sharpe threshold clears that. A strong result earns a")
    print("  point-in-time test — it does not authorize capital.\n")
    return m


# ------------------------------------------------------------- self-tests

def _synth(seed, n=2200, drift=0.0003, vol=0.016):
    r = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-01", periods=n)
    c = 100 * np.exp(np.cumsum(r.normal(drift, vol, n)))
    return pd.DataFrame({
        "open": c * (1 + r.normal(0, 0.004, n)),
        "high": c * (1 + abs(r.normal(0, 0.006, n))),
        "low": c * (1 - abs(r.normal(0, 0.006, n))),
        "close": c, "volume": 1e7}, index=idx)


def _corrupt(df, cutoff, factor=1e6):
    d = df[["open", "high", "low", "close", "volume"]].copy()
    m = d.index >= cutoff
    for col in ("open", "high", "low", "close"):
        d.loc[m, col] = d.loc[m, col] * factor
    return add_indicators(d)


def self_test():
    print("\n[1] RSI correctness")
    up = pd.Series([1, 2, 3, 4, 5, 6], dtype=float)
    v = float(wilder_rsi(up, 2).iloc[-1])
    assert abs(v - 100.0) < 1e-9, f"monotonic rise must be 100, got {v}"
    assert bool(wilder_rsi(up, 2).iloc[:1].isna().all()), "warm-up must be NaN"
    print("    zero-loss -> 100, warm-up NaN ............ PASS")

    print("\n[2] Future-data invariance (lookahead detector)")
    data = {f"T{i}": add_indicators(_synth(i)) for i in range(25)}
    spy = add_indicators(_synth(999, drift=0.0004, vol=0.010))
    cutoff = pd.Timestamp("2020-01-01")

    base = run_backtest(data, spy, start="2016-01-01")
    alt = run_backtest({t: _corrupt(df, cutoff) for t, df in data.items()},
                       _corrupt(spy, cutoff), start="2016-01-01")

    a = [d for d in base.decisions if d[0] < cutoff]
    b = [d for d in alt.decisions if d[0] < cutoff]
    if a != b:
        diff = [(x, y) for x, y in zip(a, b) if x != y][:3]
        raise SystemExit(f"LOOKAHEAD DETECTED: {len(a)} vs {len(b)}; {diff}")
    print(f"    {len(a)} pre-cutoff decisions identical ... PASS")

    ta = sorted((t.ticker, t.entry_date) for t in base.trades
                if t.entry_date < cutoff)
    tb = sorted((t.ticker, t.entry_date) for t in alt.trades
                if t.entry_date < cutoff)
    # Sorted, not positional: trades are appended at EXIT time, so a position
    # still open at the cutoff lands at a different list index once
    # post-cutoff prices change. Order differing is expected; the SET is what
    # must be invariant.
    assert ta == tb, "pre-cutoff entries differ under future corruption"
    print(f"    {len(ta)} pre-cutoff entries identical ..... PASS")

    ea = pd.Series(dict((d, e) for d, e in base.equity_curve if d < cutoff))
    eb = pd.Series(dict((d, e) for d, e in alt.equity_curve if d < cutoff))
    pd.testing.assert_series_equal(ea, eb)
    print(f"    {len(ea)} pre-cutoff equity points identical PASS")

    print("\n[3] Sizing and risk limits at the fill")
    eps = 1e-9
    for d, t, open_eq, notional, risk_at_stop, cash_after, npos in base.entries:
        assert risk_at_stop <= P["risk_per_trade"] * open_eq + eps, \
            f"{d} {t}: stop risk {risk_at_stop:.4f} > 1% of {open_eq:.2f}"
        assert notional <= P["max_position_pct"] * open_eq + eps, \
            f"{d} {t}: notional over position cap"
        assert cash_after >= P["min_cash_pct"] * open_eq - eps, \
            f"{d} {t}: cash floor breached"
        assert npos <= P["max_positions"], f"{d} {t}: too many positions"
    print(f"    {len(base.entries)} fills within risk/cap/cash/slot ... PASS")

    print("\n[4] Random-walk sanity")
    m = metrics(base, spy)
    print(f"    trades={m['n']} sharpe={m['sharpe']:.2f} pf={m['pf']:.2f}")
    print("    (near-zero edge on random data is correct)")
    print("\nAll self-tests passed.\n")


# ------------------------------------------------------------- data

def fetch(tickers, start, end):
    import yfinance as yf
    warm = (pd.Timestamp(start) - pd.Timedelta(days=P["warmup_days"])).date()
    print(f"Downloading {len(tickers)+1} symbols from {warm} "
          f"({P['warmup_days']}d warm-up before {start})...")
    raw = yf.download(tickers + ["SPY"], start=str(warm), end=end,
                      auto_adjust=True, progress=False, group_by="ticker")
    frames = {}
    for t in tickers + ["SPY"]:
        try:
            df = raw[t].dropna()
        except (KeyError, TypeError):
            continue
        if len(df) < P["sma_slow"] + 30:
            continue
        df = df.rename(columns=str.lower)[
            ["open", "high", "low", "close", "volume"]]
        frames[t] = add_indicators(df)
    spy = frames.pop("SPY", None)
    if spy is None:
        raise SystemExit("Could not download SPY.")
    print(f"Loaded {len(frames)} tickers.\n")
    return frames, spy


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default=None)
    ap.add_argument("--tickers", default=DEFAULT_TICKERS)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--slippage-sweep", action="store_true")
    a = ap.parse_args()

    if a.self_test:
        self_test()
        return

    tk = [t.strip().upper() for t in a.tickers.split(",") if t.strip()]
    data, spy = fetch(tk, a.start, a.end)

    if a.slippage_sweep:
        print(f"  {'slippage':>10}{'trades':>9}{'return':>10}"
              f"{'sharpe':>9}{'PF':>8}")
        for bps in (5, 10, 25, 50):
            m = metrics(run_backtest(data, spy, start=a.start,
                                     slippage_bps=bps), spy)
            print(f"  {bps:>8}bp{m['n']:>9}{m['total']*100:>9.1f}%"
                  f"{m['sharpe']:>9.2f}{m['pf']:>8.2f}")
        print("\n  If the edge dies by 25bp, it is not worth pursuing.\n")
        return

    report(run_backtest(data, spy, start=a.start), spy)


if __name__ == "__main__":
    main()
