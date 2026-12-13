---
type: audit report (read-only)
status: FINDINGS. No code changed, no paid inference, no data fetch. ATIE-003 preparation is paused.
date: 2026-12-13
asked by: owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuNMVjSRB5UNLiWmQFVvM7UN
code audited: agent code at 6904841
---
# Methodological authority audit

## Short answer
It is **not demonstrated** that the production agent understands and applies Abu Abdullah's method. And even if it did, the current entry contract would let it act on **one zone type, one pattern, on one timeframe**. Those limits are engineering scope, not the teacher's method.

Teacher text is cited by unit id. The original Arabic of every cited unit is copied by script into a private file outside git: `~/TradingLab_Data/methodology_audit/TEACHER_EVIDENCE_APPENDIX.md`.

## Correction to my earlier report
`ATIE_002A_LIVE_002_DIAGNOSTIC.md` says the agent proposed no entry. **That is wrong.** On 2026-12-08 09:45 (call 63) it wrote a META entry: 668.13, stop 651.37, target 700, with its own zone.
- The coverage follow-up I added in `6ae2da5` answered that an entry was proposed with no knowledge request answered (`atie/investigation.py`, `follow_up_text`; `atie/loop.py:305`).
- The agent searched; the results did not fit the input bound; the rounds ran out; it withdrew the entry, believing it could not cite teacher units. Knowledge citations are not in fact mandatory (`atie/contract.py`, `resolve_knowledge`).
- So the entry never reached a gate. Running the gates on it offline, it would have been refused three times over: gross R 1.90 (below 2.0); its target evidence named a 15m "area", which is not allowed; and PTDP rejected the zone state it chose.

## 1. Can the agent identify buyer and seller zones by itself?
**It is allowed to. That it does so correctly is not demonstrated.**
- The zone is free text and numbers in `pretrade.zone` (`atie/loop.py:44`). The host does not compare it with any candle or tool (probe 1: invented bounds accepted).
- The mandatory requirement `zone.broken_high` is satisfied by the agent writing MET. No code checks that a broken top exists (`atie/contract.py:166-180`).
- Its one real proposal drew the zone from the fakey's own mother range on 15m and labelled it daily. That is not a broken top on a higher timeframe, and nothing would have caught it.
- Its written seller judgements lean on the tools' candidate swing points and areas. I found no case where an independent examiner graded a zone it drew.
- The nearest direct measure, the TL-INT-48 sitting, was assessed internally at 37% of available marks, and 5 of 92 marks on the raw-market section. Those marks are not independently ratified.

## 2. Can it challenge what its tools return?
**Mostly yes in code; it has not been seen to.**
- It may mark `zone.downtrend` or `zone.seller` ABSENT whatever the tools say (probes 2 and 5). The host computes no seller clearance in this path.
- **One exception.** If it records a structure reading as `confirmed` that differs from the host's D-116 state, any entry on that symbol is refused (`atie/loop.py:486-490`; probe 3). The same reading marked `hypothesis` passes (probe 4).
- The system prompt tells it to use the host's structure measurements instead of remembering (`atie/loop.py:42`).
- In 73 recorded final replies from the two live runs I found no statement disputing a tool or host label. That search was by wording, so it could miss a quiet disagreement.

## 3. Engineering interpretations that can stop a methodologically valid trade
Each was probed on the real loop with scripted replies (no model). "Refused" means the host blocks the order.

| what blocks | code | teacher's position | who introduced it |
|---|---|---|---|
| `zone.broken_high` must be MET, so no other buy zone can carry an entry (probe 6: refused) | `core/rule_roles.py:33`, `atie/contract.py:30` | a broken top is **one** of several buy zones; previous bottoms, Fibonacci, the positive candles and more also qualify (AAL.L1.004.05, AAL.L2.005.00, MSG.1975) | developer scope (V1 = fakey at broken top). I found no owner decision choosing it; D-129 records the owner saying no further fakey-only optimisation |
| `pattern.fakey` must be MET, so no other pattern can (probe 7: refused) | `core/rule_roles.py:36` | the fakey is one of the buy patterns of lesson 3 (12 listed in `docs/CANDLES_VOLUME_RULES.md:161`, a project compilation) | same developer scope |
| trigger must be 15m (probe 8: refused) | `atie/report.py:84` | 15m preferred, 5m and others allowed with more risk (MSG.4769, MSG.1919, MSG.4257) | developer; narrower than the project's own V1, which allowed 5m |
| buyer zone state `مخترقة` or `ملغاة` refuses a long (probe 9: refused) | `runtime/ptdp.py:494-495`; states listed without meanings in the prompt | his buy zone is literally the **broken** top (AAL.L1.004.05) | developer wording inside the owner-mandated PTDP gate. An agent using his term is refused |
| gross R at least 2.0, at decision and again at the fill (probe 10: refused) | `atie/config.py:27`, `atie/loop.py:509`, `:574` | 2 to 3 times the stop is a speculative aim (MSG.4353); he also describes taking a ~3% or split smaller target (MSG.5666) | **owner** economic policy |
| target must not exceed one cited candle high or area edge, on 15m, 60m or daily only | `atie/target_evidence.py:17-27` | no such form; he uses levels such as a gap top (MSG.5666) | owner asked for market evidence; the form is developer's (weekly cannot be cited) |
| stop at most 3% **from the entry price** | `atie/replay.py:176`, `atie/config.py:21` | 3% is his (MSG.4575, MSG.6111), but he says larger cases are handled another way, not simply dropped (MSG.4575, MSG.2296); measured from the pattern line | 3% teacher; hard refusal and measuring from entry are developer choices, recorded in `docs/METHODOLOGICAL_RECONCILIATION_V1.md` |
| market order at the next 15m open, valid 30 minutes, one per review | `atie/loop.py:561-580` | he allows waiting for a retest or splitting the entry (MSG.1207, MSG.3487) | developer |
| price may differ from plan by at most 0.5R at the fill | `runtime/ptdp.py:60`, `:677` | not found | developer (marked engineering in the file) |
| confirmed structure reading that disagrees with D-116 (probe 3: refused) | `atie/loop.py:486-490` | trend is tops and bottoms; the exact rule is not his | D-116 is **owner-approved** as a V1 definition; blocking through this check is developer |
| follow-up and context bound | `atie/investigation.py`, `atie/loop.py` | none | developer (mine); it cost the one proposal above |

