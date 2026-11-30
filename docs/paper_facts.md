# Paper facts sheet

Every fact and number the paper may cite, each with its source. **This sheet computes nothing new:** values are read
from stored outputs (`data/clean/`), code (`scripts/`), CLAUDE.md and `docs/phase*_summary.md`, then rounded or
joined.

**Source tags:**

| Tag | Meaning |
|---|---|
| `[file]` | a stored file under `data/clean/`, at full precision |
| `[script:function]` | the code that implements the rule |
| `[docs/phaseN_summary.md]` | a phase summary; for some values this is the only record |
| `[CLAUDE.md …]` | the pre-registration or log in CLAUDE.md |

"Summary only" means the number was printed during a run and recorded in a summary or the log, but no data file
holds it. "NOT STORED" means it is not recorded anywhere; see the list at the end.

Repo `EvanCedar/kalshi-weather-edge`. The holdout run used commit `9b9cb2b`; `phase8_results.csv` has SHA-256
`566836deac1f87799cda30e3bd4a8bfb6fedbe0a047a90b5304bf679af8fe63b` [CLAUDE.md log 8d; docs/phase8_summary.md].

---

## A. Data

### A1. Sources
- **Kalshi trade API**, base `https://api.elections.kalshi.com/trade-api/v2` [scripts/common.py: KALSHI].
  - **Catalog:**
    - `GET /historical/markets` (markets settled before the historical cutoff) and `GET /markets` (live), paged with
      `series_ticker`, `limit=1000` and `cursor` [scripts/fetch_kalshi_catalog.py: ENDPOINTS, page_all].
    - The cutoff was 2026-09-13 at fetch time [CLAUDE.md Key results "Kalshi"].
  - **Hourly candles:**
    - Historical markets: `GET /historical/markets/{ticker}/candlesticks`, `period_interval=60`, one market per
      request, window open_time..close_time.
    - Live markets: the batch endpoint `GET /markets/candlesticks` (at most 100 tickers, with at most 9,000 candles
      counted over the union window).
    - Source: [scripts/fetch_kalshi_candles.py: main, live_batches].
    - The two endpoints use different field names: historical `close`/`volume`, live `close_dollars`/`volume_fp`.
      Both are normalised to one schema [scripts/fetch_kalshi_candles.py: normalise; CLAUDE.md Key results "Kalshi"].
  - **1-minute candles** (Aim 3): `GET /historical/markets/{ticker}/candlesticks` with `period_interval=1`, one
    whole-life request per market. Markets with ≥ 2,000 rows are re-checked with two half-window requests
    [scripts/fetch_kalshi_candles_1m.py: fetch, full].
- **IEM MOS archive:** `GET https://mesonet.agron.iastate.edu/cgi-bin/request/mos.py`, with `model=NBS` (NBM text:
  `txn`, `xnd`) and `model=GFS` (MAV: `n_x`), fetched in monthly chunks [scripts/fetch_iem_mos.py: fetch_model].
- **IEM CLI archive:** `GET https://mesonet.agron.iastate.edu/json/cli.py?station&year&fmt=json`
  [scripts/fetch_iem_cli.py: fetch].
- **Series:** KXHIGHNY, KXHIGHCHI, KXHIGHMIA. The legacy HIGHNY-/HIGHCHI-/HIGHMIA- event tickers were renamed to the
  KX prefix on 2024-10-24 and are returned under `series_ticker=KX*` [CLAUDE.md log 2b; docs/phase2_summary.md].
- **Stations and time zones:**

  | City | Station | Time zone |
  |---|---|---|
  | NY | Central Park, KNYC | America/New_York |
  | CHI | Chicago Midway, KMDW | America/Chicago |
  | MIA | Miami International, KMIA | America/New_York |

  [scripts/common.py: CITIES].
- **Software:** Python 3.12.10, pandas 2.3.3, numpy 2.5.4, scipy 1.18.1, matplotlib 3.11.2, pyarrow 26.0.1
  [CLAUDE.md log 1a]. No sklearn; every model is fit with numpy/scipy.

### A2. Counts
**Stored tables** [CLAUDE.md Key results; docs/phase2_summary.md; CLAUDE.md logs 2b–2f, 6c]:

| Table | Rows | Notes | Requests / date |
|---|---|---|---|
| kalshi_markets | 27,531 markets | target dates 2021-08-06..2026-11-13 | 51 requests, 2026-11-12 |
| kalshi_rules | 27,530 | | |
| candles_1h | 609,229 hourly rows | 23,038 markets | 21,916 requests in 97 min, 0 failed, 2026-11-13 |
| candles_1m | 4,288,979 one-minute rows | 5,472 markets, target dates 2025-01..10 | 5,586 requests in 25 min, 0 failed, 2026-11-19 |
| mos_nbs | 356,753 rows | runs 2023-05-04..2026-11-12 | 258 requests (both models), 2026-11-12 |
| mos_gfs | 324,513 rows | | |
| cli_highs | 4,231 rows | | 12 requests, 2026-11-12 |

**Periods:**
- Start = 2023-05-11, set by Miami's first event [CLAUDE.md Key decisions].
- Development = target dates 2023-05-11..2025-10-31; holdout = 2025-11-01..2026-11-11 [CLAUDE.md Phase 3
  pre-registration].
- **Days per city:**
  - Development: 905 days per city. NY 2023-12-24 has no event, and CHI has 905 events including the duplicate
    [docs/phase2_summary.md table 4; CLAUDE.md log 2c].
  - Holdout: 376 days per city, with 1,128 events and 6,768 markets, all with hourly candles [CLAUDE.md log 8b].
- **Aim 1 city-days:**
  - Development: 2,715 city-days, 1 unlabeled (MIA 2024-11-05) [CLAUDE.md log 4c].
  - Labels: cli 3,833, expiration_value 8, dropped 2 (MIA 2024-11-05, MIA 2026-04-11) [CLAUDE.md Key results 3b].
  - Holdout: 1,127 of 1,128 labeled [CLAUDE.md log 8b, 8d].
- **City-days or events dropped, and why:**

  | Event / city-day | Why dropped |
  |---|---|
  | MIA 2024-11-05 | no CLI and no expiration_value, so no Aim 1 label and therefore no model probability |
  | MIA 2026-04-11 / KXHIGHMIA-26APR11 | B78.5 and B80.5 settled 'scalar', the other four 'no'; no expiration_value; no CLI. Unscored in Aims 2/4, the headline and Miami: 6 brackets per decision time (item 24) |
  | HIGHCHI-24FEB28 | duplicate event (misplaced 24–31 °F ladder); the rule keeps the event with the larger volume, HIGHCHI-2-24FEB28 |

  Sources: [CLAUDE.md logs 4c, 8b, 8d; CLAUDE.md Phase 8 item 24; docs/phase2_summary.md].
