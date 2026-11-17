"""Phase 5b: tests for aim2_core.py on hand-worked and SIMULATED data only (no real data is read).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/test_aim2_core.py
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/test_aim2_core.py --null-check   (5b-extra)
"""
import sys
import time

import numpy as np
import pandas as pd
from scipy.stats import norm

import aim2_core as c

pd.set_option("display.width", 200)
ok_all = []


def check(name, cond):
    ok_all.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")


# ---------- simulation helpers ----------
LO = np.array([-np.inf, 66.5, 68.5, 70.5, 72.5, 74.5])
HI = np.array([66.5, 68.5, 70.5, 72.5, 74.5, np.inf])


def ladder(mu, sigma):
    return norm.cdf((HI - mu[:, None]) / sigma) - norm.cdf((LO - mu[:, None]) / sigma)


def simulate(n_dates, noise_a, noise_b, rng):
    """One 6-bracket ladder per date; truth q, forecasters A and B with forecast-centre errors noise_a / noise_b."""
    mu = 70.5 + rng.normal(0, 2, n_dates)
    q = ladder(mu, 2.0)
    win = np.array([rng.choice(6, p=qi / qi.sum()) for qi in q])
    y = np.zeros_like(q)
    y[np.arange(n_dates), win] = 1
    pa = ladder(mu + rng.normal(0, noise_a, n_dates), 2.0)
    pb = ladder(mu + rng.normal(0, noise_b, n_dates), 2.0)
    dates = np.repeat(np.arange(n_dates), 6)
    diff = (c.brier_terms(pa.ravel(), y.ravel()) - c.brier_terms(pb.ravel(), y.ravel()))
    true_delta = float(np.mean((pa - q) ** 2 - (pb - q) ** 2))  # E[(p−y)^2] = (p−q)^2 + q(1−q), given forecasts
    return dates, diff, true_delta


