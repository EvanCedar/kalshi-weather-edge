# Phase 7 summary: Aim 4 development backtest, handoff for Phase 8

Repo `EvanCedar/kalshi-weather-edge`, as of 2026-11-20 (commit `90e7def`). Development dates only; no holdout row
(target date >= 2025-11-01) was loaded. Rules: CLAUDE.md "Phase 7 pre-registration" (`ba4ec04`). The Phase 8
additions (`8520d02`) were committed after 7c and before any holdout metric. **All Phase 7 results are exploratory
(a dress rehearsal); the confirmatory run is Phase 8.**

## 1. What was done
- **Code:**
  - `scripts/aim4_core.py`: integer-cent fees, the trade rule, longshot rule, profit, cost breakdown, combined-model
    fit/predict, walk-forward windows, mean-profit bootstrap with zero-trade handling, max drawdown.
  - `scripts/test_aim4_core.py`: 21/21 checks on hand-made and simulated data. The null rejection rate is 0.107
    [0.077, 0.147].
  - `scripts/aim4_backtest.py`: `--build`, `--tests`, `--descriptive`, `--by-group`.
- **Universe:** the Aim 2 scored brackets.
  - L28: 8,402 (1,161 in 2024-05..07; **7,241 in the primary window 2024-08-01..2025-10-31**).
  - L16: 5,278 (357; 4,921).
  - Inputs come from `aim2_table` only (bid, ask, valid_type, price, p_model, y = Kalshi result). No join was needed.
- **Arms:**
  - (a) model rule on P_scaled
  - (b) combined model, refit before each month
  - (c) favorite–longshot (buy NO if ask <= 0.10 and bid > 0)
  - (d) no trade
- **Combined arm:** 30 fits (15 months × L28/L16), all converged, with no leakage (training dates < test month).
  It is traded 2024-08..2025-10.
- **Outputs** (`data/clean/`, git-ignored):
  - `aim4_trades.parquet`
  - `aim4_combined_params.parquet`
  - `aim4_tests.csv`
- **Figure:** `figures/aim4_cumulative_pnl_L28.png`.
- **Add-up checks:** all pass. Trades + no-trades = universe; YES + NO = trades; total = M × trades; BH q-values are
  monotone.

## 2. Results (exploratory)
**Primary** (items 7–8): L28, 1× fee, primary window. M = mean profit per trade ($ per contract), with a date-block
bootstrap (B = 2000, seed 5424).

| Arm | Trades | Dates | M | 95% CI | p | BH q | Edge |
|---|---|---|---|---|---|---|---|
| (a) model | 4,364 | 453 | −0.0197 | [−0.0322, −0.0063] | 0.003 | 0.008 | no (significantly **negative**) |
| (b) combined | 1,956 | 447 | +0.0083 | [−0.0103, +0.0260] | 0.389 | 0.389 | no |
| (c) longshot | 1,884 | 437 | −0.0093 | [−0.0167, −0.0023] | 0.005 | 0.008 | no (significantly **negative**) |

**Conclusion:** no arm has an edge on development.
- **Combining:** walk-forward combining improves Brier over the price by only about 0.0002 out of sample, against
  b_w ≈ 0.35 in sample (Phase 5).
- **Model arm:** it would earn about +1.5¢ per trade at the mid, but loses it to the half-spread (1.9¢) and the fee
  (1.6¢).
- **Significantly negative is not an edge:** the model and longshot arms have q < 0.10 with M < 0. Under item 8 that
  is "no edge" (significantly negative), not a positive finding.

**All 12 configurations** (item 11; primary window):

| Config | Trades | YES/NO | Mean cost | Win rate | Total $ | M [95% CI] | p | Max DD $ |
|---|---|---|---|---|---|---|---|---|
| (a) L28 1× | 4,364 | 2,020/2,344 | 0.436 | 0.432 | −85.77 | −0.0197 [−0.0322, −0.0063] | 0.003 | 86.41 |
| (b) L28 1× | 1,956 | 647/1,309 | 0.659 | 0.683 | +16.23 | +0.0083 [−0.0103, +0.0260] | 0.389 | 9.75 |
| (c) L28 1× | 1,884 | 0/1,884 | 0.974 | 0.975 | −17.51 | −0.0093 [−0.0167, −0.0023] | 0.005 | 19.39 |
| (a) L28 2× | 4,014 | 1,863/2,151 | 0.430 | 0.428 | −114.15 | −0.0284 [−0.0413, −0.0149] | 0.001 | 114.61 |
| (b) L28 2× | 1,405 | 430/975 | 0.682 | 0.712 | +5.29 | +0.0038 [−0.0171, +0.0239] | 0.735 | 12.04 |
| (c) L28 2× | 1,884 | 0/1,884 | 0.974 | 0.975 | −17.93 | −0.0095 [−0.0169, −0.0026] | 0.005 | 19.77 |
| (a) L16 1× | 2,922 | 1,552/1,370 | 0.359 | 0.339 | −99.13 | −0.0339 [−0.0470, −0.0215] | 0.001 | 100.57 |
| (b) L16 1× | 1,391 | 470/921 | 0.757 | 0.778 | +8.12 | +0.0058 [−0.0134, +0.0243] | 0.601 | 12.84 |
| (c) L16 1× | 1,335 | 0/1,335 | 0.975 | 0.979 | −7.42 | −0.0056 [−0.0133, +0.0015] | 0.132 | 10.18 |
| (a) L16 2× | 2,753 | 1,476/1,277 | 0.350 | 0.332 | −113.63 | −0.0413 [−0.0547, −0.0286] | 0.001 | 114.44 |
| (b) L16 2× | 1,039 | 304/735 | 0.791 | 0.805 | −9.70 | −0.0093 [−0.0309, +0.0118] | 0.378 | 17.22 |
| (c) L16 2× | 1,335 | 0/1,335 | 0.975 | 0.979 | −7.78 | −0.0058 [−0.0136, +0.0011] | 0.114 | 10.42 |

