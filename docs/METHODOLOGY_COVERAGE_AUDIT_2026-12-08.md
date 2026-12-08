---
tags: [tradinglab, methodology, coverage, roadmap]
date: 2026-12-08
status: AUDIT of documents and code; no experiment, no model call, no external lookup; $0.00; V1 unchanged
---
# Methodology coverage audit and research roadmap (`D-129`)

## Bottom line
- The teaching material holds far more than V1 reads. Of 77 concepts listed here, **9 are in V1**, 21 are partial, 21 exist only outside V1 (practice engine or helpers) and 26 are not implemented.
- V1 reads **one buyer zone, one seller zone type and one entry pattern**. It reads **no volume**, although the course is built on candles and volume («الفوليوم مفتاح الحقيقة»).
- **No concept has component-level evidence that it makes money.** Earlier runs tested bundles on data that is now used up.
- Wider coverage means more candidates. It does not mean better results: the broader practice engine found "a buyer zone" on 80% of stock-days and a signal on 70% (round 3 diagnosis).
- **Recommended next:** the volume candle and zone location first, then exit and stop handling on fixed entries. All of it as proposals; nothing is authorized to run.

## ملخص بالعربية
- النسخة الأولى (V1) تقرأ منطقة مشتري واحدة (القمة المخترقة)، ومنطقة بائع واحدة (القمم السابقة)، ونموذجاً واحداً (الفيكي)، ولا تقرأ الفوليوم.
- في مادة الأستاذ سبع مناطق مشتري، ومناطق بائع متعددة، ونماذج إيجابية وسلبية كثيرة، و«تحقق الإيجابية أو انتفاء السلبية»، و«النظرة الشمولية»، وإدارة الصفقة، وتصميم الشاشة للرصد.
- لا يوجد دليل على أن أي جزء منها مربح عندنا. الأولوية المقترحة: شمعة الكميات وموقع المنطقة، ثم الوقف والخروج، ثم النماذج الأخرى واحداً واحداً. ولا يبدأ أي اختبار إلا بتصريح جديد.

## How to read this
- **Attribution:** **AA** = Abu Abdullah (lessons or their own messages). **CB** = course B, a different teacher. **Mod** = a community member, never a mandatory rule (`D-121`). **E** = TradingLab engineering.
- **Confidence** is about whether the source says it, not whether it works. High = spoken in a transcribed lesson or repeated in their messages. Medium = one message, a slide without audio, or incomplete.
- **References:** `L1`-`L5` = the owner-supplied transcript of lessons 1 to 5. `CVR` = `docs/CANDLES_VOLUME_RULES.md`. `g#N` = practice-group message, read through the holdout guard.
- **Implementation:** V1 = `core/deterministic_engine.py` plus `core/structural_trend.py`. PR = `practice/engine.py` (rounds 1 to 3, not active). HP = helpers in `runtime/` and `core/perception.py` that observe or detect and decide nothing.
- **Observable:** O1 = computable from candles as stated. O2 = computable only after fixing a number or rule the teacher did not give (an engineering assumption). O3 = needs data we do not hold. O4 = judgement.
- **AI interpretation** names the judgement code cannot make. AI chart judgement is not validated here (B001 rule recognition 5.6%; pilots A01 and A02 FAILED), so a "yes" is a cost and a risk, not a solution.
- **Evidence:** R1, R3 = practice rounds. "None isolated" = it ran only inside a bundle, or never.

## Coverage summary
The level is my classification from reading the code, not a test result.

| Category | Concepts | In V1 | Partial | Practice engine only | Helper or observation only | Not implemented |
|---|---|---|---|---|---|---|
| 1. Buyer zones — مناطق المشتري | 10 | 1 | 2 | 5 | 0 | 2 |
| 2. Seller zones — مناطق البائع | 8 | 1 | 1 | 2 | 2 | 2 |
| 3. Bullish entry patterns — النماذج الإيجابية | 14 | 1 | 2 | 8 | 0 | 3 |
| 4. Bearish and contradictory evidence — الأدلة المعاكسة | 9 | 0 | 2 | 1 | 3 | 3 |
| 5. Structural market context — السياق | 7 | 2 | 4 | 0 | 0 | 1 |
| 6. Volume and liquidity — الفوليوم والسيولة | 6 | 0 | 3 | 0 | 0 | 3 |
| 7. Entry and exit — الدخول والخروج | 11 | 4 | 4 | 0 | 0 | 3 |
| 8. Position management — إدارة الصفقة والمحفظة | 6 | 0 | 1 | 0 | 0 | 5 |
| 9. Market surveillance — الرصد | 6 | 0 | 2 | 0 | 0 | 4 |
| **Total** | **77** | **9** | **21** | **16** | **5** | **26** |

