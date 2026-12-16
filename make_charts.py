#!/usr/bin/env python3
"""Render the README charts (light + dark).

    python3 make_charts.py            # stock charts, from a fresh backtest run
    python3 make_charts.py --kalshi   # Kalshi chart, from data/kalshi/ cache
    python3 make_charts.py --crypto   # BTC trend filter vs holding
    python3 make_charts.py --momentum # dual momentum before/after publication
    python3 make_charts.py --congress # NANC vs SPY vs QQQ
    python3 make_charts.py --holidays # Rosh Hashanah-Yom Kippur window, every year
    python3 make_charts.py --overnight # overnight returns before and after costs
    python3 make_charts.py --faber    # Faber allocation drawdowns vs holding
"""
import argparse
import matplotlib
import matplotlib.dates
import matplotlib.ticker
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import backtest as bt

THEMES = {
    "light": dict(bg="#fcfcfb", ink="#0b0b0b", ink2="#52514e", grid="#e4e3df",
                  series="#2a78d6", bench="#8a8984", series2="#eb6834"),
    "dark": dict(bg="#1a1a19", ink="#ffffff", ink2="#c3c2b7", grid="#34332f",
                 series="#3987e5", bench="#8a8984", series2="#d95926"),
}


def style(ax, th):
    ax.set_facecolor(th["bg"])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(th["grid"])
    ax.tick_params(colors=th["ink2"], length=0, labelsize=10)
    ax.grid(axis="y", color=th["grid"], linewidth=0.8)
    ax.set_axisbelow(True)


def equity_chart(eq, spy_eq, th, path):
    fig, ax = plt.subplots(figsize=(9, 4.2), facecolor=th["bg"])
    style(ax, th)
    ax.plot(spy_eq.index, spy_eq.values, color=th["bench"], linewidth=2)
    ax.plot(eq.index, eq.values, color=th["series"], linewidth=2)
    for s, c, name in ((spy_eq, th["bench"], "SPY buy & hold"),
                       (eq, th["series"], "Strategy (10bp slippage)")):
        ax.annotate(f"{name}  ${s.iloc[-1]:,.0f}", (s.index[-1], s.iloc[-1]),
                    xytext=(8, 0), textcoords="offset points", va="center",
                    color=th["ink"], fontsize=10)
    ax.yaxis.set_major_formatter(lambda v, _: f"${v:,.0f}")
    ax.set_title("$250 invested, 2015–2026", loc="left", color=th["ink"],
                 fontsize=13, fontweight="bold", pad=12)
    fig.subplots_adjust(left=0.08, right=0.74, top=0.86, bottom=0.1)
    fig.savefig(path, dpi=160, facecolor=th["bg"])
    plt.close(fig)


def slippage_chart(rows, th, path):
    fig, ax = plt.subplots(figsize=(9, 3.8), facecolor=th["bg"])
    style(ax, th)
    labels = [f"{b} bp" for b, _ in rows]
    vals = [r * 100 for _, r in rows]
    bars = ax.bar(labels, vals, width=0.55, color=th["series"])
    ax.axhline(0, color=th["ink2"], linewidth=1)
    ax.set_ylim(min(vals) - 18, max(vals) + 15)
    for b, v in zip(bars, vals):
        ax.annotate(f"{v:+.0f}%", (b.get_x() + b.get_width() / 2, v),
                    xytext=(0, 6 if v >= 0 else -14), textcoords="offset points",
                    ha="center", color=th["ink"], fontsize=10)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.set_title("Total return vs. slippage per side — edge gone by 25 bp",
                 loc="left", color=th["ink"], fontsize=13, fontweight="bold",
                 pad=12)
    fig.subplots_adjust(left=0.08, right=0.97, top=0.85, bottom=0.1)
    fig.savefig(path, dpi=160, facecolor=th["bg"])
    plt.close(fig)


