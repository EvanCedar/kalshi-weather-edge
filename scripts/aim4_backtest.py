"""Phase 7c: Aim 4 development backtest (exploratory dress rehearsal). Rules: CLAUDE.md "Phase 7 pre-registration".

Run from the repo root, in order:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim4_backtest.py --build
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim4_backtest.py --tests
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/aim4_backtest.py --descriptive

Input: data/clean/aim2_table.parquet (scored brackets; bid, ask, valid_type, price, p_model, y = Kalshi result).
--build       -> data/clean/aim4_trades.parquet (bracket x decision time x arm x fee, no-trade rows included) and
                 data/clean/aim4_combined_params.parquet (walk-forward coefficients per decision time x test month)
--tests       -> data/clean/aim4_tests.csv (item 7–8: arms a/b/c at L28, 1x fee, primary window, BH family of 3)
--descriptive -> items 9–11 tables + figures/aim4_cumulative_pnl_L28.png
No row with target_date >= 2025-11-01 is loaded (asserted).
"""
import argparse
import warnings

import numpy as np
import pandas as pd

import aim2_core as c2
import aim4_core as f
from common import CLEAN

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*generic.*unit.*")
HOLDOUT = pd.Timestamp("2025-11-01")
DTS = ["L28", "L16"]
FEES = [1, 2]
ARMS = {"a": "model", "b": "combined", "c": "longshot"}
PRIMARY = (pd.Timestamp("2024-08-01"), pd.Timestamp("2025-10-31"))
EARLY = (pd.Timestamp("2024-05-01"), pd.Timestamp("2024-07-31"))
FULL = (pd.Timestamp("2024-05-01"), pd.Timestamp("2025-10-31"))
TEST_MONTHS = pd.period_range("2024-05", "2025-10", freq="M")

pd.set_option("display.width", 240)


HOLD_END = pd.Timestamp("2026-11-11")
UCOLS = ["ticker", "event_ticker", "city", "target_date", "decision_time", "bid", "ask", "valid_type", "price",
         "p_model", "scored", "y"]
# Phase 8a items 12/18/21: same functions for both periods. The holdout combined windows [m − 365 d, m) span
# 2025-11-01, so the holdout universe explicitly lists the development aim2_table as a training input.
PERIODS = {
    "dev": {"inputs": ["aim2_table.parquet"], "test_months": TEST_MONTHS, "trade": (EARLY[0], PRIMARY[1]),
            "primary": PRIMARY, "early": EARLY, "suffix": ""},
    "holdout": {"inputs": ["aim2_table.parquet", "aim2_table_holdout.parquet"],
                "test_months": pd.period_range("2025-11", "2026-11", freq="M"), "trade": (HOLDOUT, HOLD_END),
                "primary": (HOLDOUT, HOLD_END), "early": None, "suffix": "_holdout"},
}


def require(path):
    from pathlib import Path
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"required input missing: {path}")
    return path


def load_universe(mode="dev", dts=None, in_dir=None):
    """Scored brackets (item 2) at the given decision times. dev: development table only (no holdout row, asserted);
    holdout: dev table (training windows) + holdout table. Item 24: rows with y missing are never scored."""
    dts = DTS if dts is None else dts
    parts = []
    for name in PERIODS[mode]["inputs"]:
        p = require((in_dir or CLEAN) / name)
        flt = [("target_date", "<", HOLDOUT)] if name == "aim2_table.parquet" else \
            [("target_date", ">=", HOLDOUT), ("target_date", "<=", HOLD_END)]
        t = pd.read_parquet(p, filters=flt, columns=UCOLS)
        if name == "aim2_table.parquet":
            assert t["target_date"].max() < HOLDOUT, "holdout row loaded"
        parts.append(t)
    t = pd.concat(parts, ignore_index=True) if len(parts) > 1 else parts[0]
    u = t[t["scored"] & t["decision_time"].isin(dts)].drop(columns="scored").reset_index(drop=True)  # item 2
    assert u["y"].notna().all(), "scored bracket with missing y (item 24)"
    u["month"] = u["target_date"].dt.to_period("M").astype(str)
    return u


