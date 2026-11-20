# Phase 6 summary: Aim 3 results, handoff for Phase 7 planning

Repo `EvanCedar/kalshi-weather-edge`, as of 2026-11-20 (commit `6c3e083`). Development releases only, for target dates
2025-01-01..2025-10-31. No holdout data was fetched or loaded. Rules: CLAUDE.md "Phase 6 pre-registration"
(`ce549a7`), with amendments made before any response was computed:
- `98c9fe6`: missing mids, T4 lead mix
- `f28525a`: 13Z excluded, T4/T5, unlabeled rows

**Aim 3 is exploratory on development only; there is no Phase 8 Aim 3 test.**

## 1. What was done
- **Data:**
  - `scripts/fetch_kalshi_candles_1m.py`: the pilot showed that one whole-life request per market returns every
    candle. The full fetch was 5,586 requests in 25 min, 0 failed.
  - The result is `candles_1m.parquet`: 4,288,979 one-minute candles for 5,472 markets (2025-01..10).
  - Candles exist only in active minutes. Activity is lowest from 03:00 to 07:00 ET.
- **Code:**
  - `scripts/aim3_core.py`: release times, previous-run lookup, P_scaled Δp from the Aim 1 L28 fold, as-of quotes,
    r_k / A_k with a date-block ratio bootstrap, multinomial LR with L2 and leave-one-month-out CV.
  - `scripts/test_aim3_core.py`: 19/19 checks on synthetic data.
  - `scripts/aim3_build.py`: builds the events table.
  - `scripts/aim3_evaluate.py`: `--event-study`, `--predict`.
  - `scripts/aim3_posthoc_drift.py`: earlier pre-release windows (post-hoc, added after 6g).
- **Events** (`aim3_events.parquet`):
  - 21,816 release × bracket rows from 3,636 NBS releases.
  - 14,363 entered, i.e. with a two-sided mid at R − 5 no more than 6 h old.
  - 6,211 news brackets (|Δp| ≥ 0.02). The Aim 1 clip removes 18 of them.
  - Δtxn = 0 on 58% of releases. The previous run is 6 h earlier on all but 3.
- **Lead is fixed by cycle:** 07Z gives same-day events only; 01Z, 13Z and 19Z give next-day events only.
- **13Z exclusion** (item 13a):
  - Next-day markets open at 10:00 ET (14:00Z EDT / 15:00Z EST). The 13Z release (R = 14:08Z) falls 8 min after the
    open in EDT, and before it in EST.
  - Its baseline is an opening book, and its response is mixed with opening price discovery.
  - 13Z is excluded from T1–T5 and item 9, and reported descriptively, flagged "release at market open".
- **Figure:** `figures/aim3_event_study.png`.

## 2. Results (exploratory, development 2025-01..10)
**Interpretation:** Prices drift toward the forecast change around releases (T2, T3), but an equal drift precedes the
release (placebo), so no release-specific response is detected; the NBS text release is not news to the market
(consistent with hourly NBM and other sources). At 07Z prices do not move (27% requote within an hour; T5 reflects
inactivity and is confounded with lead). No mean response exceeds half-spread + fee. The proposal's Aim 3 hypothesis
is not supported as stated.

**Tests** (one BH family of 5; A_k = Σ d·Δmid / Σ |Δp|; date blocks over release dates, B = 2000, seed 5424):

| Test | n | Estimate [95% CI] | p | q | q < 0.10 |
|---|---|---|---|---|---|
| T1 A_15 (01Z+07Z+19Z) | 5,351 | +0.006 [−0.005, +0.017] | 0.309 | 0.386 | no |
| T2 A_60 (01Z+07Z+19Z) | 5,312 | +0.024 [+0.010, +0.038] | 0.002 | 0.005 | yes |
| T3 A_120 (01Z+07Z+19Z) | 5,289 | +0.038 [+0.014, +0.063] | 0.003 | 0.005 | yes |
| T4 A_60(01Z) − A_60(19Z) | 3,377 | −0.020 [−0.068, +0.031] | 0.414 | 0.414 | no |
| T5 A_60(07Z) − A_60(19Z) | 3,946 | −0.041 [−0.072, −0.013] | 0.003 | 0.005 | yes (confounded with lead) |

**Descriptive:**
- **Placebo** (pre-release drift over [R − 60, R − 5]): +0.033 [+0.015, +0.051] pooled, +0.052 at 19Z. This is about
  equal to the drift after the release.
- **POST-HOC, added after 6g** (descriptive; no test, not in any BH family; `scripts/aim3_posthoc_drift.py`):
  placebo absorption in earlier windows, pooled 01Z + 07Z + 19Z.

  | Window | A [95% CI] |
  |---|---|
  | [R − 180, R − 120] | +0.008 [−0.013, +0.028] |
  | [R − 120, R − 60] | +0.023 [+0.004, +0.043] |
  | [R − 60, R − 5] (pre-registered placebo) | +0.033 [+0.015, +0.051] |
  | [R − 5, R + 60] (A_60) | +0.024 [+0.010, +0.038] |

  - By cycle, [R − 120, R − 60] is +0.055 [+0.019, +0.090] at 01Z, −0.017 at 07Z and +0.043 [+0.016, +0.071]
    at 19Z.
  - Drift is already present 1–2 h before release. The window [R − 120, R − 60] ends at cycle + 0:08, before any run
    could be posted, so a release-time error of ≤ 1 h cannot explain it. This supports continuous tracking over
    mis-timing.
  - No drift is detected 2–3 h before release.
