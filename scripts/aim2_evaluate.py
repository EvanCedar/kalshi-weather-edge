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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tests", action="store_true", help="5d: the 6 pre-registered tests")
    a = ap.parse_args()
    t = load()
    if a.tests:
        tests(t)


if __name__ == "__main__":
    main()
