"""Paper figures (plotting only: no new metric, bootstrap or fit). Writes figures/paper/*.png at 300 dpi.

Run from the repo root:
    C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe scripts/paper_figures.py

Sized for a single column (3.5 in wide), fonts >= 9 pt. Reliability curves bin stored probabilities exactly as the
existing figures do; the event-study values are the point estimates A_k = Σ r_k / Σ |Δp| (no bootstrap); P&L curves
are cumulative sums of stored per-trade profits. Never overwrites an existing figure.
"""
import warnings

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

import aim2_evaluate as e2  # noqa: E402
import aim3_evaluate as e3  # noqa: E402
from common import CLEAN  # noqa: E402

warnings.filterwarnings("ignore")
OUT = CLEAN.parents[1] / "figures" / "paper"
W = 3.5  # single-column width (in)
plt.rcParams.update({"font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9, "xtick.labelsize": 8.5,
                     "ytick.labelsize": 8.5, "legend.fontsize": 8.5, "font.family": "DejaVu Sans"})
COL = {"model": "#1f77b4", "market": "#d62728", "combined": "#e8590c", "longshot": "#2ca02c", "none": "0.45",
       "P_fixed": "#1f77b4", "P_scaled": "#ff7f0e", "climatology": "#2ca02c"}
REL_EDGES = [0, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0001]
PERIODS = {"dev": ("Development\n2024-05..2025-10", ""), "holdout": ("Holdout\n2025-11..2026-11-11", "_holdout")}


def save(fig, name):
    path = OUT / name
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def binned(p, y):
    labels = range(len(REL_EDGES) - 1)
    b = pd.cut(p, REL_EDGES, right=False, labels=labels)
    return pd.DataFrame({"p": p, "y": y}).groupby(b, observed=False).agg(mean_pred=("p", "mean"), obs=("y", "mean"),
                                                                        n=("y", "size"))


def rel_panel(ax, curves, title):
    ax.plot([0, 1], [0, 1], color="0.6", lw=0.8, ls="--")
    for name, (p, y) in curves.items():
        t = binned(p, y).dropna(subset=["mean_pred"])
        ax.plot(t["mean_pred"], t["obs"], color=COL[name], lw=1.1)
        big, small = t[t["n"] >= 30], t[t["n"] < 30]
        ax.scatter(big["mean_pred"], big["obs"], color=COL[name], s=9, zorder=3)
        ax.scatter(small["mean_pred"], small["obs"], facecolors="white", edgecolors=COL[name], s=9, lw=0.8, zorder=3)
    ax.set_title(title)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xticks([0, .5, 1], ["0", "0.5", "1"])
    ax.set_yticks([0, .5, 1], ["0", "0.5", "1"])
    ax.set_aspect("equal")


def two_panel_reliability(load, names, labels, fname, xlabel, ylabel, unit):
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.6), sharex=True, sharey=True)
    counts = {}
    for ax, mode in zip(axes, ["dev", "holdout"]):
        curves, n = load(mode)
        counts[mode] = n
        rel_panel(ax, curves, f"{PERIODS[mode][0]}\n{n:,} {unit}")
    axes[0].set_ylabel(ylabel)
    fig.supxlabel(xlabel, fontsize=9, y=0.06)
    handles = [Line2D([], [], color=COL[k], marker="o", ms=3, lw=1.1, label=labels[k]) for k in names]
    handles += [Line2D([], [], color="0.3", marker="o", ms=3, mfc="white", lw=0, label="bin with < 30 brackets"),
                Line2D([], [], color="0.6", ls="--", lw=0.8, label="perfect calibration")]
    fig.legend(handles=handles, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 0.02))
    fig.subplots_adjust(wspace=0.15)
    return save(fig, fname), counts


def fig1():
    def load(mode):
        p = pd.read_parquet(CLEAN / f"aim1_predictions{PERIODS[mode][1]}.parquet")
        p = p[p["decision_time"] == "L28"]
        return {"P_fixed": (p["p_fixed"], p["y"]), "P_scaled": (p["p_scaled"], p["y"]),
                "climatology": (p["p_clim"], p["y"])}, len(p)
    return two_panel_reliability(load, ["P_fixed", "P_scaled", "climatology"],
                                 {"P_fixed": "P_fixed", "P_scaled": "P_scaled", "climatology": "climatology"},
                                 "fig_aim1_reliability_L28.png", "mean predicted probability",
                                 "observed frequency", "brackets (L28)")


def fig2():
    def load(mode):
        t = pd.read_parquet(CLEAN / f"aim2_table{PERIODS[mode][1]}.parquet")
        t = t[(t["decision_time"] == "L28") & t["scored"]]
        return {"model": (t["p_model"], t["y"]), "market": (t["price"], t["y"])}, len(t)
    return two_panel_reliability(load, ["model", "market"], {"model": "model (P_scaled)", "market": "market (price)"},
                                 "fig_aim2_reliability_L28.png", "mean probability (own bin)",
                                 "observed frequency", "brackets (L28)")


