"""Phase 7b: tests for aim4_core.py on hand-made and SIMULATED data only (no real data).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/test_aim4_core.py
"""
import time
import warnings

import numpy as np
import pandas as pd

import aim4_core as f

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
pd.set_option("display.width", 200)
ok_all = []


def check(name, cond):
    ok_all.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")


def wilson(k, n, z=1.959964):
    ph = k / n
    c = (ph + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


# ---------- (1) fees ----------
print("== (1) fees in integer cents")
C = [1, 5, 34, 50, 95, 99]
f1, f2 = f.fee_cents(C).tolist(), f.fee_cents(C, 2).tolist()
print(f"  C = {C}\n  fee  = {f1}  (hand: 1, 1, 2, 2, 1, 1)\n  fee2 = {f2}  (hand: 0.1386→1, 0.665→1, 3.1416→4, 3.5→4,"
      f" 0.665→1, 0.1386→1)")
check("fee(C) matches hand values", f1 == [1, 1, 2, 2, 1, 1])
check("fee2(C) matches hand values", f2 == [1, 1, 4, 4, 1, 1])
check("fee(0) = fee(100) = 0; fee at 0 multiplier = 0", f.fee_cents([0, 100]).tolist() == [0, 0]
      and f.fee_cents([50], 0).tolist() == [0])
check("cents() is robust to float noise (0.29 + 0.05 -> 34)", f.cents([0.29 + 0.05])[0] == 34)

# ---------- (2) rule example ----------
print("\n== (2) rule: bid 0.30, ask 0.34 -> YES iff p > 0.36 (34 + fee 2), NO iff p < 0.28 (1 − (70 + fee 2)/100)")
ps = [0.27, 0.279, 0.28, 0.30, 0.36, 0.361, 0.40]
dec = f.decide(ps, [0.30] * 7, [0.34] * 7)
print("  " + ", ".join(f"p={p}: {d}" for p, d in zip(ps, dec)))
check("YES only above 0.36, NO only below 0.28, none at the edges",
      dec.tolist() == ["NO", "NO", None, None, None, "YES", "YES"])

# ---------- (3) never both ----------
print("\n== (3) property: YES and NO never both qualify (and the rule picks at most one side)")
rng = np.random.default_rng(5424)
n = 200_000
bid = rng.integers(0, 100, n) / 100
ask = np.minimum(bid + rng.integers(0, 30, n) / 100, 1.0)
p = rng.random(n)
a_c, b_c = f.cents(ask), f.cents(bid)
yes_ok = (a_c < 100) & (p > (a_c + f.fee_cents(a_c)) / 100)
no_ok = (b_c > 0) & ((1 - p) > (100 - b_c + f.fee_cents(100 - b_c)) / 100)
print(f"  {n:,} random (p, bid <= ask): YES-eligible {yes_ok.sum():,}, NO-eligible {no_ok.sum():,}, both {(yes_ok & no_ok).sum()}")
check("no case is eligible for both sides", not (yes_ok & no_ok).any())

# ---------- (4) impossible sides ----------
print("\n== (4) impossible sides")
check("bid = 0: NO impossible even for p = 0", f.decide([0.0], [0.0], [0.03])[0] is None)
check("ask = 1: YES impossible even for p = 1", f.decide([1.0], [0.97], [1.0])[0] is None)

# ---------- (5) longshot ----------
print("\n== (5) longshot rule")
ls = f.longshot([0.02, 0.02, 0.0], [0.10, 0.11, 0.05])
print(f"  (bid, ask) = (0.02, 0.10) -> {ls[0]}; (0.02, 0.11) -> {ls[1]}; (0.00, 0.05) -> {ls[2]}")
check("NO at ask 0.10 & bid 0.02; none at ask 0.11; none at bid 0", ls.tolist() == ["NO", None, None])

# ---------- (6) profit by hand ----------
print("\n== (6) profit by hand (bid 0.30, ask 0.34; fee(34) = 2¢, NO cost 70¢, fee(70) = 2¢)")
pr = f.profit(["YES", "YES", "NO", "NO", None], [1, 0, 0, 1, 1], [0.30] * 5, [0.34] * 5)
print(f"  YES win {pr[0]:+.2f} (1 − 0.34 − 0.02), YES loss {pr[1]:+.2f}, NO win {pr[2]:+.2f} (1 − 0.70 − 0.02), "
      f"NO loss {pr[3]:+.2f}, no trade {pr[4]:+.2f}")
check("profits = +0.64, −0.36, +0.28, −0.72, 0", np.allclose(pr, [0.64, -0.36, 0.28, -0.72, 0.0]))
bd = f.breakdown(["YES", "NO"], [1, 0], [0.30, 0.30], [0.34, 0.34], [0.32, 0.32])
check("breakdown: YES win at mid +0.68 / quote no fee +0.66 / with fee +0.64; NO win at mid +0.32 / +0.30 / +0.28",
      np.allclose([bd["mid_nofee"][0], bd["quote_nofee"][0], bd["quote_fee"][0]], [0.68, 0.66, 0.64])
      and np.allclose([bd["mid_nofee"][1], bd["quote_nofee"][1], bd["quote_fee"][1]], [0.32, 0.30, 0.28]))

# ---------- (7) walk-forward windows ----------
print("\n== (7) walk-forward windows (dev 2024-05..2025-10, plus holdout continuation 2025-11..2026-11, not run)")
w = f.wf_windows(pd.period_range("2024-05", "2026-11", freq="M"))
print(w[w["test_month"].isin(["2024-05", "2024-07", "2024-08", "2025-04", "2025-05", "2025-10", "2025-11",
                              "2026-11"])][["test_month", "train_start", "train_end_excl", "span_days", "traded"]]
      .to_string(index=False))
check("every training window ends before its test month", (w["train_end_excl"] <= w["m"]).all())
check("first traded month is 2024-08 (window 2024-05-01..2024-07-31, 92 days)",
      w.loc[w["traded"], "test_month"].iloc[0] == "2024-08")
full = w[w["m"] >= pd.Timestamp("2025-05-01")]
check("365-day trailing window once history allows (span = 365 from 2025-05 on)", (full["span_days"] == 365).all())

# ---------- (8) logistic recovery ----------
print("\n== (8) combined-model logistic recovery, n = 20,000")
rng8 = np.random.default_rng(8)
n8 = 20_000
true = np.array([0.3, 0.9, 0.35])
price = rng8.uniform(0.02, 0.9, n8)
pm = 1 / (1 + np.exp(-(np.log(price / (1 - price)) + rng8.normal(0, 1, n8))))
pt = f.predict_combined(true, price, pm)
y8 = (rng8.random(n8) < pt).astype(int)
est, ok = f.fit_combined(price, pm, y8)
print(f"  true (a, b_m, b_w) = {true.tolist()}; estimated = {np.round(est, 3).tolist()}; converged {ok}")
check("recovered within 0.05", ok and np.abs(est - true).max() < 0.05)

# ---------- (9) null calibration ----------
print("\n== (9) null: price = true p, bid = ask = price, fees off; uninformed forecaster trades")


def null_world(rng, n_dates=300, k=6):
    q = rng.integers(3, 98, (n_dates, k)) / 100
    y = (rng.random((n_dates, k)) < q).astype(int)
    p = np.clip(q + rng.normal(0, 0.1, (n_dates, k)), 0.001, 0.999)  # noise only: no information
    side = f.decide(p.ravel(), q.ravel(), q.ravel(), mult=0)
    pr = f.profit(side, y.ravel(), q.ravel(), q.ravel(), mult=0)
    return np.repeat(np.arange(n_dates), k), side != None, pr  # noqa: E711


t0 = time.time()
rng9 = np.random.default_rng(99)
ps9 = np.array([f.mean_profit_bootstrap(*null_world(rng9), n_boot=500)["p"] for _ in range(300)])
k9 = int((ps9 < 0.10).sum())
lo9, hi9 = wilson(k9, len(ps9))
print(f"  rejection at p < 0.10: {k9 / len(ps9):.3f} ({k9}/{len(ps9)}), 95% Wilson CI [{lo9:.3f}, {hi9:.3f}]; "
      f"{time.time() - t0:.1f} s")
check("null rejection rate's CI includes 0.10", lo9 <= 0.10 <= hi9)

# ---------- (10) zero trades ----------
print("\n== (10) zero-trade handling")
r0 = f.mean_profit_bootstrap(np.arange(10), np.zeros(10, bool), np.zeros(10))
check("no trades in the sample -> M = NA, p = 1", np.isnan(r0["M"]) and r0["p"] == 1.0)
dts = np.arange(50)
trd = np.zeros(50, bool)
trd[0] = True  # one trade on one date; most resamples miss it
r1 = f.mean_profit_bootstrap(dts, trd, np.where(trd, 0.4, 0.0), n_boot=500)
zero_share = float((r1["boot"] == 0).mean())
print(f"  one trade among 50 dates: share of resamples with M* = 0 is {zero_share:.3f} "
      f"(theory (49/50)^50 = {(49 / 50) ** 50:.3f})")
check("a resample with 0 trades gives M* = 0 (no NaN)", np.isfinite(r1["boot"]).all() and 0.25 < zero_share < 0.50)

# ---------- (11) max drawdown ----------
print("\n== (11) max drawdown on a hand series")
series = [1.0, 2.0, -4.0, 1.0, -2.0, 5.0]  # cum: 0, 1, 3, -1, 0, -2, 3 -> peak 3, trough -2 -> 5
dd = f.max_drawdown(series)
print(f"  daily P&L {series}: max drawdown {dd} (hand: peak 3, trough −2 -> 5)")
check("max drawdown = 5", dd == 5.0)
check("drawdown counts a loss from the starting 0", f.max_drawdown([-1.0, -1.0]) == 2.0)

# ---------- (12) sanity world ----------
print("\n== (12) sanity: forecast carries information the price lacks -> combined arm M > 0 at zero spread")
rng12 = np.random.default_rng(12)


def info_world(rng, n):
    s1, s2 = rng.normal(0, 1.2, n), rng.normal(0, 0.8, n)
    q = 1 / (1 + np.exp(-(s1 + s2 - 1.5)))
    price = np.clip(np.rint(100 / (1 + np.exp(-(s1 - 1.5)))) / 100, 0.01, 0.99)  # market sees s1 only
    pm = 1 / (1 + np.exp(-(s2 + rng.normal(0, 0.5, n) - 1.5)))  # forecast sees s2 (noisily)
    return price, pm, (rng.random(n) < q).astype(int)


ptr, mtr, ytr = info_world(rng12, 20_000)
coef, _ = f.fit_combined(ptr, mtr, ytr)
pte, mte, yte = info_world(rng12, 20_000)
pc = f.predict_combined(coef, pte, mte)
dates12 = np.repeat(np.arange(4000), 5)
for mult in (0, 1):
    side = f.decide(pc, pte, pte, mult)
    r12 = f.mean_profit_bootstrap(dates12, side != None, f.profit(side, yte, pte, pte, mult), n_boot=500)  # noqa: E711
    print(f"  fee x{mult}: coef {np.round(coef, 3).tolist()}, trades {r12['n_trades']:,}, M = {r12['M']:+.4f} "
          f"[{r12['ci_lo']:+.4f}, {r12['ci_hi']:+.4f}]")
    if mult == 0:
        check("combined arm M > 0 with CI excluding 0 at zero spread, no fee", r12["ci_lo"] > 0)

print(f"\n{sum(ok_all)}/{len(ok_all)} checks passed")
