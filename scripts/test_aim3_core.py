"""Phase 6d: tests for aim3_core.py on SYNTHETIC / SIMULATED data only (no real candles, forecasts or responses).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/test_aim3_core.py
"""
import time
import warnings

import numpy as np
import pandas as pd
from scipy.stats import norm

import aim3_core as a

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
pd.set_option("display.width", 200)
ok_all = []
M = pd.Timedelta(minutes=1)


def check(name, cond):
    ok_all.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")


def candles(rows):
    return pd.DataFrame(rows, columns=["end_period_ts", "bid_close", "ask_close"]).assign(
        end_period_ts=lambda d: pd.to_datetime(d["end_period_ts"], utc=True)).sort_values("end_period_ts")


R = pd.Timestamp("2025-06-10 14:08", tz="UTC")

# ---------- (1) step at R + 10 ----------
print("== (1) synthetic step: mid 0.42 until R+10, then 0.52")
c1 = candles([(R - 30 * M, 0.40, 0.44), (R + 10 * M, 0.50, 0.54)])
q = a.asof_quotes(c1, "X", [R - 5 * M] + [R + k * M for k in a.HORIZONS])
pre = q["mid"].iloc[0]
r_up = a.signed_responses(pre, q["mid"].iloc[1:], +1)
r_dn = a.signed_responses(pre, q["mid"].iloc[1:], -1)
print(f"  mid(R−5) = {pre:.2f}; r_k (d=+1) for k={a.HORIZONS}: {np.round(r_up, 4).tolist()}; d=−1: "
      f"{np.round(r_dn, 4).tolist()}")
check("r_5 = 0 and r_15 = +0.10 (d=+1); r_15 = −0.10 (d=−1)",
      np.isclose(r_up[0], 0) and np.isclose(r_up[1], 0.10) and np.isclose(r_dn[1], -0.10))

# ---------- (2) forward fill never uses a later candle ----------
print("\n== (2) as-of forward fill")
c2 = candles([(R - 60 * M, 0.20, 0.24), (R, 0.30, 0.34), (R + 1 * M, 0.60, 0.64)])
tq = [R - 61 * M, R - 30 * M, R - pd.Timedelta(seconds=1), R, R + pd.Timedelta(seconds=59)]
q2 = a.asof_quotes(c2, "X", tq)
print(q2[["t", "bid", "ask", "mid", "age_min"]].to_string(index=False))
check("before first candle -> NaN; between candles -> earlier candle; at exactly t -> that candle; never later",
      np.isnan(q2["mid"].iloc[0]) and np.isclose(q2["mid"].iloc[1], 0.22) and np.isclose(q2["mid"].iloc[2], 0.22)
      and np.isclose(q2["mid"].iloc[3], 0.32) and np.isclose(q2["mid"].iloc[4], 0.32))
check("quote age measured from the as-of candle (30 min at R−30)", np.isclose(q2["age_min"].iloc[1], 30))

# ---------- (3) one-sided quotes ----------
print("\n== (3) one-sided quotes -> missing mid")
c3 = candles([(R - 10 * M, 0.0, 0.04), (R - 5 * M, 0.95, 1.0), (R, 0.10, 0.12)])
q3 = a.asof_quotes(c3, "X", [R - 10 * M, R - 5 * M, R])
print(f"  bid/ask (0.00, 0.04) -> mid {q3['mid'].iloc[0]}; (0.95, 1.00) -> {q3['mid'].iloc[1]}; "
      f"(0.10, 0.12) -> {q3['mid'].iloc[2]:.2f}")
check("bid = 0 or ask = 1 gives NaN mid; two-sided gives the mid",
      np.isnan(q3["mid"].iloc[0]) and np.isnan(q3["mid"].iloc[1]) and np.isclose(q3["mid"].iloc[2], 0.11))
check("NaN mid at R + k gives NaN r_k (dropped at that horizon)", np.isnan(a.signed_responses(0.3, np.nan, 1)))

# ---------- (4) previous-run lookup ----------
print("\n== (4) previous NBS run for the same target date; 13Z run missing")
T = pd.Timestamp("2025-06-11")
runs = pd.DataFrame({"station": "KNYC", "target_date": T,
                     "runtime": pd.to_datetime(["2025-06-10 01:00", "2025-06-10 07:00", "2025-06-10 19:00"], utc=True),
                     "txn": [80.0, 81.0, 83.0], "xnd": [2.0, 2.1, 2.2]})
