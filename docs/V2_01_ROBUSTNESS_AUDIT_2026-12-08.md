# V2-HYPOTHESIS-01: financial robustness audit (D-127, 2026-12-08)

**Development evidence only, all post hoc. Nothing is promoted. V1 is unchanged. `$0.00`, no model call, no position
or order, no PTDP activation, no sealed data.**

## Bottom line

1. **The positive results of C5 and C6 come from holding overnight.** With a same-day exit, C5 goes from +0.92R to
   -0.01R per trade and C6 from +0.87R to -0.07R. Both ranges include zero.
2. Overnight gaps account for +27.6R of C5's +31.4R net, and +42.6R of C6's +41.7R.
3. **A few sessions carry the original result.** The best 3 sessions give 71% of all gains. Without the best 10 trades
   both are negative. Grouped by session instead of by stock, the 95% range reaches zero or below, so my earlier
   statement that the ranges exclude zero was too strong.
4. **The stress test is repaired.** The primary results are unchanged. C5 stress is +0.66R (the flawed figure was
   +0.37R) and C6 +0.57R (was +0.48R). The 5m baseline is -0.71R (was +0.84R).
5. **No configuration is shown to be profitable.** None should be promoted.
6. **The experiment missed a rule that matters here.** The project's source summaries say the teacher holds nothing
   overnight before an earnings announcement. It was not applied, and mid-July to August is earnings season. How much of
   the gap profit crosses earnings is unknown.

> **Follow-up (D-128):** the rule was stated too broadly here (`ERR-034`). Exact statements and the applied check are in
> `V2_01_FINAL_REPORT_2026-12-08.md`. The text of this audit is otherwise unchanged.

R is the net result divided by the money risked from entry to stop. "ENGINE" is V1 before the D-117 trend rule.
C5 and C6 use a looser trend rule than V1 and are not V1.

## ملخص بالعربية

- النتيجة الموجبة في C5 وC6 مصدرها المبيت: عند الخروج في نفس الجلسة تصبح قرابة الصفر أو سالبة.
- أغلب الأرباح من فجوات الافتتاح ومن عدد قليل من الجلسات والصفقات.
- أُصلح اختبار التكاليف المشددة، ولم تتغير النتائج الأساسية.
- لا توجد أي توليفة ثبتت ربحيتها، ولم يُعتمد أي تغيير.
- في ملخصات المصدر أن الأستاذ لا يبيت بصفقة قبل إعلان الأرباح، وهذا لم يُطبَّق في التجربة، ولا نعرف كم من أرباح الفجوات عبرت إعلانات.

## Methods (fixed before any audit figure was computed)

- Same frozen signals, configurations and 99 stocks. No new configuration, parameter or filter.
- **Reproduction first:** the audit's walk-and-price code must equal the frozen calculator on every trade of the four
  original runs, or the audit stops.
- **Corrected costs:** levels, the 3% check, the R unit and the trade list come from the primary setting. Low-cost and
  stress then change only fees and slippage on those same trades. A variant anchored on the unslipped open is a check.
- **Strictly intraday:** same entry, stop and 2R target; anything still open is sold at the OPEN of the entry session's
  last 5m candle (15:55). An entry on that last candle is skipped. The closing price is shown only as a bound.
- **Overnight split:** exit minus entry = movement inside regular sessions + gaps from a close to the next open.
- **Attribution:** differences between existing views only, on (stock, signal close, stop).
- Everything below is **post hoc** on data already seen. Under 30 completed trades is descriptive only.

**Reproduction result:** the check passed.
<!-- checked -->
14,342 hypothetical trades across 70 views and the four original runs: identical.
<!-- /checked -->

## The stress-cost defect (`ERR-033`)

In the frozen `core/v2_outcomes.py`, slippage is added to the entry price **before** the levels are set. So a different
slippage changes more than the cost:

1. the R unit (entry minus stop) becomes larger;
2. the 2R target moves up by three times the extra slippage, so a trade can miss its target and end differently;
3. the 3% entry check and the new exit times change which later signals are taken.

Hand example (open 100, stop 98): primary target 104.15, old stress target 104.75. A high of 104.50 hits the first and
not the second; if the next session opens at 110, the "more expensive" run earns far more. The correction keeps the
primary trade fixed (entry basis, stop, target, R unit, trade list) and changes only what is paid. By hand, for the
target exit at 104.15: low +2.00R, primary +1.83R, stress +1.63R, and the tests assert these. Higher costs can no
longer improve a trade. The frozen code and its results are kept unchanged; section 7 shows old and corrected side by
side. A trade whose stressed entry would exceed the 3% limit stays in, so that the trade list does not change.

## 1. Complete configuration comparison

All 70 views; rows where "all mothers must pass" equals "any" are shown once. Costs per side: low 0% fee + 0.02%
slippage, primary 0.15% + 0.05%, stress 0.15% + 0.25%. **Under 30 completed trades, the figures describe a handful of
trades and support no conclusion.**

