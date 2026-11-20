"""POST-HOC, added after 6g (not pre-registered; no test, not in any BH family): placebo absorption over earlier
windows, to separate "the market tracks the weather continuously" from "R mis-timed (NBM v4 lag differs)".

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim3_posthoc_drift.py

Same rules as the pre-registered placebo r_pre: news brackets (|Δp| >= 0.02) entered at R − 5, d = sign(Δp),
r_w = d·(mid(end) − mid(start)) with two-sided mids at both ends, A_w = Σ r_w / Σ |Δp| (ratio of means), date-block
95% CI over release dates (B = 2000, seed 5424). The new windows also require quote age <= 6 h at their earlier end.
Cycles 01Z, 07Z, 19Z (13Z excluded per item 13a).
"""
import warnings

import pandas as pd

import aim3_core as a
from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
CYCLES = ["01Z", "07Z", "19Z"]
pd.set_option("display.width", 220)


def main():
    e = pd.read_parquet(CLEAN / "aim3_events.parquet")
    assert e["target_date"].max() <= pd.Timestamp("2025-10-31")
    e = e[e["entered"] & e["news"] & e["cycle"].isin(CYCLES)].copy()
    c = pd.read_parquet(CLEAN / "candles_1m.parquet", columns=["ticker", "end_period_ts", "bid_close", "ask_close"])
    by = dict(tuple(c[c["ticker"].isin(e["ticker"].unique())].groupby("ticker")))
    parts = []
    for t, x in e.groupby("ticker"):
        cc = by[t].sort_values("end_period_ts")
        out = pd.DataFrame(index=x.index)
        for k in (180, 120):
            q = a.asof_quotes(cc, t, x["R"] - pd.Timedelta(minutes=k))
            out[f"mid_m{k}"], out[f"age_m{k}_h"] = q["mid"].to_numpy(), q["age_min"].to_numpy() / 60
        parts.append(out)
    e = e.join(pd.concat(parts))
    e["absdp"] = e["dp"].abs()
    win = {
        "[R−180, R−120] (post-hoc)": e["d"] * (e["mid_m120"] - e["mid_m180"]).where(e["age_m180_h"] <= 6),
        "[R−120, R−60] (post-hoc)": e["d"] * (e["mid_pre60"] - e["mid_m120"]).where(e["age_m120_h"] <= 6),
        "[R−60, R−5] (pre-registered placebo)": e["d"] * (e["mid_pre5"] - e["mid_pre60"]),
        "[R−5, R+60] (A_60, for reference)": e["d"] * (e["mid_k60"] - e["mid_pre5"]),
    }
    rows = []
    for grp, mask in [("pooled 01Z+07Z+19Z", e["cycle"].isin(CYCLES))] + [(cy, e["cycle"] == cy) for cy in CYCLES]:
        for w, r in win.items():
            rr, x = r[mask], e[mask]
            b = a.ratio_bootstrap(x["release_date"], rr, x["absdp"].where(rr.notna()))
            rows.append({"group": grp, "window": w, "n": int(rr.notna().sum()), "dates": b["n_dates"],
                         "A [95% CI]": f"{b['est']:+.3f} [{b['ci_lo']:+.3f}, {b['ci_hi']:+.3f}]",
                         "mean r (¢)": 100 * rr.mean()})
    print("== POST-HOC, added after 6g (descriptive; no test): drift toward the news in windows before the release")
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda v: f"{v:+.3f}"))


if __name__ == "__main__":
    main()
