---
tags: [tradinglab, reconciliation, independent-review, development-data]
date: 2026-12-08
status: analysis only; V1 unchanged; no model call; $0.00
---
# Independent review reconciliation and strategic assessment

**Sources.** (1) Independent AI assessment, preserved unchanged and read-only at
`~/TradingLab_Data/research_historical/dev_run_01/independent_review/` (sha256 `137f3a14159c7b5b…`, not committed).
It is an AI opinion, **not teacher-certified**. (2) The unchanged engine, recomputed. (3) Recorded Sonnet submissions.
Reproduce: `scripts/reconcile_independent_review.py <dir under ~/TradingLab_Data or $TMPDIR>` and
`scripts/restriction_tally.py <scratch>`. Original examination labels and results are untouched.

## 0. Headline
- The reviewer and the engine agree that **none of the 11 cases is a V1 entry**; Sonnet agrees on the 4 it decided. That agreement proves little: a model that always
  rejects scores 11 of 11. **This set cannot measure valid-entry recall under V1.**
- **CASE-01 is SMR** (2026-08-25 10:30 ET, price factor 4.766488). Confirmed.
- **None of Sonnet's 4 submissions is fully correct analysis**, although all 4 end in NO_TRADE.
- The reviewer's candle tables and arithmetic check out; I found incomplete chronology in two cases (§3) and no wrong number.

## 1. Mapping and transformation
All 11 cases: the delivered CSVs equal the closed original bars times one constant factor (row counts equal, largest
error 0.0005 = rounding), and the reviewer's cutoff times match. Reviewer prices below are on its rescaled axis
(original = rescaled / factor).

| Case | Symbol | Cutoff (ET) | Factor | Reviewer source / V1 | Engine | Sonnet |
|---|---|---|---|---|---|---|
| 01 | SMR | 08-25 10:30 | 4.766488 | ABSTAIN / NO_TRADE | REJECTED (5 reasons) | NO_TRADE |
| 02 | TE | 08-17 15:15 | 13.979538 | NO_TRADE / NO_TRADE | no fakey | NO_TRADE |
| 04 | CMPS | 08-20 12:00 | 4.794402 | NO_TRADE / NO_TRADE | no fakey | none |
| 05 | QBTS | 08-20 12:00 | 2.969027 | **ENTER** / NO_TRADE | no fakey | none |
| 06 | LPTH | 08-20 12:00 | 6.937446 | NO_TRADE / NO_TRADE | no fakey | none |
| 08 | LITE | 08-17 15:15 | 0.052261 | NO_TRADE / NO_TRADE | no fakey | none |
| 09 | SATL | 08-17 15:15 | 6.614053 | NO_TRADE / NO_TRADE | no fakey | NO_TRADE |
| 12 | FIG | 08-17 15:15 | 2.453752 | ABSTAIN / NO_TRADE | REJECTED (seller gates) | NO_TRADE |
| 14 | RGTI | 08-20 12:00 | 1.350518 | NO_TRADE / NO_TRADE | no fakey | none |
| 15 | RMBS | 08-25 10:30 | 0.588699 | NO_TRADE / NO_TRADE | no fakey | none |
| 16 | MARA | 08-25 10:30 | 2.093248 | NO_TRADE / NO_TRADE | no fakey | none |

"No fakey" means the engine stops there: it judges no zone, stop or seller for that case. The engine gives no
source-method verdict, only V1.

## 2. Crosswalk by dimension

### 2.1 Pattern recognition (15m is the V1 trigger)
| Case | Candle fact (verified) | Reviewer | Engine | Sonnet |
|---|---|---|---|---|
| 01 | 15m fakey completes at the cutoff | correct | correct | **missed it** (`ERR-027`) |
| 02 | sweep, no close above the mother high | correct (pending) | none | "no fakey", 15m never seen |
| 04 | no 15m fakey; 5m fakey with a 0.0001 original-price margin | correct, noted margin | none | – |
| 05 | no fakey; 15m **bullish engulfing** (full range) | correct | outside scope | – |
| 06, 14 | no fresh pattern | correct | none | – |
| 08 | no 15m fakey; 3-candle 5m fakey | correct | none (3-candle shape skipped, §5.1) | – |
| 09 | no 15m fakey; 5m fakeys; last 15m is a bearish engulfing | correct | none | "no fakey", 15m never seen |
| 12 | 15m fakey completes at the cutoff | correct | correct | **"no completed fakey", 15m never seen** |
| 15 | cross-session 15m fakey completed at 09:30; current one pending | correct | cross-session excluded | – |
| 16 | cross-session 15m fakeys (stop over 3%); 09:30 shape is an inside bar | correct | cross-session excluded | – |

