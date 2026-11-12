"""Phase 2d: IEM CLI daily highs (labels) for KNYC / KMDW / KMIA + label-vs-label QA against Kalshi.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/fetch_iem_cli.py

One request per station-year (2023..2026 = 12 requests), cached under data/raw/iem_cli/.
Writes data/clean/cli_highs.parquet. QA compares two LABEL sources only (CLI high vs Kalshi expiration_value),
which is allowed on all dates including holdout. No forecasts, no prices.
"""
import json

import pandas as pd

from common import CITIES, CLEAN, IEM, RAW, Fetcher

YEARS = range(2023, 2027)
START = pd.Timestamp("2023-05-11")
MIA_COND = (pd.Timestamp("2023-05-11"), pd.Timestamp("2025-04-25"))  # amendment item 2 window
TWC_CHANGE = pd.Timestamp("2026-08-14")  # amendment item 4

pd.set_option("display.width", 220)


def fetch():
    f = Fetcher("iem_cli")
    rows = []
    for city, info in CITIES.items():
        st = info["station"]
        for y in YEARS:
            text = f.get(f"{IEM}/json/cli.py", {"station": st, "year": y, "fmt": "json"},
                         RAW / "iem_cli" / f"{st}_{y}.json")
            if text is None:
                continue
            for r in json.loads(text).get("results") or []:
                rows.append({"station": st, "city": city, "date": r.get("valid"), "high": r.get("high"),
                             "high_time": r.get("high_time"), "product": r.get("product")})
    f.retry_failures()
    f.summary()
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    df["high"] = pd.to_numeric(df["high"], errors="coerce")  # 'M' (missing) -> NaN
    return df


