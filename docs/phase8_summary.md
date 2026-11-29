# Phase 8 summary: the confirmatory holdout run (run once, 2026-11-29)

Repo `EvanCedar/kalshi-weather-edge`. Holdout = target dates 2025-11-01..2026-11-11. Rules: CLAUDE.md, Phase 7
pre-registration items 12–16 and the Phase 8 amendments, items 17–24. Every test was run once; no rule, window or
code path was changed after the run.

## 1. What was run
- **Commits:**

  | Commit | Content |
  |---|---|
  | `4bb581f` | 8a execution amendment, items 17–23 |
  | `6f6bcef` | 8b counts-only completeness check |
  | `e2fdb82` | item 24 (no-yes events) |
  | `0cd5c89` | 8c holdout modes, reproduction check, run scripts |
  | `9b9cb2b` | HEAD at the run (8c log) |
  | `f9a583f` | holdout figures |

- **Before the run:**
  - All 8 development outputs reproduced with max |diff| = 0.
  - The dry run reproduced every published development value: exactly for Aim 2 and Aim 4, and to printed precision
    for Aim 1, the headline and Miami.
  - 26/26 unit checks passed.
- **Data (8b, counts only):**
  - 1,128 events and 6,768 markets, all with hourly candles.
  - CLI labels on 1,127 of 1,128 city-days (MIA 2026-04-11 missing, so it is dropped from Aim 1).
  - NBS and MAV present at all 3,384 decision rows.
  - Missing runs: NBS 2026-02-22 07Z and 2026-11-03 12Z..11-04 12Z (forecast age up to 36 h around the gap), and MAV
    2026-09-20 00Z. None of these are on IEM.
- **Item 24:** KXHIGHMIA-26APR11 settled B78.5 and B80.5 as 'scalar' and the other four brackets as 'no', with no
  yes. It is unscored in Aims 2/4, the headline and Miami: 6 brackets per decision time, with y missing.
- **Holdout builds** (all from commit `9b9cb2b`):
  - Aim 1: 20,286 bracket rows on 1,127 city-days; 39/39 fits converged (plus the same for lag +60).
  - Aim 2: 20,304 rows; scored brackets L36 / L28 / L16 = 6,628 / 6,730 / 6,716.
  - Aim 4: 80,676 trade rows; 26/26 combined fits converged.
- **Run:** `phase8_run.py --holdout`, run once at 2026-11-29 22:52 UTC from commit `9b9cb2b`.
  - `phase8_results.csv` SHA-256: `566836deac1f87799cda30e3bd4a8bfb6fedbe0a047a90b5304bf679af8fe63b`.
  - Input SHA-256: aim1 `e127ff28…`, aim2 `a8d66ce6…`, aim4 `15796106…`.

## 2. Confirmatory results
Families are BH-corrected separately. Bootstrap: date blocks, B = 2000, seed 5424. For Aim 4 and Miami, the estimate
is M = mean profit per trade ($/contract).

| Family | Test | n (dates; units) | Estimate | 95% CI | p | q | Verdict |
|---|---|---|---|---|---|---|---|
| Aim 1 | P_scaled − P_fixed ladder LL, L28 | 376; 1,127 city-days | −0.03947 | [−0.05793, −0.02201] | 0.001 | 0.001 | supported |
| Aim 2 | Brier model − market, L36 | 373; 6,628 brackets | +0.01154 | [+0.00933, +0.01390] | 0.001 | 0.001 | model and market differ: market more accurate |
| Aim 2 | Brier model − market, L28 | 375; 6,730 brackets | +0.01291 | [+0.01058, +0.01535] | 0.001 | 0.001 | model and market differ: market more accurate |
| Aim 2 | Brier model − market, L16 | 376; 6,716 brackets | +0.02110 | [+0.01810, +0.02414] | 0.001 | 0.001 | model and market differ: market more accurate |
| Aim 2 | ladder LL model − market, L36 | 371; 1,080 events | +0.19118 | [+0.15744, +0.22631] | 0.001 | 0.001 | model and market differ: market more accurate |
| Aim 2 | ladder LL model − market, L28 | 374; 1,112 events | +0.22069 | [+0.18579, +0.25648] | 0.001 | 0.001 | model and market differ: market more accurate |
| Aim 2 | ladder LL model − market, L16 | 376; 1,083 events | +0.31015 | [+0.27217, +0.34872] | 0.001 | 0.001 | model and market differ: market more accurate |
| Headline | Brier(p_c) − Brier(price), L28 | 375; 6,730 brackets | −0.00023 | [−0.00075, +0.00033] | 0.432 | 0.432 | not supported |
| Aim 4 | (a) model, L28, 1× fee | 375; 4,929 trades | −0.02193 | [−0.03197, −0.01196] | 0.001 | 0.003 | significantly negative (no edge) |
| Aim 4 | (b) combined, L28, 1× fee | 375; 1,906 trades | +0.01661 | [+0.00057, +0.03251] | 0.043 | 0.065 | has an edge |
| Aim 4 | (c) longshot, L28, 1× fee | 375; 2,560 trades | −0.00190 | [−0.00797, +0.00383] | 0.542 | 0.542 | no edge detected |
| Miami | (a) model, L28, 1× fee, MIA | 374; 1,358 trades | −0.00024 | [−0.02177, +0.02217] | 1.000 | 1.000 | no edge detected |
| Miami | (b) combined, L28, 1× fee, MIA | 374; 846 trades | +0.03351 | [+0.00628, +0.05991] | 0.023 | 0.046 | has an edge |

