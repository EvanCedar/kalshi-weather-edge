"""Phase 3b: decision-time grid + forecast feature table (no metrics).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/build_features.py

One row per (city, target_date, decision_time) for target dates 2023-05-11 .. 2026-11-11 (holdout end).
Forecast rule (Phase 3 pre-registration): for each model, the latest run with runtime + lag <= decision_ts that
has a non-null max for the target date (NBS txn / MAV n_x at ftime = 00Z after the target date). Lags: NBS 1:45,
MAV 5:45; sensitivity file uses +60 min. Label: CLI high, else Kalshi expiration_value of the kept event
(duplicate-event rule: larger total volume), else dropped.
Outputs data/clean/features.parquet and data/clean/features_lag60.parquet. No forecast-vs-label comparison.
"""
import warnings

import pandas as pd

from common import CITIES, CLEAN

# numpy 2.5 + pandas 2.3 emit a spurious "generic unit" DeprecationWarning for every pd.Timedelta(hours=...)
warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")

START, DEV_END, HOLD_END = pd.Timestamp("2023-05-11"), pd.Timestamp("2025-10-31"), pd.Timestamp("2026-11-11")
DECISIONS = {  # name: (days relative to target date, local clock hour); amendment 2026-11-16: L6/L2 dropped, L36 added
    "L36": (-1, 12), "L28": (-1, 20), "L16": (0, 8),
}
LAGS = {"nbs": pd.Timedelta(hours=1, minutes=45), "mav": pd.Timedelta(hours=5, minutes=45)}
MODELS = {"nbs": ("mos_nbs.parquet", "txn"), "mav": ("mos_gfs.parquet", "n_x")}

pd.set_option("display.width", 220)


def grid():
    dates = pd.date_range(START, HOLD_END, freq="D")
    rows = []
    for city, info in CITIES.items():
        tz = info["tz"]
        for d in dates:
            end_local = pd.Timestamp(d + pd.Timedelta(days=1)).tz_localize(tz)  # end of target day, local
            for name, (dd, hh) in DECISIONS.items():
                local = pd.Timestamp(d + pd.Timedelta(days=dd, hours=hh)).tz_localize(tz)
                rows.append({"city": city, "station": info["station"], "target_date": d, "decision_time": name,
                             "decision_ts": local.tz_convert("UTC"),
                             "lead_h": (end_local - local).total_seconds() / 3600})
    g = pd.DataFrame(rows)
    g["split"] = (g["target_date"] > DEV_END).map({False: "dev", True: "holdout"})
    return g


def candidates(model):
    """Runs that carry a daytime max for some target date: rows at ftime 00Z with non-null max."""
    fname, col = MODELS[model]
    d = pd.read_parquet(CLEAN / fname)
    d = d[(d["ftime"].dt.hour == 0) & d[col].notna()]
    out = pd.DataFrame({
        "station": d["station"],
        "target_date": d["ftime"].dt.tz_localize(None).dt.normalize() - pd.Timedelta(days=1),
        "runtime": d["runtime"],  # keeps tz=UTC
        model: d[col],
    })
    if model == "nbs":
        out["xnd"] = d["xnd"]
    return out.reset_index(drop=True)


def attach(g, model, lag):
    c = candidates(model)
    c["avail"] = c["runtime"] + lag
    c = c.sort_values("avail")
    g = g.sort_values("decision_ts")
    m = pd.merge_asof(g, c, left_on="decision_ts", right_on="avail", by=["station", "target_date"],
                      direction="backward")
    m = m.rename(columns={"runtime": f"{model}_runtime"}).drop(columns="avail")
    m[f"{model}_age_h"] = (m["decision_ts"] - m[f"{model}_runtime"]).dt.total_seconds() / 3600
    return m