<!-- money -->
| View | n | Wins | Mean R | Median R | Profit factor | Mean % of price | Low cost R (corrected) | Stress R (corrected) | Overnight gaps, R per trade | Intraday n | Intraday mean R | Intraday median R | Intraday stress R |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 · V1 | 1 | 1 | +8.72 | +8.72 | – | +5.45 | +9.31 | +8.06 | +8.03 | 2 | +0.57 | +0.57 | +0.16 |
| B0 · ENGINE | 20 | 11 | +1.40 | +1.67 | +3.38 | +1.77 | +1.71 | +1.06 | +1.47 | 21 | +0.05 | -0.12 | -0.28 |
| B0_5m · V1 | 23 | 7 | -0.20 | -1.32 | +0.80 | -0.12 | +0.26 | -0.71 | +0.44 | 24 | -0.58 | -0.98 | -1.08 |
| B0_5m · ENGINE | 211 | 59 | -0.49 | -1.30 | +0.54 | -0.41 | -0.01 | -1.01 | +0.22 | 213 | -0.66 | -1.24 | -1.18 |
| T_trend_grid · strict_both:1 | 1 | 1 | +8.72 | +8.72 | – | +5.45 | +9.31 | +8.06 | +8.03 | 2 | +0.57 | +0.57 | +0.16 |
| T_trend_grid · daily_up_60m_not_down:1 | 10 | 8 | +3.18 | +2.46 | +13.00 | +3.94 | +3.50 | +2.83 | +2.57 | 11 | +0.38 | +0.32 | +0.05 |
| T_trend_grid · daily_up_60m_info_only:1 | 20 | 12 | +1.72 | +1.63 | +3.66 | +1.74 | +2.04 | +1.36 | +1.61 | 21 | +0.07 | -0.11 | -0.28 |
| T_trend_grid · strict_both:2 | 2 | 1 | +0.24 | +0.24 | +1.32 | +0.77 | +0.63 | -0.19 | +1.11 | 3 | -0.12 | -0.12 | -0.46 |
| T_trend_grid · daily_up_60m_not_down:2 | 11 | 5 | +0.45 | -1.12 | +1.64 | +0.82 | +0.73 | +0.14 | +0.61 | 12 | +0.03 | -0.28 | -0.27 |
| T_trend_grid · daily_up_60m_info_only:2 | 15 | 8 | +0.59 | +1.60 | +1.99 | +0.92 | +0.87 | +0.28 | +0.61 | 16 | +0.10 | -0.28 | -0.20 |
| T_trend_grid · strict_both:3 | 1 | 1 | +1.96 | +1.96 | – | +2.60 | +2.24 | +1.66 | +2.22 | 2 | +0.56 | +0.56 | +0.33 |
| T_trend_grid · daily_up_60m_not_down:3 | 9 | 3 | -0.25 | -1.16 | +0.70 | -0.73 | +0.03 | -0.56 | +0.26 | 10 | +0.10 | -0.14 | -0.20 |
| T_trend_grid · daily_up_60m_info_only:3 | 12 | 4 | -0.23 | -1.16 | +0.71 | -0.68 | +0.03 | -0.52 | +0.20 | 13 | +0.04 | -0.17 | -0.25 |
| H1_no_2R · V1 | 11 | 3 | +0.17 | -1.20 | +1.18 | -0.32 | +0.45 | -0.14 | +0.79 | 12 | -0.55 | -0.64 | -0.85 |
| H1_no_2R · ENGINE | 69 | 28 | +0.31 | -1.16 | +1.38 | +0.40 | +0.56 | +0.02 | +0.65 | 72 | -0.24 | -0.30 | -0.53 |
| H2_seller_k2 · V1 | 3 | 1 | +2.03 | -1.13 | +3.32 | +0.15 | +2.36 | +1.67 | +2.47 | 4 | -0.12 | -0.30 | -0.44 |
| H2_seller_k2 · ENGINE | 34 | 13 | +0.50 | -1.18 | +1.61 | +0.61 | +0.78 | +0.19 | +0.93 | 35 | -0.13 | -0.24 | -0.43 |
| H2_seller_k3 · V1 | 7 | 1 | +0.07 | -1.23 | +1.06 | -1.28 | +0.36 | -0.26 | +0.86 | 8 | -0.58 | -0.81 | -0.89 |
| H2_seller_k3 · ENGINE | 61 | 24 | +0.27 | -1.18 | +1.33 | +0.36 | +0.53 | -0.01 | +0.55 | 64 | -0.14 | -0.28 | -0.43 |
| H2_buyer_k2 · V1 | 0 | 0 | – | – | – | – | – | – | – | 1 | +1.25 | +1.25 | +1.07 |
| H2_buyer_k2 · ENGINE | 19 | 11 | +1.18 | +1.67 | +3.15 | +1.82 | +1.47 | +0.86 | +1.07 | 20 | +0.12 | -0.04 | -0.19 |
| H2_buyer_k3 · V1 | 0 | 0 | – | – | – | – | – | – | – | 1 | +1.25 | +1.25 | +1.07 |
| H2_buyer_k3 · ENGINE | 21 | 14 | +1.33 | +1.75 | +3.99 | +2.16 | +1.67 | +0.95 | +1.03 | 22 | +0.21 | +0.30 | -0.15 |
| H3_reclaimed_zones · V1 | 1 | 1 | +8.72 | +8.72 | – | +5.45 | +9.31 | +8.06 | +8.03 | 2 | +0.57 | +0.57 | +0.16 |
| H3_reclaimed_zones · ENGINE | 20 | 12 | +1.51 | +1.71 | +3.89 | +1.93 | +1.81 | +1.17 | +1.51 | 21 | +0.04 | -0.12 | -0.29 |
| H4_all_mothers · V1 | 1 | 1 | +8.72 | +8.72 | – | +5.45 | +9.31 | +8.06 | +8.03 | 2 | +0.57 | +0.57 | +0.16 |
| H4_all_mothers · ENGINE | 20 | 11 | +1.40 | +1.67 | +3.38 | +1.77 | +1.71 | +1.06 | +1.47 | 21 | +0.05 | -0.12 | -0.28 |
| H5_cross_session · V1 | 2 | 2 | +5.29 | +5.29 | – | +5.14 | +5.66 | +4.88 | +3.89 | 3 | +0.71 | +0.99 | +0.39 |
| H5_cross_session · ENGINE | 23 | 12 | +1.20 | +1.66 | +2.97 | +1.50 | +1.49 | +0.88 | +1.23 | 24 | +0.05 | -0.11 | -0.26 |
| H6A_three_candle · V1 | 1 | 1 | +8.72 | +8.72 | – | +5.45 | +9.31 | +8.06 | +8.03 | 2 | +0.57 | +0.57 | +0.16 |
| H6A_three_candle · ENGINE | 25 | 15 | +1.36 | +1.66 | +3.62 | +1.58 | +1.69 | +1.00 | +1.28 | 26 | +0.17 | -0.11 | -0.18 |
| H6A_three_candle_5m · V1 | 23 | 7 | -0.20 | -1.32 | +0.80 | -0.12 | +0.26 | -0.71 | +0.44 | 24 | -0.58 | -0.98 | -1.08 |
| H6A_three_candle_5m · ENGINE | 222 | 64 | -0.46 | -1.30 | +0.56 | -0.39 | +0.01 | -0.99 | +0.22 | 224 | -0.63 | -1.24 | -1.15 |
| H6B_separate_sweep · V1 | 1 | 1 | +8.72 | +8.72 | – | +5.45 | +9.31 | +8.06 | +8.03 | 2 | +0.57 | +0.57 | +0.16 |
| H6B_separate_sweep · ENGINE | 20 | 11 | +1.40 | +1.67 | +3.38 | +1.77 | +1.71 | +1.06 | +1.47 | 21 | +0.05 | -0.12 | -0.28 |
| H6B_separate_sweep_5m · V1 | 22 | 7 | -0.13 | -1.32 | +0.87 | -0.09 | +0.32 | -0.62 | +0.46 | 23 | -0.53 | -0.78 | -1.01 |
| H6B_separate_sweep_5m · ENGINE | 203 | 56 | -0.49 | -1.30 | +0.54 | -0.42 | -0.03 | -1.01 | +0.22 | 206 | -0.66 | -1.24 | -1.17 |
| H7_duration_80 · V1 | 1 | 1 | +8.72 | +8.72 | – | +5.45 | +9.31 | +8.06 | +8.03 | 2 | +0.57 | +0.57 | +0.16 |
| H7_duration_80 · ENGINE | 24 | 11 | +0.92 | -1.18 | +2.25 | +1.08 | +1.22 | +0.60 | +1.15 | 26 | -0.05 | -0.22 | -0.36 |
| H4L_all_mothers_80 · V1 | 1 | 1 | +8.72 | +8.72 | – | +5.45 | +9.31 | +8.06 | +8.03 | 2 | +0.57 | +0.57 | +0.16 |
| H4L_all_mothers_80 · ENGINE | 24 | 11 | +0.92 | -1.18 | +2.25 | +1.08 | +1.22 | +0.60 | +1.15 | 26 | -0.05 | -0.22 | -0.36 |
| C0_combined_with_2R · V1 | 2 | 2 | +5.29 | +5.29 | – | +5.14 | +5.66 | +4.88 | +3.89 | 3 | +0.71 | +0.99 | +0.39 |
| C0_combined_with_2R · ENGINE | 26 | 16 | +1.32 | +1.67 | +3.70 | +1.64 | +1.62 | +0.99 | +1.12 | 27 | +0.21 | +0.04 | -0.12 |
| C1_combined · V1 | 15 | 6 | +0.42 | -1.17 | +1.54 | +0.55 | +0.67 | +0.14 | +0.59 | 16 | -0.35 | -0.55 | -0.62 |
| C1_combined · ENGINE | 91 | 40 | +0.32 | -1.15 | +1.43 | +0.45 | +0.56 | +0.05 | +0.48 | 96 | -0.18 | -0.30 | -0.45 |
| C2_combined_seller_k2 · V1 | 18 | 7 | +0.29 | -1.16 | +1.36 | +0.25 | +0.52 | +0.03 | +0.46 | 19 | -0.36 | -0.49 | -0.62 |
| C2_combined_seller_k2 · ENGINE | 130 | 52 | +0.14 | -1.16 | +1.18 | +0.25 | +0.39 | -0.13 | +0.43 | 135 | -0.25 | -0.31 | -0.52 |
| C3_combined_seller_k3 · V1 | 24 | 10 | +0.30 | -1.15 | +1.39 | +0.47 | +0.54 | +0.03 | +0.52 | 26 | -0.32 | -0.46 | -0.58 |
| C3_combined_seller_k3 · ENGINE | 167 | 66 | +0.09 | -1.16 | +1.11 | +0.24 | +0.33 | -0.17 | +0.33 | 176 | -0.21 | -0.30 | -0.48 |
| C4_combined_80 · V1 | 23 | 9 | +0.25 | -1.16 | +1.32 | +0.29 | +0.47 | +0.01 | +0.55 | 24 | -0.35 | -0.30 | -0.59 |
| C4_combined_80 · ENGINE | 115 | 44 | +0.06 | -1.16 | +1.07 | +0.01 | +0.29 | -0.20 | +0.33 | 122 | -0.24 | -0.31 | -0.50 |
| C5_combined_60m_not_down · daily_up_60m_not_down:1 | 34 | 18 | +0.92 | +1.70 | +2.54 | +1.35 | +1.16 | +0.66 | +0.81 | 37 | -0.01 | -0.30 | -0.28 |
| C6_combined_daily_only · daily_up_60m_info_only:1 | 48 | 25 | +0.87 | +1.43 | +2.30 | +1.05 | +1.14 | +0.57 | +0.89 | 51 | -0.07 | -0.46 | -0.36 |
| R0_pattern_only · none | 979 | 327 | -0.20 | -1.18 | +0.80 | -0.33 | +0.06 | -0.50 | +0.14 | 1041 | -0.33 | -0.37 | -0.63 |
<!-- /money -->

