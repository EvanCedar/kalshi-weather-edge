"""Phase 4 (Aim 1) walk-forward on DEVELOPMENT dates only. Rules: CLAUDE.md "Phase 4 pre-registration".

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim1_walkforward.py --folds
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim1_walkforward.py --fit [--lag60]

4c (--folds): build and print the folds only; no fitting, no metrics.
4d (--fit): fit every fold x decision time, predict the test month; writes data/clean/aim1_predictions.parquet and
aim1_params.parquet (with --lag60: features_lag60.parquet -> *_lag60.parquet). Prints coefficients, no metrics.
Fold = test month 2024-05 .. 2025-10. Training = labeled development city-days with target_date in
[first day of test month − 365 days, first day of test month). Test = labeled city-days in the test month that
have a Kalshi event (a ladder to score). Holdout dates (>= 2025-11-01) are dropped on load and never used.
"""
import argparse
import warnings

import numpy as np
import pandas as pd

import aim1_models as m
from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
DEV_END = pd.Timestamp("2025-10-31")
HOLD_START, HOLD_END = pd.Timestamp("2025-11-01"), pd.Timestamp("2026-11-11")
TEST_MONTHS = pd.period_range("2024-05", "2025-10", freq="M")
DTS = ["L36", "L28", "L16"]
WINDOW = pd.Timedelta(days=365)
# Phase 8a item 18/21: the period is a parameter; holdout mode uses the same functions with these settings.
PERIODS = {
    "dev": {"test_months": TEST_MONTHS, "max_date": DEV_END, "suffix": ""},
    "holdout": {"test_months": pd.period_range("2025-11", "2026-11", freq="M"), "max_date": HOLD_END,
                "suffix": "_holdout"},
}

pd.set_option("display.width", 220)


def require(path):
    """Explicit input path; a missing input raises (no fallback to another file)."""
    from pathlib import Path
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"required input missing: {path}")
    return path


def load_features(fname="features.parquet", max_date=DEV_END, path=None):
    """Labeled city-days with target_date <= max_date (dev: <= 2025-10-31, asserted)."""
    p = require(path or CLEAN / fname)
    f = pd.read_parquet(p, filters=[("target_date", "<=", max_date)])  # later rows are never loaded
    if max_date <= DEV_END:
        assert f["target_date"].max() <= DEV_END, "holdout row loaded in development mode"
    f = f[f["label"].notna()]  # unlabeled city-days excluded everywhere
    return f.reset_index(drop=True)


def make_folds(f, test_months=None):
    """Yield (test_month, train_df, test_df) for each test month; frames hold all decision times."""
    for tm in (TEST_MONTHS if test_months is None else test_months):
        start = tm.start_time
        train = f[(f["target_date"] >= start - WINDOW) & (f["target_date"] < start)]
        test = f[(f["target_date"] >= start) & (f["target_date"] <= tm.end_time.normalize()) & f["has_event"]]
        yield tm, train, test


def show_folds(f):
    rows, ok = [], True
    for tm, train, test in make_folds(f):
        start = tm.start_time
        r = {"fold": len(rows) + 1, "test_month": str(tm),
             "train_from": train["target_date"].min().date(), "train_to": train["target_date"].max().date(),
             "train_days": train["target_date"].nunique()}
        for dt in DTS:
            r[f"train_{dt}"] = int((train["decision_time"] == dt).sum())
        for dt in DTS:
            r[f"test_{dt}"] = int((test["decision_time"] == dt).sum())
        rows.append(r)
        ok &= train["target_date"].max() < start  # no training date in or after the test month
        ok &= set(train.index).isdisjoint(test.index)
        ok &= test["target_date"].between(start, tm.end_time).all()
        ok &= max(train["target_date"].max(), test["target_date"].max()) <= DEV_END
    t = pd.DataFrame(rows)
    print(t.to_string(index=False))
    print(f"\n  total test city-days per decision time: "
          f"{ {dt: int(t[f'test_{dt}'].sum()) for dt in DTS} }")
    print(f"  check: every training date < its test month start, train/test disjoint, test dates inside the month, "
          f"no date > {DEV_END.date()}: {'PASS' if ok else 'FAIL'}")
    hold = f["target_date"] >= pd.Timestamp("2025-11-01")
    print(f"  holdout rows in the loaded table: {int(hold.sum())} (max target_date {f['target_date'].max().date()})")
    same = all((t[f"train_{dt}"] == t["train_L28"]).all() and (t[f"test_{dt}"] == t["test_L28"]).all() for dt in DTS)
    print(f"  city-day counts identical across decision times: {same}")
    excl = f[(f["target_date"] >= TEST_MONTHS[0].start_time) & ~f["has_event"]]
    print(f"  labeled test-period city-days without a Kalshi event (training only, not scored): "
          f"{excl.drop_duplicates(['city', 'target_date'])[['city', 'target_date']].astype(str).values.tolist()}")