def walk_forward(u, test_months=None, dts=None):
    """Item 5b: refit before each test month on scored brackets in [max(2024-05-01, m − 365 d), m), per decision time."""
    w = f.wf_windows(TEST_MONTHS if test_months is None else test_months)
    dts = DTS if dts is None else dts
    pcs, params = [], []
    for dt in dts:
        x = u[u["decision_time"] == dt]
        for r in w.itertuples():
            if not r.traded:
                continue
            tr = x[(x["target_date"] >= r.train_start) & (x["target_date"] < r.train_end_excl) & x["y"].notna()]
            assert tr["target_date"].max() < r.m, "leakage"
            coef, ok = f.fit_combined(tr["price"], tr["p_model"], tr["y"])
            te = x[x["month"] == r.test_month]
            pcs.append(pd.Series(f.predict_combined(coef, te["price"], te["p_model"]), index=te.index))
            params.append({"decision_time": dt, "test_month": r.test_month, "train_start": r.train_start.date(),
                           "train_max_date": tr["target_date"].max().date(), "n_train": len(tr),
                           "a": coef[0], "b_m": coef[1], "b_w": coef[2], "converged": ok})
    return pd.concat(pcs), pd.DataFrame(params)


def make_trades(u, pc):
    """Arms a/b/c x fee levels on the universe rows (b only where a combined probability exists)."""
    u = u.copy()
    u["p_comb"] = pc
    rows = []
    for mult in FEES:
        for arm, name in ARMS.items():
            x = u if arm != "b" else u[u["p_comb"].notna()]
            p = {"a": x["p_model"], "b": x["p_comb"], "c": None}[arm]
            side = f.longshot(x["bid"], x["ask"]) if arm == "c" else f.decide(p, x["bid"], x["ask"], mult)
            bd = f.breakdown(side, x["y"], x["bid"], x["ask"], x["price"], mult)
            rows.append(x.assign(arm=arm, arm_name=name, fee_mult=mult, p=np.nan if p is None else p, side=side,
                                 traded=side != None,  # noqa: E711
                                 cost=f.cost(side, x["bid"], x["ask"]), profit=bd["quote_fee"],
                                 profit_mid_nofee=bd["mid_nofee"], profit_quote_nofee=bd["quote_nofee"]))
    return pd.concat(rows, ignore_index=True)


def build_period(mode="dev", out_dir=None, in_dir=None, quiet=False):
    """Same code path for both periods (Phase 8a item 18): universe -> walk-forward -> trades on the period's trade
    window -> aim4_trades{suffix}.parquet + aim4_combined_params{suffix}.parquet in out_dir."""
    per = PERIODS[mode]
    u = load_universe(mode, in_dir=in_dir)
    pc, par = walk_forward(u, per["test_months"])
    lo, hi = per["trade"]
    keep = u["target_date"].between(lo, hi)
    tr = make_trades(u[keep].reset_index(drop=True), pc.reindex(u.index)[keep].reset_index(drop=True))
    tr["primary"] = tr["target_date"].between(*per["primary"])
    tr["early"] = tr["target_date"].between(*per["early"]) if per["early"] else False
    out = out_dir or CLEAN
    tr.to_parquet(out / f"aim4_trades{per['suffix']}.parquet", index=False)
    par.to_parquet(out / f"aim4_combined_params{per['suffix']}.parquet", index=False)
    if quiet:
        print(f"  aim4_trades{per['suffix']}.parquet: {len(tr):,} rows, target dates {tr['target_date'].min().date()}.."
              f"{tr['target_date'].max().date()}; aim4_combined_params{per['suffix']}.parquet: {len(par)} fits, "
              f"converged {int(par['converged'].sum())}/{len(par)}, test months {par['test_month'].min()}.."
              f"{par['test_month'].max()}")
    return tr, par


