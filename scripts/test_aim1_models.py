"""Phase 4b: tests for aim1_models.py on SIMULATED data (plus ladder STRUCTURE only; no labels, no outcomes).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/test_aim1_models.py
"""
import numpy as np
import pandas as pd

import aim1_models as m
from common import CLEAN

pd.set_option("display.width", 200)
rng = np.random.default_rng(5424)
ok_all = []


def check(name, cond):
    ok_all.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")


# ---------- (1) parameter recovery on simulated data ----------
print("== (1) simulated recovery (n = 1,000; and n = 50,000 to show consistency)")
TRUE = {"icpt": {"CHI": 2.0, "MIA": 5.0, "NY": -1.0}, "b_nbs": 0.6, "b_mav": 0.4,
        "c0": np.log(2.5), "c_MIA": -0.4, "c_NY": 0.1, "c1_xnd": 0.20, "c2_absdiff": 0.10}


def simulate(n):
    city = rng.choice(["CHI", "MIA", "NY"], n)
    nbs = rng.normal(70, 15, n)
    mav = nbs + rng.normal(0, 2.5, n)
    xnd = rng.uniform(1.5, 4.5, n)
    df = pd.DataFrame({"city": city, "nbs": nbs, "mav": mav, "xnd": xnd})
    raw = np.column_stack([xnd, np.abs(nbs - mav)])
    z = (raw - raw.mean(0)) / raw.std(0, ddof=1)  # same standardization the fit uses
    ls = TRUE["c0"] + np.select([city == "MIA", city == "NY"], [TRUE["c_MIA"], TRUE["c_NY"]], 0.0) \
        + TRUE["c1_xnd"] * z[:, 0] + TRUE["c2_absdiff"] * z[:, 1]
    mu = pd.Series(city).map(TRUE["icpt"]).to_numpy() + TRUE["b_nbs"] * nbs + TRUE["b_mav"] * mav
    df["label"] = mu + np.exp(ls) * rng.standard_normal(n)
    df["true_sigma"] = np.exp(ls)
    return df


rows = []
for n in (1_000, 50_000):
    d = simulate(n)
    pm = m.fit_mu(d)
    mu = m.predict_mu(pm, d)
    ps = m.fit_sigma_scaled(d, mu)
    est = {f"icpt_{c}": pm["intercept"][c] for c in pm["cities"]} | {"b_nbs": pm["b_nbs"], "b_mav": pm["b_mav"]} \
        | dict(zip(ps["names"], ps["coef"]))
    rows.append(pd.Series(est, name=f"est n={n:,}"))
    if n == 1_000:
        d1, pm1, ps1, mu1 = d, pm, ps, mu
truth = pd.Series({f"icpt_{c}": v for c, v in TRUE["icpt"].items()} | {k: TRUE[k] for k in
                  ["b_nbs", "b_mav", "c0", "c_MIA", "c_NY", "c1_xnd", "c2_absdiff"]}, name="true")
tab = pd.concat([truth] + rows, axis=1)
print(tab.round(3).to_string())
print(f"  L-BFGS-B converged: {ps1['converged']}")
err = (tab["est n=50,000"] - tab["true"]).abs()
check("n=50,000: every coefficient within 0.05 of truth", (err < 0.05).all())
check("n=1,000: slopes within 0.05, sigma coefs within 0.15",
      (abs(tab.loc[["b_nbs", "b_mav"], "est n=1,000"] - tab.loc[["b_nbs", "b_mav"], "true"]) < 0.05).all()
      and (abs(tab.loc[["c0", "c_MIA", "c_NY", "c1_xnd", "c2_absdiff"], "est n=1,000"]
               - tab.loc[["c0", "c_MIA", "c_NY", "c1_xnd", "c2_absdiff"], "true"]) < 0.15).all())
sf = m.fit_sigma_fixed(d1, mu1)
true_rms = d1.groupby("city")["true_sigma"].apply(lambda s: np.sqrt((s ** 2).mean()))
print("  P_fixed sigma_city vs true RMS sigma by city:")
print(pd.DataFrame({"sigma_fixed": pd.Series(sf), "true_rms_sigma": true_rms}).round(3).to_string())
check("P_fixed sigma_city within 10% of true RMS sigma", (abs(pd.Series(sf) / true_rms - 1) < 0.10).all())
# scaled sigma should beat fixed sigma on fresh simulated data (it is the true model)
t = simulate(5_000)
mu_t = m.predict_mu(pm1, t)
r = t["label"] - mu_t
nll = lambda s: float(np.mean(np.log(s) + r ** 2 / (2 * s ** 2)))
nll_s, nll_f = nll(m.predict_sigma_scaled(ps1, t)), nll(m.predict_sigma_fixed(sf, t))
print(f"  fresh simulated data, mean Gaussian NLL: scaled {nll_s:.4f}  fixed {nll_f:.4f}")
check("scaled sigma has lower NLL than fixed on fresh simulated data", nll_s < nll_f)

