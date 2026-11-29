"""Phase 8c (item 18): run the holdout-mode code paths on DEVELOPMENT months into a temporary directory and compare
with the stored development outputs: identical row sets, max |difference| <= 1e-9 on numeric columns.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/check_holdout_modes.py

Writes nothing to data/clean (asserts that no *_holdout file is created). Also prints, counts only, how many holdout
brackets per decision time item 24 drops (KXHIGHMIA-26APR11).
"""
import tempfile
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import aim1_walkforward as w1
import aim2_build as b2
import aim4_backtest as b4
from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
TOL = 1e-9
KEYS = {"aim1_predictions": ["ticker", "decision_time"], "aim1_params": ["test_month", "decision_time"],
        "aim2_table": ["ticker", "decision_time"], "aim4_trades": ["ticker", "decision_time", "arm", "fee_mult"],
        "aim4_combined_params": ["decision_time", "test_month"]}


def compare(name, new_path, old_path):
    a, b = pd.read_parquet(new_path), pd.read_parquet(old_path)
    key = KEYS[name.replace("_lag60", "")]
    ok = list(a.columns) == list(b.columns) and len(a) == len(b)
    a, b = a.sort_values(key).reset_index(drop=True), b.sort_values(key).reset_index(drop=True)
    ok &= a[key].equals(b[key])
    maxdiff, n_obj_diff = 0.0, 0
    for c in a.columns:
        if pd.api.types.is_numeric_dtype(a[c]) and pd.api.types.is_numeric_dtype(b[c]) and a[c].dtype != bool:
            x, y = a[c].to_numpy(float), b[c].to_numpy(float)
            same_nan = np.isnan(x) == np.isnan(y)
            ok &= bool(same_nan.all())
            fin = np.isfinite(x) & np.isfinite(y)  # ±inf bracket edges compared separately
            ok &= bool(np.array_equal(x[~fin & ~np.isnan(x)], y[~fin & ~np.isnan(y)]))
            d = np.abs(x[fin] - y[fin])
            maxdiff = max(maxdiff, float(d.max()) if len(d) else 0.0)
        else:
            eq = (a[c].astype(str) == b[c].astype(str))
            n_obj_diff += int((~eq).sum())
    ok &= maxdiff <= TOL and n_obj_diff == 0
    print(f"  {name:24s} rows {len(a):>7,} vs {len(b):>7,} | columns equal {list(a.columns) == list(b.columns)} | "
          f"max |diff| numeric {maxdiff:.3e} | non-numeric mismatches {n_obj_diff} | {'OK' if ok else 'MISMATCH'}")
    return ok


def main():
    before = sorted(p.name for p in CLEAN.glob("*_holdout*"))
    assert not before, f"unexpected holdout files already present: {before}"
    t0 = time.time()
    results = []
    with tempfile.TemporaryDirectory(prefix="p8check_") as d:
        tmp = Path(d)
        print(f"== holdout-mode code paths on development months -> {tmp}")
        for lag60 in (False, True):
            w1.fit_period("dev", lag60=lag60, out_dir=tmp)
        s_all = b2.load_snapshots("dev")
        for sfx in ("", "_lag60"):
            b2.build(s_all, sfx, "dev", out_dir=tmp, pred_path=tmp / f"aim1_predictions{sfx}.parquet")
        b4.build_period("dev", out_dir=tmp, in_dir=tmp)
        print(f"  (rebuild took {time.time() - t0:.0f} s)\n== comparison with stored development outputs (tolerance {TOL})")
        for name in ["aim1_predictions", "aim1_params", "aim1_predictions_lag60", "aim1_params_lag60", "aim2_table",
                     "aim2_table_lag60", "aim4_trades", "aim4_combined_params"]:
            results.append(compare(name, tmp / f"{name}.parquet", CLEAN / f"{name}.parquet"))
        assert not list(tmp.glob("*_holdout*"))
    after = sorted(p.name for p in CLEAN.glob("*_holdout*"))
    assert not after, f"a *_holdout file was written: {after}"
    print(f"\n  all reproduce: {all(results)}; *_holdout files in data/clean before/after: {before} / {after}")

    # item 24 on the holdout: counts only (bracket rows of the no-yes event per decision time)
    s = pd.read_parquet(CLEAN / "market_snapshots.parquet", columns=["event_ticker", "decision_time", "target_date"],
                        filters=[("target_date", ">=", pd.Timestamp("2025-11-01"))])
    ev = s[s["event_ticker"] == "KXHIGHMIA-26APR11"]
    print("\n== item 24 (counts only): holdout brackets of KXHIGHMIA-26APR11 dropped per decision time:",
          ev.groupby("decision_time").size().reindex(["L36", "L28", "L16"], fill_value=0).to_dict())


if __name__ == "__main__":
    main()
