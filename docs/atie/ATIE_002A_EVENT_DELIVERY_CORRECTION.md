---
type: correction record
status: IMPLEMENTED and TESTED offline on synthetic fixtures (USD 0.00, no model, no protected data). Nothing here is INDEPENDENTLY VALIDATED. No real-market delivery guarantee is claimed or implied.
date: 2026-12-12
directive: owner, "ATIE-002A, Final Event Delivery Correction", 2026-12-12T11:43Z (options A+B)
---
# ATIE-002A event delivery correction

## 1. Diagnosis record
**DeepSeek corrected independent audit (as relayed by the owner, run `8abdf15`, 20-tick fixture):** Fakey candidates 18/300 delivered; D-116 changes 15/320; volume events 61/296; inside-bar candidates 25/277; area invalidation candidates 0/30. Verdict: a genuine event-delivery deficiency.
**DeepSeek's original diagnosis:** its text was not given to this session and is not reproduced here. If the owner supplies it, append it verbatim below this line. I do not reconstruct it.

**What I found when I reproduced the fixture (engineering diagnosis, mine, to be adjudicated by DeepSeek):**
1. The reported figures reproduce exactly from the 20-tick run (`BEFORE_20_TICK_WINDOW_8abdf15.json`).
2. That run stopped decisions after 20 ticks while observation continued for all 30 sessions. In the new code at the same 20 ticks, 1,101 of 1,223 queued events were discovered after the last model call and had no delivery opportunity at all (`AFTER_20_TICK_WINDOW.json`, field `events_discovered_after_the_last_model_call_of_the_run`). So most of the apparent shortfall is a truncated fixture, not a queue defect. The 20-tick figures are therefore not evidence about delivery capacity.
3. Over the whole window, the old code (`BEFORE_FULL_WINDOW_8abdf15.json`) delivered 300/300 Fakey, 318/320 D-116, 30/30 invalidation, but only 131/296 volume and 94/277 inside-bar events. Those deliveries also include the scripted agent's own pulls. The real design weakness was routine noise (about 5,300 area crossings, touches and inside-area events against about 1,200 methodological events) plus first-in-first-out ordering with no priority and no lifecycle, so the loss was silent and uninformative.
4. Both findings stand: the audit was right that delivery was unreliable and unaccounted, and wrong in size because of the truncated window.

## 2. Engineering decisions (D-159 to D-162)
- **D-159 log-only noise.** `closed_above_area_high`, `closed_below_area_low`, `range_touched_area_after_close_above` and `closed_inside_area` are log-only by default. Every one is kept (`Monitor.log`, up to 200,000) and retrievable with the `events` tool, scope `log`. `closed_below_area_low_after_close_above` (an invalidation) stays queued. A log-only kind on a symbol with an open or pending position is queued as position-material, so a zone crossing that matters to a held position is never suppressed.
- **D-160 priority-aware bounded delivery.** Order: position-material, invalidation (`closed_below_area_low_after_close_above`, `held_close_below_stated_reference`), completed Fakey candidates, other methodological (D-116 change, `low_not_broken` sequence), volume. Newest first inside a class. The per-symbol cap applies only below the Fakey class. Batch size, wake limits and budgets are unchanged. A class is a delivery order only, never a confirmation or quality ranking, and the brief says so. Structural, volume and other pattern events stay deliverable and retrievable.
- **D-161 lifecycle and capacity.** States: `actionable`, `superseded` (a newer D-116 change or rank-1 volume event for the same symbol and frame), `invalidated` (a later closed 15m bar closes below the event's own stated `lowest_low` or `mother_low`: a fact about the event's own number, not a methodological ruling), `historical` (freshness elapsed, or evicted). Freshness stays 240 in-session minutes for every class; high priority does not extend it. Eviction removes the lowest class, oldest first. Nothing leaves silently: every event keeps one outcome with its exact reason (batch full, per-symbol cap, wake deferred, budget blocked and which limit, no delivery opportunity while fresh, queue capacity, superseded by which event, invalidated by which bar). Non-actionable events are not pushed but stay retrievable (`events`, scope `history`, filter `state`), and every brief states how many exist. Simultaneous events of one symbol and bar list each other's ids.
- **D-162 target evidence (owner economic policy).** `pretrade.target_evidence` = `{kind: candle_high|area_low|area_high, frame, ref, price}` is mechanically verified (`atie/target_evidence.py`): the candle or area origin exists in data visible at the cutoff, the price is that candle's or area's own number to the cent, the level is above the entry, and the target does not exceed it. Otherwise the entry is refused. The host never moves the target and does not judge whether the level is methodologically meaningful: that stays in the agent's `target_rationale_ar`. The 2.0R gate is unchanged and separate. `require_target_evidence` defaults ON; scripted fixtures turn it off explicitly, production live runs use the default.