## 2. Exact trade counts

<!-- counts -->
| View | Eligible opportunities | Eligible closes | Same-sweep duplicates | Skipped: trade open | Skipped: fill risk > 3% | Completed | Unresolved | Intraday completed | Intraday: no time left | Intraday unresolved |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 · V1 | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 0 |
| B0 · ENGINE | 23 | 23 | 0 | 1 | 1 | 20 | 1 | 21 | 0 | 0 |
| B0_5m · V1 | 29 | 29 | 0 | 5 | 0 | 23 | 1 | 24 | 0 | 0 |
| B0_5m · ENGINE | 252 | 252 | 5 | 31 | 1 | 211 | 4 | 213 | 3 | 0 |
| T_trend_grid · strict_both:1 | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 0 |
| T_trend_grid · daily_up_60m_not_down:1 | 12 | 12 | 0 | 0 | 1 | 10 | 1 | 11 | 0 | 0 |
| T_trend_grid · daily_up_60m_info_only:1 | 22 | 22 | 1 | 0 | 0 | 20 | 1 | 21 | 0 | 0 |
| T_trend_grid · strict_both:2 | 3 | 3 | 0 | 0 | 0 | 2 | 1 | 3 | 0 | 0 |
| T_trend_grid · daily_up_60m_not_down:2 | 12 | 12 | 0 | 0 | 0 | 11 | 1 | 12 | 0 | 0 |
| T_trend_grid · daily_up_60m_info_only:2 | 18 | 18 | 0 | 1 | 1 | 15 | 1 | 16 | 0 | 0 |
| T_trend_grid · strict_both:3 | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 0 |
| T_trend_grid · daily_up_60m_not_down:3 | 10 | 10 | 0 | 0 | 0 | 9 | 1 | 10 | 0 | 0 |
| T_trend_grid · daily_up_60m_info_only:3 | 14 | 14 | 0 | 1 | 0 | 12 | 1 | 13 | 0 | 0 |
| H1_no_2R · V1 | 13 | 13 | 0 | 0 | 1 | 11 | 1 | 12 | 0 | 0 |
| H1_no_2R · ENGINE | 82 | 82 | 1 | 3 | 6 | 69 | 3 | 72 | 0 | 0 |
| H2_seller_k2 · V1 | 4 | 4 | 0 | 0 | 0 | 3 | 1 | 4 | 0 | 0 |
| H2_seller_k2 · ENGINE | 39 | 39 | 1 | 2 | 1 | 34 | 1 | 35 | 0 | 0 |
| H2_seller_k3 · V1 | 8 | 8 | 0 | 0 | 0 | 7 | 1 | 8 | 0 | 0 |
| H2_seller_k3 · ENGINE | 70 | 70 | 2 | 3 | 1 | 61 | 3 | 64 | 0 | 0 |
| H2_buyer_k2 · V1 | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 |
| H2_buyer_k2 · ENGINE | 22 | 22 | 0 | 1 | 1 | 19 | 1 | 20 | 0 | 0 |
| H2_buyer_k3 · V1 | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 |
| H2_buyer_k3 · ENGINE | 25 | 25 | 0 | 2 | 1 | 21 | 1 | 22 | 0 | 0 |
| H3_reclaimed_zones · V1 | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 0 |
| H3_reclaimed_zones · ENGINE | 23 | 23 | 0 | 1 | 1 | 20 | 1 | 21 | 0 | 0 |
| H4_all_mothers · V1 | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 0 |
| H4_all_mothers · ENGINE | 23 | 23 | 0 | 1 | 1 | 20 | 1 | 21 | 0 | 0 |
| H5_cross_session · V1 | 3 | 3 | 0 | 0 | 0 | 2 | 1 | 3 | 0 | 0 |
| H5_cross_session · ENGINE | 26 | 26 | 0 | 1 | 1 | 23 | 1 | 24 | 0 | 0 |
| H6A_three_candle · V1 | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 0 |
| H6A_three_candle · ENGINE | 29 | 29 | 0 | 2 | 1 | 25 | 1 | 26 | 0 | 0 |
| H6A_three_candle_5m · V1 | 29 | 29 | 0 | 5 | 0 | 23 | 1 | 24 | 0 | 0 |
| H6A_three_candle_5m · ENGINE | 267 | 267 | 5 | 34 | 2 | 222 | 4 | 224 | 3 | 0 |
| H6B_separate_sweep · V1 | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 0 |
| H6B_separate_sweep · ENGINE | 23 | 23 | 0 | 1 | 1 | 20 | 1 | 21 | 0 | 0 |
| H6B_separate_sweep_5m · V1 | 28 | 28 | 0 | 5 | 0 | 22 | 1 | 23 | 0 | 0 |
| H6B_separate_sweep_5m · ENGINE | 243 | 243 | 5 | 30 | 1 | 203 | 4 | 206 | 2 | 0 |
| H7_duration_80 · V1 | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 0 |
| H7_duration_80 · ENGINE | 28 | 28 | 0 | 2 | 1 | 24 | 1 | 26 | 0 | 0 |
| H4L_all_mothers_80 · V1 | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 0 |
| H4L_all_mothers_80 · ENGINE | 28 | 28 | 0 | 2 | 1 | 24 | 1 | 26 | 0 | 0 |
| C0_combined_with_2R · V1 | 3 | 3 | 0 | 0 | 0 | 2 | 1 | 3 | 0 | 0 |
| C0_combined_with_2R · ENGINE | 30 | 30 | 0 | 2 | 1 | 26 | 1 | 27 | 0 | 0 |
| C1_combined · V1 | 17 | 17 | 0 | 0 | 1 | 15 | 1 | 16 | 0 | 0 |
| C1_combined · ENGINE | 114 | 111 | 1 | 7 | 8 | 91 | 4 | 96 | 0 | 0 |
| C2_combined_seller_k2 · V1 | 21 | 21 | 0 | 0 | 2 | 18 | 1 | 19 | 0 | 0 |
| C2_combined_seller_k2 · ENGINE | 160 | 156 | 3 | 11 | 8 | 130 | 4 | 135 | 0 | 0 |
| C3_combined_seller_k3 · V1 | 28 | 28 | 0 | 1 | 2 | 24 | 1 | 26 | 0 | 0 |
| C3_combined_seller_k3 · ENGINE | 206 | 202 | 5 | 16 | 9 | 167 | 5 | 176 | 0 | 0 |
| C4_combined_80 · V1 | 29 | 27 | 1 | 1 | 1 | 23 | 1 | 24 | 0 | 0 |
| C4_combined_80 · ENGINE | 158 | 149 | 7 | 11 | 11 | 115 | 5 | 122 | 0 | 0 |
| C5_combined_60m_not_down · daily_up_60m_not_down:1 | 44 | 43 | 1 | 2 | 3 | 34 | 3 | 37 | 0 | 0 |
| C6_combined_daily_only · daily_up_60m_info_only:1 | 61 | 60 | 2 | 3 | 4 | 48 | 3 | 51 | 0 | 0 |
| R0_pattern_only · none | 1272 | 1272 | 34 | 144 | 72 | 979 | 43 | 1041 | 0 | 12 |
<!-- /counts -->

Unresolved means the data ended (2026-08-31) before an exit. The 12 intraday-unresolved reference rows are signals with
no later candle at all.

## 3. Corrected financial results, C5 and C6

Primary figures are identical to the original run. Intraday and range figures are new. "By session" treats trades from
the same day as related, which is the more cautious reading.