## 1. Buyer zones — مناطق المشتري

**Source and implementation**

| ID | Concept | Reference | Attribution, confidence | Existing implementation | Missing |
|---|---|---|---|---|---|
| BZ1 | Uptrend المسار الصاعد (zone 1, the backbone) | L1 | AA, high | V1: D-117 structural trend gate. PR: `trend()`; no uptrend zone | An uptrend used as a place to buy (line or last swing structure) |
| BZ2 | Prior low, rise then return القاع السابق | L1 | AA, high | PR `prior_low`; HP swing lows | V1 does not read it |
| BZ3 | Volume candle zone: close above it, or return after a rise شمعة الكميات | L1, L4 | AA, high | PR `volume_candle`, `close_above_volume`; HP volume origins with close history | V1 reads no volume |
| BZ4 | Prominent buying candle, low to close الشمعة الشرائية البارزة | L1 | AA, high | PR `buying_candle`; HP large-change origins | V1 |
| BZ5 | Broken top retested القمة المخترقة | L1 | AA, high | V1 `detect_broken_high_buyer_zones`; PR `broken_high` | Departure size; reclaim after loss |
| BZ6 | Breached long selling candle انتفاء السلبية / مصيدة سعرية | L1 | AA, high | PR `broken_selling`; HP regain history | V1 |
| BZ7 | Fibonacci 50 / 61.8 | L1 | AA, high that it is taught | PR `fib` (8% minimum move) | Anchor selection |
| BZ8 | Opposite and current zone views المنطقة المقابلة / الحالية | L1 | AA, high | Registry only; V1 effectively reads the opposite view | Current-zone view (positivity forming where price is) |
| BZ9 | Inside a higher-timeframe volume candle: low is support, high resistance | L4 | AA, high | Registry `volume.range` only | All of it |
| BZ10 | Zone drawing and grading (fresh, 2x exit, under 6 candles) | CVR §2.3-2.5 | CB (course B), not AA | None | All |

**Testability**

| ID | Observable | AI interpretation needed for | Open ambiguity | Existing evidence |
|---|---|---|---|---|
| BZ1 | O2 | Choosing meaningful swings | Swing width; which line; how it interacts with other zones | R1: coded daily uptrend did worst (47 trades, -0.26R); subgroup of a bundle, not a test |
| BZ2 | O2 | Which lows matter | Pivot width; how large a rise | None isolated |
| BZ3 | O2 | Judging «عالي» by eye | Lookback (he judges by eye; some use 10 or 20); gap candles | None isolated |
| BZ4 | O2 | "Prominent" | 3% daily means different things by stock; which candle is prominent | None isolated |
| BZ5 | O2 | Significance of the top | Pivot width; freshness; zone width | V1: 2 eligible of 1,479 patterns; V2 variants inconclusive |
| BZ6 | O2 | "Long" candle | Size of the candle | None isolated |
| BZ7 | O2 with a parameter; anchor O4 | Choosing the swing | Which swing to anchor | None isolated |
| BZ8 | O2 | Relating the two views | Whether the current view alone permits a pattern | None |
| BZ9 | O2 | Little | Which volume candle when several overlap | None |
| BZ10 | O2 | Base-candle choice | Whether AA's method accepts it | None |

## 2. Seller zones — مناطق البائع

**Source and implementation**

| ID | Concept | Reference | Attribution, confidence | Existing implementation | Missing |
|---|---|---|---|---|---|
| SZ1 | Downtrend المسار الهابط (caution, not absolute) | L2 | AA, high | V1: D-117 gate and legacy down gate | Counter-trend exception through a confirmed pattern |
| SZ2 | Prior top القمم السابقة (متعلقين) | L2; g#4222 | AA, high | V1 `detect_unbroken_seller_zones`; PR `prior_high` | Significance beyond a one-candle pivot |
| SZ3 | Volume candle after a rise, then close below | L2, L4 | AA, high | HP `volume_evidence`, volume origins | Not a veto or exit anywhere |
| SZ4 | Long upper wick on volume, then close below | L2 | AA, high | None | All |
| SZ5 | Broken prominent buying candle انتفاء الإيجابية | L2 | AA, high | HP `close_below_buy` | Not used as opposition |
| SZ6 | Prominent selling candle returned to | L2 | AA, high | PR `selling_candle` | V1 |
| SZ7 | Broken bottom retested القاع المكسور | L2 | AA, high | PR `broken_low` | V1 |
| SZ8 | Big moving average or supply zone ahead | L1 zone 1; g#25237 | AA, medium (average length for daily not stated) | None for daily average | Moving-average opposition |