def wilson(k, n, z=1.959964):
    ph = k / n
    centre = (ph + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def null_check(n_sims=1000, n_dates=500, n_boot=500):
    """5b-extra (diagnostic only): null calibration of the date-block bootstrap p-value (same setup as check 6)."""
    print(f"== 5b-extra null check: {n_sims} simulations x {n_dates} dates x 6 brackets, two equally good forecasters "
          f"(centre error SD 1.0), B = {n_boot}, seed 5424")
    t0 = time.time()
    rng = np.random.default_rng(5424)
    ps = np.array([c.bootstrap_mean(*simulate(n_dates, 1.0, 1.0, rng)[:2], n_boot=n_boot, seed=5424)["p"]
                   for _ in range(n_sims)])
    for a in (0.10, 0.05):
        k = int((ps < a).sum())
        lo, hi = wilson(k, n_sims)
        print(f"  rejection rate at p < {a:.2f}: {k / n_sims:.3f} ({k}/{n_sims}); 95% Wilson CI [{lo:.3f}, {hi:.3f}]")
    counts, _ = np.histogram(ps, bins=np.linspace(0, 1, 11))
    print("  null p-value histogram (counts per decile; uniform = 100 each):")
    print(pd.Series(counts, index=[f"[{i / 10:.1f},{(i + 1) / 10:.1f})" for i in range(10)]).to_string())
    lo10, hi10 = wilson(int((ps < 0.10).sum()), n_sims)
    verdict = ("CI includes 0.10 -> nothing changes" if lo10 <= 0.10 <= hi10 else
               "CI lower bound above 0.10 -> keep method, record rate as a caveat" if lo10 > 0.10 else
               "CI upper bound below 0.10 (conservative)")
    print(f"  decision rule: {verdict}")
    print(f"  runtime {time.time() - t0:.1f} s")


if "--null-check" in sys.argv:
    null_check()
    sys.exit(0)


# ---------- (1) Brier and log loss by hand ----------
print("== (1) Brier and ladder log loss, hand-worked")
p, y = np.array([0.2, 0.5, 0.3]), np.array([0, 1, 0])
print(f"  Brier p=[0.2,0.5,0.3], y=[0,1,0]: {c.brier(p, y):.6f}  (hand: (0.04+0.25+0.09)/3 = {0.38 / 3:.6f})")
check("Brier matches hand value", np.isclose(c.brier(p, y), 0.38 / 3))
toy = pd.DataFrame({"event_ticker": ["A"] * 3 + ["B"] * 2, "target_date": ["d1"] * 3 + ["d2"] * 2,
                    "p": [0.2, 0.5, 0.3, 0.001, 0.999], "y": [0, 1, 0, 1, 0]})
ll = c.ladder_logloss_terms(toy, "p")
hand = (-np.log(0.5) - np.log(0.005)) / 2
print(f"  log loss: event A winner p=0.5 -> {ll['loss'].iloc[0]:.4f}; event B winner p=0.001 clipped to 0.005 -> "
      f"{ll['loss'].iloc[1]:.4f}; mean {ll['loss'].mean():.4f} (hand: (0.6931 + 5.2983)/2 = {hand:.4f})")
check("ladder log loss matches hand value (incl. clip)", np.isclose(ll["loss"].mean(), hand))

# ---------- (2) normalization ----------
print("\n== (2) ladder normalization")
nt = pd.DataFrame({"event_ticker": ["A", "A", "A", "B", "B"], "p": [0.3, 0.3, 0.6, 0.005, 0.02]})
nt["pn"] = c.normalize_ladder(nt, "p")
print(f"  A: [0.3, 0.3, 0.6] -> {nt['pn'][:3].round(4).tolist()};  B: [0.005, 0.02] -> {nt['pn'][3:].round(4).tolist()}")
sums = nt.groupby("event_ticker")["pn"].sum()
check("normalized p sums to 1 per event (before clip)", np.allclose(sums, 1, atol=1e-12))

# ---------- (3) BH ----------
print("\n== (3) Benjamini–Hochberg, hand example (m = 6)")
pv = np.array([0.01, 0.04, 0.03, 0.20, 0.05, 0.50])
q = c.bh_qvalues(pv)
print("  sorted p:  0.01  0.03  0.04  0.05  0.20  0.50")
print("  p·m/rank:  0.060 0.090 0.080 0.075 0.240 0.500")
print("  monotone (min from the top): 0.060 0.075 0.075 0.075 0.240 0.500")
hand_q = np.array([0.06, 0.075, 0.075, 0.24, 0.075, 0.50])  # back in original order
print(f"  input order p = {pv.tolist()}\n  q (code)      = {np.round(q, 4).tolist()}\n  q (hand)      = {hand_q.tolist()}")
check("BH q-values match hand computation", np.allclose(q, hand_q))
check("BH: q < 0.10 for exactly the 4 tests p in {0.01,0.03,0.04,0.05}", (q < 0.10).sum() == 4)

# ---------- (4) block integrity ----------
print("\n== (4) bootstrap keeps every bracket of a date together")
rng = np.random.default_rng(1)
n_dates = 40
blk = pd.DataFrame({"date": np.repeat(np.arange(n_dates), rng.integers(3, 19, n_dates))})  # 3–18 brackets per date
blk["v"] = rng.normal(0, 1, len(blk))
res = c.bootstrap_mean(blk["date"], blk["v"], n_boot=50, seed=7)
dates_sorted = np.sort(blk["date"].unique())  # groupby order used inside bootstrap_mean
idx = c.draw_dates(len(dates_sorted), 50, 7)
size = blk.groupby("date").size()
intact, means = True, []
for r in range(50):
    drawn = dates_sorted[idx[r]]
    frame = pd.concat([blk[blk["date"] == d] for d in drawn])  # explicit resample of whole dates
    cnt = frame.groupby("date").size()
    mult = pd.Series(drawn).value_counts()
    intact &= bool((cnt == size[cnt.index] * mult[cnt.index]).all())  # each drawn date carries all its brackets
    means.append(frame["v"].mean())
print(f"  50 explicit resamples: every drawn date carries all its brackets (x times drawn): {intact}")
print(f"  explicit-frame means vs fast bootstrap: max abs diff {np.max(np.abs(np.array(means) - res['boot'])):.2e}")
check("block integrity holds", intact)
check("fast bootstrap equals mean over explicitly resampled whole dates", np.allclose(means, res["boot"]))


# ---------- (5) A truly better ----------
print("\n== (5) simulated 500 dates x 6 brackets, A truly better (centre error SD 0.5 vs 2.0 °F)")
d5, v5, t5 = simulate(500, 0.5, 2.0, np.random.default_rng(5424))
r5 = c.bootstrap_mean(d5, v5)
print(f"  true delta (given forecasts) {t5:+.5f}; estimate {r5['delta']:+.5f}; 95% CI [{r5['ci_lo']:+.5f}, "
      f"{r5['ci_hi']:+.5f}]; share<0 {r5['share_lt0']:.3f}; p {r5['p']:.4f}")
check("CI excludes 0", r5["ci_hi"] < 0)
check("CI covers the true delta", r5["ci_lo"] <= t5 <= r5["ci_hi"])

# ---------- (6) null ----------
print("\n== (6) null: A and B equally good (both centre error SD 1.0), 200 simulations x 500 dates, B = 500")
t0 = time.time()
rng6 = np.random.default_rng(99)
ps = np.array([c.bootstrap_mean(*simulate(500, 1.0, 1.0, rng6)[:2], n_boot=500, seed=5424)["p"] for _ in range(200)])
rate = float((ps < 0.10).mean())
print(f"  rejection rate at p < 0.10: {rate:.3f} ({int((ps < 0.10).sum())}/200); nominal 0.10; {time.time() - t0:.1f} s")
check("null rejection rate within [0.04, 0.17]", 0.04 <= rate <= 0.17)

# ---------- (7) bin edges ----------
print("\n== (7) bin edges")
pb_in = [0.0, 0.0999, 0.10, 0.2999, 0.30, 0.70, 0.90, 0.995, 1.00, 0.13 - 0.03]
print("  price:", dict(zip([f"{x:.4g}" for x in pb_in], c.price_bin(pb_in))))
check("price 0.10 -> [0.10,0.30); 1.00 -> [0.90,1.00]; 0.13−0.03 -> [0.10,0.30)",
      c.price_bin([0.10])[0] == "[0.10,0.30)" and c.price_bin([1.0])[0] == "[0.90,1.00]"
      and c.price_bin([0.13 - 0.03])[0] == "[0.10,0.30)" and c.price_bin([0.0])[0] == "[0.00,0.10)")
db_in = [-0.5, -0.10, -0.0999, -0.03, -0.0299, 0.0, 0.0299, 0.03, 0.13 - 0.10, 0.0999, 0.10, 0.6]
print("  disagreement:", dict(zip([f"{x:.4g}" for x in db_in], c.disagreement_bin(db_in))))
check("d = 0.03 -> [0.03,0.10); −0.03 -> (−0.10,−0.03]; ±0.10 -> outer bins; 0.13−0.10 -> [0.03,0.10)",
      list(c.disagreement_bin([0.03, -0.03, 0.10, -0.10, 0.13 - 0.10]))
      == ["[0.03,0.10)", "(-0.10,-0.03]", "[0.10,inf)", "(-inf,-0.10]", "[0.03,0.10)"])
print("  reliability:", dict(zip(["0.005", "0.05", "0.0999", "0.995", "1.0"], c.reliability_bin([0.005, 0.05, 0.0999, 0.995, 1.0]))))
check("reliability 0.05 -> 0.05-0.10; 1.00 -> 0.90-1.00",
      c.reliability_bin([0.05])[0] == "0.05-0.10" and c.reliability_bin([1.0])[0] == "0.90-1.00")

print(f"\n{sum(ok_all)}/{len(ok_all)} checks passed")