<!-- intraday -->
| Config | Outcome rule | n | Wins | Sum R | Mean R | Median R | Profit factor | Low cost | Stress | 95% range, by stock | 95% range, by session |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C5 | Original (up to 3 more sessions) | 34 | 18 | +31.41 | +0.92 | +1.70 | +2.54 | +1.16 | +0.66 | +0.11 to +1.86 | -0.00 to +1.70 |
| C5 | Intraday, same original trades | 34 | 13 | -1.35 | -0.04 | -0.47 | +0.91 | +0.20 | -0.30 | -0.40 to +0.39 | -0.43 to +0.35 |
| C5 | Intraday, own sequence (main) | 37 | 14 | -0.47 | -0.01 | -0.30 | +0.97 | +0.22 | -0.28 | -0.35 to +0.36 | -0.38 to +0.34 |
| C5 | Intraday at closing price (bound) | 37 | 13 | -0.87 | -0.02 | -0.24 | +0.95 | +0.21 | -0.29 | -0.37 to +0.36 | -0.42 to +0.34 |
| C6 | Original (up to 3 more sessions) | 48 | 25 | +41.70 | +0.87 | +1.43 | +2.30 | +1.14 | +0.57 | +0.21 to +1.58 | -0.10 to +1.60 |
| C6 | Intraday, same original trades | 48 | 19 | -4.25 | -0.09 | -0.48 | +0.81 | +0.18 | -0.39 | -0.38 to +0.25 | -0.39 to +0.22 |
| C6 | Intraday, own sequence (main) | 51 | 20 | -3.37 | -0.07 | -0.46 | +0.85 | +0.20 | -0.36 | -0.35 to +0.25 | -0.34 to +0.21 |
| C6 | Intraday at closing price (bound) | 51 | 17 | -3.82 | -0.07 | -0.27 | +0.83 | +0.19 | -0.37 | -0.36 to +0.24 | -0.37 to +0.20 |
<!-- /intraday -->

<!-- shared -->
C5: the intraday sequence has 37 trades, 34 also in the original and 3 that the original skipped or left unresolved. C6: the intraday sequence has 51 trades, 48 also in the original and 3 that the original skipped or left unresolved.
<!-- /shared -->

<!-- intraday_exits -->
C5 intraday exits: session exit 26, touch target 6, touch stop 5. C6 intraday exits: session exit 36, touch target 8, touch stop 7.
<!-- /intraday_exits -->

Most intraday trades end at the 15:55 exit without reaching either level.

**Unresolved outcomes**

<!-- unresolved -->
| Config | Completed | Unresolved | Unresolved at last available close (sum R) | Mean R incl. those marks | Mean R if each lost 1R | Intraday completed | Intraday unresolved |
|---|---|---|---|---|---|---|---|
| C5 | 34 | 3 | +0.68 | +0.87 | +0.77 | 37 | 0 |
| C6 | 48 | 3 | +0.68 | +0.83 | +0.76 | 51 | 0 |
<!-- /unresolved -->

**Check with the other anchoring** (levels from the unslipped open, costs applied afterwards): the picture is the same.

<!-- unslipped -->
| Config | n | Primary mean R | Low cost | Stress |
|---|---|---|---|---|
| C5 | 34 | +0.94 | +1.19 | +0.66 |
| C6 | 48 | +0.88 | +1.17 | +0.56 |
<!-- /unslipped -->

## 4. Overnight dependency

**Where the net came from** (original rule; the first three lines add up to the net):

<!-- decompose -->
| Measure | C5 | C6 |
|---|---|---|
| Completed trades | 34 | 48 |
| Movement inside regular sessions (sum R) | +12.89 | +13.60 |
| Overnight gaps while holding (sum R) | +27.61 | +42.59 |
| Fees and slippage (sum R) | -9.09 | -14.48 |
| Net (sum R) | +31.41 | +41.70 |
<!-- /decompose -->

This split is an accounting of price movement, not a strategy: you cannot hold a position and skip the nights.

**Positions closed the same day against positions carried**

<!-- carried -->
| Config | Group | n | Wins | Sum R | Mean R | Median R |
|---|---|---|---|---|---|---|
| C5 | Closed the same session | 13 | 6 | +1.85 | +0.14 | -1.17 |
| C5 | Carried over at least one night | 21 | 12 | +29.56 | +1.41 | +1.77 |
| C6 | Closed the same session | 17 | 8 | +2.18 | +0.13 | -1.17 |
| C6 | Carried over at least one night | 31 | 17 | +39.52 | +1.27 | +1.66 |
<!-- /carried -->

**Exits.** "Gap" means the price opened beyond the level, so the fill is at that open. "R beyond the level" is the extra
gain (or loss) compared with a fill exactly at the level.

<!-- exits -->
| Exit | C5 n | C5 sum R | C5 R beyond the level | C6 n | C6 sum R | C6 R beyond the level |
|---|---|---|---|---|---|---|
| touch target | 12 | +21.63 | – | 15 | +26.09 | – |
| intraday gap target | 0 | +0.00 | +0.00 | 0 | +0.00 | +0.00 |
| overnight gap target | 6 | +30.21 | +20.06 | 10 | +47.65 | +30.85 |
| touch stop | 12 | -14.92 | – | 18 | -22.56 | – |
| intraday gap stop | 0 | +0.00 | +0.00 | 0 | +0.00 | +0.00 |
| overnight gap stop | 4 | -5.51 | -0.69 | 5 | -9.48 | -3.46 |
| time | 0 | +0.00 | – | 0 | +0.00 | – |
<!-- /exits -->

No exit gap occurred inside a session; every one was overnight.

**Entry gaps** are small here: only one trade in each was signalled at the close and filled next morning.

<!-- entry -->
| Config | Entry | n | Sum R | Mean R | Mean entry gap from signal close (R) | Largest (R) |
|---|---|---|---|---|---|---|
| C5 | Signal during the session (next 5m open) | 33 | +29.57 | +0.90 | -0.00 | +0.13 |
| C5 | Signal at 16:00, filled next morning | 1 | +1.84 | +1.84 | +0.05 | +0.05 |
| C6 | Signal during the session (next 5m open) | 47 | +39.86 | +0.85 | -0.01 | +0.16 |
| C6 | Signal at 16:00, filled next morning | 1 | +1.84 | +1.84 | +0.05 | +0.05 |
<!-- /entry -->

## 5. Strictly intraday results

The table in section 3 holds them. In short: C5 -0.47R in total over 37 trades, C6 -3.37R over 51. With the 0.15% fee,
intraday C5 breaks even at about 0.04% slippage per side and C6 at about 0.005% (section 7). The closing-price bound
gives the same answer. The "no overnight" figures for every other view are in section 1.

An overnight fill at the opening print is assumed to be available at that price. Real size, auction fills and halts were
not modelled.

## 6. Profit concentration

**Best trades**

