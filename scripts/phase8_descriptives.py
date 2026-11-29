"""Phase 8 descriptives (items 15, 20, 22.5, 23). Descriptive only: no test, no BH, nothing feeds back into phase8_run.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/phase8_descriptives.py --dev       # dry run
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/phase8_descriptives.py --holdout   # after 8d

Outputs: data/clean/phase8_desc_<mode>/*.csv and a text report; figures:
  dev     -> data/clean/phase8_desc_dev/figures/ (never overwrites a development figure in figures/)
  holdout -> figures/aim1_reliability_L28_holdout.png, figures/aim2_reliability_{L36,L28,L16}_holdout.png
Tables: Aim 4 12 configurations + cost breakdown; headline Δ at L36/L16 (L36 via the same combined walk-forward);
by city; item-15 season tables (+ JJA without 2026-07-05..09-04); item-20 table (13 tests without those dates:
estimates + CIs only); lag +60 (Aim 1 L28 Δ, Aim 2 Δ_B at L36/L28/L16).
"""
import argparse
import io
import warnings
from contextlib import redirect_stdout
from pathlib import Path

import pandas as pd

import aim1_evaluate as e1
import aim2_core as c2
import aim2_evaluate as e2
import aim4_backtest as b4
import phase8_run as p8
from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
warnings.filterwarnings("ignore", category=RuntimeWarning)
FIG = CLEAN.parents[1] / "figures"
pd.set_option("display.width", 240)


def inputs(mode):
    s = "" if mode == "dev" else "_holdout"
    return {"aim1": f"aim1_predictions{s}.parquet", "aim2": f"aim2_table{s}.parquet", "aim4": f"aim4_trades{s}.parquet",
            "aim1_lag60": f"aim1_predictions_lag60{s}.parquet", "aim2_lag60": f"aim2_table_lag60{s}.parquet"}


def snapshots_cum_volume(mode):
    flt = [("target_date", "<", p8.HOLD_START)] if mode == "dev" else \
        [("target_date", ">=", p8.HOLD_START), ("target_date", "<=", p8.HOLD_END)]
    return pd.read_parquet(p8.Path(CLEAN) / "market_snapshots.parquet",
                           columns=["ticker", "decision_time", "target_date", "cum_volume"], filters=flt)