def load_ladders(max_date=DEV_END, path=None):
    """Bracket structure of the kept events (duplicate rule applied in the snapshots); lo/hi only, no outcomes."""
    s = pd.read_parquet(require(path or CLEAN / "market_snapshots.parquet"),
                        columns=["ticker", "event_ticker", "decision_time", "target_date", "lo", "hi"],
                        filters=[("target_date", "<=", max_date)])
    s = s[(s["decision_time"] == "L28") & (s["target_date"] <= max_date)]  # structure is identical across times
    return s[["ticker", "event_ticker", "lo", "hi"]].reset_index(drop=True)


def fit_predict(f, ladders, test_months=None):
    preds, params = [], []
    for k, (tm, train_all, test_all) in enumerate(make_folds(f, test_months), start=1):
        cd = train_all.drop_duplicates(["city", "target_date"])
        clim = m.fit_clim(cd[["city", "target_date", "label"]])  # labels only; same for every decision time
        for dt in DTS:
            tr = train_all[train_all["decision_time"] == dt]
            te = test_all[test_all["decision_time"] == dt]
            pm = m.fit_mu(tr)
            mu_tr = m.predict_mu(pm, tr)
            sf = m.fit_sigma_fixed(tr, mu_tr)
            ps = m.fit_sigma_scaled(tr, mu_tr)
            b = te.merge(ladders, on="event_ticker", how="inner")
            b["mu"] = m.predict_mu(pm, b)
            b["sigma_fixed"] = m.predict_sigma_fixed(sf, b)
            b["sigma_scaled"] = m.predict_sigma_scaled(ps, b)
            b["p_fixed"] = m.bracket_prob(b["mu"], b["sigma_fixed"], b["lo"], b["hi"])
            b["p_scaled"] = m.bracket_prob(b["mu"], b["sigma_scaled"], b["lo"], b["hi"])
            b["p_clim"] = np.clip(m.predict_clim(clim, b), *m.CLIP)
            b["y"] = m.winning(b["label"], b["lo"], b["hi"])
            b["fold"], b["test_month"] = k, str(tm)
            preds.append(b)
            r = {"fold": k, "test_month": str(tm), "decision_time": dt, "n_train": len(tr), "n_test": len(te),
                 "b_nbs": pm["b_nbs"], "b_mav": pm["b_mav"]}
            r |= {f"icpt_{c}": v for c, v in pm["intercept"].items()}
            r |= {f"sigma_fixed_{c}": v for c, v in sf.items()}
            r |= dict(zip(ps["names"], ps["coef"]))
            r |= {"z_mean_xnd": ps["z_mean"][0], "z_mean_absdiff": ps["z_mean"][1],
                  "z_sd_xnd": ps["z_sd"][0], "z_sd_absdiff": ps["z_sd"][1],
                  "converged": ps["converged"], "nll_train": ps["nll"]}
            params.append(r)
    cols = ["ticker", "event_ticker", "city", "target_date", "decision_time", "fold", "test_month", "lo", "hi",
            "label", "y", "p_fixed", "p_scaled", "p_clim", "mu", "sigma_fixed", "sigma_scaled",
            "nbs", "mav", "xnd"]
    pred = pd.concat(preds)[cols].sort_values(["decision_time", "city", "target_date", "lo"]).reset_index(drop=True)
    return pred, pd.DataFrame(params)


def fit_period(mode="dev", lag60=False, out_dir=None, quiet=False):
    """Same code path for every period: load features/ladders up to the period's max date, fit the walk-forward,
    write aim1_predictions{lag}{suffix}.parquet and aim1_params{lag}{suffix}.parquet to out_dir (default data/clean).
    quiet=True (holdout mode, item 18): print only row counts, date ranges and convergence flags."""
    per = PERIODS[mode]
    f = load_features("features_lag60.parquet" if lag60 else "features.parquet", per["max_date"])
    ladders = load_ladders(per["max_date"])
    pred, par = fit_predict(f, ladders, per["test_months"])
    assert pred["target_date"].max() <= per["max_date"]
    if mode == "holdout":
        assert pred["target_date"].min() >= HOLD_START
    suffix = ("_lag60" if lag60 else "") + per["suffix"]
    out = out_dir or CLEAN
    pred.to_parquet(out / f"aim1_predictions{suffix}.parquet", index=False)
    par.to_parquet(out / f"aim1_params{suffix}.parquet", index=False)
    if quiet:
        print(f"  aim1_predictions{suffix}.parquet: {len(pred):,} rows, target dates {pred['target_date'].min().date()}"
              f"..{pred['target_date'].max().date()}, {pred.groupby(['city', 'target_date']).ngroups:,} city-days; "
              f"aim1_params{suffix}.parquet: {len(par)} fits, converged {int(par['converged'].sum())}/{len(par)}")
    return pred, par


