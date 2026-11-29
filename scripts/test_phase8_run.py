"""Phase 8c: unit and simulated checks for phase8_run.py and the holdout modes (temp paths only; no holdout metric).

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/test_phase8_run.py
"""
import tempfile
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import aim1_walkforward as w1
import aim2_build as b2
import aim4_backtest as b4
import aim4_core as f4
import phase8_run as p8
from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
ok_all = []


def check(name, cond):
    ok_all.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")


def raises(fn, exc=Exception):
    try:
        fn()
    except exc:
        return True
    except BaseException:  # noqa: BLE001
        return False
    return False


real_before = {n: (CLEAN / n).exists() for n in (p8.RESULTS, p8.STARTED)}

# ---------- (1) guard ----------
print("== (1) run-once guard (temp directory)")
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    check("fresh directory: guard passes", not raises(lambda: p8.check_guard(d), SystemExit))
    (d / p8.RESULTS).write_text("x")
    check("phase8_results.csv exists: a second --holdout run is refused", raises(lambda: p8.check_guard(d), SystemExit))
    check("... also with --resume-after-crash", raises(lambda: p8.check_guard(d, resume=True), SystemExit))
    (d / p8.RESULTS).unlink()
    (d / p8.STARTED).write_text("commit x")
    check("only the started marker exists: refused without --resume-after-crash",
          raises(lambda: p8.check_guard(d), SystemExit))
    check("only the started marker exists: allowed with --resume-after-crash",
          not raises(lambda: p8.check_guard(d, resume=True), SystemExit))
    (d / p8.STARTED).unlink()
    check("--resume-after-crash without a marker is refused", raises(lambda: p8.check_guard(d, resume=True), SystemExit))

# ---------- (2) --dev never writes the holdout result files ----------
print("\n== (2) --dev writes only phase8_results_dev.csv (into a temp dir here)")
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    t = p8.run("dev", clean_dir=CLEAN, out_dir=d)
    names = sorted(p.name for p in d.iterdir())
    check(f"temp dir contains only {p8.RESULTS_DEV}: {names}", names == [p8.RESULTS_DEV])
check("data/clean phase8_results.csv / phase8_started.txt unchanged (absent before and after)",
      all(not real_before[n] and not (CLEAN / n).exists() for n in real_before))

# ---------- (3) families and BH ----------
print("\n== (3) families and BH within families")
fam = p8.test_list()["family"].value_counts().reindex(list(p8.FAMILIES)).to_dict()
print(f"  family sizes: {fam}")
check("family assignment is exactly 1/6/1/3/2 (13 tests)", list(fam.values()) == [1, 6, 1, 3, 2] and sum(fam.values()) == 13)
fake = p8.test_list().assign(estimate=-0.1, ci_lo=-0.2, ci_hi=0.0, n=1, n_dates=1,
                             p=[0.04, 0.01, 0.02, 0.03, 0.20, 0.30, 0.04, 0.07, 0.01, 0.05, 0.90, 0.06, 0.08])
q = p8.add_decisions(fake)
check("one-test families: q equals p (aim1, headline)",
      np.allclose(q.loc[q["family"].isin(["aim1", "headline"]), "q"], q.loc[q["family"].isin(["aim1", "headline"]), "p"]))
check("each family's q equals BH on that family's p alone",
      all(np.allclose(q.loc[q["family"] == fm, "q"], p8.c2.bh_qvalues(q.loc[q["family"] == fm, "p"].to_numpy()))
          for fm in p8.FAMILIES))
check("Aim 2 BH over its 6 p-values (not 13): q of p=0.01 is 0.06", np.isclose(q.loc[2, "q"], 0.01 * 6 / 1))

# ---------- (4) without-Jul–Sep filter ----------
print("\n== (4) item-20 filter")
dates = pd.date_range(p8.HOLD_START, p8.HOLD_END, freq="D")
df = pd.DataFrame({"target_date": np.repeat(dates, 2), "p": np.arange(2 * len(dates), dtype=float)})
kept = p8.without_pilot(df)
gone = sorted(set(df["target_date"]) - set(kept["target_date"]))
print(f"  removed {len(gone)} dates: {gone[0].date()}..{gone[-1].date()}")
check("drops exactly 2026-07-05..2026-09-04 inclusive (62 dates)",
      len(gone) == 62 and gone[0] == pd.Timestamp("2026-07-05") and gone[-1] == pd.Timestamp("2026-09-04"))
check("scoring filter only: kept rows unchanged (no refit / no recomputed probabilities)",
      kept.equals(df[~df["target_date"].between(*p8.PILOT)]) and kept["p"].equals(df.loc[kept.index, "p"]))

