# TradingLab — Compact V1 Knowledge & Corrective Decision Guide (`<= 3 KB`)

> **Use:** Read this compact packet instead of scanning `CANDLES_VOLUME_RULES.md` (`69.8 KB`) or full `COURSE_RULE_REGISTRY_V08.json`. Every citation below points to verified rules in [CANDLES_VOLUME_RULES.md](CANDLES_VOLUME_RULES.md).

## 1. Decision Precedence: `ABSTAIN` vs `NO_TRADE` vs `ENTER`
1. **`ABSTAIN`** — *Missing or Uninterpretable Evidence:*
   - `<10` daily bars AND `<10` 60m bars (`insufficient_htf_history`), OR no closed LTF candle at cutoff (`no_closed_ltf_bar_at_cutoff`), OR genuine data-feed discontinuity preventing zone/pattern verification.
   - Extreme single-candle buyer zone width (`> 8.0%`) **when NO clear hard disqualifier is present** (do **not** silently coerce an `ABSTAIN`-grade ambiguity into `NO_TRADE` or invent a hard width cap).
2. **`NO_TRADE`** — *Sufficient Evidence + Established Hard Disqualifier (`reject` in replay):*
   - No broken-high buyer zone touched **strictly by the LTF pattern candles AFTER `broken_at`**, OR `confirm_close < buyer_zone.lo` (`CONFIRM_CLOSE_BELOW_BUYER_ZONE`). *(Wick sweep `< bz.lo` IS allowed if `confirm_close >= bz.lo`; `CVR#L451,498`.)*
   - `pattern_stop_pct > 3.0%` (`mother_high` denominator, `CVR#L198`) **OR** `entry_stop_pct > 3.0%` (`confirm_close` denominator, V1 risk control).
   - Established HTF downtrend on daily or 60m (see §3), entry inside an unbroken seller zone, conflicting unbroken seller zone inside `[bz.lo, bz.hi]`, OR nearest unbroken seller overhead `< 2.0R` (`R = entry - observed_low`).
3. **`ENTER`** — *All Mandatory Gates Satisfied (`candidate` + `PTDP` in replay):*
   - Valid intact `broken_high` zone (`broken_at` closed above high, departed, unbreached on close), LTF pattern (`pattern.fakey`) inside the zone post-breakout, `confirm_close >= bz.lo`, `stop <= 3.0%`, `>= 2.0R` to nearest unbroken seller above, no established HTF downtrend, HTF structure not insufficient/undetermined, no overlapping seller zone.

## 2. Critical Chronology & Methodology Calibrations (Post-A01 Corrections)
- **Temporal Chronology (`CVR#L21-23,93,159`):** Resistance becomes `broken_high` ONLY at `broken_at` close. LTF candles *before* `broken_at` or *outside* the pattern sequence (`observed_low > bz.hi`) do **NOT** qualify a pattern as "inside the zone".
- **Zone = Permission, Pattern = Trigger (`CVR#L97,181,194`):** Broken highs, `uptrend`, and `divergence` are supportive context, never standalone entries. Wait for a completed LTF trigger (`pattern.fakey`: mother -> immediate inside child strictly inside mother `[l, h]` -> mother low broken -> close **strictly above** `mother_high`).
- **Mixed or sideways HTF blocks ENTER in V1 (owner restriction `D-117`, not teacher-certified):** mixed structural evidence is UNDETERMINED. The teacher does mention breakouts after a sideways range («بعد مسار هابط أو مسار عرضي», `CVR#L79,91`); that setup and downtrend reversals are future research, not V1 entries.
- **Avoid Hyper-Conservative `NO_TRADE` Collapse (`CVR#L174,200`):**
  - Do **NOT** reject a qualified setup merely for a tight marginal close (`confirm_close > mother_high` by `+$0.01` fulfills «ولا نحجر واسعاً» when `>= 2.0R` overhead clearance holds).
  - Do **NOT** require standout LTF volume (`pattern.fakey` does not require peak volume if zone & R:R gates pass).
  - Do **NOT** invent an HTF zone-age expiry (`CVR#L411`: valid until closed below `bz.lo`), and treat `<= 8%` moderate broken-high zones as valid if LTF pattern stop `<= 3.0%`.

## 3. Trend = confirmed swings, not candles (owner V1 operational definition `D-116`, not teacher-certified)
- Teacher: trend is read from tops and bottoms (المسار الصاعد: قمم وقيعان أعلى؛ المسار الهابط: قمم وقيعان أدنى) — `CVR` §2.1/§2.2 zone 1 (`msg 7`, `msg 26 @2:45`).
- Teacher: «التصحيح في المسار الصاعد إعادة شراء، والارتداد في المسار الهابط فرصة بيع؛ اشترِ دائماً في مناطق المشترين» — English summary in `CVR` line 467, group messages `g#25936, 26354, 26369`.
- Established downtrend = last two confirmed swing highs AND last two confirmed swing lows descending. Declining individual candles are not swing points. A decline after a confirmed higher high, with no confirmed lower high, is a corrective pullback only if upward structure is established. Too few or contradictory swings → INSUFFICIENT/UNDETERMINED → no ENTER.