def run_fit(f, suffix):
    pred, par = fit_predict(f, load_ladders())
    pred.to_parquet(CLEAN / f"aim1_predictions{suffix}.parquet", index=False)
    par.to_parquet(CLEAN / f"aim1_params{suffix}.parquet", index=False)
    print(f"  aim1_predictions{suffix}.parquet: {len(pred):,} rows; aim1_params{suffix}.parquet: {len(par)} rows")

    # structural QA (no scores)
    key = ["decision_time", "city", "target_date"]
    cd = pred.groupby(key).agg(n_br=("y", "size"), n_win=("y", "sum"),
                               s_fixed=("p_fixed", "sum"), s_clim=("p_clim", "sum")).reset_index()
    print("\n== city-days and brackets per decision time")
    print(cd.groupby("decision_time").agg(city_days=("n_br", "size"), brackets=("n_br", "sum"),
                                          winners_not_1=("n_win", lambda x: int((x != 1).sum())))
          .loc[DTS].to_string())
    print(f"  NaN probabilities: fixed {pred['p_fixed'].isna().sum()}, scaled {pred['p_scaled'].isna().sum()}, "
          f"clim {pred['p_clim'].isna().sum()}; months: {pred['target_date'].min().date()} .. "
          f"{pred['target_date'].max().date()}")
    print(f"  sum of clipped probs per city-day (fixed): min {cd['s_fixed'].min():.3f}, max {cd['s_fixed'].max():.3f}; "
          f"(clim): min {cd['s_clim'].min():.3f}, max {cd['s_clim'].max():.3f}")
    print(f"  sigma-model fits converged: {int(par['converged'].sum())}/{len(par)}")

    p28 = par[par["decision_time"] == "L28"].set_index("test_month")
    print("\n== L28 coefficients by fold: mu (OLS)")
    print(p28[["n_train", "icpt_CHI", "icpt_MIA", "icpt_NY", "b_nbs", "b_mav"]].round(3).to_string())
    print("\n== L28 coefficients by fold: sigma (P_fixed sigma_city; P_scaled log-sigma coefs, CHI baseline)")
    print(p28[["sigma_fixed_CHI", "sigma_fixed_MIA", "sigma_fixed_NY", "c0", "c_MIA", "c_NY", "c1_xnd",
               "c2_absdiff"]].round(3).to_string())
    print("\n== slopes summary by decision time (median over folds [min, max])")
    for col in ["b_nbs", "b_mav", "c1_xnd", "c2_absdiff"]:
        g = par.groupby("decision_time")[col]
        print(f"  {col:11s}", {dt: f"{g.median()[dt]:.3f} [{g.min()[dt]:.3f}, {g.max()[dt]:.3f}]" for dt in DTS})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folds", action="store_true", help="4c: print folds only")
    ap.add_argument("--fit", action="store_true", help="4d: fit + predict, save parquet")
    ap.add_argument("--lag60", action="store_true", help="use features_lag60.parquet (4g)")
    ap.add_argument("--holdout", action="store_true",
                    help="Phase 8: test months 2025-11..2026-11 -> aim1_*_holdout.parquet (counts only printed)")
    a = ap.parse_args()
    if a.holdout:
        if not a.fit:
            raise SystemExit("--holdout requires --fit")
        fit_period("holdout", lag60=a.lag60, quiet=True)
        return
    f = load_features("features_lag60.parquet" if a.lag60 else "features.parquet")
    if a.fit:
        return run_fit(f, "_lag60" if a.lag60 else "")
    raw = pd.read_parquet(CLEAN / "features.parquet", columns=["city", "target_date", "label"])
    raw = raw[raw["target_date"] <= DEV_END].drop_duplicates(["city", "target_date"])
    print(f"  development city-days: {len(raw):,}; unlabeled (excluded): "
          f"{raw[raw['label'].isna()][['city', 'target_date']].astype(str).values.tolist()}")
    if a.folds:
        show_folds(f)


if __name__ == "__main__":
    main()
