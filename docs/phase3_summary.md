# Phase 3 summary: handoff for Phase 4 planning

Repo `EvanCedar/kalshi-weather-edge`, as of 2026-11-16 (commit `06bdc12`). No forecast-vs-label or
model-vs-market metric has been computed on any date. All QA below is market-side or forecast-availability only.

## 1. Final pre-registered rules (after all amendments; full text in CLAUDE.md)

- **Periods:** development = target dates 2023-05-11 .. 2025-10-31; holdout = 2025-11-01 .. 2026-11-11 (fixed).
- **Decision times** (local clock, DST-aware): **L36** = 12:00 day before (Aim 2 only); **L28** = 20:00 day before
  (PRIMARY, all aims); **L16** = 08:00 target day (secondary). L6/L2 dropped (amendment 2026-11-16).
- **Lags:** NBS 1:45, MAV 5:45; sensitivity +60 min (`features_lag60.parquet`).
- **Forecast rule:** per model, the latest run with runtime + lag <= decision time and a non-null max for the target
  date (NBS `txn` / MAV `n_x` at ftime 00Z after the target date). Record runtime, age, `xnd`. No fallback.
- **Market quote:** last hourly candle with end <= decision time; quote age = decision − candle end.
  - Two-sided valid: bid > 0, ask < 1, spread <= 0.10, age <= 6 h → price = mid.
  - One-sided cheap valid: bid = 0, ask <= 0.05, age <= 6 h → price = ask/2. Otherwise invalid.
- **Tradeable (Aim 4):** ask < 1 and age <= 6 h.
- **Full ladder (Aim 2 secondary):** every bracket of the event valid; normalized price = price / ladder sum
  (`all_valid`, `norm_price`). The 3a columns `full_ladder` / `norm_mid` are kept but not used.
- **Other:** clip probabilities to [0.005, 0.995]; duplicate events → keep larger volume (drops `HIGHCHI-24FEB28`);
  labels = CLI, else expiration_value, else drop (Aims 2/4 settle on Kalshi `result`); intervals between F →
  [F−0.5, F+1.5), less X → T < X−0.5, greater X → T > X+0.5; fee = ceil_to_cent(0.07·P·(1−P)), 2× sensitivity.
- **Aim 1 (Phase 4):** walk-forward on development, test months 2024-05..2025-10, refit on the trailing 365 days,
  separate fits per decision time. μ = OLS T ~ city + NBS + MAV. P_fixed = Normal(μ, σ_city); P_scaled = Normal(μ, σ)
  with log σ = c0 + c_city + c1·XND + c2·|NBS−MAV| (Gaussian ML, μ fixed). Climatology reference (city × month,
  Laplace +1). No RBF. Metrics: ladder log loss, Brier, reliability, MAE of μ. PRIMARY: P_scaled vs P_fixed ladder
  log loss at L28, paired date-block bootstrap (B = 2000, seed 5424); exploratory on dev, confirmatory on holdout.
  The model with lower dev log loss at L28 becomes "the weather model" for Aims 2 and 4.
- **Aim 2 (Phase 5):** PRIMARY = per-bracket Brier, model vs market (raw price) on the same valid brackets.
  Secondary: ladder log loss with normalized prices on full ladders only. Reliability by price bin; paired date-block
  bootstrap; BH q < 0.10. Development results are also reported by year (descriptive, no extra tests).

## 2. Tables (`data/clean/`, git-ignored)

| File (script) | Rows | Columns |
|---|---|---|
| `features.parquet`, `features_lag60.parquet` (`build_features.py`) | 11,529 each = 3 cities × 1,281 days × 3 decision times (dev 2,715 / holdout 1,128 per decision time) | city, station, target_date, decision_time, decision_ts, lead_h, split, nbs, nbs_runtime, nbs_age_h, xnd, mav, mav_runtime, mav_age_h, abs_diff, label, label_source, event_ticker, has_event |
| `market_snapshots.parquet` (`build_market_snapshots.py`) | 69,096 = 23,032 markets × 3 (dev 16,264 / holdout 6,768 per decision time) | ticker, event_ticker, city, target_date, decision_time, decision_ts, split, strike_type, floor_strike, cap_strike, lo, hi, has_quote, end_period_ts, quote_age_h, bid, ask, mid, spread, last_trade, cum_volume, valid_type, valid, price, tradeable, full_ladder*, norm_mid*, all_valid, norm_price, result (*not used) |

**Features:** forecasts never missing. Median age: NBS 4/6/6 h, MAV 10/7/7 h (L36/L28/L16). The +60 min lag changes
the MAV run on 10% (L36) and 46% (L28, L16) of rows, because in daylight time NY/MIA's L28/L16 fall 15 min after MAV
availability; NBS changes on <= 0.3%. Labels: CLI 3,833 city-days, expiration_value 8, dropped 2.

## 3. Key QA numbers

Valid share (two- or one-sided), by target year:

| Year | L36 | L28 | L16 |
|---|---|---|---|
| 2023 | 0.660 | 0.573 | 0.205 |
| 2024 | 0.706 | 0.678 | 0.291 |
| 2025 | 0.859 | 0.940 | 0.738 |
| 2026 | 0.990 | 1.000 | 0.996 |

- **One-sided share** adds 5–27 points; it is largest at L16 in 2025–26.
- **Valid dev brackets** (L36 / L28 / L16):
  - 2023: 2,776 / 2,410 / 863
  - 2024: 4,654 / 4,465 / 1,914
  - 2025 (Jan–Oct): 4,622 / 5,106 / 3,773
- **Events with no valid bracket:** L36 3.8%, L28 2.2%, L16 26.2%. The L16 cases are almost all 2023–24.
- **Full ladders** (every bracket valid), share of events per year:
  - L28: 0.06 / 0.19 / 0.81 / 1.00 (2023→2026)
  - L36: 0.13 / 0.25 / 0.67 / 0.98
  - L16: 0.02 / 0.05 / 0.48 / 0.98
- **Sum of prices on full ladders** (median, p5–p95):
  - L36: 1.025 (0.96–1.09), n = 2,022
  - L28: 1.045 (0.99–1.10), n = 2,080
  - L16: 1.035 (0.98–1.09), n = 1,512
- **Consequence:** pooled development Aim 2 results are weighted toward 2025, while the holdout has about 100% coverage.

## 4. Open questions for Phase 4 (Aim 1)

1. **L36 model:** Aim 2 compares model vs market at L36, but the Aim 1 design fits only L28 and L16. Should Aim 1 also
   fit at L36 (same specification, not part of the primary test)?
2. **Climatology on moving ladders:** brackets differ from day to day. Proposal: the empirical distribution of integer
   highs by city × month in the training window, Laplace +1 over the observed range ± a margin, summed over each
   bracket's interval. The range and margin need fixing.
3. **Model probabilities:** P(bracket) = Normal CDF over [lo, hi), ±∞ for the tails, then clip. Confirm there is no
   continuity adjustment beyond the ±0.5 already in the intervals.
4. **First training window:** test month 2024-05 has only about 355 days of history (Start 2023-05-11). Accept, or
   require >= 365 days?
5. **Window mismatch:** NBS `txn` covers 12Z–06Z (it runs past the CLI day's local midnight), and the MAV window is
   unverified. The OLS absorbs mean bias only. Is that acceptable as is, or should there be a documented limitation
   and no fix?
6. **Lag sensitivity scope:** rerun only the PRIMARY Aim 1 comparison on `features_lag60`, or all Aim 1 metrics?
7. **Dropped labels:** 2 city-days (MIA 2024-11-05, 2026-04-11). Confirm they are excluded from both training and
   test.
