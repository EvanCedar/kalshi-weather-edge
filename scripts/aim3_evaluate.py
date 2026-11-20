"""Phase 6 (Aim 3) evaluation on development releases (target dates 2025-01..2025-10). Rules: CLAUDE.md "Phase 6
pre-registration" items 6–8, 11, 13. Reads data/clean/aim3_events.parquet (aim3_build.py).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim3_evaluate.py --event-study

6f (--event-study): BH family of 5 (T1 A_15, T2 A_60, T3 A_120 pooled over 01Z/07Z/19Z; T4 A_60(01Z) − A_60(19Z);
T5 A_60(07Z) − A_60(19Z)), date-block bootstrap over release UTC dates (B = 2000, seed 5424). Descriptive tables and
figures/aim3_event_study.png. 13Z (release at market open) is excluded from tests and shown separately (EDT rows only).
"""
import argparse
import warnings

import numpy as np
import pandas as pd

import aim2_core as c2
import aim3_core as a
from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
warnings.filterwarnings("ignore", category=RuntimeWarning, message=".*invalid value.*divide")  # empty 13Z placebo
T_END = pd.Timestamp("2025-10-31")
TEST_CYCLES = ["01Z", "07Z", "19Z"]
K = list(a.HORIZONS)

pd.set_option("display.width", 240)


def load():
    e = pd.read_parquet(CLEAN / "aim3_events.parquet")
    assert e["target_date"].max() <= T_END
    e = e[e["entered"] & e["news"]].copy()  # items 5–6
    e["absdp"] = e["dp"].abs()
    for k in K:
        e[f"r{k}"] = a.signed_responses(e["mid_pre5"], e[f"mid_k{k}"], e["d"])
    e["r_pre"] = e["d"] * (e["mid_pre5"] - e["mid_pre60"])
    e["edt_open_ok"] = e["R"] > e["open_time"]  # 13Z rows with R after the market open (EDT)
    return e


def A(e, k, col=None):
    col = col or f"r{k}"
    return a.ratio_bootstrap(e["release_date"], e[col], e["absdp"].where(e[col].notna()))


def fmt(r, nd=3):
    return f"{r['est']:+.{nd}f} [{r['ci_lo']:+.{nd}f}, {r['ci_hi']:+.{nd}f}]"


def n_used(e, col):
    x = e[e[col].notna()]
    return len(x), x["release_date"].nunique()


def tests(e):
    t = e[e["cycle"].isin(TEST_CYCLES)]
    rows = []
    for name, k in [("T1 A_15", 15), ("T2 A_60", 60), ("T3 A_120", 120)]:
        r = A(t, k)
        n, nd = n_used(t, f"r{k}")
        rows.append({"test": name + " (01Z+07Z+19Z)", "n": n, "n_dates": nd, **r})
    for name, ca in [("T4 A_60(01Z) − A_60(19Z)", "01Z"), ("T5 A_60(07Z) − A_60(19Z)", "07Z")]:
        x = t[t["cycle"].isin([ca, "19Z"])]
        r = a.ratio_diff_bootstrap(x["release_date"], x["r60"], x["absdp"].where(x["r60"].notna()), x["cycle"] == ca)
        n, nd = n_used(x, "r60")
        rows.append({"test": name, "n": n, "n_dates": nd, **r})
    r = pd.DataFrame(rows).drop(columns=["boot"])
    r["q"] = c2.bh_qvalues(r["p"])
    r["q<0.10"] = np.where(r["q"] < 0.10, "yes", "no")
    print("== Aim 3 tests (BH family of 5; exploratory, development 2025-01..10; 13Z excluded)")
    print("   A_k = Σ r_k / Σ |Δp| over news brackets with mids at R−5 and R+k; positive = price moves toward the news")
    print(r.to_string(index=False, formatters={"est": "{:+.4f}".format, "ci_lo": "{:+.4f}".format,
                                               "ci_hi": "{:+.4f}".format, "share_lt0": "{:.3f}".format,
                                               "p": "{:.4f}".format, "q": "{:.4f}".format}))
    print("   T5 is confounded with lead: 07Z events are all same-day, 19Z events all next-day.")
    return r