Capital limits also block orders and are risk policy, not method: 1% risk per trade, 3% daily loss, 5% drawdown halt, 3 open positions, long only, no leverage (`atie/config.py:19-26`; the daily 3% is marked engineering).

Not a hard block, but it changes results: the simulator exits on an intrabar **touch** of the stop (`runtime/paper.py:142-147`). He treats the pattern as failed only on a **close** below it, with a further filter for false breaks (MSG.2482, MSG.25823, MSG.4036). This is a documented protective choice.

## 4. Teacher's rules against ours
**Supported by his own words:** no entry without a completed intraday bullish pattern (MSG.1975, MSG.1985); the fakey needs at least one inside candle before the break (MSG.2429); stop at the lowest point between the pattern line and the confirming close (MSG.2137, MSG.2367); failure judged on a close below it (MSG.2482); about 3% as the stop limit (MSG.4575); avoid buying against a seller zone, especially a first visit (MSG.595); seller zones include prior tops and tops of strong selling or volume candles (AAL.L4.014.09).

**His position is softer or different than ours:**
- **Downtrend.** He says a falling trend is not only for selling and a bounce can be traded on a positive sign (AAL.L2.005.01, AAL.L2.005.02). We refuse it. The owner approved that as a V1 restriction and recorded that it is not the teacher's rule (D-112).
- **Seller distance.** He gives no number. The "nearer than 2R" wording is owner policy. It sits in the rule's question text (`core/rule_roles.py:48`); the host does not enforce it here.
- **Zone timeframe.** The prompt asks for daily or weekly zones (`atie/loop.py:44`). He teaches a higher timeframe to qualify the zone; the project compilation says daily or weekly in one place and 1h and higher in another. Unsettled, and not enforced.

**Introduced by developers:** fakey plus broken top as mandatory; 15m only; the zone-state refusal as worded; the target citation form; next-open-only execution; the 0.5R deviation limit; the follow-up and context behaviour.

**The "TEACHER_DERIVED" labels are weaker than they look.** The rule registry cites a pasted compilation and marks each rule `source_interpretation`, not empirically validated (`runtime/evidence_v52.py`). Calling a rule teacher-derived means the idea is his, not that he made it mandatory.

## Probe results (real loop, synthetic bars, scripted replies, target evidence off as in the fixtures)
| # | what the agent wrote | result |
|---|---|---|
| 1 | zone bounds no tool ever reported | accepted |
| 2 | host says established downtrend; agent says ABSENT | accepted |
| 3 | same, plus its own reading marked confirmed | refused |
| 4 | same, marked hypothesis | accepted |
| 5 | seller zone 0.3R above entry, `zone.seller` ABSENT | accepted |
| 6 | previous-low buy zone, broken top NOT_MET | refused |
| 7 | engulfing pattern, fakey NOT_MET | refused |
| 8 | 5m trigger | refused |
| 9 | zone state "broken" | refused |
| 10 | gross R 1.9 | refused |

## What this means for ATIE-003
The screen I used to list 18 setups applies several of the same engineering readings (fakey only, 15m only, every one-bar swing high as a seller, 2R). It cannot be ground truth, and "no case passed" for December 4 to 11 shows only that this screen passed none.

Decisions for the owner, with my recommendation:
1. **Let any buy zone and buy pattern the teacher teaches carry an entry**, named and evidenced by the agent, instead of mandatory fakey plus broken top. Recommended.
2. **Fix the zone-state wording** so a broken top is not refused. Recommended.
3. **Allow 5m triggers**, or state that 15m-only is your own choice.
4. **Downtrend bounces:** keep D-112, or open them. Your earlier decision stands until you change it.
5. **2R and the 3% measurement:** yours to keep; they are your policy and our reading.
6. **Judge understanding by an examiner reading the agent's own zones against his units**, not by the screen.
7. Stop the entry-without-knowledge follow-up from displacing a proposal. Recommended.

## Limits of this audit
- I wrote much of the code under audit, so this is a self-audit and needs independent review.
- Teacher evidence was found by searching the library. Absence of a statement is not proof he never said it.
- Probes show what the host does with a reply, not what a model would write.
