"""Phase 2b: Kalshi market catalog (metadata only, no candles) for NY / Chicago / Miami daily highs.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/fetch_kalshi_catalog.py

Pages /historical/markets and live /markets by series_ticker (limit 1000, cursor). Raw pages are cached
under data/raw/kalshi/catalog/ (rerun = no refetch). Writes data/clean/kalshi_markets.parquet and
data/clean/kalshi_rules.parquet. Uses no prices; `result` is stored but not analysed here.
"""
import hashlib
import json
import re
from datetime import date, datetime

import pandas as pd

from common import CLEAN, KALSHI, RAW, Fetcher

SERIES = {  # series_ticker -> city
    "KXHIGHNY": "NY", "KXHIGHCHI": "CHI", "KXHIGHMIA": "MIA",
    "HIGHNY": "NY", "HIGHCHI": "CHI", "HIGHMIA": "MIA", "NHIGH": "NY", "CHIHIGH": "CHI",
}
ENDPOINTS = {"hist": f"{KALSHI}/historical/markets", "live": f"{KALSHI}/markets"}
CACHE = RAW / "kalshi" / "catalog"
LEGACY_TEST_DATE = "23AUG10"

pd.set_option("display.width", 220)


def page_all(f, ep, series):
    """All markets of one series from one endpoint. Page n is cached as <ep>_<series>_p<n>.json."""
    out, cursor, n = [], None, 0
    while True:
        params = {"series_ticker": series, "limit": 1000}
        if cursor:
            params["cursor"] = cursor
        text = f.get(ENDPOINTS[ep], params, CACHE / f"{ep}_{series}_p{n:04d}.json")
        if text is None:
            break
        d = json.loads(text)
        out += d.get("markets") or []
        cursor, n = d.get("cursor"), n + 1
        if not cursor or not d.get("markets"):
            break
    return out, n


def parse_date(event_ticker):
    m = re.search(r"-(\d{2}[A-Z]{3}\d{2})(?:-|$)", event_ticker or "")
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1).title(), "%y%b%d").date()
    except ValueError:
        return None


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def legacy_probe(f, series):
    ev = f"{series}-{LEGACY_TEST_DATE}"
    t1 = f.get(f"{KALSHI}/events/{ev}", None, CACHE / f"probe_event_{ev}.json", quiet_codes=(404,))
    t2 = f.get(ENDPOINTS["hist"], {"event_ticker": ev, "limit": 100}, CACHE / f"probe_histmk_{ev}.json")
    n_ev_mk = len(json.loads(t1).get("markets") or []) if t1 else None
    n_hist = len(json.loads(t2).get("markets") or []) if t2 else None
    print(f"    {ev}: /events -> {'found' if t1 else 'not found'} (markets {n_ev_mk}); "
          f"/historical/markets?event_ticker -> {n_hist} markets")


def main():
    f = Fetcher("kalshi")
    rows, rules, pages = [], {}, []
    for series, city in SERIES.items():
        for ep in ENDPOINTS:
            mk, n_pages = page_all(f, ep, series)
            pages.append({"series": series, "endpoint": ep, "pages": n_pages, "markets": len(mk)})
            for m in mk:
                rp = m.get("rules_primary") or ""
                h = hashlib.sha1(rp.encode("utf-8")).hexdigest()[:12]
                rules.setdefault(h, {"rules_hash": h, "series": series, "rules_primary": rp})
                rows.append({
                    "series": series, "source": ep, "event_ticker": m.get("event_ticker"),
                    "ticker": m.get("ticker"), "city": city, "target_date": parse_date(m.get("event_ticker")),
                    "strike_type": m.get("strike_type"), "floor_strike": num(m.get("floor_strike")),
                    "cap_strike": num(m.get("cap_strike")), "result": m.get("result"),
                    "expiration_value": num(m.get("expiration_value")), "status": m.get("status"),
                    "open_time": m.get("open_time"), "close_time": m.get("close_time"),
                    "volume": num(m.get("volume_fp", m.get("volume"))),
                    "open_interest": num(m.get("open_interest_fp", m.get("open_interest"))),
                    "rules_hash": h,
                })
    f.retry_failures()
    print("\n== pages fetched per series x endpoint")
    print(pd.DataFrame(pages).to_string(index=False))

    empty = [s for s in SERIES if not any(r["series"] == s for r in rows)]
    if empty:
        print(f"\n== legacy check: series with no markets on either endpoint: {empty}")
        for s in empty:
            legacy_probe(f, s)

    df = pd.DataFrame(rows)
    if df.empty:
        print("no markets at all"); f.summary(); return
    n_dup = df.duplicated("ticker").sum()
    df = df.sort_values("source").drop_duplicates("ticker", keep="first")  # 'hist' before 'live'
    for c in ("open_time", "close_time"):
        df[c] = pd.to_datetime(df[c], utc=True, format="ISO8601")
    df["target_date"] = pd.to_datetime(df["target_date"])
    df["year"] = df["target_date"].dt.year
    print(f"\n  markets: {len(df):,} (dropped {n_dup} duplicate tickers across endpoints); "
          f"unparsed target_date: {df['target_date'].isna().sum()}")

    CLEAN.mkdir(parents=True, exist_ok=True)
    df.drop(columns="year").to_parquet(CLEAN / "kalshi_markets.parquet", index=False)
    pd.DataFrame(list(rules.values())).to_parquet(CLEAN / "kalshi_rules.parquet", index=False)

    print("\n== markets by series x year")
    print(df.pivot_table(index="series", columns="year", values="ticker", aggfunc="count", fill_value=0).to_string())
    print("\n== events by series x year")
    print(df.pivot_table(index="series", columns="year", values="event_ticker", aggfunc="nunique", fill_value=0).to_string())
    print("\n== source endpoint by series")
    print(df.groupby(["series", "source"]).size().unstack(fill_value=0).to_string())

    print("\n== first / last target_date per city")
    print(df.groupby("city")["target_date"].agg(["min", "max", "nunique"]).to_string())

    ev = df.groupby(["series", "event_ticker"]).size().rename("n_brackets").reset_index()
    print("\n== brackets per event (count of events)")
    print(ev.pivot_table(index="series", columns="n_brackets", values="event_ticker", aggfunc="count", fill_value=0).to_string())

    btw = df[df["strike_type"] == "between"].copy()
    btw["width"] = btw["cap_strike"] - btw["floor_strike"]
    btw["quarter"] = btw["target_date"].dt.to_period("Q").astype(str)
    print("\n== 'between' bracket width (cap - floor) by quarter (count of markets)")
    print(btw.pivot_table(index="quarter", columns="width", values="ticker", aggfunc="count", fill_value=0).to_string())
    print("\n== strike_type counts by series")
    print(df.groupby(["series", "strike_type"]).size().unstack(fill_value=0).to_string())

    print("\n== dates with no event, per city per year (between that city's first and last date, capped at today)")
    miss = []
    today = pd.Timestamp(date.today())
    for city, g in df.groupby("city"):
        have = set(g["target_date"].dropna())
        rng = pd.date_range(min(have), min(max(have), today), freq="D")
        for d in rng:
            if d not in have:
                miss.append({"city": city, "year": d.year, "date": d.date()})
    m = pd.DataFrame(miss)
    if len(m):
        print(m.groupby(["city", "year"]).size().unstack(fill_value=0).to_string())
        print("  first 20 missing dates:", [str(x) for x in m["date"].head(20)])
    else:
        print("  none")
    f.summary()


if __name__ == "__main__":
    main()