- **Development events without exactly one YES:** 0 of 2,713 [CLAUDE.md Phase 8 item 24 ("checked in 8b
  follow-up")].
- **Missing MOS runs on the holdout** (none are on IEM; 3 probe requests confirmed this):
  - NBS 2026-02-22 07Z.
  - NBS 2026-11-03 12Z..11-04 12Z, 5 runs; NBS forecast age reaches 36 h around this gap.
  - MAV 2026-09-20 00Z.

  [CLAUDE.md log 8b].
- **Aim-specific counts:**
  - **Aim 2, development** (2024-05..2025-10): scored brackets L36 8,044, L28 8,402, L16 5,278; full ladders
    845 / 920 / 412; common brackets 4,214 [CLAUDE.md log 5c].
  - **Aim 2, holdout:** scored brackets L36 6,628, L28 6,730, L16 6,716 [CLAUDE.md log 8d].
  - **Aim 3:** 21,816 release × bracket rows from 3,636 releases; 14,363 entered (65.8%); 6,211 news brackets
    [CLAUDE.md log 6e].

### A3. Market structure
- **Brackets per event:** 6 brackets on 3,839 events and 5 on 8 events, since Start [docs/phase2_summary.md §4].
- **Bracket types:** two open tails (strike_type `less` / `greater`) plus `between` brackets 2 °F wide
  (cap − floor = 1, inclusive) [CLAUDE.md PRE-REGISTERED (Phase 2a)].
- **Bracket semantics as model intervals** (with T the daily high):

  | Bracket | Wins when | Model interval |
  |---|---|---|
  | between, floor F (cap F+1) | F ≤ high ≤ F+1 | [F − 0.5, F + 1.5) |
  | less, cap X | high ≤ X − 1 | T < X − 0.5 |
  | greater, floor X | high ≥ X + 1 | T > X + 0.5 |

  The CLI high falls inside the winning bracket on 4,098 of 4,100 checked events [CLAUDE.md Phase 3
  pre-registration; docs/phase2_summary.md §3]. All 2,712 development L28 ladders are contiguous [CLAUDE.md log 4b].
- **Settlement wording:**
  - Rules name the NWS CLI station. From 2026-08-14 the wording changed to "according to The Weather Company", with
    the CLI code still in the text.
  - CLI vs expiration_value from 2026-08-14 on: 269 / 270 = 99.63%, so the holdout is not split.
  - Miami "Miami, FL" wording dates: 712 / 713 = 99.86%.

  [CLAUDE.md Key decisions].
- **CLI vs expiration_value since 2023:**
  - 6 disagreements; 2 change the winning bracket (MIA 2024-11-27, MIA 2026-08-29).
  - 8 settled events lack a CLI value.
  - 207 finalized events have an empty expiration_value, but the CLI high is inside the winning bracket on 205 of
    205 checked.

  [CLAUDE.md Key results; docs/phase2_summary.md].

### A4. Fees, quote validity, decision times, lags
- **Fee:**
  - fee(C) = ⌈7·C·(100 − C)/10000⌉ cents, for a price of C integer cents, in integer arithmetic
    [scripts/aim4_core.py: fee_cents]. The registered form is ceil_to_cent(0.07·P·(1−P)) [CLAUDE.md Phase 3
    pre-registration; Phase 7 item 3].
  - 2× sensitivity: ⌈14·C·(100 − C)/10000⌉.
  - The dated fee history is not verified.
- **Quote validity** [CLAUDE.md Phase 3 amendment 2026-11-16 item 2; scripts/build_market_snapshots.py: main]:
  - Two-sided valid: bid > 0, ask < 1, spread ≤ 0.10, quote age ≤ 6 h; price = mid.
  - One-sided cheap valid: bid = 0, ask ≤ 0.05, age ≤ 6 h; price = ask/2.
  - Otherwise invalid.
  - The quote is the last hourly candle with end ≤ the decision time, never a later one.
- **Tradeable (Aim 4)** [CLAUDE.md Phase 7 item 3; scripts/aim4_core.py: decide]:
  - YES needs ask < 1 and costs the ask.
  - NO needs bid > 0 and costs 1 − bid.
- **Decision times** (local clock time in each city's zone, DST-aware via `tz_localize`)
  [scripts/build_features.py: DECISIONS, grid]:

  | Name | Local time | Role |
  |---|---|---|
  | L36 | 12:00 the day before | Aims 2 and 3 only |
  | L28 | 20:00 the day before | primary |
  | L16 | 08:00 on the target day | secondary |

  L6 and L2 were dropped by amendment [CLAUDE.md Phase 3 amendment 2026-11-16 item 1].
- **Forecast lags** (decision-time features) [CLAUDE.md amendment 2026-11-12 (Phase 2g);
  scripts/build_features.py: LAGS]:
  - NBS: runtime + 1:45. MAV: runtime + 5:45. Sensitivity: +60 min.
  - Observed NOMADS posting delays: MAV median 4:11, NBS median 1:08. Aim 3 uses the NBS median as release time
    R = runtime + 1:08 [scripts/aim3_core.py: RELEASE_LAG].
- **Forecast at a decision time** [scripts/build_features.py: attach]: the latest run with runtime + lag ≤ decision
  time and a non-null max at ftime 00Z after the target date.
- **Max-temperature windows:** NBS `txn` = 12Z → 06Z (NBM v5.0 text card). The MAV window is unverified. Both
  differ from the CLI calendar day [CLAUDE.md Key results 3c].

---

## B. Methods, as implemented

### Bootstrap and inference (every aim)
- **Paired date-block bootstrap.** Each target date (or release date in Aim 3) is one resampling unit, carrying all
  cities and brackets of that date. Draws use `numpy.random.default_rng(seed).integers(0, n_dates, size=(B, n_dates))`
  with B = 2000 and seed 5424, reset for every test [scripts/aim2_core.py: draw_dates].
  - A mean over units is computed as Σ(per-date sums) / Σ(per-date counts) on each resample
    [scripts/aim2_core.py: bootstrap_mean].
  - The 95% interval is the 2.5th and 97.5th percentiles.
- **Two-sided p:** p = min(1, 2·min((1 + #{Δ* ≤ 0})/(B + 1), (1 + #{Δ* ≥ 0})/(B + 1))). Its floor is 0.001
  [scripts/aim2_core.py: bootstrap_mean; scripts/aim3_core.py: _p].
- **BH q-values:** monotone, q_(i) = min_{j≥i} p_(j)·m/j, capped at 1 [scripts/aim2_core.py: bh_qvalues].
- **Families:**

  | Phase | Family | Tests |
  |---|---|---|
  | Phase 5 | Aim 2 | 6 (Δ_B and Δ_LL at L36/L28/L16) |
  | Phase 6 | Aim 3 | 5 (T1–T5) |
  | Phase 7 | Aim 4 | 3 arms at L28, 1× fee |
  | Phase 8 | 5 families, BH within each only | 13: Aim 1 (1), Aim 2 (6), headline (1), Aim 4 (3), Miami (2) |

  [CLAUDE.md Phase 5 item 8, Phase 6 items 7/13b, Phase 7 items 8/13, Phase 8 items 16/19].
- **Calibration of the method:** the null rejection rate at p < 0.10 was 0.107 [0.089, 0.128] over 1,000
  simulations (B = 500) for aim2_core [CLAUDE.md log 5b-extra], and 0.107 [0.077, 0.147] over 300 simulations for
  aim4_core [CLAUDE.md log 7b].

### Aim 1 (forecast → bracket probabilities)
[scripts/aim1_models.py; scripts/aim1_walkforward.py: make_folds, fit_predict; CLAUDE.md Phase 4 pre-registration]
- **Folds:**
  - Development test months 2024-05..2025-10 (18). Holdout test months 2025-11..2026-11 (13).
  - Training = labeled city-days in [m − 365 days, m), all cities together, with one fit per decision time.
  - The first development fold has 356 days of history.
- **μ:** OLS T ~ city dummies + NBS + MAV, with no global intercept (one intercept per city) and shared slopes
  [aim1_models: fit_mu].
- **P_fixed:** σ_city = SD (ddof = 1) of that city's training residuals [aim1_models: fit_sigma_fixed].
- **P_scaled:** log σ = c0 + c_city + c1·z(XND) + c2·z(|NBS − MAV|), with Chicago the baseline city
  [aim1_models: fit_sigma_scaled].
  - The z-scores are standardized on the training window (ddof = 1).
  - μ is fixed; the fit minimizes Σ(log σ + r²/(2σ²)) with an analytic gradient.
  - Optimizer: `scipy.optimize.minimize(method="L-BFGS-B")`, started at c0 = log RMS(residual), other coefficients 0.
- **Climatology:** per city × calendar month, counts of integer CLI highs over the support (min − 10)..(max + 10),
  each count + 1; P(bracket) = sum over the integers inside it [aim1_models: fit_clim, predict_clim].
- **Bracket probability:** P = Φ((hi − μ)/σ) − Φ((lo − μ)/σ), clipped to [0.005, 0.995]
  [aim1_models: bracket_prob].
- **Metrics:**
  - Ladder LL = mean over city-days of −log p(winning bracket).
  - Brier = mean over brackets of (p − y)².
  - MAE of μ.
  - 80% coverage = share of labels with |label − μ| ≤ 1.2816σ.

  [aim1_models: scores].
- **Selection rule:** the model with the lower development L28 ladder LL is the weather model; that is P_scaled
  [CLAUDE.md log 4f].

### Aim 2 (model vs market)
[scripts/aim2_build.py: build, apply_no_yes_rule; scripts/aim2_evaluate.py; CLAUDE.md Phase 5 pre-registration]
- **Scored set:** valid quote AND a model probability (P_scaled as stored); outcome y = Kalshi `result`.
- **Window:** 2024-05-01..2025-10-31 on development, 2025-11-01..2026-11-11 on the holdout.
- **Primary metric:** per-bracket Brier with the raw market price (no normalization, no clip); Δ_B = Brier_model −
  Brier_market [aim2_evaluate: brier_test].
- **Secondary metric:** ladder LL on full ladders (every bracket valid and with a model p)
  [aim2_evaluate: ll_test; aim2_core: normalize_ladder, ladder_logloss_terms].
  - Market p = norm_price; model p = p / Σ p over the event.
  - Both are clipped to [0.005, 0.995].
- **Encompassing** (item 18, descriptive): logistic y ~ a + b_m·logit(price) + b_w·logit(p_model), with inputs
  clipped to [0.005, 0.995], fit by maximum likelihood (BFGS) and refit in every bootstrap resample
  [aim2_evaluate: fit_encompassing, encompassing].

### Aim 3 (information latency)
[scripts/aim3_core.py; scripts/aim3_build.py; scripts/aim3_evaluate.py; CLAUDE.md Phase 6 pre-registration]
- **Releases:**
  - Release time R = NBS runtime + 1:08, for the 01/07/13/19Z cycles in 2025.
  - Events: target date T between the local date of R and that date + 1.
  - 13Z is excluded from the tests because it is released at market open [item 13a].
- **News:** Δp = p_new − p_old.
  - Both are P_scaled bracket probabilities (clipped), from the Aim 1 L28 fold of T's month.
  - MAV is fixed at the latest run with runtime + 5:45 ≤ R.
  - News brackets: |Δp| ≥ 0.02; d = sign(Δp) [aim3_core: p_scaled].
- **Response:** r_k = d·(mid(R + k) − mid(R − 5)), for k = 5, 15, 30, 60, 120, 180 min.
  - Placebo: r_pre = d·(mid(R − 5) − mid(R − 60)).
  - Mids are as-of 1-minute candles and exist only if bid > 0 and ask < 1.
  - A bracket-event missing a mid at horizon k is dropped at that horizon only [aim3_core: asof_quotes,
    signed_responses; item 11].
- **Absorption:** A_k = Σ r_k / Σ |Δp| (ratio of means), with a date-block bootstrap over release UTC dates
  [aim3_core: ratio_bootstrap, ratio_diff_bootstrap].
- **Prediction:**
  - Label: up (≥ +0.01), down (≤ −0.01) or flat, from mid(R + 60) − mid(R − 5).
  - Features: Δp, |Δtxn|, spread, mid(R − 5), hours to close, overnight flag, log(1 + activity), |NBS − MAV|.
  - Split: train on target months 2025-01..06, test on 2025-07..10.
  - Model: multinomial logistic regression with an L2 penalty (reference class "up"; objective = mean NLL +
    (λ/2)‖W‖² excluding intercepts; L-BFGS-B), with λ ∈ {0, 0.01, 0.1, 1, 10} chosen by leave-one-month-out CV.
  - Baselines: persistence and base rate.

  [aim3_core: fit_mlr, lomo_cv; aim3_evaluate: predict].

### Aim 4 (backtest)
[scripts/aim4_core.py; scripts/aim4_backtest.py; CLAUDE.md Phase 7 pre-registration]
- **Universe:** the Aim 2 scored brackets at L28 (primary) and L16 (descriptive).
- **Trade rule:** buy YES if p > ask + fee(ask); otherwise buy NO if 1 − p > (1 − bid) + fee(1 − bid); otherwise no
  trade. Both inequalities are strict; one contract per bracket [aim4_core: decide].
- **Profit:**
  - YES: y − ask − fee(ask).
  - NO: (1 − y) − (1 − bid) − fee(1 − bid).
  - Positions are held to settlement [aim4_core: profit].
- **Arms:**
  - (a) Model: p = P_scaled.
  - (b) Combined: p_c = sigmoid(a + b_m·logit(price) + b_w·logit(p_model)), refit before each test month
    [aim4_core: fit_combined, wf_windows; aim4_backtest: walk_forward].
    - Training: scored brackets with target dates in [max(2024-05-01, m − 365 d), m).
    - Unpenalized maximum likelihood, BFGS, started at (0, 1, 0).
    - A month is traded only if the window spans ≥ 90 days, so the first development month is 2024-08. On the
      holdout the windows continue as [m − 365 d, m).
  - (c) Favorite–longshot: buy NO if ask ≤ 0.10 and bid > 0 [aim4_core: longshot].
- **Metric:** M = Σ profit / #trades. Date-block bootstrap; a resample with 0 trades gives M* = 0
  [aim4_core: mean_profit_bootstrap].
- **Primary window:** development 2024-08-01..2025-10-31; holdout all dates.
- **"Edge" rule:** an arm has an edge iff q < 0.10 and M > 0 [CLAUDE.md Phase 7 item 8].

### Phase 8 procedure
[CLAUDE.md Phase 8 items 17–24; scripts/phase8_run.py; scripts/check_holdout_modes.py]
- **Holdout modes:** they reuse the development functions. They reproduced all 8 development outputs with
  max |diff| = 0 before the run.
- **phase8_run.py --holdout:** run once, guarded by `phase8_started.txt`. The started marker:

```
commit 9b9cb2b6acd16b9da2181ff957802f1e84c86c56
started 2026-11-29T22:52:06.844332+00:00
resume_after_crash False
```

---

## C. Results

### C1. Aim 1 (forecast → bracket probabilities)
**Development** (test months 2024-05..2025-10; 1,646 city-days per decision time) [docs/phase4_summary.md;
CLAUDE.md log 4e/4f; summary only, no stored metrics file]:

| Decision time | P_fixed LL | P_scaled LL | Climatology LL | Δ (P_scaled − P_fixed) [95% CI] |
|---|---|---|---|---|
| L36 | 1.441 | 1.397 | 2.526 | −0.044 [−0.055, −0.034] |
| L28 | 1.379 | 1.331 | 2.526 | −0.048 [−0.060, −0.036]; full precision −0.04755 [−0.05950, −0.03605] [phase8_results_dev.csv] |
| L16 | 1.337 | 1.289 | 2.526 | −0.048 [−0.061, −0.035] |

- **Other L28 metrics:**
  - Brier: P_fixed 0.1167, P_scaled 0.1144, climatology 0.1878.
  - MAE of μ: 1.60 °F for both.
  - 80% coverage: 0.84 for both.

  [docs/phase4_summary.md; CLAUDE.md log 4e].
- **L36 and L16 Brier, MAE and coverage:** NOT STORED.
- **L28 by city:**

  | City | MAE | Δ |
  |---|---|---|
  | CHI | 1.90 °F | −0.045 |
  | MIA | 1.10 °F | −0.042 |
  | NY | 1.81 °F | −0.056 |

  By year: 2024 (May–Dec) MAE 1.48, Δ −0.030; 2025 (Jan–Oct) MAE 1.71, Δ −0.062 [docs/phase4_summary.md].
- **Lag +60, L28:** LL 1.379 / 1.330, Δ −0.049 [−0.061, −0.038] [CLAUDE.md log 4g]; −0.0490 [−0.0611, −0.0375]
  [phase8_desc_dev/lag60.csv].
- **Holdout:** Aim 1 primary Δ −0.03947 [−0.05793, −0.02201], p 0.001, 1,127 city-days [phase8_results.csv].
  - Without the pilot dates: −0.0468 [−0.0681, −0.0261] [phase8_desc_holdout/item20_without_pilot.csv].
  - Lag +60: −0.0391 [−0.0580, −0.0215] [phase8_desc_holdout/lag60.csv].
  - Holdout LL / Brier / MAE / coverage levels: NOT STORED.
- **Coefficient summaries** (development, across the 18 folds at L28):
  - b_nbs ≈ 0.80 and b_mav ≈ 0.18; city intercepts +1 to +2 °F, falling over time.
  - c1 (XND) ≈ +0.21 per SD, > 0 in 18 of 18 folds; c_MIA ≈ −0.39; c2 ≈ 0 at L36/L28 and +0.06 at L16.
  - Share of variation in log σ: XND 0.22, city 0.18, disagreement 0.03.

  [docs/phase4_summary.md].
- **Per-fold L28 coefficients, development** [aim1_params.parquet]:

| test_month | n_train | icpt_CHI | icpt_MIA | icpt_NY | b_nbs | b_mav | c0 | c_MIA | c_NY | c1_xnd | c2_absdiff |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-05 | 1068 | +1.903 | +1.965 | +2.054 | +0.874 | +0.103 | +0.894 | -0.390 | -0.063 | +0.213 | -0.054 |
| 2024-06 | 1095 | +2.052 | +2.234 | +2.178 | +0.843 | +0.131 | +0.900 | -0.404 | -0.053 | +0.208 | -0.042 |
| 2024-07 | 1095 | +2.077 | +2.217 | +2.145 | +0.826 | +0.147 | +0.914 | -0.436 | -0.062 | +0.203 | -0.050 |
| 2024-08 | 1095 | +1.913 | +1.961 | +1.976 | +0.811 | +0.166 | +0.909 | -0.448 | -0.050 | +0.203 | -0.045 |
| 2024-09 | 1095 | +1.779 | +1.718 | +1.819 | +0.795 | +0.184 | +0.890 | -0.389 | -0.027 | +0.214 | -0.045 |
| 2024-10 | 1095 | +1.587 | +1.361 | +1.610 | +0.761 | +0.222 | +0.893 | -0.410 | -0.032 | +0.212 | -0.036 |
| 2024-11 | 1095 | +1.621 | +1.363 | +1.664 | +0.765 | +0.217 | +0.878 | -0.370 | -0.013 | +0.203 | -0.025 |
| 2024-12 | 1094 | +1.234 | +1.035 | +1.359 | +0.796 | +0.190 | +0.861 | -0.376 | -0.035 | +0.203 | -0.026 |
| 2025-01 | 1094 | +1.200 | +1.126 | +1.311 | +0.794 | +0.193 | +0.884 | -0.430 | -0.048 | +0.195 | -0.030 |
| 2025-02 | 1094 | +1.627 | +1.544 | +1.613 | +0.779 | +0.203 | +0.913 | -0.450 | -0.103 | +0.215 | +0.010 |
| 2025-03 | 1094 | +1.385 | +1.385 | +1.464 | +0.746 | +0.238 | +0.825 | -0.364 | +0.019 | +0.227 | +0.009 |
| 2025-04 | 1094 | +1.588 | +1.580 | +1.503 | +0.797 | +0.185 | +0.862 | -0.405 | -0.007 | +0.232 | +0.025 |
| 2025-05 | 1094 | +1.545 | +1.461 | +1.384 | +0.790 | +0.194 | +0.840 | -0.389 | +0.008 | +0.229 | +0.025 |
| 2025-06 | 1094 | +1.427 | +1.321 | +1.255 | +0.828 | +0.157 | +0.842 | -0.377 | +0.004 | +0.238 | +0.019 |
| 2025-07 | 1094 | +1.368 | +1.289 | +1.263 | +0.825 | +0.161 | +0.844 | -0.364 | -0.006 | +0.255 | +0.027 |
| 2025-08 | 1094 | +1.379 | +1.286 | +1.288 | +0.834 | +0.151 | +0.831 | -0.324 | -0.017 | +0.254 | +0.034 |
| 2025-09 | 1094 | +1.256 | +1.100 | +1.174 | +0.849 | +0.138 | +0.821 | -0.330 | -0.028 | +0.266 | +0.033 |
| 2025-10 | 1094 | +1.287 | +1.115 | +1.206 | +0.862 | +0.125 | +0.831 | -0.319 | -0.036 | +0.256 | +0.041 |

- **Per-fold L28 coefficients, holdout** [aim1_params_holdout.parquet]:

| test_month | n_train | icpt_CHI | icpt_MIA | icpt_NY | b_nbs | b_mav | c0 | c_MIA | c_NY | c1_xnd | c2_absdiff |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2025-11 | 1094 | +1.207 | +1.222 | +1.230 | +0.886 | +0.101 | +0.846 | -0.362 | -0.061 | +0.264 | +0.035 |
| 2025-12 | 1095 | +1.249 | +1.283 | +1.250 | +0.884 | +0.102 | +0.852 | -0.380 | -0.057 | +0.261 | +0.045 |
| 2026-01 | 1095 | +1.494 | +1.532 | +1.484 | +0.888 | +0.094 | +0.857 | -0.382 | -0.046 | +0.276 | +0.037 |
| 2026-02 | 1095 | +1.448 | +1.457 | +1.528 | +0.869 | +0.114 | +0.887 | -0.404 | -0.049 | +0.255 | +0.009 |
| 2026-03 | 1095 | +1.697 | +1.735 | +1.834 | +0.871 | +0.108 | +0.905 | -0.418 | -0.107 | +0.249 | +0.012 |
| 2026-04 | 1095 | +1.541 | +1.449 | +1.763 | +0.801 | +0.182 | +0.926 | -0.426 | -0.085 | +0.295 | -0.019 |
| 2026-05 | 1094 | +1.596 | +1.617 | +1.753 | +0.804 | +0.177 | +0.912 | -0.372 | -0.106 | +0.311 | -0.009 |
| 2026-06 | 1094 | +1.554 | +1.776 | +1.861 | +0.756 | +0.224 | +0.907 | -0.348 | -0.114 | +0.307 | -0.001 |
| 2026-07 | 1094 | +1.735 | +2.233 | +2.087 | +0.756 | +0.219 | +0.907 | -0.358 | -0.110 | +0.295 | -0.009 |
| 2026-08 | 1094 | +1.899 | +2.602 | +2.238 | +0.719 | +0.252 | +0.930 | -0.390 | -0.103 | +0.277 | -0.012 |
| 2026-09 | 1094 | +2.123 | +2.947 | +2.380 | +0.690 | +0.276 | +0.962 | -0.416 | -0.115 | +0.248 | -0.014 |
| 2026-10 | 1094 | +2.183 | +3.115 | +2.381 | +0.655 | +0.309 | +0.967 | -0.420 | -0.124 | +0.243 | -0.014 |
| 2026-11 | 1094 | +2.284 | +3.090 | +2.311 | +0.630 | +0.335 | +0.963 | -0.434 | -0.109 | +0.239 | -0.009 |

### C2. Aim 2 (model vs market)
**The 6 tests, development** [aim2_tests.csv]:

| decision_time | metric | n_units | n_dates | model | market | delta | ci_lo | ci_hi | p | bh_q |
|---|---|---|---|---|---|---|---|---|---|---|
| L36 | Brier (primary) | 8044 | 538 | +0.12522 | +0.11862 | +0.00659 | +0.00442 | +0.00880 | 0.00100 | 0.00100 |
| L28 | Brier (primary) | 8402 | 545 | +0.12468 | +0.11708 | +0.00759 | +0.00523 | +0.00992 | 0.00100 | 0.00100 |
| L16 | Brier (primary) | 5278 | 548 | +0.11072 | +0.09221 | +0.01851 | +0.01524 | +0.02180 | 0.00100 | 0.00100 |
| L36 | ladder LL (secondary) | 845 | 405 | +1.38124 | +1.28753 | +0.09371 | +0.05329 | +0.13348 | 0.00100 | 0.00100 |
| L28 | ladder LL (secondary) | 920 | 412 | +1.34784 | +1.23256 | +0.11528 | +0.07594 | +0.15344 | 0.00100 | 0.00100 |
| L16 | ladder LL (secondary) | 412 | 282 | +1.31002 | +1.03327 | +0.27674 | +0.22172 | +0.32855 | 0.00100 | 0.00100 |

The holdout values are in C5 [phase8_results.csv].

- **Price-bin table at L28, development** (cheap bin only; the full table is NOT STORED, it was printed in 5e):
  - Cheap bin [0, 0.10): priced 3.9 / 3.6 / 2.9¢ at L36 / L28 / L16, wins 2.3 / 2.1 / 1.3%.
  - Favorite–longshot gap −0.016 / −0.015 / −0.016, with CIs excluding 0.
  - The model's mean p in that bin is 0.06–0.07.
  - At L28, the 30–70¢ bin: model ≈ 0.32, price ≈ 0.42.

  [CLAUDE.md log 5e; docs/phase5_summary.md].
- **Common-bracket Δ_B** (4,214 brackets): +0.0096 [+0.0066, +0.0125] / +0.0106 [+0.0076, +0.0136] /
  +0.0186 [+0.0150, +0.0223] at L36 / L28 / L16 [docs/phase5_summary.md; CLAUDE.md log 5f].
- **Encompassing** (development, in-sample):

  | Decision time | b_w [95% CI] |
  |---|---|
  | L36 | +0.36 [+0.25, +0.47] |
  | L28 | +0.35 [+0.25, +0.46] |
  | L16 | +0.18 [+0.05, +0.31] |

  b_m is 0.92–1.14 [docs/phase5_summary.md]. The L28 point estimates at full precision were +0.350 (b_w) and +0.920
  (b_m) [CLAUDE.md Phase 7 "Seen before"]. Holdout encompassing: NOT STORED.
- **By city, development:**
  - Miami: Δ_B −0.0010 (L36), −0.0016 (L28), +0.0039 (L16), all CIs including 0.
  - CHI and NY: +0.009 to +0.024.

  [docs/phase5_summary.md]. Holdout by city: NOT STORED.
- **Post-hoc (after 5e):** two-sided cheap brackets win at about the bid (obs − bid +0.006 / −0.001 / −0.003)
  [docs/phase5_summary.md].
- **Overround:** raw − normalized Δ_B ≤ +0.0003 [CLAUDE.md log 5f].

### C3. Aim 3 (information latency, development 2025-01..10 only)
All values are summary only [docs/phase6_summary.md; CLAUDE.md logs 6f, 6g].

**Tests** (BH family of 5):

| Test | n | Estimate [95% CI] | p | q |
|---|---|---|---|---|
| T1 A_15 (01Z + 07Z + 19Z) | 5,351 | +0.006 [−0.005, +0.017] | 0.309 | 0.386 |
| T2 A_60 | 5,312 | +0.024 [+0.010, +0.038] | 0.002 | 0.005 |
| T3 A_120 | 5,289 | +0.038 [+0.014, +0.063] | 0.003 | 0.005 |
| T4 A_60(01Z) − A_60(19Z) | 3,377 | −0.020 [−0.068, +0.031] | 0.414 | 0.414 |
| T5 A_60(07Z) − A_60(19Z) | 3,946 | −0.041 [−0.072, −0.013] | 0.003 | 0.005 |

- **Placebo:**
  - [R − 60, R − 5]: +0.033 [+0.015, +0.051] (pre-registered).
  - Post-hoc earlier windows: [R − 120, R − 60] +0.023 [+0.004, +0.043]; [R − 180, R − 120] +0.008 [−0.013, +0.028].
- **Curve** (pooled): A = +0.009 / +0.006 / +0.010 / +0.024 / +0.038 / +0.047 at k = 5 / 15 / 30 / 60 / 120 / 180 min.
- **Cost:** the mean |r_60| is 0.8–2.5¢, while half-spread + fee is 3.7–5.9¢.
- **07Z:** 27% of brackets requote within 60 min, and the half-spread is 4.3¢.
- **13Z** (excluded): A_60 = +0.21.
- **Prediction** (test months 2025-07..10, n = 5,149):

  | Model | Log loss | Accuracy | Macro AUC |
  |---|---|---|---|
  | Persistence | — | 0.494 | — |
  | Base rate | 1.061 | 0.494 | 0.50 |
  | LR (λ = 0) | 1.116 | 0.481 | 0.62 |

  Δ log loss = +0.055 [+0.016, +0.096]. The flat share is 0.586 in training vs 0.494 in test.

### C4. Aim 4 (backtest)
**PRIMARY, development** [aim4_tests.csv]:

| arm | universe | n_trades | n_dates | M | ci_lo | ci_hi | p | q | edge |
|---|---|---|---|---|---|---|---|---|---|
| (a) model | 7241 | 4364 | 453 | -0.01965 | -0.03224 | -0.00631 | 0.00300 | 0.00750 | no |
| (b) combined | 7241 | 1956 | 447 | +0.00830 | -0.01028 | +0.02596 | 0.38881 | 0.38881 | no |
| (c) longshot | 7241 | 1884 | 437 | -0.00929 | -0.01668 | -0.00233 | 0.00500 | 0.00750 | no |

**12 configurations, development** [phase8_desc_dev/aim4_configs.csv] (= Phase 7 values):

| config | universe | trades | dates | YES | NO | mean_cost | win_rate | total | M | M_CI | p | max_dd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| (a) model L28 fee1x | 7241 | 4364 | 453 | 2020 | 2344 | 0.4358 | 0.4317 | -85.77 | -0.0197 | [-0.0322, -0.0063] | 0.0030 | +86.41 |
| (b) combined L28 fee1x | 7241 | 1956 | 447 | 647 | 1309 | 0.6587 | 0.6830 | +16.23 | +0.0083 | [-0.0103, +0.0260] | 0.3888 | +9.7500 |
| (c) longshot L28 fee1x | 7241 | 1884 | 437 | 0 | 1884 | 0.9738 | 0.9745 | -17.51 | -0.0093 | [-0.0167, -0.0023] | 0.0050 | +19.39 |
| (a) model L28 fee2x | 7241 | 4014 | 453 | 1863 | 2151 | 0.4303 | 0.4280 | -114.15 | -0.0284 | [-0.0413, -0.0149] | 0.0010 | +114.61 |
| (b) combined L28 fee2x | 7241 | 1405 | 430 | 430 | 975 | 0.6816 | 0.7117 | +5.2900 | +0.0038 | [-0.0171, +0.0239] | 0.7346 | +12.04 |
| (c) longshot L28 fee2x | 7241 | 1884 | 437 | 0 | 1884 | 0.9738 | 0.9745 | -17.93 | -0.0095 | [-0.0169, -0.0026] | 0.0050 | +19.77 |
| (a) model L16 fee1x | 4921 | 2922 | 450 | 1552 | 1370 | 0.3586 | 0.3392 | -99.13 | -0.0339 | [-0.0470, -0.0215] | 0.0010 | +100.57 |
| (b) combined L16 fee1x | 4921 | 1391 | 431 | 470 | 921 | 0.7572 | 0.7779 | +8.1200 | +0.0058 | [-0.0134, +0.0243] | 0.6007 | +12.84 |
| (c) longshot L16 fee1x | 4921 | 1335 | 407 | 0 | 1335 | 0.9746 | 0.9790 | -7.4200 | -0.0056 | [-0.0133, +0.0015] | 0.1319 | +10.18 |
| (a) model L16 fee2x | 4921 | 2753 | 449 | 1476 | 1277 | 0.3502 | 0.3324 | -113.63 | -0.0413 | [-0.0547, -0.0286] | 0.0010 | +114.44 |
| (b) combined L16 fee2x | 4921 | 1039 | 405 | 304 | 735 | 0.7909 | 0.8046 | -9.7000 | -0.0093 | [-0.0309, +0.0118] | 0.3778 | +17.22 |
| (c) longshot L16 fee2x | 4921 | 1335 | 407 | 0 | 1335 | 0.9746 | 0.9790 | -7.7800 | -0.0058 | [-0.0136, +0.0011] | 0.1139 | +10.42 |

**12 configurations, holdout** [phase8_desc_holdout/aim4_configs.csv]:

| config | universe | trades | dates | YES | NO | mean_cost | win_rate | total | M | M_CI | p | max_dd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| (a) model L28 fee1x | 6730 | 4929 | 375 | 2583 | 2346 | 0.3882 | 0.3808 | -108.10 | -0.0219 | [-0.0320, -0.0120] | 0.0010 | +112.42 |
| (b) combined L28 fee1x | 6730 | 1906 | 375 | 529 | 1377 | 0.7722 | 0.8033 | +31.66 | +0.0166 | [+0.0006, +0.0325] | 0.0430 | +8.5000 |
| (c) longshot L28 fee1x | 6730 | 2560 | 375 | 0 | 2560 | 0.9677 | 0.9758 | -4.8600 | -0.0019 | [-0.0080, +0.0038] | 0.5417 | +9.6500 |
| (a) model L28 fee2x | 6730 | 4634 | 375 | 2445 | 2189 | 0.3820 | 0.3746 | -141.02 | -0.0304 | [-0.0405, -0.0206] | 0.0010 | +144.40 |
| (b) combined L28 fee2x | 6730 | 1263 | 360 | 302 | 961 | 0.8075 | 0.8488 | +24.54 | +0.0194 | [+0.0000, +0.0375] | 0.0510 | +5.0000 |
| (c) longshot L28 fee2x | 6730 | 2560 | 375 | 0 | 2560 | 0.9677 | 0.9758 | -6.4700 | -0.0025 | [-0.0086, +0.0032] | 0.4208 | +10.14 |
| (a) model L16 fee1x | 6716 | 4842 | 376 | 2798 | 2044 | 0.3110 | 0.2972 | -136.08 | -0.0281 | [-0.0378, -0.0185] | 0.0010 | +140.54 |
| (b) combined L16 fee1x | 6716 | 2427 | 376 | 663 | 1764 | 0.8163 | 0.8216 | -20.46 | -0.0084 | [-0.0243, +0.0074] | 0.3168 | +41.74 |
| (c) longshot L16 fee1x | 6716 | 1909 | 376 | 0 | 1909 | 0.9668 | 0.9717 | -9.6700 | -0.0051 | [-0.0127, +0.0020] | 0.1549 | +13.01 |
| (a) model L16 fee2x | 6716 | 4620 | 376 | 2686 | 1934 | 0.3041 | 0.2931 | -154.37 | -0.0334 | [-0.0431, -0.0236] | 0.0010 | +157.94 |
| (b) combined L16 fee2x | 6716 | 1688 | 371 | 326 | 1362 | 0.8676 | 0.8827 | -6.2600 | -0.0037 | [-0.0188, +0.0118] | 0.6327 | +20.98 |
| (c) longshot L16 fee2x | 6716 | 1909 | 376 | 0 | 1909 | 0.9668 | 0.9717 | -11.04 | -0.0058 | [-0.0134, +0.0013] | 0.1149 | +14.12 |

**Cost breakdown, development** (M at mid with no fee / at quote with no fee / at quote with fee)
[phase8_desc_dev/aim4_cost_breakdown.csv]:

| config | trades | M_mid_nofee | M_quote_nofee | M_quote_fee |
|---|---|---|---|---|
| (a) model L28 fee1x | 4364 | +0.0153 | -0.0041 | -0.0197 |
| (b) combined L28 fee1x | 1956 | +0.0425 | +0.0243 | +0.0083 |
| (c) longshot L28 fee1x | 1884 | +0.0178 | +0.0007 | -0.0093 |
| (a) model L28 fee2x | 4014 | +0.0170 | -0.0023 | -0.0284 |
| (b) combined L28 fee2x | 1405 | +0.0479 | +0.0301 | +0.0038 |
| (c) longshot L28 fee2x | 1884 | +0.0178 | +0.0007 | -0.0095 |
| (a) model L16 fee1x | 2922 | -0.0022 | -0.0194 | -0.0339 |
| (b) combined L16 fee1x | 1391 | +0.0371 | +0.0207 | +0.0058 |
| (c) longshot L16 fee1x | 1335 | +0.0207 | +0.0044 | -0.0056 |
| (a) model L16 fee2x | 2753 | -0.0010 | -0.0179 | -0.0413 |
| (b) combined L16 fee2x | 1039 | +0.0298 | +0.0138 | -0.0093 |
| (c) longshot L16 fee2x | 1335 | +0.0207 | +0.0044 | -0.0058 |

**Cost breakdown, holdout** [phase8_desc_holdout/aim4_cost_breakdown.csv]:

| config | trades | M_mid_nofee | M_quote_nofee | M_quote_fee |
|---|---|---|---|---|
| (a) model L28 fee1x | 4929 | +0.0006 | -0.0074 | -0.0219 |
| (b) combined L28 fee1x | 1906 | +0.0384 | +0.0310 | +0.0166 |
| (c) longshot L28 fee1x | 2560 | +0.0148 | +0.0081 | -0.0019 |
| (a) model L28 fee2x | 4634 | +0.0006 | -0.0074 | -0.0304 |
| (b) combined L28 fee2x | 1263 | +0.0486 | +0.0413 | +0.0194 |
| (c) longshot L28 fee2x | 2560 | +0.0148 | +0.0081 | -0.0025 |
| (a) model L16 fee1x | 4842 | -0.0053 | -0.0138 | -0.0281 |
| (b) combined L16 fee1x | 2427 | +0.0131 | +0.0053 | -0.0084 |
| (c) longshot L16 fee1x | 1909 | +0.0118 | +0.0049 | -0.0051 |
| (a) model L16 fee2x | 4620 | -0.0026 | -0.0110 | -0.0334 |
| (b) combined L16 fee2x | 1688 | +0.0221 | +0.0151 | -0.0037 |
| (c) longshot L16 fee2x | 1909 | +0.0118 | +0.0049 | -0.0058 |

**By city, development** [phase8_desc_dev/by_city.csv]:

| config | city | trades | dates | YES | NO | M [95% CI] | p | M_mid_nofee | M_quote_nofee | M_quote_fee |
|---|---|---|---|---|---|---|---|---|---|---|
| (a) model L28 | CHI | 1569 | 439 | 712 | 857 | -0.0355 [-0.0544, -0.0150] | 0.0010 | -0.0001 | -0.0199 | -0.0355 |
| (a) model L28 | MIA | 1199 | 433 | 521 | 678 | +0.0184 [-0.0053, +0.0434] | 0.1499 | +0.0551 | +0.0343 | +0.0184 |
| (a) model L28 | NY | 1596 | 446 | 787 | 809 | -0.0327 [-0.0507, -0.0144] | 0.0020 | +0.0005 | -0.0174 | -0.0327 |
| (b) combined L28 | CHI | 667 | 335 | 139 | 528 | +0.0005 [-0.0278, +0.0304] | 0.9965 | +0.0345 | +0.0163 | +0.0005 |
| (b) combined L28 | MIA | 809 | 405 | 404 | 405 | +0.0251 [-0.0059, +0.0552] | 0.1159 | +0.0611 | +0.0414 | +0.0251 |
| (b) combined L28 | NY | 480 | 285 | 104 | 376 | -0.0092 [-0.0443, +0.0238] | 0.5957 | +0.0224 | +0.0068 | -0.0092 |
| (c) longshot L28 | CHI | 604 | 353 | 0 | 604 | -0.0007 [-0.0119, +0.0086] | 0.9395 | +0.0274 | +0.0093 | -0.0007 |
| (c) longshot L28 | MIA | 641 | 375 | 0 | 641 | -0.0102 [-0.0229, +0.0009] | 0.0680 | +0.0173 | -0.0002 | -0.0102 |
| (c) longshot L28 | NY | 639 | 380 | 0 | 639 | -0.0165 [-0.0299, -0.0041] | 0.0160 | +0.0092 | -0.0065 | -0.0165 |
| (a) model L16 | CHI | 1634 | 448 | 871 | 763 | -0.0338 [-0.0501, -0.0179] | 0.0010 | -0.0038 | -0.0193 | -0.0338 |
| (a) model L16 | MIA | 466 | 250 | 208 | 258 | -0.0060 [-0.0437, +0.0354] | 0.7846 | +0.0312 | +0.0087 | -0.0060 |
| (a) model L16 | NY | 822 | 319 | 473 | 349 | -0.0499 [-0.0691, -0.0286] | 0.0010 | -0.0181 | -0.0357 | -0.0499 |
| (b) combined L16 | CHI | 763 | 380 | 194 | 569 | +0.0183 [-0.0063, +0.0420] | 0.1579 | +0.0474 | +0.0329 | +0.0183 |
| (b) combined L16 | MIA | 362 | 229 | 179 | 183 | -0.0244 [-0.0696, +0.0190] | 0.2649 | +0.0121 | -0.0092 | -0.0244 |
| (b) combined L16 | NY | 266 | 176 | 97 | 169 | +0.0112 [-0.0333, +0.0571] | 0.6027 | +0.0417 | +0.0262 | +0.0112 |
| (c) longshot L16 | CHI | 579 | 343 | 0 | 579 | -0.0027 [-0.0155, +0.0082] | 0.6937 | +0.0203 | +0.0073 | -0.0027 |
| (c) longshot L16 | MIA | 381 | 267 | 0 | 381 | -0.0171 [-0.0343, -0.0013] | 0.0300 | +0.0132 | -0.0071 | -0.0171 |
| (c) longshot L16 | NY | 375 | 265 | 0 | 375 | +0.0018 [-0.0097, +0.0107] | 0.6817 | +0.0288 | +0.0118 | +0.0018 |

**By city, holdout** [phase8_desc_holdout/by_city.csv]:

| config | city | trades | dates | YES | NO | M [95% CI] | p | M_mid_nofee | M_quote_nofee | M_quote_fee |
|---|---|---|---|---|---|---|---|---|---|---|
| (a) model L28 | CHI | 1854 | 375 | 995 | 859 | -0.0262 [-0.0416, -0.0101] | 0.0010 | -0.0038 | -0.0118 | -0.0262 |
| (a) model L28 | MIA | 1358 | 371 | 651 | 707 | -0.0002 [-0.0218, +0.0222] | 1.0000 | +0.0225 | +0.0146 | -0.0002 |
| (a) model L28 | NY | 1717 | 374 | 937 | 780 | -0.0345 [-0.0508, -0.0191] | 0.0010 | -0.0120 | -0.0200 | -0.0345 |
| (b) combined L28 | CHI | 575 | 294 | 62 | 513 | -0.0040 [-0.0298, +0.0224] | 0.7746 | +0.0170 | +0.0098 | -0.0040 |
| (b) combined L28 | MIA | 846 | 359 | 344 | 502 | +0.0335 [+0.0063, +0.0599] | 0.0230 | +0.0557 | +0.0482 | +0.0335 |
| (b) combined L28 | NY | 485 | 281 | 123 | 362 | +0.0116 [-0.0216, +0.0437] | 0.5147 | +0.0335 | +0.0262 | +0.0116 |
| (c) longshot L28 | CHI | 849 | 369 | 0 | 849 | +0.0041 [-0.0058, +0.0129] | 0.3858 | +0.0207 | +0.0141 | +0.0041 |
| (c) longshot L28 | MIA | 866 | 368 | 0 | 866 | -0.0011 [-0.0113, +0.0077] | 0.8076 | +0.0155 | +0.0089 | -0.0011 |
| (c) longshot L28 | NY | 845 | 371 | 0 | 845 | -0.0087 [-0.0192, +0.0023] | 0.1239 | +0.0081 | +0.0013 | -0.0087 |
| (a) model L16 | CHI | 1865 | 373 | 1144 | 721 | -0.0280 [-0.0404, -0.0152] | 0.0010 | -0.0062 | -0.0142 | -0.0280 |
| (a) model L16 | MIA | 1305 | 371 | 652 | 653 | -0.0190 [-0.0408, +0.0030] | 0.0910 | +0.0056 | -0.0039 | -0.0190 |
| (a) model L16 | NY | 1672 | 374 | 1002 | 670 | -0.0353 [-0.0505, -0.0205] | 0.0010 | -0.0129 | -0.0212 | -0.0353 |
| (b) combined L16 | CHI | 760 | 335 | 140 | 620 | -0.0281 [-0.0523, -0.0025] | 0.0310 | -0.0078 | -0.0149 | -0.0281 |
| (b) combined L16 | MIA | 909 | 368 | 300 | 609 | -0.0037 [-0.0327, +0.0246] | 0.8026 | +0.0188 | +0.0104 | -0.0037 |
| (b) combined L16 | NY | 758 | 349 | 223 | 535 | +0.0056 [-0.0220, +0.0339] | 0.6727 | +0.0271 | +0.0194 | +0.0056 |
| (c) longshot L16 | CHI | 639 | 333 | 0 | 639 | -0.0030 [-0.0160, +0.0085] | 0.6397 | +0.0138 | +0.0070 | -0.0030 |
| (c) longshot L16 | MIA | 642 | 348 | 0 | 642 | +0.0015 [-0.0098, +0.0114] | 0.8056 | +0.0183 | +0.0115 | +0.0015 |
| (c) longshot L16 | NY | 628 | 352 | 0 | 628 | -0.0138 [-0.0286, +0.0001] | 0.0560 | +0.0032 | -0.0038 | -0.0138 |

**Combined coefficients by test month, development** [aim4_combined_params.parquet]:

| decision_time | test_month | n_train | a | b_m | b_w | converged |
|---|---|---|---|---|---|---|
| L28 | 2024-08 | 1161 | +0.397 | +0.561 | +0.766 | True |
| L28 | 2024-09 | 1631 | +0.338 | +0.626 | +0.660 | True |
| L28 | 2024-10 | 2041 | +0.371 | +0.684 | +0.650 | True |
| L28 | 2024-11 | 2317 | +0.332 | +0.749 | +0.565 | True |
| L28 | 2024-12 | 2772 | +0.329 | +0.810 | +0.514 | True |
| L28 | 2025-01 | 3296 | +0.308 | +0.811 | +0.495 | True |
| L28 | 2025-02 | 3818 | +0.294 | +0.890 | +0.414 | True |
| L28 | 2025-03 | 4286 | +0.257 | +0.903 | +0.367 | True |
| L28 | 2025-04 | 4800 | +0.261 | +0.930 | +0.348 | True |
| L28 | 2025-05 | 5304 | +0.267 | +0.916 | +0.361 | True |
| L28 | 2025-06 | 5428 | +0.246 | +0.994 | +0.279 | True |
| L28 | 2025-07 | 5583 | +0.221 | +0.997 | +0.255 | True |
| L28 | 2025-08 | 5692 | +0.225 | +0.973 | +0.276 | True |
| L28 | 2025-09 | 5759 | +0.255 | +0.994 | +0.285 | True |
| L28 | 2025-10 | 5842 | +0.246 | +0.963 | +0.295 | True |
| L16 | 2024-08 | 357 | +0.677 | +0.891 | +0.755 | True |
| L16 | 2024-09 | 521 | +0.543 | +1.041 | +0.535 | True |
| L16 | 2024-10 | 675 | +0.544 | +1.071 | +0.498 | True |
| L16 | 2024-11 | 819 | +0.432 | +1.143 | +0.349 | True |
| L16 | 2024-12 | 1158 | +0.398 | +0.997 | +0.422 | True |
| L16 | 2025-01 | 1505 | +0.416 | +1.038 | +0.411 | True |
| L16 | 2025-02 | 1787 | +0.446 | +1.077 | +0.418 | True |
| L16 | 2025-03 | 2068 | +0.369 | +1.108 | +0.326 | True |
| L16 | 2025-04 | 2387 | +0.344 | +1.139 | +0.293 | True |
| L16 | 2025-05 | 2681 | +0.342 | +1.147 | +0.271 | True |
| L16 | 2025-06 | 2898 | +0.276 | +1.169 | +0.188 | True |
| L16 | 2025-07 | 3129 | +0.316 | +1.158 | +0.220 | True |
| L16 | 2025-08 | 3395 | +0.303 | +1.161 | +0.209 | True |
| L16 | 2025-09 | 3731 | +0.266 | +1.167 | +0.178 | True |
| L16 | 2025-10 | 4068 | +0.240 | +1.124 | +0.184 | True |

**Combined coefficients by test month, holdout** [aim4_combined_params_holdout.parquet]:

| decision_time | test_month | n_train | a | b_m | b_w | converged |
|---|---|---|---|---|---|---|
| L28 | 2025-11 | 6085 | +0.252 | +0.975 | +0.287 | True |
| L28 | 2025-12 | 6143 | +0.257 | +1.012 | +0.259 | True |
| L28 | 2026-01 | 6174 | +0.258 | +1.029 | +0.242 | True |
| L28 | 2026-02 | 6209 | +0.205 | +1.013 | +0.208 | True |
| L28 | 2026-03 | 6245 | +0.228 | +1.028 | +0.212 | True |
| L28 | 2026-04 | 6289 | +0.221 | +1.034 | +0.195 | True |
| L28 | 2026-05 | 6319 | +0.228 | +1.047 | +0.187 | True |
| L28 | 2026-06 | 6369 | +0.237 | +1.047 | +0.193 | True |
| L28 | 2026-07 | 6389 | +0.240 | +1.053 | +0.191 | True |
| L28 | 2026-08 | 6425 | +0.234 | +1.069 | +0.174 | True |
| L28 | 2026-09 | 6446 | +0.222 | +1.079 | +0.155 | True |
| L28 | 2026-10 | 6493 | +0.220 | +1.123 | +0.121 | True |
| L28 | 2026-11 | 6532 | +0.214 | +1.142 | +0.101 | True |
| L16 | 2025-11 | 4459 | +0.228 | +1.142 | +0.160 | True |
| L16 | 2025-12 | 4648 | +0.228 | +1.240 | +0.097 | True |
| L16 | 2026-01 | 4850 | +0.212 | +1.241 | +0.087 | True |
| L16 | 2026-02 | 5113 | +0.178 | +1.234 | +0.060 | True |
| L16 | 2026-03 | 5333 | +0.186 | +1.264 | +0.043 | True |
| L16 | 2026-04 | 5566 | +0.186 | +1.262 | +0.031 | True |
| L16 | 2026-05 | 5804 | +0.171 | +1.264 | +0.015 | True |
| L16 | 2026-06 | 6023 | +0.172 | +1.254 | +0.025 | True |
| L16 | 2026-07 | 6228 | +0.139 | +1.220 | +0.025 | True |
| L16 | 2026-08 | 6389 | +0.129 | +1.203 | +0.026 | True |
| L16 | 2026-09 | 6447 | +0.137 | +1.159 | +0.058 | True |
| L16 | 2026-10 | 6496 | +0.128 | +1.152 | +0.057 | True |
| L16 | 2026-11 | 6519 | +0.125 | +1.155 | +0.051 | True |

### C5. Phase 8 (confirmatory holdout)
**13 tests with the registered verdicts** [phase8_results.csv]. For Aim 4 and Miami the estimate is M; n is
city-days (Aim 1), brackets (Brier and headline), events (ladder LL) or trades (Aim 4, Miami):

| family | test | n | dates | estimate | 95% CI | p | q | verdict |
|---|---|---|---|---|---|---|---|---|
| aim1 | Aim 1: P_scaled − P_fixed ladder LL, L28 | 1127 | 376 | -0.03947 | [-0.05793, -0.02201] | 0.0010 | 0.0010 | supported |
| aim2 | Aim 2: Brier model − market, L36 | 6628 | 373 | +0.01154 | [+0.00933, +0.01390] | 0.0010 | 0.0010 | model and market differ: market more accurate |
| aim2 | Aim 2: Brier model − market, L28 | 6730 | 375 | +0.01291 | [+0.01058, +0.01535] | 0.0010 | 0.0010 | model and market differ: market more accurate |
| aim2 | Aim 2: Brier model − market, L16 | 6716 | 376 | +0.02110 | [+0.01810, +0.02414] | 0.0010 | 0.0010 | model and market differ: market more accurate |
| aim2 | Aim 2: ladder LL model − market, L36 | 1080 | 371 | +0.19118 | [+0.15744, +0.22631] | 0.0010 | 0.0010 | model and market differ: market more accurate |
| aim2 | Aim 2: ladder LL model − market, L28 | 1112 | 374 | +0.22069 | [+0.18579, +0.25648] | 0.0010 | 0.0010 | model and market differ: market more accurate |
| aim2 | Aim 2: ladder LL model − market, L16 | 1083 | 376 | +0.31015 | [+0.27217, +0.34872] | 0.0010 | 0.0010 | model and market differ: market more accurate |
| headline | Headline: Brier(p_c) − Brier(price), L28 | 6730 | 375 | -0.00023 | [-0.00075, +0.00033] | 0.4318 | 0.4318 | not supported |
| aim4 | Aim 4: arm (a) model, L28, 1x fee | 4929 | 375 | -0.02193 | [-0.03197, -0.01196] | 0.0010 | 0.0030 | significantly negative (no edge) |
| aim4 | Aim 4: arm (b) combined, L28, 1x fee | 1906 | 375 | +0.01661 | [+0.00057, +0.03251] | 0.0430 | 0.0645 | has an edge |
| aim4 | Aim 4: arm (c) longshot, L28, 1x fee | 2560 | 375 | -0.00190 | [-0.00797, +0.00383] | 0.5417 | 0.5417 | no edge detected |
| miami | Miami: arm (a) model, L28, 1x fee, MIA | 1358 | 374 | -0.00024 | [-0.02177, +0.02217] | 1.0000 | 1.0000 | no edge detected |
| miami | Miami: arm (b) combined, L28, 1x fee, MIA | 846 | 374 | +0.03351 | [+0.00628, +0.05991] | 0.0230 | 0.0460 | has an edge |

**Development dry run vs holdout** [phase8_results_dev.csv, phase8_results.csv]:

| test | dev estimate | dev 95% CI | dev p | dev q | holdout estimate | holdout 95% CI |
|---|---|---|---|---|---|---|
| Aim 1: P_scaled − P_fixed ladder LL, L28 | -0.04755 | [-0.05950, -0.03605] | 0.0010 | 0.0010 | -0.03947 | [-0.05793, -0.02201] |
| Aim 2: Brier model − market, L36 | +0.00659 | [+0.00442, +0.00880] | 0.0010 | 0.0010 | +0.01154 | [+0.00933, +0.01390] |
| Aim 2: Brier model − market, L28 | +0.00759 | [+0.00523, +0.00992] | 0.0010 | 0.0010 | +0.01291 | [+0.01058, +0.01535] |
| Aim 2: Brier model − market, L16 | +0.01851 | [+0.01524, +0.02180] | 0.0010 | 0.0010 | +0.02110 | [+0.01810, +0.02414] |
| Aim 2: ladder LL model − market, L36 | +0.09371 | [+0.05329, +0.13348] | 0.0010 | 0.0010 | +0.19118 | [+0.15744, +0.22631] |
| Aim 2: ladder LL model − market, L28 | +0.11528 | [+0.07594, +0.15344] | 0.0010 | 0.0010 | +0.22069 | [+0.18579, +0.25648] |
| Aim 2: ladder LL model − market, L16 | +0.27674 | [+0.22172, +0.32855] | 0.0010 | 0.0010 | +0.31015 | [+0.27217, +0.34872] |
| Headline: Brier(p_c) − Brier(price), L28 | -0.00017 | [-0.00102, +0.00071] | 0.6757 | 0.6757 | -0.00023 | [-0.00075, +0.00033] |
| Aim 4: arm (a) model, L28, 1x fee | -0.01965 | [-0.03224, -0.00631] | 0.0030 | 0.0075 | -0.02193 | [-0.03197, -0.01196] |
| Aim 4: arm (b) combined, L28, 1x fee | +0.00830 | [-0.01028, +0.02596] | 0.3888 | 0.3888 | +0.01661 | [+0.00057, +0.03251] |
| Aim 4: arm (c) longshot, L28, 1x fee | -0.00929 | [-0.01668, -0.00233] | 0.0050 | 0.0075 | -0.00190 | [-0.00797, +0.00383] |
| Miami: arm (a) model, L28, 1x fee, MIA | +0.01842 | [-0.00527, +0.04335] | 0.1499 | 0.1499 | -0.00024 | [-0.02177, +0.02217] |
| Miami: arm (b) combined, L28, 1x fee, MIA | +0.02508 | [-0.00592, +0.05516] | 0.1159 | 0.1499 | +0.03351 | [+0.00628, +0.05991] |

**Item-20 table, holdout without 2026-07-05..09-04** (estimates and CIs only, no p)
[phase8_desc_holdout/item20_without_pilot.csv]:

| family | test | estimate | ci_lo | ci_hi | n | n_dates |
|---|---|---|---|---|---|---|
| aim1 | Aim 1: P_scaled − P_fixed ladder LL, L28 | -0.0468 | -0.0681 | -0.0261 | 941 | 314 |
| aim2 | Aim 2: Brier model − market, L36 | +0.0124 | +0.0098 | +0.0148 | 5531 | 312 |
| aim2 | Aim 2: Brier model − market, L28 | +0.0132 | +0.0105 | +0.0160 | 5614 | 313 |
| aim2 | Aim 2: Brier model − market, L16 | +0.0238 | +0.0205 | +0.0271 | 5600 | 314 |
| aim2 | Aim 2: ladder LL model − market, L36 | +0.2030 | +0.1639 | +0.2442 | 898 | 310 |
| aim2 | Aim 2: ladder LL model − market, L28 | +0.2289 | +0.1888 | +0.2702 | 926 | 312 |
| aim2 | Aim 2: ladder LL model − market, L16 | +0.3403 | +0.2999 | +0.3833 | 897 | 314 |
| headline | Headline: Brier(p_c) − Brier(price), L28 | -0.0002 | -0.0008 | +0.0005 | 5614 | 313 |
| aim4 | Aim 4: arm (a) model, L28, 1x fee | -0.0209 | -0.0321 | -0.0095 | 4129 | 313 |
| aim4 | Aim 4: arm (b) combined, L28, 1x fee | +0.0165 | -0.0010 | +0.0334 | 1679 | 313 |
| aim4 | Aim 4: arm (c) longshot, L28, 1x fee | -0.0029 | -0.0099 | +0.0039 | 2134 | 313 |
| miami | Miami: arm (a) model, L28, 1x fee, MIA | -0.0024 | -0.0273 | +0.0216 | 1137 | 312 |
| miami | Miami: arm (b) combined, L28, 1x fee, MIA | +0.0350 | +0.0073 | +0.0621 | 739 | 312 |

(The development version equals the 13 development tests, because no development date falls in the window
[phase8_desc_dev/item20_without_pilot.csv].)

**Lag +60, development** [phase8_desc_dev/lag60.csv]:

| test | estimate | ci_lo | ci_hi | n | n_dates |
|---|---|---|---|---|---|
| Aim 1 L28 Δ (lag+60) | -0.0490 | -0.0611 | -0.0375 | 1646 | 549 |
| Aim 2 Δ_B L36 (lag+60) | +0.0066 | +0.0044 | +0.0088 | 8044 | 538 |
| Aim 2 Δ_B L28 (lag+60) | +0.0077 | +0.0053 | +0.0100 | 8402 | 545 |
| Aim 2 Δ_B L16 (lag+60) | +0.0189 | +0.0156 | +0.0221 | 5278 | 548 |

**Lag +60, holdout** [phase8_desc_holdout/lag60.csv]:

| test | estimate | ci_lo | ci_hi | n | n_dates |
|---|---|---|---|---|---|
| Aim 1 L28 Δ (lag+60) | -0.0391 | -0.0580 | -0.0215 | 1127 | 376 |
| Aim 2 Δ_B L36 (lag+60) | +0.0117 | +0.0095 | +0.0141 | 6628 | 373 |
| Aim 2 Δ_B L28 (lag+60) | +0.0130 | +0.0106 | +0.0155 | 6730 | 375 |
| Aim 2 Δ_B L16 (lag+60) | +0.0215 | +0.0185 | +0.0245 | 6716 | 376 |

**Headline Δ at L36 and L16, development** [phase8_desc_dev/headline_L36_L16.csv]:

| decision_time | n | dates | delta | ci_lo | ci_hi |
|---|---|---|---|---|---|
| L36 | 6799 | 447 | -0.0007 | -0.0015 | +0.0001 |
| L16 | 4921 | 457 | -0.0002 | -0.0010 | +0.0007 |

**Headline Δ at L36 and L16, holdout** [phase8_desc_holdout/headline_L36_L16.csv]:

| decision_time | n | dates | delta | ci_lo | ci_hi |
|---|---|---|---|---|---|
| L36 | 6628 | 373 | -0.0006 | -0.0012 | +0.0001 |
| L16 | 6716 | 376 | -0.0001 | -0.0006 | +0.0005 |

**Season tables, all cities.** Seasons are by target date. On development, JJA = Aug 2024 + Jun–Aug 2025 and
SON = Sep–Nov 2024 + Sep–Oct 2025. Holdout SON = Nov 2025 + Sep–Nov 11 2026.

Arms at L28, 1× fee (trades / dates / M [CI]), development [phase8_desc_dev/season_arms.csv]:

| season | city | (a) model | (b) combined | (c) longshot |
|---|---|---|---|---|
| DJF | all | 939/90/-0.007 [-0.034, +0.021] | 502/89/+0.011 [-0.020, +0.044] | 426/90/-0.015 [-0.033, -0.000] |
| MAM | all | 948/92/-0.014 [-0.042, +0.013] | 413/92/+0.008 [-0.030, +0.045] | 375/92/-0.011 [-0.028, +0.005] |
| JJA | all | 1189/123/-0.020 [-0.044, +0.005] | 469/121/+0.031 [-0.008, +0.070] | 541/123/-0.007 [-0.021, +0.004] |
| SON | all | 1288/148/-0.032 [-0.055, -0.006] | 572/145/-0.013 [-0.047, +0.023] | 542/132/-0.006 [-0.017, +0.005] |
| JJA without 2026-07-05..09-04 | all | 1189/123/-0.020 [-0.044, +0.005] | 469/121/+0.031 [-0.008, +0.070] | 541/123/-0.007 [-0.021, +0.004] |

Arms at L28, 1× fee, holdout [phase8_desc_holdout/season_arms.csv]:

| season | city | (a) model | (b) combined | (c) longshot |
|---|---|---|---|---|
| DJF | all | 1181/90/-0.011 [-0.031, +0.009] | 546/90/+0.019 [-0.009, +0.050] | 678/90/-0.009 [-0.023, +0.004] |
| MAM | all | 1273/92/-0.010 [-0.029, +0.010] | 571/92/+0.020 [-0.010, +0.049] | 606/92/+0.003 [-0.010, +0.015] |
| JJA | all | 1218/92/-0.022 [-0.039, -0.006] | 324/92/+0.008 [-0.030, +0.048] | 609/92/+0.005 [-0.005, +0.014] |
| SON | all | 1257/101/-0.044 [-0.065, -0.021] | 465/101/+0.016 [-0.022, +0.051] | 667/101/-0.006 [-0.019, +0.006] |
| JJA without 2026-07-05..09-04 | all | 468/34/-0.020 [-0.048, +0.009] | 113/34/+0.004 [-0.064, +0.066] | 212/34/+0.011 [-0.005, +0.025] |

Headline Δ by season, development [phase8_desc_dev/season_headline.csv]:

| season | city | n | dates | delta [95% CI] |
|---|---|---|---|---|
| DJF | all | 1514 | 90 | -0.00002 [-0.00217, +0.00207] |
| MAM | all | 1525 | 92 | -0.00080 [-0.00245, +0.00096] |
| JJA | all | 2049 | 123 | -0.00073 [-0.00220, +0.00070] |
| SON | all | 2153 | 148 | +0.00069 [-0.00112, +0.00240] |
| JJA without 2026-07-05..09-04 | all | 2049 | 123 | -0.00073 [-0.00220, +0.00070] |

Headline Δ by season, holdout [phase8_desc_holdout/season_headline.csv]:

| season | city | n | dates | delta [95% CI] |
|---|---|---|---|---|
| DJF | all | 1616 | 90 | +0.00013 [-0.00122, +0.00154] |
| MAM | all | 1649 | 92 | -0.00044 [-0.00152, +0.00060] |
| JJA | all | 1656 | 92 | -0.00054 [-0.00123, +0.00015] |
| SON | all | 1809 | 101 | -0.00007 [-0.00115, +0.00107] |
| JJA without 2026-07-05..09-04 | all | 612 | 34 | -0.00041 [-0.00125, +0.00051] |

Market activity on L28 scored brackets, development [phase8_desc_dev/season_activity.csv]:

| season | city | brackets | spread_mean | spread_median | share_one_sided | median_cum_volume |
|---|---|---|---|---|---|---|
| DJF | all | 1514 | 0.0366 | 0.0400 | 0.1962 | +825.00 |
| MAM | all | 1525 | 0.0403 | 0.0400 | 0.1993 | +315.00 |
| JJA | all | 2049 | 0.0412 | 0.0400 | 0.1620 | +450.00 |
| SON | all | 2153 | 0.0452 | 0.0400 | 0.1403 | +501.00 |
| JJA without 2026-07-05..09-04 | all | 2049 | 0.0412 | 0.0400 | 0.1620 | +450.00 |

Market activity on L28 scored brackets, holdout [phase8_desc_holdout/season_activity.csv]:

| season | city | brackets | spread_mean | spread_median | share_one_sided | median_cum_volume |
|---|---|---|---|---|---|---|
| DJF | all | 1616 | 0.0195 | 0.0100 | 0.0545 | +1,533.50 |
| MAM | all | 1649 | 0.0157 | 0.0100 | 0.0825 | +2,098.78 |
| JJA | all | 1656 | 0.0152 | 0.0100 | 0.1353 | +1,253.56 |
| SON | all | 1809 | 0.0157 | 0.0100 | 0.1553 | +831.08 |
| JJA without 2026-07-05..09-04 | all | 612 | 0.0167 | 0.0100 | 0.1601 | +1,701.28 |

The city × season rows are in the same CSV files.

### C6. Post-hoc spread check (after Phase 8d; market side only)
Stored output: [data/clean/phase8_posthoc_spread_stdout.txt], from scripts/phase8_posthoc_spread.py: main.

**(a) L28 scored brackets by target month:**

```
-- (a) L28 scored brackets by target month (spreads in cents, two-sided quotes)
           n  share_two_sided  median_spread_c  mean_spread_c  share_spread_1c  share_spread_0
month                                                                                         
2024-05  383            0.836              5.0          5.200            0.019             0.0
2024-06  365            0.967              6.0          5.691            0.034             0.0
2024-07  413            0.964              6.0          5.839            0.030             0.0
2024-08  470            0.917              5.0          5.401            0.049             0.0
2024-09  410            0.907              6.0          5.766            0.038             0.0
2024-10  276            0.920              7.0          6.346            0.035             0.0
2024-11  455            0.910              4.0          4.382            0.135             0.0
2024-12  524            0.857              3.0          3.385            0.151             0.0
2025-01  522            0.755              4.0          3.784            0.152             0.0
2025-02  468            0.799              4.0          3.853            0.144             0.0
2025-03  514            0.772              4.0          4.123            0.106             0.0
2025-04  504            0.827              4.0          4.002            0.110             0.0
2025-05  507            0.803              4.0          3.966            0.115             0.0
2025-06  520            0.806              4.0          3.998            0.138             0.0
2025-07  522            0.843              4.0          3.645            0.148             0.0
2025-08  537            0.795              4.0          3.443            0.129             0.0
2025-09  493            0.791              4.0          3.556            0.144             0.0
2025-10  519            0.811              3.0          3.344            0.292             0.0
2025-11  513            0.881              2.0          2.527            0.412             0.0
2025-12  555            0.941              1.0          1.989            0.521             0.0
2026-01  557            0.961              1.0          2.282            0.516             0.0
2026-02  504            0.935              1.0          1.546            0.713             0.0
2026-03  558            0.946              1.0          1.581            0.661             0.0
2026-04  534            0.923              1.0          1.487            0.757             0.0
2026-05  557            0.883              1.0          1.640            0.657             0.0
2026-06  540            0.843              1.0          1.708            0.633             0.0
2026-07  558            0.889              1.0          1.548            0.685             0.0
2026-08  558            0.862              1.0          1.318            0.790             0.0
2026-09  540            0.872              1.0          1.236            0.815             0.0
2026-10  558            0.815              1.0          1.132            0.892             0.0
2026-11  198            0.758              1.0          1.107            0.900             0.0
```

**(b) By candle source:**

```
-- (b) by candle source (catalog 'source': hist = /historical endpoint close/volume; live = close_dollars/volume_fp)
                   n  share_two_sided  median_spread_c  mean_spread_c  share_spread_1c  share_spread_0
source period                                                                                         
hist   dev      8402            0.842              4.0          4.354            0.114             0.0
       holdout  5632            0.905              1.0          1.746            0.639             0.0
live   holdout  1098            0.823              1.0          1.157            0.875             0.0
  target-date range per source:
               min         max
source                        
hist    2024-05-01  2026-09-11
live    2026-09-12  2026-11-11
  by month x source (n):
source   hist  live
month              
2026-07   558     0
2026-08   558     0
2026-09   198   342
2026-10     0   558
2026-11     0   198
  median two-sided spread (¢) by month x source, from 2026-06:
source   hist  live
month              
2026-06   1.0   NaN
2026-07   1.0   NaN
2026-08   1.0   NaN
2026-09   1.0   1.0
2026-10   NaN   1.0
2026-11   NaN   1.0
```

**(c) Units:**

```
-- (c) units: bid/ask range and share off the whole-cent grid
                 table source      n  bid_min  bid_max  ask_min  ask_max  bid_offgrid  ask_offgrid
candles_1h (all hours)   hist 565722   0.0000   0.9900   0.0100   1.0000       0.0000       0.0000
candles_1h (all hours)   live  43507   0.0000   0.9900   0.0100   1.0000       0.0000       0.0000
      L28 scored (dev)   hist   8402   0.0000   0.9400   0.0100   0.9900       0.0000       0.0000
  L28 scored (holdout)   hist   5632   0.0000   0.9700   0.0100   0.9800       0.0000       0.0000
  L28 scored (holdout)   live   1098   0.0000   0.8300   0.0100   0.8500       0.0000       0.0000
```

---

## D. Figures inventory
No figure was edited or created for this sheet.

| File | Shows | Axes | Period | Made by | Paper-ready? |
|---|---|---|---|---|---|
| figures/aim1_reliability_L28.png | Aim 1 reliability: P_fixed, P_scaled, climatology, binned by predicted p | x: mean predicted probability (bin); y: observed frequency; diagonal = perfect | dev test months 2024-05..2025-10, 9,876 brackets (in the title) | scripts/aim1_evaluate.py: reliability (`--secondary`) | Mostly. Title and legend are clear. Small bins (< 30) are not marked, and the tail of the curve is noisy. |
| figures/aim1_reliability_L28_holdout.png | the same on the holdout | same | holdout, 6,762 brackets | scripts/phase8_descriptives.py → aim1_evaluate.reliability | Mostly, with the same caveat. Its title says "(holdout)" but not the date range. |
| figures/aim2_reliability_{L36,L28,L16}.png | Aim 2 reliability: model (P_scaled) vs market price, each binned by its own probability | x: mean predicted probability (own bin); y: observed frequency (Kalshi result) | dev 2024-05..2025-10 | scripts/aim2_evaluate.py: plot_reliability (`--calibration`) | Yes. Bins with < 30 brackets are drawn hollow and the legend explains it. |
| figures/aim2_reliability_{L36,L28,L16}_holdout.png | the same on the holdout | same | holdout (6,628 / 6,730 / 6,716 brackets) | scripts/phase8_descriptives.py → aim2_evaluate.plot_reliability | Yes. Title says "(holdout)", without the date range. |
| figures/aim3_event_study.png | A_k vs minutes from release, pooled and by cycle, with the placebo at −60 and 13Z dashed | x: minutes from release (−60, −5, 5…180, uneven ticks); y: A_k = Σ d·Δmid / Σ \|Δp\| | dev 2025-01..10 | scripts/aim3_evaluate.py: figure (`--event-study`) | Partly. The x-axis label is long, and the placebo point (sign flipped) needs a caption. There are no CIs. |
| figures/aim4_cumulative_pnl_L28.png | cumulative profit by date for arms a/b/c and no trade, L28, 1× fee | x: date; y: cumulative profit ($ per contract per trade) | dev primary window 2024-08..2025-10 | scripts/aim4_backtest.py: figure (`--descriptive`) | Yes for development. There is no holdout version. |
| data/clean/phase8_desc_dev/figures/aim1_reliability_L28_dev.png, aim2_reliability_{L36,L28,L16}_dev.png | dry-run copies of the development reliability figures | same | development | scripts/phase8_descriptives.py `--dev` | Not for the paper (git-ignored duplicates; the dry-run titles say "dev"). |

Sources: [figures/; data/clean/phase8_desc_dev/figures/; the scripts named]. Bracket counts in titles are as printed.

---

## Would need computation (NOT STORED anywhere)
1. **Aim 1, development:** Brier, MAE and 80% coverage at L36 and L16 (printed in 4f, not saved or summarized), and
   P_fixed / P_scaled / climatology LL by city.
2. **Aim 1, holdout:** LL, Brier, MAE and 80% coverage levels per model and decision time. Only the primary Δ, the
   item-20 Δ and the lag +60 Δ are stored.
3. **Aim 2, development:** the full price-bin table at L28 (printed in 5e; only the cheap bin is summarized) and the
   reliability tables behind the figures.
4. **Aim 2, holdout:** model and market score levels, price bins, common-bracket Δ_B, encompassing coefficients and
   by-city Δ.
5. **Aim 3:** no stored results file. Every number is in docs/phase6_summary.md and CLAUDE.md logs only, and the
   full descriptive tables (by |Δp| bin, city, agreement) are only partly summarized.
6. **Aim 4, holdout:** a cumulative P&L figure.
7. **A spread-over-time figure:** the post-hoc table exists, the figure does not.