**Testability**

| ID | Observable | AI interpretation needed for | Open ambiguity | Existing evidence |
|---|---|---|---|---|
| SZ1 | O2 | Meaningful swings | When a downtrend stock is still allowed | R1: coded downtrends did best (46 trades, +0.72R), same caveat as BZ1 |
| SZ2 | O2 | Which tops hold trapped buyers | Significance; the 2R clearance is engineering | R1: entries inside seller zones did not do worse; V2 seller widths inconclusive |
| SZ3 | O2 | "After a rise" | Rise size; volume level | None |
| SZ4 | O2 | "Long" wick | Wick ratio | None |
| SZ5 | O2 | "Prominent" | Size | None |
| SZ6 | O2 | "Prominent" | Size by stock | None isolated |
| SZ7 | O2 | Which bottoms | Pivot width | None isolated |
| SZ8 | O2 | None for the average | Which average and frame | None |

## 3. Bullish entry patterns — النماذج الإيجابية

**Source and implementation**

| ID | Concept | Reference | Attribution, confidence | Existing implementation | Missing |
|---|---|---|---|---|---|
| P1 | Retest after breakout تبادل الأدوار | CVR §3.1 slide 1 | AA slide, medium (audio absent) | None as a trigger | All |
| P2 | False break of a low الكسر الوهمي | CVR §3.1 slide 2 | AA, medium | PR `false_break`; HP `detect_false_breaks` | V1 |
| P3 | Close above a selling candle | slide 3 | AA, medium | PR `above_selling`; HP `close_above_sell` | V1 |
| P4 | Close above a volume candle | CVR §3.1 slide 4; L4; g#25221-25222 | AA, high | PR `above_volume` (non-green reference only) | Green reference candles; V1 |
| P5 | Spinning top then close above المغزل | slide 5 | AA slide, medium | None | All |
| P6 | Inside bar الأنسايد بار | L3 | AA, high | PR `inside`; HP `mother_sequences` | V1 |
| P7 | Bullish engulfing الابتلاعية الشرائية (complete at its close) | L3; g#2296, g#4353 | AA, high | PR `engulf`; HP `engulf` | V1 |
| P8 | Failed bearish engulfing | L3 | AA, high | PR `failed_bear_engulf` | V1 |
| P9 | Pin bar البين بار | L3 | AA, high | PR `pin` | V1 |
| P10 | Broken buying candle, then close above | L3 | AA, high | PR `broken_buying`; HP `broken_buy` | V1 |
| P11 | Fakey الفيكي | L3; g#2263 | AA, high | V1 `scan_bullish_fakey_at`; PR; HP all mothers | Cross-session and three-candle forms are open |
| P12 | Doji in a buyer zone then close above | L3 discussion | AA, medium | Registry only | All |
| P13 | Positive RSI divergence (supporting only للاستئناس) | L3; g#24328 | AA, high | HP `rsi` | Divergence detector |
| P14 | Confluence النظرة الشمولية (more reasons at one place) | L3 note 3; g#25237 | AA, high (called the most important point) | PR counts patterns plus zones | Counting distinct reasons, not overlapping labels |

**Testability**

| ID | Observable | AI interpretation needed for | Open ambiguity | Existing evidence |
|---|---|---|---|---|
| P1 | O2 | What counts as holding | Confirmation candle | None |
| P2 | O1 given the prior low | Choosing the low | Which low | None isolated |
| P3 | O1 (1% on 15m) | None | 1% default outside Saudi | None isolated |
| P4 | O2 | Volume judgement | Lookback | None isolated |
| P5 | O2 | Shape | Body and wick ratios | None |
| P6 | O1 | None | Retest or immediate entry | None isolated |
| P7 | O1 | None | Body-only quality | None isolated |
| P8 | O1 | None | None material | None isolated |
| P9 | O2 | Shape | Wick ratio | None isolated |
| P10 | O1 (1% on 15m) | None | Wide stops | None isolated |
| P11 | O1 | Choosing the mother | Mother selection, length, sessions | V2-01: nothing shown profitable; pattern-only 979 trades -0.20R |
| P12 | O2 | Shape | Body ratio | None |
| P13 | O2 | Which two bottoms | How close the bottoms; closes or wicks | None |
| P14 | O4 | Judging distinct reasons | What counts as separate | R1: coded count did not help; the measure was judged wrong, not his principle |

