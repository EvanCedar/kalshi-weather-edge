"""Phase 6 (Aim 3) core functions. Pure functions, no file I/O. Rules: CLAUDE.md "Phase 6 pre-registration".

- release times (R = NBS runtime + 1:08), previous-run lookup with gap, latest MAV as of R (5:45 lag)
- bracket probabilities from a fitted Aim 1 P_scaled fold (aim1_params row), Δp
- as-of quotes from 1-minute candles (last candle with end <= t; mid only if bid > 0 and ask < 1)
- r_k, absorption A_k = Σ r_k / Σ |Δp| and its date-block bootstrap (ratio of means; difference of two ratios)
- multinomial logistic regression with an L2 penalty, leave-one-month-out CV, metrics (log loss, accuracy, AUC)
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import norm, rankdata

from aim2_core import B, SEED, draw_dates

RELEASE_LAG = pd.Timedelta(minutes=68)  # NBS cycle + 1:08 (observed median)
MAV_LAG = pd.Timedelta(hours=5, minutes=45)  # conservative look-ahead lag (Phase 2g)
NBS_CYCLES = (1, 7, 13, 19)
HORIZONS = (5, 15, 30, 60, 120, 180)
CLIP = (0.005, 0.995)
CLASSES = ("down", "flat", "up")


# ---------- releases and news ----------
def release_time(runtime):
    return runtime + RELEASE_LAG


def previous_runs(runs):
    """runs: station, target_date, runtime, txn, xnd (only rows with non-null txn for that target date).
    Adds prev_runtime / prev_txn / prev_xnd / gap_h = the previous run (in runtime order) for the same station and
    target date. A missing run is simply absent, so the lookup skips it and the gap shows it."""
    r = runs.sort_values(["station", "target_date", "runtime"]).copy()
    g = r.groupby(["station", "target_date"])
    r["prev_runtime"] = g["runtime"].shift(1)
    r["prev_txn"] = g["txn"].shift(1)
    r["prev_xnd"] = g["xnd"].shift(1)
    r["gap_h"] = (r["runtime"] - r["prev_runtime"]).dt.total_seconds() / 3600
    r["d_txn"] = r["txn"] - r["prev_txn"]
    return r


def latest_mav(events, mav):
    """events: station, target_date, R. mav: station, target_date, runtime, mav. As-of: latest MAV run with
    runtime + 5:45 <= R and a value for that target date (backward only)."""
    m = mav.assign(avail=mav["runtime"] + MAV_LAG).sort_values("avail")
    e = events.sort_values("R")
    out = pd.merge_asof(e, m[["station", "target_date", "avail", "runtime", "mav"]].rename(
        columns={"runtime": "mav_runtime"}), left_on="R", right_on="avail", by=["station", "target_date"],
        direction="backward")
    return out.drop(columns="avail")


def p_scaled(par, city, nbs, mav, xnd, lo, hi, clip=True):
    """P_scaled bracket probability from one fitted Aim 1 fold (a row of aim1_params): μ from the OLS, log σ from the
    scale model with the fold's training standardization. Vectorized over arrays of equal length."""
    city = np.asarray(city)
    nbs, mav, xnd = (np.asarray(x, float) for x in (nbs, mav, xnd))
    icpt = np.select([city == c for c in ("CHI", "MIA", "NY")], [par["icpt_CHI"], par["icpt_MIA"], par["icpt_NY"]],
                     np.nan)
    mu = icpt + par["b_nbs"] * nbs + par["b_mav"] * mav
    zx = (xnd - par["z_mean_xnd"]) / par["z_sd_xnd"]
    zd = (np.abs(nbs - mav) - par["z_mean_absdiff"]) / par["z_sd_absdiff"]
    ls = par["c0"] + np.select([city == "MIA", city == "NY"], [par["c_MIA"], par["c_NY"]], 0.0) \
        + par["c1_xnd"] * zx + par["c2_absdiff"] * zd
    s = np.exp(ls)
    p = norm.cdf((np.asarray(hi, float) - mu) / s) - norm.cdf((np.asarray(lo, float) - mu) / s)
    return np.clip(p, *CLIP) if clip else p


