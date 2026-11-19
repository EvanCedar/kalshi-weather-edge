"""Phase 6b/6c: 1-minute candles for Aim 3 (markets of events with target_date 2025-01-01..2025-10-31 only).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/fetch_kalshi_candles_1m.py           # estimate
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/fetch_kalshi_candles_1m.py --pilot   # 6b pilot
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/fetch_kalshi_candles_1m.py --go      # 6c full

All 2025 markets settled before the historical cutoff, so they are served by
GET /historical/markets/{ticker}/candlesticks (one market per request; no batching for historical markets).
Whole-life request: open_time .. close_time, period_interval = 1. The pilot also fetches each market in two halves
and checks that the whole-life response equals the union of the halves (no per-request truncation).
Raw responses cached under data/raw/kalshi_1m/ (resumable: a cached request is never sent again).
Output (--go): data/clean/candles_1m.parquet. Holdout (target_date >= 2025-11-01) is never selected.
Prints counts and activity only; no prices and no price changes.
"""
import json
import sys
from datetime import datetime, timezone

import pandas as pd

from common import CITIES, CLEAN, KALSHI, MIN_GAP_S, RAW, Fetcher, estimate
from fetch_kalshi_candles import normalise, ts

W_START, W_END, HOLDOUT = pd.Timestamp("2025-01-01"), pd.Timestamp("2025-10-31"), pd.Timestamp("2025-11-01")
CACHE = RAW / "kalshi_1m"
RECHECK_ROWS = 2000  # pilot: whole-life == union of halves up to 1,639 rows; above 2,000 also fetch the halves

pd.set_option("display.width", 220)


def load_markets():
    mk = pd.read_parquet(CLEAN / "kalshi_markets.parquet")
    mk = mk[mk["target_date"].between(W_START, W_END)].copy()
    assert (mk["target_date"] < HOLDOUT).all()
    snap = pd.read_parquet(CLEAN / "market_snapshots.parquet", columns=["ticker", "event_ticker"],
                           filters=[("target_date", "<", HOLDOUT)])
    mk = mk[mk["event_ticker"].isin(snap["event_ticker"].unique())]  # kept events only (duplicate rule)
    return mk.sort_values("ticker").reset_index(drop=True)


def fetch(f, t, o, c, suffix=""):
    text = f.get(f"{KALSHI}/historical/markets/{t}/candlesticks",
                 {"start_ts": o, "end_ts": c, "period_interval": 1},
                 CACHE / "hist" / f"{t}{suffix}.json", quiet_codes=(404,))
    return normalise(t, json.loads(text).get("candlesticks")) if text else None


def pick_pilot(mk):
    """12 markets: 4 per city, spread over months, half cheap and half mid-priced at L28 (market-side only)."""
    s = pd.read_parquet(CLEAN / "market_snapshots.parquet", columns=["ticker", "decision_time", "price", "valid"],
                        filters=[("target_date", "<", HOLDOUT)])
    s = s[(s["decision_time"] == "L28") & s["valid"]].set_index("ticker")["price"]
    m = mk.assign(price=mk["ticker"].map(s)).dropna(subset=["price"])
    m["kind"] = pd.cut(m["price"], [0, 0.10, 0.30, 0.70, 1.01], right=False, labels=["cheap", "x", "mid", "y"])
    m = m[m["kind"].isin(["cheap", "mid"])]
    out = []
    months = {"NY": [1, 4, 7, 10], "CHI": [2, 5, 8, 9], "MIA": [3, 6, 8, 10]}
    for city, ms in months.items():
        for i, mo in enumerate(ms):
            kind = "cheap" if i % 2 == 0 else "mid"
            g = m[(m["city"] == city) & (m["target_date"].dt.month == mo) & (m["kind"] == kind)]
            out.append(g.sample(1, random_state=5424 + i))
    return pd.concat(out)[["ticker", "city", "target_date", "kind", "open_time", "close_time"]]


def activity(df, mk):
    """Candle rows per local hour of day (city time zone)."""
    tz = mk.set_index("ticker")["city"].map(lambda c: CITIES[c]["tz"])
    hrs = []
    for t, g in df.groupby("ticker"):
        hrs.append(g["end_period_ts"].dt.tz_convert(tz[t]).dt.hour)
    return pd.concat(hrs).value_counts().reindex(range(24), fill_value=0)