## 4. Bearish and contradictory evidence — الأدلة المعاكسة

**Source and implementation**

| ID | Concept | Reference | Attribution, confidence | Existing implementation | Missing |
|---|---|---|---|---|---|
| N1 | False breakout of a top, close below breaking candle | L2 | AA, high | HP `false_breakout` | Not an exit or veto |
| N2 | Negative divergence | L2; g#22444 | AA, high | None | All |
| N3 | Shooting star | L2 | AA, high | Registry only | All |
| N4 | Bearish engulfing (decision at its close) | L2; g#25127 | AA, high | PR `bearish_exit_at` | V1 has no exit signal |
| N5 | Doji at a seller zone then close below | L2 | AA, high | Registry only | All |
| N6 | Broken 15m buying candle (1% or more) | L2 | AA, high | HP `close_below_buy` | Not an exit |
| N7 | Close below a volume candle (news gap-up: body low) | L2, L4 | AA, high | HP close history of volume origins | Not an exit |
| N8 | Four negative candles (3% fall; gap-up reversal; engulfing; below volume candle) | L2 | AA, high | HP change labels | As a set |
| N9 | Do not buy into tops; skip engulfing under negative divergence or supply | g#3686, g#3980, g#22441-22445 | AA, high | V1 seller gates | Divergence side |

**Testability**

| ID | Observable | AI interpretation needed for | Open ambiguity | Existing evidence |
|---|---|---|---|---|
| N1 | O1 given the top | Choosing the top | Which top | None |
| N2 | O2 | Which tops | Closeness of tops | None |
| N3 | O2 | Shape | Wick ratio | One B001 case examined; no outcome evidence |
| N4 | O1 | None | "At the highs" | None isolated |
| N5 | O2 | Shape | Body ratio | None |
| N6 | O1 | None | 1% outside Saudi | None |
| N7 | O2 | Volume judgement | Lookback; gap case | None |
| N8 | O1 except volume | Little | Thresholds by stock | None |
| N9 | O2 | Weighing evidence | How near is "into" | See SZ2 |

## 5. Structural market context — السياق

**Source and implementation**

| ID | Concept | Reference | Attribution, confidence | Existing implementation | Missing |
|---|---|---|---|---|---|
| C1 | Two timeframes: higher says where, lower says when | L1; g#364 | AA, high | V1 daily and 60m with 15m | Weekly view in V1 (PR has it) |
| C2 | Trend of higher frames | L1, L2 | AA principle; D-116/117 definition is engineering plus owner ruling | V1 structural gate | Nothing coded beyond k=1 |
| C3 | Market quality: traded value against recent days | g#24328, g#3872, g#6001 | AA, high (SAR 1bn is Saudi) | None | All |
| C4 | Stock choice: speculative momentum stocks | g#24328 | AA, high | Round 3 universe screen (engineering) | A frozen definition of "speculative" |
| C5 | Above the 200 average on 15m | g#25237 | AA, medium (one message) | Forward method B4 (draft) | Not in V1 or PR |
| C6 | News and results | L3; g#7445, g#4765, g#3221 | AA, medium; broad and narrow readings | V2 research arithmetic only | Point-in-time calendar |
| C7 | Raise the timeframe if you cannot watch; long only is Saudi | L1 | AA, high | Long only by choice | Sell side outside Saudi |

**Testability**

| ID | Observable | AI interpretation needed for | Open ambiguity | Existing evidence |
|---|---|---|---|---|
| C1 | O1 | None | Which higher frames are mandatory | None isolated |
| C2 | O2 | Meaningful swings | Required frames | Trend study and V2: eligibility very sensitive; no profit shown |
| C3 | O2 with index data (SPY held for round 3) | Little | US equivalent measure | None |
| C4 | O2 | Little | Float, price, volatility measures | R3 gated runs: -0.20R to -0.24R, ranges include zero |
| C5 | O1 | None | Mandatory or preferred | None isolated |
| C6 | O3 (calendar and news not held live) | Reading news | Scope of the overnight practice | D-128: restriction changes C5/C6 figures; ranges include zero |
| C7 | O1 | None | Whether to test sell side | None |

