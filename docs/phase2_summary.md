# Phase 2 summary: handoff for Phase 3 planning

Repo `EvanCedar/kalshi-weather-edge`, as of 2026-11-13 (commit `97eaab8`). Cities: NY = Central Park (KNYC),
CHI = Chicago Midway (KMDW), MIA = Miami Intl (KMIA). All data lives under `data/` and is git-ignored.

## 1. Data inventory (`data/clean/`)

| File (script) | Rows | Range | Key columns |
|---|---|---|---|
| `kalshi_markets.parquet` (`fetch_kalshi_catalog.py`) | 27,531 markets | target dates 2021-08-06 .. 2026-11-13 | `series` (KXHIGHNY/CHI/MIA); `source` (hist/live endpoint); `event_ticker`; `ticker`; `city`; `target_date` (local calendar date, from ticker); `strike_type` (less/between/greater; **75 null since Start**, fill from ticker); `floor_strike`, `cap_strike` (°F); `result` (yes/no); `expiration_value` (°F, sometimes empty); `status`; `open_time`, `close_time` (UTC); `volume`, `open_interest` (contracts); `rules_hash` |
| `kalshi_rules.parquet` (same) | 27,530 | n/a | `rules_hash` → `rules_primary` text |
| `cli_highs.parquet` (`fetch_iem_cli.py`) | 4,231 | 2023-01-01 .. 2026-11-12 | `station`, `city`; `date` (local climate day); `high` (°F, 6 null); `high_time` (local); `product` (NWS CLI product id, latest/corrected kept) |
| `mos_nbs.parquet` (`fetch_iem_mos.py`) | 356,753 | runs 2023-05-04 01Z .. 2026-11-12 18Z | `station`; `runtime`, `ftime` (UTC); `txn` (max/min °F, at 00Z = daytime max, 12Z = night min); `xnd` (°F std dev of txn); `tmp`, `dpt`, `tsd`, … (46 columns, IEM raw encodings) |
| `mos_gfs.parquet` (same) | 324,513 | runs 2023-05-04 00Z .. 2026-11-12 18Z | `station`; `runtime`, `ftime` (UTC); `n_x` (max/min °F, same stamping); `tmp`, `dpt`, `cld`, … (27 columns) |
| `candles_1h.parquet` (`fetch_kalshi_candles.py`) | 609,229 | candle ends 2023-05-10 15Z .. 2026-11-12 07Z | `ticker`; `end_period_ts` (UTC, end of hour); `bid_/ask_ open/high/low/close` (yes side, $ 0–1); `price_close` (last trade $, null = no trade); `volume`; `open_interest` (contracts, live can be fractional) |

The lag measurement (`measure_mos_lag.py`) and the probe (`probe_sources.py`) write only to `data/raw/probe/`.

## 2. Pre-registered decisions and amendments (in order)