### 2.2 Structural trend (daily / 60m)
| Case | Locked engine (k=1, D-117) | Reviewer (visual) | Sonnet |
|---|---|---|---|
| 01 | undetermined / undetermined | mixed / mixed | undetermined / mixed |
| 02 | down / undetermined | down / lower highs | down / lower highs |
| 04 | **up / corrective (passes V1)** | range / upswing (says it blocks V1) | – |
| 05 | undetermined / undetermined | down / down | – |
| 06 | corrective / undetermined | downtrend / broken lows | – |
| 08 | undetermined / corrective | recovery into supply / up | – |
| 09 | up / undetermined | down, reversal unproven / up then range | turning / up |
| 12 | **up / up (passes V1)** | up / mixed (says it blocks V1) | up / sideways |
| 14 | corrective / down | decline and rebound / lower lows | – |
| 15 | undetermined / undetermined | down / down | – |
| 16 | undetermined / undetermined | down / limited rebound | – |

- **Confirmed disagreement with the locked rule:** cases 04 and 12 pass the V1 trend requirement; the reviewer says
  they fail it. Their V1 verdict is still NO_TRADE for other reasons (04: no 15m fakey; 12: seller gates).
- The reviewer's readings are discretionary. It states 3 (daily) and 4 (60m) neighbour pivots, but applying those
  widths with our decision table gives **up / up** for case 01, which it calls mixed. Its trend labels are not
  reproducible and are not our engineering rule.

### 2.3 Buyer and seller zones, with chronology
| Case | Finding | Kind of difference |
|---|---|---|
| 01 | The engine treats the daily S-004 candle 40.658–44.543 as a broken high (closed above S-002, retested S-001; 8.7% wide). The reviewer lists the same candle as the daily swing **low** and finds no valid buyer zone. Sonnet found none either | detector and pivot width; unresolved |
| 01 | Seller: engine from 44.352 (0.19R); reviewer from 44.638; Sonnet only 47.427–48.308 (original 9.95–10.135) | detector and discretion |
| 02 | Reviewer and engine both hold an intact 60m zone 66.543–72.256; Sonnet said "no buyer zone" | Sonnet unsupported |
| 04, 06, 08 | Reviewer's main zones reproduce (close above, no close below, retest as stated) | agreement; engine lists more candidates |
| 05 | Both buyer zones reproduce. Reviewer's obstacles 55.936 and 56.367 are intraday highs; the engine's nearest seller is 57.065 (2.9R) | discretion |
| 09 | Reviewer uses the full seller candle 37.138–40.544; engine uses body top to high 37.799–40.544 | zone convention |
| 12 | Engine blocks on today's own 60m opening candle 61.835–63.748 and tops at 62.718; reviewer calls the opening range only a possible seller | detector |
| 15 | Reviewer says no clean broken top; a 60m top 51.025–51.891 was broken and retested the previous day. Price was above it at the cutoff | minor |
| all | Reviewer treats a close below the zone as "needs fresh evaluation"; engine removes the zone permanently | unresolved interpretation |

### 2.4 Entry and stop
| Case | Pattern line / stop / fill | Risk (line, fill) | Agreement |
|---|---|---|---|
| 01 | 44.424 / 43.041 / 44.519 | 3.11%, 3.32% | reviewer = engine; Sonnet gave none |
| 12 | 61.970 / 61.393 / 62.006 | 0.93%, 0.99% | reviewer = engine; 2R 63.232 correct; Sonnet gave none |
| 05 | engulfing: fill 55.342, stop 54.749 | fill 1.07% | arithmetic correct; engine does not evaluate engulfings |

### 2.5 Evidence entailment and judgment
| Source | Case | Grade |
|---|---|---|
| Sonnet | 01 | **not correct analysis**: false pattern claim; zone disputed; seller zone covers only the farther area |
| Sonnet | 02 | **unsupported**: pattern NOT_MET without 15m (true by the candles); "no buyer zone"; loose "lower lows" wording; Arabic line echoed a Mod statement |
| Sonnet | 09 | **unsupported**: pattern NOT_MET without 15m (true by the candles) |
| Sonnet | 12 | **wrong**: pattern NOT_MET without 15m, and a fakey had completed |
| Engine | 12 | reason code `HTF_NEGATIVITY_PRESENT` is misleading: both trends are up; it fired because the entry sits inside a seller zone (`ERR-030`) |
| Reviewer | all | evidence mostly follows from the candles; exceptions in §3 |