<!-- top -->
| Config | Rule | Unit | Best k trades | Their sum | Share of all gains | Net, all | Net without them | Mean without | Median without | Profit factor without |
|---|---|---|---|---|---|---|---|---|---|---|
| C5 | original | R | 1 | +8.72 | 17% | +31.41 | +22.69 | +0.69 | +1.66 | +2.11 |
| C5 | original | R | 3 | +20.56 | 40% | +31.41 | +10.85 | +0.35 | -1.15 | +1.53 |
| C5 | original | R | 5 | +28.31 | 55% | +31.41 | +3.10 | +0.11 | -1.16 | +1.15 |
| C5 | original | R | 10 | +37.64 | 73% | +31.41 | -6.23 | -0.26 | -1.17 | +0.70 |
| C5 | original | % of price | 1 | +11.11 | 14% | +46.04 | +34.93 | +1.06 | +1.71 | +2.05 |
| C5 | original | % of price | 3 | +25.18 | 32% | +46.04 | +20.87 | +0.67 | -1.10 | +1.62 |
| C5 | original | % of price | 5 | +36.21 | 46% | +46.04 | +9.83 | +0.34 | -1.21 | +1.29 |
| C5 | original | % of price | 10 | +57.17 | 72% | +46.04 | -11.12 | -0.46 | -1.81 | +0.67 |
| C5 | intraday | R | 1 | +1.84 | 12% | -0.47 | -2.31 | -0.06 | -0.38 | +0.85 |
| C5 | intraday | R | 3 | +5.47 | 35% | -0.47 | -5.94 | -0.17 | -0.47 | +0.63 |
| C5 | intraday | R | 5 | +9.02 | 59% | -0.47 | -9.49 | -0.30 | -0.50 | +0.40 |
| C5 | intraday | R | 10 | +14.30 | 93% | -0.47 | -14.77 | -0.55 | -0.58 | +0.07 |
| C5 | intraday | % of price | 1 | +4.14 | 15% | +2.21 | -1.93 | -0.05 | -0.62 | +0.93 |
| C5 | intraday | % of price | 3 | +11.07 | 39% | +2.21 | -8.86 | -0.26 | -0.71 | +0.66 |
| C5 | intraday | % of price | 5 | +16.82 | 59% | +2.21 | -14.61 | -0.46 | -0.79 | +0.44 |
| C5 | intraday | % of price | 10 | +26.52 | 93% | +2.21 | -24.31 | -0.90 | -1.08 | +0.07 |
| C6 | original | R | 1 | +8.72 | 12% | +41.70 | +32.98 | +0.70 | +1.35 | +2.03 |
| C6 | original | R | 3 | +22.56 | 31% | +41.70 | +19.15 | +0.43 | -1.15 | +1.60 |
| C6 | original | R | 5 | +34.00 | 46% | +41.70 | +7.70 | +0.18 | -1.16 | +1.24 |
| C6 | original | R | 10 | +47.65 | 65% | +41.70 | -5.95 | -0.16 | -1.17 | +0.81 |
| C6 | original | % of price | 1 | +11.11 | 11% | +50.40 | +39.28 | +0.84 | +0.72 | +1.78 |
| C6 | original | % of price | 3 | +25.18 | 25% | +50.40 | +25.22 | +0.56 | -1.10 | +1.50 |
| C6 | original | % of price | 5 | +36.87 | 37% | +50.40 | +13.53 | +0.31 | -1.20 | +1.27 |
| C6 | original | % of price | 10 | +61.17 | 61% | +50.40 | -10.77 | -0.28 | -1.40 | +0.79 |
| C6 | intraday | R | 1 | +1.84 | 10% | -3.37 | -5.21 | -0.10 | -0.46 | +0.77 |
| C6 | intraday | R | 3 | +5.47 | 29% | -3.37 | -8.84 | -0.18 | -0.48 | +0.61 |
| C6 | intraday | R | 5 | +9.02 | 47% | -3.37 | -12.39 | -0.27 | -0.50 | +0.45 |
| C6 | intraday | R | 10 | +15.95 | 83% | -3.37 | -19.32 | -0.47 | -0.51 | +0.14 |
| C6 | intraday | % of price | 1 | +4.14 | 13% | -3.19 | -7.33 | -0.15 | -0.52 | +0.79 |
| C6 | intraday | % of price | 3 | +11.07 | 35% | -3.19 | -14.26 | -0.30 | -0.58 | +0.59 |
| C6 | intraday | % of price | 5 | +16.82 | 53% | -3.19 | -20.00 | -0.43 | -0.65 | +0.42 |
| C6 | intraday | % of price | 10 | +27.15 | 86% | -3.19 | -30.34 | -0.74 | -0.85 | +0.13 |
<!-- /top -->

**Across stocks** (per-stock rows are private, on your Desktop)

<!-- stocks -->
| Config | Rule | Stocks traded | Positive | Zero or negative | Most trades in one | Median net R | Best 1 share of gains | Best 3 | Best 5 | Net without best 1 | without best 3 | without best 5 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C5 | original | 25 | 15 | 10 | 4 | +1.75 | 16% | 41% | 60% | +23.87 | +12.03 | +2.76 |
| C5 | intraday | 27 | 10 | 17 | 4 | -0.49 | 19% | 46% | 71% | -3.24 | -7.12 | -10.68 |
| C6 | original | 33 | 21 | 12 | 4 | +1.60 | 12% | 32% | 48% | +34.17 | +22.32 | +12.62 |
| C6 | intraday | 35 | 13 | 22 | 4 | -0.49 | 15% | 40% | 60% | -6.14 | -10.50 | -14.13 |
<!-- /stocks -->

**Across sessions**

<!-- sessions_summary -->
| Config | Rule | Sessions traded | Positive | Zero or negative | Most trades in one | Median net R | Best 1 share of gains | Best 3 | Best 5 | Net without best 1 | without best 3 | without best 5 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C5 | original | 14 | 8 | 6 | 5 | +0.25 | 32% | 71% | 90% | +18.36 | +2.21 | -5.42 |
| C5 | intraday | 15 | 6 | 9 | 5 | -0.58 | 35% | 79% | 98% | -4.12 | -8.68 | -10.61 |
| C6 | original | 19 | 10 | 9 | 8 | +0.19 | 36% | 71% | 84% | +20.78 | +0.24 | -7.74 |
| C6 | intraday | 20 | 10 | 10 | 8 | -0.06 | 33% | 76% | 89% | -7.02 | -11.67 | -13.05 |
<!-- /sessions_summary -->

<!-- sessions -->
| Signal session | C5 original (n: sum R) | C5 intraday | C6 original | C6 intraday |
|---|---|---|---|---|
| 2026-07-16 | 2: +0.30 | 2: +1.05 | 3: -3.67 | 3: +0.31 |
| 2026-07-17 | – | – | 1: -1.21 | 1: +0.03 |
| 2026-07-31 | 1: -1.33 | 1: -0.16 | 1: -1.33 | 1: -0.16 |
| 2026-08-05 | 3: -3.86 | 3: -2.53 | 3: -3.86 | 3: -2.53 |
| 2026-08-06 | – | – | 1: -1.29 | 1: +0.50 |
| 2026-08-07 | 2: +4.00 | 2: -1.54 | 2: +4.00 | 2: -1.54 |
| 2026-08-10 | 1: -1.16 | 1: -0.58 | 1: -1.16 | 1: -0.58 |
| 2026-08-11 | 5: +13.05 | 5: +2.06 | 8: +20.92 | 8: +2.15 |
| 2026-08-12 | 1: -1.17 | 1: -1.17 | 2: +0.42 | 2: +0.42 |
| 2026-08-13 | 4: +3.98 | 4: +2.49 | 4: +3.98 | 4: +2.49 |
| 2026-08-14 | 3: +3.54 | 3: -0.61 | 3: +3.54 | 3: -0.61 |
| 2026-08-17 | – | – | 1: +1.52 | 1: -0.51 |
| 2026-08-18 | 4: +12.15 | 4: -0.74 | 6: +12.92 | 6: -2.68 |
| 2026-08-19 | – | – | 2: -2.62 | 2: -2.16 |
| 2026-08-20 | 3: -0.79 | 3: -2.41 | 3: -0.79 | 3: -2.41 |
| 2026-08-24 | 1: -1.15 | 1: +0.24 | 1: -1.15 | 1: +0.24 |
| 2026-08-25 | 2: +3.65 | 2: +3.65 | 2: +3.65 | 2: +3.65 |
| 2026-08-26 | – | – | 2: +7.62 | 2: +0.22 |
| 2026-08-28 | 2: +0.19 | 2: -1.10 | 2: +0.19 | 2: -1.10 |
| 2026-08-31 | – | 3: +0.88 | – | 3: +0.88 |
<!-- /sessions -->

Mean, median and profit factor for each rule are in section 3; unresolved trades are listed there too.

## 7. Transaction costs and corrected stress sensitivity

<!-- costs -->
| Config | Rule | Stop distance %: min / q1 / median / q3 / max | Total cost R, low | primary | stress | Mean cost R per trade (primary) | Break-even slippage per side, no fee | with 0.15% fee |
|---|---|---|---|---|---|---|---|---|
| C5 | original | 0.63 / 1.32 / 1.71 / 2.15 / 2.97 | +0.91 | +9.09 | +18.17 | +0.27 | 0.891% | 0.741% |
| C5 | intraday | 0.63 / 1.32 / 1.75 / 2.18 / 2.97 | +0.97 | +9.71 | +19.43 | +0.26 | 0.190% | 0.040% |
| C6 | original | 0.54 / 1.08 / 1.58 / 1.97 / 2.97 | +1.45 | +14.48 | +28.97 | +0.30 | 0.776% | 0.626% |
| C6 | intraday | 0.54 / 1.07 / 1.58 / 2.00 / 2.97 | +1.51 | +15.08 | +30.17 | +0.30 | 0.155% | 0.005% |
<!-- /costs -->

