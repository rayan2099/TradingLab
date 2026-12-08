---
tags: [tradinglab, evaluation, zones, patterns, development-data]
date: 2026-12-08
status: IMPLEMENTED and TESTED offline; not model-validated; not certified; $0.00; V1 unchanged
---
# Adjudication and evaluation preparation (`D-124`)

## 1. Frozen evaluation set `tradinglab-evalset-v1`
Code: `scripts/eval_set.py` (`counts`, `freeze`, `check`). Private files, never committed, under
`~/TradingLab_Data/research_historical/eval_set_v1/`: `manifest.json` (case key, bins, facts),
`TradingLab_assessment_packet_EV.zip` (blind packet for the assessor, with `answers.csv`).
- Manifest sha256 `28fb7e3048e16443132ea52114d801ce807780b199ddd615aab1fe30ea3d33ed`.
- Packet sha256 `fa662b81a814edeb2585ea50539f368d4088e20978abae373feb5456d37118c7`.
- Selection code commit `83ced80`. No reference label exists. Nothing was run on it.

| Selection bin | Rule | Cases |
|---|---|---|
| likely positive | V1-scope fakey passing every zone, pattern and stop gate; no established downtrend | 5 (3 marked) |
| likely ambiguous | zone wider than 8% | 1 |
| likely ambiguous | a seller gate fires | 3 |
| likely ambiguous | mothers on both sides of 3% | 3 |
| likely ambiguous | only cross-session mothers, at least one within 3% | 2 |
| likely negative | every mother over 3% | 3 |
| likely negative | no completed pattern | 3 |
| random control | any close | 3 |

**Exposure flag (added 2026-12-08, `ERR-035`):** the stocks behind `EV-18`, `EV-19` and `EV-22` were named in external
web searches. The set is unchanged. Any later scoring reports results with and without these three cases
(`registries/evalset_v1_exposure_flags.json`).

Bins record why a case was sampled. The assessor labels `AMBIGUOUS` as its own category.

### The six approved positive candidates became five plus one ambiguous
- **Correction to `D-123`:** the proposal's "6" was overstated twice. One of the six is an engine ABSTAIN (zone over 8%
  wide), which my count missed; it is in the set as ambiguous. And my count did not exclude the days the first research
  run exposed (08-17, 08-18, 08-20, 08-25).
- With those days excluded only **2** symbols offer a positive candidate. The other **3** exist only on those days
  (other stocks were shown then). They are included and marked `shares_day_with_first_run`, so they can be dropped
  without rebuilding.
- **None of the 5 passes the `D-117` trend requirement** (4 undetermined on both frames, 1 corrective daily with
  undetermined 60m). "Likely positive" means zone, pattern and stop, not a V1 entry.

### Dates after 31 August were not used
- 09-01 to 11-25 contains the sealed date; clearing a date there would mean reading the seal. Not read.
- 11-27 to 12-02 appears in forward-test material, and only 3 unused development symbols have no gaps through then.

### Partition checks (all passed; selection reproduces; packet unchanged)
23 cases, one cutoff per stock; all development partition; 0 in the evaluation reserve, the exposure ledger, the first
run or expert questions, or the 22-symbol SIP holdout; 0 ledger dates; sealed selection hash unchanged
(`513e7936027b`); B003 not opened. **Not achieved:** time separation from development data. Aggregate engineering
counts in `D-122` and `D-123` had already covered these symbol-days.

## 2. Verifier for AI-proposed zones (`core/zone_verifier.py`)
Separate and offline: nothing in the engine, decision guard or zone mapping imports it, and a zone it accepts is still
unmatched by the active validator (tested). CLI: `scripts/verify_zone_claims.py`.

Required per claim: timeframe, formation candle ids, exact boundaries, side and type, the candle after which it was
knowable, breakout candle where the type has one, retest candles if any, invalidation statement, references, and
uncertainty with a note.

| # | Category | When |
|---|---|---|
| 6 | insufficient evidence | a required field is missing, or the type cannot be checked (Fibonacci, trend line) |
| 5 | factually contradicted | a candle, price or chronology does not match the closed candles; future candles never count |
| 4 | potential engine coverage defect | meets the engine's own rule but is missing; the limit is named |
| 2 | verified, methodologically unresolved | numbers hold; an open question or no teacher reference remains |
| 3 | valid outside V1 scope | numbers and reference hold; type or timeframe is not in V1 |
| 1 | verified and supported | numbers hold, in V1 scope, a course-registry rule covers the type, no open question on the type |

The categories are checked in that order. Only 5 counts as an analytical error. "Supported" is not certification.
- **Nothing can reach category 1 yet.** The only V1 types are prior high and broken high, and expert questions 1 and 2
  are open on them. An engine listing does not make a zone valid.
