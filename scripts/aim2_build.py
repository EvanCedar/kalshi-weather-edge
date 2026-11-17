"""Phase 5c: Aim 2 table (model vs market on the same brackets). Counts only; NO metric.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim2_build.py

Joins market_snapshots.parquet (dev, target_date 2024-05-01..2025-10-31) to the P_scaled rows of
aim1_predictions.parquet (and _lag60) on ticker x decision_time. Rules: CLAUDE.md "Phase 5 pre-registration".
Holdout rows are never loaded: every read filters target_date < 2025-11-01 at the parquet level.
Writes data/clean/aim2_table.parquet and aim2_table_lag60.parquet. Prints counts and market-only / model-only
summaries; never anything that combines the outcome y with a price or a model probability.
"""
import warnings

import numpy as np
import pandas as pd

import aim2_core as c
from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
W_START, W_END, HOLDOUT = pd.Timestamp("2024-05-01"), pd.Timestamp("2025-10-31"), pd.Timestamp("2025-11-01")
DEV_START = pd.Timestamp("2023-05-11")
DTS = ["L36", "L28", "L16"]
NOT_HOLDOUT = [("target_date", "<", HOLDOUT)]

pd.set_option("display.width", 220)


def load_snapshots():
    cols = ["ticker", "event_ticker", "city", "target_date", "decision_time", "split", "lo", "hi", "bid", "ask",
            "quote_age_h", "valid", "valid_type", "price", "tradeable", "all_valid", "norm_price", "result"]
    s = pd.read_parquet(CLEAN / "market_snapshots.parquet", columns=cols, filters=NOT_HOLDOUT)
    assert (s["target_date"] < HOLDOUT).all() and (s["split"] == "dev").all()
    return s


def load_model(suffix=""):
    p = pd.read_parquet(CLEAN / f"aim1_predictions{suffix}.parquet",
                        columns=["ticker", "decision_time", "target_date", "p_scaled", "y"], filters=NOT_HOLDOUT)
    assert (p["target_date"] < HOLDOUT).all()
    return p.rename(columns={"p_scaled": "p_model", "y": "y_cli"}).drop(columns="target_date")


def build(s_all, suffix=""):
    s = s_all[s_all["target_date"].between(W_START, W_END)].copy()
    m = load_model(suffix)
    n_pred_unmatched = len(m.merge(s[["ticker", "decision_time"]], how="left", indicator=True)
                           .query("_merge == 'left_only'"))
    t = s.merge(m, on=["ticker", "decision_time"], how="left", validate="one_to_one")
    t["y"] = (t["result"] == "yes").astype(int)
    t["has_model"] = t["p_model"].notna()
    t["scored"] = t["valid"] & t["has_model"]  # item 4
    g = t.groupby(["event_ticker", "decision_time"])
    t["full_ladder_aim2"] = t["all_valid"] & g["has_model"].transform("all")  # item 6
    t["p_model_norm"] = (t["p_model"] / g["p_model"].transform("sum")).where(t["full_ladder_aim2"])
    t["common"] = t.groupby("ticker")["scored"].transform("sum") == len(DTS)  # item 11 (b)
    t["year"] = t["target_date"].dt.year
    t["price_bin"] = c.price_bin(t["price"].where(t["scored"]))

    # asserts
    assert t["target_date"].max() < HOLDOUT, "holdout date"
    assert t["target_date"].between(W_START, W_END).all(), "date outside window"
    yes = t.groupby(["event_ticker", "decision_time"])["y"].sum()
    assert (yes == 1).all(), f"events without exactly one yes: {yes[yes != 1].head().to_dict()}"
    pm = t["p_model"].dropna()
    assert pm.between(0.005, 0.995).all(), "model p outside [0.005, 0.995]"
    assert t.groupby("ticker")["decision_time"].nunique().eq(len(DTS)).all()

    cols = ["ticker", "event_ticker", "city", "target_date", "year", "decision_time", "lo", "hi", "bid", "ask",
            "quote_age_h", "valid", "valid_type", "price", "price_bin", "tradeable", "all_valid", "norm_price",
            "p_model", "has_model", "scored", "full_ladder_aim2", "p_model_norm", "common", "y", "y_cli", "result"]
    t = t[cols].sort_values(["decision_time", "city", "target_date", "lo"]).reset_index(drop=True)
    t.to_parquet(CLEAN / f"aim2_table{suffix}.parquet", index=False)
    return t, n_pred_unmatched


