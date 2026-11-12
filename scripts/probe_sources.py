"""Phase 1d: one-day probe of every data source (NYC, target date 2026-08-10).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/probe_sources.py

Saves every raw response to data/raw/probe/ and prints what each source returns.
No forecast-vs-label metric is computed (2026-08-10 is a holdout date; we only check that sources work).
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

import pandas as pd

KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
IEM = "https://mesonet.agron.iastate.edu"
UA = "kalshi-weather-edge research script"
OUT = Path(__file__).resolve().parents[1] / "data" / "raw" / "probe"
TARGET = "2026-08-10"
EVENT = "KXHIGHNY-26AUG10"
SERIES = "KXHIGHNY"
ET = "America/New_York"
MIN_GAP_S = 0.26  # <= ~4 requests/s

pd.set_option("display.width", 200)
_last_call = 0.0
notes = []  # collected for the final summary


def get(url, params=None, name=None, ext="json"):
    """GET with polite spacing + retries; saves raw body to data/raw/probe/<name>.<ext>. Returns (status, text)."""
    global _last_call
    if params:
        url = url + "?" + urllib.parse.urlencode(params, doseq=True)
    for attempt in range(4):
        wait = MIN_GAP_S - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                status, text = r.status, r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode("utf-8", errors="replace")
        except urllib.error.URLError as e:
            status, text = -1, str(e)
        if status in (429, 500, 502, 503, 504, -1) and attempt < 3:
            time.sleep(2 ** attempt)
            continue
        break
    if name:
        (OUT / f"{name}.{ext}").write_text(text, encoding="utf-8")
    print(f"  GET {url} -> {status} ({len(text):,} bytes)")
    return status, text


def jget(url, params=None, name=None):
    status, text = get(url, params, name)
    try:
        return status, json.loads(text)
    except json.JSONDecodeError:
        return status, None


def to_ts(iso):
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def ohlc(d, key):
    """Candle sub-field close: historical uses 'close', live uses 'close_dollars'."""
    sub = d.get(key) or {}
    return sub.get("close", sub.get("close_dollars"))


def section(title):
    print("\n" + "=" * 100 + f"\n{title}\n" + "=" * 100)


# ---------------------------------------------------------------- 1. Kalshi event + brackets
def kalshi_event():
    section("1. Kalshi: historical cutoff, event, brackets")
    _, cutoff = jget(f"{KALSHI}/historical/cutoff", name="kalshi_historical_cutoff")
    print("  cutoff:", json.dumps(cutoff))

    _, ev = jget(f"{KALSHI}/events/{EVENT}", name="kalshi_event_live")
    markets, source = [], None
    if ev and ev.get("markets"):
        markets, source = ev["markets"], "live /events"
    _, hist = jget(f"{KALSHI}/historical/markets", {"event_ticker": EVENT, "limit": 100}, name="kalshi_event_historical_markets")
    if not markets and hist and hist.get("markets"):
        markets, source = hist["markets"], "/historical/markets"
    if ev and ev.get("event"):
        e = ev["event"]
        print(f"  event: {e.get('event_ticker')} | series {e.get('series_ticker')} | {e.get('title')} | strike_date {e.get('strike_date')}")
    print(f"  markets found via: {source}  (live markets: {len((ev or {}).get('markets') or [])}, "
          f"historical markets: {len((hist or {}).get('markets') or [])})")
    notes.append(f"Kalshi event {EVENT}: {len(markets)} brackets via {source}")
    if not markets:
        print("  !! no markets found for", EVENT)
        return None, None

    cols = ["ticker", "strike_type", "floor_strike", "cap_strike", "result", "expiration_value",
            "status", "open_time", "close_time"]
    df = pd.DataFrame([{c: m.get(c) for c in cols} for m in markets])
    df = df.sort_values("floor_strike", na_position="first")
    print(df.to_string(index=False))

    winners = [m for m in markets if m.get("result") == "yes"]
    win = winners[0] if winners else None
    print(f"\n  winning bracket(s): {[m['ticker'] for m in winners]}")
    print("\n  rules_primary of", markets[0]["ticker"], ":\n   ", markets[0].get("rules_primary"))
    if markets[0].get("rules_secondary"):
        print("  rules_secondary:\n   ", markets[0].get("rules_secondary"))
    print("  'Central Park' in rules_primary:", "central park" in (markets[0].get("rules_primary") or "").lower())
    exp_vals = sorted({m.get("expiration_value") for m in markets})
    print("  expiration_value(s) across brackets:", exp_vals)
    return win, source


# ---------------------------------------------------------------- 2. Candlesticks
def kalshi_candles(win, source):
    section("2. Kalshi: candlesticks for the winning bracket")
    if not win:
        print("  skipped (no winning bracket)")
        return
    tk = win["ticker"]
    start, end = to_ts(win["open_time"]), to_ts(win["close_time"])
    historical = source == "/historical/markets"
    url = f"{KALSHI}/historical/markets/{tk}/candlesticks" if historical \
        else f"{KALSHI}/series/{SERIES}/markets/{tk}/candlesticks"
    print(f"  endpoint: {'historical' if historical else 'live'}; open {win['open_time']} -> close {win['close_time']}")

    _, c60 = jget(url, {"start_ts": start, "end_ts": end, "period_interval": 60}, name=f"kalshi_candles60_{tk}")
    candles = (c60 or {}).get("candlesticks") or []
    if candles:
        print("  first-candle keys:", list(candles[0].keys()))
    rows = [{
        "end_period_ts": c.get("end_period_ts"),
        "end_ET": pd.Timestamp(c.get("end_period_ts"), unit="s", tz="UTC").tz_convert(ET).strftime("%Y-%m-%d %H:%M"),
        "yes_bid_close": ohlc(c, "yes_bid"),
        "yes_ask_close": ohlc(c, "yes_ask"),
        "price_close": ohlc(c, "price"),
        "volume": c.get("volume", c.get("volume_fp")),
    } for c in candles]
    df = pd.DataFrame(rows)
    print(f"  60-min candles: {len(df)} rows")
    if len(df):
        print("  first 5:\n" + df.head(5).to_string(index=False))
        print("  last 5:\n" + df.tail(5).to_string(index=False))
    notes.append(f"60-min candles for {tk}: {len(df)} rows")

    # 1-minute candles over 2 hours: 10:00-12:00 ET on the target day (active trading window)
    s1 = int(pd.Timestamp(f"{TARGET} 10:00", tz=ET).timestamp())
    _, c1 = jget(url, {"start_ts": s1, "end_ts": s1 + 7200, "period_interval": 1}, name=f"kalshi_candles1_{tk}")
    n1 = len((c1 or {}).get("candlesticks") or [])
    print(f"  1-min candles {TARGET} 10:00-12:00 ET: {n1} rows (max possible 120; missing minutes = no candle emitted)")
    notes.append(f"1-min candles over 2 h: {n1} rows")


# ---------------------------------------------------------------- 3. Series discovery
CITY = re.compile(r"(NY|NYC|NEW YORK|CHI|CHICAGO|MIA|MIAMI)", re.I)
HIGH = re.compile(r"HIGH", re.I)


def event_date(event_ticker):
    m = re.search(r"-(\d{2}[A-Z]{3}\d{2})", event_ticker or "")
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1).title(), "%y%b%d").date()
    except ValueError:
        return None


def kalshi_series():
    section("3. Kalshi: series discovery (daily high, NY / Chicago / Miami)")
    _, s = jget(f"{KALSHI}/series", {"category": "Climate and Weather"}, name="kalshi_series_climate")
    series = (s or {}).get("series") or []
    if not series:
        print("  category filter returned nothing; fetching full /series list once")
        _, s = jget(f"{KALSHI}/series", name="kalshi_series_all")
        series = (s or {}).get("series") or []
    print(f"  series returned: {len(series)}")
    hits = [x for x in series
            if HIGH.search(x.get("ticker", "") + " " + x.get("title", ""))
            and CITY.search(x.get("ticker", "") + " " + x.get("title", ""))
            and "low" not in x.get("title", "").lower()]
    print(f"  daily-high candidates for NY/CHI/MIA: {len(hits)}")
    rows = []
    for x in hits[:15]:
        _, ev = jget(f"{KALSHI}/events", {"series_ticker": x["ticker"], "limit": 200},
                     name=f"kalshi_events_{x['ticker']}")
        evs = (ev or {}).get("events") or []
        dates = [d for d in (event_date(e.get("event_ticker")) for e in evs) if d]
        rows.append({
            "ticker": x["ticker"], "title": x.get("title"), "freq": x.get("frequency"),
            "n_events_page1": len(evs), "more_pages": bool((ev or {}).get("cursor")) and len(evs) == 200,
            "first_date_seen": min(dates) if dates else None, "last_date_seen": max(dates) if dates else None,
            "settlement_src": "; ".join(ss.get("name", "") for ss in (x.get("settlement_sources") or [])),
        })
    if rows:
        print(pd.DataFrame(rows).to_string(index=False))
    print("  (first/last dates are from page 1 of /events only; if more_pages is True they are partial)")
    notes.append(f"series candidates: {[r['ticker'] for r in rows]}")


# ---------------------------------------------------------------- 4. IEM CLI
def iem_cli(win):
    section("4. IEM CLI: KNYC official daily high")
    _, d = jget(f"{IEM}/json/cli.py", {"station": "KNYC", "year": 2026, "fmt": "json"}, name="iem_cli_KNYC_2026")
    recs = (d or {}).get("results") if isinstance(d, dict) else d
    recs = recs or []
    print(f"  records: {len(recs)}; top-level keys: {list(d.keys()) if isinstance(d, dict) else type(d).__name__}")
    if recs:
        print("  record keys:", list(recs[0].keys()))
    day = [r for r in recs if str(r.get("valid", "")).startswith(TARGET)]
    if day:
        r = day[0]
        keep = {k: r.get(k) for k in ("station", "valid", "high", "high_time", "high_normal", "low",
                                      "product", "name") if k in r}
        print("  ", keep)
        kv = win.get("expiration_value") if win else None
        print(f"  CLI high = {r.get('high')} | Kalshi expiration_value = {kv} | "
              f"match = {str(r.get('high')).strip() == str(kv).strip().split('.')[0] if kv else 'n/a'}")
        notes.append(f"CLI high {r.get('high')} vs Kalshi expiration_value {kv}")
    else:
        print(f"  !! no CLI record for {TARGET}")
        notes.append("CLI: no record for target date")


# ---------------------------------------------------------------- 5. IEM MOS
def iem_mos():
    section("5. IEM MOS: NBS and GFS (MAV) for KNYC, runs 2026-08-08 12Z .. 2026-08-10 12Z")
    lo, hi = pd.Timestamp(f"{TARGET} 00:00", tz="UTC"), pd.Timestamp("2026-08-11 12:00", tz="UTC")
    for model in ("NBS", "GFS"):
        _, text = get(f"{IEM}/cgi-bin/request/mos.py",
                      {"station": "KNYC", "model": model, "sts": "2026-08-08T12:00Z",
                       "ets": "2026-08-10T12:00Z", "format": "csv"},
                      name=f"iem_mos_{model}_KNYC", ext="csv")
        try:
            df = pd.read_csv(StringIO(text))
        except Exception as e:  # noqa: BLE001
            print(f"  {model}: could not parse CSV ({e}); first 300 chars:\n{text[:300]}")
            continue
        df.columns = [c.lower() for c in df.columns]
        print(f"\n  {model}: {len(df)} rows; columns: {list(df.columns)}")
        if "runtime" not in df.columns or "ftime" not in df.columns:
            print("  !! expected runtime/ftime columns not found")
            continue
        df["runtime"] = pd.to_datetime(df["runtime"], utc=True)
        df["ftime"] = pd.to_datetime(df["ftime"], utc=True)
        runs = sorted(df["runtime"].unique())
        print(f"  run times ({len(runs)}):", [pd.Timestamp(r).strftime("%m-%d %HZ") for r in runs])
        maxcols = [c for c in ("n_x", "txn", "xnd") if c in df.columns]
        win = df[(df["ftime"] >= lo) & (df["ftime"] <= hi)]
        win = win[win[maxcols].notna().any(axis=1)] if maxcols else win
        show = win[["runtime", "ftime"] + maxcols].copy()
        show["runtime"] = show["runtime"].dt.strftime("%m-%d %HZ")
        show["ftime"] = show["ftime"].dt.strftime("%m-%d %HZ")
        print(f"  max/min rows with ftime in [{TARGET} 00Z, 2026-08-11 12Z] (all runs):")
        print(show.to_string(index=False))
        notes.append(f"{model}: {len(runs)} runs; max/min fields {maxcols}")
    print("\n  Valid-period convention (NWS MOS, not stated by IEM): the daytime max is stamped at 00Z of the next day\n"
          "  and covers 7am-7pm LST; nighttime min stamped 12Z covers 7pm-8am LST. The CLI high is midnight-to-midnight LST.\n"
          "  Check which ftime above carries the larger (max) value to confirm the stamp.")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    win, source = kalshi_event()
    kalshi_candles(win, source)
    kalshi_series()
    iem_cli(win)
    iem_mos()
    section("Notes for summary")
    for n in notes:
        print(" -", n)
    print(f"\n  raw files saved: {len(list(OUT.iterdir()))} in {OUT}")