def build():
    u = load_universe()
    pc, par = walk_forward(u)
    u["p_comb"] = pc
    rows = []
    for mult in FEES:
        for arm, name in ARMS.items():
            x = u if arm != "b" else u[u["p_comb"].notna()]  # combined arm exists only in traded months
            p = {"a": x["p_model"], "b": x["p_comb"], "c": None}[arm]
            side = f.longshot(x["bid"], x["ask"]) if arm == "c" else f.decide(p, x["bid"], x["ask"], mult)
            bd = f.breakdown(side, x["y"], x["bid"], x["ask"], x["price"], mult)
            rows.append(x.assign(arm=arm, arm_name=name, fee_mult=mult, p=np.nan if p is None else p, side=side,
                                 traded=side != None,  # noqa: E711
                                 cost=f.cost(side, x["bid"], x["ask"]), profit=bd["quote_fee"],
                                 profit_mid_nofee=bd["mid_nofee"], profit_quote_nofee=bd["quote_nofee"]))
    tr = pd.concat(rows, ignore_index=True)
    tr["primary"] = tr["target_date"].between(*PRIMARY)
    tr["early"] = tr["target_date"].between(*EARLY)
    tr.to_parquet(CLEAN / "aim4_trades.parquet", index=False)
    par.to_parquet(CLEAN / "aim4_combined_params.parquet", index=False)

    print(f"  universe (scored brackets): {len(u):,} rows; dates {u['target_date'].min().date()}..{u['target_date'].max().date()}")
    print("\n== universe brackets per decision time x window")
    win = np.select([u["target_date"].between(*EARLY), u["target_date"].between(*PRIMARY)], ["2024-05..07", "primary"], "other")
    print(pd.crosstab(u["decision_time"], win, margins=True).to_string())
    print("\n== trades per arm x decision time x fee (all dates the arm covers) [YES / NO]")
    g = tr.groupby(["arm_name", "decision_time", "fee_mult"])
    print(pd.DataFrame({"universe": g.size(), "trades": g["traded"].sum(),
                        "YES": g["side"].apply(lambda s: int((s == "YES").sum())),
                        "NO": g["side"].apply(lambda s: int((s == "NO").sum()))}).to_string())
    print("\n== combined arm: months traded per decision time:",
          par.groupby("decision_time")["test_month"].agg(lambda s: f"{s.iloc[0]}..{s.iloc[-1]} ({len(s)})").to_dict())
    print(f"  all fits converged: {par['converged'].all()}; leakage check: max training date < test month start "
          f"for all {len(par)} fits")
    print("\n== combined coefficients by test month (item 9)")
    print(par.pivot_table(index="test_month", columns="decision_time", values=["a", "b_m", "b_w", "n_train"])
          .round(3).to_string())


def load_trades():
    tr = pd.read_parquet(CLEAN / "aim4_trades.parquet")
    assert tr["target_date"].max() < HOLDOUT
    return tr


def config(tr, arm, dt, mult, window="primary"):
    x = tr[(tr["arm"] == arm) & (tr["decision_time"] == dt) & (tr["fee_mult"] == mult)]
    if window == "primary":
        x = x[x["primary"]]
    elif window == "early":
        x = x[x["early"]]
    return x


def tests():
    tr = load_trades()
    rows = []
    for arm in "abc":
        x = config(tr, arm, "L28", 1)
        r = f.mean_profit_bootstrap(x["target_date"], x["traded"], x["profit"])
        rows.append({"arm": f"({arm}) {ARMS[arm]}", "universe": len(x), "n_trades": r["n_trades"],
                     "n_dates": r["n_dates"], "M": r["M"], "ci_lo": r["ci_lo"], "ci_hi": r["ci_hi"],
                     "share_lt0": r["share_lt0"], "p": r["p"]})
    t = pd.DataFrame(rows)
    t["q"] = c2.bh_qvalues(t["p"])
    t["edge"] = np.where((t["q"] < 0.10) & (t["M"] > 0), "yes", "no")
    t.to_csv(CLEAN / "aim4_tests.csv", index=False)
    print("== Aim 4 PRIMARY (items 7–8): L28, 1x fee, target dates 2024-08-01..2025-10-31; M = mean profit per trade ($)")
    print("   BH family of 3; 'edge' iff q < 0.10 and M > 0; exploratory dress rehearsal (not a fresh test)")
    print(t.to_string(index=False, float_format=lambda v: f"{v:+.4f}"))
    order = np.argsort(t["p"].to_numpy())
    print(f"\n  add-up: q monotone in p order: {bool(np.all(np.diff(t['q'].to_numpy()[order]) >= -1e-12))}")


def summary_row(x, label):
    t = x[x["traded"]]
    r = f.mean_profit_bootstrap(x["target_date"], x["traded"], x["profit"])
    daily = t.groupby("target_date")["profit"].sum().sort_index()
    win = np.where(t["side"] == "YES", t["y"] == 1, t["y"] == 0)
    return {"config": label, "universe": len(x), "trades": len(t), "dates": t["target_date"].nunique(),
            "YES": int((t["side"] == "YES").sum()), "NO": int((t["side"] == "NO").sum()),
            "mean_cost": t["cost"].mean(), "win_rate": win.mean() if len(t) else np.nan,
            "total": t["profit"].sum(), "M": r["M"], "M_CI": f"[{r['ci_lo']:+.4f}, {r['ci_hi']:+.4f}]",
            "p": r["p"], "max_dd": f.max_drawdown(daily.to_numpy())}


