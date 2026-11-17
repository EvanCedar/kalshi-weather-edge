# Phase 5 summary: Aim 2 results, handoff for Phase 6 planning

Repo `EvanCedar/kalshi-weather-edge`, as of 2026-11-16 (commit `eacae79`). Development dates only; no holdout row
(>= 2025-11-01) was loaded. Rules: CLAUDE.md "Phase 5 pre-registration" (`5971062`, committed before any
model-vs-market or market-vs-outcome metric). Items 17–18 were added before their results were computed (`110f690`,
`6ae0cb8`). One check is post-hoc and labeled so. **All results are exploratory; the confirmatory run is Phase 8.**

## 1. What was done
- **Code:**
  - `scripts/aim2_core.py`: Brier, ladder log loss, date-block bootstrap, BH, bins.
  - `scripts/test_aim2_core.py`: 13/13 checks.
    - `--null-check`: 1,000 null simulations reject at 0.107 [0.089, 0.128] at p < 0.10, so the method is calibrated.
  - `scripts/aim2_build.py`: builds the table.
  - `scripts/aim2_evaluate.py`: `--tests`, `--calibration`, `--descriptive`.
- **Window:** target dates 2024-05-01..2025-10-31, the Aim 1 test months.
  - Model = P_scaled. Outcome = Kalshi `result`.
  - Scored = a valid quote and a model p on the same bracket.
- **Scored brackets** (out of 9,882 markets): L36 8,044, L28 8,402, L16 5,278, on 538–548 dates.
- **Full ladders** (secondary metric): 845 / 920 / 412 events.
- **Common brackets** (scored at all three times): 4,214 on 524 dates.
- **Not scored:**
  - Brackets dated 2023-05-11..2024-04-30 (6,382 per decision time), because there is no model p.
  - MIA 2024-11-05 (no label).
- **Kept but flagged:** MIA 2024-11-27, where the Kalshi result differs from the CLI winner.
- **Outputs** (`data/clean/`, git-ignored):
  - `aim2_table[_lag60].parquet` (29,646 rows)
  - `aim2_tests.csv`
- **Figures:** `figures/aim2_reliability_{L36,L28,L16}.png`.

## 2. Results (exploratory, development 2024-05..2025-10)
**Hypothesis result:** the market is more accurate at every decision time (no crossover); "overtakes near close" is
not supported as worded. The cheap-bracket part of the calibration hypothesis is supported in mid prices, but the
mispricing is about half the spread (see the post-hoc check).

**The 6 pre-registered tests** (one BH family; Δ = model − market, negative = model better):

| Decision time | Metric | n | Model | Market | Δ [95% CI] | BH q |
|---|---|---|---|---|---|---|
| L36 | Brier (primary) | 8,044 br | 0.1252 | 0.1186 | +0.0066 [+0.0044, +0.0088] | 0.001 |
| L28 | Brier (primary) | 8,402 br | 0.1247 | 0.1171 | +0.0076 [+0.0052, +0.0099] | 0.001 |
| L16 | Brier (primary) | 5,278 br | 0.1107 | 0.0922 | +0.0185 [+0.0152, +0.0218] | 0.001 |
| L36 | ladder LL (secondary) | 845 ev | 1.381 | 1.288 | +0.094 [+0.053, +0.134] | 0.001 |
| L28 | ladder LL (secondary) | 920 ev | 1.348 | 1.233 | +0.115 [+0.076, +0.153] | 0.001 |
| L16 | ladder LL (secondary) | 412 ev | 1.310 | 1.033 | +0.277 [+0.222, +0.329] | 0.001 |

All 6 have q < 0.10, all in the market's favor. In relative terms the model's Brier is worse by 6% (L36/L28) and
20% (L16).

**Descriptive** (not in the BH family):
- **Lead time** (item 11), Δ_B:

  | Bracket set | L36 | L28 | L16 |
  |---|---|---|---|
  | Own brackets | +0.0066 | +0.0076 | +0.0185 |
  | Common brackets | +0.0096 [+0.0066, +0.0125] | +0.0106 [+0.0076, +0.0136] | +0.0186 [+0.0150, +0.0223] |

  On common brackets the gap is flat from L36 to L28 and larger at L16. There is no trend test.
- **By city** (item 12):
  - **Miami:** model ≈ market. Δ_B is −0.0010 at L36 and −0.0016 at L28, both CIs including 0. At L16 it is
    +0.0039, with the CI also including 0. Δ_LL CIs include 0 as well.
  - **Chicago and NY:** the market is better (Δ_B +0.009 to +0.024).
  - **By year:** the same direction in 2024 and 2025.
- **Calibration** (items 9–10), cheap price bin [0, 0.10):
  - Priced 3.9 / 3.6 / 2.9¢, these brackets win 2.3 / 2.1 / 1.3% of the time. The favorite–longshot gap is
    −0.016 / −0.015 / −0.016, with CIs excluding 0.
  - The win rate is about 60% of the price-implied rate at L36/L28 and 45% at L16.
  - The model's mean p in that bin is higher still (0.06–0.07), so it does worse there.
  - In its own bins the model is calibrated from 0 to 0.6, but it is less sharp than the market.
  - Price bins at ≥ 0.70 are nearly empty (≤ 69 brackets). Cheap YES is equivalent to expensive NO, since Brier is
    symmetric under p → 1−p.
