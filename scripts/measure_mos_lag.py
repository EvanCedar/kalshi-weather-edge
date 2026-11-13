"""Phase 2g: forecast availability lag (measurement only; no prices, no labels).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/measure_mos_lag.py

1. IEM AFOS archive (/api/1/nws/afos/list.json): does it give issue times for MAV/NBS bulletins, and how far back?
2. NOMADS directory listings (file modification time of mdl_gfsmav.tCCz and blend_nbstx.tCCz): actual posting
   times for the runs NOMADS still holds (MAV ~10 days, NBS ~2 days). Current era only.
Responses are cached under data/raw/probe/ (lag_*), so a rerun reproduces the same numbers.
"""
import json
import math
import re
from collections import Counter

import pandas as pd

from common import IEM, RAW, Fetcher

NOMADS = "https://nomads.ncep.noaa.gov/pub/data/nccf/com"
P = RAW / "probe"
pd.set_option("display.width", 200)


def iem_archive(f):
    print("== 1. IEM AFOS archive")
    for pil in ("MAV", "NBS"):
        for d in ("2026-11-11", "2026-10-01", "2026-06-01", "2026-01-15", "2025-06-01", "2024-06-01"):
            t = f.get(f"{IEM}/api/1/nws/afos/list.json", {"pil": pil, "date": d}, P / f"lag_list_{pil}_{d}.json")
            rows = json.loads(t)["data"] if t else []
            mins = Counter(r["entered"][11:16] for r in rows)
            print(f"  {pil} {d}: {len(rows):6d} bulletins; 'entered' HH:MM values: {dict(sorted(mins.items()))}")
    t = f.get(f"{IEM}/api/1/nwstext/202611111200-KWNO-FOUS21-MAVNYC", None, P / "lag_text_MAVNYC_2026111112.txt")
    print("  MAVNYC 2026-11-11 12Z text header:", " | ".join((t or "").splitlines()[1:4]))


def nomads(f):
    rows = []
    for d in [f"202611{x:02d}" for x in range(3, 13)]:
        t = f.get(f"{NOMADS}/gfs_mos/prod/gfs_mos.{d}/", None, P / f"lag_nomads_gfs_mos_{d}.html")
        for m in re.finditer(r'href="mdl_gfsmav\.t(\d\d)z">.*?</a>\s+(\d{2}-\w{3}-\d{4} \d{2}:\d{2})', t or ""):
            rows.append(("MAV", d, m.group(1), m.group(2)))
    for d in ("20261111", "20261112"):
        for hh in ("00", "01", "06", "07", "12", "13", "18", "19"):
            t = f.get(f"{NOMADS}/blend/prod/blend.{d}/{hh}/text/", None, P / f"lag_nomads_blend_{d}_{hh}.html")
            m = re.search(r'href="blend_nbstx\.t\d\dz">.*?</a>\s+(\d{2}-\w{3}-\d{4} \d{2}:\d{2})', t or "")
            if m:
                rows.append(("NBS", d, hh, m.group(1)))
    df = pd.DataFrame(rows, columns=["model", "day", "cycle", "posted"])
    df["run"] = pd.to_datetime(df["day"]) + pd.to_timedelta(df["cycle"].astype(int), unit="h")
    df["posted"] = pd.to_datetime(df["posted"], format="%d-%b-%Y %H:%M")
    df["lag_min"] = (df["posted"] - df["run"]).dt.total_seconds() / 60
    return df


def main():
    f = Fetcher("probe")
    iem_archive(f)
    df = nomads(f)
    print("\n== 2. NOMADS posting lag (minutes after cycle), current era only")
    s = df.groupby("model")["lag_min"].agg(n="size", median="median", p90=lambda x: x.quantile(0.9),
                                           p95=lambda x: x.quantile(0.95), max="max")
    print(s.round(1).to_string())
    print("\n  by cycle hour:")
    print(df.groupby(["model", "cycle"])["lag_min"].agg(["size", "min", "median", "max"]).to_string())
    print("\n  p95 rounded up to 15 min:",
          {m: f"{math.ceil(v / 15) * 15} min" for m, v in s["p95"].items()})
    f.summary()


if __name__ == "__main__":
    main()
