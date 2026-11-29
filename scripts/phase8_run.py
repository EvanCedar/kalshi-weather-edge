"""Phase 8 (items 16, 19): all 13 confirmatory tests in one script.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/phase8_run.py --dev       # dry run (development)
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/phase8_run.py --holdout   # THE run (once)

Families (each BH-corrected separately; CLAUDE.md Phase 7 items 13/14, Phase 8a item 19):
  (i)   Aim 1     1 test : Δ = P_scaled − P_fixed ladder log loss at L28; supported iff Δ < 0 and p < 0.10
  (ii)  Aim 2     6 tests: Δ_B and Δ_LL at L36/L28/L16 (model − market); "differ" iff q < 0.10 (sign = direction)
  (iii) Headline  1 test : Δ = Brier(p_c) − Brier(price) at L28 on scored brackets; supported iff Δ < 0 and p < 0.10
  (iv)  Aim 4     3 tests: M for arms a/b/c, L28, 1x fee, primary window; edge iff q < 0.10 and M > 0
  (v)   Miami     2 tests: M for arms a/b, L28, 1x fee, city = MIA (MIA dates resampled); edge iff q < 0.10 and M > 0
Bootstrap: date blocks, B = 2000, seed 5424 reset per test; two-sided p = min(1, 2·min((1+#≤0)/(B+1), (1+#≥0)/(B+1))).
--holdout refuses to start if phase8_results.csv or phase8_started.txt exists (unless --resume-after-crash with only
the marker present), writes the marker, computes all 13 tests in memory, then writes phase8_results.csv and prints.
--dev never touches phase8_results.csv / phase8_started.txt; it writes phase8_results_dev.csv.
"""
import argparse
import hashlib
import subprocess
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import aim2_core as c2
import aim2_evaluate as e2
import aim4_core as f4
from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
HOLD_START, HOLD_END = pd.Timestamp("2025-11-01"), pd.Timestamp("2026-11-11")
PILOT = (pd.Timestamp("2026-07-05"), pd.Timestamp("2026-09-04"))  # item 20 scoring filter (inclusive)
INPUTS = {"dev": {"aim1": "aim1_predictions.parquet", "aim2": "aim2_table.parquet", "aim4": "aim4_trades.parquet"},
          "holdout": {"aim1": "aim1_predictions_holdout.parquet", "aim2": "aim2_table_holdout.parquet",
                      "aim4": "aim4_trades_holdout.parquet"}}
FAMILIES = {"aim1": 1, "aim2": 6, "headline": 1, "aim4": 3, "miami": 2}
RESULTS, STARTED, RESULTS_DEV = "phase8_results.csv", "phase8_started.txt", "phase8_results_dev.csv"

pd.set_option("display.width", 240)