- **Disagreement** (item 13):
  - The model is systematically **flatter** than the market. Where it sits ≥ 0.10 below the price, brackets win
    0.37 of the time (model 0.23, market 0.41, at L28). Where it sits ≥ 0.10 above, they win 0.17 (model 0.32,
    market 0.14).
  - In both cases the outcome lands between the two, nearer the market.
- **Overround** (item 17): raw minus normalized Δ_B is ≤ +0.0003. Ladder sums of 1.04–1.06 explain none of the
  market's lead.
- **Encompassing** (item 18): logistic regression of y on logit(price) and logit(p_model).
  - b_w (model) = +0.36 [+0.25, +0.47] at L36, +0.35 [+0.25, +0.46] at L28 and +0.18 [+0.05, +0.31] at L16.
  - b_m (market) = 0.92–1.14.
  - Common brackets give the same result.
  - **The forecast carries information the price lacks** (in-sample), less of it at L16.
- **Lag +60 min** (item 14): Δ_B is unchanged (at most +0.0004).
- **POST-HOC, added after 5e** (not pre-registered): the cheap bin split by quote type.
  - Two-sided cheap brackets (mid 4.6–5.0¢, bid 2.6–2.8¢) win 2.3–3.2% of the time. That is below the mid
    (−0.018 to −0.022) but **equal to the bid**: obs − bid is +0.006 / −0.001 / −0.003, all CIs including 0.
  - One-sided brackets (bid = 0) win less often than ask/2, but they cannot be shorted.
  - So longshot overpricing is about half the spread. **A NO buyer paying 1 − bid has no edge, even before fees.**

## 3. Surprises and caveats
- **The model has information but loses on score.** It is worse on average, yet adds information to the price
  (b_w > 0). Its weakness is flatness, not lack of signal. A combined or recalibrated model is "cut for time" in
  the plan; it is reconsidered as an extra Aim 4 arm (Phase 7).
- **Miami is the exception.** There the model is as accurate as the market.
- **The favorite–longshot pattern sits inside the spread.** It is real in mid prices but not tradeable at the
  quotes.
- **Thin 2024 L16:** MIA 244 and NY 242 scored brackets, and 54 full ladders. L16 results are about 70–80% from 2025.
- **Pooled results lean toward 2025:** 2025 has 61% of scored brackets at L28 and 87% of full ladders at L16.
- **Primary and secondary sets differ.** The secondary log loss uses full ladders only, which are more liquid
  events, so the two metrics are not on the same events.
- **Window:** 2023-05..2024-04 is not scored (no walk-forward model p).
- **Information set:** the model sees only NBS and MAV, while the market can see later runs, observations and
  other models. A wider gap at L16 is consistent with that.

## 4. Open questions
**Phase 6 (Aim 3, information latency, minimal version):**
1. **Data:** fetch 1-min candles only in windows around release times (MAV ≈ cycle + 4:11, NBS ≈ cycle + 1:08), or
   use hourly only? Which runs, dates and markets? What is the request budget? (A full 1-min fetch is ~22k
   requests.)
2. **Event definition:** release time = cycle + median lag (pre-registered with Aim 3). Is "news" the change in
   model μ, or in bracket p, versus the previous run? Should there be a size threshold?
3. **Response measure and windows:** the change in mid toward the new model probability, e.g. −60..+180 min,
   with a pre-event window. How should stale 1-min quotes be handled?
4. **Models:** persistence vs logistic regression (the proposal) for the direction or size of the price move.
   Which features?
5. **Link to Phase 5:** b_w > 0 at L36/L28 suggests the market under-uses the forecast. Should Aim 3 test whether
   prices move toward the forecast after a release (incorporation speed)?
6. **Holdout:** does Aim 3 get a confirmatory holdout test in Phase 8? If so, holdout 1-min windows must be fetched
   (allowed) but not analyzed.

**For Aim 4 (Phase 7):**
- **NO cost:** NO costs 1 − bid, and the NO side of the longshot pattern is closed at the bid (post-hoc). Do not
  expect a NO-longshot edge.
- **YES side:** the registered rule (buy if model p > ask + fee) will mostly buy cheap YES, where the model is
  even higher than the overpriced market.
- **Combined arm:** decide whether to pre-register a recalibrated or combined (price + forecast) model as an
  additional arm, not a replacement (item 18 motivates it).
- **Miami:** model ≈ market there. City is not part of the registered rule; any city split would be descriptive.
- **Execution:** decision time(s), position limits, and how to report the number of strategies tried.

**For Phase 8 (holdout):** how holdout model probabilities are produced. Proposal: walk-forward refits into the
holdout test months 2025-11..2026-11, each trained on the trailing 365 days with the same code (`aim1_walkforward.py`
in a holdout mode). Then rebuild the Aim 2 table and run every pre-registered test once.