**Development estimates for comparison** (exploratory; the `phase8_run.py --dev` dry run, which matches the
published Phase 4–7 values):

| Test | Development estimate [95% CI] |
|---|---|
| Aim 1 L28 | −0.0476 [−0.0595, −0.0361] |
| Aim 2 Brier L36 / L28 / L16 | +0.0066 / +0.0076 / +0.0185 |
| Aim 2 ladder LL L36 / L28 / L16 | +0.094 / +0.115 / +0.277 |
| Headline | −0.00017 [−0.00102, +0.00071] (p 0.68) |
| Aim 4 model / combined / longshot | −0.0197 / +0.0083 [−0.0103, +0.0260] / −0.0093 |
| Miami model / combined | +0.0184 / +0.0251 [−0.0059, +0.0552] |

## 3. Interpretation (registered wording plus plain facts)
- **Aim 1 replicates.** σ scaled by forecast uncertainty beats fixed σ: Δ −0.039 on the holdout vs −0.048 on
  development.
- **Aim 2:** the market is more accurate at every decision time, and the gap is larger than on development.
  - Brier gap +0.012 / +0.013 / +0.021 vs +0.007 / +0.008 / +0.019.
  - Ladder LL gap +0.19 / +0.22 / +0.31 vs +0.09 / +0.12 / +0.28.
- **Headline: not supported.** Combining price and forecast does not improve accuracy (Δ −0.00023, CI includes 0).
- **The combined arm "has an edge" by the registered rule (q 0.065 < 0.10, M > 0), but the evidence is marginal:**
  - The CI lower bound is +0.0006.
  - Without the pilot dates (item 20) the CI includes 0: +0.0165 [−0.0010, +0.0334].
  - At 2× fee the CI touches 0: +0.0194 [+0.0000, +0.0375].
  - At L16 it is negative: −0.0084 [−0.0243, +0.0074].
  - The Miami combined result is not independent of the all-city result, because Miami trades are part of it.
- **The model arm is significantly negative** (no edge). The longshot arm and the Miami model arm show no edge.

## 4. Descriptives (item 22.5; descriptive only, never fed back into any test)
Tables are in `data/clean/phase8_desc_holdout/`.

**Aim 4, 12 configurations** (M, primary window = all holdout dates):

| Config | Model | Combined | Longshot |
|---|---|---|---|
| L28 1× | −0.0219 | +0.0166 [+0.0006, +0.0325] | −0.0019 |
| L28 2× | −0.0304 | +0.0194 [+0.0000, +0.0375] | −0.0025 |
| L16 1× | −0.0281 | −0.0084 [−0.0243, +0.0074] | −0.0051 |
| L16 2× | −0.0334 | −0.0037 | −0.0058 |

**Cost breakdown** (L28 1×; M at mid with no fee / at quote with no fee / at quote with fee):

| Arm | Mid, no fee | Quote, no fee | Quote + fee |
|---|---|---|---|
| Model | +0.0006 | −0.0074 | −0.0219 |
| Combined | +0.0384 | +0.0310 | +0.0166 |
| Longshot | +0.0148 | +0.0081 | −0.0019 |

The combined arm's half-spread cost is about 0.7¢ per trade on the holdout, against 1.8¢ on development.

**By city** (L28 1×):