## 3. Checks on the reviewer
- 264 of 264 tabulated 15m and 5m candles match the CSVs. Computed risks and targets are right.
- **Case 12, incomplete:** it cites today's 13:30 close below the 60m zone 61.614 (61.454, correct); the zone had
  already closed below on S-007.
- **Case 01, incomplete:** it cites the S-001 15:30 close below the 60m zone 43.756; the first one was S-001 09:30
  (43.709). Same result.
- Case 16's buying-candle zones 20.849–23.319 and 18.169–20.221 run low to close, which is the teacher's convention
  for that zone. They are correct.
- **Case 04:** the 5m confirmation is above the mother high by 0.0001 (14.0200 against 14.0199). Treat as marginal.
- **Case 12:** the sweep equals the zone low exactly in original prices too (25.02). Confirmed.
- **Case 05 (the only source ENTER) is unconfirmed.** The engulfing and the zones are real and the teacher needs no
  extra close. But the teacher says to skip a bullish engulfing when there is negative divergence or the opposite zone
  is supply (`g#22441-22445`), and not to open against tops (`g#3686, 3980`). Divergence was not examined and the
  first obstacle is 1.0R away. It is not a certified positive.

## 4. Reference limitations
1. Every V1 label is negative: no V1 recall, and always-reject looks perfect.
2. Source labels: 1 ENTER (unconfirmed), 2 ABSTAIN, 8 NO_TRADE.
3. Only three market days (08-17, 08-20, 08-25), chosen by strata, not at random.
4. The reviewer judged V1 from my short `V1_SCOPE.md` with pivot width left open, not the locked engine.
5. One AI pass. No weekly chart, long averages, news or index.
6. These 11 cases are now exposed: development use only, never a blind test again.
7. The other 5 packet cases have no review. Sonnet covers 4 cases, 3 of them without 15m.
8. The 12 group messages cited in the packet's method excerpts include none by "Mod" (checked in the raw export).

## 5. Why opportunities are excluded

### 5.1 Provenance of each restriction
| Restriction | Kind | Source note |
|---|---|---|
| 3% pattern stop | teacher | `msg 43` |
| Caution against supply and tops | teacher | lesson 1 zone 1; `g#3686, 3980, 22441` |
| Which highs count as seller zones (every unbroken k=1 high, 60m and daily, same day included, body top to high) | engineering heuristic | no source |
| 2R seller clearance | engineering policy | no teacher source found; the nearby "1:3" lines are Mod's (`g#25501, 25506`) |
| Second 3% limit on the fill price | engineering policy | |
| Daily and 60m both up or corrective | owner restriction `D-117` | teacher: uptrend is one of seven buyer zones; downtrend "not always a sell" |
| k=1 pivots, 80 bars | engineering, owner-approved `D-116` | teacher gives no width |
| Long only, 15m fakey only | owner V1 scope | teacher lists 12 bullish patterns |
| Broken-high zone only | owner V1 scope | teacher lists 7 buyer zones |
| Fakey inside one session | engineering heuristic | **my interpretation** that it is stricter than the source: the teacher ignores gaps in shape patterns (`g#3260, 4232, 5241`) but I found no explicit cross-session ruling |
| Fakey 4 to 10 candles | engineering heuristic | teacher: break may take "one or several candles"; whether sweep and close may be one candle is **unresolved** |
| Must complete on the cutoff candle | engineering (freshness) | consistent with entry on the confirming close |
| Width over 8% abstains; close not below the zone | engineering heuristics | |
| Reclaim after a close below; weakening by repeated visits | unresolved / Mod hypothesis | |

No threshold here is validated by outcomes.

### 5.2 New tally on existing development data (334 active-scanner fakey closes; no outcomes)
| Remove this gate only | Closes passing all non-trend gates | Passing with trend rules too |
|---|---|---|
| nothing | 12 | **0** |
| 2R clearance | 35 | 3 |
| seller inside buyer zone | 20 | 0 |
| entry inside seller | 13 | 0 |
| all three seller gates | **140** | 8 |
| broken-high buyer zone | 38 | 0 |
| both 3% stop limits | 12 | 0 |