def descriptive():
    tr = load_trades()
    fmt = lambda v: f"{v:+.4f}"
    print("== item 9/11: every configuration (3 arms x {L28, L16} x {1x, 2x fee}), primary window 2024-08..2025-10")
    rows = [summary_row(config(tr, a, dt, m), f"({a}) {ARMS[a]} {dt} fee{m}x") for dt in DTS for m in FEES for a in "abc"]
    st = pd.DataFrame(rows)
    print(st.to_string(index=False, float_format=fmt))

    print("\n== add-up checks")
    ok = True
    for r in st.itertuples():
        a, dt, m = r.config.split()[0][1], r.config.split()[2], int(r.config.split()[3][3])
        x = config(tr, a, dt, m)
        ok &= (x["traded"].sum() + (~x["traded"]).sum() == len(x)) and (r.YES + r.NO == r.trades)
        ok &= np.isclose(r.total, r.M * r.trades)
    print(f"  trades + no-trades = universe, YES + NO = trades, total = M x trades for all 12 configs: {ok}")

    print("\n== descriptive windows for arms (a), (c): 2024-05..07 (before the combined arm) and 2024-05..2025-10")
    rows = []
    for a in "ac":
        for dt in DTS:
            for m in FEES:
                rows.append(summary_row(config(tr, a, dt, m, "early"), f"({a}) {ARMS[a]} {dt} fee{m}x 2024-05..07"))
                rows.append(summary_row(config(tr, a, dt, m, "full"), f"({a}) {ARMS[a]} {dt} fee{m}x 2024-05..2025-10"))
    print(pd.DataFrame(rows).to_string(index=False, float_format=fmt))

    print("\n== cost breakdown on the SAME trades (selected by the real rule), primary window: M at mid no fee / "
          "quote no fee / quote + fee")
    rows = []
    for dt in DTS:
        for m in FEES:
            for a in "abc":
                t = config(tr, a, dt, m)
                t = t[t["traded"]]
                rows.append({"config": f"({a}) {ARMS[a]} {dt} fee{m}x", "trades": len(t),
                             "M_mid_nofee": t["profit_mid_nofee"].mean(), "M_quote_nofee": t["profit_quote_nofee"].mean(),
                             "M_quote_fee": t["profit"].mean(), "half_spread_cost": (t["profit_mid_nofee"] - t["profit_quote_nofee"]).mean(),
                             "fee_cost": (t["profit_quote_nofee"] - t["profit"]).mean()})
    print(pd.DataFrame(rows).to_string(index=False, float_format=fmt))

    print("\n== by city, by year, by cost bin (primary window): trades / M")
    rows = []
    for dt in DTS:
        for m in FEES:
            for a in "abc":
                t = config(tr, a, dt, m)
                t = t[t["traded"]].assign(year=lambda d: d["target_date"].dt.year,
                                          cbin=lambda d: f.cost_bin(d["cost"]))
                r = {"config": f"({a}) {ARMS[a]} {dt} fee{m}x"}
                for col, keys in [("city", ["CHI", "MIA", "NY"]), ("year", [2024, 2025]), ("cbin", f.COST_LABELS)]:
                    for k in keys:
                        s = t[t[col] == k]["profit"]
                        r[f"{k}"] = f"{len(s)}/{s.mean():+.3f}" if len(s) else "0/—"
                rows.append(r)
    print(pd.DataFrame(rows).to_string(index=False))

    print("\n== combined coefficients by test month (item 9)")
    par = pd.read_parquet(CLEAN / "aim4_combined_params.parquet")
    print(par.pivot_table(index="test_month", columns="decision_time", values=["a", "b_m", "b_w"]).round(3).to_string())

    print("\n== item 10: dress rehearsal of the Phase 8 headline test: Δ = Brier(p_c) − Brier(price), scored brackets, "
          "primary window (negative = combined better)")
    u = tr[(tr["arm"] == "b") & (tr["fee_mult"] == 1) & tr["primary"]]
    rows = []
    for dt in ["L28", "L16"]:
        x = u[u["decision_time"] == dt]
        d = c2.brier_terms(x["p"], x["y"]) - c2.brier_terms(x["price"], x["y"])
        r = c2.bootstrap_mean(x["target_date"], d)
        rows.append({"decision_time": dt, "n": len(x), "dates": r["n_dates"], "Brier_comb": c2.brier(x["p"], x["y"]),
                     "Brier_price": c2.brier(x["price"], x["y"]),
                     "delta [95% CI]": f"{r['delta']:+.5f} [{r['ci_lo']:+.5f}, {r['ci_hi']:+.5f}]", "p": r["p"]})
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda v: f"{v:.5f}"))

    out = figure(tr)
    print(f"\n  figure: {out.relative_to(CLEAN.parents[1])}")


