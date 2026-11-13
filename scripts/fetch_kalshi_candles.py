"""Phase 2f: hourly (60-min) candles for every catalog market with target_date >= Start (incl. holdout).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/fetch_kalshi_candles.py        # estimate
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/fetch_kalshi_candles.py --go   # fetch

Markets in the historical archive (catalog source 'hist'): GET /historical/markets/{ticker}/candlesticks,
one request per market. Live markets: GET /markets/candlesticks batch (<= 100 tickers, <= 10,000 candles per
request). If a live request misses a market, it is retried on the historical endpoint. Only markets whose
close_time has passed are fetched (still-open markets would cache incomplete candles).
Window: open_time .. close_time, period_interval=60. Both schemas are normalised into one table:
data/clean/candles_1h.parquet (ticker, end_period_ts UTC, bid_/ask_ open/high/low/close, price_close, volume,
open_interest). Raw responses cached under data/raw/kalshi/candles_1h/. No analysis of prices here.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone

import pandas as pd

from common import CLEAN, KALSHI, MIN_GAP_S, RAW, Fetcher, estimate

START = pd.Timestamp("2023-05-11")
CACHE = RAW / "kalshi" / "candles_1h"
BATCH = 100
HIST_BYTES, LIVE_BYTES_PER_MKT = 13_000, 13_000  # from the probe: ~12.8 KB for 38 hourly candles

pd.set_option("display.width", 220)


def ts(x):
    return int(pd.Timestamp(x).timestamp())


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def ohlc(sub, k):
    sub = sub or {}
    return num(sub.get(k, sub.get(f"{k}_dollars")))


def normalise(ticker, candles):
    out = []
    for c in candles or []:
        price = c.get("price") or {}
        out.append({
            "ticker": ticker, "end_period_ts": c.get("end_period_ts"),
            **{f"bid_{k}": ohlc(c.get("yes_bid"), k) for k in ("open", "high", "low", "close")},
            **{f"ask_{k}": ohlc(c.get("yes_ask"), k) for k in ("open", "high", "low", "close")},
            "price_close": num(price.get("close", price.get("close_dollars"))),
            "volume": num(c.get("volume", c.get("volume_fp"))),
            "open_interest": num(c.get("open_interest", c.get("open_interest_fp"))),
        })
    return out


MAX_CANDLES = 9_000  # API cap is 10,000 across all markets of one batch request, counted over the union window


def live_batches(live):
    """Greedy batches in target_date order: the API counts candles over the union window for every ticker."""
    batches, cur, lo, hi = [], [], None, None
    for r in live.sort_values(["target_date", "ticker"]).itertuples():
        nlo = r.open_time if lo is None else min(lo, r.open_time)
        nhi = r.close_time if hi is None else max(hi, r.close_time)
        hours = (nhi - nlo).total_seconds() / 3600 + 1
        if cur and (len(cur) + 1 > BATCH or (len(cur) + 1) * hours > MAX_CANDLES):
            batches.append(cur)
            cur, nlo, nhi = [], r.open_time, r.close_time
        cur.append(r.ticker)
        lo, hi = nlo, nhi
    if cur:
        batches.append(cur)
    return batches


def load_markets():
    mk = pd.read_parquet(CLEAN / "kalshi_markets.parquet")
    mk = mk[mk["target_date"] >= START].copy()
    now = pd.Timestamp(datetime.now(timezone.utc))
    still_open = mk["close_time"] > now
    return mk[~still_open].sort_values("ticker"), mk[still_open]


def plan():
    mk, open_mk = load_markets()
    hist = mk[mk["source"] == "hist"]
    live = mk[mk["source"] == "live"]
    hours = ((mk["close_time"] - mk["open_time"]).dt.total_seconds() / 3600)
    n_batches = len(live_batches(live))
    print(f"  markets with target_date >= {START.date()}: {len(mk) + len(open_mk):,} "
          f"({len(open_mk)} still open -> skipped)")
    print(f"  historical endpoint: {len(hist):,} markets -> {len(hist):,} requests")
    print(f"  live batch endpoint: {len(live):,} markets -> {n_batches} requests "
          f"(batched by target date, <= {MAX_CANDLES:,} candles over the union window)")
    print(f"  open->close hours per market: median {hours.median():.0f}, max {hours.max():.0f}")
    print(f"  holdout (target_date >= 2025-11-01): {(mk['target_date'] >= '2025-11-01').sum():,} markets")
    n = len(hist) + n_batches
    estimate(n, "(spacing only)")
    print(f"  realistic runtime incl. server time (~0.15-0.5 s/request): "
          f"{n * (MIN_GAP_S + 0.15) / 60:.0f}-{n * (MIN_GAP_S + 0.5) / 60:.0f} min")
    print(f"  disk (raw JSON cache): ~{(len(hist) * HIST_BYTES + len(live) * LIVE_BYTES_PER_MKT) / 1e6:.0f} MB; "
          f"parquet much smaller")
    return mk, hist, live


def main():
    mk, hist, live = plan()
    if "--go" not in sys.argv:
        print("  estimate only; rerun with --go to fetch (add --limit N for a pilot: N hist markets + 1 live batch)")
        return
    pilot = "--pilot" in sys.argv
    if pilot:
        # 40 historical markets stratified by city x year (2023..2026), incl. holdout dates; 10 live markets
        hist = hist.assign(y=hist["target_date"].dt.year)
        hist = (hist.groupby(["city", "y"], group_keys=False)[hist.columns]
                .apply(lambda g: g.sample(min(len(g), 3), random_state=0)))
        extra = mk[(mk["source"] == "hist") & (mk["target_date"] >= "2025-11-01") & ~mk["ticker"].isin(hist["ticker"])]
        hist = pd.concat([hist.drop(columns="y"), extra.sample(40 - len(hist), random_state=0)])
        live = live.groupby("city", group_keys=False)[live.columns].apply(
            lambda g: g.sample(min(len(g), 4), random_state=0)).head(10)
        mk = pd.concat([hist, live])
        print(f"  PILOT: {len(hist)} historical + {len(live)} live markets")
        print(mk.groupby(["city", mk["target_date"].dt.year, "source"]).size().unstack(fill_value=0).to_string())
        print(f"  holdout markets in pilot: {(mk['target_date'] >= '2025-11-01').sum()}")
    stop_after = int(sys.argv[sys.argv.index("--stop-after") + 1]) if "--stop-after" in sys.argv else None
    f = Fetcher("kalshi")
    t0 = datetime.now(timezone.utc)
    rows, missing = [], []

    def maybe_stop():
        if stop_after is not None and f.n_net >= stop_after:
            print(f"  SIMULATED INTERRUPT after {f.n_net} network requests ({f.n_cache} cached)")
            sys.exit(3)
    win = mk.set_index("ticker")[["open_time", "close_time"]]

    # live: batches of <= 100 tickers whose UNION window x n_tickers stays under the 10,000-candle cap
    for chunk in live_batches(live):
        key = hashlib.sha1(",".join(chunk).encode()).hexdigest()[:10]
        s = min(ts(win.at[t, "open_time"]) for t in chunk)
        e = max(ts(win.at[t, "close_time"]) for t in chunk)
        text = f.get(f"{KALSHI}/markets/candlesticks",
                     {"market_tickers": ",".join(chunk), "start_ts": s, "end_ts": e, "period_interval": 60},
                     CACHE / "live" / f"batch_{key}.json")
        got = {}
        if text:
            for m in json.loads(text).get("markets") or []:
                got[m.get("market_ticker")] = m.get("candlesticks") or []
        for t in chunk:
            if got.get(t):
                o, c = ts(win.at[t, "open_time"]), ts(win.at[t, "close_time"])
                rows += [dict(r, src="live") for r in normalise(t, got[t]) if o <= r["end_period_ts"] <= c + 3600]
            else:
                missing.append(t)
        maybe_stop()
    print(f"  live batches done; {len(missing)} live markets without candles -> try historical endpoint")

    # historical: one request per market (+ live misses)
    for t in list(hist["ticker"]) + missing:
        text = f.get(f"{KALSHI}/historical/markets/{t}/candlesticks",
                     {"start_ts": ts(win.at[t, "open_time"]), "end_ts": ts(win.at[t, "close_time"]),
                      "period_interval": 60},
                     CACHE / "hist" / f"{t}.json", quiet_codes=(404,))
        if text:
            rows += [dict(r, src="hist") for r in normalise(t, json.loads(text).get("candlesticks"))]
        maybe_stop()
    f.retry_failures()
    secs = (datetime.now(timezone.utc) - t0).total_seconds()
    f.summary()
    print(f"  elapsed {secs:.1f} s; network requests/s = {f.n_net / secs if secs else 0:.2f}; "
          f"failures logged: {[(str(x[2].name), x[3]) for x in f.failures]}")

    df = pd.DataFrame(rows).drop_duplicates(["ticker", "end_period_ts"])
    df["end_period_ts"] = pd.to_datetime(df["end_period_ts"], unit="s", utc=True)
    df = df.sort_values(["ticker", "end_period_ts"])
    if pilot:
        cols = ["ticker", "end_period_ts", "bid_open", "bid_high", "bid_low", "bid_close", "ask_open", "ask_high",
                "ask_low", "ask_close", "price_close", "volume", "open_interest"]
        for s in ("hist", "live"):
            print(f"\n  sample rows, {s} schema after normalisation:")
            print(df[df["src"] == s][cols].sample(3, random_state=1).to_string(index=False))
        pc = [c for c in cols if c.startswith(("bid_", "ask_")) or c == "price_close"]
        print(f"  dtypes: {sorted(set(str(t) for t in df[cols].dtypes))}; price range "
              f"[{df[pc].min().min():.4f}, {df[pc].max().max():.4f}]; tz {df['end_period_ts'].dt.tz}")
    df = df.drop(columns="src")
    out = CLEAN / ("candles_1h_pilot.parquet" if pilot else "candles_1h.parquet")
    df.to_parquet(out, index=False)
    print(f"\n  {out.name}: {len(df):,} rows, {df['ticker'].nunique():,} markets")

    per = df.groupby("ticker").size()
    print("  rows per market: min {} / median {:.0f} / max {}".format(per.min(), per.median(), per.max()))
    print(per.describe().round(1).to_string() if pilot else "")
    print(f"  share of hours with null bid: {df['bid_close'].isna().mean():.4f}; null ask: "
          f"{df['ask_close'].isna().mean():.4f}; null price_close (no trade): {df['price_close'].isna().mean():.4f}")
    zero = sorted(set(mk["ticker"]) - set(df["ticker"]))
    print(f"  markets with zero candles: {len(zero)}", zero[:20])
    y = mk.set_index("ticker")["target_date"].dt.year
    print("  markets with candles by target year:", df.groupby(df["ticker"].map(y))["ticker"].nunique().to_dict())


if __name__ == "__main__":
    main()