| # | Decision | Commit |
|---|---|---|
| 1 | **Holdout:** target dates >= 2025-11-01, untouched (fetching and counting allowed; label-vs-label QA allowed; no forecast-vs-label or model-vs-market metric). Jul 5–Sep 4 2026 was seen in the pilot, so holdout is reported with and without it. **Look-ahead rule:** a forecast is used at run_time + lag, prices at candle end time. | `09dcbda` |
| 2 | **Start-date rule** (95% event coverage, CLI station named, current bracket structure), **lag method** (p95 issue − run, ceil 15 min; fallback documented + 30 min; +60 min sensitivity), **forecast use** (latest available run; record forecast age; never interpolate), **labels** (CLI is the label, Kalshi is the cross-check). | `caa3a3d` |
| 3 | **Amendment, start rule:** (1) fill missing strikes from the ticker (validated 24,681/24,681 equal); (2) station test also passes for "city + NWS climate report" wording if CLI == expiration_value on >= 99% of those dates; (3) Start >= first date every city has an event; (4) settlement-source change rule (below). | `bc52c46` |
| 4 | **Start = 2023-05-11** (set by Miami's first event). Miami's 715 "Miami, FL" dates: CLI == expiration_value 712/713 = 99.86%, so it passes; the fallback 2025-04-26 is not needed. **Labels:** Aim 1 = CLI high, else expiration_value, else drop the city-day (and report the count); Aims 2/4 settle on Kalshi `result`. | `b49d21d` |
| 5 | **Settlement source changed 2026-08-14** (holdout only; rules now say "according to The Weather Company", with the CLI code in the text). CLI vs expiration_value from that date: 269/270 = 99.63% >= 99%, so **no holdout split**. | `b49d21d` |
| 6 | **Lags (amended; no archived issue times exist and the NBM table is ambiguous):** lag = max(documented + 30, observed NOMADS p95 + 30), ceil 15 min. **MAV = 5:45, NBS = 1:45**; sensitivity **+60 min** (6:45 / 2:45). Aim 3 event times use the medians (MAV 4:11, NBS 1:08), to be pre-registered with Aim 3. | `74a8726` |

## 3. Data quirks Phase 3 must handle

- **Candles exist only for active hours.** Hours with no quote or trade change have no row (median 28.5 rows over a ~38 h window). Rebuild the hourly grid and forward-fill the last quote as of each decision time. Never fill backward.
- **Empty book:** `bid = 0.00` (31% of hours) or `ask = 1.00` (4%) means no quote on that side. Bid and ask are never null. `price_close` is null in 37% of hours.
- **Thin early markets:** the median rows per market is about 16–21 in 2023–24 and about 33–39 in 2025–26. 1,498 markets have <= 5 candles.
- **Use `result` for settlement.** 207 finalized events have an empty `expiration_value`. The CLI high falls inside the winning bracket for 205/205 of those that could be checked.
- **Label disagreements:** CLI vs expiration_value differ on 6 days since 2023. Two of them change the winning bracket (MIA 2024-11-27, MIA 2026-08-29). 8 settled events have no CLI value (MIA 2023-10-10, 2025-04-29/30, 2025-06-01..03; NY 2025-06-02/03).
- **Bracket semantics** (from the rules text; verified by the CLI-inside-winning-bracket check, 4,098/4,100): `less` cap X means high <= X−1 (strictly less than X). `greater` floor X means high >= X+1 (strictly greater). `between` floor F, cap F+1 means F <= high <= F+1, a 2 °F inclusive bracket. Strikes are whole °F.
- **Max-temperature windows differ by source:**
  - **CLI:** the calendar day in local standard time (midnight to midnight LST; 1 am–1 am clock time during daylight time). This is the NWS convention, not checked in this project.
  - **MAV `n_x` at 00Z:** the daytime max for 7 am–7 pm LST. NWS MOS convention, consistent with the data.
  - **NBS `txn` at 00Z:** IEM labels it "18 Hr Max/Min"; the exact window is **unverified**.
  - So a CLI high can fall outside the MOS window (e.g. midnight highs in cold advection).
- **Same-day max only in early runs.** Runs issued after the daytime window starts carry no max for that day (GFS 12Z/18Z; NBS non-null about 54% at leads <= 24 h). At leads > 24 h every run has it.
- **NBS cycle switch:** runs at 1/7/13/19Z until 2026-05-05, then 0/6/12/18Z (2026-04-30..05-05 has both). Older NBS eras (NBM v4.x) have no verified dissemination timing.
- **Missing runs:** NBS 29 (including 4 in a row, 2026-11-03 18Z .. 11-04 12Z); GFS 15. The "latest available run" rule handles them, but forecast age varies.
- **Duplicate event:** CHI 2024-02-28 has two events. `HIGHCHI-24FEB28` has a misplaced ladder (24–31 °F, thin). `HIGHCHI-2-24FEB28` is the relisted ladder (48–55 °F, liquid). Both settled.
- **Odd ladders:** 8 events (2023-12-26..28) have 5 brackets; all others since Start have 6.
- **Text columns:** MOS `t06`, `t12`, `cld`, `obv`, `typ` are kept as text. All other columns are numeric with no values lost.

## 4. Counts (target_date >= Start)

| City | Dev city-days (2023-05-11..2025-10-31) | Dev markets | Holdout city-days (2025-11-01..2026-11-13) | Holdout markets (with candles) |
|---|---|---|---|---|
| NY | 904 (905 days; 2023-12-24 missing) | 5,421 | 378 | 2,268 (2,256) |
| CHI | 904 (905 events, incl. the duplicate) | 5,427 | 378 | 2,268 (2,256) |
| MIA | 904 | 5,422 | 378 | 2,268 (2,256) |

The 36 holdout markets without candles are the 2026-11-12/13 events, which were still open at fetch time. So the holdout with prices currently ends **2026-11-11**. Markets per event since Start: 6 brackets on 3,839 events, 5 brackets on 8.

## 5. What was NOT done

No forecast-vs-label, forecast-vs-price, or model-vs-market metric has been computed on any date, development or holdout. QA covered only counts, schemas, coverage and **label-vs-label** checks (CLI vs Kalshi).

## 6. Open questions for Phase 3

1. **Decision times:** which clock times (local or UTC) per target day? For example the day-before cutoff (~24–28 h lead, when every run has the max) and one or more same-day times. Each fixes which MOS runs are available after the 5:45 / 1:45 lags.
2. **Liquidity / quote-validity filter** (pre-register before any model-vs-market metric). For example: both sides quoted (bid > 0, ask < 1), maximum spread, maximum quote age after forward-fill, minimum volume or open interest. Also decide how to treat thin 2023–24 markets.
3. **1-minute candles for Aim 3?** Hourly resolution may be too coarse for responses to a forecast release. A 1-min fetch is ~22k requests again, plus a lot more data (the pilot gave 114/120 minutes in an active window). Alternatively, fetch only windows around run release times.
4. **Fee schedule by date:** Kalshi fees changed over 2023–2026 (formula, multipliers, maker/taker). Series metadata has `fee_type` and `fee_multiplier` now, but there is no history in our data. This needs a dated source.
5. **Duplicate-event rule:** pick one event per city-day (e.g. the event whose ladder contains the label, or the one with the most volume). Pre-register it; this affects 1 day.
6. **NBS `txn` window:** confirm the NBM text max-temp period definition before using it as a feature comparable to MAV `n_x`.
7. **Holdout end date:** fix the final evaluation end (e.g. 2026-11-11, the last closed market at fetch time). Otherwise later refetches would extend the holdout.
8. **Missing-label city-days:** apply the labels rule (CLI, then expiration_value, then drop) and report the count; it's expected to be small, 8 events.
9. **Probability baseline:** how to turn bid/ask into a market probability (mid, last trade, bid/ask bounds) and how to handle brackets whose prices don't sum to 1 across the ladder.