Stops are tight, so costs are large in R: about 0.27 to 0.30R per trade at primary settings.

**Mean R per trade on the same trades at different costs** (a sensitivity display, not a choice of setting):

<!-- grid -->
| Config | Rule | Fee per side | slip 0.00% | slip 0.02% | slip 0.05% | slip 0.10% | slip 0.25% | slip 0.50% |
|---|---|---|---|---|---|---|---|---|
| C5 | original | 0.00% | +1.19 | +1.16 | +1.12 | +1.06 | +0.86 | +0.52 |
| C5 | original | 0.15% | +0.99 | +0.96 | +0.92 | +0.86 | +0.66 | +0.32 |
| C5 | intraday | 0.00% | +0.25 | +0.22 | +0.18 | +0.12 | -0.08 | -0.41 |
| C5 | intraday | 0.15% | +0.05 | +0.03 | -0.01 | -0.08 | -0.28 | -0.60 |
| C6 | original | 0.00% | +1.17 | +1.14 | +1.10 | +1.02 | +0.79 | +0.42 |
| C6 | original | 0.15% | +0.94 | +0.91 | +0.87 | +0.79 | +0.57 | +0.19 |
| C6 | intraday | 0.00% | +0.23 | +0.20 | +0.16 | +0.08 | -0.14 | -0.51 |
| C6 | intraday | 0.15% | +0.01 | -0.02 | -0.07 | -0.14 | -0.36 | -0.73 |
<!-- /grid -->

**Old against corrected, every view**

<!-- stress -->
| View | Primary trades | Also in old stress run | Dropped by old stress | Added by old stress | Shared with a different exit | Primary mean R | Stress, ORIGINAL | Stress, CORRECTED | Low cost, ORIGINAL | Low cost, CORRECTED |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +6.11 | +8.06 | +9.78 | +9.31 |
| B0 · ENGINE | 20 | 20 | 0 | 0 | 4 | +1.40 | +1.02 | +1.06 | +1.75 | +1.71 |
| B0_5m · V1 | 23 | 23 | 0 | 0 | 4 | -0.20 | +0.84 | -0.71 | +0.26 | +0.26 |
| B0_5m · ENGINE | 211 | 205 | 6 | 1 | 40 | -0.49 | -0.90 | -1.01 | -0.04 | -0.01 |
| T_trend_grid · strict_both:1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +6.11 | +8.06 | +9.78 | +9.31 |
| T_trend_grid · daily_up_60m_not_down:1 | 10 | 10 | 0 | 0 | 2 | +3.18 | +2.51 | +2.83 | +3.58 | +3.50 |
| T_trend_grid · daily_up_60m_info_only:1 | 20 | 20 | 0 | 0 | 5 | +1.72 | +1.50 | +1.36 | +2.09 | +2.04 |
| T_trend_grid · strict_both:2 | 2 | 2 | 0 | 0 | 1 | +0.24 | +0.02 | -0.19 | +0.63 | +0.63 |
| T_trend_grid · daily_up_60m_not_down:2 | 11 | 10 | 1 | 0 | 3 | +0.45 | +0.43 | +0.14 | +0.72 | +0.73 |
| T_trend_grid · daily_up_60m_info_only:2 | 15 | 14 | 1 | 0 | 6 | +0.59 | +0.36 | +0.28 | +0.86 | +0.87 |
| T_trend_grid · strict_both:3 | 1 | 1 | 0 | 0 | 1 | +1.96 | +1.63 | +1.66 | +2.29 | +2.24 |
| T_trend_grid · daily_up_60m_not_down:3 | 9 | 8 | 1 | 0 | 2 | -0.25 | -0.64 | -0.56 | +0.02 | +0.03 |
| T_trend_grid · daily_up_60m_info_only:3 | 12 | 11 | 1 | 0 | 3 | -0.23 | -0.52 | -0.52 | +0.01 | +0.03 |
| H1_no_2R · V1 | 11 | 11 | 0 | 0 | 0 | +0.17 | -0.14 | -0.14 | +0.48 | +0.45 |
| H1_no_2R · ENGINE | 69 | 68 | 1 | 1 | 10 | +0.31 | -0.00 | +0.02 | +0.57 | +0.56 |
| H2_seller_k2 · V1 | 3 | 3 | 0 | 0 | 0 | +2.03 | +1.12 | +1.67 | +2.50 | +2.36 |
| H2_seller_k2 · ENGINE | 34 | 33 | 1 | 0 | 4 | +0.50 | +0.28 | +0.19 | +0.80 | +0.78 |
| H2_seller_k3 · V1 | 7 | 7 | 0 | 0 | 0 | +0.07 | -0.36 | -0.26 | +0.41 | +0.36 |
| H2_seller_k3 · ENGINE | 61 | 60 | 1 | 0 | 8 | +0.27 | +0.04 | -0.01 | +0.53 | +0.53 |
| H2_buyer_k2 · ENGINE | 19 | 19 | 0 | 0 | 4 | +1.18 | +0.91 | +0.86 | +1.48 | +1.47 |
| H2_buyer_k3 · ENGINE | 21 | 21 | 0 | 0 | 4 | +1.33 | +1.09 | +0.95 | +1.67 | +1.67 |
| H3_reclaimed_zones · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +6.11 | +8.06 | +9.78 | +9.31 |
| H3_reclaimed_zones · ENGINE | 20 | 20 | 0 | 0 | 6 | +1.51 | +1.13 | +1.17 | +1.85 | +1.81 |
| H4_all_mothers · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +6.11 | +8.06 | +9.78 | +9.31 |
| H4_all_mothers · ENGINE | 20 | 20 | 0 | 0 | 4 | +1.40 | +1.02 | +1.06 | +1.75 | +1.71 |
| H5_cross_session · V1 | 2 | 2 | 0 | 0 | 1 | +5.29 | +3.95 | +4.88 | +5.89 | +5.66 |
| H5_cross_session · ENGINE | 23 | 23 | 0 | 0 | 5 | +1.20 | +0.86 | +0.88 | +1.52 | +1.49 |
| H6A_three_candle · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +6.11 | +8.06 | +9.78 | +9.31 |
| H6A_three_candle · ENGINE | 25 | 25 | 0 | 0 | 7 | +1.36 | +1.00 | +1.00 | +1.72 | +1.69 |
| H6A_three_candle_5m · V1 | 23 | 23 | 0 | 0 | 4 | -0.20 | +0.84 | -0.71 | +0.26 | +0.26 |
| H6A_three_candle_5m · ENGINE | 222 | 216 | 6 | 1 | 42 | -0.46 | -0.88 | -0.99 | -0.01 | +0.01 |
| H6B_separate_sweep · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +6.11 | +8.06 | +9.78 | +9.31 |
| H6B_separate_sweep · ENGINE | 20 | 20 | 0 | 0 | 4 | +1.40 | +1.02 | +1.06 | +1.75 | +1.71 |
| H6B_separate_sweep_5m · V1 | 22 | 22 | 0 | 0 | 4 | -0.13 | +0.96 | -0.62 | +0.32 | +0.32 |
| H6B_separate_sweep_5m · ENGINE | 203 | 198 | 5 | 1 | 37 | -0.49 | -0.92 | -1.01 | -0.05 | -0.03 |
| H7_duration_80 · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +6.11 | +8.06 | +9.78 | +9.31 |
| H7_duration_80 · ENGINE | 24 | 24 | 0 | 0 | 4 | +0.92 | +0.59 | +0.60 | +1.36 | +1.22 |
| H4L_all_mothers_80 · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +6.11 | +8.06 | +9.78 | +9.31 |
| H4L_all_mothers_80 · ENGINE | 24 | 24 | 0 | 0 | 4 | +0.92 | +0.59 | +0.60 | +1.36 | +1.22 |
| C0_combined_with_2R · V1 | 2 | 2 | 0 | 0 | 1 | +5.29 | +3.95 | +4.88 | +5.89 | +5.66 |
| C0_combined_with_2R · ENGINE | 26 | 26 | 0 | 0 | 10 | +1.32 | +1.01 | +0.99 | +1.65 | +1.62 |
| C1_combined · V1 | 15 | 14 | 1 | 0 | 2 | +0.42 | +0.05 | +0.14 | +0.68 | +0.67 |
| C1_combined · ENGINE | 91 | 89 | 2 | 1 | 23 | +0.32 | +0.07 | +0.05 | +0.58 | +0.56 |
| C2_combined_seller_k2 · V1 | 18 | 17 | 1 | 1 | 3 | +0.29 | -1.00 | +0.03 | +0.53 | +0.52 |
| C2_combined_seller_k2 · ENGINE | 130 | 125 | 5 | 2 | 27 | +0.14 | -0.22 | -0.13 | +0.40 | +0.39 |
| C3_combined_seller_k3 · V1 | 24 | 21 | 3 | 2 | 3 | +0.30 | -0.81 | +0.03 | +0.54 | +0.54 |
| C3_combined_seller_k3 · ENGINE | 167 | 155 | 12 | 3 | 30 | +0.09 | -0.27 | -0.17 | +0.33 | +0.33 |
| C4_combined_80 · V1 | 23 | 19 | 4 | 0 | 2 | +0.25 | -0.15 | +0.01 | +0.47 | +0.47 |
| C4_combined_80 · ENGINE | 115 | 110 | 5 | 3 | 24 | +0.06 | -0.45 | -0.20 | +0.33 | +0.29 |
| C5_combined_60m_not_down · daily_up_60m_not_down:1 | 34 | 33 | 1 | 1 | 9 | +0.92 | +0.37 | +0.66 | +1.18 | +1.16 |
| C6_combined_daily_only · daily_up_60m_info_only:1 | 48 | 47 | 1 | 1 | 12 | +0.87 | +0.48 | +0.57 | +1.16 | +1.14 |
| R0_pattern_only · none | 979 | 932 | 47 | 11 | 133 | -0.20 | -0.56 | -0.50 | +0.06 | +0.06 |
<!-- /stress -->