## 6. Volume and liquidity — الفوليوم والسيولة

**Source and implementation**

| ID | Concept | Reference | Attribution, confidence | Existing implementation | Missing |
|---|---|---|---|---|---|
| V1 | Volume candle definition: higher than previous bars, high and very high only | L4 | AA, high | PR `is_volume_candle`; HP; RT median ratio | One agreed definition (three differ today) |
| V2 | Position of volume: after rise or fall, closed above or not (four cases) | L4 | AA, high | PR covers close above; HP history | The four cases as one classification |
| V3 | Cause of volume: what support or resistance it met | L4 | AA, high | Registry only | All |
| V4 | Ignore auction and private-deal volume | L3; g#1175, g#9441 | AA, high | PR drops auction bars; opening print rule is engineering | Private deals (US block prints) |
| V5 | Net liquidity spikes and traded value (supplementary) | L5; g#3553, g#3556, g#5169 | AA, high that it is supplementary | None | All |
| V6 | Market depth and tape | L5; g#3868 | AA shows them and distrusts depth | None | All |

**Testability**

| ID | Observable | AI interpretation needed for | Open ambiguity | Existing evidence |
|---|---|---|---|---|
| V1 | O2 | He judges by eye | Lookback and level | None isolated |
| V2 | O2 | "After a rise or fall" | Window for the prior move | None |
| V3 | O4 | Yes: relating levels | Which level counts | None |
| V4 | O1 auction; O3 block prints | None | US opening and closing prints | None |
| V5 | O3 (trade-side data not held) | Little | Thresholds | None |
| V6 | O3 | Yes | How used at all | None |

## 7. Entry and exit — الدخول والخروج

**Source and implementation**

