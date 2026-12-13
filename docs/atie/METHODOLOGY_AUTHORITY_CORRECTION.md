---
type: correction report
task: TL-MAC-001
date: 2026-12-13
authorization: owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuBBRWyfURZrsb1dAVjg8yKp
status: IMPLEMENTED and TESTED offline. UNVERIFIED with a real model. Awaiting owner review; ATIE-003 stays paused.
---
# Methodology authority correction

No paid inference, data fetch, protected-data access, replay or trading. One offline rehearsal ran on already-exposed data with a fake model (USD 0).

## Read this first
Three rules are now **stricter** than before, applied mechanically by the host:
1. A long is refused when D-116 measures the 60m or daily trend as established down, whatever the agent says.
2. A long is refused when the agent states a seller zone within 2R and also marks it absent.
3. The stop must be at or below the pattern's lowest point.

A completed setup is also refused if a later candle closed below its pattern's lowest point (MSG.2482) or below its zone.

**Open decision for the owner:** should an agent's candle-backed challenge of a D-116 downtrend reading override refusal 1? Today it does not; the challenge is only recorded.

## Before and after
| restriction | before (6904841) | after |
|---|---|---|
| buy zone | only zone.broken_high could pass | any of 10, chosen by the agent, verified on candles |
| bullish pattern | only pattern.fakey could pass | any of 10, chosen by the agent, verified on candles |
| zone prices | any numbers | must be real candle prices (or the computed Fibonacci level) |
| pattern claim | 15m close above any stated level | the pattern's own candles, line and requirement |
| a setup that completed and then failed | not checked | refused: a later close below the pattern low or the zone |
| trigger frame | 15m only | 5, 15 or 60m; 5m only where real 5m rows exist |
| zone frame | daily or weekly wording | 5, 15, 60m, daily or weekly, never below the pattern's |
| zone state | the broken-top word was refused by PTDP | computed: fresh, tested or invalidated; breached top and invalidated zone are distinct |
| structure reading that differs from D-116 | a confirmed differing reading blocked the entry | recorded as contradicted, or challenged when it cites candles; does not block by itself |
| downtrend (owner, D-112) | the agent's own zone.downtrend mark | **stricter:** also refused when D-116 measures 60m or daily ESTABLISHED_DOWN |
| seller zone | the agent's own mark | **stricter:** also refused when the agent states a seller zone within 2R and marks it absent |
| stop | within 3% | within 3% **and stricter:** at or below the pattern's lowest point (teacher's stop) |
| 2R, 1% risk, 3 positions, 5% drawdown, long only, PTDP, approval permit | enforced | unchanged |
| target evidence | candle high on 15, 60, daily | also 5m and weekly highs |
| entry with no knowledge lookup | follow-up message could displace it | goes straight to the gates; citations optional |
| proposal record | only what reached the gates | every version written, revised, withdrawn, refused, expired or filled, with reasons |

Methodological qualification and execution eligibility are now two separate fields in the journal record `qualification`. Protective stops still trigger on a touch; the exit record also states whether the bar closed below the pattern's failure point.

The `atie-001` scope text in `runtime/ptdp_protocols.json` was updated to match. PTDP code is unchanged, but what it receives is not: the host now writes the zone's `state`, `timeframe` and `formed` into the report from the verified candles. PTDP therefore no longer sees the agent's own state word (for example the broken-top word). The agent's word and the computed state are both kept in the `qualification` record.

## Regression evidence
- atie suite: 306 before, all passing; after the change 342 pass, including 36 in `atie/tests/test_methodology_authority.py`. Runtime suite 299 (4 skipped) and core suite 393 pass.
- Every one of the 20 tested zone and pattern combinations reaches a PTDP permit and a queued order through the real loop on synthetic candles.
- Refused: invented bounds, unknown candle, never-broken top, invalidated zone, zone not reached, incomplete pattern, each pattern's missing requirement, support-only pattern, malformed shapes, future candles, missing 5m data, stop above the pattern low, stop over 3%, R below 2, unsupported target, downtrend, a setup that failed after completing.
- Also tested: a structure challenge that cites visible candles is recorded (a first version of this never worked and was fixed here), and a stop exit records whether the bar closed below the pattern's failure point.
- Older tests changed on purpose: the mandatory set; a contradicted structure reading no longer blocks (the test now uses a false candle price); gap and drawdown tests hold the structure measure fixed; fixtures now plant a real fakey over a real broken top.
- Ten audit probes repeated (synthetic, follow-ups and target evidence off):

| probe | before | after |
|---|---|---|
| 1 invented zone | accepted | refused (evidence) |
| 2 downtrend, agent says absent | accepted | refused (owner policy) |
| 3 own confirmed structure reading | refused | accepted unless D-116 says down |
| 4 same as hypothesis | accepted | accepted unless D-116 says down |
| 5 own seller zone 0.3R, marked absent | accepted | refused (owner policy) |
| 6 previous-low zone | refused | accepted |
| 7 engulfing pattern | refused | accepted |
| 8 5-minute trigger | refused | accepted with real 5m rows, refused without |
| 9 broken top written as broken-through | refused | accepted when the break is verified |
| 10 R 1.9 | refused | refused |

## Not supported, or still a limit
1. A separate role-reversal or retest trigger and the spinning top: only compilation or slide sources found.
2. The readings listed in the traceability file are engineering choices, not the teacher's numbers. A check can be wrong in either direction.
3. The host verifies that claims are true. It does not judge whether a zone or pattern is a good one, and nothing here shows a real model can choose well.
4. The event monitor still surfaces mostly mother-candle sequences, so discovery may stay biased toward inside and fakey.
5. Reviews and fills stay on 15m boundaries. 5m is evidence and trigger only.
6. zone.prior_high and volume.below remain the agent's own judgement. D-117 (mixed structure blocks entry) is not enforced in ATIE, as before.
7. The downtrend refusal rests on the D-116 engineering classification; an agent challenge is recorded but does not override it. Owner decision if it should.
8. The offline rehearsal's stand-in entry uses made-up levels. Under the new checks it was offered a repair and then withdrawn, so that script no longer reaches PTDP. No entry built on real market candles has reached the gates, PTDP or a fill under the new code; only synthetic candles have.
9. The offline stub in `atie/run_examination.py` (`BreakoutStub`) still writes the old zone and trigger shape and can no longer pass.