- Round trip: all 157 engine zones on six symbols verify numerically and land in category 2.
- SMR seller zone the validator failed: as recorded it has no formation candles (category 6). With candles I supplied,
  category 2. The official record is unchanged.
- MARA low-to-close buying-candle zones: numbers verify; not a V1 type.
- Limit: category 4 currently detects only the engine's 120-candle lookback; other differences land in category 2.

## 3. Multiple mother candles (`scripts/pattern_cluster_diagnostic.py`)
### SMR, 2026-08-25, all confirmed by the 10:15 candle with the same low (10:00 candle)
| Mother (ET) | Inside | First sweep | Line risk | Candles |
|---|---|---|---|---|
| 08-24 10:30 | 10:45 | 08-24 11:00 | 3.215% | 26 |
| 08-24 11:45 | 12:00, 12:15 | 08-24 12:30 | 3.008% | 21 |
| 08-24 12:00 (inside candle of 11:45) | 12:15 | 08-24 12:30 | 2.955% | 20 |
| 08-24 13:15 | 13:30 | 08-24 13:45 | 2.114% | 15 |
| 08-24 14:30 | 14:45 | 08-24 15:00 | 2.167% | 10 |
| 08-25 09:30 | 09:45 | 08-25 10:00 | 3.112% | 4 |

One entry and one stop: **one execution opportunity written six ways**; only the pattern-line test differs.

### What the implementation distinguishes
| Question | Perception layer | Active engine |
|---|---|---|
| Independently valid patterns | lists every mother | no |
| Overlapping or nested | not labelled (diagnostic now measures it) | no |
| Superseded mother | no rule; a mother stays open until a close above its high | no |
| Duplicate representation of one trade | not merged | returns one, silently |

**The engine already has an unsupported priority rule (`ERR-031`):** it takes the shortest same-session sequence of 4 to
10 candles, in practice the newest mother. Not changed.

Development counts (frozen cases left out): 895 confirming candles; 273 have two or more mothers; of those 188 share
one entry and stop, 75 straddle 3%, 95 contain a mother that is another's inside candle. Where the engine picked among
several (65), another mother gave the opposite 3% result 13 times. 165 confirming candles reuse the same sweep low as
the previous one.

## 4. Why a setup carries 16 seller zones (`scripts/seller_zone_diagnostic.py`, 319 closes, frozen cases left out)
| Per close (median) | Count |
|---|---|
| width-1 highs in the 120-candle lookbacks (60m and daily) | 41 |
| removed because a later candle closed above | 24 |
| unbroken | 17 |
| above the entry | 16 |
| separate price areas after merging overlaps | **6** |
| zones closer than 2R | **2** |
| price areas closer than 2R | **1** |

Of all 4,970 zones above entry:
- **Timeframe:** 60m 2,963, daily 2,007.
- **Age:** older than 5 sessions 3,466; 1 to 5 sessions 1,386; same session or inside the pattern 118.
- **Distance:** under 1R 330; 1 to 2R 355; 2 to 5R 972; 5R or more 3,313.
- **Prominence:** still a top at width 5: 1,959; width 1 only: 1,423; price fell less than 3% afterwards: only 43.
- **Chronology:** 4,091 formed after the highest high of the lookback. This is expected from the definition (an earlier
  high below a later, higher close is removed), so it is not evidence of anything by itself.
- **Breakout and invalidation:** none has a close above in its own timeframe (by construction); 1,354 have a wick above;
  2,303 were revisited; 430 already had a 15m close above.
- **Overlap:** 3,897 overlap another seller zone. 79 have zero width.

**Reading and correction:** that these are the lower highs of an earlier decline is plausible but untested. In `D-123` I called the 16 zones
the main cause of exclusions; that was misleading. Two thirds are 5R or more away and touch no gate. What blocks is
that there is nearly always **one nearby area**. Which highs are structurally relevant cannot be derived from candles
alone; it is expert question 1. No expiry, count limit or clearance threshold is proposed.

## 5. Rubric
`docs/EVALUATION_RUBRIC_PROPOSAL.md`. Perception, reasoning and decision are scored separately.

## 6. Expert document
Question 4 now shows all six SMR mothers (it showed three). Still seven questions, no engine, model or reviewer verdict,
no later candles.

## 7. Open
1. The expert answers the seven questions and labels the 23 cases.
2. Keep or drop the three marked positive candidates.
3. V1 may still have no positive reference because of the trend requirement.
4. The prompt and validator are not connected to observations or the zone verifier; doing so needs your approval.