def point_A(x, col):
    """Point estimate A = Σ r / Σ |Δp| over rows with r present (as in aim3_core.ratio_bootstrap, no resampling)."""
    m = x[col].notna()
    return float(x.loc[m, col].sum() / x.loc[m, "absdp"].sum())


def fig3():
    e = e3.load()
    t = e[e["cycle"].isin(e3.TEST_CYCLES)]
    z13 = e[(e["cycle"] == "13Z") & e["edt_open_ok"]]
    xs = [-60, -5] + e3.K
    groups = [("pooled 01Z+07Z+19Z", t, "black", "-", 1.6), ("01Z", t[t["cycle"] == "01Z"], "#1f77b4", "-", 1.0),
              ("07Z", t[t["cycle"] == "07Z"], "#2ca02c", "-", 1.0), ("19Z", t[t["cycle"] == "19Z"], "#d62728", "-", 1.0),
              ("13Z (market open;\nexcluded from tests)", z13, "0.45", "--", 1.0)]
    fig, ax = plt.subplots(figsize=(W, 2.5))
    ax.axvspan(-60, -5, color="0.88", zorder=0)
    ax.text(-32.5, 0.215, "pre-release\ndrift\n(placebo)", ha="center", va="top", fontsize=7.5, color="0.3")
    ax.axhline(0, color="0.6", lw=0.8)
    vals = {}
    for name, x, c, ls, lw in groups:
        pre = point_A(x, "r_pre") if x["r_pre"].notna().any() else np.nan
        ys = [-pre, 0.0] + [point_A(x, f"r{k}") for k in e3.K]
        vals[name] = ys
        ax.plot(xs, ys, color=c, ls=ls, lw=lw, marker="o", ms=2.5, label=name)
    ax.set_xlabel("minutes from release")
    ax.set_ylabel(r"absorption $A_k$")
    ax.set_xticks([-60, 0, 60, 120, 180])
    ax.set_xlim(-68, 188)
    fig.legend(*ax.get_legend_handles_labels(), frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.5, -0.04))
    return save(fig, "fig_aim3_event_study.png"), vals


def fig4():
    stored = {"dev": {"a": -85.77, "b": 16.23, "c": -17.51}, "holdout": {"a": -108.10, "b": 31.66, "c": -4.86}}
    spans = {"dev": ("2024-08-01", "2025-10-31"), "holdout": ("2025-11-01", "2026-11-11")}
    names = {"a": ("(a) model", COL["model"]), "b": ("(b) combined", COL["combined"]), "c": ("(c) longshot", COL["longshot"])}
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.6), sharey=True)
    finals, ok = {}, True
    for ax, mode in zip(axes, ["dev", "holdout"]):
        tr = pd.read_parquet(CLEAN / f"aim4_trades{PERIODS[mode][1]}.parquet")
        tr = tr[tr["primary"] & (tr["decision_time"] == "L28") & (tr["fee_mult"] == 1)]
        dates = pd.date_range(*spans[mode], freq="D")
        for a, (lab, c) in names.items():
            x = tr[(tr["arm"] == a) & tr["traded"]]
            cum = x.groupby("target_date")["profit"].sum().reindex(dates, fill_value=0.0).cumsum()
            ax.plot(dates, cum, color=c, lw=1.1, label=lab)
            finals[(mode, a)] = round(float(cum.iloc[-1]), 2)
            ok &= abs(finals[(mode, a)] - stored[mode][a]) < 0.005
        ax.axhline(0, color=COL["none"], lw=0.9, ls="--", label="(d) no trade")
        ax.set_title(PERIODS[mode][0].replace("2024-05", "2024-08"))
        ax.xaxis.set_major_locator(matplotlib.dates.MonthLocator(bymonth=[1, 7]))
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%y-%m"))
        ax.tick_params(axis="x", labelsize=7.5)
    axes[0].set_ylabel("cumulative profit ($ per contract)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 0.02))
    fig.subplots_adjust(wspace=0.08)
    return save(fig, "fig_aim4_cumulative_pnl_L28.png"), finals, stored, ok


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p1, c1 = fig1()
    print(f"{p1.name}: brackets dev {c1['dev']:,}, holdout {c1['holdout']:,}")
    p2, c2 = fig2()
    print(f"{p2.name}: scored brackets dev {c2['dev']:,}, holdout {c2['holdout']:,}")
    p3, v3 = fig3()
    print(f"{p3.name}: A_k (pre[sign flipped], -5, 5, 15, 30, 60, 120, 180)")
    for k, v in v3.items():
        print(f"  {k:40s} " + " ".join(f"{x:+.3f}" for x in v))
    p4, fin, st, ok = fig4()
    print(f"{p4.name}: final cumulative profit vs stored totals")
    for (mode, a), v in fin.items():
        print(f"  {mode:8s} arm ({a}): plotted {v:+.2f}  stored {st[mode][a]:+.2f}  {'OK' if abs(v - st[mode][a]) < 0.005 else 'MISMATCH'}")
    if not ok:
        raise SystemExit("MISMATCH between plotted final P&L and stored totals")
    print("  all final values match")


if __name__ == "__main__":
    main()