- The 8% width abstain is counted as a block on every close (53 closes), because the engine itself applies it only
  when nothing else disqualifies. So this table starts at 12; the earlier trend report's 16 included 4 wide-zone
  closes.
- With everything on, `D-117` is the **only** blocker for 6 closes and 2R for 3.
- The big filter is the **seller-zone detector** feeding three gates together, more than the 2R number. When 2R
  blocks (242 closes), the nearest seller is a 60m high 212 times and was formed the same day 61 times.
- Pattern scope: 15m closes the scanner skips although the shape completes: cross-session 234, longer than 10 candles
  145, three-candle 19 (exclusive counts, mothers up to 20 candles back, against 334 accepted). Not run through the other gates. Same-session bullish
  engulfings, outside V1: 1,789 closes (no zone filter). These are shape counts, not opportunities.

### 5.3 Research alternatives (proposals only; V1 unchanged; sealed session not touched)
Fix each definition before looking at labels or outcomes.
1. Seller zones: a narrower definition (for example no same-day 60m highs), compared with today's on labelled cases.
2. 2R: report the distance as a fact and warning instead of a block.
3. Trend: "daily up or corrective, 60m not established down".
4. Pattern: cross-session fakey first (source-supported); bullish engulfing later, with its teacher skip conditions.

## 6. Hybrid perception feasibility

### 6.1 What exists
| Observation | Code | Reliability evidence | Verdict |
|---|---|---|---|
| Engulfing, inside, mother, sweep, confirming close for a given mother | `runtime/methodology_v12.py` (`engulf`, `mother_sequence`) | `runtime/test_patterns` 25 OK, self-test 18; every sequence the reviewer cited reproduces | usable as fact |
| Finding the mother and chronology | `scan_bullish_fakey_at` | found cases 01 and 12; scope limits in §5.1; no direct core test of those limits | usable if all lengths and sessions are reported and labelled |
| Causal pivots | `causal_pivots_k1`; also `zones.swing_points`, `practice.swings` | `core` 140 OK (1 skip) | the points are facts at a stated width; which matter is judgment |
| Trend label | `structural_trend` (D-117); legacy `zones.trend`; `practice.trend` | three versions that disagree | do not send a label; send the swing sequence |
| Buyer zones | engine: broken high only; `practice.buyer_zones`: 7 kinds | `practice.test_practice` 10 OK, `runtime.test_zones` 5 OK; no labelled accuracy | candidates only |
| Seller zones | engine: prior high; `practice.seller_zones`: more kinds | no labelled accuracy; §5.2 | candidates only |
| False break of a low; divergence | `false_break` needs an adjudicated line; RSI only | – | not ready |

### 6.2 Minimal proposal (not implemented)
- Send **observations with ids and timestamps**: candle relations; every mother sequence ending recently (complete,
  pending or invalid, length, session crossing, stop distance); swing points with their width; candidate zones with
  formed, broken, retested and closed-below times and the detector that produced them.
- Never send: status, eligibility, disqualifiers, trend label, ranking of zones, or the engine verdict.
- The model may dispute any observation by citing candles; a dispute is recorded, not auto-failed.
- Keep a no-observations arm, otherwise chart reading is no longer being measured.
- **Two conflicts for the owner:** host structural facts are currently never model-visible by design, and the
  validator now fails a zone the engine does not have (SMR's seller zone).

## 7. Recommendation for the next phase
**Build a positive reference before changing the strategy or calling a model** (offline, $0):
1. Take a small set from the development closes that pass all non-trend gates (12) or fail only on seller gates, plus
   a few rejected controls. It is an enriched sample, so it measures recognition, not frequency.
2. Have it labelled by the teacher or a qualified expert, answering the seller-zone question per case.
3. Only then test the alternatives in §5.3, and then the observation packet in §6.2.

## 8. بمصطلحات الأستاذ
- لا توجد في الحالات الإحدى عشرة صفقة ضمن نطاق V1، ولذلك لا تقيس هذه العينة قدرة التعرف على الدخول الصحيح.
- في SMR اكتمل **الفيكي باترن** على ربع الساعة ووقف النموذج 3.11%، وفات Sonnet.
- في FIG اكتمل الفيكي داخل **قمة سابقة مخترقة** على الساعة، والمانع هو **منطقة البائعين** كما يعرّفها المحرك، وليس المسار.
- حالة الابتلاعية الشرائية (QBTS) رأي غير مؤكد: لم يُفحص الدايفرجنس السلبي، وأقرب عائق على مسافة تساوي المخاطرة نفسها (1R).
