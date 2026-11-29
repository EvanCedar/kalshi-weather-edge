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


def bootstrap_delta(b, a="p_scaled", ref="p_fixed", n_boot=B, seed=SEED, block="date"):
    """delta = mean over city-days of [−log p_a(win) − (−log p_ref(win))]; resample whole dates
    (pre-registered) or whole calendar weeks Mon–Sun (block="week"; post-hoc robustness, NOT pre-registered)."""
    w = b[b["y"] == 1]
    unit = w["target_date"] if block == "date" else w["target_date"].dt.to_period("W-SUN")
    d = pd.DataFrame({"target_date": unit, "diff": -np.log(w[a]) + np.log(w[ref])})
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


def fmt_ci(r):
    return f"{r['delta']:+.4f} [{r['ci_lo']:+.4f}, {r['ci_hi']:+.4f}]  share<0 {r['share_lt0']:.3f}  units {r['n_dates']}"


def grouped(b, col):
    out = []
    for g, bb in b.groupby(col):
        t = metrics_table(bb)
        for model in t.index:
            out.append({col: g, "model": model, **t.loc[model, ["ladder_logloss", "brier", "mae_mu", "cover80",
                                                                "n_citydays"]].to_dict()})
    t = pd.DataFrame(out).pivot(index=col, columns="model")
    return t


