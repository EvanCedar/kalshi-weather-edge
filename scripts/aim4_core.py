"""Phase 7 (Aim 4) core functions. Pure functions, no file I/O. Rules: CLAUDE.md "Phase 7 pre-registration".

- integer-cent fees (1x, 2x), trade decision for a probability, favorite–longshot rule, profit per trade
- cost breakdown (mid / quote without fee / quote with fee) on the same trades
- combined model y ~ a + b_m·logit(price) + b_w·logit(p_model): fit (BFGS) / predict; walk-forward windows
- mean profit per trade M with a date-block ratio bootstrap (zero-trade handling) and the two-sided p; max drawdown
BH q-values and the date draws are imported from aim2_core; the bootstrap p formula from aim3_core.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize

from aim2_core import B, SEED, bh_qvalues, draw_dates  # noqa: F401  (bh_qvalues re-exported for callers)
from aim3_core import _p as two_sided_p

CLIP = (0.005, 0.995)
COST_BINS = [0.0, 0.10, 0.30, 0.70, 0.90, 1.0]
COST_LABELS = ["[0.00,0.10)", "[0.10,0.30)", "[0.30,0.70)", "[0.70,0.90)", "[0.90,1.00]"]
WF_FLOOR = pd.Timestamp("2024-05-01")
MIN_WINDOW_DAYS = 90


# ---------- prices and fees (integer cents) ----------
def cents(x):
    """Dollar prices -> integer cents (quotes are whole cents; round to kill float noise)."""
    return np.rint(np.asarray(x, float) * 100).astype(np.int64)


def fee_cents(C, mult=1):
    """ceil(7·mult·C·(100 − C) / 10000) in integer arithmetic (mult = 1, 2; 0 = no fee)."""
    C = np.asarray(C, np.int64)
    num = 7 * mult * C * (100 - C)
    return -(-num // 10000)


# ---------- decisions ----------
def decide(p, bid, ask, mult=1):
    """Item 4: YES if p > ask + fee(ask) (needs ask < 1); else NO if 1 − p > (1 − bid) + fee(1 − bid) (needs bid > 0);
    else no trade. Strict. Returns an object array of 'YES' / 'NO' / None."""
    p = np.asarray(p, float)
    a, b = cents(ask), cents(bid)
    yes_ok = (a < 100) & (p > (a + fee_cents(a, mult)) / 100)
    no_cost = 100 - b
    no_ok = (b > 0) & ((1 - p) > (no_cost + fee_cents(no_cost, mult)) / 100)
    return np.select([yes_ok, no_ok], ["YES", "NO"], None).astype(object)


def longshot(bid, ask):
    """Arm (c): buy NO if YES ask <= 0.10 and bid > 0."""
    a, b = cents(ask), cents(bid)
    return np.where((a <= 10) & (b > 0), "NO", None).astype(object)


def profit(side, y, bid, ask, mult=1):
    """Item 3: YES pays ask + fee(ask), NO pays (1 − bid) + fee(1 − bid); held to settlement. No trade -> 0."""
    side = np.asarray(side, object)
    y = np.asarray(y, float)
    a, b = cents(ask), cents(bid)
    py = y - (a + fee_cents(a, mult)) / 100
    nc = 100 - b
    pn = (1 - y) - (nc + fee_cents(nc, mult)) / 100
    return np.select([side == "YES", side == "NO"], [py, pn], 0.0)


def cost(side, bid, ask):
    """Contract cost in dollars (YES: ask; NO: 1 − bid); NaN if no trade."""
    side = np.asarray(side, object)
    return np.select([side == "YES", side == "NO"], [cents(ask) / 100, (100 - cents(bid)) / 100], np.nan)


def breakdown(side, y, bid, ask, price, mult=1):
    """Item 9 cost breakdown on the SAME trades: profit at the mid without fee (YES cost = price, NO cost = 1 − price),
    at the quote without fee, at the quote with the fee."""
    side = np.asarray(side, object)
    y = np.asarray(y, float)
    price = np.asarray(price, float)
    mid = np.select([side == "YES", side == "NO"], [y - price, (1 - y) - (1 - price)], 0.0)
    return {"mid_nofee": mid, "quote_nofee": profit(side, y, bid, ask, 0), "quote_fee": profit(side, y, bid, ask, mult)}


# ---------- combined model ----------
def logit(p):
    p = np.clip(np.asarray(p, float), *CLIP)
    return np.log(p / (1 - p))


def design(price, p_model):
    return np.column_stack([np.ones(len(price)), logit(price), logit(p_model)])


def fit_combined(price, p_model, y):
    """Unpenalized logistic MLE, BFGS, start (a, b_m, b_w) = (0, 1, 0). Returns (coef, converged)."""
    X, y = design(price, p_model), np.asarray(y, float)

    def nll(beta):
        z = X @ beta
        return -np.sum(y * z - np.logaddexp(0, z)), -(X.T @ (y - 1 / (1 + np.exp(-z))))

    res = minimize(nll, np.array([0.0, 1.0, 0.0]), jac=True, method="BFGS")
    return res.x, bool(res.success)


def predict_combined(coef, price, p_model):
    return 1 / (1 + np.exp(-(design(price, p_model) @ np.asarray(coef))))


def wf_windows(test_months, floor=WF_FLOOR, min_days=MIN_WINDOW_DAYS):
    """Item 5b / 12: for each test month m, training target dates in [max(floor, m − 365 days), m); traded iff the
    window spans >= min_days. Holdout months continue the same rule (floor no longer binds)."""
    rows = []
    for tm in pd.PeriodIndex(test_months, freq="M"):
        m = tm.start_time
        start = max(floor, m - pd.Timedelta(days=365))
        rows.append({"test_month": str(tm), "m": m, "train_start": start, "train_end_excl": m,
                     "span_days": (m - start).days, "traded": (m - start).days >= min_days})
    return pd.DataFrame(rows)


# ---------- metric, bootstrap, drawdown ----------
def mean_profit_bootstrap(dates, traded, prof, n_boot=B, seed=SEED):
    """Item 7: M = Σ profit / #trades over the universe rows (all dates are resampling units, traded or not).
    Date-block bootstrap: M* recomputed as a ratio; a resample with 0 trades has M* = 0. 0 trades overall:
    M = NA, p = 1."""
    d = pd.DataFrame({"date": np.asarray(dates), "t": np.asarray(traded, bool).astype(float),
                      "x": np.where(np.asarray(traded, bool), np.asarray(prof, float), 0.0)})
    per = d.groupby("date")[["x", "t"]].sum()
    xs, ts = per["x"].to_numpy(), per["t"].to_numpy()
    n_tr = int(ts.sum())
    if n_tr == 0:
        return {"M": np.nan, "ci_lo": np.nan, "ci_hi": np.nan, "p": 1.0, "share_lt0": np.nan, "n_trades": 0,
                "n_dates": int((ts > 0).sum()), "boot": np.zeros(n_boot)}
    idx = draw_dates(len(per), n_boot, seed)
    num, den = xs[idx].sum(1), ts[idx].sum(1)
    boot = np.divide(num, den, out=np.zeros(n_boot), where=den > 0)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"M": float(xs.sum() / n_tr), "ci_lo": float(lo), "ci_hi": float(hi), "p": two_sided_p(boot, n_boot),
            "share_lt0": float((boot < 0).mean()), "n_trades": n_tr, "n_dates": int((ts > 0).sum()), "boot": boot}


def max_drawdown(daily_pnl):
    """Largest peak-to-trough fall of cumulative daily P&L (starting from 0), in dollars (>= 0)."""
    cum = np.concatenate([[0.0], np.cumsum(np.asarray(daily_pnl, float))])
    return float(np.max(np.maximum.accumulate(cum) - cum))


def cost_bin(c):
    c = np.round(np.asarray(c, float), 9)
    i = np.searchsorted(COST_BINS[1:-1], c, side="right")
    out = np.array(COST_LABELS, dtype=object)[np.clip(i, 0, len(COST_LABELS) - 1)]
    out[np.isnan(c)] = None
    return out