def curve(e, label):
    rows = []
    rp = A(e[e["r_pre"].notna()], None, "r_pre")
    rows.append({"group": label, "k": "pre [R−60,R−5]", "n": int(e["r_pre"].notna().sum()), "A": fmt(rp),
                 "mean_r": e["r_pre"].mean()})
    for k in K:
        rows.append({"group": label, "k": k, "n": int(e[f"r{k}"].notna().sum()), "A": fmt(A(e, k)),
                     "mean_r": e[f"r{k}"].mean()})
    return rows


def descriptive(e):
    t = e[e["cycle"].isin(TEST_CYCLES)]
    z13 = e[(e["cycle"] == "13Z") & e["edt_open_ok"]]
    print("\n== DESCRIPTIVE event-study curve: A_k [95% CI] and mean r_k by horizon (placebo row = pre-release drift)")
    rows = curve(t, "pooled 01Z+07Z+19Z")
    for cyc in TEST_CYCLES:
        rows += curve(t[t["cycle"] == cyc], cyc)
    rows += curve(z13, "13Z (release at market open; EDT rows)")
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda x: f"{x:+.4f}"))

    hz = [f"r{k}" for k in K] + ["r_pre"]
    fixed = t[t[hz].notna().all(axis=1)]
    print(f"\n== DESCRIPTIVE fixed set (mids at R−60, R−5 and every R+k; item 11b), pooled 01Z+07Z+19Z, "
          f"n = {len(fixed):,}")
    print(pd.DataFrame(curve(fixed, "fixed set")).to_string(index=False, float_format=lambda x: f"{x:+.4f}"))

    print("\n== DESCRIPTIVE original grouping (pre-amendment T4): A_60(01Z+07Z) − A_60(19Z)")
    r = a.ratio_diff_bootstrap(t["release_date"], t["r60"], t["absdp"].where(t["r60"].notna()), t["cycle"] != "19Z")
    print(f"  {fmt(r, 4)}")

    print("\n== DESCRIPTIVE A_60 and placebo by group (pooled 01Z+07Z+19Z unless stated)")
    rows = []
    groups = [("|Δp| bin", "dp_bin"), ("city", "city"), ("agreement", "agree")]
    for gname, col in groups:
        for g, x in t.groupby(col, observed=True):
            rows.append(group_row(f"{gname}={g}", x))
    for cyc in TEST_CYCLES:
        rows.append(group_row(f"cycle={cyc}", t[t["cycle"] == cyc]))
    rows.append(group_row("13Z (market open, EDT rows)", z13))
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("  half_spread = mean (ask − bid)/2 at R − 5; fee = mean ceil_to_cent(0.07·mid·(1 − mid)) at mid(R − 5);"
          " cost = half_spread + fee; quote_chg60 = share with any quote change in (R, R + 60]")
    return t, z13


def group_row(name, x):
    fee = np.ceil(np.round(0.07 * x["mid_pre5"] * (1 - x["mid_pre5"]) * 100, 9)) / 100
    hs = (x["ask_pre5"] - x["bid_pre5"]) / 2
    r60, rp = A(x, 60), A(x[x["r_pre"].notna()], None, "r_pre")
    return {"group": name, "n60": int(x["r60"].notna().sum()), "dates": x["release_date"].nunique(),
            "A_60 [CI]": fmt(r60), "placebo A_pre [CI]": fmt(rp), "mean|dp|": x["absdp"].mean(),
            "mean r60": x["r60"].mean(), "mean|r60|": x["r60"].abs().mean(), "half_spread": hs.mean(),
            "fee": fee.mean(), "cost": (hs + fee).mean(), "quote_chg60": x["quote_change_60"].mean()}