def kalshi_chart(rows, th, path):
    """rows: [(label, win_rate, net_cents_per_trade)]"""
    fig, ax = plt.subplots(figsize=(9, 3.8), facecolor=th["bg"])
    style(ax, th)
    labels = [f"{name}\n{win:.0%} of trades won" for name, win, _ in rows]
    vals = [c for _, _, c in rows]
    bars = ax.bar(labels, vals, width=0.5, color=th["series"])
    ax.axhline(0, color=th["ink2"], linewidth=1)
    for b, v in zip(bars, vals):
        ax.annotate(f"{v:+.2f}¢", (b.get_x() + b.get_width() / 2, v),
                    xytext=(0, -14), textcoords="offset points",
                    ha="center", color=th["ink"], fontsize=10)
    ax.set_ylim(min(vals) - 1.2, 0.8)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}¢")
    ax.set_title("Kalshi 15-min Bitcoin: profit per $1 contract after fees",
                 loc="left", color=th["ink"], fontsize=13, fontweight="bold",
                 pad=12)
    fig.subplots_adjust(left=0.08, right=0.97, top=0.85, bottom=0.2)
    fig.savefig(path, dpi=160, facecolor=th["bg"])
    plt.close(fig)


def kalshi_main():
    import kalshi15m as k
    mk = k.load()
    rows = []
    for name, fn in k.STRATEGIES.items():
        t = k.trades(mk, fn)
        rows.append((name[3:].capitalize(), (t["pnl"] > 0).mean(),
                     t["pnl"].mean() * 100))
    for name, th in THEMES.items():
        kalshi_chart(rows, th, f"docs/img/kalshi-{name}.png")
    print("Kalshi charts written to docs/img/")


def crypto_main():
    import crypto_trend as ct
    _, _, eq, bench = ct.evaluate(ct.fetch("BTC-USD"))
    for name, th in THEMES.items():
        fig, ax = plt.subplots(figsize=(9, 4.2), facecolor=th["bg"])
        style(ax, th)
        ax.set_yscale("log")
        for s, c, label in ((bench, th["bench"], "Hold BTC"),
                            (eq, th["series"], "200-day trend filter")):
            v = s * 250
            ax.plot(v.index, v.values, color=c, linewidth=2)
            ax.annotate(f"{label}  ${v.iloc[-1]:,.0f}", (v.index[-1], v.iloc[-1]),
                        xytext=(8, 0), textcoords="offset points", va="center",
                        color=th["ink"], fontsize=10)
        ax.yaxis.set_major_formatter(lambda v, _: f"${v:,.0f}")
        ax.set_title("$250 in Bitcoin, 2015–2026, 1% cost per trade (log scale)",
                     loc="left", color=th["ink"], fontsize=13, fontweight="bold",
                     pad=12)
        fig.subplots_adjust(left=0.1, right=0.74, top=0.86, bottom=0.1)
        fig.savefig(f"docs/img/crypto-{name}.png", dpi=160, facecolor=th["bg"])
        plt.close(fig)
    print("crypto charts written to docs/img/")


def momentum_main():
    import dual_momentum as dm
    import pandas as pd
    opens, closes = dm.fetch()
    eq, bench, _ = dm.simulate(opens, closes, "2004-01-01", "2026-08-31",
                               dm.P["lookback"], dm.P["cost_bps"])
    pub = pd.Timestamp("2015-01-01")
    for name, th in THEMES.items():
        fig, ax = plt.subplots(figsize=(9, 4.2), facecolor=th["bg"])
        style(ax, th)
        ax.set_yscale("log")
        ax.axvline(pub, color=th["ink2"], linewidth=1, linestyle=(0, (4, 3)))
        ax.annotate("book published →\nout-of-sample test starts", (pub, 2400),
                    xytext=(-6, 0), textcoords="offset points", ha="right",
                    va="center", color=th["ink2"], fontsize=9.5)
        for s_, c, label in ((bench, th["bench"], "SPY buy & hold"),
                             (eq, th["series"], "Dual momentum")):
            v = s_ * 250
            ax.plot(v.index, v.values, color=c, linewidth=2)
            ax.annotate(f"{label}  ${v.iloc[-1]:,.0f}", (v.index[-1], v.iloc[-1]),
                        xytext=(8, 0), textcoords="offset points", va="center",
                        color=th["ink"], fontsize=10)
        ax.set_yticks([250, 500, 1000, 2000])
        ax.yaxis.set_major_formatter(lambda v, _: f"${v:,.0f}")
        ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.set_title("$250 in dual momentum vs SPY, 2004–2026 (log scale)",
                     loc="left", color=th["ink"], fontsize=13, fontweight="bold",
                     pad=12)
        fig.subplots_adjust(left=0.1, right=0.74, top=0.86, bottom=0.1)
        fig.savefig(f"docs/img/momentum-{name}.png", dpi=160, facecolor=th["bg"])
        plt.close(fig)
    print("momentum charts written to docs/img/")