def figure(tr):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 4.6), dpi=120)
    dates = pd.date_range(*PRIMARY, freq="D")
    for a, col in [("a", "#1f77b4"), ("b", "#d62728"), ("c", "#2ca02c")]:
        t = config(tr, a, "L28", 1)
        daily = t[t["traded"]].groupby("target_date")["profit"].sum().reindex(dates, fill_value=0.0)
        ax.plot(dates, daily.cumsum(), color=col, lw=1.4, label=f"({a}) {ARMS[a]} ({int(t['traded'].sum()):,} trades)")
    ax.axhline(0, color="0.5", lw=1, ls="--", label="(d) no trade")
    ax.set_ylabel("cumulative profit ($, 1 contract per trade)")
    ax.set_title("Aim 4 development backtest, L28, 1x fee (exploratory; target dates 2024-08..2025-10)")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    out = CLEAN.parents[1] / "figures" / "aim4_cumulative_pnl_L28.png"
    fig.savefig(out)
    plt.close(fig)
    return out


SEASON = {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM", 6: "JJA", 7: "JJA", 8: "JJA",
          9: "SON", 10: "SON", 11: "SON"}
SEASONS = ["DJF", "MAM", "JJA", "SON"]
CITIES3 = ["CHI", "MIA", "NY"]


def ci(r, key="M", nd=4):
    v = r[key] if key in r else r["delta"]
    return f"{v:+.{nd}f} [{r['ci_lo']:+.{nd}f}, {r['ci_hi']:+.{nd}f}]"


def by_city_table(tr):
    """tr: primary-window trades. By city: arms a/b/c, L28/L16, 1x fee, M with a CI over that city's dates."""
    rows = []
    for dt in DTS:
        for a in "abc":
            for city in CITIES3:
                x = tr[(tr["arm"] == a) & (tr["decision_time"] == dt) & (tr["fee_mult"] == 1) & (tr["city"] == city)]
                t = x[x["traded"]]
                r = f.mean_profit_bootstrap(x["target_date"], x["traded"], x["profit"])
                rows.append({"config": f"({a}) {ARMS[a]} {dt}", "city": city, "trades": len(t),
                             "dates": t["target_date"].nunique(), "YES": int((t["side"] == "YES").sum()),
                             "NO": int((t["side"] == "NO").sum()), "M [95% CI]": ci(r), "p": r["p"],
                             "M_mid_nofee": t["profit_mid_nofee"].mean(), "M_quote_nofee": t["profit_quote_nofee"].mean(),
                             "M_quote_fee": t["profit"].mean()})
    return pd.DataFrame(rows)


