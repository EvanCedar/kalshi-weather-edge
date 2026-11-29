"""Phase 8b: counts-only completeness check on HOLDOUT data (target dates 2025-11-01..2026-11-11).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/phase8_counts.py

Holdout rows are only COUNTED here (rows, dates, presence of fields, forecast run times and ages). Nothing combines a
forecast, price or model with a label or result. CLAUDE.md Phase 8a amendment item 17.
"""
import warnings

import pandas as pd

from common import CITIES, CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
H0, H1 = pd.Timestamp("2025-11-01"), pd.Timestamp("2026-11-11")
DTS = ["L36", "L28", "L16"]
CITY_OF = {v["station"]: k for k, v in CITIES.items()}
pd.set_option("display.width", 240)


def by_city_month(df, col="target_date"):
    return df.assign(month=df[col].dt.strftime("%Y-%m"))


def main():
    # ---------- Kalshi catalog ----------
    mk = pd.read_parquet(CLEAN / "kalshi_markets.parquet",
                         columns=["ticker", "event_ticker", "city", "target_date", "result", "status", "close_time"])
    after = mk[mk["target_date"] > H1]
    print("== markets after the holdout end (expected: the 36 open markets skipped in Phase 2, target 2026-11-12/13)")
    print(f"  {len(after)} markets, target dates {sorted(after['target_date'].dt.date.astype(str).unique())}, "
          f"statuses {after['status'].value_counts().to_dict()}")
    h = mk[mk["target_date"].between(H0, H1)].copy()
    print(f"\n== Kalshi holdout: {h['event_ticker'].nunique():,} events, {len(h):,} markets, "
          f"{h['target_date'].nunique()} target dates ({h['target_date'].min().date()}..{h['target_date'].max().date()})")
    hc = by_city_month(h)
    ev = hc.groupby(["event_ticker", "city", "month", "target_date"]).agg(
        n=("ticker", "size"), yes=("result", lambda s: int((s == "yes").sum())),
        res_missing=("result", lambda s: int(s.isna().sum() + (s == "").sum()))).reset_index()
    tab = ev.groupby(["month", "city"]).agg(events=("event_ticker", "size"), markets=("n", "sum"),
                                            one_yes=("yes", lambda s: int((s == 1).sum()))).unstack("city")
    print("  events / markets / events with exactly one result = yes, by month x city:")
    print(tab.to_string())
    print(f"  events with != 1 yes: {int((ev['yes'] != 1).sum())}; markets with empty result: {int(ev['res_missing'].sum())}")
    dup = ev.groupby(["city", "target_date"]).size()
    print(f"  city-days with > 1 event: {dup[dup > 1].to_dict() or 'none'}")
    days = pd.date_range(H0, H1, freq="D")
    for city in CITIES:
        miss = sorted(set(days) - set(ev.loc[ev["city"] == city, "target_date"]))
        print(f"  {city}: city-days without an event: {[d.date().isoformat() for d in miss] or 'none'}")

    # ---------- candles ----------
    c = pd.read_parquet(CLEAN / "candles_1h.parquet", columns=["ticker"])
    have = set(c["ticker"].unique())
    hc["has_candles"] = hc["ticker"].isin(have)
    t = hc.groupby(["month", "city"])["has_candles"].agg(["sum", "size"])
    print("\n== markets with hourly candles [with / all], by month x city")
    print((t["sum"].astype(str) + " / " + t["size"].astype(str)).unstack("city").to_string())
    print(f"  holdout markets without candles: {sorted(hc.loc[~hc['has_candles'], 'ticker'])[:20]}"
          f"{' ...' if (~hc['has_candles']).sum() > 20 else ''} ({int((~hc['has_candles']).sum())})")

    # ---------- CLI labels (presence only) ----------
    cli = pd.read_parquet(CLEAN / "cli_highs.parquet", columns=["city", "date", "high"])
    cli = cli[cli["date"].between(H0, H1)]
    print("\n== CLI labels present (non-null high), by month x city [present / days]")
    rows = []
    for city in CITIES:
        x = cli[cli["city"] == city].set_index("date")["high"].reindex(days)
        rows.append(pd.DataFrame({"city": city, "month": days.strftime("%Y-%m"), "present": x.notna().to_numpy()}))
    cp = pd.concat(rows)
    t = cp.groupby(["month", "city"])["present"].agg(["sum", "size"])
    print((t["sum"].astype(str) + " / " + t["size"].astype(str)).unstack("city").to_string())
    print("  city-days with no CLI high:", {c: [d.date().isoformat() for d in days[~cp[cp['city'] == c]['present'].to_numpy()]]
                                             for c in CITIES})

    # ---------- features: forecasts present, runs used, ages, label sources ----------
    f = pd.read_parquet(CLEAN / "features.parquet")
    f = f[f["target_date"].between(H0, H1)]
    print(f"\n== features.parquet holdout rows: {len(f):,} ({f['target_date'].nunique()} dates x 3 cities x "
          f"{f['decision_time'].nunique()} decision times)")
    for model in ["nbs", "mav"]:
        miss = f[f[model].isna()]
        print(f"  {model.upper()} missing: {len(miss)} rows {miss[['city', 'target_date', 'decision_time']].astype(str).values.tolist()[:10]}")
    cd = f.drop_duplicates(["city", "target_date"])
    print("  label source per city-day (presence only):", cd["label_source"].value_counts().to_dict())
    print("  dropped / expiration_value city-days:",
          cd.loc[cd["label_source"] != "cli", ["city", "target_date", "label_source"]].astype(str).values.tolist())
    f["era"] = (f["target_date"] >= pd.Timestamp("2026-05-05")).map({False: "before 2026-05-05", True: "from 2026-05-05"})
    for model in ["nbs", "mav"]:
        print(f"\n== {model.upper()} runtime hour (UTC) used, by decision time x NBS era (rows)")
        print(pd.crosstab([f["decision_time"], f["era"]], f[f"{model}_runtime"].dt.hour).reindex(DTS, level=0).to_string())
        print(f"   {model.upper()} forecast age (h) median / p95 / max by decision time x era")
        print(f.groupby(["decision_time", "era"])[f"{model}_age_h"].agg(
            median="median", p95=lambda s: s.quantile(.95), max="max").reindex(DTS, level=0).round(2).to_string())

    # ---------- missing MOS runs ----------
    print("\n== MOS runs in the holdout period (runtime 2025-10-30..2026-11-11)")
    for fname, label, sched in [("mos_nbs.parquet", "NBS", None), ("mos_gfs.parquet", "GFS MAV", (0, 6, 12, 18))]:
        m = pd.read_parquet(CLEAN / fname, columns=["station", "runtime"],
                            filters=[("runtime", ">=", pd.Timestamp("2025-10-30", tz="UTC")),
                                     ("runtime", "<", pd.Timestamp("2026-11-12", tz="UTC"))]).drop_duplicates()
        exp = []
        for d in pd.date_range("2025-10-30", "2026-11-11", freq="D", tz="UTC"):
            hrs = sched or ((1, 7, 13, 19) if d < pd.Timestamp("2026-04-30", tz="UTC") else
                            (0, 1, 6, 7, 12, 13, 18, 19) if d <= pd.Timestamp("2026-05-05", tz="UTC") else (0, 6, 12, 18))
            exp += [d + pd.Timedelta(hours=x) for x in hrs]
        exp = pd.DatetimeIndex(exp)
        for st in sorted(m["station"].unique()):
            got = set(m.loc[m["station"] == st, "runtime"])
            missing = [t for t in exp if t not in got]
            if sched is None:  # overlap week: a cycle of either schedule may be absent by design
                ov = (missing and [t for t in missing if not (pd.Timestamp("2026-04-30", tz="UTC") <= t <
                                                             pd.Timestamp("2026-05-06", tz="UTC"))]) or []
                missing = ov
            print(f"  {label} {st}: runs {len(got):,}; missing (outside the 2026-04-30..05-05 overlap for NBS): "
                  f"{[t.strftime('%Y-%m-%d %HZ') for t in missing]}")

    # ---------- snapshots (market-side only) ----------
    s = pd.read_parquet(CLEAN / "market_snapshots.parquet", columns=["ticker", "target_date", "decision_time", "city",
                                                                     "has_quote", "valid", "valid_type", "split"])
    s = s[s["target_date"].between(H0, H1)]
    print(f"\n== market_snapshots holdout rows: {len(s):,}; split values {s['split'].unique().tolist()}")
    sc = by_city_month(s)
    t = sc.groupby(["month", "decision_time"]).agg(rows=("ticker", "size"), valid=("valid", "sum")).unstack("decision_time")
    print("  rows / valid brackets by month x decision time:")
    print(t.reindex(columns=DTS, level=1).to_string())
    print("  valid type by decision time:")
    print(pd.crosstab(s["decision_time"], s["valid_type"]).reindex(DTS).to_string())
    print(f"  snapshot markets without any quote at a decision time: "
          f"{s.groupby('decision_time')['has_quote'].apply(lambda x: int((~x).sum())).reindex(DTS).to_dict()}")


if __name__ == "__main__":
    main()