def pilot(mk):
    p = pick_pilot(mk)
    print(f"== 6b pilot: {len(p)} markets (dev 2025, kept events)")
    print(p.assign(hours=((p["close_time"] - p["open_time"]).dt.total_seconds() / 3600).round(1))
          .drop(columns=["open_time", "close_time"]).to_string(index=False))
    f = Fetcher("kalshi_1m")
    rows, check = [], []
    for r in p.itertuples():
        o, c = ts(r.open_time), ts(r.close_time)
        whole = fetch(f, r.ticker, o, c)
        mid = (o + c) // 2
        h1, h2 = fetch(f, r.ticker, o, mid, "_h1"), fetch(f, r.ticker, mid + 1, c, "_h2")
        wts = {x["end_period_ts"] for x in whole or []}
        uts = {x["end_period_ts"] for x in (h1 or []) + (h2 or [])}
        minutes = (c - o) // 60
        check.append({"ticker": r.ticker, "whole_rows": len(wts), "halves_union": len(uts), "equal": wts == uts,
                      "life_minutes": minutes, "share_minutes_with_candle": round(len(wts) / minutes, 3),
                      "first_vs_open_min": (min(wts) - o) / 60 if wts else None,
                      "last_vs_close_min": (c - max(wts)) / 60 if wts else None})
        rows += whole or []
    f.summary()
    ck = pd.DataFrame(check)
    print("\n== whole-life request vs union of two half-window requests (truncation check)")
    print(ck.to_string(index=False))
    print(f"  max rows returned by one request: {ck['whole_rows'].max():,}; whole == union for all: {ck['equal'].all()}")
    df = pd.DataFrame(rows).drop_duplicates(["ticker", "end_period_ts"])
    df["end_period_ts"] = pd.to_datetime(df["end_period_ts"], unit="s", utc=True)
    print(f"\n== rows per market: {df.groupby('ticker').size().describe().round(1).to_dict()}")
    print(f"  columns after normalisation: {list(df.columns)}")
    print(f"  share of candles with bid_close = 0: {(df['bid_close'] <= 0).mean():.3f}; ask_close = 1: "
          f"{(df['ask_close'] >= 1).mean():.3f}; no trade (price_close null): {df['price_close'].isna().mean():.3f}")
    act = activity(df, mk)
    print("\n== candle rows per local hour of day (all 12 pilot markets)")
    print(act.to_frame("rows").T.to_string())
    size = sum((CACHE / "hist" / f"{t}.json").stat().st_size for t in p["ticker"])
    plan(mk, size / len(p))


def plan(mk, bytes_per_market=None):
    n = len(mk)
    print(f"\n== full fetch estimate: markets with target_date {W_START.date()}..{W_END.date()} (kept events): {n:,}")
    print(mk.groupby(["city", mk["target_date"].dt.month]).size().unstack(fill_value=0).to_string())
    estimate(n, "(one whole-life request per market)")
    print(f"  realistic runtime incl. server time (~0.15-0.5 s/request): "
          f"{n * (MIN_GAP_S + 0.15) / 60:.0f}-{n * (MIN_GAP_S + 0.5) / 60:.0f} min")
    if bytes_per_market:
        print(f"  raw cache ~{bytes_per_market / 1e3:.0f} KB/market -> ~{n * bytes_per_market / 1e6:.0f} MB")


def full(mk):
    f = Fetcher("kalshi_1m")
    t0 = datetime.now(timezone.utc)
    rows, empty, rechecked = [], [], 0
    for r in mk.itertuples():
        o, c = ts(r.open_time), ts(r.close_time)
        got = fetch(f, r.ticker, o, c)
        if got and len(got) >= RECHECK_ROWS:  # unknown per-request cap above 1,639 rows: union with two halves
            mid = (o + c) // 2
            got = got + (fetch(f, r.ticker, o, mid, "_h1") or []) + (fetch(f, r.ticker, mid + 1, c, "_h2") or [])
            rechecked += 1
        if got:
            rows.append(pd.DataFrame(got))  # one small frame per market (dict lists for ~4M rows would use GBs)
        else:
            empty.append(r.ticker)
    f.retry_failures()
    secs = (datetime.now(timezone.utc) - t0).total_seconds()
    f.summary()
    print(f"  elapsed {secs / 60:.1f} min; failures: {len(f.failures)}; markets with no candles: {len(empty)}; "
          f"markets re-fetched in halves (>= {RECHECK_ROWS} rows): {rechecked}")
    if empty:
        print(f"  no-candle markets (first 10): {empty[:10]}")
    df = pd.concat(rows, ignore_index=True).drop_duplicates(["ticker", "end_period_ts"])
    df["end_period_ts"] = pd.to_datetime(df["end_period_ts"], unit="s", utc=True)
    df = df.sort_values(["ticker", "end_period_ts"])
    df.to_parquet(CLEAN / "candles_1m.parquet", index=False)
    print(f"  candles_1m.parquet: {len(df):,} rows, {df['ticker'].nunique():,} markets")


def main():
    mk = load_markets()
    if "--pilot" in sys.argv:
        pilot(mk)
    elif "--go" in sys.argv:
        full(mk)
    else:
        plan(mk)
        print("  estimate only; --pilot for the 6b pilot, --go for the full fetch")


if __name__ == "__main__":
    main()
