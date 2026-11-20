"""Phase 6e: Aim 3 events table (one row per NBS release x bracket). Counts only; NO response statistic.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim3_build.py

Rules: CLAUDE.md "Phase 6 pre-registration" items 1–5, 9, 11. Target dates 2025-01-01..2025-10-31 only; every read
is filtered so nothing with a target date >= 2025-11-01 is loaded. Writes data/clean/aim3_events.parquet with as-of
quotes at R − 60, R − 5 and R + k; this script prints only counts, coverage and missing-mid shares (no r_k, no A_k,
no price change, and label class counts for the TRAINING months only).
"""
import warnings

import numpy as np
import pandas as pd

import aim3_core as a
from common import CITIES, CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
T_START, T_END = pd.Timestamp("2025-01-01"), pd.Timestamp("2025-10-31")
FT_MAX = pd.Timestamp("2025-11-01 00:00", tz="UTC")  # ftime of the max for T = 2025-10-31
STATION = {c: v["station"] for c, v in CITIES.items()}
CITY_OF = {v: k for k, v in STATION.items()}
CYC = {1: "01Z", 7: "07Z", 13: "13Z", 19: "19Z"}
OVERNIGHT = {"01Z", "07Z"}
TRAIN_MONTHS = range(1, 7)
POINTS = {"pre60": -60, "pre5": -5, **{f"k{k}": k for k in a.HORIZONS}}

pd.set_option("display.width", 220)


def mos(fname, col):
    d = pd.read_parquet(CLEAN / fname, columns=["station", "runtime", "ftime", col] + (["xnd"] if col == "txn" else []),
                        filters=[("ftime", "<=", FT_MAX)])
    d = d[(d["ftime"].dt.hour == 0) & d[col].notna()].copy()
    d["target_date"] = d["ftime"].dt.tz_localize(None).dt.normalize() - pd.Timedelta(days=1)
    return d[d["target_date"].between(T_START, T_END)]


def releases():
    n = mos("mos_nbs.parquet", "txn")
    pr = a.previous_runs(n[["station", "target_date", "runtime", "txn", "xnd"]])
    pr = pr[pr["runtime"].dt.hour.isin(CYC)].copy()
    pr["cycle"] = pr["runtime"].dt.hour.map(CYC)
    pr["R"] = a.release_time(pr["runtime"])
    pr["city"] = pr["station"].map(CITY_OF)
    loc = pd.Series([r.tz_convert(CITIES[c]["tz"]).tz_localize(None).normalize() for r, c in zip(pr["R"], pr["city"])],
                    index=pr.index)
    lead_days = (pr["target_date"] - loc).dt.days
    pr["lead"] = lead_days.map({0: "same-day", 1: "next-day"})
    pr = pr[pr["lead"].notna()]  # item 3: local date of R <= T <= local date + 1
    return pr, n


