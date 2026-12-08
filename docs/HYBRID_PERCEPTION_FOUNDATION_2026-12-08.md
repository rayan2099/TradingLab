---
tags: [tradinglab, perception, seller-zones, development-data]
date: 2026-12-08
status: IMPLEMENTED and TESTED offline; not independently validated; no model call; $0.00; V1 unchanged
---
# Hybrid perception foundation (`D-123`)

Computation reports what the candles are; the AI decides what they mean. This is the foundation only: no radar, no
examination, no strategy change, no order, no PTDP change.

## 1. Perception layer (`core/perception.py`, schema `tradinglab.observations.v1`)
Reuses `methodology_v12.mother_sequence` and `engulf`, `practice.engine.swings`, and the teacher's per-timeframe change
thresholds. It never calls the V1 engine, the structural trend classifier or the engine zone detectors.

| Content | Kind |
|---|---|
| Candle ids with timestamps, OHLCV | fact |
| Every mother candle with an inside candle: sweep, confirming close, complete or incomplete, length, session crossing | fact (geometry) |
| Risk from the pattern line (mother high) and from the confirming close | arithmetic |
| Engulfing and inside relations | fact |
| Swing points at widths 1, 2, 3, with the candle after which each was knowable | candidate at a stated width |
| Buyer-side and seller-side areas with origin and later close history; broken ones kept | candidate, never "valid" |

No verdict, eligibility, disqualifier, trend label or ranking. Weekly chart, averages, Fibonacci, divergence and
sloping lines are listed as not computed. Display limits (`PARAMS`) are engineering choices and travel with the output.
`buyer`/`seller`/`either` on an area only says where it sits relative to the last close.

## 2. AI evidence interface
- Offline package: `scripts/build_evidence_package.py SYMBOL "YYYY-MM-DD HH:MM" <dir outside repo>`: raw charts, raw
  OHLCV, `observations.json`, teacher excerpts (no "Mod" message), and the V1 scope labelled as owner and engineering
  restrictions. Development symbols and dates only.
- Inside the file exchange: `core/perception_exchange.ObservationExchangeHost` adds `get_observations`; a decision in
  the same request is refused. The plain host is unchanged, so a no-observations arm remains.
- Not wired into the model prompt. No model has seen it.

## 3. Verification (offline)
- `core` 152 tests OK (1 skip), including `core/test_perception.py`; `practice.test_practice` 10 OK. `runtime/` was
  not touched and its tests were not rerun.
- Future candles, including altered ones, do not change the output. No judgment vocabulary appears.
- **SMR at 2026-08-25 10:30 ET:** mother 09:30 (high 9.32), inside 09:45, sweep 10:00 (low 9.03), confirming close
  10:15 (9.3399). Line risk 3.112%, confirm-close risk 3.318%. No decision is attached.
- Seven sequences the independent reviewer described (TE, LITE, SATL, RMBS, MARA) are represented, including
  cross-session and three-candle shapes the V1 scan skips.
- **New finding:** on that SMR candle **six** mother candles complete at once, with line risk 2.11% to 3.22%: three
  below 3% and three above. Which mother counts changes whether the teacher's 3% limit passes.

## 4. Seller-zone diagnostic (`scripts/seller_zone_diagnostic.py`)
Population: the 334 development 15m fakey closes of `D-122`. 286 trip at least one of the three seller gates. The
engine detector is unchanged; this describes the blocking zones, computes no outcome and tests no alternative.

**Main cause: density.** The only zone type is a prior high, and every unbroken width-1 high on 60m and daily counts.
The median close has **16** such zones above entry (maximum 40; only 1 close has none). When the 2R gate blocks, 167 of
242 closes have two or more zones inside 2R, so redefining the nearest one would often leave another.

| Blocking zones, by gate | entry inside | inside buyer zone | closer than 2R (nearest) |
|---|---|---|---|
| Closes blocked | 146 | 142 | 242 |
| Close and zone pairs / distinct zones | 245 / 211 | 373 / 275 | 242 / 214 |
| Source 60m / daily | 194 / 51 | 295 / 78 | 212 / 30 |
| Formed inside the pattern / same session / 1 to 5 sessions / older | 17 / 86 / 88 / 54 | 12 / 72 / 232 / 57 | 6 / 55 / 134 / 47 |
| Overlaps another seller zone | 208 | 281 | 160 |
| Overlaps the buyer zone | 94 | 373 | 64 |
| Price returned into it since forming | 191 | 231 | 115 |
| Wick above it since, without a close above (own timeframe) | 75 | 114 | 67 |
| 15m close already above it | 28 | 80 | 29 |
| Median distance from entry | 0 (inside) | 0.59% | 0.90% |
| Width-1 only (decided) | 54 | 111 | 73 |
| Still a top at width 5 | 76 | 91 | 56 |

Distance in R for the nearest zone when 2R blocks: under 0.5R 119, 0.5 to 1R 56, 1 to 2R 67.

