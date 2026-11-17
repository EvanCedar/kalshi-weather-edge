"""Phase 5 (Aim 2) core functions: Brier, ladder normalization + log loss, paired date-block bootstrap, BH q-values,
price / disagreement / reliability bins. Pure functions, no file I/O. Rules: CLAUDE.md "Phase 5 pre-registration".
"""
import numpy as np
import pandas as pd

CLIP = (0.005, 0.995)
B, SEED = 2000, 5424
PRICE_EDGES = [0.0, 0.10, 0.30, 0.70, 0.90, 1.0]
PRICE_LABELS = ["[0.00,0.10)", "[0.10,0.30)", "[0.30,0.70)", "[0.70,0.90)", "[0.90,1.00]"]
DIS_LABELS = ["(-inf,-0.10]", "(-0.10,-0.03]", "(-0.03,0.03)", "[0.03,0.10)", "[0.10,inf)"]
REL_EDGES = [0, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0]
_ROUND = 9  # round before binning so float noise (e.g. 0.13 − 0.10 = 0.030000000000000013) cannot cross an edge


# ---------- scores ----------
def brier_terms(p, y):
    """Per-bracket squared error (p − y)^2; Brier = mean of these."""
    return (np.asarray(p, float) - np.asarray(y, float)) ** 2


def brier(p, y):
    return float(brier_terms(p, y).mean())


def normalize_ladder(df, pcol, key="event_ticker"):
    """p / sum of p over the event's brackets (before any clip)."""
    return df[pcol] / df.groupby(key)[pcol].transform("sum")


def ladder_logloss_terms(df, pcol, ycol="y", key="event_ticker"):
    """Per event: −log(clip(p of the bracket with y = 1)). df must already hold the normalized p in pcol.
    Returns a frame with key, target_date, loss (one row per event). Exactly one y = 1 per event is required."""
    win = df[df[ycol] == 1]
    assert win[key].is_unique and win[key].nunique() == df[key].nunique(), "need exactly one winner per event"
    return pd.DataFrame({key: win[key].to_numpy(), "target_date": win["target_date"].to_numpy(),
                         "loss": -np.log(np.clip(win[pcol].to_numpy(float), *CLIP))})


# ---------- paired date-block bootstrap ----------
def draw_dates(n_dates, n_boot=B, seed=SEED):
    """Indices of resampled dates (n_boot x n_dates). Seed reset on every call (one call per test)."""
    return np.random.default_rng(seed).integers(0, n_dates, size=(n_boot, n_dates))


def bootstrap_mean(dates, values, n_boot=B, seed=SEED):
    """Paired date-block bootstrap of a mean over units (brackets or events). values = per-unit paired difference
    (e.g. Brier_model term − Brier_market term). Whole dates are resampled: delta* = sum of the values of the drawn
    dates / number of units of the drawn dates, which equals the mean over all units of the resampled dates."""
    d = pd.DataFrame({"date": np.asarray(dates), "v": np.asarray(values, float)})
    per = d.groupby("date")["v"].agg(["sum", "size"])
    sums, cnts = per["sum"].to_numpy(), per["size"].to_numpy()
    point = sums.sum() / cnts.sum()
    idx = draw_dates(len(sums), n_boot, seed)
    boot = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    n_le, n_ge = int((boot <= 0).sum()), int((boot >= 0).sum())
    p = min(1.0, 2 * min((1 + n_le) / (n_boot + 1), (1 + n_ge) / (n_boot + 1)))
    return {"delta": float(point), "ci_lo": float(lo), "ci_hi": float(hi), "share_lt0": float((boot < 0).mean()),
            "p": float(p), "n_units": int(cnts.sum()), "n_dates": int(len(sums)), "boot": boot}


# ---------- Benjamini–Hochberg ----------
def bh_qvalues(p):
    """Monotone BH q-values in the original order: q_(i) = min_{j >= i} p_(j)·m/j, capped at 1."""
    p = np.asarray(p, float)
    m = len(p)
    order = np.argsort(p)
    raw = p[order] * m / np.arange(1, m + 1)
    q_sorted = np.minimum.accumulate(raw[::-1])[::-1]
    q = np.empty(m)
    q[order] = np.minimum(q_sorted, 1.0)
    return q


# ---------- bins ----------
def price_bin(price):
    """[0,0.10), [0.10,0.30), [0.30,0.70), [0.70,0.90), [0.90,1.00] (left-closed; 1.00 in the last bin)."""
    x = np.round(np.asarray(price, float), _ROUND)
    i = np.searchsorted(PRICE_EDGES[1:-1], x, side="right")  # number of inner edges <= x
    out = np.array(PRICE_LABELS, dtype=object)[i]
    out[(x < 0) | (x > 1) | np.isnan(x)] = None
    return out


def disagreement_bin(d):
    """d = p_model − price: (−inf,−0.10], (−0.10,−0.03], (−0.03,0.03), [0.03,0.10), [0.10,inf) (item 13, as written)."""
    x = np.round(np.asarray(d, float), _ROUND)
    cond = [x <= -0.10, (x > -0.10) & (x <= -0.03), (x > -0.03) & (x < 0.03), (x >= 0.03) & (x < 0.10), x >= 0.10]
    return np.select(cond, DIS_LABELS, default=None).astype(object)


def reliability_bin(p):
    """Aim 1 bins [0,.05,.1,...,.9,1], left-closed, 1.00 in the last bin."""
    x = np.round(np.asarray(p, float), _ROUND)
    i = np.searchsorted(REL_EDGES[1:-1], x, side="right")
    labels = np.array([f"{REL_EDGES[k]:.2f}-{REL_EDGES[k + 1]:.2f}" for k in range(len(REL_EDGES) - 1)], dtype=object)
    return labels[i]
