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


def plot_reliability(rel, dt, n, out=None, title=None):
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
    if title:
        ax.set_title(title)
    out = out or CLEAN.parents[1] / "figures" / f"aim2_reliability_{dt}.png"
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


def _ci(r, digits=4):
    return f"{r['delta']:+.{digits}f} [{r['ci_lo']:+.{digits}f}, {r['ci_hi']:+.{digits}f}]"


def brier_row(b, pm="p_model", pk="price"):
    tm, tk = c.brier_terms(b[pm], b["y"]), c.brier_terms(b[pk], b["y"])
    r = c.bootstrap_mean(b["target_date"], tm - tk)
    return {"n": len(b), "n_dates": r["n_dates"], "brier_model": tm.mean(), "brier_market": tk.mean(),
            "delta_B [95% CI]": _ci(r)}


def ll_row(b):
    if len(b) == 0:
        return {"n_events": 0}
    lm, lk = c.ladder_logloss_terms(b, "p_model_norm"), c.ladder_logloss_terms(b, "norm_price")
    e = lm.merge(lk, on=["event_ticker", "target_date"], suffixes=("_m", "_k"))
    r = c.bootstrap_mean(e["target_date"], e["loss_m"] - e["loss_k"])
    return {"n_events": len(e), "LL_model": e["loss_m"].mean(), "LL_market": e["loss_k"].mean(),
            "delta_LL [95% CI]": _ci(r, 3)}


def fit_encompassing(X, y, w=None, start=None):
    """Logistic MLE: y ~ a + b_m·logit(price) + b_w·logit(p_model). X columns: 1, logit(price), logit(p_model)."""
    from scipy.optimize import minimize
    w = np.ones(len(y)) if w is None else w

    def nll(beta):
        z = X @ beta
        ll = w * (y * z - np.logaddexp(0, z))
        grad = X.T @ (w * (y - 1 / (1 + np.exp(-z))))
        return -ll.sum(), -grad

    res = minimize(nll, np.zeros(3) if start is None else start, jac=True, method="BFGS")
    return res.x, res.success


def encompassing(b, label):
    lg = lambda p: np.log(p / (1 - p))
    X = np.column_stack([np.ones(len(b)), lg(np.clip(b["price"].to_numpy(float), *c.CLIP)),
                         lg(np.clip(b["p_model"].to_numpy(float), *c.CLIP))])
    y = b["y"].to_numpy(float)
    est, ok = fit_encompassing(X, y)
    dates, inv = np.unique(b["target_date"].to_numpy(), return_inverse=True)
    idx = c.draw_dates(len(dates))  # B = 2000, seed 5424 (item 7 draws)
    boot, n_fail = np.empty((len(idx), 3)), 0
    for k in range(len(idx)):
        mult = np.bincount(idx[k], minlength=len(dates))  # how often each date was drawn
        bk, okk = fit_encompassing(X, y, w=mult[inv].astype(float), start=est)  # refit on the resampled dates
        boot[k], n_fail = bk, n_fail + (not okk)
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    row = {"set": label, "n": len(b), "n_dates": len(dates)}
    for j, name in enumerate(["a", "b_m (market)", "b_w (model)"]):
        row[name] = f"{est[j]:+.3f} [{lo[j]:+.3f}, {hi[j]:+.3f}]"
    row["fit_ok"] = f"{ok}; boot fails {n_fail}"
    return row


