"""Phase 2e: IEM MOS forecasts (NBS and GFS MAV) for KNYC / KMDW / KMIA.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/fetch_iem_mos.py        # estimate only
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/fetch_iem_mos.py --go   # fetch + report

One request per model x station x calendar month (runs issued in that month), from Start - 7 days to today.
Cached under data/raw/iem_mos/; the current (incomplete) month is cached under a dated name so a later run
refetches it. Writes data/clean/mos_nbs.parquet and data/clean/mos_gfs.parquet (all columns, UTC).
No comparison to labels or prices.
"""
import sys
from datetime import date, timedelta
from io import StringIO

import pandas as pd

from common import CITIES, CLEAN, IEM, RAW, Fetcher, estimate

START = date(2023, 5, 11)
FIRST = START - timedelta(days=7)
TODAY = date.today()
MODELS = {"NBS": "mos_nbs", "GFS": "mos_gfs"}
NBS_SWITCH = pd.Timestamp("2026-05-05", tz="UTC")  # cycles 1/7/13/19Z before, 0/6/12/18Z after (IEM /mos page)
EXPECTED = {"NBS_old": {1, 7, 13, 19}, "NBS_new": {0, 6, 12, 18}, "GFS": {0, 6, 12, 18}}

pd.set_option("display.width", 220)


def chunks():
    m = date(FIRST.year, FIRST.month, 1)
    while m <= TODAY:
        nxt = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
        sts = max(m, FIRST)
        ets = min(nxt - timedelta(days=1), TODAY)
        partial = ets == TODAY
        yield m, sts, ets, partial
        m = nxt


def fetch_model(f, model):
    frames = []
    for city, info in CITIES.items():
        st = info["station"]
        for m, sts, ets, partial in chunks():
            tag = f"{m:%Y%m}" + (f"_partial_{TODAY:%Y%m%d}" if partial else "")
            text = f.get(f"{IEM}/cgi-bin/request/mos.py",
                         {"station": st, "model": model, "sts": f"{sts}T00:00Z", "ets": f"{ets}T23:59Z",
                          "format": "csv"},
                         RAW / "iem_mos" / model / f"{st}_{tag}.csv")
            if not text or not text.strip():
                continue
            try:
                d = pd.read_csv(StringIO(text), dtype=str)
            except pd.errors.EmptyDataError:
                continue
            frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    df.columns = [c.lower() for c in df.columns]
    df["runtime"] = pd.to_datetime(df["runtime"], utc=True, format="ISO8601")
    df["ftime"] = pd.to_datetime(df["ftime"], utc=True, format="ISO8601")
    conv_report = []
    for c in df.columns:
        if c not in ("runtime", "ftime", "station", "model"):
            raw = df[c]
            conv = pd.to_numeric(raw, errors="coerce")
            nonempty = raw.notna() & (raw.str.strip() != "")
            # keep text columns (e.g. cloud codes) as strings when most non-null values are non-numeric
            if nonempty.sum() and conv.notna().sum() >= 0.9 * nonempty.sum():
                lost = nonempty & conv.isna()
                conv_report.append({"column": c, "nonempty": int(nonempty.sum()), "became_nan": int(lost.sum()),
                                    "examples": list(raw[lost].unique()[:5])})
                df[c] = conv
            else:
                conv_report.append({"column": c, "nonempty": int(nonempty.sum()), "became_nan": None,
                                    "examples": "kept as text: " + str(list(raw[nonempty].unique()[:5]))})
    print(f"  {model}: numeric conversion (non-empty values that became NaN):")
    print(pd.DataFrame(conv_report).to_string(index=False))
    n0 = len(df)
    df = df.drop_duplicates(["station", "runtime", "ftime"]).sort_values(["station", "runtime", "ftime"])
    print(f"  {model}: {len(df):,} rows ({n0 - len(df)} duplicates dropped), columns {len(df.columns)}")
    return df


def report(model, df):
    print(f"\n{'=' * 100}\n{model}\n{'=' * 100}")
    runs = df[["station", "runtime"]].drop_duplicates()
    runs["date"] = runs["runtime"].dt.date
    runs["year"] = runs["runtime"].dt.year
    runs["hour"] = runs["runtime"].dt.hour
    per_day = runs.groupby(["station", "date", "year"]).size().rename("n").reset_index()
    print("  runs per station-day, by year (mean; share of days with exactly 4):")
    print(per_day.groupby("year")["n"].agg(mean="mean", share4=lambda s: (s == 4).mean(), days="size")
          .round(3).to_string())
    print("\n  runtime-hour distribution by year (count of runs, all stations):")
    print(pd.crosstab(runs["year"], runs["hour"]).to_string())

    # missing runs vs the expected schedule
    miss = []
    for st in CITIES.values():
        have = set(runs.loc[runs["station"] == st["station"], "runtime"])
        for d in pd.date_range(FIRST, TODAY - timedelta(days=1), freq="D", tz="UTC"):
            if model == "NBS":
                hours = EXPECTED["NBS_old"] if d < NBS_SWITCH else EXPECTED["NBS_new"]
            else:
                hours = EXPECTED["GFS"]
            for h in hours:
                t = pd.Timestamp(year=d.year, month=d.month, day=d.day, hour=int(h), tz="UTC")
                if t not in have:
                    miss.append({"station": st["station"], "runtime": t})
    m = pd.DataFrame(miss)
    print(f"\n  missing runs vs expected schedule (through yesterday): {len(m)}")
    if len(m):
        print(m.groupby(["station", m["runtime"].dt.year]).size().unstack(fill_value=0).to_string())
        print("  first 15:", [f"{r.station} {r.runtime:%Y-%m-%d %HZ}" for r in m.head(15).itertuples()])

    cols = [c for c in ("txn", "xnd", "n_x") if c in df.columns]
    z = df[df["ftime"].dt.hour == 0]
    print(f"\n  non-null rate at ftime 00Z (daytime-max stamp), by year: {cols}")
    print(z.groupby(z["ftime"].dt.year)[cols].agg(lambda s: s.notna().mean()).round(4).to_string())


def main():
    n = len(list(chunks())) * len(CITIES) * len(MODELS)
    print(f"  window: runs {FIRST} .. {TODAY}; {len(list(chunks()))} months x {len(CITIES)} stations x {len(MODELS)} models")
    estimate(n, "(requests at 4/s, excluding server time)")
    print(f"  realistic runtime incl. IEM server time (~1-3 s per monthly CSV): {n * 1.0 / 60:.0f}-{n * 3.0 / 60:.0f} min")
    if "--go" not in sys.argv:
        print("  estimate only; rerun with --go to fetch")
        return
    f = Fetcher("iem_mos")
    CLEAN.mkdir(parents=True, exist_ok=True)
    out = {}
    for model, name in MODELS.items():
        out[model] = fetch_model(f, model)
    f.retry_failures()
    f.summary()
    for model, name in MODELS.items():
        out[model].to_parquet(CLEAN / f"{name}.parquet", index=False)
        report(model, out[model])


if __name__ == "__main__":
    main()
