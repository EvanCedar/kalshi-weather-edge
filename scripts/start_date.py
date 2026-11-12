"""Phase 2c: station check + mechanical application of the pre-registered start-date rule.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/start_date.py

Reads data/clean/kalshi_markets.parquet + kalshi_rules.parquet (no network). Uses only market structure and
rules text, never results or prices. The rule is applied twice:
  A = strike fields as stored (null strike -> structure fails)
  B = null strikes filled from the market ticker (-T59 tail, -B39.5 = 39-40) before testing
"""
import re

import pandas as pd

from common import CITIES, CLEAN

DEV_END = pd.Timestamp("2025-10-31")
HOLDOUT = pd.Timestamp("2025-11-01")
STATION_PAT = {"NY": "central park", "CHI": "midway", "MIA": "miami international"}
MONTHS = r"(January|February|March|April|May|June|July|August|September|October|November|December)"

pd.set_option("display.width", 220)
pd.set_option("display.max_colwidth", 400)


def template(text):
    """Strip the date and the numbers so rules texts differing only by day/strike group together."""
    t = re.sub(r"(January|February|March|April|May|June|July|August|September|October|November|December|"
               r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+\d{1,2}(st|nd|rd|th)?,?\s*\d{4},?",
               "<DATE>", text or "")
    t = re.sub(r"-?\d+(\.\d+)?", "<N>", t)
    return t


def fill_from_ticker(df):
    """Fill null strike_type/floor/cap from the ticker suffix. Tails: lower T -> less (cap), higher -> greater (floor)."""
    df = df.copy()
    df["filled"] = False
    suf = df["ticker"].str.extract(r"-([TB])(-?\d+(?:\.\d+)?)$")
    df["_kind"], df["_val"] = suf[0], suf[1].astype(float)
    null = df["strike_type"].isna()
    b = null & (df["_kind"] == "B")
    df.loc[b, ["strike_type", "floor_strike", "cap_strike", "filled"]] = \
        ["between", None, None, True]
    df.loc[b, "floor_strike"] = df.loc[b, "_val"] - 0.5
    df.loc[b, "cap_strike"] = df.loc[b, "_val"] + 0.5
    for ev, g in df[df["_kind"] == "T"].groupby("event_ticker"):
        if len(g) != 2:
            continue  # ambiguous direction; leave as is
        lo_i, hi_i = g["_val"].idxmin(), g["_val"].idxmax()
        if lo_i == hi_i:
            continue
        if pd.isna(df.at[lo_i, "strike_type"]):
            df.loc[lo_i, ["strike_type", "cap_strike", "filled"]] = ["less", df.at[lo_i, "_val"], True]
        if pd.isna(df.at[hi_i, "strike_type"]):
            df.loc[hi_i, ["strike_type", "floor_strike", "filled"]] = ["greater", df.at[hi_i, "_val"], True]
    return df.drop(columns=["_kind", "_val"])


def event_flags(df):
    def structure(g):
        st = g["strike_type"]
        btw = g[st == "between"]
        return ((st == "less").sum() == 1 and (st == "greater").sum() == 1 and len(btw) >= 1
                and st.notna().all() and ((btw["cap_strike"] - btw["floor_strike"]) == 1).all())
    ev = df.groupby(["city", "target_date", "event_ticker"]).apply(
        lambda g: pd.Series({"station_ok": g["station_ok"].all(), "structure_ok": structure(g),
                             "n_brackets": len(g)}), include_groups=False).reset_index()
    return ev