def labels():
    cli = pd.read_parquet(CLEAN / "cli_highs.parquet")[["city", "date", "high"]].rename(columns={"date": "target_date"})
    mk = pd.read_parquet(CLEAN / "kalshi_markets.parquet")
    mk = mk[mk["target_date"].between(START, HOLD_END)]
    ev = mk.groupby(["city", "target_date", "event_ticker"]).agg(
        total_volume=("volume", "sum"),
        exp=("expiration_value", lambda s: s.dropna().iloc[0] if s.notna().any() else float("nan"))).reset_index()
    ev = ev.sort_values("total_volume", ascending=False)
    dup = ev[ev.duplicated(["city", "target_date"], keep=False)]
    if len(dup):
        print("  duplicate-event rule (keep larger total volume):")
        print(dup.to_string(index=False))
    kept = ev.drop_duplicates(["city", "target_date"], keep="first")
    lab = kept[["city", "target_date", "event_ticker", "exp"]].merge(cli, on=["city", "target_date"], how="outer")
    lab["label"] = lab["high"].where(lab["high"].notna(), lab["exp"])
    lab["label_source"] = "dropped"
    lab.loc[lab["exp"].notna(), "label_source"] = "expiration_value"
    lab.loc[lab["high"].notna(), "label_source"] = "cli"
    return lab[["city", "target_date", "event_ticker", "label", "label_source"]]


def build(extra):
    g = grid()
    for model in MODELS:
        g = attach(g, model, LAGS[model] + extra)
    g["abs_diff"] = (g["nbs"] - g["mav"]).abs()
    g = g.merge(labels(), on=["city", "target_date"], how="left")
    g["label_source"] = g["label_source"].fillna("dropped")
    g["has_event"] = g["event_ticker"].notna()
    cols = ["city", "station", "target_date", "decision_time", "decision_ts", "lead_h", "split",
            "nbs", "nbs_runtime", "nbs_age_h", "xnd", "mav", "mav_runtime", "mav_age_h", "abs_diff",
            "label", "label_source", "event_ticker", "has_event"]
    return g[cols].sort_values(["city", "target_date", "decision_ts"]).reset_index(drop=True)


def main():
    f = build(pd.Timedelta(0))
    f60 = build(pd.Timedelta(minutes=60))
    f.to_parquet(CLEAN / "features.parquet", index=False)
    f60.to_parquet(CLEAN / "features_lag60.parquet", index=False)
    order = list(DECISIONS)
    f["year"] = f["target_date"].dt.year

    print(f"\n  features.parquet: {len(f):,} rows; features_lag60.parquet: {len(f60):,} rows")
    print("\n== rows by split x decision time")
    print(f.pivot_table(index="split", columns="decision_time", values="city", aggfunc="size")[order].to_string())
    print("\n== lead_h by decision time (min/median/max; DST-transition days differ by 1 h)")
    print(f.groupby("decision_time")["lead_h"].agg(["min", "median", "max"]).loc[order].to_string())
    print("\n== share of rows with forecast missing, by decision time x year")
    for model in MODELS:
        t = f.assign(miss=f[model].isna()).pivot_table(index="decision_time", columns="year", values="miss",
                                                       aggfunc="mean").loc[order]
        print(f"  {model.upper()}:\n{t.round(4).to_string()}")
    print("\n== forecast age (h) by model x decision time: median / p95 / max")
    for model in MODELS:
        t = f.groupby("decision_time")[f"{model}_age_h"].agg(
            median="median", p95=lambda s: s.quantile(0.95), max="max").loc[order]
        print(f"  {model.upper()}:\n{t.round(2).to_string()}")
    print("\n== runtime hour (UTC) used, by decision time (count of rows)")
    for model in MODELS:
        t = pd.crosstab(f["decision_time"], f[f"{model}_runtime"].dt.hour).loc[order]
        print(f"  {model.upper()}:\n{t.to_string()}")
    print("\n== +60 min sensitivity: share of rows where a different run is picked (or availability changes)")
    for model in MODELS:
        a, b = f[f"{model}_runtime"], f60[f"{model}_runtime"]
        diff = ~((a == b) | (a.isna() & b.isna()))
        print(f"  {model.upper()}:", diff.groupby(f["decision_time"]).mean().loc[order].round(4).to_dict())
    print("\n== label source by split (city-days; one per city x target_date)")
    cd = f.drop_duplicates(["city", "target_date"])
    print(pd.crosstab(cd["split"], cd["label_source"]).to_string())
    print(f"  city-days without a Kalshi event: {(~cd['has_event']).sum()} "
          f"{sorted(cd.loc[~cd['has_event'], 'target_date'].dt.date.astype(str).unique())[:10]}")
    print("\n== 5 example rows (development dates)")
    ex = f[f["split"] == "dev"].sample(5, random_state=3)
    print(ex.drop(columns=["year"]).to_string(index=False))


if __name__ == "__main__":
    main()