pr = a.previous_runs(runs)
print(pr[["runtime", "txn", "prev_runtime", "prev_txn", "gap_h", "d_txn"]].to_string(index=False))
check("19Z's previous run is 07Z (13Z skipped), gap 12 h, Δtxn = +2; first run has no previous",
      pr["gap_h"].iloc[2] == 12 and pr["d_txn"].iloc[2] == 2 and np.isnan(pr["gap_h"].iloc[0]))
check("release time = runtime + 1:08", a.release_time(pr["runtime"].iloc[2]) == pd.Timestamp("2025-06-10 20:08", tz="UTC"))

# ---------- (5) latest MAV as of R ----------
print("\n== (5) latest MAV with runtime + 5:45 <= R")
mav = pd.DataFrame({"station": "KNYC", "target_date": T, "mav": [79.0, 80.0, 82.0],
                    "runtime": pd.to_datetime(["2025-06-10 00:00", "2025-06-10 06:00", "2025-06-10 12:00"], utc=True)})
ev = pd.DataFrame({"station": "KNYC", "target_date": T, "R": [R, pd.Timestamp("2025-06-10 17:45", tz="UTC")]})
lm = a.latest_mav(ev, mav)
print(lm[["R", "mav_runtime", "mav"]].to_string(index=False))
check("R = 14:08 -> 06Z MAV (12Z available only 17:45); R = 17:45 -> 12Z (<= is inclusive)",
      lm["mav"].tolist() == [80.0, 82.0])

# ---------- (6) P_scaled from a fold's parameters ----------
print("\n== (6) P_scaled from an aim1_params row (made-up parameters)")
par = {"icpt_CHI": 1.0, "icpt_MIA": 1.5, "icpt_NY": 0.5, "b_nbs": 0.8, "b_mav": 0.2, "c0": 0.9, "c_MIA": -0.4,
       "c_NY": 0.0, "c1_xnd": 0.2, "c2_absdiff": 0.0, "z_mean_xnd": 2.5, "z_sd_xnd": 0.5, "z_mean_absdiff": 1.5,
       "z_sd_absdiff": 1.2}
lo = np.array([-np.inf, 80.5, 82.5, 84.5, 86.5, 88.5])
hi = np.array([80.5, 82.5, 84.5, 86.5, 88.5, np.inf])
p_new = a.p_scaled(par, ["NY"] * 6, [85.0] * 6, [83.0] * 6, [3.0] * 6, lo, hi, clip=False)
mu = 0.5 + 0.8 * 85 + 0.2 * 83
s = np.exp(0.9 + 0.2 * (3.0 - 2.5) / 0.5)
hand = norm.cdf((hi - mu) / s) - norm.cdf((lo - mu) / s)
print(f"  μ = {mu:.2f}, σ = {s:.3f}; p = {np.round(p_new, 4).tolist()}; sum {p_new.sum():.12f}")
check("matches hand μ/σ and sums to 1 on a contiguous ladder", np.allclose(p_new, hand) and np.isclose(p_new.sum(), 1))
p_old = a.p_scaled(par, ["NY"] * 6, [83.0] * 6, [83.0] * 6, [3.0] * 6, lo, hi)
print(f"  Δp for a +2 °F NBS revision: {np.round(a.p_scaled(par, ['NY'] * 6, [85.0] * 6, [83.0] * 6, [3.0] * 6, lo, hi) - p_old, 3).tolist()}")

# ---------- (7) multinomial LR recovers coefficients ----------
print("\n== (7) multinomial LR (reference class = up), n = 20,000, λ = 0")
rng = np.random.default_rng(5424)
n, p = 20_000, 3
X = rng.normal(size=(n, p))
W_true = np.array([[0.2, 1.0], [1.0, -0.5], [-0.8, 0.0], [0.0, 0.7]])  # rows: intercept, x1..x3; cols: down, flat
Pt = a._softmax(np.column_stack([np.ones(n), X]) @ np.column_stack([W_true, np.zeros(p + 1)]))
y = np.array([rng.choice(3, p=pi) for pi in Pt])
W, ok = a.fit_mlr(X, y, 0.0)
print(pd.DataFrame(np.column_stack([W_true, W[:, :2]]), index=["icpt", "x1", "x2", "x3"],
                   columns=["true_down", "true_flat", "est_down", "est_flat"]).round(3).to_string())