def validate_ticker_strikes(df):
    """Amendment item 1: on markets with stored strikes, ticker-parsed strikes must equal stored strikes."""
    d = df.copy()
    suf = d["ticker"].str.extract(r"-([TB])(-?\d+(?:\.\d+)?)$")
    d["_kind"], d["_val"] = suf[0], suf[1].astype(float)
    d["p_type"], d["p_floor"], d["p_cap"] = None, float("nan"), float("nan")
    b = d["_kind"] == "B"
    d.loc[b, "p_type"] = "between"
    d.loc[b, "p_floor"], d.loc[b, "p_cap"] = d.loc[b, "_val"] - 0.5, d.loc[b, "_val"] + 0.5
    for _, g in d[d["_kind"] == "T"].groupby("event_ticker"):
        if len(g) == 2 and g["_val"].nunique() == 2:
            lo, hi = g["_val"].idxmin(), g["_val"].idxmax()
            d.loc[lo, ["p_type", "p_cap"]] = ["less", d.at[lo, "_val"]]
            d.loc[hi, ["p_type", "p_floor"]] = ["greater", d.at[hi, "_val"]]
    stored = d[d["strike_type"].notna()]
    unparsed = stored["p_type"].isna()
    s = stored[~unparsed]
    eq = lambda a, b: (a == b) | (a.isna() & b.isna())
    ok = (s["strike_type"] == s["p_type"]) & eq(s["floor_strike"], s["p_floor"]) & eq(s["cap_strike"], s["p_cap"])
    print(f"\n== strike validation (ticker-parsed vs stored), markets with stored strikes: {len(stored):,}")
    print(f"  ticker could not be parsed / tail direction ambiguous: {unparsed.sum()}")
    print(f"  compared: {len(s):,}; match: {ok.sum():,} ({ok.mean():.4%}); mismatches: {(~ok).sum()}")
    if (~ok).any():
        print(s.loc[~ok, ["ticker", "strike_type", "floor_strike", "cap_strike", "p_type", "p_floor", "p_cap"]]
              .head(30).to_string(index=False))
    if unparsed.any():
        print("  unparsed examples:", stored.loc[unparsed, "ticker"].head(10).tolist())
    return ok.mean()


CITY_WORD = {"NY": "new york", "CHI": "chicago", "MIA": "miami"}


def station_flags(mk):
    """Amendment item 2: strict = names the CLI station; conditional = names city + NWS daily/climatological
    climate report (passes only if 2d finds expiration_value == CLI high on >= 99% of affected dates)."""
    low = mk["rules_primary"].fillna("").str.lower()
    strict = pd.Series([STATION_PAT[c] in t for c, t in zip(mk["city"], low)], index=mk.index)
    nws = low.str.contains("national weather service") & low.str.contains(r"(?:daily climate report|climatological report)")
    city = pd.Series([CITY_WORD[c] in t for c, t in zip(mk["city"], low)], index=mk.index)
    mk["station_strict"] = strict
    mk["station_cond"] = ~strict & nws & city
    mk["station_ok"] = strict | mk["station_cond"]
    return mk


def find_start(ev, first_date):
    days = pd.date_range(first_date, DEV_END, freq="D")
    per_city = {}
    for city in CITIES:
        e = ev[ev["city"] == city].groupby("target_date").agg(ok=("station_ok", "all"), s=("structure_ok", "all"))
        s = pd.DataFrame(index=days)
        s["has"] = s.index.isin(e.index)
        s["bad"] = s.index.isin(e.index[~(e["ok"] & e["s"])])
        # suffix sums from D through DEV_END
        s["n_has"] = s["has"][::-1].cumsum()[::-1]
        s["n_bad"] = s["bad"][::-1].cumsum()[::-1]
        s["n_days"] = range(len(s), 0, -1)
        s["cov"] = s["n_has"] / s["n_days"]
        s["pass"] = (s["cov"] >= 0.95) & (s["n_bad"] == 0)
        per_city[city] = s
    allpass = pd.concat({c: s["pass"] for c, s in per_city.items()}, axis=1).all(axis=1)
    start = pd.Timestamp(allpass[allpass].index.min()) if allpass.any() else None
    return start, per_city


def report(label, ev, df):
    first = df["target_date"].min()
    start, per_city = find_start(ev, first)
    print(f"\n{'=' * 100}\nRULE APPLICATION {label}\n{'=' * 100}")
    print("  failing events (station or structure) on or before 2025-10-31, per city: count, last date")
    for city in CITIES:
        bad = ev[(ev["city"] == city) & (ev["target_date"] <= DEV_END) & ~(ev["station_ok"] & ev["structure_ok"])]
        print(f"    {city}: {len(bad)} failing events; last = {bad['target_date'].max().date() if len(bad) else None}; "
              f"station fails {(~bad['station_ok']).sum()}, structure fails {(~bad['structure_ok']).sum()}")
    if start is None:
        print("  !! no date satisfies the rule")
        return None
    print(f"\n  START = {start.date()}")
    rows = []
    for city in CITIES:
        cev = ev[ev["city"] == city]
        dev_days = (DEV_END - start).days + 1
        hold_last = cev["target_date"].max()
        rows.append({"city": city, "dev_days": dev_days,
                     "dev_dates_with_event": cev[(cev.target_date >= start) & (cev.target_date <= DEV_END)].target_date.nunique(),
                     "dev_coverage": round(per_city[city].at[start, "cov"], 4),
                     "holdout_days(to last event)": (hold_last - HOLDOUT).days + 1,
                     "holdout_dates_with_event": cev[cev.target_date >= HOLDOUT].target_date.nunique(),
                     "last_event": hold_last.date()})
    print(pd.DataFrame(rows).to_string(index=False))
    prev = start - pd.Timedelta(days=1)
    print(f"\n  why {prev.date()} fails (D = Start - 1):")
    for city, s in per_city.items():
        if prev in s.index:
            r = s.loc[prev]
            print(f"    {city}: coverage {r['cov']:.4f} (>=0.95? {r['cov'] >= 0.95}); failing events in window {int(r['n_bad'])}")
    bad_prev = ev[(ev["target_date"] < start) & ~(ev["station_ok"] & ev["structure_ok"])]
    print("  last 8 failing events before Start:")
    print(bad_prev.sort_values("target_date").tail(8).to_string(index=False))
    return start