# ---------- as-of quotes ----------
def asof_quotes(candles, ticker, times):
    """candles: one ticker's rows sorted by end_period_ts (bid_close, ask_close). Returns bid, ask, mid, age_min at
    each query time t, using the last candle with end_period_ts <= t (never a later candle). mid is NaN unless
    bid > 0 and ask < 1. Before the first candle everything is NaN."""
    ts = candles["end_period_ts"].dt.tz_convert(None).to_numpy().astype("datetime64[ns]")
    q = pd.DatetimeIndex(pd.to_datetime(times, utc=True)).tz_convert(None).to_numpy().astype("datetime64[ns]")
    i = np.searchsorted(ts, q, side="right") - 1  # last index with ts <= t
    ok = i >= 0
    bid = np.where(ok, candles["bid_close"].to_numpy(float)[np.clip(i, 0, None)], np.nan)
    ask = np.where(ok, candles["ask_close"].to_numpy(float)[np.clip(i, 0, None)], np.nan)
    age = np.where(ok, (q - ts[np.clip(i, 0, None)]) / np.timedelta64(1, "m"), np.nan)
    mid = np.where((bid > 0) & (ask < 1), (bid + ask) / 2, np.nan)
    return pd.DataFrame({"ticker": ticker, "t": pd.to_datetime(q, utc=True), "bid": bid, "ask": ask, "mid": mid,
                         "age_min": age})


def signed_responses(mid_pre, mid_at, d):
    """r_k = d·(mid(R + k) − mid(R − 5)); NaN where either mid is missing (dropped at that horizon only)."""
    return np.asarray(d, float) * (np.asarray(mid_at, float) - np.asarray(mid_pre, float))


# ---------- absorption and its bootstrap ----------
def _per_date(dates, num, den):
    d = pd.DataFrame({"date": np.asarray(dates), "n": np.asarray(num, float), "d": np.asarray(den, float)})
    d = d[np.isfinite(d["n"]) & np.isfinite(d["d"])]  # a bracket-event without a mid at R + k is dropped
    return d.groupby("date")[["n", "d"]].sum()


def _p(boot, n_boot):
    n_le, n_ge = int((boot <= 0).sum()), int((boot >= 0).sum())
    return min(1.0, 2 * min((1 + n_le) / (n_boot + 1), (1 + n_ge) / (n_boot + 1)))


def ratio_bootstrap(dates, num, den, n_boot=B, seed=SEED):
    """A = Σ num / Σ den (ratio of means) with a date-block bootstrap (whole dates resampled; seed reset per call)."""
    per = _per_date(dates, num, den)
    n, d = per["n"].to_numpy(), per["d"].to_numpy()
    idx = draw_dates(len(per), n_boot, seed)
    boot = n[idx].sum(1) / d[idx].sum(1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"est": float(n.sum() / d.sum()), "ci_lo": float(lo), "ci_hi": float(hi),
            "share_lt0": float((boot < 0).mean()), "p": _p(boot, n_boot), "n_dates": len(per), "boot": boot}


def ratio_diff_bootstrap(dates, num, den, in_a, n_boot=B, seed=SEED):
    """A(group a) − A(group b) with the SAME date draws for both groups (paired over dates); in_a = bool per row."""
    in_a = np.asarray(in_a, bool)
    pa, pb = _per_date(np.asarray(dates)[in_a], np.asarray(num)[in_a], np.asarray(den)[in_a]), \
        _per_date(np.asarray(dates)[~in_a], np.asarray(num)[~in_a], np.asarray(den)[~in_a])
    allx = pa.join(pb, how="outer", lsuffix="_a", rsuffix="_b").fillna(0.0)
    na, da, nb, db = (allx[c].to_numpy() for c in ("n_a", "d_a", "n_b", "d_b"))
    idx = draw_dates(len(allx), n_boot, seed)
    boot = na[idx].sum(1) / da[idx].sum(1) - nb[idx].sum(1) / db[idx].sum(1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"est": float(na.sum() / da.sum() - nb.sum() / db.sum()), "ci_lo": float(lo), "ci_hi": float(hi),
            "share_lt0": float((boot < 0).mean()), "p": _p(boot, n_boot), "n_dates": len(allx), "boot": boot}


