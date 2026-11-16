"""Phase 3d: market snapshot table (no metrics).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/build_market_snapshots.py

One row per (ticker, decision_time) for markets with target_date 2023-05-11 .. 2026-11-11, using the decision
times in data/clean/features.parquet. As-of quote = the last hourly candle with end_period_ts <= decision_ts
(never backward). Rules from the Phase 3 pre-registration:
  mid = (bid + ask)/2; valid = bid > 0 & ask < 1 & ask - bid <= 0.10 & quote age <= 6 h;
  norm_mid = mid / sum(mid over the event) only for full ladders (every bracket quoted, none bid 0 / ask 1);
  duplicate events: keep the event with the larger total volume.
Model intervals: between F (cap F+1) -> [F-0.5, F+1.5); less cap X -> (-inf, X-0.5); greater floor X -> (X+0.5, inf).
Writes data/clean/market_snapshots.parquet. Prints market-side QA only (no comparison with forecasts or labels).
"""
import warnings

import numpy as np
import pandas as pd

from common import CLEAN
from start_date import fill_from_ticker

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
START, DEV_END, HOLD_END = pd.Timestamp("2023-05-11"), pd.Timestamp("2025-10-31"), pd.Timestamp("2026-11-11")
ORDER = ["L36", "L28", "L16"]
BINS = [0, 0.10, 0.30, 0.70, 0.90, 1.0001]
BIN_LABELS = ["0-10", "10-30", "30-70", "70-90", "90-100"]

pd.set_option("display.width", 220)


def markets():
    mk = pd.read_parquet(CLEAN / "kalshi_markets.parquet")
    mk = mk[mk["target_date"].between(START, HOLD_END)].copy()
    vol = mk.groupby(["city", "target_date", "event_ticker"])["volume"].sum().rename("total_volume").reset_index()
    vol = vol.sort_values("total_volume", ascending=False)
    dup = vol[vol.duplicated(["city", "target_date"], keep=False)]
    keep = vol.drop_duplicates(["city", "target_date"], keep="first")["event_ticker"]
    if len(dup):
        print("  duplicate-event rule (keep larger total volume):")
        print(dup.to_string(index=False))
        print("  dropped:", sorted(set(dup["event_ticker"]) - set(keep)))
    mk = mk[mk["event_ticker"].isin(keep)]
    n_null = mk["strike_type"].isna().sum()
    mk = fill_from_ticker(mk)
    print(f"  markets: {len(mk):,}; strikes filled from ticker: {n_null} (still null: {mk['strike_type'].isna().sum()})")
    st = mk["strike_type"]
    mk["lo"] = np.select([st == "between", st == "less", st == "greater"],
                         [mk["floor_strike"] - 0.5, -np.inf, mk["floor_strike"] + 0.5], np.nan)
    mk["hi"] = np.select([st == "between", st == "less", st == "greater"],
                         [mk["cap_strike"] + 0.5, mk["cap_strike"] - 0.5, np.inf], np.nan)
    return mk[["ticker", "event_ticker", "city", "target_date", "strike_type", "floor_strike", "cap_strike",
               "lo", "hi", "result"]]


def candles():
    c = pd.read_parquet(CLEAN / "candles_1h.parquet").sort_values(["ticker", "end_period_ts"])
    c["last_trade"] = c.groupby("ticker")["price_close"].ffill()  # last non-null trade price as of each candle
    c["cum_volume"] = c.groupby("ticker")["volume"].cumsum()
    return c[["ticker", "end_period_ts", "bid_close", "ask_close", "last_trade", "cum_volume"]]


