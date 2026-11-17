"""Phase 4 (Aim 1) evaluation on DEVELOPMENT test months (2024-05 .. 2025-10). Rules: CLAUDE.md
"Phase 4 pre-registration". Reads data/clean/aim1_predictions.parquet (from aim1_walkforward.py --fit).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim1_evaluate.py --primary

4e (--primary): L28 metrics table (models x ladder log loss, Brier, MAE, 80% coverage, n city-days) and the PRIMARY
bootstrap: delta = P_scaled − P_fixed ladder log loss at L28, paired date-block bootstrap (whole dates, B = 2000,
seed 5424), 95% percentile CI, share of resamples with delta < 0 (scaled better).
"""
import argparse

import numpy as np
import pandas as pd

import aim1_models as m
from common import CLEAN

B, SEED = 2000, 5424
MODELS = {"P_fixed": ("p_fixed", "sigma_fixed"), "P_scaled": ("p_scaled", "sigma_scaled"), "climatology": ("p_clim", None)}
KEY = ["city", "target_date"]

pd.set_option("display.width", 200)


def load(suffix=""):
    p = pd.read_parquet(CLEAN / f"aim1_predictions{suffix}.parquet")
    assert p["target_date"].max() <= pd.Timestamp("2025-10-31"), "holdout date in predictions"
    return p


def metrics_table(b):
    rows = {}
    for name, (pcol, scol) in MODELS.items():
        s = m.scores(b, pcol, "mu" if scol else None, scol, key=KEY)
        rows[name] = {"ladder_logloss": s["ladder_logloss"], "brier": s["brier"], "mae_mu": s.get("mae_mu", np.nan),
                      "cover80": s.get("cover80", np.nan), "n_citydays": s["n_citydays"],
                      "n_brackets": s["n_brackets"], "no_winner": s["n_no_winner"]}
    t = pd.DataFrame(rows).T
    return t.astype({c: int for c in ["n_citydays", "n_brackets", "no_winner"]})


def bootstrap_delta(b, a="p_scaled", ref="p_fixed", n_boot=B, seed=SEED):
    """delta = mean over city-days of [−log p_a(win) − (−log p_ref(win))]; resample whole dates."""
    w = b[b["y"] == 1]
    d = pd.DataFrame({"target_date": w["target_date"], "diff": -np.log(w[a]) + np.log(w[ref])})
    per_date = d.groupby("target_date")["diff"].agg(["sum", "size"])
    sums, cnts = per_date["sum"].to_numpy(), per_date["size"].to_numpy()
    delta = sums.sum() / cnts.sum()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(sums), size=(n_boot, len(sums)))
    boot = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"delta": delta, "ci_lo": lo, "ci_hi": hi, "share_lt0": float((boot < 0).mean()),
            "boot_sd": float(boot.std(ddof=1)), "n_dates": len(sums), "n_citydays": int(cnts.sum())}


def primary(p):
    b = p[p["decision_time"] == "L28"]
    print("== L28 metrics, development test months 2024-05 .. 2025-10 (pooled over cities)")
    print(metrics_table(b).to_string(float_format=lambda x: f"{x:.4f}"))
    r = bootstrap_delta(b)
    print(f"\n== PRIMARY: delta = P_scaled − P_fixed ladder log loss at L28 (negative = P_scaled better)")
    print(f"  delta = {r['delta']:+.4f}   95% CI [{r['ci_lo']:+.4f}, {r['ci_hi']:+.4f}]   "
          f"share of resamples with delta < 0 = {r['share_lt0']:.3f}")
    print(f"  bootstrap: B = {B}, seed {SEED}, {r['n_dates']} dates resampled whole ({r['n_citydays']} city-days); "
          f"bootstrap SD {r['boot_sd']:.4f}")
    print("  exploratory on development; the confirmatory test is the same comparison on the holdout (Phase 8)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--primary", action="store_true", help="4e: L28 table + primary bootstrap")
    a = ap.parse_args()
    p = load()
    if a.primary:
        primary(p)


if __name__ == "__main__":
    main()
