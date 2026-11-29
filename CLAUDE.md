# CLAUDE.md — kalshi-weather-edge

Roadmap and open decisions: @CLAUDE_PLANNING.md (read at the start of every session)

## How to work with me
- ONE sub-step at a time: explain what it does and why (1–2 lines per design choice), give complete code,
  say exactly where to run it (VS Code PowerShell + folder, or notebook + cell), give the expected output,
  then STOP and wait for me to paste results.
- Python: C:/Users/EMC61/weather-prediction/.venv/Scripts/python.exe only; never bare python/py.
- Don't install packages without asking. Use stdlib urllib for HTTP.
- Print tables with .to_string(). Show before/after folder trees when files are created or moved.
- Ask before anything destructive (deleting/moving files, overwriting outputs, reset --hard, force push,
  changing remotes, editing .gitignore after the first commit).
- After each sub-step, propose 1–3 terse CLAUDE.md log lines and wait for my OK before editing.

## Repo / data rules
- Repo: kalshi-weather-edge (private, GitHub EvanCedar), at C:\Users\EMC61\weather-prediction\kalshi-weather-edge;
  shares ..\.venv with the pilot repo.
- All data lives in data/ (raw/{kalshi,iem_mos,iem_cli,probe}, clean/); data/ is git-ignored from the first commit.
- Never commit data. Never touch the old pilot repo (EvanCedar/weather-market-ml).
- Fetchers live in scripts/ (committed); notebooks at the repo root.
- Polite fetching: User-Agent "kalshi-weather-edge research script", <= 4 requests/s; save every raw response.

## Project
- Course: ECE5424G/CS5824, Evan Cedar with Noah Knauf. Aims 1–4 as in docs/Weather_Market_Proposal_Cedar.pdf.
- Question: do weather forecasts carry information beyond Kalshi daily-high market prices (NY, Chicago, Miami),
  and does any edge survive fees?
- Pilot (old repo, 25 days, Jul–Sep 2026): NWS cold bias drifted over Aug–Sep; 25 test dates resolve only ~0.2 °F;
  archive labels were not settlement values.
- Restart uses multi-year public data: Kalshi API (markets, settlements, candlesticks with yes_bid/yes_ask OHLC),
  IEM MOS archive (NBS, GFS MAV; stored by model run time), IEM CLI archive (official NWS Daily Climate Report highs).
- Phase 1: repo setup + one-day probe of every source. Later phases scale up fetching, then modeling.
- Nothing is copied from the pilot except the proposal PDF and these working rules.

## Key decisions (pre-registered in the first commit, before any data was fetched)
- Stations: NY = Central Park (KNYC), Chicago = Midway (KMDW), Miami = Miami Intl (KMIA).
  Verified per market from rules_primary text.
- Label = official CLI high (IEM CLI archive). Kalshi expiration_value is the cross-check; disagreements are listed,
  and Kalshi wins for anything market-related.
- Look-ahead rule: every forecast is used at its AVAILABLE time, never its run time. available_time = run_time + lag;
  the lag per model is fixed before any modeling, from documented dissemination times and a check against the data
  (Phase 2). Prices are used at candle END time.
- HOLDOUT (untouched): target dates >= 2025-11-01. Development = all earlier dates. Fetching holdout data and counting
  rows is allowed; computing any forecast-vs-label or model-vs-market metric on holdout dates is NOT, until the final
  pre-registered evaluation. Jul 5–Sep 4 2026 was seen in the pilot (different labels/forecasts): the final report
  gives holdout results with and without those dates.
- The primary analysis start date is chosen by a rule fixed in Phase 2 (e.g. first date all 3 cities have
  current-format markets), before looking at outcomes.
- AMENDMENT 2026-11-12 (Phase 2c, clarifies the PRE-REGISTERED start-date rule; made after the Miami wording
  ambiguity surfaced; based on market structure and label agreement only, never outcomes vs forecasts or prices):
  1. Strikes: missing strike_type/floor_strike/cap_strike are filled from the market ticker (-T<x> tail: lower T of
     the event = less/cap, higher = greater/floor; -B<x.5> = between x−0.5..x+0.5). Validated first: on every market
     with stored strikes, ticker-parsed strikes must equal stored strikes (match rate + mismatches printed in 2c).
  2. Station test: passes if rules_primary names the CLI station, OR names the city and the NWS Daily/Climatological
     Climate Report AND Kalshi expiration_value equals that station's CLI high on >= 99% of the affected dates
     (checked in 2d).
  3. Start >= the first date on which every city has an event. Expected Start = 2023-05-11, conditional on item 2
     passing in 2d; otherwise fallback Start = 2025-04-26.
  4. Settlement source changed 2026-08-14 (holdout only) to "according to The Weather Company": Aims 2 and 4 use
     Kalshi result/expiration_value; Aim 1 uses the CLI high. If CLI and expiration_value agree on < 99% of dates
     from 2026-08-14 on, holdout results are reported split at 2026-08-14.
- Start = 2023-05-11 (confirmed 2d: MIA "Miami, FL" dates CLI==expiration_value 712/713 = 99.86% >= 99%).
  No holdout split at 2026-08-14 (agreement 269/270 = 99.63%).
- Labels (2d): Aim 1 label = CLI high; if CLI missing, use Kalshi expiration_value; if both missing, drop the city-day
  and report the count. Aims 2/4 settle on Kalshi result (always present, exactly one yes per event);
  expiration_value is informational (207 finalized events have it empty).
- AMENDMENT 2026-11-12 (Phase 2g; the pre-registered fallback couldn't be applied as written: no archived issue
  times exist and the NBM availability table is ambiguous): lag = max(documented + 30 min, observed NOMADS p95 + 30 min),
  rounded up to 15 min; observed only where documentation is unusable. MAV = 5:45, NBS = 1:45.
  Sensitivity: +60 min (MAV 6:45, NBS 2:45). Older eras unverified; the sensitivity run covers them.
- Note for Aim 3 (to be pre-registered with Aim 3): event times will use the best estimate (cycle + observed median:
  MAV 4:11, NBS 1:08), with response windows starting before the event. The conservative lags above apply to
  decision-time features (Aims 1, 2, 4).

## Phase 3 pre-registration (committed before any Phase 3 table is built)
- Periods: development = target dates 2023-05-11 .. 2025-10-31; holdout = 2025-11-01 .. 2026-11-11 (fixed; later
  refetches do not extend it).