def main():
    rel, nbs_all = releases()
    g = mos("mos_gfs.parquet", "n_x").rename(columns={"n_x": "mav"})
    rel = a.latest_mav(rel, g[["station", "target_date", "runtime", "mav"]])

    # markets of kept events (duplicate rule as in the snapshots), bracket intervals
    s = pd.read_parquet(CLEAN / "market_snapshots.parquet",
                        columns=["ticker", "event_ticker", "city", "target_date", "decision_time", "lo", "hi"],
                        filters=[("target_date", ">=", T_START), ("target_date", "<=", T_END)])
    s = s[s["decision_time"] == "L28"].drop(columns="decision_time")
    mk = pd.read_parquet(CLEAN / "kalshi_markets.parquet", columns=["ticker", "open_time", "close_time"])
    s = s.merge(mk, on="ticker", how="left")
    ev = rel.merge(s, on=["city", "target_date"], how="inner")
    open_ok = (ev["open_time"] <= ev["R"] + pd.Timedelta(minutes=120)) & (ev["R"] + pd.Timedelta(minutes=120) < ev["close_time"])
    n_closed = int((~open_ok).sum())
    ev = ev[open_ok].copy()

    # Δp from the Aim 1 L28 fold of T's month (fixed, not refit)
    par = pd.read_parquet(CLEAN / "aim1_params.parquet")
    par = par[par["decision_time"] == "L28"].set_index("test_month")
    ev["test_month"] = ev["target_date"].dt.strftime("%Y-%m")
    for clip, sfx in [(True, ""), (False, "_unclipped")]:
        pn, po = np.full(len(ev), np.nan), np.full(len(ev), np.nan)
        for m, idx in ev.groupby("test_month").groups.items():
            e, pr_ = ev.loc[idx], par.loc[m]
            pn[ev.index.get_indexer(idx)] = a.p_scaled(pr_, e["city"], e["txn"], e["mav"], e["xnd"], e["lo"], e["hi"], clip)
            po[ev.index.get_indexer(idx)] = a.p_scaled(pr_, e["city"], e["prev_txn"], e["mav"], e["prev_xnd"], e["lo"],
                                                       e["hi"], clip)
        ev[f"p_new{sfx}"], ev[f"p_old{sfx}"] = pn, po
        ev[f"dp{sfx}"] = pn - po
    ev["d"] = np.sign(ev["dp"])
    ev["news"] = ev["dp"].abs().round(9) >= 0.02
    ev["dp_bin"] = pd.cut(ev["dp"].abs(), [0.02, 0.05, 0.10, np.inf], right=False,
                          labels=["[0.02,0.05)", "[0.05,0.10)", ">=0.10"])
    ev["agree"] = np.sign(ev["d_txn"]) == np.sign(ev["mav"] - ev["prev_txn"])

    # as-of quotes from 1-min candles
    c = pd.read_parquet(CLEAN / "candles_1m.parquet", columns=["ticker", "end_period_ts", "bid_close", "ask_close"])
    c = c[c["ticker"].isin(ev["ticker"].unique())]
    parts = []
    by = dict(tuple(c.groupby("ticker")))
    for t, e in ev.groupby("ticker"):
        cc = by.get(t)
        out = pd.DataFrame(index=e.index)
        if cc is None:
            parts.append(out)
            continue
        cc = cc.sort_values("end_period_ts")
        tsn = cc["end_period_ts"].dt.tz_convert(None).to_numpy().astype("datetime64[ns]")
        bid, ask = cc["bid_close"].to_numpy(float), cc["ask_close"].to_numpy(float)
        R = e["R"].dt.tz_convert(None).to_numpy().astype("datetime64[ns]")
        for name, k in POINTS.items():
            q = a.asof_quotes(cc, t, e["R"] + pd.Timedelta(minutes=k))
            out[f"mid_{name}"] = q["mid"].to_numpy()
            if name == "pre5":
                out["age_pre5_h"] = q["age_min"].to_numpy() / 60
                out["spread_pre5"] = (q["ask"] - q["bid"]).to_numpy()
                out["bid_pre5"], out["ask_pre5"] = q["bid"].to_numpy(), q["ask"].to_numpy()
        lo = np.searchsorted(tsn, R - np.timedelta64(60, "m"), side="left")
        hi = np.searchsorted(tsn, R - np.timedelta64(5, "m"), side="right")
        out["activity"] = hi - lo
        # any quote change in (R, R + 60]: a candle whose (bid, ask) differs from the as-of quote at R
        i0 = np.searchsorted(tsn, R, side="right")
        i1 = np.searchsorted(tsn, R + np.timedelta64(60, "m"), side="right")
        chg = []
        for j0, j1 in zip(i0, i1):
            b0, a0 = (bid[j0 - 1], ask[j0 - 1]) if j0 > 0 else (np.nan, np.nan)
            chg.append(bool(np.any((bid[j0:j1] != b0) | (ask[j0:j1] != a0))) if j1 > j0 else False)
        out["quote_change_60"] = chg
        parts.append(out)
    ev = ev.join(pd.concat(parts))
    ev["entered"] = ev["mid_pre5"].notna() & (ev["age_pre5_h"] <= 6)  # item 5
    ev["hours_to_close"] = (ev["close_time"] - ev["R"]).dt.total_seconds() / 3600
    ev["overnight"] = ev["cycle"].isin(OVERNIGHT)
    ev["abs_nbs_mav"] = (ev["txn"] - ev["mav"]).abs()
    ev["label"] = a.direction_label(ev["mid_k60"] - ev["mid_pre5"])  # item 9 (counts printed for training only)
    ev["split9"] = np.where(ev["target_date"].dt.month.isin(TRAIN_MONTHS), "train", "test")
    ev["release_date"] = ev["R"].dt.tz_convert("UTC").dt.normalize().dt.tz_localize(None)
    assert ev["target_date"].max() <= T_END
    cols = ["city", "station", "target_date", "lead", "cycle", "runtime", "R", "release_date", "prev_runtime", "gap_h",
            "txn", "prev_txn", "d_txn", "xnd", "prev_xnd", "mav", "mav_runtime", "agree", "test_month", "ticker",
            "event_ticker", "lo", "hi", "open_time", "close_time", "hours_to_close", "p_old", "p_new", "dp",
            "p_old_unclipped", "p_new_unclipped", "dp_unclipped", "d", "news", "dp_bin", "entered", "age_pre5_h",
            "bid_pre5", "ask_pre5", "spread_pre5", "activity", "quote_change_60", "overnight", "abs_nbs_mav", "label",
            "split9"] + [f"mid_{n}" for n in POINTS]
    ev = ev[cols].sort_values(["R", "city", "lo"]).reset_index(drop=True)
    ev.to_parquet(CLEAN / "aim3_events.parquet", index=False)
    report(ev, rel, nbs_all, n_closed)