def figure(t, z13):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    xs = [-60, -5] + K
    fig, ax = plt.subplots(figsize=(7.5, 4.8), dpi=120)
    ax.axhline(0, color="0.6", lw=1)
    ax.axvline(0, color="0.6", lw=1, ls=":")
    styles = {"pooled": ("black", "-", 2.0), "01Z": ("#1f77b4", "-", 1.2), "07Z": ("#2ca02c", "-", 1.2),
              "19Z": ("#d62728", "-", 1.2), "13Z": ("#7f7f7f", "--", 1.2)}
    for name, x in [("pooled", t), ("01Z", t[t["cycle"] == "01Z"]), ("07Z", t[t["cycle"] == "07Z"]),
                    ("19Z", t[t["cycle"] == "19Z"]), ("13Z", z13)]:
        pre = A(x[x["r_pre"].notna()], None, "r_pre")["est"]
        ys = [-pre, 0.0] + [A(x, k)["est"] for k in K]  # placebo drawn as the level at R−60 relative to R−5
        col, ls, lw = styles[name]
        lab = {"pooled": "pooled 01Z+07Z+19Z", "13Z": "13Z (release at market open; excluded from tests)"}.get(name, name)
        ax.plot(xs, ys, color=col, ls=ls, lw=lw, marker="o", ms=3, label=lab)
    ax.set_xlabel("minutes from release R (mid(R−5) = 0; point at −60 = placebo pre-release drift, sign flipped)")
    ax.set_ylabel("A_k = Σ d·Δmid / Σ |Δp|")
    ax.set_title("Aim 3 event study: absorption of NBS news, development 2025-01..10")
    ax.set_xticks(xs)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    out = CLEAN.parents[1] / "figures" / "aim3_event_study.png"
    fig.savefig(out)
    plt.close(fig)
    return out


FEATURES = ["dp", "abs_d_txn", "spread_pre5", "mid_pre5", "hours_to_close", "overnight", "log1p_activity",
            "abs_nbs_mav"]
LAMS = [0, 0.01, 0.1, 1, 10]