def descriptive(t):
    print("== Aim 2 DESCRIPTIVE (items 11–14, 17, 18; not in the BH family), development 2024-05..2025-10")
    print("   delta = model − market (negative = model more accurate); CIs = date-block bootstrap, B = 2000, seed 5424")
    fmt = lambda x: f"{x:.4f}"

    print("\n-- item 11: lead time, Δ_B at L36 -> L28 -> L16 (no trend test)")
    rows = []
    for which in ["(a) own brackets", "(b) common brackets"]:
        for dt in DTS:
            b = t[(t["decision_time"] == dt) & t["scored"]]
            if which.startswith("(b)"):
                b = b[b["common"]]
            rows.append({"set": which, "decision_time": dt, **brier_row(b)})
    print(pd.DataFrame(rows).to_string(index=False, float_format=fmt))

    print("\n-- item 12: by city and by year (2024 = May–Dec, 2025 = Jan–Oct); Δ_B on scored brackets, Δ_LL on full ladders")
    rows = []
    for dt in DTS:
        b = t[t["decision_time"] == dt]
        for col in ["city", "year"]:
            for g, x in b.groupby(col):
                rows.append({"decision_time": dt, "group": f"{col}={g}", **brier_row(x[x["scored"]]),
                             **ll_row(x[x["full_ladder_aim2"]])})
    print(pd.DataFrame(rows).to_string(index=False, float_format=fmt))

    print("\n-- item 13: disagreement bins, d = p_model − price (scored brackets)")
    for dt in DTS:
        b = t[(t["decision_time"] == dt) & t["scored"]].copy()
        b["dbin"] = pd.Categorical(c.disagreement_bin(b["p_model"] - b["price"]), categories=c.DIS_LABELS)
        g = b.groupby("dbin", observed=False)
        tab = pd.DataFrame({"n": g.size(), "mean_model": g["p_model"].mean(), "mean_price": g["price"].mean(),
                            "obs_freq": g["y"].mean(),
                            "brier_model": g.apply(lambda x: c.brier(x["p_model"], x["y"]) if len(x) else np.nan,
                                                   include_groups=False),
                            "brier_market": g.apply(lambda x: c.brier(x["price"], x["y"]) if len(x) else np.nan,
                                                    include_groups=False)})
        print(f"  {dt}:\n{tab.to_string(float_format=fmt)}")

    print("\n-- item 14: lag sensitivity, Δ_B from aim1_predictions_lag60 (same bracket rule)")
    t60 = load("_lag60")
    rows = []
    for dt in DTS:
        rows.append({"decision_time": dt, "lags": "main", **brier_row(t[(t["decision_time"] == dt) & t["scored"]])})
        rows.append({"decision_time": dt, "lags": "+60 min", **brier_row(t60[(t60["decision_time"] == dt) & t60["scored"]])})
    print(pd.DataFrame(rows).to_string(index=False, float_format=fmt))

    print("\n-- item 17: overround check on full-ladder brackets (item 6): Δ_B (a) raw price vs stored model p, "
          "(b) norm_price vs p_model_norm")
    rows = []
    for dt in DTS:
        b = t[(t["decision_time"] == dt) & t["full_ladder_aim2"]]
        da = c.brier_terms(b["p_model"], b["y"]) - c.brier_terms(b["price"], b["y"])
        db = c.brier_terms(b["p_model_norm"], b["y"]) - c.brier_terms(b["norm_price"], b["y"])
        ra, rb, rd = (c.bootstrap_mean(b["target_date"], v) for v in (da, db, da - db))
        rows.append({"decision_time": dt, "n": len(b), "n_dates": ra["n_dates"],
                     "mean_ladder_sum_price": b.groupby("event_ticker")["price"].sum().mean(),
                     "(a) raw dB [CI]": _ci(ra), "(b) normalized dB [CI]": _ci(rb), "(a)−(b) [CI]": _ci(rd)})
    print(pd.DataFrame(rows).to_string(index=False, float_format=fmt))

    print("\n-- item 18: encompassing, logistic y ~ a + b_m·logit(price) + b_w·logit(p_model) "
          "(clip [0.005, 0.995]; bootstrap refits)")
    rows = []
    for dt in DTS:
        b = t[(t["decision_time"] == dt) & t["scored"]]
        rows.append({"decision_time": dt, **encompassing(b, "scored (item 4)")})
        rows.append({"decision_time": dt, **encompassing(b[b["common"]], "common (item 11b)")})
    print(pd.DataFrame(rows).to_string(index=False))

    print("\n-- POST-HOC, added after 5e (not pre-registered): cheap price bin [0, 0.10) split by valid_type")
    print("   NO buyer pays 1 − bid and wins when y = 0: expected NO profit before fees = bid − y, so obs − bid < 0 "
          "means NO at the bid was underpriced")
    rows = []
    for dt in DTS:
        b = t[(t["decision_time"] == dt) & t["scored"] & (t["price_bin"] == c.PRICE_LABELS[0])]
        for vt, x in b.groupby("valid_type"):
            gap = c.bootstrap_mean(x["target_date"], x["y"] - x["price"])
            r = {"decision_time": dt, "valid_type": vt, "n": len(x), "n_dates": gap["n_dates"],
                 "mean_price": x["price"].mean(), "mean_bid": x["bid"].mean() if vt == "two_sided" else np.nan,
                 "mean_ask": x["ask"].mean(), "obs_freq": x["y"].mean(), "FL gap obs−price [CI]": _ci(gap)}
            if vt == "two_sided":
                r["obs−bid [CI]"] = _ci(c.bootstrap_mean(x["target_date"], x["y"] - x["bid"]))
            rows.append(r)
    print(pd.DataFrame(rows).to_string(index=False, float_format=fmt))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tests", action="store_true", help="5d: the 6 pre-registered tests")
    ap.add_argument("--calibration", action="store_true", help="5e: price bins + reliability (items 9–10)")
    ap.add_argument("--descriptive", action="store_true",
                    help="5f: lead time, city/year, disagreement, lag60, overround, encompassing, post-hoc cheap-bin split")
    a = ap.parse_args()
    t = load()
    if a.descriptive:
        descriptive(t)
    if a.tests:
        tests(t)
    if a.calibration:
        calibration(t)


if __name__ == "__main__":
    main()
