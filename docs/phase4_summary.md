# Phase 4 summary: Aim 1 results, handoff for Phase 5 planning

Repo `EvanCedar/kalshi-weather-edge`, as of 2026-11-16 (commit `e2a514f`). Development dates only; the holdout
(>= 2025-11-01) was not loaded, fit, predicted or scored. Rules: CLAUDE.md "Phase 4 pre-registration" (`c65fcea`,
committed before any real-label fit; model code + simulated tests `1473c17` also before).

## 1. What was done
- **Code:**
  - `scripts/aim1_models.py`: OLS μ, P_fixed, P_scaled (MLE), climatology, bracket probabilities, metrics.
  - `scripts/test_aim1_models.py`: 8/8 checks on simulated data.
  - `scripts/aim1_walkforward.py`: folds and fit/predict.
  - `scripts/aim1_evaluate.py`: metrics, bootstrap, reliability, lag sensitivity.
- **Folds:** 18 test months, 2024-05..2025-10. Each trains on the trailing 365 days; the first fold has 356 days.
  - 1,068–1,095 training city-days per fold.
  - **1,646 test city-days** per decision time (9,876 brackets), on 549 dates.
  - No leakage: every training date precedes its test month, and no holdout row was loaded.
- **Ladders:** all 2,712 development ladders are contiguous, so every label falls in exactly one bracket.
- **Outputs** (`data/clean/`, git-ignored): `aim1_predictions[_lag60].parquet` (29,628 rows) and
  `aim1_params[_lag60].parquet` (54 fits, all converged).
- **Figure:** `figures/aim1_reliability_L28.png`.

## 2. Results (exploratory on development; confirmatory test on the holdout in Phase 8)
**Hypothesis:** σ scaled by forecast uncertainty (XND) beats fixed σ. Supported. NBS–MAV disagreement adds about
nothing (c2 ≈ 0).

Ladder log loss (LL) by decision time; Δ = P_scaled − P_fixed:

| Decision time | P_fixed LL | P_scaled LL | Climatology LL | Δ [95% CI, date blocks] |
|---|---|---|---|---|
| L36 (secondary) | 1.441 | 1.397 | 2.526 | −0.044 [−0.055, −0.034] |
| **L28 (PRIMARY)** | **1.379** | **1.331** | 2.526 | **−0.048 [−0.060, −0.036]**, share Δ<0 = 1.00 |
| L16 (secondary) | 1.337 | 1.289 | 2.526 | −0.048 [−0.061, −0.035] |

- **Post-hoc robustness at L28** (NOT pre-registered): with calendar-week blocks (79 weeks), the CI is [−0.059, −0.037].
- **Other L28 metrics:**
  - Brier: 0.1167 (P_fixed) vs 0.1144 (P_scaled).
  - MAE of μ: 1.60 °F for both (they share μ).
  - 80% coverage: 0.84 for both, so the intervals are slightly too wide.
- **L28 by city and year** (descriptive): Δ < 0 everywhere.

  | Group | MAE | Δ |
  |---|---|---|
  | CHI | 1.90 °F | −0.045 |
  | MIA | 1.10 °F | −0.042 |
  | NY | 1.81 °F | −0.056 |
  | 2024 (May–Dec) | 1.48 °F | −0.030 |
  | 2025 (Jan–Oct) | 1.71 °F | −0.062 |

  2025 was harder, and the scaled σ helped more there.
- **P_scaled vs climatology at L28:** −1.19 [−1.24, −1.14].
- **Reliability at L28:**
  - P_fixed and P_scaled track the diagonal from 0 to 0.5, which covers 98% of brackets.
  - P_fixed overpredicts the 5–20% bins (0.071 predicted vs 0.047 observed); P_scaled is closer (0.075 vs 0.064).
  - Above 0.6 there are fewer than 30 brackets per bin, so those bins are noisy.
  - Climatology's curve slopes downward. Kalshi centers each ladder near the forecast, so the middle brackets win
    more often than climatology expects.
- **Coefficients (L28, across the 18 folds):**
  - **μ:** NBS weight about 0.80, MAV about 0.18. City intercepts are +1 to +2 °F and fall about 0.7 °F over
    2024–25: the forecasts ran cold, less so over time.
  - **σ (XND):** c1 ≈ +0.21 per SD and is > 0 in 18/18 folds, so one SD more XND means about 24% wider σ.
  - **σ (city):** c_MIA ≈ −0.39 (Miami is more predictable); c_NY ≈ 0.
  - **σ (disagreement):** c2 ≈ −0.01 and is > 0 in only 9/18 folds. At L16 it is +0.06 and > 0 in all folds.
  - **Share of variation in log σ:** XND 0.22 SD, city 0.18, disagreement 0.03.
  - σ_scaled / σ_fixed spans 0.70–1.40 (p5–p95).
- **Lag +60 min:**
  - MAV changes on 461/1,646 L28 city-days; NBS on none.
  - LL: P_fixed 1.379, P_scaled 1.330.
  - Δ = −0.049 [−0.061, −0.038]; the selection is unchanged.
  - It barely matters because MAV carries little weight.
- **Selection rule:** **the weather model is P_scaled** (dev L28 LL 1.331 vs 1.379).

## 3. Surprises and caveats
- The forecast-disagreement half of the σ hypothesis fails at L36 and L28. Only XND carries it.
- The 80% intervals cover 84%, so they are slightly too wide. The gain comes from where σ is wide or narrow, not
  from its average size.
- Intercept drift (forecasts running cold, less over time) means a fixed long training window would be biased.
  The trailing 365-day refit handles this.
- Forecast window vs CLI day: NBS covers 12Z–06Z and the MAV window is unverified. This is a documented
  limitation with no fix.

## 4. Open questions for Phase 5 (Aim 2)
1. **Development window:** model probabilities exist only for 2024-05..2025-10. Either restrict Aim 2 to those
   months, in which case the 3d by-year amendment's "2023 May–Dec" disappears, or add out-of-sample predictions
   for 2023-05..2024-04 (which have no prior training data).
2. **Model ladder for log loss:** clipping makes model probabilities sum to 1.00–1.02. Renormalize them when
   comparing with normalized market prices on full ladders, or use them as they are?
3. **Settlement mismatch:** Aim 2 scores on Kalshi `result`, but the model was trained on CLI labels. One dev test
   date has a different winning bracket (MIA 2024-11-27). Score on `result` as registered?
4. **BH family:** what is the exact list of Aim 2 tests? 3 decision times × primary Brier only, or also secondary
   log loss and price-bin reliability?
5. **Price-bin reliability:** bin by the market's raw `price` (valid brackets), with the model's probability in the
   same bins?
6. **"Market overtakes the model near close":** only L36 → L28 → L16 remain. Run a trend test across the three, or
   report it descriptively?