Descriptive windows for arms (a) and (c) at L28, 1×:

| Window | Model | Longshot |
|---|---|---|
| 2024-05..07 | +0.011 [−0.023, +0.047] | −0.027 |
| 2024-05..2025-10 | −0.016 [−0.028, −0.003] | −0.010 [−0.017, −0.004] |

**Cost breakdown on the same trades** (L28, 1×):

| Arm | M at mid, no fee | M at quote, no fee | M at quote + fee | Half-spread | Fee |
|---|---|---|---|---|---|
| (a) model | +0.0153 | −0.0041 | −0.0197 | 1.9¢ | 1.6¢ |
| (b) combined | +0.0425 | +0.0243 | +0.0083 | 1.8¢ | 1.6¢ |
| (c) longshot | +0.0178 | +0.0007 | −0.0093 | 1.7¢ | 1.0¢ |

- **At L16**, the model arm is already negative at the mid (−0.0022).
- **The longshot arm** roughly breaks even at the bid (+0.0007), in line with the Phase 5 post-hoc finding; the fee
  makes it a loss.

**By city** (descriptive, computed after the Phase 7d amendment; 1× fee; M [95% CI]):

| Config | CHI | MIA | NY |
|---|---|---|---|
| (a) model L28 | −0.036 [−0.054, −0.015] | +0.018 [−0.005, +0.043] | −0.033 [−0.051, −0.014] |
| (b) combined L28 | +0.001 [−0.028, +0.030] | +0.025 [−0.006, +0.055] | −0.009 [−0.044, +0.024] |
| (c) longshot L28 | −0.001 [−0.012, +0.009] | −0.010 [−0.023, +0.001] | −0.017 [−0.030, −0.004] |
| (a) model L16 | −0.034 [−0.050, −0.018] | −0.006 [−0.044, +0.035] | −0.050 [−0.069, −0.029] |
| (b) combined L16 | +0.018 [−0.006, +0.042] | −0.024 [−0.070, +0.019] | +0.011 [−0.033, +0.057] |
| (c) longshot L16 | −0.003 [−0.016, +0.008] | −0.017 [−0.034, −0.001] | +0.002 [−0.010, +0.011] |

- At L28, Miami's model arm makes +5.5¢ at the mid, +3.4¢ at the quote without fee and +1.8¢ with the fee. Both
  Miami CIs at L28 include 0.
- At L16 Miami is negative for both arms, so the Miami pattern does not carry across decision times.

**By season** (item-15 tables on development; descriptive, after the amendment). Seasons are by target date:
- DJF = Dec 2024–Feb 2025
- MAM = Mar–May 2025
- JJA = Aug 2024 + Jun–Aug 2025
- SON = Sep–Nov 2024 + Sep–Oct 2025

| Season (all cities) | (a) model M [CI] | (b) combined M [CI] | (c) longshot M [CI] | Headline Δ [CI] |
|---|---|---|---|---|
| DJF | −0.007 [−0.034, +0.021] | +0.011 [−0.020, +0.044] | −0.015 [−0.033, −0.000] | −0.00002 [−0.0022, +0.0021] |
| MAM | −0.014 [−0.042, +0.013] | +0.008 [−0.030, +0.045] | −0.011 [−0.028, +0.005] | −0.00080 [−0.0025, +0.0010] |
| JJA | −0.020 [−0.044, +0.005] | +0.031 [−0.008, +0.070] | −0.007 [−0.021, +0.004] | −0.00073 [−0.0022, +0.0007] |
| SON | −0.032 [−0.055, −0.006] | −0.013 [−0.047, +0.023] | −0.006 [−0.017, +0.005] | +0.00069 [−0.0011, +0.0024] |

- **City × season** (12 cells per arm, printed by `--by-group`): every cell is noisy. Two cells have CIs excluding 0,
  in opposite directions: MIA-MAM combined +0.081 [+0.012, +0.151] and NY-MAM combined −0.067 [−0.125, −0.013].
  - The headline Δ CI excludes 0 only in MIA-MAM (−0.0040, combined better) and NY-MAM (+0.0021, combined worse).
  - With 48 cells, a few such cells are expected by chance.
