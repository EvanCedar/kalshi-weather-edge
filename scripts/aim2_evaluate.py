"""Phase 5 (Aim 2) evaluation on development dates 2024-05-01..2025-10-31. Rules: CLAUDE.md "Phase 5
pre-registration". Reads data/clean/aim2_table.parquet (from aim2_build.py).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim2_evaluate.py --tests

5d (--tests): the 6 pre-registered tests (items 5–8): Δ_B (per-bracket Brier, model p as stored vs raw market price,
scored brackets) and Δ_LL (ladder log loss on item-6 full ladders, normalized model p vs norm_price, both clipped) at
L36/L28/L16; paired date-block bootstrap (B = 2000, seed 5424 reset per test); one BH family of 6; q < 0.10.
Writes data/clean/aim2_tests.csv.
"""
import argparse

import numpy as np
import pandas as pd

import aim2_core as c
from common import CLEAN

HOLDOUT = pd.Timestamp("2025-11-01")
DTS = ["L36", "L28", "L16"]

pd.set_option("display.width", 240)


def load(suffix=""):
    t = pd.read_parquet(CLEAN / f"aim2_table{suffix}.parquet", filters=[("target_date", "<", HOLDOUT)])
    assert t["target_date"].max() < HOLDOUT and t["target_date"].min() >= pd.Timestamp("2024-05-01")
    return t


def brier_test(t, dt):
    b = t[(t["decision_time"] == dt) & t["scored"]]
    tm, tk = c.brier_terms(b["p_model"], b["y"]), c.brier_terms(b["price"], b["y"])
    r = c.bootstrap_mean(b["target_date"], tm - tk)
    return {"decision_time": dt, "metric": "Brier (primary)", "n_units": len(b), "n_dates": r["n_dates"],
            "model": tm.mean(), "market": tk.mean(), **{k: r[k] for k in ["delta", "ci_lo", "ci_hi", "share_lt0", "p"]}}


def ll_test(t, dt):
    b = t[(t["decision_time"] == dt) & t["full_ladder_aim2"]]
    lm = c.ladder_logloss_terms(b, "p_model_norm")
    lk = c.ladder_logloss_terms(b, "norm_price")
    e = lm.merge(lk, on=["event_ticker", "target_date"], suffixes=("_m", "_k"), validate="one_to_one")
    r = c.bootstrap_mean(e["target_date"], e["loss_m"] - e["loss_k"])
    return {"decision_time": dt, "metric": "ladder LL (secondary)", "n_units": len(e), "n_dates": r["n_dates"],
            "model": e["loss_m"].mean(), "market": e["loss_k"].mean(),
            **{k: r[k] for k in ["delta", "ci_lo", "ci_hi", "share_lt0", "p"]}}


def tests(t):
    rows = [brier_test(t, dt) for dt in DTS] + [ll_test(t, dt) for dt in DTS]
    r = pd.DataFrame(rows)
    r["bh_q"] = c.bh_qvalues(r["p"])
    r["q_lt_0.10"] = np.where(r["bh_q"] < 0.10, "yes", "no")
    r["direction"] = np.where(r["delta"] < 0, "model better", "market better")
    r.to_csv(CLEAN / "aim2_tests.csv", index=False)
    show = r.rename(columns={"n_units": "n (brackets|events)"})
    print("== Aim 2: 6 pre-registered tests, development 2024-05..2025-10 (exploratory; confirmatory = Phase 8 holdout)")
    print("   delta = model − market (negative = model more accurate); date-block bootstrap B = 2000, seed 5424")
    print(show.to_string(index=False, formatters={
        "model": "{:.4f}".format, "market": "{:.4f}".format, "delta": "{:+.4f}".format, "ci_lo": "{:+.4f}".format,
        "ci_hi": "{:+.4f}".format, "share_lt0": "{:.3f}".format, "p": "{:.4f}".format, "bh_q": "{:.4f}".format}))
    print(f"\n  saved {(CLEAN / 'aim2_tests.csv').relative_to(CLEAN.parents[1])}")
    print("  relative difference (delta / market score):",
          {f"{a} {m.split()[0]}": f"{d / k:+.1%}" for a, m, d, k in zip(r["decision_time"], r["metric"], r["delta"],
                                                                        r["market"])})