| ID | Concept | Reference | Attribution, confidence | Existing implementation | Missing |
|---|---|---|---|---|---|
| E1 | No entry without a completed pattern; zones alone are not entries | L3 note 1; g#4222 | AA, high | V1, PR | - |
| E2 | Decide on the close; engulfing at its own close | L3; g#2296 | AA, high | V1 closed bars | - |
| E3 | Immediate, retest or split entry (trader's choice) | L3; g#1207, g#3487, g#20469 | AA, high | Next open only | Retest and split |
| E4 | Stop: lowest point between pattern line and confirming close | L3; g#2137 | AA, high | V1 | - |
| E5 | Stop acts on a close below, not a touch | g#25823, g#25826, g#4218 | AA, high | PR v3 and forward draft; V2 uses touch | Not in V1 execution |
| E6 | Stop limit 3% (L3) and "no trade over 5%" (L4); more tolerated with management | L3, L4; g#2494 | AA, high; sources differ | V1 3% | 5% and managed exceptions |
| E7 | Target 2 to 3 times the stop, or the next seller zone; sell a tick before | g#4353, g#1573 | AA, high | V1 fixed 2R target | Seller-zone target |
| E8 | Exit on bearish evidence (N1 to N8), early or confirmed by choice | L2; g#25127 | AA, high | PR engulfing only | The other signals |
| E9 | Trail the stop under new positive candles on 5m | g#21970-21981 | AA, medium | None | All |
| E10 | Stop broken with positive divergence: exit at breakeven | g#4039 | AA, medium (one message) | None | All |
| E11 | Time stop of 3 days | g#10822 | Mod, never mandatory | Engineering holds of 3 or 10 sessions | - |

**Testability**

| ID | Observable | AI interpretation needed for | Open ambiguity | Existing evidence |
|---|---|---|---|---|
| E1 | O1 | None | None | - |
| E2 | O1 | None | Next-open fill is engineering | - |
| E3 | O1 once a policy is fixed | Choosing per case | His choice is discretionary | None |
| E4 | O1 | None | Per-pattern differences | - |
| E5 | O1 | None | Which frame; gap handling | R3 diagnosis (spent data): 14 of 90 touch stops later reached 2R; close stops lost up to -6.2R |
| E6 | O1 | None | 3% or 5%, and by stock | R3: 3% excluded 10 of 23 discretionary passes |
| E7 | O2 | Which zone is the target | 2R or zone first | None isolated |
| E8 | O1 to O2 | Choosing early or confirmed | His choice is discretionary | None isolated |
| E9 | O2 | Which candle | Rule not fully stated | None |
| E10 | O2 | Divergence | Scope | None |
| E11 | O1 | None | Not a teacher rule | - |

## 8. Position management — إدارة الصفقة والمحفظة

**Source and implementation**

| ID | Concept | Reference | Attribution, confidence | Existing implementation | Missing |
|---|---|---|---|---|---|
| M1 | Quality comes from management, not the pattern | L1 | AA, high (principle) | None; the older matrix's "coded" is overstated | A defined management policy |
| M2 | Never all in at once; split into batches | g#314, g#1607, g#2643, g#5582 | AA, high | None | Entry and exit batches |
| M3 | Smaller size or wait under market pressure or doubtful confirmation | g#3296, g#6658 | AA, high | None | All |
| M4 | Emotion, trade and portfolio management | L5; g#2298 | AA states the need; gives no rules | PTDP and risk policy are project controls | Teacher rules do not exist in this material |
| M5 | Per-trade risk sizing, drawdown halt, position limits | docs/RISK_POLICY.md | E and owner rule, not AA | PTDP gate | - |
| M6 | Partial profit taking; about three stocks | g#18207-18227; risk notes | Mod | None | - |

**Testability**

| ID | Observable | AI interpretation needed for | Open ambiguity | Existing evidence |
|---|---|---|---|---|
| M1 | O4 | Yes | He says management is outside this course (L5) | None |
| M2 | O1 once fixed | Little | Number and size of batches | None |
| M3 | O2 | Judging "doubtful" | Measure of pressure | None |
| M4 | O4 | - | No source | None |
| M5 | O1 | None | - | Tested as code only |
| M6 | O1 | None | Not a teacher rule | None |

## 9. Market surveillance — الرصد

**Source and implementation**

| ID | Concept | Reference | Attribution, confidence | Existing implementation | Missing |
|---|---|---|---|---|---|
| S1 | Study top gainers for entries and losers for exits | L5; g#461, g#2121, g#5464 | AA, high | R3 top-gainer gate; forward draft | Losers side |
| S2 | Test a strategy by whether it flagged the top gainers | g#21784 | AA, medium (one message) | R3 fidelity measure | Not a standing test |
| S3 | Intraday radar of new highs, then confirm on the higher frame | L5; g#4824, g#5251 | AA, high | None (full radar not authorized) | All |
| S4 | Screen layout: frames, ranges, averages, lists | L5 | AA, high | Registry `scanner.workflow` | Not needed as code |
| S5 | Price alerts at planned levels | g#3599, g#6690, g#25549 | AA, high | None | All |
| S6 | Free float and index impact columns | L5 | AA, medium (shown, use not explained) | None | All |

**Testability**

| ID | Observable | AI interpretation needed for | Open ambiguity | Existing evidence |
|---|---|---|---|---|
| S1 | O1 | Reading why each moved | Time of day and universe | R3: the day's top gainer fell a median 2.0% from 10:00 to close |
| S2 | O1 | None | How early counts | R3: top gainer flagged before noon 5 and 6 of 65 sessions |
| S3 | O1 | Little | Filters | None |
| S4 | O1 | None | Live second part not transcribed | None |
| S5 | O1 | Choosing levels | - | None |
| S6 | O3 | - | How used | None |
## Corrections found while auditing
- `registries/methodology_coverage_matrix.json` reports 30 of 40 concepts as "coded". "Coded" there does not mean V1 or a working policy (for example `method.management` has no management code). Read this audit for coverage; the matrix is left unchanged.
- `CVR` §7 says lessons 4 and 5 are missing and that lesson 5 has no trading rules. The transcript now covers lessons 4 and 5, and lesson 5 describes their surveillance method. A dated note was added there.
- `CVR` §3 says the teacher used the bullish doji in `g#4353`. That message describes a bullish engulfing, not a doji. The doji rests on the lesson 3 discussion only.
- Three different volume-candle definitions exist in code (practice engine, perception, runtime median ratio).
- Two sources give different stop limits (3% in lesson 3, 5% in lesson 4). Not resolved here.

## Not available in the material
Spoken audio for lesson 3 slides 1 to 5, the later discussion videos, the live part of lesson 5, course B's long lessons, and any teacher rules for emotion, trade and portfolio management (they say it is outside this course). Numbers for "high volume", candle shapes and "prominent" are not given.

## Research prioritisation
Scores are my engineering judgement, 1 (low) to 3 (high). Fidelity = how central and clearly sourced. Coverage = how many new situations it would let the system see. Reliability = how well code can detect it. Testability = whether enough independent cases and a fair control exist.

| Rank | Component | Fidelity | Coverage | Reliability | Testability | Why here |
|---|---|---|---|---|---|---|
| 1 | **Volume candle** (V1, V2, BZ3, P4, N7) | 3 | 3 | 2 | 3 | Central to the course, absent from V1, many events, one parameter to settle |
| 2 | **Zone location**: does a buyer zone differ from an ordinary price? (BZ2 to BZ6) | 3 | 3 | 2 | 3 | Everything else sits on it. Past coded zones were too broad to discriminate |
| 3 | **Stop and exit handling** (E5, E7, E8, N4, N6, N7) | 3 | 1 | 3 | 3 | "Quality comes from management". Paired comparison on identical entries |
| 4 | **Other entry patterns**, one at a time (P2, P3, P7, P8, P10, P6) | 3 | 3 | 3 | 2 | Cleanly defined. Many tests raise the chance of a lucky result |
| 5 | **Stock selection and market quality** (C3, C4, C5, S1, S2) | 3 | 2 | 2 | 2 | Changes what the percentages mean. A top-gainer list alone showed no gain |
| 6 | **Confluence** النظرة الشمولية (P14) | 3 | 1 | 1 | 1 | The teacher's key point, but it needs ranks 1 to 4 and a rule for "distinct reasons" |
| later | Divergence, Fibonacci, candle shapes (P5, P9, P12, P13, N2, N3, N5, BZ7) | 2 | 2 | 1 | 2 | Undefined numbers or anchors; divergence is supporting only |
| not now | Net liquidity, depth, radar (V5, V6, S3, S6) | 2 | 2 | 1 | 1 | Data not held; full radar not authorized |
| exclude | CB grading, Mod strategies (BZ10, E11, M6) | - | - | - | - | Not the teacher's rules. Only as labelled comparisons if you ask |

## Proposed roadmap (not authorized, no strategy)
Each stage needs your approval and ends with a stop or continue decision.

> **Correction 2026-12-08 (`D-130`):** Stage 1 cannot be done numerically. The teacher's examples are mostly Saudi shares and no Saudi price data is held. See `docs/VOLUME_LOCATION_RESEARCH_SPEC_2026-12-08.md`.

| Stage | Question | What would be done | Stop if |
|---|---|---|---|
| 0. Definitions | What exactly will be measured? | Fix one volume-candle definition, zone boundaries and the stock universe in writing, with every number marked as engineering. No outcomes | You do not accept the definitions |
| 1. Fidelity | Does code see what the teacher marks? | Compare detections with their own posted chart examples that are not held out. No profit figures | Code disagrees with their examples often |
| 2. Census | How often, and how much do concepts overlap? | Counts only, outcome-blind: events per stock-day, overlap, sensitivity to each number | A concept fires almost everywhere or almost never |
| 3. Location | Is a volume or zone location better than a matched ordinary price? | One common trigger and execution, matched controls, pre-registered measure, new data | No difference from the controls after costs |
| 4. Exits | Do their stop and exit rules change outcomes? | Same entries (including matched random ones) under touch stop, close stop, bearish-signal exit, seller-zone target | No improvement that survives costs and large close-stop losses |
| 5. Patterns | Does any pattern add to location alone? | One pattern at a time at surviving locations, correction for multiple tests | No pattern adds anything |
| 6. Combination | Only if 3 to 5 survive | Confluence, then a frozen candidate for forward paper testing under PTDP, with separate authorization | Forward result fails |

**Before any stage with profit figures**
- **New data.** The development stocks and dates are used up. A result on them cannot support anything. Stages 3 to 6 need unexposed data or forward sessions, which you must authorize.
- **Sample size.** Rough guide, assuming a standard deviation of 1.4R and independent trades: detecting a true +0.2R per trade (two-sided 5%, 80% power) takes about **385 trades**. Trades on the same day move together, so the real need is higher.
- **Controls.** Matched random entries with the same stop and target, costs included, and the rule that a range containing zero is not support.

## Decisions that would be yours
1. Is the volume-candle and location work (ranks 1 and 2) the next study?
2. Which volume definition to start with: higher than the previous 10 candles, the previous 20, or both reported side by side? The teacher judges by eye.
3. Should new unexposed data be set aside now, before any definition is tried on it?