# ---------- inputs ----------
def load_input(path, mode):
    """Explicit path; a missing file raises (no fallback). dev: any row with target_date >= 2025-11-01 raises.
    holdout: every row must lie in 2025-11-01..2026-11-11."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"required input missing: {path}")
    d = pd.read_parquet(path)
    if mode == "dev":
        if (d["target_date"] >= HOLD_START).any():
            raise ValueError(f"{path.name}: holdout row (target_date >= 2025-11-01) in a development input")
    else:
        if not d["target_date"].between(HOLD_START, HOLD_END).all():
            raise ValueError(f"{path.name}: row outside the holdout window")
    return d


def load_all(mode, clean_dir=CLEAN):
    return {k: load_input(Path(clean_dir) / v, mode) for k, v in INPUTS[mode].items()}


def without_pilot(df):
    """Item 20 scoring filter: drop target dates 2026-07-05..2026-09-04 inclusive. No refit: rows only."""
    return df[~df["target_date"].between(*PILOT)]


# ---------- tests ----------
def test_list():
    rows = [("aim1", "Aim 1: P_scaled − P_fixed ladder LL, L28")]
    rows += [("aim2", f"Aim 2: {m} model − market, {dt}") for m in ("Brier", "ladder LL") for dt in ("L36", "L28", "L16")]
    rows += [("headline", "Headline: Brier(p_c) − Brier(price), L28")]
    rows += [("aim4", f"Aim 4: arm ({a}) {n}, L28, 1x fee") for a, n in (("a", "model"), ("b", "combined"), ("c", "longshot"))]
    rows += [("miami", f"Miami: arm ({a}) {n}, L28, 1x fee, MIA") for a, n in (("a", "model"), ("b", "combined"))]
    return pd.DataFrame(rows, columns=["family", "test"])


def _row(r, n, est_key="delta"):
    return {"estimate": r[est_key], "ci_lo": r["ci_lo"], "ci_hi": r["ci_hi"], "p": r["p"], "n": n,
            "n_dates": r["n_dates"]}


def aim1_test(p1):
    """Ladder log loss difference per city-day (winning bracket), L28; date-block bootstrap (= Phase 4 bootstrap)."""
    b = p1[p1["decision_time"] == "L28"]
    w = b[b["y"] == 1]
    d = -np.log(w["p_scaled"].to_numpy()) + np.log(w["p_fixed"].to_numpy())
    r = c2.bootstrap_mean(w["target_date"], d)
    return _row(r, len(w))


def aim2_tests(t2):
    out = []
    for dt in ("L36", "L28", "L16"):
        r = e2.brier_test(t2, dt)
        out.append({"estimate": r["delta"], "ci_lo": r["ci_lo"], "ci_hi": r["ci_hi"], "p": r["p"],
                    "n": r["n_units"], "n_dates": r["n_dates"]})
    for dt in ("L36", "L28", "L16"):
        r = e2.ll_test(t2, dt)
        out.append({"estimate": r["delta"], "ci_lo": r["ci_lo"], "ci_hi": r["ci_hi"], "p": r["p"],
                    "n": r["n_units"], "n_dates": r["n_dates"]})
    return out


def trades_primary(tr):
    return tr[tr["primary"] & (tr["decision_time"] == "L28") & (tr["fee_mult"] == 1)]


def headline_test(tr):
    u = trades_primary(tr)
    u = u[u["arm"] == "b"]
    r = c2.bootstrap_mean(u["target_date"], c2.brier_terms(u["p"], u["y"]) - c2.brier_terms(u["price"], u["y"]))
    return _row(r, len(u))


def arm_test(tr, arm, city=None):
    x = trades_primary(tr)
    x = x[x["arm"] == arm]
    if city:
        x = x[x["city"] == city]  # item 14: only that city's dates are resampling units
    r = f4.mean_profit_bootstrap(x["target_date"], x["traded"], x["profit"])
    return {"estimate": r["M"], "ci_lo": r["ci_lo"], "ci_hi": r["ci_hi"], "p": r["p"], "n": r["n_trades"],
            "n_dates": int(x["target_date"].nunique())}


def compute(frames):
    """All 13 tests in memory. frames: dict aim1/aim2/aim4 -> DataFrame. Returns the results table with BH q."""
    res = [aim1_test(frames["aim1"])] + aim2_tests(frames["aim2"]) + [headline_test(frames["aim4"])]
    res += [arm_test(frames["aim4"], a) for a in "abc"] + [arm_test(frames["aim4"], a, "MIA") for a in "ab"]
    t = pd.concat([test_list(), pd.DataFrame(res)], axis=1)
    return add_decisions(t)


def add_decisions(t):
    t = t.copy()
    t["q"] = np.nan
    for fam in FAMILIES:
        m = t["family"] == fam
        t.loc[m, "q"] = c2.bh_qvalues(t.loc[m, "p"].to_numpy())  # BH within the family only
    dec = []
    for r in t.itertuples():
        if r.family in ("aim1", "headline"):
            dec.append("supported" if (r.estimate < 0 and r.p < 0.10) else "not supported")
        elif r.family == "aim2":
            dec.append(("model better" if r.estimate < 0 else "market better") if r.q < 0.10 else "no difference")
        else:
            dec.append("edge" if (r.q < 0.10 and r.estimate > 0) else "no edge")
    t["decision"] = dec
    return t


# ---------- guard, header ----------
def check_guard(clean_dir, resume=False):
    res, st = Path(clean_dir) / RESULTS, Path(clean_dir) / STARTED
    if res.exists():
        raise SystemExit(f"REFUSED: {res} exists; the holdout run has already completed.")
    if st.exists() and not resume:
        raise SystemExit(f"REFUSED: {st} exists (a run started). Use --resume-after-crash only if it crashed before "
                         f"printing any result, and log the cause in CLAUDE.md.")
    if resume and not st.exists():
        raise SystemExit("REFUSED: --resume-after-crash given but no started marker exists.")


def git_hash():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=CLEAN.parents[1], text=True).strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def header(mode, clean_dir):
    lines = [f"commit {git_hash()}  mode {mode}  run at {datetime.now(timezone.utc).isoformat(timespec='seconds')}"]
    for v in INPUTS[mode].values():
        p = Path(clean_dir) / v
        lines.append(f"  input {p}  size {p.stat().st_size:,}  mtime "
                     f"{datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(timespec='seconds')}  "
                     f"sha256 {hashlib.sha256(p.read_bytes()).hexdigest()}")
    return "\n".join(lines)


def report(t):
    show = t.copy()
    for c in ("estimate", "ci_lo", "ci_hi"):
        show[c] = show[c].map(lambda v: f"{v:+.5f}" if pd.notna(v) else "NA")
    for c in ("p", "q"):
        show[c] = show[c].map(lambda v: f"{v:.4f}")
    return show.to_string(index=False)


# ---------- published development values (for the --dev comparison) ----------
def published():
    a2 = pd.read_csv(CLEAN / "aim2_tests.csv")
    a4 = pd.read_csv(CLEAN / "aim4_tests.csv")
    rows = [{"estimate": -0.0476, "ci_lo": -0.0595, "ci_hi": -0.0361, "p": np.nan, "q": np.nan, "prec": "printed 4dp"}]
    for r in a2.itertuples():
        rows.append({"estimate": r.delta, "ci_lo": r.ci_lo, "ci_hi": r.ci_hi, "p": r.p, "q": r.bh_q, "prec": "full (csv)"})
    rows.append({"estimate": -0.00017, "ci_lo": -0.00102, "ci_hi": 0.00071, "p": 0.67566, "q": np.nan, "prec": "printed 5dp"})
    for r in a4.itertuples():
        rows.append({"estimate": r.M, "ci_lo": r.ci_lo, "ci_hi": r.ci_hi, "p": r.p, "q": r.q, "prec": "full (csv)"})
    rows.append({"estimate": 0.0184, "ci_lo": -0.0053, "ci_hi": 0.0434, "p": 0.1499, "q": np.nan, "prec": "printed 4dp (7d by-group)"})
    rows.append({"estimate": 0.0251, "ci_lo": -0.0059, "ci_hi": 0.0552, "p": 0.1159, "q": np.nan, "prec": "printed 4dp (7d by-group)"})
    return pd.DataFrame(rows)


def compare_dev(t):
    pub = published()
    rows = []
    for (r, p) in zip(t.itertuples(), pub.itertuples()):
        def d(a, b):
            return a - b if pd.notna(a) and pd.notna(b) else np.nan
        rows.append({"test": r.test, "published": p.prec, "est_pub": p.estimate, "est_dry": r.estimate,
                     "d_est": d(r.estimate, p.estimate), "lo_pub": p.ci_lo, "lo_dry": r.ci_lo, "d_lo": d(r.ci_lo, p.ci_lo),
                     "hi_pub": p.ci_hi, "hi_dry": r.ci_hi, "d_hi": d(r.ci_hi, p.ci_hi), "p_pub": p.p, "p_dry": r.p,
                     "d_p": d(r.p, p.p), "q_pub": p.q, "q_dry": r.q, "d_q": d(r.q, p.q)})
    return pd.DataFrame(rows)


# ---------- main ----------
def run(mode, clean_dir=CLEAN, resume=False, out_dir=None):
    clean_dir = Path(clean_dir)
    if mode == "holdout":
        check_guard(clean_dir, resume)
        (clean_dir / STARTED).write_text(f"commit {git_hash()}\nstarted {datetime.now(timezone.utc).isoformat()}\n"
                                         f"resume_after_crash {resume}\n", encoding="utf-8")
    frames = load_all(mode, clean_dir)
    t = compute(frames)  # nothing about results is printed before all 13 are done
    if mode == "holdout":
        t.to_csv(clean_dir / RESULTS, index=False)
    else:
        t.to_csv(Path(out_dir or clean_dir) / RESULTS_DEV, index=False)
    return t


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dev", action="store_true")
    g.add_argument("--holdout", action="store_true")
    ap.add_argument("--resume-after-crash", action="store_true")
    a = ap.parse_args()
    mode = "holdout" if a.holdout else "dev"
    if a.resume_after_crash and mode != "holdout":
        raise SystemExit("--resume-after-crash applies to --holdout only")
    t = run(mode, resume=a.resume_after_crash)
    print("== Phase 8 run report\n" + header(mode, CLEAN))
    print(f"\n== 13 tests ({mode}); families BH-corrected separately; dates resampled in blocks, B = 2000, seed 5424\n")
    print(report(t))
    if mode == "dev":
        print(f"\n  wrote {CLEAN / RESULTS_DEV}")
        print("\n== published development values vs dry run (difference = dry − published)")
        print(compare_dev(t).to_string(index=False, float_format=lambda v: f"{v:+.6f}"))
    else:
        print(f"\n  wrote {CLEAN / RESULTS}")


if __name__ == "__main__":
    main()