def main():
    mk = markets()
    dec = pd.read_parquet(CLEAN / "features.parquet")[["city", "target_date", "decision_time", "decision_ts", "split"]]
    s = mk.merge(dec, on=["city", "target_date"], how="inner")
    c = candles()
    s = pd.merge_asof(s.sort_values("decision_ts"), c.sort_values("end_period_ts"), left_on="decision_ts",
                      right_on="end_period_ts", by="ticker", direction="backward")
    s = s.rename(columns={"bid_close": "bid", "ask_close": "ask"})
    s["has_quote"] = s["end_period_ts"].notna()
    s["quote_age_h"] = (s["decision_ts"] - s["end_period_ts"]).dt.total_seconds() / 3600
    s["mid"] = (s["bid"] + s["ask"]) / 2
    s["spread"] = s["ask"] - s["bid"]
    s["cum_volume"] = s["cum_volume"].fillna(0.0)
    fresh = s["quote_age_h"] <= 6
    two = (s["bid"] > 0) & (s["ask"] < 1) & (s["spread"] <= 0.10) & fresh
    one = (s["bid"] <= 0) & (s["ask"] <= 0.05) & fresh  # amendment 2026-11-16: one-sided cheap quote
    s["valid_type"] = np.select([two, one], ["two_sided", "one_sided"], "invalid")
    s["valid"] = two | one
    s["price"] = np.select([two, one], [s["mid"], s["ask"] / 2], np.nan)
    s["tradeable"] = (s["ask"] < 1) & fresh  # Aim 4
    ok = s["has_quote"] & (s["bid"] > 0) & (s["ask"] < 1)  # full-ladder definition as pre-registered (3a)
    g = s.assign(ok=ok).groupby(["event_ticker", "decision_time"])
    s["full_ladder"] = g["ok"].transform("all")
    s["ladder_sum_mid"] = g["mid"].transform("sum")
    s["norm_mid"] = (s["mid"] / s["ladder_sum_mid"]).where(s["full_ladder"])
    # informational only (not pre-registered): every bracket valid under the amended rule, price normalized
    g2 = s.groupby(["event_ticker", "decision_time"])
    s["all_valid"] = g2["valid"].transform("all")
    s["norm_price"] = (s["price"] / g2["price"].transform("sum")).where(s["all_valid"])
    cols = ["ticker", "event_ticker", "city", "target_date", "decision_time", "decision_ts", "split",
            "strike_type", "floor_strike", "cap_strike", "lo", "hi", "has_quote", "end_period_ts", "quote_age_h",
            "bid", "ask", "mid", "spread", "last_trade", "cum_volume", "valid_type", "valid", "price", "tradeable",
            "full_ladder", "norm_mid", "all_valid", "norm_price", "result"]
    s = s[cols].sort_values(["city", "target_date", "decision_ts", "lo"]).reset_index(drop=True)
    s.to_parquet(CLEAN / "market_snapshots.parquet", index=False)

    s["year"] = s["target_date"].dt.year
    print(f"\n  market_snapshots.parquet: {len(s):,} rows ({s['ticker'].nunique():,} markets x decision times)")
    print("\n== rows by split x decision time")
    print(s.pivot_table(index="split", columns="decision_time", values="ticker", aggfunc="size")[ORDER].to_string())
    print("\n== share of rows with no candle yet (no quote), by decision time")
    print((~s["has_quote"]).groupby(s["decision_time"]).mean().loc[ORDER].round(4).to_string())
    print("\n== valid-quote share by year x decision time (two-sided or one-sided)")
    print(s.pivot_table(index="year", columns="decision_time", values="valid", aggfunc="mean")[ORDER].round(3).to_string())
    print("\n== valid share split: two-sided / one-sided, by year x decision time")
    for vt in ("two_sided", "one_sided"):
        t = s.assign(x=s["valid_type"] == vt).pivot_table(index="year", columns="decision_time", values="x",
                                                          aggfunc="mean")[ORDER]
        print(f"  {vt}:\n{t.round(3).to_string()}")
    print("\n== tradeable share (ask < 1, age <= 6 h; Aim 4) by year x decision time")
    print(s.pivot_table(index="year", columns="decision_time", values="tradeable", aggfunc="mean")[ORDER].round(3)
          .to_string())
    q = s[s["has_quote"]].copy()
    q["price_bin"] = pd.cut(q["mid"], BINS, labels=BIN_LABELS, right=False)
    print("\n== valid-quote share by price bin of mid (cents) x decision time (quoted rows)")
    print(q.pivot_table(index="price_bin", columns="decision_time", values="valid", aggfunc="mean",
                        observed=False)[ORDER].round(3).to_string())
    print("  rows per price bin:", q["price_bin"].value_counts().sort_index().to_dict())
    print("\n== which validity condition fails (share of quoted rows; conditions overlap), by decision time")
    why = pd.DataFrame({"bid=0": q["bid"] <= 0, "ask=1": q["ask"] >= 1, "spread>0.10": q["spread"] > 0.10,
                        "age>6h": q["quote_age_h"] > 6, "invalid": ~q["valid"]})
    print(why.groupby(q["decision_time"]).mean().loc[ORDER].round(3).to_string())
    print("\n== median spread ($) by year x decision time (quoted rows)")
    print(q.pivot_table(index="year", columns="decision_time", values="spread", aggfunc="median")[ORDER].to_string())
    print("\n== median quote age (h) by year x decision time (quoted rows)")
    print(q.pivot_table(index="year", columns="decision_time", values="quote_age_h", aggfunc="median")[ORDER].to_string())
    ev = s.groupby(["event_ticker", "decision_time", "year"]).agg(
        full=("full_ladder", "first"), all_valid=("all_valid", "first"), sum_mid=("mid", "sum"),
        any_valid=("valid", "any")).reset_index()
    print("\n== full-ladder share of events (pre-registered definition: all quoted, none bid 0 / ask 1)")
    print(ev.pivot_table(index="year", columns="decision_time", values="full", aggfunc="mean")[ORDER].round(3).to_string())
    print("\n== (informational) share of events where every bracket is valid under the amended rule")
    print(ev.pivot_table(index="year", columns="decision_time", values="all_valid", aggfunc="mean")[ORDER].round(3)
          .to_string())
    print("\n== sum of mids per full ladder, by decision time (median / p5 / p95)")
    fl = ev[ev["full"]]
    print(fl.groupby("decision_time")["sum_mid"].agg(
        n="size", median="median", p5=lambda x: x.quantile(0.05), p95=lambda x: x.quantile(0.95))
          .reindex(ORDER).round(3).to_string())
    print("\n== events where no bracket has a valid quote: count (share) by decision time")
    nv = ev.groupby("decision_time")["any_valid"].agg(n_events="size", none_valid=lambda x: (~x).sum())
    nv["share"] = (nv["none_valid"] / nv["n_events"]).round(4)
    print(nv.loc[ORDER].to_string())
    print("  by year (count):")
    print(ev[~ev["any_valid"]].pivot_table(index="year", columns="decision_time", values="event_ticker",
                                           aggfunc="size", fill_value=0).reindex(columns=ORDER, fill_value=0).to_string())


if __name__ == "__main__":
    main()