def price_bin_table(b):
    """Item 9 (descriptive): per market-price bin on scored brackets."""
    rows = []
    for lab in c.PRICE_LABELS:
        x = b[b["price_bin"] == lab]
        if len(x) == 0:
            rows.append({"price_bin": lab, "n": 0})
            continue
        bm, bk = c.brier_terms(x["p_model"], x["y"]), c.brier_terms(x["price"], x["y"])
        gap = c.bootstrap_mean(x["target_date"], x["y"] - x["price"])
        dlt = c.bootstrap_mean(x["target_date"], bm - bk)
        rows.append({"price_bin": lab, "n": len(x), "n_dates": x["target_date"].nunique(),
                     "mean_price": x["price"].mean(), "mean_model": x["p_model"].mean(), "obs_freq": x["y"].mean(),
                     "FL_gap": gap["delta"], "gap_ci": f"[{gap['ci_lo']:+.4f}, {gap['ci_hi']:+.4f}]",
                     "brier_model": bm.mean(), "brier_market": bk.mean(), "delta_B": dlt["delta"],
                     "dB_ci": f"[{dlt['ci_lo']:+.4f}, {dlt['ci_hi']:+.4f}]", "flag": "n<30" if len(x) < 30 else ""})
    return pd.DataFrame(rows)


def reliability_table(b):
    """Item 10: each forecaster binned by its OWN probability (Aim 1 bins)."""
    out = {}
    for name, col in [("model", "p_model"), ("market", "price")]:
        bins = pd.Categorical(c.reliability_bin(b[col]),
                              categories=[f"{c.REL_EDGES[k]:.2f}-{c.REL_EDGES[k + 1]:.2f}"
                                          for k in range(len(c.REL_EDGES) - 1)])
        g = b.groupby(bins, observed=False).agg(mean_pred=(col, "mean"), obs=("y", "mean"), n=("y", "size"))
        g["flag"] = np.where(g["n"] < 30, "n<30", "")
        out[name] = g
    return pd.concat(out, axis=1)


def plot_reliability(rel, dt, n):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.5, 5.5), dpi=120)
    ax.plot([0, 1], [0, 1], color="0.6", lw=1, ls="--", label="perfect")
    for name, color in [("model", "#1f77b4"), ("market", "#d62728")]:
        r = rel[name].dropna(subset=["mean_pred"])
        ax.plot(r["mean_pred"], r["obs"], color=color, lw=1.3, label=f"{name} ({'P_scaled' if name == 'model' else 'price'})")
        big, small = r[r["n"] >= 30], r[r["n"] < 30]
        ax.scatter(big["mean_pred"], big["obs"], color=color, s=22, zorder=3)
        ax.scatter(small["mean_pred"], small["obs"], facecolors="white", edgecolors=color, s=22, zorder=3)
    ax.scatter([], [], facecolors="white", edgecolors="0.3", s=22, label="bin with < 30 brackets")
    ax.set_xlabel("mean predicted probability (own bin)")
    ax.set_ylabel("observed frequency (Kalshi result)")
    ax.set_title(f"Aim 2 reliability, {dt}, development 2024-05..2025-10\n{n:,} scored brackets (same set for both)")
    ax.legend(frameon=False, loc="upper left")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    fig.tight_layout()
    out = CLEAN.parents[1] / "figures" / f"aim2_reliability_{dt}.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def calibration(t):
    print("== Aim 2 calibration (DESCRIPTIVE, items 9–10), development 2024-05..2025-10, scored brackets")
    print("   FL_gap = observed frequency − mean price (negative = bracket wins less often than its price);")
    print("   delta_B = Brier model − Brier market; CIs = date-block bootstrap, B = 2000, seed 5424")
    for dt in DTS:
        b = t[(t["decision_time"] == dt) & t["scored"]]
        print(f"\n-- {dt}: price bins (item 9)")
        print(price_bin_table(b).to_string(index=False, float_format=lambda x: f"{x:.4f}"))
        rel = reliability_table(b)
        out = plot_reliability(rel, dt, len(b))
        print(f"-- {dt}: reliability, each binned by its own probability (item 10); figure {out.relative_to(CLEAN.parents[1])}")
        print(rel.to_string(float_format=lambda x: f"{x:.3f}"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tests", action="store_true", help="5d: the 6 pre-registered tests")
    ap.add_argument("--calibration", action="store_true", help="5e: price bins + reliability (items 9–10)")
    a = ap.parse_args()
    t = load()
    if a.tests:
        tests(t)
    if a.calibration:
        calibration(t)


if __name__ == "__main__":
    main()