- Decision times (local clock time in each city's time zone, DST-aware; lead = time to the end of the target day):
  L28 = 20:00 day before (PRIMARY, all aims); L16 = 08:00 target day (secondary); L6 = 18:00 target day and
  L2 = 22:00 target day (Aim 2 only).
- Forecast at a decision time: for each model, the latest run with runtime + lag <= decision time (MAV 5:45, NBS 1:45;
  sensitivity +60 min) that has a non-null max for the target date (NBS txn / MAV n_x at ftime = 00Z after the target
  date). Record runtime, age (decision − runtime) and xnd. If none exists, the value is missing (no other fallback, no
  interpolation).
- Market quote at a decision time: the last candle with end_period_ts <= decision time (as-of, never backward). Record
  bid, ask, last trade (last non-null price_close), quote age (decision time − end_period_ts of that candle, i.e. time
  since the quote last changed), cumulative volume. No candle yet = no quote.
  - mid = (bid + ask)/2, always.
  - valid quote (PRIMARY filter) = bid > 0 AND ask < 1 AND ask − bid <= 0.10 AND quote age <= 6 h.
  - Market probabilities are reported raw (mid) and ladder-normalized (mid / sum of mids over the event). Normalized
    values exist only for full ladders: every bracket of the event has a quote and none has bid = 0 or ask = 1;
    otherwise normalized = missing (counted and reported).
  - All probabilities (model and market) are clipped to [0.005, 0.995] before log loss.
- Duplicate events: if a city-day has more than one event, keep the one with the larger total volume.
- Labels: as registered (CLI high, else expiration_value, else drop; Aims 2/4 settle on Kalshi result).
- Bracket semantics (verified in Phase 2) as model intervals: between F (cap F+1) = F..F+1 inclusive → [F−0.5, F+1.5);
  less cap X → T < X−0.5; greater floor X → T > X+0.5.
- Fees (Aim 4): taker fee per one-contract trade = ceil_to_cent(0.07 × P × (1−P)) for all dates; sensitivity at 2× fee.
  No maker trading. The dated fee history is not verified (stated in the paper).
- Aim 1 design (Phase 4):
  - Walk-forward on development dates. Test months 2024-05 .. 2025-10; before each test month, refit on the trailing
    365 days of labeled dates before it (all cities of a date together; preprocessing fit on the training window only).
    Separate fits per decision time (L28, L16).
  - μ: OLS T ~ city + NBS + MAV.
  - P_fixed: Normal(μ, σ_city), σ_city = SD of training-window residuals.
  - P_scaled: Normal(μ, σ), log σ = c0 + c_city + c1·XND + c2·|NBS − MAV|, fit by Gaussian maximum likelihood with μ
    fixed from the OLS.
  - Climatology reference: bracket frequency by city × calendar month in the training window (+ Laplace 1).
  - No RBF network.
  - Metrics: ladder log loss (−log p(winning bracket)), Brier per bracket, reliability diagram, MAE of μ; pooled and
    by city; city-day counts.
  - PRIMARY: P_scaled vs P_fixed, ladder log loss at L28; paired date-block bootstrap (whole dates, B = 2000,
    seed 5424); 95% CI. On development dates this is exploratory; the confirmatory test is the same comparison on
    the holdout (Phase 8).
  - Selection: the Aim 1 model with the lower development log loss at L28 = "the weather model" for Aims 2 and 4.
- Aim 2 design (Phase 5): at L28/L16/L6/L2, compare the market (valid-quote mid, normalized) vs the weather model on
  the same brackets: Brier and ladder log loss, reliability by price bin (0–10, 10–30, 30–70, 70–90, 90–100¢),
  paired date-block bootstrap differences; BH q-values over all Aim 2 tests, accept q < 0.10.
- AMENDMENT 2026-11-16 (Phase 3d; made before any metric, based on market-side coverage only, no outcomes or
  forecasts compared):
  1. Decision times: drop L6 and L2 (by 18:00 local the daily high has usually occurred; quotes collapse to 0/1).
     Add L36 = 12:00 local day before, Aim 2 only. Remaining: L36 (Aim 2), L28 (primary, all aims), L16 (secondary).
  2. Quote validity: two-sided valid = bid > 0, ask < 1, spread <= 0.10, age <= 6 h → price = mid. One-sided cheap
     valid = bid = 0, ask <= 0.05, age <= 6 h → price = ask/2. Otherwise invalid. Reason: bid = 0 on cheap tails is a
     real "≈1–2%" price, and excluding it removes the longshot bin the favorite–longshot hypothesis is about.
  3. Aim 2 primary metric = per-bracket Brier on valid brackets (raw price), model vs market on the same brackets.
     Secondary: ladder log loss and normalized prices on full ladders only.
  4. Aim 4 tradeable = ask < 1 and age <= 6 h (trades pay the ask; bid irrelevant).
- AMENDMENT 2026-11-16 (Phase 3d follow-up; made before any metric, based on market-side coverage only):
  1. Full ladder (Aim 2 secondary metrics: ladder log loss, normalized prices) = every bracket of the event valid
     under the amended rule (two- or one-sided); normalized price = price / sum of prices over the event
     (snapshot columns `all_valid`, `norm_price`). The 3a definition (`full_ladder`, `norm_mid`: all quoted, none
     bid 0 / ask 1) predates the one-sided rule and contradicts it; those columns are kept but NOT USED.
  2. Reporting by year: every Aim 2 development result is also reported by target year (2023 May–Dec, 2024,
     2025 Jan–Oct), with bracket counts. Descriptive only; no extra tests (not in the BH family).

## Phase 4 pre-registration (Aim 1; AMENDMENT 2026-11-16, committed before any fit on real labels)
Made before any forecast-vs-label metric; answers the Phase 3 open questions. Holdout not touched in Phase 4
(no fitting, predicting or metrics on target dates >= 2025-11-01).
- Decision times: Aim 1 fit at L36, L28 and L16 (same specification, separate fits per decision time). PRIMARY
  test = L28 only; L36 and L16 comparisons are secondary (estimates + 95% CIs, no acceptance claim).
- Folds: test months 2024-05 .. 2025-10 (18). Training = labeled development dates in the 365 days before the first
  day of the test month (the first fold, 2024-05, uses all available history, ~355 days). All cities of a date
  together. Preprocessing (standardizing XND and |NBS−MAV|) fit on the training window only.
- μ: OLS T ~ city dummies + NBS + MAV (shared slopes), per decision time per fold.
- P_fixed: σ_city = SD (ddof=1) of that city's training residuals.
- P_scaled: log σ = c0 + c_city + c1·z(XND) + c2·z(|NBS−MAV|), μ fixed from the OLS; minimize the Gaussian negative
  log-likelihood of training residuals (scipy.optimize.minimize, L-BFGS-B, start c0 = log pooled residual SD, rest 0).
- Climatology: per city × calendar month, the integer CLI highs in the training window; support = integers
  (min − 10) .. (max + 10); counts + 1 (Laplace); P(bracket) = sum over the integers inside its interval.
- Model bracket probability = Φ((hi − μ)/σ) − Φ((lo − μ)/σ), lo/hi = stored intervals (±0.5 already applied; tails
  ±∞); no other continuity adjustment; then clip to [0.005, 0.995].
- Labels: city-days with no label are excluded everywhere. City-days with a label but no Kalshi event are used in
  training, not in testing (no ladder to score). Winning bracket for scoring = the bracket whose interval contains
  the Aim 1 label (CLI rule).
- Metrics per model × decision time: ladder log loss (mean over city-days of −log p(winning bracket)), Brier (mean
  over brackets of (p − y)²), MAE of μ, share of labels inside μ ± 1.2816σ (80% interval). Pooled, by city, by year
  (by-city / by-year descriptive).
- PRIMARY: Δ = P_scaled − P_fixed ladder log loss at L28, pooled over development test dates; paired date-block
  bootstrap (whole dates, B = 2000, seed 5424); 95% percentile CI; share of resamples with Δ < 0. Exploratory on
  development; confirmatory on the holdout (Phase 8).
- Selection (from Phase 3): the model with the lower development ladder log loss at L28 = "the weather model" for
  Aims 2 and 4.
- Reliability: per model at L28, bracket probabilities binned [0, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1]; mean
  predicted vs observed frequency with counts; figures/aim1_reliability_L28.png.
- Lag sensitivity: rerun the full L28 metrics table (all models) on features_lag60.parquet.
- Forecast window vs CLI day mismatch (NBS 12Z–06Z, MAV unverified): documented limitation, no fix.

## Phase 5 pre-registration (Aim 2; AMENDMENT 2026-11-16, committed before any model-vs-market or market-vs-outcome metric)
Seen before this amendment: Aim 1 forecast-vs-label results on development (Phase 4) and market-side coverage
(Phase 3). No model-vs-market or market-vs-outcome metric has been computed on any date. Holdout not touched.
1. Window: target dates 2024-05-01..2025-10-31 (the Aim 1 walk-forward test months; model probabilities exist only
   there). By-year reporting becomes 2024 (May–Dec) and 2025 (Jan–Oct); this replaces "2023 May–Dec / 2024 / 2025
   Jan–Oct" in the 3d by-year amendment for Aim 2. Development brackets from 2023-05-11..2024-04-30 are not scored;
   their count is reported.
2. Model = P_scaled from `aim1_predictions.parquet` (primary lags), probabilities as stored (already clipped to
   [0.005, 0.995]). City-days with no model prediction (no label) are excluded and counted.
3. Outcome y = Kalshi `result` (yes = 1). Event-days where the `result` winner differs from the CLI-implied winning
   bracket are kept and listed (expected: MIA 2024-11-27).
4. Unit = one bracket at one decision time (L36, L28, L16). Model and market are scored on the same brackets:
   `valid` == True at that decision time AND a model probability exists.
5. PRIMARY (one test per decision time): per-bracket Brier = mean over brackets of (p − y)². Model p as stored;
   market p = `price` raw (no normalization, no clipping). Δ_B = Brier_model − Brier_market (negative = model more
   accurate).
6. SECONDARY (one test per decision time): ladder log loss on full ladders (`all_valid` == True and a model
   probability for every bracket of the event). Market p = `norm_price`; model p = p / sum of p over the event's
   brackets; then clip both to [0.005, 0.995]. LL = mean over events of −log p(bracket with result = yes).
   Δ_LL = LL_model − LL_market.
7. Inference: paired date-block bootstrap. Resample target dates with replacement (all cities and brackets of a date
   together); B = 2000; seed 5424, reset for each test. Δ* = mean over all brackets (Brier) or events (LL) in the
   resample. Report the point estimate (full sample), 95% percentile CI, share Δ* < 0, and two-sided
   p = min(1, 2·min((1 + #{Δ* <= 0})/(B + 1), (1 + #{Δ* >= 0})/(B + 1))).
8. Multiple testing: ONE Benjamini–Hochberg family of 6 tests: Δ_B at L36/L28/L16 and Δ_LL at L36/L28/L16. Monotone
   BH q-values; "model and market differ in accuracy" iff q < 0.10, with direction from the sign of Δ. Everything
   below is descriptive (CIs allowed, not in the BH family, labeled descriptive).
9. Descriptive, price bins (per decision time, same brackets as item 5): bins by market `price` [0, 0.10),
   [0.10, 0.30), [0.30, 0.70), [0.70, 0.90), [0.90, 1.00]. Per bin: n brackets, n dates, mean price, mean model p,
   observed frequency of y, favorite–longshot gap (observed − mean price) with 95% date-block CI, Brier of each,
   Δ_B with 95% CI.
10. Descriptive, reliability diagrams: each forecaster binned by its OWN probability, Aim 1 bins
    [0, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1]; mean predicted vs observed with counts; bins with < 30 brackets
    flagged; `figures/aim2_reliability_{L36,L28,L16}.png`.
11. Descriptive, lead time ("market overtakes the model near close"): Δ_B at L36 → L28 → L16 on (a) each decision
    time's own brackets (item 5) and (b) common brackets, i.e. brackets valid at all three decision times with a
    model probability at all three. No trend test (three points).
12. Descriptive, by city and by year (2024 May–Dec, 2025 Jan–Oct): Δ_B and Δ_LL with 95% CIs, with bracket/event
    counts.
13. Descriptive, disagreement: per decision time, bin brackets by d = p_model − price: (−∞, −0.10], (−0.10, −0.03],
    (−0.03, 0.03), [0.03, 0.10), [0.10, ∞). Per bin: n, mean model p, mean price, observed frequency, Brier of each.
    Not used to tune Aim 4 (Aim 4's rule is fixed: buy only if model probability > ask + fee).
14. Lag sensitivity: recompute item 5 (Δ_B with CI) at all three decision times from
    `aim1_predictions_lag60.parquet` (same bracket rule); descriptive.
15. Not run: the proposal's PIT uniformity test (6-bracket ladders; reliability diagrams cover calibration). Stated
    in the paper.
16. Holdout: no snapshot or prediction row with target_date >= 2025-11-01 is loaded (asserted in code).
17. Descriptive, overround check (ADDED 2026-11-16 after 5c, which printed only counts and market-only/model-only
    sums; no metric combining y with p or price had been computed). On the brackets of full-ladder events (item 6) at
    each decision time, compute Δ_B twice: (a) market raw `price` vs model p as stored; (b) market `norm_price` vs
    model `p_model_norm`. Report both with 95% date-block CIs (item 7 bootstrap). The difference (a) − (b) shows how
    much of Δ_B comes from ladder sums > 1. Not in the BH family; reported in 5f.
18. Descriptive, encompassing check (ADDED 2026-11-16 after 5d, which showed the market more accurate in all 6
    tests; added because a worse average score does not show that the model has no information beyond the price; no
    encompassing result had been computed). Per decision time, on scored brackets (item 4): logistic regression
    y ~ a + b_m·logit(price) + b_w·logit(p_model), with price and p_model clipped to [0.005, 0.995], fit by maximum
    likelihood (scipy.optimize.minimize; no new packages). Report a, b_m, b_w with 95% date-block bootstrap CIs
    (B = 2000, seed 5424, refit in every resample). b_w > 0 with CI excluding 0 = the forecast carries information
    the price lacks (in-sample, development, exploratory). Also report the same fit on common brackets (item 11b).
    Not in the BH family. Reported in 5f.

## Phase 6 pre-registration (Aim 3; AMENDMENT 2026-11-19, committed before any price-response metric)
Seen before this amendment: Phase 5 Aim 2 results (development), Phase 3 hourly candle coverage. No price change has
been measured relative to any forecast release. Aim 3 is exploratory on development only; no Phase 8 test; no holdout
data fetched or used.
1. Period: releases whose target event (item 3) has target_date in 2025-01-01..2025-10-31. 2024 is excluded (thin
   markets).
2. Releases: all four NBS cycles (01/07/13/19Z). Release time R = runtime + 1:08 (the median observed lag, measured
   on Nov 2026 runs; the 2025 era (NBM v4.x) is unverified, and the placebo window in item 6 shows any pre-release
   drift). MAV releases are not events. Missing NBS runs are skipped.
3. Target events per release: every city event with target date T, where the release's local date <= T <= the
   release's local date + 1, the run has a non-null txn for T (ftime 00Z after T), and the event's markets are open
   at R + 120 min. Each event is labeled by lead: same-day (T = local date of R) or next-day.
4. News: Δtxn = txn(this run, T) − txn(previous NBS run with non-null txn for T), in °F (record the gap in hours).
   Bracket news Δp = p_new − p_old. Both are P_scaled bracket probabilities using the Aim 1 L28 coefficients from the
   fold of T's month, with MAV fixed at the latest MAV run available at R under the conservative 5:45 lag. p_old uses
   the previous NBS run's txn and xnd; p_new uses this run's. The fold is a fixed, already-fitted model, and it is not
   refit. Δp is a direction/size signal, not a calibrated probability.
5. Prices: 1-min candles, as-of forward fill (last candle with end <= t, never backward). mid(t) is defined only if
   bid > 0 and ask < 1 at that candle; otherwise it is missing at t. A bracket-event enters the analysis only if
   mid(R − 5 min) exists with quote age <= 6 h. Record spread, quote age at R − 5, and the number of 1-min candles in
   [R − 60, R − 5] (activity).
6. Response: news brackets are those with |Δp| >= 0.02, with direction d = sign(Δp). Signed response
   r_k = d·(mid(R + k) − mid(R − 5)) for k = +5, +15, +30, +60, +120 and +180 min. Placebo
   r_pre = d·(mid(R − 5) − mid(R − 60)). Absorption A_k = Σ r_k / Σ |Δp| (ratio of means) over a group. +180 includes
   the MAV release at R + 123 min (every cycle) and is descriptive only.
7. Tests (one BH family of 4, q < 0.10; date-block bootstrap over release UTC dates, B = 2000, seed 5424, two-sided p
   as in Phase 5 item 7): (T1) A_15 ≠ 0, (T2) A_60 ≠ 0, (T3) A_120 ≠ 0, all releases pooled; (T4) A_60(overnight:
   01Z, 07Z) − A_60(day: 13Z, 19Z) ≠ 0.
8. Descriptive: A_k and mean r_k by horizon (event-study curve), by cycle, by |Δp| bin [0.02, 0.05), [0.05, 0.10),
   >= 0.10, by lead (same-day/next-day), by city, and by agreement (sign(Δtxn) equal or not to
   sign(MAV_latest − NBS_previous)); the placebo r_pre per group; mean half-spread at R − 5 and the fee
   ceil_to_cent(0.07·mid·(1 − mid)) per group, next to mean |r_60|; the share of bracket-events with any quote change
   in [R, R + 60].
9. Prediction (proposal success test): the label is the direction of mid(R + 60) − mid(R − 5): up (>= +0.01), down
   (<= −0.01), flat (otherwise), for all bracket-events from item 5 (including |Δp| < 0.02).
   - Features: Δp, |Δtxn|, spread, mid at R − 5, hours from R to market close, overnight indicator,
     log(1 + activity), |NBS_new − MAV_latest|.
   - Train on target months 2025-01..2025-06; test on 2025-07..2025-10.
   - Models: (a) persistence (always "flat", accuracy only); (b) base rate (training class frequencies);
     (c) multinomial logistic regression with an L2 penalty. λ ∈ {0, 0.01, 0.1, 1, 10} is chosen by
     leave-one-month-out CV log loss on the training months. Features are standardized on training only. Fit with
     scipy.
   - Test metrics: log loss, accuracy, macro one-vs-rest ROC AUC. Δ log loss (LR − base rate) with a 95% date-block
     CI. Descriptive, not in the BH family.
10. Not run: the proposal's MLP and kernel SVM (cut for time).
11. Missing mids (ADDED 2026-11-19 after 6a; only the pre-registration had been seen, no data fetched): (a) Tests
    T1–T4 and all A_k / r_k tables use, at each horizon k, the bracket-events with a mid at both R − 5 and R + k; a
    bracket-event missing at R + k is dropped from both Σ r_k and Σ |Δp| at that horizon only. (b) Descriptive: the
    event-study curve is also reported on the fixed set of bracket-events with a mid at R − 60, R − 5 and every R + k
    (k = 5..180). The placebo r_pre uses bracket-events with mids at R − 60 and R − 5, with its own n. 6e reports, per
    horizon, the share of news brackets with a missing mid, split by d = +1 / −1 and by cycle.
12. Lead mix in T4 (ADDED 2026-11-19, same basis): the 01Z release yields next-day events only (its same-day max
    window has passed). Descriptive robustness: T4's difference recomputed on next-day events only, with a 95% CI; not
    in the BH family.
13. Amendment (ADDED 2026-11-20 after 6e, which printed counts and market open times only; no r_k, A_k, price change
    or test-month label had been computed):
    (a) 13Z excluded from tests: next-day markets open at 10:00 ET (14:00Z EDT / 15:00Z EST), and the 13Z release
    R = 14:08Z falls 8 min after the open (EDT) or before it (EST). Its baseline is an opening book and its response is
    mixed with opening price discovery. The 13Z run also carries no same-day max (its window has started), so it
    cannot be used for same-day markets either. 13Z is excluded from T1–T5 and from item 9. It is reported
    descriptively (EDT rows only), flagged 'release at market open'.
    (b) Tests: one BH family of 5, q < 0.10, same bootstrap: T1 A_15 ≠ 0, T2 A_60 ≠ 0, T3 A_120 ≠ 0 (pooled 01Z, 07Z,
    19Z); T4 A_60(01Z) − A_60(19Z) ≠ 0 (both next-day; evening vs afternoon); T5 A_60(07Z) − A_60(19Z) ≠ 0 (night vs
    afternoon; confounded with lead because 07Z is same-day only, which is stated with the result). This replaces the
    original T4. The original grouping (01Z + 07Z vs 19Z) is descriptive. Item 12 is superseded by T4. In 6e, lead was
    found to be fixed by cycle (07Z same-day only; 01Z/19Z next-day only), so 'by lead' tables equal 'by cycle' and
    are not repeated.
    (c) Item 9: bracket-events with no mid at R + 60 have no label and are dropped from training and test; report the
    dropped counts by cycle and by train/test.
    (d) Limitations for the paper: in 2025 NBS ran only at 01/07/13/19Z (no 12Z), and no other release (e.g., MAV
    06Z, ~05:11 ET) is added as an event.

## Phase 7 pre-registration (Aim 4 + Phase 8 plan; AMENDMENT 2026-11-20, committed before any backtest profit)
Seen before this amendment: Phase 4–6 development results, including the Phase 5 post-hoc finding that
two-sided cheap brackets win at about the bid. No trade profit and no walk-forward combined-model prediction or
coefficient has been computed on any date; the in-sample, pooled combined fit of Phase 5 item 18 (b_w ≈ +0.35 at
L28 on 2024-05..2025-10) has been seen, and its coefficients are not used in any rule below. Holdout not touched.
Development Aim 4 results are exploratory (dress rehearsal); the confirmatory run is Phase 8.
1. Decision times: L28 = PRIMARY; L16 = descriptive. Each decision time is a separate backtest. No L36.
2. Universe (all arms): brackets in the Aim 2 scored set at that decision time, i.e. valid (two-sided,
   or one-sided cheap) AND a model probability exists. Quotes = that snapshot's bid/ask (hourly as-of,
   age <= 6 h, already required by valid).
3. Trade costs. Prices in integer cents C. fee(C) = ceil(7·C·(100 − C)/10000) cents, computed in integer
   arithmetic. 2× fee sensitivity: fee2(C) = ceil(14·C·(100 − C)/10000) cents, used both in the trading
   rule and in profit.
   - YES: cost = ask; requires ask < 1. Profit = y − ask − fee(ask).
   - NO: cost = 1 − bid; requires bid > 0 (one-sided cheap brackets allow YES only).
     Profit = (1 − y) − (1 − bid) − fee(1 − bid).
   - y = Kalshi result (yes = 1). Positions are held to settlement.
   This supersedes the Phase 3d line "Aim 4 tradeable = ask < 1 and age <= 6 h (trades pay the ask; bid
   irrelevant)", which holds for YES only.
4. Decision rule for a probability p (arms a and b): buy YES if p > ask + fee(ask); otherwise buy NO if
   1 − p > (1 − bid) + fee(1 − bid); otherwise no trade. Strict inequalities. No safety margin. At most
   one contract per bracket per arm per decision time. Several brackets of one event may be traded.
   No other position limits.
5. Arms:
   (a) Model rule (the proposal's weather-only baseline): p = P_scaled p_model as stored.
   (b) Combined arm (the main strategy): p_c = sigmoid(a + b_m·logit(price) + b_w·logit(p_model)),
       price = Aim 2 `price` (mid, or ask/2 for one-sided), price and p_model clipped to [0.005, 0.995].
       Coefficients per decision time, refit before each test month by unpenalized maximum likelihood
       (scipy.optimize.minimize, BFGS, start a = 0, b_m = 1, b_w = 0) on the scored brackets whose
       target dates lie in [max(2024-05-01, m − 365 days), m), where m = first day of the test month.
       A month is traded only if that window spans >= 90 days. First test month = 2024-08.
   (c) Favorite–longshot rule (proposal baseline): buy NO if YES ask <= 0.10 and bid > 0.
   (d) No trade: profit 0. Reference only, no test.
6. Windows: PRIMARY window = target dates 2024-08-01..2025-10-31 for all arms. Descriptive: arms (a) and
   (c) also on 2024-05..2024-07 and on 2024-05..2025-10.
7. PRIMARY metric per arm at L28 on the primary window: M = mean profit per trade = Σ profit / #trades
   (dollars per contract). Inference: paired date-block bootstrap over target dates (all cities and
   brackets of a date together), B = 2000, seed 5424 reset per test; M* recomputed as a ratio in each
   resample. A resample with 0 trades has M* = 0. 95% percentile CI. Two-sided
   p = min(1, 2·min((1 + #{M* <= 0})/(B + 1), (1 + #{M* >= 0})/(B + 1))). If an arm makes 0 trades in
   the full sample, M = NA and p = 1.
8. Multiple testing: ONE BH family of 3 tests, arms (a), (b), (c) at L28, 1× fee. An arm "has an edge"
   iff q < 0.10 AND M > 0. On development this is exploratory.
9. Descriptive (not in any family), per arm × decision time × fee level:
   - n trades, n dates traded, YES/NO split, mean cost, win rate, total profit, M with 95% CI;
   - max drawdown of cumulative daily profit (daily P&L summed over cities, ordered by date);
   - by city, by year (2024 Aug–Dec, 2025 Jan–Oct), by cost bin [0, 0.10), [0.10, 0.30),
     [0.30, 0.70), [0.70, 0.90), [0.90, 1];
   - cost breakdown on the SAME trades (selected by the real rule): profit at the mid with no fee
     (YES cost = price; NO cost = 1 − price), at the quote with no fee, and at the quote with the fee;
   - combined coefficients (a, b_m, b_w) by test month;
   - figure figures/aim4_cumulative_pnl_L28.png (cumulative profit by date, one line per arm, 1× fee).
10. Descriptive dress rehearsal of the Phase 8 headline test, on development: Δ = Brier(p_c) −
    Brier(price) at L28 on scored brackets in the primary window, with walk-forward p_c (item 5b),
    95% date-block CI and p as in item 7. Also at L16.
11. Strategies tried: report every configuration in one table: 3 arms × {L28, L16} × {1×, 2× fee}
    = 12 configurations (plus the breakdown rows, labeled). Nothing is selected on results. Lag +60
    is not run for Aim 4 (no effect in Phases 4–5).
12. Phase 8 procedure (fixed now, before any holdout work):
    - Holdout model probabilities: aim1_walkforward.py in a holdout mode, monthly test months
      2025-11..2026-11, each refit on the trailing 365 days of labeled dates before the month (same
      specification, same code). Then rebuild the Aim 2 table on the holdout under the same rules.
    - Combined coefficients on the holdout: the SAME walk-forward as item 5b, continued: before each
      holdout test month m, refit on scored brackets with target dates in [m − 365 days, m), which
      includes earlier holdout months. No coefficients are frozen.
    - Aim 4 on the holdout: same arms, rules, fees and metrics; primary window = all holdout target
      dates (2025-11-01..2026-11-11); reported with and without Jul 5–Sep 4 2026.
13. Phase 8 confirmatory list. Each family is corrected separately; no correction across families.
    (i) Aim 1 primary: P_scaled vs P_fixed ladder log loss at L28 (1 test).
    (ii) Aim 2 BH family: Δ_B and Δ_LL at L36/L28/L16 (6 tests, as in Phase 5).
    (iii) Headline: combined model vs market, Δ = Brier(p_c) − Brier(price) at L28 on holdout scored
         brackets, walk-forward p_c (item 12), paired date-block bootstrap as in item 7 (1 test).
         "The forecast adds information beyond the price" iff Δ < 0 and p < 0.10. L36/L16 descriptive.
    (iv) Aim 4 BH family: arms (a), (b), (c) at L28, 1× fee (3 tests, item 8).
    Aim 3 has no holdout test. Each test is run once.

## AMENDMENT 2026-11-20 (Phase 7d; Phase 8 additions, committed before any holdout metric)
Seen before this amendment: all Phase 7 development results printed in 7c, including by-city point
estimates at L28, 1× fee (model arm: CHI −0.035, MIA +0.018, NY −0.033; combined arm: CHI +0.001,
MIA +0.025, NY −0.009; no by-city CIs had been computed), and Phase 5 item 12 (MIA model ≈ market).
Miami was chosen because it looked best on development; the holdout test is how that is checked. No
holdout metric has been computed. No season breakdown of any result has been computed.
14. Phase 8 Miami family (hypothesis generated on development): arms (a) model and (b) combined, L28,
    1× fee, city = MIA only, on the holdout primary window (item 12). Same metric and inference as item 7,
    with date blocks over MIA target dates. ONE BH family of 2, q < 0.10; an arm "has an edge in Miami"
    iff q < 0.10 AND M > 0. Separate from the item-8 family; no correction across families. A smaller
    effect than on development is expected, because Miami was selected as the best of three cities.
15. Phase 8 season breakdown (descriptive and exploratory only; no tests, no BH, no claims). Seasons by
    target date: DJF, MAM, JJA, SON. On the holdout, report by season and by city × season:
    (a) arms (a), (b), (c) at L28, 1× fee: n trades, n dates, M with 95% date-block CI (item 7 bootstrap);
    (b) the headline Δ (item 13 iii) with 95% CI;
    (c) market activity on scored brackets: mean and median spread on two-sided quotes, share
        one-sided, median cumulative volume.
    Holdout SON covers Nov 2025 and Sep 1–Nov 11 2026. JJA contains the pilot-overlap dates
    (Jul 5–Sep 4 2026), so JJA is also reported without them. Any positive season or city × season
    cell is hypothesis-generating (future work), not evidence of an edge.
16. Item 13 is extended: (v) the Miami family (item 14, 2 tests). The Phase 8 confirmatory list is now
    5 families, 13 tests: Aim 1 (1), Aim 2 (6), headline (1), Aim 4 (3), Miami (2). Each test is run once.

AMENDMENT 2026-11-29 (Phase 8a; execution rules, committed before any holdout metric)
Seen before this amendment: all development results through Phase 7 (including --by-group by-city and season
tables). Holdout data has only been fetched and counted. No holdout metric has been computed.
17. Data: a counts-only completeness check on holdout data. Only MISSING items may be fetched (allowed by the holdout
    rules). Values already stored (CLI labels, Kalshi results, candles, MOS) are never re-fetched, refreshed or
    overwritten. Missing data is handled by the existing rules, with every drop counted: Aim 1 label = CLI high, else
    Kalshi expiration_value, else drop the city-day; forecasts = latest available run, else missing (city-day dropped
    from Aim 1); Aims 2/4 settle on Kalshi result. No other fallback.
18. Holdout modes: aim1_walkforward.py, aim2_build.py and aim4_backtest.py get holdout flags that write separate
    *_holdout files, using the same functions as development mode.
    - Holdout modes write files and print only row counts, date ranges and convergence flags. They print or save no
      metric, profit, M, Δ, p-value or CI. All test results come from phase8_run.py; all descriptives from
      phase8_descriptives.py.
    - Each input is an explicit path. A missing input raises an error; there is no silent fallback from a *_holdout
      file to a development file. Development inputs that the registered windows require (e.g. the dev aim2_table for
      combined windows spanning 2025-11-01) are listed explicitly.
    - Development mode keeps the existing assertions that no row with target_date >= 2025-11-01 is loaded.
    - Before the holdout run, the same code paths applied to development months must reproduce the stored
      development outputs exactly: identical row sets, and max absolute difference <= 1e-9 on probabilities, prices,
      coefficients and profits (aim1_predictions, aim2_table, aim4_trades, aim4_combined_params). Reproduction
      outputs go to a temporary directory, never to _holdout files.
19. One script, scripts/phase8_run.py, computes all 13 tests (item 16).
    - --dev: computes the 13 tests on development windows, writes data/clean/phase8_results_dev.csv, and must
      reproduce the published development estimates, CIs, p and q (same bootstrap: B = 2000, seed 5424 reset per
      test).
    - --holdout: runs once.
    - It refuses to start if data/clean/phase8_results.csv or data/clean/phase8_started.txt exists.
    - At start it writes phase8_started.txt (commit hash, start time).
    - It computes all 13 tests in memory and prints nothing about results until all 13 are done; then it writes
      phase8_results.csv and prints the report.
    - If a run crashes, the started marker remains. A rerun requires the explicit flag --resume-after-crash, is
      allowed only if no result had been printed, and is logged in CLAUDE.md with the cause.
    - BH is applied within each family only.
    - Report header: commit hash, and path, size, modification time and SHA-256 of every input file.
    - Aim 1 primary on the holdout: Δ = P_scaled − P_fixed ladder log loss at L28, paired date-block bootstrap,
      two-sided p as in Phase 5 item 7. Supported iff Δ < 0 and p < 0.10 (the threshold used by the other families);
      the 95% CI is also reported.
    - Headline (item 13 iii): supported iff Δ < 0 and p < 0.10, as registered.
    - Miami (item 14): the bootstrap resamples MIA target dates only, seed 5424 reset per test. Item 14 governs if it
      differs from the 7d --by-group procedure.
20. Jul 5–Sep 4 2026 (seen in the pilot, with different data sources, labels and forecasts): these dates are INCLUDED
    in every primary result. The earlier "with and without" reporting is reduced to one descriptive appendix table:
    point estimates and 95% CIs of the 13 tests recomputed without those target dates (no p-values, no tests).
    Item 15's "JJA also without them" is kept as part of that table. "Without" is a scoring filter only: target dates
    2026-07-05..2026-09-04 inclusive are removed from the scored set. Aim 1 fits and combined-model coefficients are
    NOT refit; they still use those dates in training.
21. Windows on the holdout:
    - Aim 1: test months 2025-11..2026-11 (target dates <= 2026-11-11), each refit on the trailing 365 days of
      labeled dates before the month, which includes earlier holdout months.
    - Aim 2, headline, Aim 4 and Miami: all holdout target dates 2025-11-01..2026-11-11, with the registered decision
      times.
    - The combined walk-forward continues as in item 12.
22. Order of the holdout run (8d):
    1. Aim 1 holdout predictions
    2. Aim 2 holdout table
    3. Aim 4 holdout build (combined walk-forward + trades)
    4. phase8_run.py --holdout (13 tests)
    5. phase8_descriptives.py --holdout: Aim 4's 12 configurations + cost breakdown; headline Δ at L36/L16; by city;
       item-15 season tables; the item-20 table; holdout reliability figures for Aim 1/Aim 2 (figures/_holdout.png);
       lag +60 rerun (item 23)
    Descriptives never feed back into any test. All descriptive code is written and dry-run on development before the
    holdout run.
23. Lag +60 on the holdout (Phase 2a sensitivity), descriptive only: Aim 1 L28 Δ and Aim 2 Δ_B at L36/L28/L16 with
    95% CIs, from the lag-60 feature path (same code). Not run for Aim 4 (Phase 7 item 11).
24. (ADDED 2026-11-29 after 8b, which printed counts only; no holdout metric computed.) Events whose Kalshi
    results do not contain exactly one yes are not scored in Aims 2/4, the headline or the Miami family.
    Holdout: KXHIGHMIA-26APR11 (B78.5 and B80.5 settled 'scalar', the other four no; no expiration_value;
    no CLI high). Development: none (checked in 8b follow-up).
    - This follows from the registered rules: the city-day has no label, so no Aim 1 prediction (Phase 4),
      and brackets without a model probability are not scored (Phase 5 item 2, Phase 7 item 2). It is
      stated here because the build code asserted exactly one yes on every event.
    - The event is listed, and its brackets are counted per decision time as dropped. No scalar payout is
      used anywhere. Its brackets have y = missing (never 0) and are excluded from combined-model training.
    - Code: the exactly-one-yes assertion applies to every event with at least one scored bracket; any
      other no-yes event raises an error unless it has no model probability for any bracket.

## PRE-REGISTERED (Phase 2a, committed before any bulk fetch)
- Start-date rule: Start = the first target date D such that, for every city, from D through 2025-10-31:
  (a) an event exists on >= 95% of dates; (b) every event's rules_primary names the CLI station
  (Central Park / Chicago Midway / Miami International); (c) every event has the current bracket structure:
  two open-ended tails (strike_type less + greater) plus "between" brackets each 2 °F wide
  (cap_strike − floor_strike = 1, e.g. B89.5 = 89–90 °F). Legacy series count if they pass the same test.
  The rule uses only market structure, never outcomes or prices. The holdout start (2025-11-01) does not move.
- Forecast lag method: lag_model = 95th percentile of (product issue time − run time) from archived
  text-product timestamps, rounded up to the next 15 min; if timestamps are unavailable, use the documented
  dissemination time + 30 min. Lags are fixed in 2g, before any forecast-vs-price analysis.
  Sensitivity: rerun headline results with lag + 60 min.
- Forecast use: at any decision time, use the latest AVAILABLE run (run_time + lag <= decision time) of each
  model; record forecast age (decision time − available time). Never interpolate between runs.
- Labels: CLI high is the label; Kalshi expiration_value is the cross-check; disagreements are listed;
  Kalshi wins for settlement of market outcomes.
- Holdout handling in Phase 2: fetching and row counts are allowed on target dates >= 2025-11-01, and so is
  label-vs-label QA (Kalshi vs CLI); no forecast-vs-label or model-vs-market metric.

## Key results
- probe (NYC 2026-08-10): CLI high 85 == Kalshi expiration_value "85.00" (match). rules_primary = Central Park, NWS CLI.
- MOS run schedule (KNYC, Aug 2026): NBS and GFS MAV both every 6 h (00/06/12/18Z). Daytime max stamped at ftime 00Z
  next day (NBS `txn` + `xnd`, GFS `n_x`); 12Z rows are the overnight min. NBS archive: 2018-11-07..2020-02-25 runs
  0/7/12/19Z; 2020-02-26..2026-05-05 only 1/7/13/19Z; after 2026-05-05 0/6/12/18Z (IEM /mos page).
- Kalshi: markets settled before historical cutoff (2026-09-13 at probe time) are only in /historical/markets*; historical
  candles use `close`/`volume`, live use `close_dollars`/`volume_fp`. Current series KXHIGHNY/KXHIGHCHI/KXHIGHMIA;
  legacy HIGHNY/HIGHCHI/HIGHMIA return 0 events from /events (unresolved).
- CLI vs expiration_value since 2023: 6 disagreements (2 change the winning bracket: MIA 2024-11-27, MIA 2026-08-29);
  8 settled events lack a CLI value; 207 finalized events have empty expiration_value but CLI is inside the winning
  bracket on 205/205 checked.
- MOS 2023-05-04..2026-11-12: NBS 356,753 rows / GFS 324,513; ~4 runs/day; missing runs NBS 29 (incl. 2026-11-03 18Z..
  11-04 12Z), GFS 15. NBS cycle switch 1/7/13/19Z→0/6/12/18Z confirmed (overlap 2026-04-30..05-05). Daytime max at 00Z
  is present for all leads >24 h; for leads <=24 h only in runs issued before the max window (GFS 00/06Z).
  xnd fill == txn fill at 00Z (0 rows where only one is null).
  Implication: at decision times on the target day only the 00/06Z GFS (and early NBS) runs carry a same-day max;
  at the day-before cutoff (~24–28 h lead) all runs do.
- 2g: IEM AFOS 'entered' = WMO header time = cycle time (no issue time); archive keeps ~1 day. NOMADS posting lag:
  MAV median 4:11, p95 4:14, max 4:21 (40 runs, Nov 2026); NBS median 1:08, p95/max 1:15 (16 runs). NBM v5.0
  availability table ambiguous; no MAV issuance time documented (NCEP job end ~cycle+5:10).
- Candles: emitted only in hours with activity (pilot: 34/50 markets have internal gaps, median 32.5 rows of ~38 h)
  → as-of forward-fill the last quote in Phase 3. Empty book = bid 0.00 (34% of hours) / ask 1.00 (3.5%); bid/ask never
  null; price_close null in 31% of hours. Historical markets cannot be batched; live batches capped by the union-window
  candle count.
- Candles (2f full): 609,229 hourly rows, 23,038 markets (all closed markets with target_date >= 2023-05-11; 36 open
  skipped), 0 failures. Rows/market median 28.5 (p5 5, max 42); median by year ~16–21 (2023–24) vs ~33–39 (2025–26);
  1,498 markets <= 5 rows. bid=0.00 in 31% of hours, ask=1.00 in 4%, price_close null 37%. 6,768 holdout markets.
- 3b features (rebuilt after the 2026-11-16 amendment): 11,529 rows (3 cities × 1,281 days × L36/L28/L16; dev 905 /
  holdout 376 days), NBS/MAV never missing. NY/MIA in daylight time: L28/L16 are only 15 min after MAV availability
  (18Z/06Z + 5:45) → +60 sensitivity switches MAV run on 46% of L28/L16 rows (L36 10%; NBS <= 0.3%); kept as
  pre-registered (no amendment). Labels: cli 3,833, expiration_value 8, dropped 2 (MIA 2024-11-05, 2026-04-11).
- 3d snapshots (amended rules): 69,096 rows (23,032 markets × L36/L28/L16); dropped HIGHCHI-24FEB28. Valid share
  (two- or one-sided) L28 0.57→1.00 (2023→2026), L36 0.66→0.99, L16 0.21→1.00; one-sided adds 5–27 points. Events
  with no valid bracket: L36 3.8%, L28 2.2%, L16 26% (almost all 2023–24). Full ladders (3a definition) L28 10–49% by
  year; every-bracket-valid (amended) L28 6% (2023) → 100% (2026). Sum of mids on full ladders median 1.04–1.08.
  Implication: pooled development Aim 2 results are weighted toward 2025, because 2023–24 coverage is low (L16
  especially: valid 0.21/0.29, 26% of events with no valid bracket); the holdout has ~100% coverage → also report by year.
- 3c: NBS txn max = 18-h window 12Z (target day) → 06Z (next day), printed at 00Z; min 00Z–18Z at 12Z; xnd = SD of
  max/min (NBM v5.0 text card, vlab.noaa.gov/web/mdl/nbm-textcard-v5.0; v4.x assumed same, not verified). Local:
  Eastern 07–01 EST / 08–02 EDT, Central 06–00 CST / 07–01 CDT, so it extends past the CLI day's midnight. MAV N/X
  "daytime maximum" hours are not stated on the MAV card (7 am–7 pm LST is unverified).
- 4 Aim 1 (walk-forward, dev test months 2024-05..2025-10, 1,646 city-days per decision time; P_scaled = weather
  model): σ scaled by forecast uncertainty (XND) beats fixed σ; NBS–MAV disagreement adds ~nothing (c2 ≈ 0).
  Ladder log loss L28 P_fixed 1.379 / P_scaled 1.331 / climatology 2.526. PRIMARY Δ = −0.048
  [−0.060, −0.036], share Δ<0 = 1.00 (549 date blocks); post-hoc week blocks [−0.059, −0.037] (not pre-registered).
  Secondary Δ: L36 −0.044 [−0.055, −0.034], L16 −0.048 [−0.061, −0.035]. Δ < 0 in every city and year (2024 −0.030,
  2025 −0.062). L28 MAE 1.60 °F (MIA 1.10, NY 1.81, CHI 1.90); 80% coverage 0.84 (both; slightly wide).
  μ: NBS weight ~0.80, MAV ~0.18, intercepts +1–2 °F, falling over time. σ: c1 (XND) ≈ +0.21 per SD, > 0 in
  18/18 folds; c_MIA ≈ −0.39; c2 (|NBS−MAV|) ≈ 0 at L36/L28, +0.06 at L16. Lag+60: changes MAV on 28% of
  L28 city-days, LL moves < 0.001, selection unchanged.
  Implication: model probabilities exist only for the walk-forward test months, so Aim 2 on development covers
  2024-05..2025-10 (not 2023).
- 5c: the price bins at ≥ 0.70 are nearly empty (≤ 69 brackets), because a 6-bracket ladder rarely has a ≥ 70¢ YES
  the day before. The favorite–longshot question is answered through cheap YES brackets, which are equivalent to
  expensive NO contracts because Brier is symmetric under p→1−p, y→1−y.
- 5 Aim 2 (dev 2024-05..2025-10; model = P_scaled; exploratory): the market is more accurate at every decision time
  (no crossover); "overtakes near close" is not supported as worded. Δ_B (model − market) L36 +0.0066
  [+0.0044, +0.0088], L28 +0.0076 [+0.0052, +0.0099], L16 +0.0185 [+0.0152, +0.0218]; Δ_LL +0.094 / +0.115 / +0.277;
  all 6 BH q = 0.001. Common brackets: +0.0096 / +0.0106 / +0.0186 (flat L36→L28, larger at L16). MIA model ≈ market
  (Δ_B CIs include 0); CHI/NY market better. Cheap bin [0, 0.10): win rate ~60% of price-implied (45% at L16); model
  even higher there (0.06–0.07); model calibrated in own bins but flatter than the market. Overround explains
  ≤ 0.0003 of Δ_B. Encompassing: b_w +0.36 / +0.35 / +0.18 (CIs exclude 0) → forecast adds information beyond the
  price (in-sample). Post-hoc (after 5e): two-sided cheap brackets win at the bid (obs − bid ≈ 0) → longshot
  overpricing ≈ half-spread; no NO edge at the bid. Lag+60 unchanged.
- 6 Aim 3 (dev releases 2025-01..10, 1-min candles; exploratory, no Phase 8 test): prices drift toward the forecast
  change around releases (T2 A_60 +0.024 [+0.010, +0.038], T3 A_120 +0.038 [+0.014, +0.063]; T1 A_15 n.s.), but an
  equal drift precedes the release (placebo +0.033 [+0.015, +0.051]), so no release-specific response is detected;
  the NBS text release is not news to the market. 07Z: prices do not move (27% requote within an hour; T5 −0.041
  reflects inactivity, confounded with lead); T4 01Z vs 19Z n.s. Mean |r60| 0.8–2.5¢ < half-spread + fee 3.7–5.9¢.
  13Z excluded (release 8 min after market open). Prediction (item 9): LR does not beat the base rate (Δ log loss
  +0.055 [+0.016, +0.096]); AUC 0.62 from timing and activity, not news; dataset shift (flat 59% → 49%) as 2025
  activity grew. The proposal's Aim 3 hypothesis is not supported as stated. Post-hoc (after 6g): drift already in
  [R−120, R−60] (+0.023 [+0.004, +0.043]; ends at cycle + 0:08) → continuous tracking, not mis-timing; none in
  [R−180, R−120].
- 7 Aim 4 (dev backtest 2024-08..2025-10; exploratory dress rehearsal, not a fresh test): no arm has an edge. L28 1×:
  model M −0.0197 [−0.0322, −0.0063] and longshot −0.0093 [−0.0167, −0.0023] are significantly NEGATIVE (q 0.008;
  "no edge" under item 8); combined +0.0083 [−0.0103, +0.0260] (q 0.39). Model arm +1.5¢/trade at the mid, lost to
  half-spread 1.9¢ + fee 1.6¢; longshot ≈ 0 at the bid, fee makes it negative. Walk-forward combining improves Brier
  over the price by only ~0.0002 out of sample (Δ −0.00017 [−0.00102, +0.00071]) vs b_w ≈ 0.35 in sample; b_w drifts
  0.77 (3-month window) → ~0.3 (365 days). By city (descriptive): MIA model +0.018, combined +0.025 at L28 (CIs
  include 0; negative at L16) → Phase 8 Miami family (item 14). Seasons: no CI excludes 0 at the all-city level.
- 8 Phase 8 (holdout, confirmatory, run once 2026-11-29; commit 9b9cb2b; results sha256 566836de…): Aim 1 supported
  (Δ −0.0395 [−0.0579, −0.0220]; dev −0.048) → replicates. Aim 2: model and market differ, market more accurate in 6/6
  (q 0.001), gap larger than on development (Brier +0.012/+0.013/+0.021 vs +0.007/+0.008/+0.019). Headline not supported
  (Δ −0.00023 [−0.00075, +0.00033], p 0.43): combining does not improve accuracy. Aim 4: model significantly negative
  (−0.0219, q 0.003); longshot no edge; combined "has an edge" (M +0.0166 [+0.0006, +0.0325], q 0.065) but marginal:
  CI includes 0 without the pilot dates (+0.0165 [−0.0010, +0.0334]), touches 0 at 2× fee, negative at L16 (−0.0084).
  Miami: combined has an edge (+0.0335 [+0.0063, +0.0599], q 0.046; not independent of the all-city result), model no
  edge. Post-hoc (after 8d): L28 two-sided spread median fell gradually 4¢ → 1¢ (2025-10..12), not a source/units
  artifact → holdout costs far below development (combined half-spread cost ~0.7¢ vs 1.8¢).
- Phase 3 to-do (from Phase 2): as-of forward-fill quotes; pre-register a liquidity/quote-validity filter
  (bid 0 / ask 1 = no quote) before any model-vs-market metric.

## Log
- 2026-11-12 1a: env OK — git 2.56, gh 2.103 (authed EvanCedar), py 3.12.10, pandas 2.3.3, numpy 2.5.4, scipy 1.18.1, mpl 3.11.2; no sklearn; C: 527 GB free, no D:.
- 2026-11-12 1a: pyarrow 26.0.1 installed in shared .venv (pandas unchanged at 2.3.3).
- 2026-11-12 1b: skeleton created, git init (main).
- 2026-11-12 1c: private repo EvanCedar/kalshi-weather-edge; first commit 09dcbda pre-registers holdout (>=2025-11-01) + look-ahead rule before any fetch; data/ ignore verified.
- 2026-11-12 1d: scripts/probe_sources.py — all 5 sources OK; 18 raw files in data/raw/probe. Event KXHIGHNY-26AUG10: 6 brackets, winner T89; 38 hourly candles, 114/120 1-min candles (10-12 ET).
- 2026-11-12 1d: KX series settlement_sources say "The Weather Company" but rules_primary says NWS CLI; rules win. KX /events page 1 reaches back only to 2026-04-28 → full paging needed.
- 2026-11-12 2a: pre-registered start-date rule, lag method (p95 issue−run, ceil 15 min; +60 min sensitivity), forecast-use rule; proposal PDF added to docs/ (commit "Phase 2a").
- 2026-11-12 2b: catalog 27,531 markets (KXHIGHNY/CHI/MIA, hist+live, 51 req); legacy HIGH* events returned via series_ticker=KX*, renamed to KX* prefix 2024-10-24; NHIGH/CHIHIGH don't exist.
- 2026-11-12 2c: Start rule amended (bc52c46); ticker-parsed strikes == stored on 24,681/24,681; Start = 2023-05-11 (905 dev days/city).
- 2026-11-12 2d: cli_highs.parquet 4,231 rows (KNYC/KMDW/KMIA 2023–2026, 12 req); 6 null highs.
- 2026-11-12 2e: fetch_iem_mos.py, 258 req, 0 failed; numeric conversion lost 0 values (text cols: t06, t12, cld, obv, typ).
- 2026-11-12 2g: measure_mos_lag.py; >=200-run archive sample impossible (no archived issue times); lags MAV 5:45, NBS 1:45 by amendment.
- 2026-11-12 2f pilot: 50 markets (40 hist across city×year, 10 live, 23 holdout), 0 failures, ~4 req/s, resume verified (rerun = 0 network requests). Live batches by date: 16 requests.
- 2026-11-13 2f: full candle fetch 21,916 network req in 97 min (3.75 req/s), 0 failed; candles_1h.parquet 8.1 MB, raw cache 204 MB.
- 2026-11-13 2h: Phase 2 complete — catalog, CLI labels, MOS (NBS/GFS), lags, hourly candles. No forecast-vs-label or model-vs-market metric computed.
- 2026-11-16 3a: Phase 3 pre-registration committed (decision times L28/L16/L6/L2, forecast/quote rules, valid-quote filter, fees, Aim 1–2 designs; no RBF; normalization only on full ladders).
- 2026-11-16 3b: build_features.py → features.parquet + features_lag60.parquet; duplicate rule keeps HIGHCHI-2-24FEB28.
- 2026-11-16 3c: NBS txn window documented from the NBM v5.0 text card (no data comparison).
- 2026-11-16 3d: build_market_snapshots.py; amendment (drop L6/L2, add L36; one-sided cheap quotes valid; Aim 2 primary = per-bracket Brier; Aim 4 tradeable) made on market-side coverage only; features + snapshots rebuilt.
- 2026-11-16 3d: amendment — full ladder = every bracket valid (all_valid/norm_price; 3a full_ladder/norm_mid not used); Aim 2 dev results also reported by year.
- 2026-11-16 4a: Phase 4 (Aim 1) amendment committed before any fit on real labels (L36 fit, climatology, scoring, folds, bootstrap, lag60 rerun).
- 2026-11-16 4b: aim1_models.py + test_aim1_models.py; 8/8 checks on simulated data (recovery within 0.05 at n=50k); all 2,712 dev L28 ladders contiguous (no gaps).
- 2026-11-16 4c: aim1_walkforward.py --folds; 18 folds, train 1,068 (fold 1, 356 days) / 1,094–1,095 city-days, test 1,646 city-days per decision time; no leakage, no holdout rows.
- 2026-11-16 4d: aim1_walkforward.py --fit → aim1_predictions.parquet (29,628 rows) + aim1_params.parquet (54 fits, all converged); exactly 1 winner per city-day. L28: b_nbs ~0.80, b_mav ~0.18, intercepts +1–2 °F drifting down; c1_xnd ~+0.21 every fold, c2 ~0.
- 2026-11-16 4e: aim1_evaluate.py --primary; L28 dev log loss P_fixed 1.379, P_scaled 1.331, clim 2.526; PRIMARY Δ = −0.048 [−0.060, −0.036], share Δ<0 = 1.00 (549 dates); MAE 1.60 °F, 80% coverage 0.84 for both.
- 2026-11-16 4f: --secondary; Δ P_scaled−P_fixed L36 −0.044 [−0.055, −0.034], L16 −0.048 [−0.061, −0.035]; post-hoc week-block CI at L28 [−0.059, −0.037] (79 weeks); σ driven by XND (c1 > 0 in 18/18 folds) and MIA, |NBS−MAV| ≈ 0 at L28; negative Δ in every city and year; weather model = P_scaled; figures/aim1_reliability_L28.png.
- 2026-11-16 4g: lag+60 rerun (aim1_*_lag60.parquet): MAV value changes on 461/1,646 L28 city-days, NBS 0; L28 LL P_fixed 1.379, P_scaled 1.330; Δ −0.049 [−0.061, −0.038]; selection unchanged (P_scaled).
- 2026-11-16 4h: Phase 4 complete — Aim 1 primary favors P_scaled (exploratory, dev); figures/aim1_reliability_L28.png; docs/phase4_summary.md.
- 2026-11-16 5a: Phase 5 (Aim 2) pre-registration committed (5971062) before any model-vs-market or market-vs-outcome metric.
- 2026-11-16 5b: aim2_core.py + test_aim2_core.py (884f0a9); 13/13 checks on hand/simulated data; bin inputs rounded to 9 decimals (float-edge fix); null rejection 0.13 at p<0.10 (200 sims, B=500).
- 2026-11-16 5b-extra: --null-check (f318be0), 1,000 null sims × 500 dates, B=500: rejection 0.107 [0.089, 0.128] at p<0.10, 0.053 [0.041, 0.069] at p<0.05; p-values ~uniform → no change to the method.
- 2026-11-16 5c: aim2_build.py (2242bc2) → aim2_table[_lag60].parquet, 29,646 rows; scored brackets L36 8,044 / L28 8,402 / L16 5,278; full ladders 845 / 920 / 412; common 4,214; result≠CLI winner: MIA 2024-11-27 (kept); price bins ≥ 0.70 nearly empty (≤ 69 brackets).
- 2026-11-16 5d: aim2_evaluate.py --tests → aim2_tests.csv; market more accurate in all 6 tests (BH q = 0.001 each): Δ_B L36 +0.0066 [+0.0044, +0.0088], L28 +0.0076 [+0.0052, +0.0099], L16 +0.0185 [+0.0152, +0.0218]; Δ_LL +0.094 / +0.115 / +0.277. Market leads at every decision time (no crossover); whether the gap widens toward close awaits common brackets (item 11b).
- 2026-11-16 5e: --calibration (items 9–10); cheap bin [0,0.10): price 3.9/3.6/2.9¢ vs win 2.3/2.1/1.3% (FL gap −0.016/−0.015/−0.016, CI excl. 0 at L36/L28/L16; win rate about 60% of the price-implied rate at L36/L28, 45% at L16); model calibrated in own bins but less sharp (cheap bin mean p ~0.06–0.07, 30–70¢ bin ~0.32 vs price ~0.42); Δ_B > 0 in every populated bin; bins ≥ 0.70 n < 50; figures/aim2_reliability_{L36,L28,L16}.png.
- 2026-11-16 5f: --descriptive (items 11–14, 17, 18 + post-hoc cheap-bin split); common brackets Δ_B +0.0096 / +0.0106 / +0.0186 (flat L36→L28, larger at L16); MIA model ≈ market (Δ_B CIs include 0); overround explains ≤ 0.0003 of Δ_B; encompassing b_w +0.36 / +0.35 / +0.18 (CIs exclude 0); post-hoc: two-sided cheap brackets win at the bid (obs − bid ≈ 0), so longshot overpricing ≈ half-spread; lag+60 unchanged.
- 2026-11-16 5g: Phase 5 complete — market more accurate at every decision time (no crossover); forecast adds information (b_w > 0); docs/phase5_summary.md.
- 2026-11-19 6a: Phase 6 (Aim 3) pre-registration committed (ce549a7) before any price-response metric; amendment 98c9fe6 (missing mids per horizon; T4 next-day robustness).
- 2026-11-19 6b: fetch_kalshi_candles_1m.py (fc01dda); pilot 12 markets, 36 req, 0 failed; whole-life request == union of halves (≤ 1,639 rows); candles only in active minutes (0.4–72% of minutes); quietest 02–06 local; full fetch 5,472 markets ≈ 40–70 min, ~1.4 GB raw.
- 2026-11-19 6c: full 1-min fetch 5,586 req in 25 min, 0 failed (rerun = 0 network) → candles_1m.parquet 4,288,979 rows, 5,472/5,472 markets; rows/market median 754 (p5 22, p95 1,700); 63 markets ≥ 2,000 rows re-fetched in halves, 0 rows added; activity lowest 03–07 ET; 07Z window has ~45% of the active market-days of 13Z/19Z; qa_candles_1m.py.
- 2026-11-20 6d: aim3_core.py + test_aim3_core.py (4ab5aea); 19/19 checks on synthetic/simulated data (step response, as-of never forward, one-sided → NaN mid, previous-run gap, MAV as-of, P_scaled from a fold, MLR recovery within 0.05 at n = 20k, ratio-bootstrap coverage 0.955).
- 2026-11-20 6d note: Δp uses clipped P_scaled probabilities per item 4 (effect ≤ 0.005 per bracket).
- 2026-11-20 6e: aim3_build.py (d5f2b32) → aim3_events.parquet 21,816 release×bracket rows (3,636 releases); entered 14,363 (65.8%); news 6,211 (|Δp| bins 2,207/2,616/1,388); clip removes 18 news brackets; Δtxn = 0 on 58%; 07Z = same-day only, other cycles next-day only; 13Z released 8 min after market open (14:00Z) → R−60 mid missing 100%, entered 30%; 174 training rows without a label (no mid at R+60).
- 2026-11-20 6f: aim3_evaluate.py --event-study; T1 A_15 +0.006 (q 0.39), T2 A_60 +0.024 [+0.010, +0.038] (q 0.005), T3 A_120 +0.038 (q 0.005), T4 01Z−19Z −0.020 (q 0.41), T5 07Z−19Z −0.041 (q 0.005, confounded with lead + night inactivity); placebo pre-release drift +0.033 [+0.015, +0.051] ≈ post-release → no release-specific response; mean |r60| 0.8–2.5¢ < half-spread + fee 3.7–5.9¢; 13Z (market open) A_60 +0.21; figures/aim3_event_study.png.
- 2026-11-20 6g: --predict (item 9; 13Z + 291 unlabeled excluded); train 7,286 / test 5,149; flat share 0.586 train vs 0.494 test (busier Jul–Oct); CV λ = 0; test log loss LR 1.116 vs base rate 1.061 (Δ +0.055 [+0.016, +0.096]), accuracy 0.481 vs persistence 0.494, macro AUC 0.62; drivers = hours to close, overnight, activity (flat vs move); Δp up-vs-down log-odds +0.08 per SD.
- 2026-11-20 6h: Phase 6 complete — no release-specific price response (placebo ≈ post-release drift); 07Z inactive; LR prediction fails under dataset shift; post-hoc earlier windows: drift in [R−120, R−60], none in [R−180, R−120] (aim3_posthoc_drift.py); docs/phase6_summary.md.
- 2026-11-20 7a: Phase 7 (Aim 4 + Phase 8 plan) pre-registration committed before any backtest profit or walk-forward combined-model coefficient.
- 2026-11-20 7b: aim4_core.py + test_aim4_core.py (264a842); 21/21 checks on hand/simulated data (fees, rule edges, never both sides, profits, walk-forward windows with first traded month 2024-08, logistic recovery within 0.05, null rejection 0.107 [0.077, 0.147], zero-trade M*=0, drawdown, sanity world M>0).
- 2026-11-20 7c: aim4_backtest.py (6dbebbb); L28 1x primary: model M −0.0197 [−0.032, −0.006] (q 0.008, negative), combined +0.0083 [−0.010, +0.026] (q 0.39), longshot −0.0093 [−0.017, −0.002] (q 0.008, negative) → no edge; model at mid/no fee +0.015 lost to half-spread 1.9¢ + fee 1.6¢; combined positive only in MIA/2025; b_w walk-forward 0.77 → 0.29; headline rehearsal Δ Brier −0.0002 [−0.0010, +0.0007] (p 0.68); figures/aim4_cumulative_pnl_L28.png.
- 2026-11-20 7d: amendment — Phase 8 Miami family (model + combined, L28, BH of 2) and descriptive season breakdown, committed before any holdout metric.
- 2026-11-20 7d: aim4_backtest.py --by-group (90e7def): by city (MIA model +0.018, combined +0.025 at L28, CIs incl. 0; MIA negative at L16) and item-15 season tables on development (no all-city CI excludes 0); docs/phase7_summary.md.
- 2026-11-29 8a: Phase 8 execution amendment (items 17–23) committed (4bb581f) before any holdout metric.
- 2026-11-29 8b: phase8_counts.py (6f6bcef): holdout 1,128 events / 6,768 markets, all with candles; CLI 1,127/1,128 (MIA 2026-04-11 missing, dropped from Aim 1); NBS/MAV present at all 3,384 decision rows; missing runs NBS 2026-02-22 07Z + 2026-11-03 12Z..11-04 12Z (5; NBS age up to 36 h around the gap), MAV 2026-09-20 00Z (not on IEM, probe 3 req); 36 open markets are 2026-11-12/13; KXHIGHMIA-26APR11 settled 'scalar' with no yes.
- 2026-11-29 8b: amendment item 24 (e2fdb82): no-yes events are unscored in Aims 2/4/headline/Miami (already implied by no label → no model probability); assertion scoped to scored events.
- 2026-11-29 8c: holdout flags in aim1_walkforward/aim2_build/aim4_backtest (same functions, *_holdout outputs, counts-only printing); check_holdout_modes.py reproduces all 8 dev outputs (max |diff| 0); test_phase8_run.py 26/26; phase8_run.py --dev reproduces Aim 2/Aim 4 exactly and Aim 1/headline/Miami to printed precision (Aim 1 p 0.001); phase8_descriptives.py --dev OK; item 24 drops 6 holdout brackets per decision time (0cd5c89). No --holdout mode run.
- 2026-11-29 8d: holdout builds — aim1 (+lag60) 20,286 rows, 1,127 city-days, 39/39 fits converged; aim2 (+lag60) 20,304 rows, scored L36/L28/L16 = 6,628/6,730/6,716, item 24 drops 6/decision time; aim4 80,676 trade rows, 26/26 combined fits converged (all from commit 9b9cb2b).
- 2026-11-29 8d: phase8_run.py --holdout run ONCE (commit 9b9cb2b; phase8_results.csv sha256 566836de…): Aim 1 supported (Δ −0.0395 [−0.0579, −0.0220]); Aim 2 6/6 market more accurate (q 0.001); headline not supported (Δ −0.00023 [−0.00075, +0.00033], p 0.43); Aim 4 model significantly negative (q 0.003), combined has an edge (M +0.0166 [+0.0006, +0.0325], q 0.065), longshot no edge; Miami combined has an edge (M +0.0335 [+0.0063, +0.0599], q 0.046), model no edge.
- 2026-11-29 8d: phase8_descriptives.py --holdout (tables in data/clean/phase8_desc_holdout/); holdout figures f9a583f; no existing figure changed.