def run(mode, out_dir=None):
    out = Path(out_dir or CLEAN / f"phase8_desc_{mode}")
    out.mkdir(parents=True, exist_ok=True)
    figdir = out / "figures" if mode == "dev" else FIG
    figdir.mkdir(parents=True, exist_ok=True)
    fr = {k: p8.load_input(CLEAN / v, mode) for k, v in inputs(mode).items()}
    tr = fr["aim4"]
    tr_p = tr[tr["primary"]].copy()
    tr_p["season"] = tr_p["target_date"].dt.month.map(b4.SEASON)
    fmt = lambda v: f"{v:+.4f}"  # noqa: E731
    tables = {}

    print(f"== Phase 8 DESCRIPTIVES ({mode}); descriptive only, never fed back into any test")
    # (1) Aim 4: 12 configurations + cost breakdown
    rows, cb = [], []
    for dt in b4.DTS:
        for m in b4.FEES:
            for a in "abc":
                x = b4.config(tr, a, dt, m)
                rows.append(b4.summary_row(x, f"({a}) {b4.ARMS[a]} {dt} fee{m}x"))
                t = x[x["traded"]]
                cb.append({"config": f"({a}) {b4.ARMS[a]} {dt} fee{m}x", "trades": len(t),
                           "M_mid_nofee": t["profit_mid_nofee"].mean(), "M_quote_nofee": t["profit_quote_nofee"].mean(),
                           "M_quote_fee": t["profit"].mean()})
    tables["aim4_configs"], tables["aim4_cost_breakdown"] = pd.DataFrame(rows), pd.DataFrame(cb)

    # (2) headline Δ at L36 and L16 (L36: same combined walk-forward, dts = ["L36"])
    hrows = []
    for dt in ("L36", "L16"):
        if dt == "L36":
            u = b4.load_universe(mode, dts=["L36"])
            pc, _ = b4.walk_forward(u, b4.PERIODS[mode]["test_months"], dts=["L36"])
            u["p"] = pc.reindex(u.index)
            x = u[u["target_date"].between(*b4.PERIODS[mode]["primary"]) & u["p"].notna()]
        else:
            x = tr_p[(tr_p["arm"] == "b") & (tr_p["fee_mult"] == 1) & (tr_p["decision_time"] == dt)]
        r = c2.bootstrap_mean(x["target_date"], c2.brier_terms(x["p"], x["y"]) - c2.brier_terms(x["price"], x["y"]))
        hrows.append({"decision_time": dt, "n": len(x), "dates": r["n_dates"], "delta": r["delta"],
                      "ci_lo": r["ci_lo"], "ci_hi": r["ci_hi"]})
    tables["headline_L36_L16"] = pd.DataFrame(hrows)

    # (3) by city; (4) item-15 season tables (+ JJA without the pilot dates)
    tables["by_city"] = b4.by_city_table(tr_p)
    jja_wo = ("JJA without 2026-07-05..09-04", lambda d: p8.without_pilot(d[d["season"] == "JJA"]))
    arms, head, act = b4.season_tables(tr_p, snapshots_cum_volume(mode), extra_groups=[jja_wo])
    tables["season_arms"], tables["season_activity"] = arms, act
    tables["season_headline"] = head.drop(columns="p")  # item 15: no tests, so no p-values

    # (5) item-20 table: the 13 tests without 2026-07-05..09-04 (scoring filter only; estimates + CIs, no p)
    fr20 = {k: p8.without_pilot(fr[k]) for k in ("aim1", "aim2", "aim4")}
    with redirect_stdout(io.StringIO()):
        t20 = p8.compute(fr20)
    tables["item20_without_pilot"] = t20[["family", "test", "estimate", "ci_lo", "ci_hi", "n", "n_dates"]]

    # (6) reliability figures (Aim 1 L28, Aim 2 per decision time) under new file names only
    sfx = "_dev" if mode == "dev" else "_holdout"
    b1 = fr["aim1"][fr["aim1"]["decision_time"] == "L28"]
    _, f1 = e1.reliability(b1, out=figdir / f"aim1_reliability_L28{sfx}.png",
                           title=f"Aim 1 reliability, L28 ({mode}), {len(b1):,} brackets")
    figs = [f1]
    for dt in ("L36", "L28", "L16"):
        b = fr["aim2"][(fr["aim2"]["decision_time"] == dt) & fr["aim2"]["scored"]]
        figs.append(e2.plot_reliability(e2.reliability_table(b), dt, len(b), out=figdir / f"aim2_reliability_{dt}{sfx}.png",
                                        title=f"Aim 2 reliability, {dt} ({mode}), {len(b):,} scored brackets"))

    # (7) lag +60: Aim 1 L28 Δ, Aim 2 Δ_B at L36/L28/L16 (same code, lag-60 feature path)
    lr = [{"test": "Aim 1 L28 Δ (lag+60)", **p8.aim1_test(fr["aim1_lag60"])}]
    for dt in ("L36", "L28", "L16"):
        r = e2.brier_test(fr["aim2_lag60"], dt)
        lr.append({"test": f"Aim 2 Δ_B {dt} (lag+60)", "estimate": r["delta"], "ci_lo": r["ci_lo"], "ci_hi": r["ci_hi"],
                   "n": r["n_units"], "n_dates": r["n_dates"]})
    tables["lag60"] = pd.DataFrame(lr).drop(columns=["p"], errors="ignore")

    for k, t in tables.items():
        t.to_csv(out / f"{k}.csv", index=False)
        print(f"\n-- {k}")
        print(t.to_string(index=False, float_format=fmt))
    print(f"\n  tables: {out}\n  figures: {[str(p) for p in figs]}")
    return tables, figs


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dev", action="store_true")
    g.add_argument("--holdout", action="store_true")
    a = ap.parse_args()
    run("holdout" if a.holdout else "dev")


if __name__ == "__main__":
    main()