def report(ev, rel, nbs_all, n_closed):
    print(f"  aim3_events.parquet: {len(ev):,} release x bracket rows; target dates "
          f"{ev['target_date'].min().date()}..{ev['target_date'].max().date()}; releases "
          f"{ev['R'].min()} .. {ev['R'].max()}")
    print(f"  bracket rows dropped because the market was not open at R + 120 min: {n_closed:,}")

    runs = nbs_all.drop_duplicates(["station", "runtime"])
    runs = runs[runs["runtime"].between(pd.Timestamp("2024-12-30", tz="UTC"), pd.Timestamp("2025-10-31 23:59", tz="UTC"))]
    days = pd.date_range("2024-12-30", "2025-10-31", freq="D", tz="UTC")
    print("\n== NBS runs present per cycle (2024-12-30..2025-10-31; expected per station = "
          f"{len(days)})")
    print(pd.crosstab(runs["station"], runs["runtime"].dt.hour.map(CYC)).to_string())
    r1 = ev.drop_duplicates(["station", "runtime"])
    print("\n== releases used (station x run with >= 1 target event), per cycle")
    print(pd.crosstab(r1["city"], r1["cycle"], margins=True).to_string())

    e1 = ev.drop_duplicates(["runtime", "event_ticker"])
    print("\n== release-events by lead x cycle")
    print(pd.crosstab(e1["lead"], e1["cycle"], margins=True).to_string())

    print("\n== bracket-events entered (mid at R − 5 exists, quote age <= 6 h), by cycle x city "
          "[entered / all]")
    tab = ev.groupby(["cycle", "city"])["entered"].agg(["sum", "size"])
    print((tab["sum"].astype(str) + " / " + tab["size"].astype(str)).unstack().to_string())
    en = ev[ev["entered"]]
    print(f"  entered total {len(en):,} of {len(ev):,} ({len(en) / len(ev):.1%})")

    print("\n== news brackets (|Δp| >= 0.02) among entered, by cycle x |Δp| bin")
    nw = en[en["news"]]
    print(pd.crosstab(nw["cycle"], nw["dp_bin"], margins=True).to_string())
    print(f"  direction d among news: +1 {int((nw['d'] > 0).sum()):,}, −1 {int((nw['d'] < 0).sum()):,}; "
          f"by lead {nw['lead'].value_counts().to_dict()}")

    print("\n== clip vs unclipped |Δp| threshold flips (entered bracket-events), by cycle")
    cl = en["dp"].abs().round(9) >= 0.02
    un = en["dp_unclipped"].abs().round(9) >= 0.02
    print(pd.DataFrame({"unclipped >= 0.02, clipped < 0.02": (un & ~cl).groupby(en["cycle"]).sum(),
                        "clipped >= 0.02, unclipped < 0.02": (cl & ~un).groupby(en["cycle"]).sum(),
                        "news (clipped)": cl.groupby(en["cycle"]).sum()}).to_string())

    print("\n== Δtxn (°F, this NBS run − previous run, same target date), per release-event")
    print(e1["d_txn"].describe().round(3).to_string())
    print("  rounded counts:", e1["d_txn"].round().clip(-6, 6).value_counts().sort_index().astype(int).to_dict())
    print("\n== previous-run gap (h), per release-event:", e1["gap_h"].value_counts().sort_index().to_dict())

    print("\n== missing mid among NEWS brackets (entered), share per horizon, by d and by cycle (item 11)")
    hz = ["k5", "k15", "k30", "k60", "k120", "k180"]
    miss = nw[[f"mid_{h}" for h in hz]].isna()
    miss.columns = hz
    miss["pre60"] = nw["mid_pre60"].isna()
    print("  by d:\n" + miss.groupby(nw["d"].map({1.0: "d=+1", -1.0: "d=−1"})).mean().round(3).to_string())
    print("  by cycle:\n" + miss.groupby(nw["cycle"]).mean().round(3).to_string())
    fixed = nw[[f"mid_{h}" for h in hz] + ["mid_pre60"]].notna().all(axis=1)
    print(f"  fixed set (mids at R−60, R−5 and every R+k): {int(fixed.sum()):,} of {len(nw):,} news brackets")

    print("\n== item 9 split (entered bracket-events, all |Δp|): train = target months 2025-01..06, test = 07..10")
    print(en.groupby("split9").agg(bracket_events=("ticker", "size"), release_dates=("release_date", "nunique"))
          .to_string())
    tr = en[en["split9"] == "train"]
    print("  label classes, TRAINING months only:", tr["label"].value_counts(dropna=False).to_dict())
    print("  (test-month labels not printed)")


if __name__ == "__main__":
    main()