These are paper cost settings. Your broker's fees, spreads and fills are unknown.

## What each restriction does: coverage against money

Each row compares two existing views. "Their R" is the result of the added or removed trades themselves; "net change"
also includes later trades that were displaced. Rows with a handful of trades say nothing reliable.

<!-- attribution -->
| Restriction | Change | Extra pattern closes | Eligible added / removed | Trades added | Their R | Trades removed | Their R | Net change, sum R | Net change, stress | Net change, intraday |
|---|---|---|---|---|---|---|---|---|---|---|
| Trend alignment | B0 · V1 → T_trend_grid · daily_up_60m_not_down:1 | 0 | +10 / -0 | 9 | +23.10 | 0 | +0.00 | +23.10 | +20.25 | +2.99 |
| Trend alignment | B0 · V1 → T_trend_grid · daily_up_60m_info_only:1 | 0 | +20 / -0 | 19 | +25.62 | 0 | +0.00 | +25.62 | +19.09 | +0.26 |
| Trend alignment | B0 · V1 → T_trend_grid · strict_both:2 | 0 | +2 / -1 | 2 | +0.47 | 1 | +8.72 | -8.25 | -8.45 | -1.50 |
| Trend alignment | B0 · V1 → T_trend_grid · strict_both:3 | 0 | +1 / -1 | 1 | +1.96 | 1 | +8.72 | -6.76 | -6.41 | -0.01 |
| Trend alignment | B0 · V1 → T_trend_grid · daily_up_60m_not_down:2 | 0 | +11 / -1 | 11 | +4.95 | 1 | +8.72 | -3.77 | -6.53 | -0.77 |
| Trend alignment | B0 · V1 → T_trend_grid · daily_up_60m_info_only:2 | 0 | +17 / -1 | 15 | +8.88 | 1 | +8.72 | +0.16 | -3.80 | +0.50 |
| Trend alignment | B0 · V1 → T_trend_grid · daily_up_60m_not_down:3 | 0 | +9 / -1 | 9 | -2.24 | 1 | +8.72 | -10.96 | -13.13 | -0.10 |
| Trend alignment | B0 · V1 → T_trend_grid · daily_up_60m_info_only:3 | 0 | +13 / -1 | 12 | -2.82 | 1 | +8.72 | -11.54 | -14.36 | -0.68 |
| Seller-zone definition | B0 · V1 → H2_seller_k2 · V1 | 0 | +2 / -0 | 2 | -2.63 | 0 | +0.00 | -2.63 | -3.06 | -1.63 |
| Seller-zone definition | B0 · ENGINE → H2_seller_k2 · ENGINE | 0 | +16 / -0 | 14 | -10.96 | 0 | +0.00 | -10.96 | -14.60 | -5.55 |
| Seller-zone definition | B0 · V1 → H2_seller_k3 · V1 | 0 | +6 / -0 | 6 | -8.25 | 0 | +0.00 | -8.25 | -9.88 | -5.77 |
| Seller-zone definition | B0 · ENGINE → H2_seller_k3 · ENGINE | 0 | +47 / -0 | 41 | -11.46 | 0 | +0.00 | -11.46 | -21.91 | -10.07 |
| Buyer-zone definition | B0 · V1 → H2_buyer_k2 · V1 | 0 | +0 / -1 | 0 | +0.00 | 1 | +8.72 | -8.72 | -8.06 | +0.11 |
| Buyer-zone definition | B0 · ENGINE → H2_buyer_k2 · ENGINE | 0 | +2 / -3 | 2 | +0.44 | 3 | +6.05 | -5.61 | -4.82 | +1.39 |
| Buyer-zone definition | B0 · V1 → H2_buyer_k3 · V1 | 0 | +0 / -1 | 0 | +0.00 | 1 | +8.72 | -8.72 | -8.06 | +0.11 |
| Buyer-zone definition | B0 · ENGINE → H2_buyer_k3 · ENGINE | 0 | +7 / -5 | 6 | +3.35 | 5 | +3.56 | -0.21 | -1.26 | +3.69 |
| Buyer-zone definition | B0 · V1 → H3_reclaimed_zones · V1 | 0 | +0 / -0 | 0 | +0.00 | 0 | +0.00 | +0.00 | +0.00 | +0.00 |
| Buyer-zone definition | B0 · ENGINE → H3_reclaimed_zones · ENGINE | 0 | +2 / -2 | 2 | +3.77 | 2 | +1.75 | +2.02 | +2.12 | -0.20 |
| Seller clearance (2R off) | B0 · V1 → H1_no_2R · V1 | 0 | +11 / -0 | 10 | -6.82 | 0 | +0.00 | -6.82 | -9.58 | -7.79 |
| Seller clearance (2R off) | B0 · ENGINE → H1_no_2R · ENGINE | 0 | +59 / -0 | 49 | -6.99 | 0 | +0.00 | -6.99 | -19.83 | -18.18 |
| Pattern duration (80) | B0 · V1 → H7_duration_80 · V1 | 598 | +0 / -0 | 0 | +0.00 | 0 | +0.00 | +0.00 | +0.00 | +0.00 |
| Pattern duration (80) | B0 · ENGINE → H7_duration_80 · ENGINE | 598 | +5 / -0 | 4 | -5.95 | 0 | +0.00 | -5.95 | -6.92 | -2.41 |
| Multiple mothers | B0 · V1 → H4_all_mothers · V1 | 0 | +0 / -0 | 0 | +0.00 | 0 | +0.00 | +0.00 | +0.00 | +0.00 |
| Multiple mothers | B0 · ENGINE → H4_all_mothers · ENGINE | 0 | +0 / -0 | 0 | +0.00 | 0 | +0.00 | +0.00 | +0.00 | +0.00 |
| Cross-session | B0 · V1 → H5_cross_session · V1 | 636 | +1 / -0 | 1 | +1.86 | 0 | +0.00 | +1.86 | +1.70 | +0.99 |
| Cross-session | B0 · ENGINE → H5_cross_session · ENGINE | 636 | +3 / -0 | 3 | -0.42 | 0 | +0.00 | -0.42 | -0.88 | +0.09 |
| Three-candle | B0 · V1 → H6A_three_candle · V1 | 88 | +0 / -0 | 0 | +0.00 | 0 | +0.00 | +0.00 | +0.00 | +0.00 |
| Three-candle | B0 · ENGINE → H6A_three_candle · ENGINE | 88 | +6 / -0 | 5 | +5.99 | 0 | +0.00 | +5.99 | +3.81 | +3.36 |
| Separate sweep | B0 · V1 → H6B_separate_sweep · V1 | -25 | +0 / -0 | 0 | +0.00 | 0 | +0.00 | +0.00 | +0.00 | +0.00 |
| Separate sweep | B0 · ENGINE → H6B_separate_sweep · ENGINE | -25 | +0 / -0 | 0 | +0.00 | 0 | +0.00 | +0.00 | +0.00 | +0.00 |
| Mothers at 80 candles | H7_duration_80 · V1 → H4L_all_mothers_80 · V1 | 0 | +0 / -0 | 0 | +0.00 | 0 | +0.00 | +0.00 | +0.00 | +0.00 |
| Mothers at 80 candles | H7_duration_80 · ENGINE → H4L_all_mothers_80 · ENGINE | 0 | +0 / -0 | 0 | +0.00 | 0 | +0.00 | +0.00 | +0.00 | +0.00 |
| Clearance inside the combination | C0_combined_with_2R · V1 → C1_combined · V1 | 0 | +14 / -0 | 13 | -4.34 | 0 | +0.00 | -4.34 | -7.69 | -7.79 |
| Seller k=2 inside the combination | C1_combined · V1 → C2_combined_seller_k2 · V1 | 0 | +4 / -0 | 3 | -1.06 | 0 | +0.00 | -1.06 | -1.60 | -1.27 |
| Seller k=3 inside the combination | C1_combined · V1 → C3_combined_seller_k3 · V1 | 0 | +11 / -0 | 10 | -0.29 | 1 | -1.17 | +0.88 | -1.34 | -2.64 |
| Duration inside the combination | C1_combined · V1 → C4_combined_80 · V1 | 1850 | +12 / -2 | 10 | -0.16 | 2 | +0.39 | -0.55 | -1.95 | -2.70 |
| Clearance inside the combination | C0_combined_with_2R · ENGINE → C1_combined · ENGINE | 0 | +81 / -0 | 65 | -5.38 | 0 | +0.00 | -5.38 | -21.40 | -22.62 |
| Seller k=2 inside the combination | C1_combined · ENGINE → C2_combined_seller_k2 · ENGINE | 0 | +45 / -0 | 40 | -8.39 | 1 | +1.77 | -10.17 | -20.56 | -16.52 |
| Seller k=3 inside the combination | C1_combined · ENGINE → C3_combined_seller_k3 · ENGINE | 0 | +91 / -0 | 80 | -12.52 | 4 | +1.29 | -13.82 | -33.30 | -20.15 |
| Duration inside the combination | C1_combined · ENGINE → C4_combined_80 · ENGINE | 1850 | +43 / -5 | 30 | -16.13 | 6 | +6.22 | -22.35 | -27.63 | -11.79 |
| Trend inside the combination | C1_combined · V1 → C5_combined_60m_not_down · daily_up_60m_not_down:1 | 0 | +26 / -0 | 20 | +26.98 | 1 | +1.82 | +25.16 | +20.25 | +5.19 |
| Trend inside the combination | C1_combined · V1 → C6_combined_daily_only · daily_up_60m_info_only:1 | 0 | +43 / -0 | 34 | +37.28 | 1 | +1.82 | +35.46 | +25.14 | +2.29 |
<!-- /attribution -->