def congress_main():
    import pandas as pd
    import yfinance as yf
    import copy_congress as cc
    c = yf.download(["NANC", "SPY", "QQQ"], start="2023-02-01", auto_adjust=True,
                    progress=False)["Close"].loc[cc.P["a_start"]:cc.P["a_end"]].dropna()
    for name, th in THEMES.items():
        fig, ax = plt.subplots(figsize=(9, 4.2), facecolor=th["bg"])
        style(ax, th)
        lines = (("QQQ", th["series2"], "QQQ (context)"), ("SPY", th["bench"], "SPY"),
                 ("NANC", th["series"], "NANC (copies Congress)"))
        ends = []
        for tk, col, label in lines:
            v = c[tk] / c[tk].iloc[0] * 250
            ax.plot(v.index, v.values, color=col, linewidth=2)
            ends.append((v.iloc[-1], col, f"{label}  ${v.iloc[-1]:,.0f}"))
        ends.sort()
        ys = [e[0] for e in ends]
        for i in range(1, len(ys)):                  # keep end labels apart
            ys[i] = max(ys[i], ys[i - 1] + 22)
        for (y0, col, label), y in zip(ends, ys):
            ax.annotate(label, (c.index[-1], y0),
                        xytext=(c.index[-1] + pd.Timedelta(days=20), y),
                        textcoords="data", va="center", color=th["ink"], fontsize=10,
                        annotation_clip=False)
        ax.set_xlim(c.index[0], c.index[-1])
        ax.xaxis.set_major_locator(matplotlib.dates.YearLocator())
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y"))
        ax.yaxis.set_major_formatter(lambda v, _: f"${v:,.0f}")
        ax.set_title("$250 in the copy-Congress ETF vs the market, 2023–2026",
                     loc="left", color=th["ink"], fontsize=13, fontweight="bold", pad=12)
        fig.subplots_adjust(left=0.09, right=0.72, top=0.86, bottom=0.1)
        fig.savefig(f"docs/img/congress-{name}.png", dpi=160, facecolor=th["bg"])
        plt.close(fig)
    print("congress charts written to docs/img/")


def holidays_main():
    import high_holidays as hh
    w = hh.windows(hh.fetch())
    for name, th in THEMES.items():
        fig, ax = plt.subplots(figsize=(9, 3.8), facecolor=th["bg"])
        style(ax, th)
        ax.bar(w["year"], w["ret"] * 100, width=0.7, color=th["series"])
        ax.axhline(0, color=th["ink2"], linewidth=1)
        m = w["ret"].mean() * 100
        ax.axhline(m, color=th["ink"], linewidth=1, linestyle=(0, (4, 3)))
        worst = w.loc[w["ret"].idxmin()]
        ax.annotate(f"{int(worst.year)} financial crisis {worst.ret*100:.1f}%",
                    (worst.year, worst.ret * 100), xytext=(8, 0),
                    textcoords="offset points", va="center", color=th["ink"], fontsize=10)
        ax.annotate(f"average {m:+.2f}%", (w["year"].iloc[-1] + 1, m), xytext=(4, -9),
                    textcoords="offset points", va="center", color=th["ink"],
                    fontsize=10, annotation_clip=False)
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
        ax.set_title("S&P 500 from Rosh Hashanah to Yom Kippur, every year 1950–2026",
                     loc="left", color=th["ink"], fontsize=13, fontweight="bold", pad=12)
        fig.subplots_adjust(left=0.07, right=0.86, top=0.85, bottom=0.1)
        fig.savefig(f"docs/img/holidays-{name}.png", dpi=160, facecolor=th["bg"])
        plt.close(fig)
    print("holiday charts written to docs/img/")