def reliability(b, out=None, title=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    edges = [0, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0001]
    labels = [f"{edges[i]:.2f}-{min(edges[i + 1], 1):.2f}" for i in range(len(edges) - 1)]
    tabs = {}
    fig, ax = plt.subplots(figsize=(5.5, 5.5), dpi=120)
    ax.plot([0, 1], [0, 1], color="0.6", lw=1, ls="--", label="perfect")
    for name, (pcol, _) in MODELS.items():
        bins = pd.cut(b[pcol], edges, right=False, labels=labels)
        t = b.groupby(bins, observed=False).agg(mean_pred=(pcol, "mean"), obs_freq=("y", "mean"), n=("y", "size"))
        tabs[name] = t
        ax.plot(t["mean_pred"], t["obs_freq"], marker="o", ms=4, lw=1.3, label=name)
    ax.set_xlabel("mean predicted probability (bin)")
    ax.set_ylabel("observed frequency")
    ax.set_title("Aim 1 reliability, L28, development test months\n2024-05..2025-10, 9,876 brackets")
    ax.legend(frameon=False)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    fig.tight_layout()
    if title:
        ax.set_title(title)
    out = out or CLEAN.parents[1] / "figures" / "aim1_reliability_L28.png"
    out.parent.mkdir(exist_ok=True)
    fig.savefig(out)
    return tabs, out


def sigma_coefs(p):
    par = pd.read_parquet(CLEAN / "aim1_params.parquet")
    par = par[par["decision_time"] == "L28"]
    print("== (descriptive) L28 P_scaled log-sigma coefficients across the 18 folds (CHI baseline; per training-SD)")
    rows = {}
    for c in ["c0", "c_MIA", "c_NY", "c1_xnd", "c2_absdiff"]:
        x = par[c]
        rows[c] = {"median": x.median(), "min": x.min(), "max": x.max(), "share_gt0": (x > 0).mean()}
    print(pd.DataFrame(rows).T.round(3).to_string())
    # contribution of each term to log sigma on the L28 test predictions (one row per city-day)
    b = p[p["decision_time"] == "L28"].drop_duplicates(KEY).merge(par, left_on="fold", right_on="fold")
    z_x = (b["xnd"] - b["z_mean_xnd"]) / b["z_sd_xnd"]
    z_d = ((b["nbs"] - b["mav"]).abs() - b["z_mean_absdiff"]) / b["z_sd_absdiff"]
    contrib = pd.DataFrame({"city": np.select([b["city"] == "MIA", b["city"] == "NY"], [b["c_MIA"], b["c_NY"]], 0.0),
                            "xnd": b["c1_xnd"] * z_x, "absdiff": b["c2_absdiff"] * z_d})
    print("  SD of each term's contribution to log sigma over L28 test city-days (bigger = drives sigma more):")
    print("  " + str(contrib.std().round(3).to_dict()))
    print(f"  sigma_scaled / sigma_fixed ratio over test city-days: "
          f"p5 {np.percentile(b['sigma_scaled'] / b['sigma_fixed'], 5):.2f}, median "
          f"{np.median(b['sigma_scaled'] / b['sigma_fixed']):.2f}, p95 "
          f"{np.percentile(b['sigma_scaled'] / b['sigma_fixed'], 95):.2f}")


def secondary(p):
    for dt in ["L36", "L16"]:
        b = p[p["decision_time"] == dt]
        print(f"== (secondary) {dt} metrics, development test months")
        print(metrics_table(b).to_string(float_format=lambda x: f"{x:.4f}"))
        print(f"  delta P_scaled − P_fixed (date-block bootstrap): {fmt_ci(bootstrap_delta(b))}\n")

    b = p[p["decision_time"] == "L28"]
    print("== (post-hoc robustness, NOT pre-registered) PRIMARY delta at L28 with a calendar-week block bootstrap")
    print(f"  date blocks (pre-registered): {fmt_ci(bootstrap_delta(b))}")
    print(f"  week blocks (post-hoc):       {fmt_ci(bootstrap_delta(b, block='week'))}\n")

    sigma_coefs(p)

    print("\n== (descriptive) L28 by city")
    print(grouped(b, "city").round(4).to_string())
    print("\n== (descriptive) L28 by year (2024 = May–Dec, 2025 = Jan–Oct)")
    print(grouped(b.assign(year=b["target_date"].dt.year), "year").round(4).to_string())
    print("  delta P_scaled − P_fixed by city / year (date-block bootstrap, descriptive):")
    for col, bb in [("city", b), ("year", b.assign(year=b["target_date"].dt.year))]:
        for g, x in bb.groupby(col):
            print(f"    {g}: {fmt_ci(bootstrap_delta(x))}")

    print("\n== (descriptive) L28: P_scaled − climatology ladder log loss (date-block bootstrap)")
    print(f"  {fmt_ci(bootstrap_delta(b, 'p_scaled', 'p_clim'))}")

    tabs, out = reliability(b)
    print(f"\n== L28 reliability (bracket probabilities; figure saved to {out.relative_to(CLEAN.parents[1])})")
    rel = pd.concat(tabs, axis=1)
    print(rel.round(3).to_string())

    t = metrics_table(b)
    best = t.loc[["P_fixed", "P_scaled"], "ladder_logloss"].idxmin()
    print(f"\n== Selection rule (Phase 3): lower development ladder log loss at L28 among the Aim 1 models -> "
          f"the weather model = {best} ({t.loc[best, 'ladder_logloss']:.4f} vs "
          f"{t.loc[['P_fixed', 'P_scaled'], 'ladder_logloss'].max():.4f})")


def lag60():
    main_b = load()
    lag_b = load("_lag60")
    main_b, lag_b = main_b[main_b["decision_time"] == "L28"], lag_b[lag_b["decision_time"] == "L28"]
    assert len(main_b) == len(lag_b), "different bracket sets"
    t = pd.concat({"main (NBS 1:45, MAV 5:45)": metrics_table(main_b),
                   "lag+60 (NBS 2:45, MAV 6:45)": metrics_table(lag_b)}, axis=1)
    print("== 4g lag sensitivity: L28 metrics, development test months, main vs lag+60")
    print(t.to_string(float_format=lambda x: f"{x:.4f}"))
    print(f"\n  delta P_scaled − P_fixed (date-block bootstrap):")
    print(f"    main:   {fmt_ci(bootstrap_delta(main_b))}")
    print(f"    lag+60: {fmt_ci(bootstrap_delta(lag_b))}")
    cd_m, cd_l = main_b.drop_duplicates(KEY).set_index(KEY), lag_b.drop_duplicates(KEY).set_index(KEY)
    changed = (cd_m["mav"] != cd_l["mav"]) | (cd_m["nbs"] != cd_l["nbs"])
    print(f"  city-days whose NBS or MAV value differs under lag+60: {int(changed.sum())} / {len(cd_m)} "
          f"(NBS {int((cd_m['nbs'] != cd_l['nbs']).sum())}, MAV {int((cd_m['mav'] != cd_l['mav']).sum())})")
    print(f"  selection under lag+60: "
          f"{metrics_table(lag_b).loc[['P_fixed', 'P_scaled'], 'ladder_logloss'].idxmin()}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--primary", action="store_true", help="4e: L28 table + primary bootstrap")
    ap.add_argument("--secondary", action="store_true", help="4f: L36/L16, by city/year, reliability, selection")
    ap.add_argument("--lag60", action="store_true", help="4g: L28 table on lag+60 predictions next to the main one")
    a = ap.parse_args()
    if a.lag60:
        return lag60()
    p = load()
    if a.primary:
        primary(p)
    if a.secondary:
        secondary(p)


if __name__ == "__main__":
    main()
