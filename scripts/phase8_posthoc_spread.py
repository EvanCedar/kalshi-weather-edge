"""POST-HOC (after Phase 8d): market-side data check of the spread regime (descriptive; no outcome, label, model or
profit is used). Also prints the registered descriptive combined coefficients by holdout test month.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/phase8_posthoc_spread.py
"""
import warnings

import numpy as np
import pandas as pd

from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
pd.set_option("display.width", 240)
H0 = pd.Timestamp("2025-11-01")
COLS = ["ticker", "target_date", "decision_time", "bid", "ask", "valid_type", "scored"]  # market side only


def off_grid(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(np.mean(np.abs(x * 100 - np.rint(x * 100)) > 1e-6)) if len(x) else np.nan


def spread_table(d, by):
    g = d.groupby(by)
    two = d[d["valid_type"] == "two_sided"]
    gt = two.groupby(by)["spread_c"]
    return pd.DataFrame({"n": g.size(), "share_two_sided": g["two"].mean(), "median_spread_c": gt.median(),
                         "mean_spread_c": gt.mean(), "share_spread_1c": gt.apply(lambda s: (s == 1).mean()),
                         "share_spread_0": gt.apply(lambda s: (s == 0).mean())})


def main():
    print("== POST-HOC (after Phase 8d): spread regime check, market side only")
    t = pd.concat([pd.read_parquet(CLEAN / "aim2_table.parquet", columns=COLS),
                   pd.read_parquet(CLEAN / "aim2_table_holdout.parquet", columns=COLS)], ignore_index=True)
    t = t[t["scored"] & (t["decision_time"] == "L28")].copy()
    mk = pd.read_parquet(CLEAN / "kalshi_markets.parquet", columns=["ticker", "source"])
    t = t.merge(mk, on="ticker", how="left", validate="many_to_one")
    t["month"] = t["target_date"].dt.strftime("%Y-%m")
    t["two"] = t["valid_type"] == "two_sided"
    t["spread_c"] = np.rint((t["ask"] - t["bid"]) * 100)
    t["period"] = np.where(t["target_date"] >= H0, "holdout", "dev")

    print("\n-- (a) L28 scored brackets by target month (spreads in cents, two-sided quotes)")
    print(spread_table(t, "month").round(3).to_string())

    print("\n-- (b) by candle source (catalog 'source': hist = /historical endpoint close/volume; live = "
          "close_dollars/volume_fp)")
    print(spread_table(t, ["source", "period"]).round(3).to_string())
    sw = t.groupby("source")["target_date"].agg(["min", "max"])
    print("  target-date range per source:\n" + sw.astype(str).to_string())
    print("  by month x source (n):")
    print(pd.crosstab(t["month"], t["source"]).loc["2026-07":].to_string())
    print("  median two-sided spread (¢) by month x source, from 2026-06:")
    two = t[t["two"]]
    print(two.pivot_table(index="month", columns="source", values="spread_c", aggfunc="median").loc["2026-06":].to_string())

    print("\n-- (c) units: bid/ask range and share off the whole-cent grid")
    c = pd.read_parquet(CLEAN / "candles_1h.parquet", columns=["ticker", "bid_close", "ask_close"])
    c = c.merge(mk, on="ticker", how="left")
    rows = []
    for src, x in c.groupby("source"):
        rows.append({"table": "candles_1h (all hours)", "source": src, "n": len(x),
                     "bid_min": x["bid_close"].min(), "bid_max": x["bid_close"].max(),
                     "ask_min": x["ask_close"].min(), "ask_max": x["ask_close"].max(),
                     "bid_offgrid": off_grid(x["bid_close"]), "ask_offgrid": off_grid(x["ask_close"])})
    for (src, per), x in t.groupby(["source", "period"]):
        rows.append({"table": f"L28 scored ({per})", "source": src, "n": len(x), "bid_min": x["bid"].min(),
                     "bid_max": x["bid"].max(), "ask_min": x["ask"].min(), "ask_max": x["ask"].max(),
                     "bid_offgrid": off_grid(x["bid"]), "ask_offgrid": off_grid(x["ask"])})
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    print("\n-- (d) sample raw hourly candles around L28 (decision time −3 h .. +1 h), 5 markets per source x period")
    s = pd.read_parquet(CLEAN / "market_snapshots.parquet", columns=["ticker", "decision_time", "decision_ts"])
    s = s[s["decision_time"] == "L28"].set_index("ticker")["decision_ts"]
    cc = pd.read_parquet(CLEAN / "candles_1h.parquet", columns=["ticker", "end_period_ts", "bid_close", "ask_close",
                                                                 "price_close", "volume"])
    two_t = t[t["two"]]
    for (src, per), x in two_t.groupby(["source", "period"]):
        pick = x.drop_duplicates("ticker").sample(min(5, x["ticker"].nunique()), random_state=5424)["ticker"]
        print(f"\n  source={src}, period={per}")
        for tk in pick:
            dts = s[tk]
            y = cc[(cc["ticker"] == tk) & cc["end_period_ts"].between(dts - pd.Timedelta(hours=3), dts + pd.Timedelta(hours=1))]
            print(f"  {tk} (L28 = {dts})")
            print("    " + y.drop(columns="ticker").to_string(index=False).replace("\n", "\n    "))

    print("\n-- registered descriptive (Phase 7 item 9 via item 12): combined coefficients by holdout test month")
    par = pd.read_parquet(CLEAN / "aim4_combined_params_holdout.parquet")
    print(par.pivot_table(index="test_month", columns="decision_time", values=["a", "b_m", "b_w", "n_train"])
          .round(3).to_string())


if __name__ == "__main__":
    main()
