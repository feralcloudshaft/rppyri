# Pre-registration: "Sell Rosh Hashanah, buy Yom Kippur" (v7-high-holidays)

**Written and committed before downloading any S&P 500 history for this test.**
(S&P 500 data for 2013–2026 was loaded in earlier experiments; these holiday windows
were never computed.)

## The claim

An old Wall Street saying: sell stocks before Rosh Hashanah and buy them back after
Yom Kippur, because the market tends to fall in between.

## Definitions (frozen)

| | |
|---|---|
| Index | S&P 500 price index (`^GSPC`, Yahoo Finance), 1950–2026 |
| Holiday dates | Tishrei 1 (Rosh Hashanah) and Tishrei 10 (Yom Kippur) of each Hebrew year, computed with the `convertdate` library |
| Sell | close of the **last trading day before** Tishrei 1 |
| Buy back | close of the **first trading day on or after** Tishrei 10 |
| Window return | buy-back close / sell close − 1 (the return the strategy avoids) |
| Years | every year 1950–2026 whose window is complete in the data (~77) |

## Test 1: is the window unusually bad?

- **Statistic:** mean window return across all years.
- **Null distribution:** 10,000 random sets of windows. Each year's window is replaced
  by one of the same number of trading days, starting on a random trading day
  in that same calendar year (seed 5787).
- **p-value:** share of random sets whose mean is ≤ the actual mean (one-sided).

## Test 2: does trading it beat buy-and-hold?

The strategy holds the index except during each window, when it sits in cash
earning 0%. It pays **10 bp per side** (sell and buy back each year).
Compare its total and annual return with holding the index for 1950–2026. Both use
price returns only; dividends and T-bill interest are left out of both.

## Pass/fail (decided now)

**Pass** only if all hold:
1. Test 1 p-value < 0.05;
2. mean window return < 0 in **both halves** (1950–1987 and 1988–2026);
3. the strategy's total return beats buy-and-hold after costs (Test 2).

Otherwise **reject**. The reported effect size is the mean window return, with its
standard error.

## Known limits

- About 77 observations, one per year. Even a real effect this small would be hard to detect.
- A pass here would earn a note in the README and nothing more: the strategy is out of
  the market about 7 trading days a year, so there's little to automate.


---

📡 free trading signals — daily picks → [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
