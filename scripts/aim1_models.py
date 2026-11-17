"""Phase 4 (Aim 1) model functions: OLS mu, P_fixed sigma, P_scaled sigma (MLE), climatology, bracket
probabilities, metrics. Pure functions; no file I/O. Rules: CLAUDE.md "Phase 4 pre-registration".

Conventions: a frame has columns city, nbs, mav, xnd (and label for training). Brackets have lo/hi intervals
(±0.5 already applied, tails ±inf); a label T is inside a bracket when lo <= T < hi.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import norm

CLIP = (0.005, 0.995)
Z80 = 1.2816  # central 80% interval: mu ± Z80·sigma
CLIM_MARGIN = 10  # climatology support = (min − 10) .. (max + 10)


# ---------- mu: OLS T ~ city dummies + NBS + MAV (shared slopes) ----------
def _x_mu(df, cities):
    X = np.column_stack([(df["city"].to_numpy() == c).astype(float) for c in cities]
                        + [df["nbs"].to_numpy(float), df["mav"].to_numpy(float)])
    return X


def fit_mu(train):
    """Returns {"cities", "intercept" (per city), "b_nbs", "b_mav"}. No global intercept (one per city)."""
    cities = sorted(train["city"].unique())
    beta, *_ = np.linalg.lstsq(_x_mu(train, cities), train["label"].to_numpy(float), rcond=None)
    return {"cities": cities, "intercept": dict(zip(cities, beta[:len(cities)])),
            "b_nbs": beta[-2], "b_mav": beta[-1]}


def predict_mu(p, df):
    icpt = df["city"].map(p["intercept"]).to_numpy(float)  # unseen city -> NaN
    return icpt + p["b_nbs"] * df["nbs"].to_numpy(float) + p["b_mav"] * df["mav"].to_numpy(float)


# ---------- P_fixed: sigma_city = SD (ddof=1) of training residuals ----------
def fit_sigma_fixed(train, mu):
    r = train["label"].to_numpy(float) - mu
    return pd.Series(r).groupby(train["city"].to_numpy()).std(ddof=1).to_dict()


def predict_sigma_fixed(sig, df):
    return df["city"].map(sig).to_numpy(float)


# ---------- P_scaled: log sigma = c0 + c_city + c1 z(XND) + c2 z(|NBS−MAV|), Gaussian MLE ----------
def _raw_s(df):
    return np.column_stack([df["xnd"].to_numpy(float), (df["nbs"] - df["mav"]).abs().to_numpy(float)])


def _x_sigma(df, p):
    z = (_raw_s(df) - p["z_mean"]) / p["z_sd"]  # standardization fit on training window only
    dummies = [(df["city"].to_numpy() == c).astype(float) for c in p["cities"][1:]]  # first city = baseline
    return np.column_stack([np.ones(len(df))] + dummies + [z[:, 0], z[:, 1]])


def fit_sigma_scaled(train, mu):
    """Minimize sum(log sigma + r^2 / (2 sigma^2)) with mu fixed. Returns params incl. coef names."""
    cities = sorted(train["city"].unique())
    raw = _raw_s(train)
    p = {"cities": cities, "z_mean": raw.mean(axis=0), "z_sd": raw.std(axis=0, ddof=1)}
    X = _x_sigma(train, p)
    r2 = (train["label"].to_numpy(float) - mu) ** 2

    def nll(c):
        ls = X @ c
        e = r2 * np.exp(-2 * ls)
        return np.sum(ls + 0.5 * e), X.T @ (1.0 - e)

    c_start = np.zeros(X.shape[1])
    c_start[0] = np.log(np.sqrt(r2.mean()))  # log pooled residual SD (mu fixed, so RMS of residuals)
    res = minimize(nll, c_start, jac=True, method="L-BFGS-B")
    p["coef"] = res.x
    p["names"] = ["c0"] + [f"c_{c}" for c in cities[1:]] + ["c1_xnd", "c2_absdiff"]
    p["converged"] = bool(res.success)
    p["nll"] = float(res.fun)
    return p


def predict_sigma_scaled(p, df):
    return np.exp(_x_sigma(df, p) @ p["coef"])


# ---------- climatology: city x calendar month, Laplace +1 over (min−10)..(max+10) ----------
def fit_clim(train):
    """train: city, target_date, label. Returns {(city, month): (support ints, probs)}."""
    out = {}
    t = train.assign(month=train["target_date"].dt.month, k=np.rint(train["label"]).astype(int))
    for (city, month), g in t.groupby(["city", "month"]):
        support = np.arange(g["k"].min() - CLIM_MARGIN, g["k"].max() + CLIM_MARGIN + 1)
        counts = g["k"].value_counts().reindex(support, fill_value=0).to_numpy() + 1
        out[(city, month)] = (support, counts / counts.sum())
    return out


def predict_clim(clim, df):
    """df: city, target_date, lo, hi (one row per bracket). Missing (city, month) -> NaN."""
    p = np.full(len(df), np.nan)
    month = df["target_date"].dt.month.to_numpy()
    for i, (city, m, lo, hi) in enumerate(zip(df["city"], month, df["lo"], df["hi"])):
        if (city, m) in clim:
            k, pr = clim[(city, m)]
            p[i] = pr[(k >= lo) & (k < hi)].sum()
    return p


# ---------- bracket probabilities ----------
def bracket_prob(mu, sigma, lo, hi, clip=True):
    p = norm.cdf((np.asarray(hi, float) - mu) / sigma) - norm.cdf((np.asarray(lo, float) - mu) / sigma)
    return np.clip(p, *CLIP) if clip else p


def winning(label, lo, hi):
    label = np.asarray(label, float)
    return ((label >= np.asarray(lo, float)) & (label < np.asarray(hi, float))).astype(int)


# ---------- metrics ----------
def scores(b, pcol, mucol=None, sigcol=None, key=("city", "target_date")):
    """b: one row per bracket with key cols, y, label and pcol (clipped probs).
    Ladder log loss = mean over city-days of −log p(winning bracket); Brier = mean over bracket rows of (p − y)^2;
    MAE of mu and 80% coverage per city-day. City-days with no winning bracket are counted, not scored."""
    key = list(key)
    win = b[b["y"] == 1]
    n_win = win.groupby(key).size()
    out = {"ladder_logloss": float(-np.log(win[pcol]).mean()),
           "brier": float(((b[pcol] - b["y"]) ** 2).mean()),
           "n_citydays": int(b.groupby(key).ngroups),
           "n_no_winner": int(b.groupby(key).ngroups - len(n_win)),
           "n_multi_winner": int((n_win > 1).sum()),
           "n_brackets": int(len(b))}
    if mucol is not None:
        cd = b.drop_duplicates(key)
        err = cd["label"] - cd[mucol]
        out["mae_mu"] = float(err.abs().mean())
        if sigcol is not None:
            out["cover80"] = float((err.abs() <= Z80 * cd[sigcol]).mean())
    return out