def report(t, s_all, n_unmatched):
    print(f"  aim2_table.parquet: {len(t):,} rows ({t['ticker'].nunique():,} markets x 3 decision times), "
          f"{t['target_date'].min().date()} .. {t['target_date'].max().date()}")
    print(f"  join key: ticker x decision_time; prediction rows without a snapshot match: {n_unmatched}")
    print("  asserts passed: no date >= 2025-11-01, all dates in window, exactly one result=yes per event x "
          "decision time, model p in [0.005, 0.995]")

    sc = t[t["scored"]]
    print("\n== scored brackets (valid AND model p), by decision time x year x city")
    tab = sc.pivot_table(index=["year", "city"], columns="decision_time", values="ticker", aggfunc="size")[DTS]
    tab.loc[("all", ""), :] = tab.sum()
    print(tab.astype(int).to_string())
    print("  dates with >= 1 scored bracket:", {dt: int(sc[sc["decision_time"] == dt]["target_date"].nunique())
                                                for dt in DTS})

    ev = t.groupby(["event_ticker", "decision_time", "year"])["full_ladder_aim2"].first().reset_index()
    print("\n== full ladders (item 6: all_valid and model p on every bracket), events by decision time x year")
    fl = ev.pivot_table(index="year", columns="decision_time", values="full_ladder_aim2", aggfunc=["sum", "size"])
    out = pd.DataFrame({f"{dt} full / events": fl[("sum", dt)].astype(int).astype(str) + " / "
                        + fl[("size", dt)].astype(str) for dt in DTS})
    print(out.to_string())

    com = t[t["common"]]
    print(f"\n== common brackets (item 11b: scored at L36, L28 and L16): {com['ticker'].nunique():,} brackets, "
          f"{com['target_date'].nunique()} dates; by year {com.drop_duplicates('ticker').groupby('year').size().to_dict()}")

    print("\n== brackets NOT scored, by reason and decision time")
    reason = np.select([~t["has_model"] & t["valid"], ~t["has_model"] & ~t["valid"], t["has_model"] & ~t["valid"]],
                       ["valid, no model p", "invalid, no model p", "invalid quote (model p exists)"], "scored")
    print(pd.crosstab(pd.Series(reason, name="reason"), t["decision_time"])[DTS].to_string())
    nm = t[~t["has_model"]].drop_duplicates(["city", "target_date"])[["city", "target_date", "event_ticker"]]
    f = pd.read_parquet(CLEAN / "features.parquet", columns=["city", "target_date", "label"], filters=NOT_HOLDOUT)
    f = f.drop_duplicates(["city", "target_date"])
    nm = nm.merge(f, on=["city", "target_date"], how="left")
    nm["why"] = np.where(nm["label"].isna(), "no label (excluded in Aim 1)", "other")
    print("  city-days with no model prediction:")
    print(nm[["city", "target_date", "event_ticker", "why"]].astype(str).to_string(index=False))

    early = s_all[s_all["target_date"].between(DEV_START, W_START - pd.Timedelta(days=1))]
    print(f"\n== development brackets NOT scored because before the window (2023-05-11 .. 2024-04-30)")
    print(early.groupby("decision_time").agg(brackets=("ticker", "size"), valid=("valid", "sum"),
                                             dates=("target_date", "nunique")).loc[DTS].to_string())

    l28 = t[t["decision_time"] == "L28"]
    mism = l28[l28["y"] != l28["y_cli"]].groupby(["city", "target_date", "event_ticker"]).apply(
        lambda g: pd.Series({"result_winner": g.loc[g["y"] == 1, "ticker"].str.split("-").str[-1].tolist(),
                             "cli_winner": g.loc[g["y_cli"] == 1, "ticker"].str.split("-").str[-1].tolist()}),
        include_groups=False)
    print("\n== label-vs-label: events where the Kalshi result winner differs from the CLI-implied winner (kept)")
    print(mism.to_string() if len(mism) else "  none")
    print(f"  events with no CLI-implied winner (no model p): "
          f"{int((l28.groupby('event_ticker')['y_cli'].sum(min_count=1).isna()).sum())}")

    print("\n== scored brackets per market price bin (market-only)")
    print(sc.pivot_table(index="price_bin", columns="decision_time", values="ticker", aggfunc="size")
          .reindex(c.PRICE_LABELS)[DTS].fillna(0).astype(int).to_string())

    pm = t[t["has_model"]].groupby(["event_ticker", "decision_time"])["p_model"].sum()
    print(f"\n== model-only: sum of stored (clipped) model p per event: median {pm.median():.4f}, "
          f"p5 {pm.quantile(.05):.4f}, p95 {pm.quantile(.95):.4f}, min {pm.min():.4f}, max {pm.max():.4f}")
    fp = t[t["full_ladder_aim2"]].groupby(["event_ticker", "decision_time"])["price"].sum()
    print("== market-only: sum of raw price on item-6 full ladders, by decision time (n / median / p5 / p95)")
    fpd = fp.groupby(level="decision_time").agg(n="size", median="median", p5=lambda x: x.quantile(.05),
                                                p95=lambda x: x.quantile(.95)).loc[DTS]
    print(fpd.round(4).to_string())


def main():
    s_all = load_snapshots()
    t, n_un = build(s_all)
    report(t, s_all, n_un)
    t60, n_un60 = build(s_all, "_lag60")
    same = (t60["scored"] == t["scored"]).all()
    diff = ~np.isclose(t60["p_model"], t["p_model"], rtol=0, atol=1e-12, equal_nan=True)
    print(f"\n  aim2_table_lag60.parquet: {len(t60):,} rows; prediction rows unmatched {n_un60}; "
          f"scored brackets {int(t60['scored'].sum()):,} (identical set to main: {same}); "
          f"model p differs on {int(diff.sum()):,} rows (every fold is refit, so most p shift slightly); "
          f"by more than 0.01 on {int((np.abs(t60['p_model'] - t['p_model']) > 0.01).sum()):,}")


if __name__ == "__main__":
    main()