def overnight_main():
    import overnight as ov
    spy = ov.fetch()["SPY"].loc[:ov.P["end"]]
    series = (("Buy and hold", ov.hold_equity(spy, ov.P["cost_bps"]), "bench"),
              ("Overnight, before costs", ov.overnight_equity(spy, 0), "series"),
              ("Overnight, after 2bp per trade", ov.overnight_equity(spy, ov.P["cost_bps"]), "series2"))
    for name, th in THEMES.items():
        fig, ax = plt.subplots(figsize=(9, 4.2), facecolor=th["bg"])
        style(ax, th)
        ax.set_yscale("log")
        for label, eq, key in series:
            v = eq * 250
            ax.plot(v.index, v.values, color=th[key], linewidth=2)
            ax.annotate(f"{label}  ${v.iloc[-1]:,.0f}", (v.index[-1], v.iloc[-1]),
                        xytext=(8, 0), textcoords="offset points", va="center",
                        color=th["ink"], fontsize=10)
        ax.set_yticks([100, 250, 1000, 5000])
        ax.yaxis.set_major_formatter(lambda v, _: f"${v:,.0f}")
        ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.set_title("$250 in SPY, 1993–2026: the overnight effect is real, but costs eat it",
                     loc="left", color=th["ink"], fontsize=12.5, fontweight="bold", pad=12)
        fig.subplots_adjust(left=0.08, right=0.68, top=0.86, bottom=0.1)
        fig.savefig(f"docs/img/overnight-{name}.png", dpi=160, facecolor=th["bg"])
        plt.close(fig)
    print("overnight charts written to docs/img/")


def faber_main():
    import faber as fb
    opens, closes = fb.fetch()
    _, strat, bench, spy = fb.report(opens, closes, out=lambda *_: None)
    series = (("SPY (context)", spy, "series2"), ("Same 5 ETFs, held", bench, "bench"),
              ("Faber 10-month rule", strat, "series"))
    for name, th in THEMES.items():
        fig, ax = plt.subplots(figsize=(9, 3.8), facecolor=th["bg"])
        style(ax, th)
        for label, eq, key in series:
            dd = (eq / eq.cummax() - 1) * 100
            ax.plot(dd.index, dd.values, color=th[key], linewidth=1.6,
                    label=f"{label}: worst {dd.min():.0f}%")
        h, l = ax.get_legend_handles_labels()
        leg = ax.legend(h[::-1], l[::-1], loc="lower right", frameon=False, fontsize=10,
                        bbox_to_anchor=(1.0, 0.02))
        for t in leg.get_texts():
            t.set_color(th["ink"])
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
        ax.set_title("Drop from previous peak, 2008–2026: the trend rule's real benefit",
                     loc="left", color=th["ink"], fontsize=12.5, fontweight="bold", pad=12)
        fig.subplots_adjust(left=0.08, right=0.97, top=0.85, bottom=0.1)
        fig.savefig(f"docs/img/faber-{name}.png", dpi=160, facecolor=th["bg"])
        plt.close(fig)
    print("faber charts written to docs/img/")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kalshi", action="store_true")
    ap.add_argument("--crypto", action="store_true")
    ap.add_argument("--momentum", action="store_true")
    ap.add_argument("--congress", action="store_true")
    ap.add_argument("--holidays", action="store_true")
    ap.add_argument("--overnight", action="store_true")
    ap.add_argument("--faber", action="store_true")
    a = ap.parse_args()
    if a.faber:
        return faber_main()
    if a.overnight:
        return overnight_main()
    if a.congress:
        return congress_main()
    if a.holidays:
        return holidays_main()
    if a.momentum:
        return momentum_main()
    if a.kalshi:
        return kalshi_main()
    if a.crypto:
        return crypto_main()
    tk = [t.strip() for t in bt.DEFAULT_TICKERS.split(",")]
    data, spy = bt.fetch(tk, "2015-01-01", None)
    m = bt.metrics(bt.run_backtest(data, spy, start="2015-01-01"), spy)
    eq = m["eq"]
    sp = spy.loc[eq.index[0]:eq.index[-1], "close"]
    spy_eq = sp / sp.iloc[0] * bt.P["starting_equity"]
    rows = [(b, bt.metrics(bt.run_backtest(data, spy, start="2015-01-01",
                                           slippage_bps=b), spy)["total"])
            for b in (5, 10, 25, 50)]
    for name, th in THEMES.items():
        equity_chart(eq, spy_eq, th, f"docs/img/equity-{name}.png")
        slippage_chart(rows, th, f"docs/img/slippage-{name}.png")
    print(f"{len(data)} tickers; charts written to docs/img/")


if __name__ == "__main__":
    main()