## 3. Offline verification (`scripts/atie_002a_readiness.py`, `artifacts/atie_002a_readiness/READINESS.json`)
Fixture: 6 synthetic symbols, 30 sessions, same data as the first run, scripted agent that examines the first delivered event and may pull more. Counts are by event type over the whole 174-tick window.

| event type | before queued | before delivered | after generated | after queued | after delivered (batch / pull) | investigated | superseded | invalidated | expired unseen |
|---|---|---|---|---|---|---|---|---|---|
| completed Fakey candidate (swept low) | 300 | 300 | 382 (82 duplicates) | 300 | 292 (292 / 0) | 170 | 0 | 89 | 0 |
| inside-bar (low not broken) | 277 | 94 | 308 | 277 | 260 (259 / 1) | 97 | 0 | 130 | 1 |
| D-116 change | 320 | 318 | 320 | 320 | 317 (317 / 0) | 72 | 190 | 0 | 3 |
| volume rank 1 | 296 | 131 | 296 | 296 | 263 (244 / 19) | 52 | 127 | 0 | 8 |
| area invalidation | 30 | 30 | 30 | 30 | 30 (30 / 0) | 24 | 0 | 0 | 0 |
| generic area crossings and touches (4 kinds) | 2,944 | 722 | 5,274 | 0 | 0 (log only) | 0 | 0 | 0 | 0 |

Every generic observation is in the log (5,274 kept). A superseded or invalidated event counts as an outcome, not a delivery.
- **High-priority accounting: 330 events, 322 delivered, 8 not delivered, 0 unaccounted (100% accounted).** The 8 are all Fakey candidates invalidated within one or two bars before any review or wake; each carries its reason and is retrievable (`high_priority_not_delivered` in the artifact). Delivery wait of high-priority events: median 15, maximum 75 in-session minutes. Fewer Fakey candidates were delivered than before (292 against 300) because withdrawn invalidated candidates are no longer pushed; if the owner prefers they be pushed with an invalidated label, that is a one-line change.
- **Wake-budget exhaustion:** 19 wakes used the 40-call cap, then 163 wake opportunities were blocked by budget (recorded in the journal as `wake_skipped`); events still reached the scheduled reviews, and the blocked marker is recorded on events that expired unseen.
- Tests (`atie/tests/test_event_delivery_priority.py`, 22): class order; log-only retrievable; held symbol promotion; 12 simultaneous high-priority events over a batch of 8 (none lost, all delivered at the next opportunity, maximum wait 30 minutes); per-symbol cap; queue saturation by low-class events (every Fakey survives) and by high-priority events alone (loss named, accounted); burst of 8 delivered at the next hourly review; supersession; freshness not infinite; capacity-skip reason carried to expiry; invalidation and its label under a blocked wake; session-boundary delivery (75 minutes old at the next session's review) and a two-session-old event historical; wake-budget exhaustion; exact close-out accounting; two in-loop runs. `test_target_evidence.py` (11).
- Full suites: 154 ATIE and knowledge tests, 393 core, runtime (4 skipped) and 40 practice tests pass.

## 4. What this does not show
Synthetic bars only. The tested capacity is: a batch of 8 per review or wake, one review roughly every hour, 240 in-session minutes of freshness. Within it, up to 8 simultaneous high-priority events are delivered at the next review and 12 within two reviews. More than 8 per hour of high-priority events for longer than the freshness window would be lost, and each loss would be recorded with its reason. No guarantee of delivery in real markets is made. The scripted agent examines only the first event, so `delivered_not_investigated` is large by construction: delivery is not use or understanding.
