# CLAUDE_PLANNING.md: project roadmap and planning guide

Shared plan for ALL chats on this project: planning chats (claude.ai Project "Machine Learning") and
coding chats (Claude Code in the repo). It plays the role the proposal plays: what we intend to do,
in what order, and why. It is NOT the record of what was done (that is CLAUDE.md) and NOT the full text
of pre-registered rules (also CLAUDE.md, which is authoritative if the two ever disagree).

Last updated: 2026-11-16 (after Phase 5). Master copy: repo root `kalshi-weather-edge/CLAUDE_PLANNING.md`.

## How to use and edit this file
- Read it at the start of every chat. Planning chats: it is in the Project knowledge. Coding chats:
  CLAUDE.md imports it.
- Edit it only to change PLANS: roadmap, phase status, open decisions, scope cuts. Keep it under ~3 pages.
- Never put results or rule text here beyond the short snapshot in section 4; point to CLAUDE.md instead.
- Who edits: Claude Code edits the repo copy (with Evan's OK, committed like any other file). Planning
  chats propose edits as text; Evan applies them through Claude Code. After each edit, Evan replaces the
  copy in the claude.ai Project so both copies match.
- When a phase finishes: update its status line in section 3 and move any decisions it made out of
  section 5.

## 1. The question
Do public weather forecasts carry information beyond Kalshi daily high-temperature market prices
(New York, Chicago, Miami), and does any edge survive fees? Finding no reliable edge is a valid result.
Course: ECE5424G/CS5824 term project. Evan Cedar, with Noah Knauf (collaborator, other section).
Proposal: docs/Weather_Market_Proposal_Cedar.pdf (aims unchanged).

## 2. Aims (from the proposal, as scoped now)
1. **Forecast to bracket probabilities (weather only).** Hypothesis: a σ that scales with forecast
   uncertainty/disagreement beats a fixed σ. Metric: ladder log loss, Brier, reliability, MAE.
2. **Market calibration.** Hypothesis: prices are least reliable for cheap/expensive brackets and at long
   lead times; the market overtakes the model near close. Model vs market on the same brackets.
3. **Information latency (minimal version).** How fast prices move after a scheduled forecast release.
   Event study + persistence vs logistic regression. LDA/MLP/SVM and feature selection only if time allows.
4. **Backtest.** Buy only when model probability > ask + fee; one contract; hold to settlement.
   Baselines: no trading; favorite-longshot rule (buy NO when YES <= 10¢).

Cut for time (say so in the paper): RBF network, SVR, RVM; maker trading; combined weather+market model.

## 3. Roadmap and status
| Phase | Dates | Content | Status |
|---|---|---|---|
| Pilot | Oct 7–Nov 8 | 25-day walk-forward, old repo weather-market-ml | done (motivates the switch) |
| 1 | Nov 12 | new repo, source probe | done |
| 2 | Nov 12–13 | catalog, CLI labels, MOS (NBS, GFS MAV), lags, hourly candles | done |
| 3 | Nov 13–16 | pre-registration; features + market snapshot tables; no metrics | done |
| 4 | Nov 16 | Aim 1 walk-forward on development dates | done |
| 5 | Nov 16 | Aim 2 on development dates | done |
| 6 | Nov 22–25 | Aim 3 minimal (may fetch 1-min candles around releases) | next |
| 7 | Nov 26–29 | Aim 4 backtest on development dates | |
| 8 | Nov 30–Dec 1 | ONE run of all pre-registered tests on the holdout, then stop | |
| Paper | Dec 2–8 | write and submit | |

Each phase: planning chat writes the prompt; anything tunable is pre-registered in CLAUDE.md and
committed BEFORE code that computes results; Claude Code does sub-steps with check-ins; the phase ends
with docs/phaseN_summary.md for the planning chat.

## 4. Current design snapshot (CLAUDE.md is authoritative)
- **Data:** Kalshi KXHIGHNY/CHI/MIA (legacy HIGH* renamed 2024-10-24); labels = NWS CLI high (KNYC, KMDW,
  KMIA); forecasts = IEM MOS NBS (txn, xnd) and GFS MAV (n_x); hourly candles (bid/ask OHLC).
- **Periods:** development 2023-05-11..2025-10-31 (905 days/city); holdout 2025-11-01..2026-11-11
  (untouched until Phase 8; reported with and without Jul 5–Sep 4 2026, seen in the pilot).
- **Look-ahead:** forecast used at runtime + lag (NBS 1:45, MAV 5:45; +60 min sensitivity); prices at
  candle end, carried forward, never backward.
- **Decision times (local):** L36 noon day before (Aim 2 only), L28 8 PM day before (PRIMARY),
  L16 8 AM target day (secondary). L6/L2 dropped: the high has usually occurred.
- **Quotes:** two-sided valid (bid>0, ask<1, spread<=10¢, age<=6 h → mid); one-sided cheap valid
  (bid=0, ask<=5¢, age<=6 h → ask/2). Tradeable = ask<1, age<=6 h.
- **Aim 1:** monthly walk-forward, trailing 365-day refit, test months 2024-05..2025-10.
  μ = OLS T ~ city + NBS + MAV. P_fixed vs P_scaled (log σ = c0 + c_city + c1·XND + c2·|NBS−MAV|).
  Climatology reference. PRIMARY: ladder log loss at L28, date-block bootstrap, B=2000, seed 5424.
- **Aim 2:** PRIMARY per-bracket Brier, model vs market on the same valid brackets; secondary ladder log
  loss on full ladders; BH q<0.10; development also reported by year.
- **Fees:** ceil_to_cent(0.07·P·(1−P)) per contract; 2× sensitivity.
- **Weather model (Phase 4):** P_scaled. σ scaled by forecast uncertainty (XND) beats fixed σ; NBS–MAV
  disagreement adds ~nothing (c2 ≈ 0). Dev L28 log loss 1.331 vs 1.379 fixed.
- **Aim 2 (Phase 5):** the market is more accurate at every decision time (no crossover); "overtakes near close"
  is not supported as worded (L28 Δ_B +0.0076 [+0.0052, +0.0099]). The forecast still adds information beyond the
  price (encompassing b_w ≈ 0.35 at L28); the model is calibrated but flatter than the market; MIA model ≈ market.
  Cheap-bracket overpricing ≈ half the spread (post-hoc).

## 5. Open decisions (settle before the phase that needs them)
Phase 6 (Aim 3), from docs/phase5_summary.md:
1. Data: 1-min candles only in windows around releases (MAV ≈ cycle + 4:11, NBS ≈ cycle + 1:08), or hourly only?
   Which runs/dates/markets; request budget (full 1-min fetch ≈ 22k requests).
2. Event definition: release time = cycle + median lag; "news" = change in model μ or bracket p vs the previous
   run; size threshold?
3. Response measure and windows (e.g. mid move toward the new model p, −60..+180 min); stale 1-min quotes.
4. Persistence vs logistic regression (proposal): target and features.
5. Test whether prices move toward the forecast after a release (Phase 5: b_w > 0 at L36/L28)?
6. Confirmatory holdout test for Aim 3 in Phase 8? If yes, fetch holdout 1-min windows (allowed), don't analyze.
Later:
- Phase 7: decision time(s) for trading; position limits; how to report the number of strategies tried.
  Buying NO costs 1 − yes_bid, not 1 − mid; NO trades need yes_bid > 0 (one-sided cheap quotes cannot be
  shorted). The Phase 3 line 'tradeable = ask < 1; bid irrelevant' holds for YES only; fix this in the Phase 7
  pre-registration. Aim 2 (5e) suggests the registered model rule will mostly buy overpriced longshot YES; decide
  in Phase 7 whether to pre-register an extra strategy (e.g. recalibrated model) as an additional arm, NOT a
  replacement. Phase 5 also found: MIA model ≈ market (city not in the registered rule; any split descriptive);
  NO side of the longshot pattern is closed at the bid (post-hoc).
- Phase 8: exact list of confirmatory tests and the multiple-testing family. How holdout model probabilities are
  produced: walk-forward refits into holdout test months 2025-11..2026-11 (trailing 365 days, same code,
  aim1_walkforward.py holdout mode), then rebuild the Aim 2 table and run each pre-registered test once.
  Candidate headline confirmatory test (decide and pre-register in Phase 7, before any holdout work): combined
  model logit p = a + b_m·logit(price) + b_w·logit(p_model) with coefficients fit on development
  (2024-05..2025-10, per decision time) and FROZEN; on the holdout compare its per-bracket Brier with the
  market's (paired date-block bootstrap). Motivated by Phase 5 item 18 (b_w ≈ 0.35 in-sample). Also the
  candidate extra Aim 4 arm.

## 6. Paper map (where each part comes from)
- Data: docs/phase2_summary.md. Methods/pre-registration: CLAUDE.md Key decisions + amendments.
- Results: docs/phase4..8 summaries. Limitations: thin 2023–24 markets; unverified dated fee history;
  lag estimated from Nov 2026 only; forecast windows vs CLI day; settlement wording change 2026-08-14;
  pilot overlap with the holdout.
- Switch story: the pilot (25 test dates) could resolve only ~0.2 °F and showed a drifting bias, so we
  moved to multi-year public archives with official labels and a true untouched holdout.

## 7. Working rules (summary; full list in CLAUDE.md)
One step at a time with check-ins; venv python only; complete code with brief justifications; tables
printed as text; before/after trees; ask before anything destructive; never commit data; never change a
pre-registered rule after seeing results; amendments are dated and state what had been seen.