def predict():
    """Item 9 (+ item 13a/c): direction of mid(R+60) − mid(R−5); 13Z and unlabeled rows excluded."""
    e = pd.read_parquet(CLEAN / "aim3_events.parquet")
    assert e["target_date"].max() <= T_END
    e = e[e["entered"]].copy()
    print("== item 9: bracket-events entered (all |Δp|), excluding 13Z; label = sign of mid(R+60) − mid(R−5) at ±0.01")
    nolab = e[e["label"].isna()]
    print("  dropped, no mid at R+60 (no label), by cycle x split:")
    print(pd.crosstab(nolab["cycle"], nolab["split9"], margins=True).to_string())
    print(f"  13Z rows excluded: {int((e['cycle'] == '13Z').sum()):,}")
    e = e[(e["cycle"] != "13Z") & e["label"].notna()].copy()
    e["abs_d_txn"] = e["d_txn"].abs()
    e["log1p_activity"] = np.log1p(e["activity"])
    e["overnight"] = e["overnight"].astype(float)
    e["y"] = e["label"].map({c: i for i, c in enumerate(a.CLASSES)}).astype(int)
    e["month"] = e["target_date"].dt.month
    tr, te = e[e["split9"] == "train"], e[e["split9"] == "test"]
    sh = pd.DataFrame({"train (Jan–Jun)": tr["label"].value_counts(normalize=True),
                       "test (Jul–Oct)": te["label"].value_counts(normalize=True)}).reindex(list(a.CLASSES))
    print(f"\n  rows: train {len(tr):,} ({tr['release_date'].nunique()} release dates), test {len(te):,} "
          f"({te['release_date'].nunique()} release dates)")
    print("  class shares:\n" + sh.round(3).to_string())
    print("  mean features, train vs test:")
    print(pd.DataFrame({"train": tr[FEATURES].mean(), "test": te[FEATURES].mean()}).round(3).T.to_string())

    Xtr, ytr, Xte, yte = tr[FEATURES].to_numpy(float), tr["y"].to_numpy(), te[FEATURES].to_numpy(float), te["y"].to_numpy()
    cv = a.lomo_cv(Xtr, ytr, tr["month"].to_numpy(), LAMS)
    lam = float(cv.loc[cv["cv_logloss"].idxmin(), "lambda"])
    print("\n== leave-one-month-out CV on training months (log loss)")
    print(cv.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"  chosen λ = {lam}")
    mu, sd = a.standardize_fit(Xtr)
    W, ok = a.fit_mlr((Xtr - mu) / sd, ytr, lam)
    P_lr = a.predict_mlr(W, (Xte - mu) / sd)
    base = np.bincount(ytr, minlength=3) / len(ytr)
    P_b = np.tile(base, (len(yte), 1))
    flat = a.CLASSES.index("flat")
    res = pd.DataFrame([
        {"model": "persistence (always flat)", "log_loss": np.nan, "accuracy": float((yte == flat).mean()),
         "macro_AUC": np.nan},
        {"model": "base rate (train freq)", "log_loss": a.log_loss(P_b, yte), "accuracy": float((P_b.argmax(1) == yte).mean()),
         "macro_AUC": a.macro_auc(P_b, yte)},
        {"model": f"multinomial LR (λ={lam})", "log_loss": a.log_loss(P_lr, yte),
         "accuracy": float((P_lr.argmax(1) == yte).mean()), "macro_AUC": a.macro_auc(P_lr, yte)}])
    print(f"\n== test months 2025-07..10 (n = {len(yte):,}); fit converged: {ok}")
    print(res.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    ll_lr = -np.log(np.clip(P_lr[np.arange(len(yte)), yte], 1e-15, None))
    ll_b = -np.log(P_b[np.arange(len(yte)), yte])
    r = c2.bootstrap_mean(te["release_date"], ll_lr - ll_b)
    print(f"  Δ log loss (LR − base rate) = {r['delta']:+.4f} [{r['ci_lo']:+.4f}, {r['ci_hi']:+.4f}] "
          f"(date blocks, {r['n_dates']} dates; negative = LR better; descriptive)")
    pred = pd.Series(P_lr.argmax(1)).map(dict(enumerate(a.CLASSES)))
    print("  LR predicted class counts on test:", pred.value_counts().to_dict())

    coef = pd.DataFrame(W[1:, :2], index=FEATURES, columns=["down vs up", "flat vs up"])
    coef.loc["intercept"] = W[0, :2]
    coef["|down|+|flat|"] = coef[["down vs up", "flat vs up"]].abs().sum(1)
    print("\n== LR coefficients (standardized features; reference class = up)")
    print(coef.sort_values("|down|+|flat|", ascending=False).round(3).to_string())
    print("  implied log-odds up vs down per +1 SD = −(down vs up):",
          {f: round(-coef.loc[f, "down vs up"], 3) for f in FEATURES})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--event-study", action="store_true")
    ap.add_argument("--predict", action="store_true", help="6g: item 9 prediction")
    args = ap.parse_args()
    if args.predict:
        return predict()
    e = load()
    if args.event_study:
        print(f"  news bracket-events entered: {len(e):,} (tests use 01Z/07Z/19Z: "
              f"{int(e['cycle'].isin(TEST_CYCLES).sum()):,}; 13Z EDT rows: "
              f"{int(((e['cycle'] == '13Z') & e['edt_open_ok']).sum()):,})\n")
        tests(e)
        t, z13 = descriptive(e)
        print(f"\n  figure: {figure(t, z13).relative_to(CLEAN.parents[1])}")


if __name__ == "__main__":
    main()