# ---------- (2) contiguous 6-bracket ladder sums to 1 ----------
print("\n== (2) made-up contiguous 6-bracket ladder")
lo = np.array([-np.inf, 60.5, 62.5, 64.5, 66.5, 68.5])
hi = np.array([60.5, 62.5, 64.5, 66.5, 68.5, np.inf])
sums = []
for mu_, s_ in [(55, 2), (63.7, 1.5), (65, 3), (75, 4), (64.5, 0.3)]:
    p = m.bracket_prob(mu_, s_, lo, hi, clip=False)
    sums.append(p.sum())
    print(f"  mu={mu_:5.1f} sigma={s_:3.1f}: p = {np.round(p, 4)}  sum = {p.sum():.12f}")
check("model probabilities sum to 1 (before clipping)", np.allclose(sums, 1, atol=1e-12))
cl = m.fit_clim(pd.DataFrame({"city": "NY", "target_date": pd.to_datetime(["2024-07-01"] * 3),
                              "label": [60.0, 60.0, 61.0]}))
k, pr = cl[("NY", 7)]
print(f"  toy climatology highs [60, 60, 61]: support {k.min()}..{k.max()} ({len(k)} ints), "
      f"P(60) = {pr[k == 60][0]:.4f} (hand: 3/25 = 0.1200), P(61) = {pr[k == 61][0]:.4f} (hand: 2/25 = 0.0800)")
check("toy climatology matches hand calculation", np.isclose(pr[k == 60][0], 3 / 25) and np.isclose(pr[k == 61][0], 2 / 25))
pc = m.predict_clim(cl, pd.DataFrame({"city": "NY", "target_date": pd.Timestamp("2025-07-04"), "lo": lo, "hi": hi}))
print(f"  climatology on the ladder: {np.round(pc, 4)}  sum = {pc.sum():.12f}")
check("climatology bracket probabilities sum to 1", np.isclose(pc.sum(), 1))

# ---------- (3) real development ladders: structure only ----------
print("\n== (3) real development ladders (lo/hi only; no labels, no results read)")
s = pd.read_parquet(CLEAN / "market_snapshots.parquet",
                    columns=["event_ticker", "decision_time", "split", "target_date", "lo", "hi"])
s = s[(s["split"] == "dev") & (s["decision_time"] == "L28")].sort_values(["event_ticker", "lo"])


def ladder_kind(g):
    lo_, hi_ = g["lo"].to_numpy(), g["hi"].to_numpy()
    if not (np.isneginf(lo_[0]) and np.isposinf(hi_[-1])):
        return "missing tail"
    step = lo_[1:] - hi_[:-1]
    if np.all(step == 0):
        return "contiguous"
    return "gap" if np.all(step >= 0) else "overlap"


kind = s.groupby("event_ticker")[["lo", "hi"]].apply(ladder_kind)
print(kind.value_counts().to_string())
nb = s.groupby("event_ticker").size()
print("  brackets per ladder:", nb.value_counts().sort_index().to_dict())
if (kind != "contiguous").any():
    bad = kind[kind != "contiguous"].index[:5]
    print(s[s["event_ticker"].isin(bad)].to_string(index=False))
pr_sum = [m.bracket_prob(70, 3, g["lo"], g["hi"], clip=False).sum() for _, g in s.groupby("event_ticker")]
print(f"  model probs (mu=70, sigma=3) summed per ladder: min {min(pr_sum):.12f}, max {max(pr_sum):.12f}")

# ---------- (4) log loss / Brier hand check ----------
print("\n== (4) 3-row toy ladder: p = [0.2, 0.5, 0.3], winner = middle; mu = 65, sigma = 2, label = 66")
toy = pd.DataFrame({"city": "NY", "target_date": pd.Timestamp("2024-06-01"), "lo": [-np.inf, 64.5, 66.5],
                    "hi": [64.5, 66.5, np.inf], "p": [0.2, 0.5, 0.3], "label": 66.0, "mu": 65.0, "sigma": 2.0})
toy["y"] = m.winning(toy["label"], toy["lo"], toy["hi"])
sc = m.scores(toy, "p", "mu", "sigma")
print(f"  y = {toy['y'].tolist()}; scores = {sc}")
print(f"  hand: log loss = -ln 0.5 = {-np.log(0.5):.6f}; Brier = (0.04 + 0.25 + 0.09)/3 = {0.38 / 3:.6f}; "
      f"MAE = 1; covered (|1| <= 1.2816*2 = 2.563) = 1")
check("toy scores match hand calculation",
      np.isclose(sc["ladder_logloss"], -np.log(0.5)) and np.isclose(sc["brier"], 0.38 / 3)
      and sc["mae_mu"] == 1 and sc["cover80"] == 1 and sc["n_no_winner"] == 0)

print(f"\n{sum(ok_all)}/{len(ok_all)} checks passed")