Reading it:

| Restriction | Coverage | Money |
|---|---|---|
| Trend alignment (k=1 looser) | adds 10 to 20 eligible opportunities to V1's 2 | adds most of the R, **almost all overnight** (intraday change is small) |
| Trend swing width k=2, k=3 | changes which trades pass | the sign depends largely on losing the single +8.72R baseline trade |
| Seller-zone width | adds trades | added trades lost in every case |
| Seller 2R clearance removed | adds many trades | added trades lost; worse intraday |
| Pattern duration 80 | alone: many more patterns, no extra V1 entry; inside the combination: 12 more eligible under V1 trend | alone: none under V1; added trades negative elsewhere |
| Multiple mothers | extra mothers, no change in eligibility | none |
| Cross-session | 636 more pattern closes, 1 more V1 entry | one trade, not meaningful |

**What V1 would have objected to in the C5 and C6 trades** (a trade can have several objections; "only" = a single one):

<!-- tags -->
| What V1 would object to | C5 n | C5 sum R | C6 n | C6 sum R |
|---|---|---|---|---|
| V1 would also allow it | 1 | +8.72 | 1 | +8.72 |
| d117 structure not up | 18 | +26.31 | 32 | +36.61 |
| legacy trend down | 0 | +0.00 | 14 | +10.29 |
| no V1-shaped pattern at this close | 5 | +3.13 | 5 | +3.13 |
| only: V1 would also allow it | 1 | +8.72 | 1 | +8.72 |
| only: d117 structure not up | 8 | +19.96 | 8 | +19.96 |
| only: no V1-shaped pattern at this close | 5 | +3.13 | 5 | +3.13 |
| only: seller nearer than 2R | 10 | -6.76 | 10 | -6.76 |
| seller nearer than 2R | 20 | -0.41 | 25 | +6.21 |
<!-- /tags -->

Only 1 of these trades passes V1, and it is the largest winner (+8.72R). The effects of reclaimed zones, cross-session,
three-candle and multiple mothers inside the combinations cannot be separated without new configurations, which were not
run.

## 8. Dataset and independence limitations

- 99 stocks, 2026-07-15 to 08-31, one market stretch. 34 development and 65 previously examined stocks; **none
  independent**. Earlier exam days of the added stocks were not removed, and B002/B003 overlap is unchecked.
- C5 and C6 were singled out because they looked positive, out of about 70 views. This audit is about those two, so it
  inherits that selection. Its ranges do not correct for it.
- Trades cluster in time (14 sessions for C5, 19 for C6) and share market moves.
- Hypothetical fills on 5m candles; order inside a candle unknown; no spread, size, halt or auction modelling.
- The seller-zone, trend and pattern settings come from AI interpretations and engineering proxies, not teacher rules.
- **Exit rules differ from the project's forward method** (`forward/FORWARD_METHOD_V1.md`): there the stop works on a
  15m close below it (marked as teacher-derived), while this experiment used an intrabar touch stop. The earnings
  restriction below was also not applied.
- Per-stock and per-trade rows are private and not committed.

## 9. Recommended next action

**Check which overnight gap trades were held through an earnings announcement.** This tests a source rule, not a new
parameter. It needs earnings dates, which I do not use anywhere in the project code, so it needs your yes: looking them
up sends stock symbols to an outside service, or you supply a calendar.

What I found about holding overnight (searched: PTDP protocol and gate, risk policy, mission, methodology integrity,
acceptance criteria, `core/methodology_v12.py`, decision log, methodology knowledge, and files mentioning overnight):

| Source | What it says |
|---|---|
| `CANDLES_VOLUME_RULES.md`, `research/MARKET_FILTERS.md` | teacher: nothing is held overnight before an earnings announcement |
| `forward/FORWARD_METHOD_V1.md` D6 | owner rule: a position carried overnight is evaluated the next session |
| same file, D4 | the 3-session time limit is an engineering choice |
| `V1_INTEGRATION_AND_AUDIT.md` | carrying a 15m entry overnight was left for expert judgment |

So carrying a position is not banned in what I found, but it is not settled for 15m entries either. After the earnings
check, any further measurement needs the exit rules frozen first (including the close-based stop) and data created after
that freeze, with your broker's real costs. I do not recommend any configuration, and no parameter search.

## Reproduce

```
PYTHONPATH=scripts:. python scripts/v2_audit_report.py
python -m unittest core.test_v2_audit core.test_v2_hypothesis
```
