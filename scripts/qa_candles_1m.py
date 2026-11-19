"""Phase 6c QA: data/clean/candles_1m.parquet. Counts, coverage and activity only (no prices, no price changes).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/qa_candles_1m.py
"""
import json
import warnings

import pandas as pd

from common import CITIES, CLEAN, RAW
from fetch_kalshi_candles_1m import RECHECK_ROWS, load_markets

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
pd.set_option("display.width", 220)
CYCLES = {"01Z": 1, "07Z": 7, "13Z": 13, "19Z": 19}  # NBS cycles in 2025; R = cycle + 1:08


def main():
    mk = load_markets()
    c = pd.read_parquet(CLEAN / "candles_1m.parquet", columns=["ticker", "end_period_ts", "bid_close", "ask_close",
                                                               "price_close"])
    print(f"== markets: expected {len(mk):,}, with candles {c['ticker'].nunique():,}, "
          f"missing {len(set(mk['ticker']) - set(c['ticker']))}, extra {len(set(c['ticker']) - set(mk['ticker']))}")
    print(f"  failures logged: {sum(1 for _ in open(RAW / 'kalshi_1m' / '_failures.csv'))
                                if (RAW / 'kalshi_1m' / '_failures.csv').exists() else 0}")
    print(f"  total rows: {len(c):,}; duplicate (ticker, minute): {c.duplicated(['ticker', 'end_period_ts']).sum()}")
    m = mk.set_index("ticker")
    c = c.join(m[["city", "target_date", "open_time", "close_time"]], on="ticker")
    assert (c["target_date"] < pd.Timestamp("2025-11-01")).all()
    out = (c["end_period_ts"] < c["open_time"]) | (c["end_period_ts"] > c["close_time"] + pd.Timedelta(minutes=1))
    print(f"  candles outside open..close+1 min: {int(out.sum())}")

    per = c.groupby("ticker").size()
    print(f"\n== rows per market: median {per.median():.0f}, p5 {per.quantile(.05):.0f}, p95 {per.quantile(.95):.0f}, "
          f"min {per.min()}, max {per.max()}")
    print("  by city x month (median rows per market):")
    pm = per.to_frame("n").join(m[["city", "target_date"]])
    print(pm.pivot_table(index="city", columns=pm["target_date"].dt.month, values="n", aggfunc="median")
          .round(0).astype(int).to_string())

    # truncation check on the markets re-fetched in halves
    big, added = per[per >= RECHECK_ROWS].index, []
    for t in big:
        whole = json.loads((RAW / "kalshi_1m" / "hist" / f"{t}.json").read_text(encoding="utf-8"))["candlesticks"]
        added.append(per[t] - len(whole))
    print(f"\n== markets with >= {RECHECK_ROWS} rows: {len(big)}; rows the half-window requests added beyond the "
          f"whole-life request: max {max(added) if added else 0}, total {sum(added)}")
    if added:
        print(f"  whole-life rows in those markets: max {max(per[t] - a for t, a in zip(big, added))}")

    print("\n== book state per candle (counts only): share bid_close = 0 "
          f"{(c['bid_close'] <= 0).mean():.3f}; ask_close = 1 {(c['ask_close'] >= 1).mean():.3f}; "
          f"two-sided (bid > 0 & ask < 1) {((c['bid_close'] > 0) & (c['ask_close'] < 1)).mean():.3f}; "
          f"no trade {c['price_close'].isna().mean():.3f}")

    print("\n== activity: candle rows per local hour of day, by city (share of that city's rows)")
    hrs = pd.concat([g["end_period_ts"].dt.tz_convert(CITIES[city]["tz"]).dt.hour.rename(city).to_frame()
                     .assign(city=city).rename(columns={city: "hour"}) for city, g in c.groupby("city")])
    t = pd.crosstab(hrs["city"], hrs["hour"], normalize="index") * 100
    print(t.round(1).to_string())

    print("\n== activity by NBS cycle window [R − 60, R + 180), R = cycle + 1:08 (UTC; candle counts only)")
    tod = c["end_period_ts"].dt.hour * 60 + c["end_period_ts"].dt.minute
    rows = []
    n_market_days = c.groupby("ticker")["end_period_ts"].agg(lambda s: s.dt.normalize().nunique()).sum()
    for name, h in CYCLES.items():
        lo = h * 60 + 68 - 60
        inwin = (tod >= lo) & (tod < lo + 240)
        w = c[inwin]
        key = w["ticker"] + w["end_period_ts"].dt.date.astype(str)
        local = {city: (pd.Timestamp("2025-01-15") + pd.Timedelta(minutes=h * 60 + 68)).tz_localize("UTC")
                 .tz_convert(CITIES[city]["tz"]).strftime("%H:%M") for city in CITIES}
        rows.append({"cycle": name, "R (UTC)": f"{h + 1:02d}:08", "R local Jan (NY/CHI/MIA)": "/".join(local.values()),
                     "candles": len(w), "share of all": len(w) / len(c), "market-days with >=1 candle": key.nunique(),
                     "mean candles per active market-day": len(w) / max(key.nunique(), 1),
                     "two-sided share": ((w["bid_close"] > 0) & (w["ask_close"] < 1)).mean()})
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"  (market-days with any candle overall: {n_market_days:,})")


if __name__ == "__main__":
    main()