def main():
    cli = fetch()
    dups = cli.duplicated(["station", "date"], keep=False)
    print(f"\n  CLI rows: {len(cli):,}; duplicate station-dates: {dups.sum()}; null high: {cli['high'].isna().sum()}")
    if dups.any():
        print(cli[dups].sort_values(["station", "date"]).head(10).to_string(index=False))
    # keep the latest product per station-date (product id starts with issue timestamp YYYYMMDDHHMM)
    cli = cli.sort_values("product").drop_duplicates(["station", "date"], keep="last").sort_values(["station", "date"])
    CLEAN.mkdir(parents=True, exist_ok=True)
    cli.to_parquet(CLEAN / "cli_highs.parquet", index=False)
    print("  rows per station x year:")
    print(cli.groupby(["station", cli["date"].dt.year]).size().unstack(fill_value=0).to_string())

    # ---- event-level Kalshi expiration_value
    mk = pd.read_parquet(CLEAN / "kalshi_markets.parquet")
    mk = mk[mk["target_date"] >= pd.Timestamp("2023-01-01")]
    ev = mk.groupby(["city", "event_ticker", "target_date"]).agg(
        exp_n=("expiration_value", lambda s: s.dropna().nunique()),
        exp=("expiration_value", lambda s: s.dropna().iloc[0] if s.notna().any() else float("nan"))).reset_index()
    print(f"\n  events since 2023-01-01: {len(ev):,}; events with >1 distinct expiration_value: {(ev['exp_n'] > 1).sum()}; "
          f"no expiration_value (open, or finalized with the field empty): {ev['exp'].isna().sum()}")
    j = ev.merge(cli[["city", "date", "high", "high_time", "product"]], left_on=["city", "target_date"],
                 right_on=["city", "date"], how="left")
    settled = j[j["exp"].notna()].copy()
    settled["has_cli"] = settled["high"].notna()
    settled["agree"] = settled["has_cli"] & (settled["high"] == settled["exp"])
    settled["year"] = settled["target_date"].dt.year

    print("\n== agreement CLI high == expiration_value, by city x year (settled events with a CLI value)")
    t = settled[settled["has_cli"]].groupby(["city", "year"]).agg(n=("agree", "size"), agree=("agree", "sum"))
    t["rate"] = (t["agree"] / t["n"]).round(4)
    print(t.to_string())

    def window(name, mask):
        w = settled[mask & settled["has_cli"]]
        print(f"\n== {name}: {len(w)} dates with CLI; agree {w['agree'].sum()} ({w['agree'].mean():.4%}); "
              f"settled events lacking CLI: {(mask & ~settled['has_cli']).sum()}")
        return w["agree"].mean() if len(w) else float("nan")

    r_mia = window("AMENDMENT item 2 check: MIA 2023-05-11..2025-04-25 ('Miami, FL' wording)",
                   (settled["city"] == "MIA") & settled["target_date"].between(*MIA_COND))
    print(f"   -> item 2 {'PASSES' if r_mia >= 0.99 else 'FAILS'} (threshold 99%); "
          f"Start = {'2023-05-11' if r_mia >= 0.99 else '2025-04-26 (fallback)'}")
    for city in CITIES:
        window(f"AMENDMENT item 4 check: {city} from 2026-08-14 (The Weather Company wording)",
               (settled["city"] == city) & (settled["target_date"] >= TWC_CHANGE))
    r_twc = window("AMENDMENT item 4 check: all cities from 2026-08-14", settled["target_date"] >= TWC_CHANGE)
    print(f"   -> item 4: {'no split needed' if r_twc >= 0.99 else 'agreement < 99% -> holdout reported split at 2026-08-14'}")

    print("\n== every disagreement (settled events with a CLI value)")
    d = settled[settled["has_cli"] & ~settled["agree"]]
    print(d[["city", "target_date", "event_ticker", "exp", "high", "high_time", "product"]].to_string(index=False)
          if len(d) else "  none")
    print("\n== settled events with no CLI value")
    nc = settled[~settled["has_cli"]]
    print(nc[["city", "target_date", "event_ticker", "exp"]].to_string(index=False) if len(nc) else "  none")

    # ---- second check: CLI high inside the winning ('yes') bracket. Covers finalized events whose
    # expiration_value is empty. Strikes are filled from the ticker (amendment item 1).
    from start_date import fill_from_ticker
    mkf = fill_from_ticker(mk)
    win = mkf[mkf["result"] == "yes"].copy()
    win["lo"] = win["floor_strike"].where(win["strike_type"] == "between", win["floor_strike"] + 1)  # greater: > floor
    win.loc[win["strike_type"] == "less", "lo"] = -999
    win["hi"] = win["cap_strike"].where(win["strike_type"] == "between", win["cap_strike"] - 1)  # less: < cap
    win.loc[win["strike_type"] == "greater", "hi"] = 999
    nwin = win.groupby("event_ticker").size()
    print(f"\n== winning-bracket check: events with exactly one 'yes' bracket: {(nwin == 1).sum():,}; "
          f"with >1: {(nwin > 1).sum()}")
    w = win[win["event_ticker"].isin(nwin[nwin == 1].index)].merge(
        cli[["city", "date", "high"]], left_on=["city", "target_date"], right_on=["city", "date"], how="inner")
    w = w[w["high"].notna()]
    w["inside"] = (w["high"] >= w["lo"]) & (w["high"] <= w["hi"])
    no_exp = w["event_ticker"].isin(ev.loc[ev["exp"].isna(), "event_ticker"])
    w["year"] = w["target_date"].dt.year
    print("  CLI high inside winning bracket, by city x year:")
    t2 = w.groupby(["city", "year"]).agg(n=("inside", "size"), inside=("inside", "sum"))
    t2["rate"] = (t2["inside"] / t2["n"]).round(4)
    print(t2.to_string())
    print(f"  subset with empty expiration_value: {no_exp.sum()} events; inside {w.loc[no_exp, 'inside'].sum()} "
          f"({w.loc[no_exp, 'inside'].mean():.4%})")
    bad = w[~w["inside"]]
    print("  outside-bracket events:")
    print(bad[["city", "target_date", "ticker", "strike_type", "lo", "hi", "high"]].to_string(index=False)
          if len(bad) else "  none")


if __name__ == "__main__":
    main()