- **Activity** (L28 scored brackets):
  - The two-sided spread is 3.7–4.5¢ (median 4¢), widest in SON.
  - The one-sided share falls from 20% (DJF/MAM) to 14% (SON).
  - Median cumulative volume is highest in DJF (825 contracts) and lowest in MAM (315).
  - Miami-MAM has the most one-sided quotes (31%) and the least volume (200).

**Combined coefficients by test month** (walk-forward; L28 / L16):

| Test month | a | b_m | b_w | n_train |
|---|---|---|---|---|
| 2024-08 | 0.40 / 0.68 | 0.56 / 0.89 | **0.77 / 0.76** | 1,161 / 357 |
| 2024-12 | 0.33 / 0.40 | 0.81 / 1.00 | 0.51 / 0.42 | 2,772 / 1,158 |
| 2025-04 | 0.26 / 0.34 | 0.93 / 1.14 | 0.35 / 0.29 | 4,800 / 2,387 |
| 2025-10 | 0.25 / 0.24 | 0.96 / 1.12 | **0.30 / 0.18** | 5,842 / 4,068 |

b_w falls steadily as the training window grows to 365 days. The full monthly table is printed by `--build`.

**Dress rehearsal of the Phase 8 headline test** (item 10):

| Decision time | n | Brier(p_c) | Brier(price) | Δ [95% CI] | p |
|---|---|---|---|---|---|
| L28 | 7,241 | 0.11187 | 0.11205 | −0.00017 [−0.00102, +0.00071] | 0.68 |
| L16 | 4,921 | 0.08914 | 0.08932 | −0.00018 [−0.00101, +0.00065] | 0.70 |

**Figure** (`figures/aim4_cumulative_pnl_L28.png`, L28 1×): the model arm falls steadily to about −$86, longshot
drifts to about −$18, and combined ends near +$16, with most of its gain in 2025.

## 3. Surprises and caveats
- **Not a fresh test.** Phase 5 had shown how the model and longshot rules would do on these dates, and the combined
  arm was added because of Phase 5 item 18. Development Aim 4 results are a dress rehearsal only.
- **Significantly negative ≠ edge.** The model and longshot arms have q < 0.10 with M < 0. Under item 8 they have
  "no edge"; they lose money after costs.
- **Low power.** The development CI half-widths are about ±0.0009 for the headline Brier Δ and about ±1.8¢ per trade
  for the combined arm's M. The holdout has a similar size. A null holdout result would bound the forecast's added
  value, not show that it is zero.
- **Coefficient drift.** The 2024-08..12 fits had less than 365 days of training data, with b_w up to 0.77. Every
  holdout month has a full 365-day window, where development fits give b_w ≈ 0.3.
- **Miami was chosen after looking (winner's curse).** It was picked as the best of three cities on development
  (model +1.8¢, combined +2.5¢ at L28, CIs including 0). The Phase 8 Miami family checks it on the holdout, and a
  smaller effect is expected. Miami is negative at L16.
- **The overpricing sits inside the spread.** The favorite–longshot overpricing is about half the spread (Phase 5),
  so NO at the bid breaks even and the fee makes it a loss.
- **Season and city × season cells are many and noisy** (48 cells). Any "significant" cell on development is
  expected by chance.

## 4. Open questions for Phase 8 (execution only; the test list is fixed by items 12–16)
1. **Holdout data completeness through 2026-11-11.**
   - Hourly candles: Phase 2 skipped the 36 still-open markets (target dates 2026-11-12/13), so candles cover
     target dates <= 2026-11-11.
   - MOS and CLI were fetched through 2026-11-12.
   - Kalshi `result` for all holdout events.
   - Do we confirm with a counts-only check, without refetching? Is anything to be refetched (e.g. late CLI
     corrections)?
2. **Holdout modes.**
   - `aim1_walkforward.py`: test months 2025-11..2026-11, trailing 365 days.
   - `aim2_build.py`: the holdout window, same rules.
   - `aim4_backtest.py`: the item-12 continuation of the combined walk-forward.
   - Implement as flags writing separate `*_holdout` files, with code and simulated checks committed before the run?
3. **Order of runs:**
   1. Aim 1 holdout predictions
   2. Aim 2 table
   3. combined walk-forward
   4. all 13 tests once, in a single script
   5. descriptives (item 15 season tables, with and without Jul 5–Sep 4 2026)
4. **Jul 5–Sep 4 2026 exclusion:** for "with and without", does "without" drop those target dates from every family
   or only from reporting? (Item 12 says Aim 4 is reported with and without; Phase 1 says all holdout results.)
5. **Outputs:**
   - `data/clean/*_holdout.parquet`
   - a single `phase8_results.csv` with all 13 tests
   - `docs/phase8_summary.md`
6. **Test list:** confirm it is exactly the 13 tests of item 16 (Aim 1: 1; Aim 2: 6; headline: 1; Aim 4: 3;
   Miami: 2), each run once, with BH applied within each family only.