# ---------- (5) loaders ----------
print("\n== (5) loaders")
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    pd.DataFrame({"target_date": [pd.Timestamp("2025-06-01")]}).to_parquet(d / "aim1_predictions.parquet")
    check("holdout loader raises when the *_holdout input is missing (dev file present, no fallback)",
          raises(lambda: p8.load_all("holdout", d), FileNotFoundError))
    check("aim2_build / aim4 / aim1 holdout readers raise on a missing input",
          raises(lambda: b2.load_model("_holdout", "holdout", d / "aim1_predictions_holdout.parquet"), FileNotFoundError)
          and raises(lambda: b4.load_universe("holdout", in_dir=d), FileNotFoundError)
          and raises(lambda: w1.load_features(path=d / "features_missing.parquet"), FileNotFoundError))
    pd.DataFrame({"target_date": [pd.Timestamp("2025-06-01"), pd.Timestamp("2025-11-01")]}).to_parquet(d / "bad.parquet")
    check("dev loader raises on a row with target_date >= 2025-11-01", raises(lambda: p8.load_input(d / "bad.parquet", "dev"), ValueError))
    check("holdout loader raises on a row outside the holdout window", raises(lambda: p8.load_input(d / "bad.parquet", "holdout"), ValueError))

# ---------- (6) boundary windows (dates only; dummy labels) ----------
print("\n== (6) boundary windows")
dd = pd.date_range("2024-06-01", "2026-11-11", freq="D")
syn = pd.DataFrame({"city": "NY", "target_date": dd, "decision_time": "L28", "label": 1.0, "has_event": True})
folds = {str(tm): (tr, te) for tm, tr, te in w1.make_folds(syn, w1.PERIODS["holdout"]["test_months"])}
tr, te = folds["2025-11"]
print(f"  Aim 1 fold 2025-11 trains on {tr['target_date'].min().date()}..{tr['target_date'].max().date()}")
check("Aim 1 fold 2025-11 trains on 2024-11-01..2025-10-31",
      tr["target_date"].min() == pd.Timestamp("2024-11-01") and tr["target_date"].max() == pd.Timestamp("2025-10-31"))
tr2 = folds["2026-02"][0]
check("Aim 1 fold 2026-02 window includes 2025-11..2026-01",
      tr2["target_date"].between("2025-11-01", "2026-01-31").sum() == 92 and tr2["target_date"].max() == pd.Timestamp("2026-01-31"))
check("last Aim 1 test month 2026-11 ends at 2026-11-11", folds["2026-11"][1]["target_date"].max() == pd.Timestamp("2026-11-11"))
wf = f4.wf_windows(b4.PERIODS["holdout"]["test_months"])
r = wf[wf["test_month"] == "2025-11"].iloc[0]
check("combined window for 2025-11 is [2024-11-01, 2025-11-01)",
      r["train_start"] == pd.Timestamp("2024-11-01") and r["train_end_excl"] == pd.Timestamp("2025-11-01") and r["traded"])

# ---------- (7) item 24 ----------
print("\n== (7) item 24: events without exactly one yes")


def toy(results, p_model):
    n = len(results)
    t = pd.DataFrame({"event_ticker": "E1", "decision_time": "L28", "result": results, "p_model": p_model,
                      "valid": True, "y": [int(r == "yes") for r in results]})
    t["has_model"] = t["p_model"].notna()
    t["scored"] = t["valid"] & t["has_model"]
    ok_ev = pd.DataFrame({"event_ticker": "E2", "decision_time": "L28", "result": ["yes"] + ["no"] * (n - 1),
                          "p_model": 0.2, "valid": True, "y": [1] + [0] * (n - 1), "has_model": True, "scored": True})
    return pd.concat([t, ok_ev], ignore_index=True)


t1, dropped, bad = b2.apply_no_yes_rule(toy(["scalar", "scalar", "no", "no"], [np.nan] * 4))
e1 = t1[t1["event_ticker"] == "E1"]
check("no-yes event without a model p: kept, y missing (never 0), unscored, counted as dropped",
      bad == ["E1"] and len(e1) == 4 and e1["y"].isna().all() and not e1["scored"].any() and dropped["L28"] == 4)
check("the normal event is untouched (y = 1, 0, 0, 0)", t1.loc[t1["event_ticker"] == "E2", "y"].tolist() == [1, 0, 0, 0])
u = t1.assign(target_date=pd.Timestamp("2025-01-15"), month="2025-01", price=0.3)
train = u[u["scored"] & u["y"].notna()]  # what aim4_backtest trains on (scored, y present)
check("excluded from combined-model training", not (train["event_ticker"] == "E1").any())
check("no-yes event WITH a model probability raises",
      raises(lambda: b2.apply_no_yes_rule(toy(["scalar", "no", "no", "no"], [0.1, np.nan, np.nan, np.nan])), AssertionError))

print(f"\n{sum(ok_all)}/{len(ok_all)} checks passed")