def season_tables(tr, sv, extra_groups=()):
    """Item 15 on primary-window trades tr (with a 'season' column) and snapshot cum_volume sv:
    (a) arms at L28 1x, (b) headline Δ at L28, (c) market activity; by season and city x season.
    extra_groups: (label, mask_function) pairs appended as additional rows (e.g. JJA without the pilot dates)."""
    l28 = tr[(tr["decision_time"] == "L28") & (tr["fee_mult"] == 1)]
    groups = [(s, None, None) for s in SEASONS] + [(s, c, None) for c in CITIES3 for s in SEASONS] + \
        [(lab, None, fn) for lab, fn in extra_groups]

    def sel(x, s, c, fn):
        x = fn(x) if fn is not None else x[x["season"] == s]
        return x[x["city"] == c] if c else x

    rows = []
    for s, c, fn in groups:
        r0 = {"season": s, "city": c or "all"}
        for a in "abc":
            x = sel(l28[l28["arm"] == a], s, c, fn)
            r = f.mean_profit_bootstrap(x["target_date"], x["traded"], x["profit"])
            r0[f"({a}) {ARMS[a]}"] = (f"{r['n_trades']}/{r['n_dates']}/" + (ci(r, nd=3) if r["n_trades"] else "NA"))
        rows.append(r0)
    arms = pd.DataFrame(rows)

    u = l28[l28["arm"] == "b"]
    rows = []
    for s, c, fn in groups:
        x = sel(u, s, c, fn)
        r = c2.bootstrap_mean(x["target_date"], c2.brier_terms(x["p"], x["y"]) - c2.brier_terms(x["price"], x["y"]))
        rows.append({"season": s, "city": c or "all", "n": len(x), "dates": r["n_dates"],
                     "delta [95% CI]": ci(r, "delta", 5), "p": r["p"]})
    head = pd.DataFrame(rows)

    act = l28[l28["arm"] == "a"].merge(sv[["ticker", "decision_time", "cum_volume"]], on=["ticker", "decision_time"],
                                        how="left", validate="one_to_one")
    act["spread"] = act["ask"] - act["bid"]
    rows = []
    for s, c, fn in groups:
        x = sel(act, s, c, fn)
        two = x[x["valid_type"] == "two_sided"]["spread"]
        rows.append({"season": s, "city": c or "all", "brackets": len(x), "spread_mean": two.mean(),
                     "spread_median": two.median(), "share_one_sided": (x["valid_type"] == "one_sided").mean(),
                     "median_cum_volume": x["cum_volume"].median()})
    return arms, head, pd.DataFrame(rows)


def by_group():
    """Descriptive, computed after the 2026-11-20 Phase 7d amendment (development only, primary window):
    by city (all arms, L28/L16, 1x fee, with cost breakdown) and the item-15 season tables (development comparison)."""
    tr = load_trades()
    tr = tr[tr["primary"]].copy()
    tr["season"] = tr["target_date"].dt.month.map(SEASON)
    fmt = lambda v: f"{v:+.4f}"
    print("== DESCRIPTIVE (computed after the Phase 7d amendment; development, primary window 2024-08-01..2025-10-31)")
    print("\n-- by city: arms a/b/c, 1x fee (M per trade, 95% date-block CI over that city's dates)")
    print(by_city_table(tr).to_string(index=False, float_format=fmt))
    print("\n-- item-15 tables on development (seasons by target date; Aug 2024 is JJA; development SON = Sep–Nov 2024 "
          "and Sep–Oct 2025;\n   DJF = Dec 2024–Feb 2025; MAM = Mar–May 2025; JJA = Aug 2024 + Jun–Aug 2025)")
    sv = pd.read_parquet(CLEAN / "market_snapshots.parquet", columns=["ticker", "decision_time", "target_date", "cum_volume"],
                         filters=[("target_date", "<", HOLDOUT)])
    arms, head, act = season_tables(tr, sv)
    print("\n   (a) arms at L28, 1x fee: trades / dates / M [95% CI]")
    print(arms.to_string(index=False))
    print("\n   (b) headline Δ = Brier(p_c) − Brier(price) at L28 [95% CI] (scored brackets)")
    print(head.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print("\n   (c) market activity on L28 scored brackets: spread on two-sided quotes, share one-sided, "
          "median cumulative volume (contracts, from market_snapshots)")
    print(act.to_string(index=False, float_format=lambda v: f"{v:.3f}"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--tests", action="store_true")
    ap.add_argument("--descriptive", action="store_true")
    ap.add_argument("--by-group", action="store_true", help="7d: by city + item-15 season tables (development)")
    ap.add_argument("--holdout", action="store_true",
                    help="Phase 8: with --build only; writes aim4_*_holdout.parquet, prints counts only")
    a = ap.parse_args()
    if a.holdout:
        if not a.build or a.tests or a.descriptive or a.by_group:
            raise SystemExit("--holdout is allowed with --build only (tests come from phase8_run.py)")
        build_period("holdout", quiet=True)
        return
    if a.by_group:
        by_group()
    if a.build:
        build()
    if a.tests:
        tests()
    if a.descriptive:
        descriptive()


if __name__ == "__main__":
    main()