- **Curve** (pooled): A = +0.009 / +0.006 / +0.010 / +0.024 / +0.038 / +0.047 at k = 5 / 15 / 30 / 60 / 120 / 180 min.
  The fixed set (5,078 brackets) gives the same curve.
- **By cycle:**
  - 07Z: A ≈ 0 at every horizon; 27% of brackets requote within 60 min, and the half-spread is 4.3¢.
  - 01Z / 19Z: A_60 = +0.024 / +0.044, with about 90% requoting.
  - The original grouping (01Z + 07Z vs 19Z) gives −0.033 [−0.065, −0.001].
- **Cost:** the mean |r_60| is 0.8–2.5¢ per bracket, while half-spread + fee is 3.7–5.9¢. The mean signed r_60 is
  0.0–0.3¢.
- **By group:** no |Δp| bin, city or agreement group shows a response beyond its own placebo. Miami is about 0.
  A_60 is largest in the smallest |Δp| bin, a ratio-of-means effect.
- **13Z** (market open, EDT rows): A_60 = +0.21 [+0.06, +0.37], with a half-spread of 12.8¢. This is opening price
  discovery, not a release response.

**Prediction** (item 9; 13Z and 291 unlabeled rows excluded):
- **Data:** train 7,286 (Jan–Jun), test 5,149 (Jul–Oct). λ = 0 by leave-one-month-out CV.
- **Result:** LR does not beat the base rate on test months (Δ log loss +0.055 [+0.016, +0.096]); AUC 0.62 comes from
  timing and activity, not forecast news; the time-ordered split exposes a dataset shift (flat 59% → 49%) as market
  activity grew through 2025.
- **Test scores:**

  | Model | Log loss | Accuracy | Macro AUC |
  |---|---|---|---|
  | Persistence | — | 0.494 | — |
  | Base rate | 1.061 | 0.494 | 0.50 |
  | LR | 1.116 | 0.481 | 0.62 |

- **Drivers:** hours to close, overnight and activity (flat vs move). Δp shifts the up-vs-down log-odds by only
  +0.08 per SD.

## 3. Surprises and caveats
- **No release response.** The pre-release drift equals the post-release drift. The market follows forecast changes
  continuously, probably through hourly NBM and other models, so the 4×/day NBS text is stale by release.
- **13Z coincides with the market open.** It is excluded from the tests.
- **Cycle, lead and time of day are confounded.** 07Z is same-day at 03:08 ET; 01Z and 19Z are next-day. T5 cannot
  separate night-time inactivity from lead.
- **Dataset shift in item 9.** Markets grew through 2025: training months are quieter and wider than test months.
- **The release-time lag is unverified for 2025.** The 1:08 lag was measured on Nov 2026 runs (NBM v5); the 2025 era
  is NBM v4.x. A wrong lag would shift R, and the placebo window would then contain part of the response.
  - The post-hoc earlier windows argue against that. Drift is already present 1–2 h before release
    ([R − 120, R − 60], which ends 8 min after the nominal cycle time, before any run could be posted), and a
    release-time error of ≤ 1 h cannot explain it.
  - This supports continuous tracking over mis-timing.
  - No drift is detected 2–3 h before release ([R − 180, R − 120]: +0.008 [−0.013, +0.028]).
- **Limitations** (item 13d): in 2025 NBS ran only at 01/07/13/19Z (no 12Z), and no other release (e.g. MAV 06Z,
  ~05:11 ET) was added as an event. The MLP and kernel SVM from the proposal were not run (cut for time).

## 4. Open questions
**Phase 7 (Aim 4, backtest):**
1. **Decision time(s) for trading:** L28 primary, plus L16 and/or L36?
2. **NO trades:** they cost 1 − yes_bid and need yes_bid > 0. One-sided cheap quotes cannot be shorted. Fix the
   Phase 3 "tradeable" rule, which holds for YES only.
3. **Combined-model arm:** whether to pre-register the combined model as an extra arm, not a replacement. It would
   use frozen development coefficients: logit p = a + b_m·logit(price) + b_w·logit(p_model) (Phase 5 item 18).
4. **No latency arm:** Aim 3 found no release-specific response (planning-chat recommendation).
5. **Position limits:** e.g. one contract per bracket per decision time; maximum per event / day.
6. **Number of strategies tried:** how to report it (all arms and sensitivities listed, the fee 2× sensitivity,
   with no selection on the holdout).

**Phase 8 (holdout):**
1. **Confirmatory test list:**
   - Aim 1 primary (P_scaled vs P_fixed, L28 ladder log loss)
   - the Aim 2 BH family (6 tests)
   - the combined-model test, if adopted in Phase 7
   - the Aim 4 backtest

   Aim 3 has no holdout test.
2. **Holdout model probabilities:** walk-forward refits into holdout test months 2025-11..2026-11 (trailing 365
   days, same code, `aim1_walkforward.py` holdout mode). Then rebuild the Aim 2 table and run every pre-registered
   test once.