| Arm | CHI | MIA | NY |
|---|---|---|---|
| Combined | −0.0040 | +0.0335 | +0.0116 |
| Model | −0.0262 | −0.0002 | −0.0345 |
| Longshot | +0.0041 | −0.0011 | −0.0087 |

At L16 the combined arm is CHI −0.0281, MIA −0.0037, NY +0.0056.

**Seasons** (item 15; combined L28 1×, all cities):
- DJF +0.019 [−0.009, +0.050], MAM +0.020 [−0.010, +0.049], JJA +0.008, SON +0.016.
- JJA without the pilot dates: +0.004 [−0.064, +0.066] (34 dates).
- No all-city season CI excludes 0 for the combined arm. The model arm is negative in JJA and SON.
- The headline Δ CI includes 0 in every all-city season.

**Item 20** (the 13 tests without 2026-07-05..09-04; estimates and CIs only):
- Aim 1 −0.0468 [−0.0681, −0.0261].
- Aim 2 Brier +0.0124 / +0.0132 / +0.0238.
- Headline −0.0002 [−0.0008, +0.0005].
- Combined +0.0165 [−0.0010, +0.0334].
- Miami combined +0.0350 [+0.0073, +0.0621].

**Lag +60 (item 23):** Aim 1 −0.0391 [−0.0580, −0.0215]; Aim 2 Δ_B +0.0117 / +0.0130 / +0.0215.

**Headline Δ at other decision times:** L36 −0.0006 [−0.0012, +0.0001]; L16 −0.0001 [−0.0006, +0.0005].

**Combined coefficients by holdout month** (registered descriptive): b_w at L28 falls from 0.29 (2025-11) to 0.10
(2026-11), and at L16 from 0.16 to 0.05. b_m is about 1.0–1.14 at L28 and 1.15–1.26 at L16.

**Figures:** `figures/aim1_reliability_L28_holdout.png`, `figures/aim2_reliability_{L36,L28,L16}_holdout.png`.

## 5. POST-HOC (after Phase 8d; not pre-registered)
**Spread check** (`scripts/phase8_posthoc_spread.py`; market side only, no outcome, model or profit):
- **The narrowing is real and gradual.** The median two-sided spread at L28 by target month:

  | Target months | Median two-sided spread |
  |---|---|
  | 2024-05..10 | 5–7¢ |
  | 2024-11..2025-09 | 4¢ |
  | 2025-10 | 3¢ |
  | 2025-11 | 2¢ |
  | 2025-12..2026-11 | 1¢ |

  The share of two-sided quotes at exactly 1¢ rose from 2–5% (2024) to 52–90% (2026).
- **It is not a data artifact.**
  - The candle source switches from the historical to the live endpoint at target date 2026-09-12, and the spread is
    1¢ on both sides of that date.
  - Bid and ask are in dollars in [0, 1] in both sources, with 0% of values off the whole-cent grid.
  - Sampled raw candles look normal.
- **Consequence:** the holdout trading costs were far lower than on development. That likely helps explain why the
  combined arm cleared costs on the holdout but not on development. This is an observation, not a test.

**Post-hoc ideas (not run):**
1. A by-period comparison of trading costs (spread and fee) and of the combined arm's M under development-era
   spreads.
2. Why the combined arm is negative at L16 on the holdout but positive on development: a per-decision-time look at
   coefficients and trades. b_w at L16 falls to about 0.05.

## 6. Limitations for the paper
- **One holdout year** (376 dates).
- **The combined edge is marginal and sensitive to costs:** the CI lower bound is +0.0006, it includes 0 without the
  pilot dates, it touches 0 at 2× fee, and it is negative at L16.
- **Spread regime change:** spreads fell from about 4¢ to 1¢ around the start of the holdout, so the development and
  holdout cost environments differ.
- **Pilot overlap:** Jul 5–Sep 4 2026 was seen in the pilot with different data. It is included in the primary
  results, and the item-20 table shows the results without it.
- **NBS gap 2026-11-03/04:** forecast age reaches 36 h.
- **Settlement wording change on 2026-08-14** ("The Weather Company"). Labels agree 99.63%, so there is no split.
- **Unverified fee history:** fees are ceil_to_cent(0.07·P·(1−P)) on all dates.
- **Miami was chosen on development** (winner's curse). The Miami family is not independent of the Aim 4 family.
- **No correction across families** (5 families, 13 tests).
- **The scalar-settled MIA 2026-04-11 event is unscored** (item 24).