# ---------- multinomial logistic regression (L2) ----------
def direction_label(change, thr=0.01):
    """up (>= +0.01), down (<= −0.01), flat otherwise; NaN change -> None."""
    c = np.round(np.asarray(change, float), 9)
    return np.select([c >= thr, c <= -thr, np.isfinite(c)], ["up", "down", "flat"], None).astype(object)


def standardize_fit(X):
    mu, sd = X.mean(0), X.std(0, ddof=0)
    return mu, np.where(sd > 0, sd, 1.0)


def _softmax(Z):
    Z = Z - Z.max(1, keepdims=True)
    E = np.exp(Z)
    return E / E.sum(1, keepdims=True)


def fit_mlr(X, y, lam, K=3):
    """Multinomial LR, reference class = last ('up' -> K−1 free coefficient vectors, identifiable at λ = 0).
    Objective = mean NLL + (λ/2)·||W||² over non-intercept weights. X already standardized. y = int codes 0..K−1."""
    n, p = X.shape
    Xa = np.column_stack([np.ones(n), X])
    Y = np.eye(K)[y]

    def obj(w):
        W = np.column_stack([w.reshape(p + 1, K - 1), np.zeros(p + 1)])
        P = _softmax(Xa @ W)
        nll = -np.sum(Y * np.log(np.clip(P, 1e-300, None))) / n
        G = Xa.T @ (P - Y) / n
        pen = W[1:, :K - 1]
        f = nll + 0.5 * lam * np.sum(pen ** 2)
        G = G[:, :K - 1]
        G[1:] += lam * pen
        return f, G.ravel()

    res = minimize(obj, np.zeros((p + 1) * (K - 1)), jac=True, method="L-BFGS-B", options={"maxiter": 2000})
    W = np.column_stack([res.x.reshape(p + 1, K - 1), np.zeros(p + 1)])
    return W, bool(res.success)


def predict_mlr(W, X):
    return _softmax(np.column_stack([np.ones(len(X)), X]) @ W)


def log_loss(P, y):
    return float(-np.mean(np.log(np.clip(P[np.arange(len(y)), y], 1e-15, None))))


def macro_auc(P, y, K=3):
    """Macro one-vs-rest ROC AUC (Mann–Whitney via ranks, ties averaged); classes absent in y are skipped."""
    aucs = []
    for k in range(K):
        pos = y == k
        npos, nneg = pos.sum(), (~pos).sum()
        if npos == 0 or nneg == 0:
            continue
        r = rankdata(P[:, k])
        aucs.append((r[pos].sum() - npos * (npos + 1) / 2) / (npos * nneg))
    return float(np.mean(aucs))


def lomo_cv(X, y, months, lams, K=3):
    """Leave-one-month-out CV log loss on the training months; standardization fit on the other months each time.
    Returns a frame lam -> pooled held-out log loss (mean over all held-out rows) and per-month losses."""
    rows = []
    for lam in lams:
        losses, n_tot = [], 0
        for m in np.unique(months):
            tr, te = months != m, months == m
            mu, sd = standardize_fit(X[tr])
            W, _ = fit_mlr((X[tr] - mu) / sd, y[tr], lam, K)
            P = predict_mlr(W, (X[te] - mu) / sd)
            losses.append(log_loss(P, y[te]) * te.sum())
            n_tot += te.sum()
        rows.append({"lambda": lam, "cv_logloss": sum(losses) / n_tot})
    return pd.DataFrame(rows)