Closes where **every** blocking zone of that gate is:

| | entry inside | inside buyer zone | below 2R |
|---|---|---|---|
| width-1 only | 20 | 13 | 73 |
| formed this session or inside the pattern | 65 | 30 | 61 |
| followed by a fall under 3% | 42 | 16 | 32 |
| already closed above on 15m | 5 | 28 | 29 |
| entirely below the entry price | 0 | **21** | 0 |

- No single attribute explains the exclusions. Many blockers are minor or very recent, and many are wider tops.
- In 21 closes the inside-buyer-zone gate fires only because of zones wholly under the entry price (other gates may also block those closes).
- The 3% fall is a descriptive yardstick borrowed from the candle-size threshold, not a rule about tops.

### Provenance
| Part | Source |
|---|---|
| A prior high is supply; do not open against tops | teacher (lesson 1; `g#3686, 3980, 7690`; `g#22441-22445` for engulfing) |
| Every unbroken width-1 high counts, on both 60m and daily, same session included | engineering assumption |
| Zone drawn from body top to high; 120 candle lookback; dies only on a close above in its own timeframe | engineering assumption |
| Seller zone inside the buyer zone rejects | **owner** (`D-099`), inspired by `g#3686` |
| Entry inside a seller zone rejects (reported as `HTF_NEGATIVITY_PRESENT`, `ERR-030`) | engineering mapping; I found no owner decision or teacher text for this exact form |
| At least 2R of room | engineering policy, listed in the owner-approved V1 restriction table (`V1_HISTORICAL_PROTOCOL.md` §2); I found no teacher source and no owner text specifying the number |
| Other teacher seller types (broken low, down line, Fibonacci) | not implemented in V1 |

## 5. Expert questions
Seven questions, in Arabic, with anonymised charts: `docs/EXPERT_QUESTIONS_ARABIC.md` (text), built into one HTML file
by `scripts/build_expert_questions.py` (it holds the case key; do not give it to the expert). Delivered file:
`~/TradingLab_Data/research_historical/hybrid_foundation/TradingLab_Expert_Questions_AR.html`. It shows no engine,
model or reviewer verdict, and each chart stops at the candle in question. Earlier open questions on zone width and age
stay in `docs/OWNER_ADJUDICATION_ARABIC.md`.

## 6. Proposed fresh evaluation set (proposal only; nothing materialised)
Pool: **23** development symbols not used in the first research run, one cutoff each (`ERR-029`), dates 07-15 to 08-31
minus exposed dates. Pool counts: `scripts/eval_set.py counts` (pools overlap).

| Selection bin | Cases | Symbols with at least one such close | Objective rule |
|---|---|---|---|
| likely positive | 6 | **6** | V1-scope 15m fakey, both risks at most 3%, touches a broken-high area with the close not below it, no established downtrend, none of the three seller gates |
| likely ambiguous | 8 | 19 to 23 | same base but a seller gate fires, or mothers on both sides of 3%, or only cross-session mothers |
| likely negative | 6 | 23 | every completed mother above 3%, or no completed pattern |
| random control | 3 | 23 | seeded random close |

- Bins are for sampling only. **Labels come from the expert**, blind to bin, engine and model, as ENTER, NO_TRADE or
  ABSTAIN with the deciding evidence. A second labeller on the ambiguous bin if possible.
- The positive bin has no spare: all 6 symbols that offer such a close would be used, one case each.
- The positive bin uses engine gates, so it is an enriched sample: it measures recognition, not frequency.
- Aggregate engineering counts (this report) already include these symbols and dates. No label or outcome was seen.
- It uses all remaining fresh development symbols. Using dates after 08-31 needs your decision, because I cannot check
  them against the sealed date without reading it.

## 7. Remaining blockers
1. No certified positive reference. Needs a qualified expert.
2. The validator accepts only engine evidence ids and fails a zone the engine lacks, so a model cannot yet be graded on
   its own zones. Needs your decision before any run with this interface.
3. The model prompt does not mention `get_observations`; there is no evidence yet that observations help a model.
4. Observations are about 29 to 37 KB per symbol plus 43 KB of excerpts; token cost is unmeasured.
5. The seller-zone and pattern questions in §5 are unresolved.
6. Only 23 fresh development symbols remain.

## Corrections added 2026-12-08 (`D-124`); the text above is as accepted
- §6: "6 likely positive symbols" was overstated. One is an engine ABSTAIN (zone over 8%), and the count did not exclude
  the first run's days. The frozen set has 5 candidates, 3 of them on those days, none passing the trend requirement.
- §4: the 16 zones above entry are mostly far highs (two thirds at 5R or more); they are not themselves the main cause
  of exclusions. A median close has one price area within 2R.
- §3 and §5: question 4 now shows all six SMR mothers.
See `ADJUDICATION_AND_EVAL_PREP_2026-12-08.md`.
