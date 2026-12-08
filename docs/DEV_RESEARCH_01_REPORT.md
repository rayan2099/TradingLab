---
tags: [tradinglab, development-run, sonnet, report]
date: 2026-12-08
status: STOPPED EARLY by a runner defect (5 of 9 calls); unscored
---
# Development research run 01: report

Frozen inputs and policy: [DEV_RESEARCH_01_FREEZE.md](DEV_RESEARCH_01_FREEZE.md). Unscored; not a qualification.
No orders, no PTDP use, sealed evaluation session untouched.

## 1. Outcome
- **5 of 9 calls used; only 1 of the 4 planned steps produced decisions** (3 decisions, all NO_TRADE).
- **Cause: my runner, not a stop rule and not a Sonnet analysis error.** In three calls the model sent six chart
  requests and `finish_step` in the same file. The host accepted the finish, closed the step, and the model never saw
  those charts. Revisit after advancing, session b and session c were **not exercised**.
- No stop condition triggered. Every call: served `claude-sonnet-5-5`, no overage, no out-of-scope access reported.
  Preflight: claude.ai login, first-party, Pro plan, extra usage off.
- I did not rerun anything: the plan was frozen and retries were not allowed.
- Fixed offline afterwards: `finish_step` is refused beside a data request, the prompt says so, and a test sends a request
  of the same shape. This fix has **not** been exercised with a model.

## 2. Case-by-case reasoning and evidence
Session a, first cutoff. Every price Sonnet quoted is a printed candle price. It declared no zones and no levels.
The automatic entailment check passed all three, including the points below, so "pass" is not evidence of sound
reasoning. No 15m was seen partly because my two-round design left no round to ask for it after the higher frames.

| Case | Sonnet's reading | Host k=1 reading (daily / 60m) | Assessment |
|---|---|---|---|
| FIG (focal) | daily up; 60m sideways 23.3–26.8; "no completed fakey"; NO_TRADE | up / up; engine saw a fakey (25.27 / 25.02) and rejected it on seller-zone gates | It noted "no 15m data" itself, yet marked the fakey **NOT_MET instead of INSUFFICIENT** and wrote in Arabic that there is no completed fakey. 60m reading disputed |
| SATL | daily downtrend just turning, too few swings; 60m up; NO_TRADE | up / undetermined; no fakey | Opposite reading on both frames; needs independent labels. Same NOT_MET without 15m |
| TE | daily downtrend: lower highs 12.49, 10.9, 6.32 and "lower lows (3.495 then 4.76)"; NO_TRADE | down / undetermined; no fakey | **Ambiguous wording:** 4.76 (13 Aug) is above 3.495 (30 Jul), so it is not a lower low; "bounce" suggests it may have meant the recovery after the low. The lower highs and the down reading agree with the host |

Arabic explanations used the right vocabulary. TE's ends «الارتداد هنا فرصة بيع لا شراء», which echoes a group
member's line that I had wrongly credited to the teacher (corrected, see
[TREND_SENSITIVITY_2026-12-08.md](TREND_SENSITIVITY_2026-12-08.md) §6).

Possible weaknesses (3 decisions from one step: indications, not rates): turns "not examined" into "not met"; loose
wording about swing order. Observed strengths: quotes real prices, stays NO_TRADE when
evidence is thin, writes valid contract-v2 output.

## 3. Investigation coverage
| Session / step | Charts requested | Read | Decisions |
|---|---|---|---|
| a, cutoff 1 | FIG, SATL, TE (daily, 60m) | yes | 3 |
| a, cutoff 2 | FIG, LITE, SATL (daily, 60m) | no (defect) | 0 |
| b | MARA, RMBS, SMR (focal) (daily, 60m) | no (defect) | 0 |
| c | QBTS, RGTI, CMPS (focal) (daily, 60m) | no (defect) | 0 |

Never requested: 15m, 5m, methodology lookups. Two design limits of mine contributed: two rounds per step leaves no
round to go from higher frames down to 15m, and the six-chart cap per request fits only three symbols on two frames.

## 4. Resource consumption
| Call | Seconds | New input | Cache read | Output | Tool calls |
|---|---|---|---|---|---|
| a s0 r0 | 11.6 | 9,878 | 11,153 | 1,348 | 3 |
| a s0 r1 | 29.4 | 38,463 | 41,148 | 4,380 | 10 |
| a s1 r0 | 8.7 | 8,514 | 13,115 | 1,004 | 3 |
| b s0 r0 | 10.5 | 8,296 | 12,668 | 1,221 | 3 |
| c s0 r0 | 9.3 | 8,218 | 12,673 | 1,071 | 3 |
| **Total** | 69.5 | **73,369** | **90,757** | **9,024** | 22 |

- New input = 40 uncached + 73,329 cache creation.
- Against the 4,000 target: cumulative output 9,024 (2.3x); the one decision step used 5,728; one call used 4,380.
- Reasoning tokens are **not observable separately**: one thinking block per call, no visible text.
- Repeated generation: 0 max-token recoveries seen. That detector has never met a real truncation.
- Deadline 120 s and cap 16,000 were never approached. Extra external spend: $0.00 as far as the stream and account
  flags show.

## 5. Independent review packet
`TradingLab_review_packet_01.zip` (local only, sha256 `d9ff220d…`), built before the first call: 16 anonymized cases
with causal charts, raw OHLCV, teacher excerpts with references, cutoff, history and missing-data notes. No engine or
model decisions, labels or later prices. Order: ChatGPT answers all cases, the answers are saved and hashed, and only
then compared. Disagreements go to the owner or a qualified expert, or the case is excluded. AI labels are not
teacher-certified. Sonnet decided only 3 of the 16 cases so far.

## 6. Next step (needs the owner)
Re-freeze and use the 4 unused calls on **one case (SMR) with up to 4 rounds**, so the model can go from the higher
frames down to 15m before deciding. The alternative, SMR and CMPS with 2 rounds each, covers two cases but repeats the
shape that left no room for 15m. The compact rules differ from run 01, so results are not pooled with run 01.

## 7. Trend policy
Keep V1 unchanged for now; see [TREND_SENSITIVITY_2026-12-08.md](TREND_SENSITIVITY_2026-12-08.md) §7.

## Correction (2026-12-08, `D-121`)
§5 said the packet contains no later prices. That is true within each case but **false across cases** (`ERR-029`).
Use `TradingLab_Independent_Review.zip` (11 cases) instead. The original zip is unchanged and should not be reviewed
as a whole.