def main():
    mk = pd.read_parquet(CLEAN / "kalshi_markets.parquet")
    rules = pd.read_parquet(CLEAN / "kalshi_rules.parquet")[["rules_hash", "rules_primary"]]
    mk = mk.merge(rules, on="rules_hash", how="left")
    mk["template"] = mk["rules_primary"].map(template)
    mk["station_ok"] = [STATION_PAT[c] in (t or "").lower() for c, t in zip(mk["city"], mk["rules_primary"])]

    print("== distinct rules_primary templates (date and numbers stripped) per series")
    g = mk.groupby(["series", "template"]).agg(n_markets=("ticker", "size"), first=("target_date", "min"),
                                               last=("target_date", "max"), station_ok=("station_ok", "all"))
    g = g.reset_index().sort_values(["series", "first"])
    for i, r in enumerate(g.itertuples(), 1):
        print(f"\n  [{i}] {r.series} | {r.first.date()} .. {r.last.date()} | {r.n_markets} markets | "
              f"names CLI station: {r.station_ok}\n      {r.template}")

    print("\n== station check summary: markets whose rules_primary does NOT name the CLI station, by city x year")
    nb = mk[~mk["station_ok"]]
    print(nb.groupby(["city", nb["target_date"].dt.year]).size().to_string() if len(nb) else "  none")

    # Amendment 2026-11-12: validate ticker strikes, then version B only, with clarified station test
    validate_ticker_strikes(mk)
    mk = station_flags(mk)
    print("\n== station test (amended): conditional passes (city + NWS climate report, no station named) -> checked in 2d")
    cond = mk[mk["station_cond"]]
    if len(cond):
        print(cond.groupby("city").agg(markets=("ticker", "size"), dates=("target_date", "nunique"),
                                       first=("target_date", "min"), last=("target_date", "max")).to_string())
    fail = mk[~mk["station_ok"] & (mk["target_date"] <= DEV_END)]
    print(f"  markets on/before 2025-10-31 failing even the amended station test: {len(fail)}")

    mkB = fill_from_ticker(mk)
    filled = mkB[mkB["filled"]]
    still = mkB["strike_type"].isna().sum()
    print(f"\n  B fill: {len(filled):,} markets filled from ticker; {still} still null. Filled by year: "
          f"{filled.groupby(filled.target_date.dt.year).size().to_dict()}")
    f25 = filled[filled.target_date.dt.year >= 2023]
    if len(f25):
        print("  filled markets on/after 2023 (event, dates):",
              sorted(f25["event_ticker"].unique())[:20], "... n events", f25["event_ticker"].nunique())
    evB = event_flags(mkB)
    # Amendment item 3: Start >= first date on which every city has an event
    first_common = max(evB[evB["city"] == c]["target_date"].min() for c in CITIES)
    print(f"\n  first date on which every city has an event: {first_common.date()}")
    startB = report("B, amended (strikes from ticker; conditional station test; Start >= first common date)",
                    evB, mkB[mkB["target_date"] >= first_common])

    strict_mk = mkB.copy()
    strict_mk["station_ok"] = strict_mk["station_strict"]
    evS = event_flags(strict_mk)
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        startS, _ = find_start(evS, first_common)
    print(f"\n== SUMMARY: Start (amended, conditional on 2d) = {startB.date() if startB is not None else None}; "
          f"fallback if 2d check fails (strict station) = {startS.date() if startS is not None else None}")


if __name__ == "__main__":
    main()