check("λ = 0 recovers every coefficient within 0.10", ok and np.abs(W[:, :2] - W_true).max() < 0.10)
W10, _ = a.fit_mlr(X, y, 10.0)
check("λ = 10 shrinks the slopes toward 0", np.abs(W10[1:, :2]).max() < 0.5 * np.abs(W[1:, :2]).max())
months = np.repeat(np.arange(6), n // 6 + 1)[:n]
cv = a.lomo_cv(X, y, months, [0, 0.01, 0.1, 1, 10])
print("  LOMO CV (6 simulated months):\n" + cv.round(4).to_string(index=False))
check("CV picks a small λ when the signal is real (λ <= 0.1)", cv.loc[cv["cv_logloss"].idxmin(), "lambda"] <= 0.1)

# ---------- (8) metrics ----------
print("\n== (8) AUC and labels")
Pa = np.array([[0.9, 0.05, 0.05], [0.6, 0.2, 0.2], [0.2, 0.7, 0.1], [0.1, 0.1, 0.8]])
ya = np.array([0, 0, 1, 2])
check("perfectly ranked toy example: macro AUC = 1", np.isclose(a.macro_auc(Pa, ya), 1.0))
check("log loss toy = mean(−log(0.9, 0.6, 0.7, 0.8))", np.isclose(a.log_loss(Pa, ya), -np.mean(np.log([.9, .6, .7, .8]))))
lab = a.direction_label([0.01, 0.0099, -0.01, -0.0099, np.nan, 0.31 - 0.30])
print(f"  labels for [0.01, 0.0099, −0.01, −0.0099, NaN, 0.31−0.30]: {lab.tolist()}")
check("edges: +0.01 up, −0.01 down, inside flat, NaN None, float-noise 0.31−0.30 up",
      lab.tolist() == ["up", "flat", "down", "flat", None, "up"])

# ---------- (9) ratio bootstrap ----------
print("\n== (9) ratio-of-means date-block bootstrap: true A = 0.40")


def sim_ratio(rng, n_dates=400, A=0.40):
    k = rng.integers(2, 12, n_dates)
    dates = np.repeat(np.arange(n_dates), k)
    den = rng.uniform(0.02, 0.2, len(dates))
    shock = np.repeat(rng.normal(0, 0.03, n_dates), k)  # date-level common shock (why date blocks are needed)
    num = A * den + shock + rng.normal(0, 0.05, len(dates))
    return dates, num, den


d9, n9, e9 = sim_ratio(np.random.default_rng(1))
r9 = a.ratio_bootstrap(d9, n9, e9)
print(f"  one sample: A = {r9['est']:.3f} [{r9['ci_lo']:.3f}, {r9['ci_hi']:.3f}], p = {r9['p']:.4f}")
check("CI covers 0.40 and excludes 0", r9["ci_lo"] <= 0.40 <= r9["ci_hi"] and r9["ci_lo"] > 0)
t0 = time.time()
rng9 = np.random.default_rng(2)
cover = np.mean([(lambda r: r["ci_lo"] <= 0.40 <= r["ci_hi"])(a.ratio_bootstrap(*sim_ratio(rng9), n_boot=500))
                 for _ in range(200)])
print(f"  coverage of the 95% CI over 200 simulations (B = 500): {cover:.3f}; {time.time() - t0:.1f} s")
check("coverage within [0.90, 0.99]", 0.90 <= cover <= 0.99)
grp = np.repeat(np.random.default_rng(3).random(400) < 0.5, 1)[d9]
rd = a.ratio_diff_bootstrap(d9, n9, e9, grp)
print(f"  difference of two groups with the same true A: {rd['est']:+.3f} [{rd['ci_lo']:+.3f}, {rd['ci_hi']:+.3f}]")
check("difference CI covers 0", rd["ci_lo"] <= 0 <= rd["ci_hi"])
n9b = n9.copy()
n9b[np.arange(len(n9)) % 7 == 0] = np.nan
r9b = a.ratio_bootstrap(d9, n9b, e9)
keep = np.isfinite(n9b)
check("rows with NaN r_k are dropped from both Σ r and Σ |Δp|", np.isclose(r9b["est"], n9b[keep].sum() / e9[keep].sum()))

print(f"\n{sum(ok_all)}/{len(ok_all)} checks passed")
