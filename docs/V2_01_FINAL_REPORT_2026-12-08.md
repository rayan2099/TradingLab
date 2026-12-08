# V2-HYPOTHESIS-01: final report (D-126 to D-128, 2026-12-08)

**Closed. Development research only. Nothing is promoted. V1 is unchanged and stays the only active strategy.
`$0.00`, no new model call on any chart, trade or case, no paper or live order, no PTDP activation, no sealed data.**

## Bottom line

1. **No configuration is shown to be profitable.** V1 itself allowed 2 entries from 1,479 patterns, which says nothing
   about performance either way.
2. The two looser-trend mixes (C5, C6) looked positive. With a same-day exit they are about zero or below (-0.01R and
   -0.07R per trade), which does not show any positive same-day expectancy.
3. **The teacher's earnings practice, applied as an exit rule, cuts their result but does not remove it:** C5 +0.92R to
   +0.63R, C6 +0.87R to +0.48R. All their 95% ranges now include zero.
4. What remains still rests on a few overnight gaps in stocks that had already announced.

R is the net result divided by the money risked from entry to stop. C5 and C6 are not V1.

## ملخص بالعربية

- لم تثبت ربحية أي توليفة، ولم يُعتمد أي تغيير على V1.
- نتيجة C5 وC6 الموجبة تختفي تقريباً عند الخروج في نفس الجلسة.
- تطبيق ما ذكره الأستاذ عن عدم المبيت بسهم لم يعلن أثناء فترة الإعلانات يخفض النتيجة ولا يلغيها، ونطاقات الثقة تشمل الصفر.
- ما ذكره الأستاذ هو طريقته الشخصية في إدارة المحفظة، وقيّده في أكثر من موضع بالأسهم ذوات الأعلام.

## 1. Methodological fidelity

| Element tested | Standing |
|---|---|
| Fakey geometry, buyer zones, seller zones, trend alignment as coded in V1 | the project's V1 implementation, with known open interpretations |
| Seller or buyer swing width k=2, k=3; 2R gate off | engineering proxies, prompted by AI interpretations, not teacher rules |
| Reclaimed zones, all mothers, cross-session, three-candle, 80 candles | research hypotheses from AI interpretations or open questions |
| Looser trend rules (C5, C6) | research variants; they relax the owner's D-117 requirement |
| Earnings exit rule | teacher's stated personal practice; the season boundary is my definition |
| Intrabar touch stop, 2R target, 3-session limit | engineering. The project's forward method uses a 15m-close stop, marked teacher-derived |

No part of V2 is teacher-certified. No qualified human expert has reviewed it.

## 2. Pattern eligibility

99 development stocks, 2026-07-15 to 08-31. With every change off, the research copy matched frozen V1 on 347,568
closes with no difference.

- V1: 1,479 completed 15m patterns, **2** eligible. Blocked: 1,400 by the daily and 60m trend rule, 1,032 by a seller
  zone closer than 2R (one pattern can fail several gates).
- Pattern changes add many patterns and few entries: cross-session +636 patterns and 1 more V1 entry; 80 candles +598
  and none; all mothers no change in eligibility.
- Removing the 2R gate or widening seller highs adds entries, and the total R falls.
- Looser trend alignment adds the most R, almost all of it overnight.
- The earnings rule is an exit rule, so it changes no eligibility. It frees some stocks earlier, which changes a few
  later trades.

## 3. Financial expectancy (primary costs)

| | Completed | Original | Same-day exit | With earnings rule |
|---|---|---|---|---|
| V1 | 1 | +8.72R (one trade) | +0.57R (2 trades) | +8.72R (one trade) |
| C5 | 34 | +0.92R | -0.01R | +0.63R |
| C6 | 48 | +0.87R | -0.07R | +0.48R |
| Every pattern, only the 3% limit | 979 | -0.20R | -0.33R | -0.24R |

Fewer than 30 completed trades is descriptive only. Details for C5 and C6:

<!-- focus -->
| Config | Rule | n | Wins | Sum R | Mean R | Median R | Profit factor | Low cost | Stress | 95% range, by stock | 95% range, by session |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C5 | Original | 34 | 18 | +31.41 | +0.92 | +1.70 | +2.54 | +1.16 | +0.66 | +0.11 to +1.86 | -0.00 to +1.70 |
| C5 | With earnings rule, unknown hour = after close | 34 | 17 | +21.44 | +0.63 | +0.04 | +2.19 | +0.87 | +0.36 | -0.02 to +1.41 | -0.13 to +1.33 |
| C5 | With earnings rule, unknown hour = before open | 34 | 17 | +21.44 | +0.63 | +0.04 | +2.19 | +0.87 | +0.36 | -0.02 to +1.41 | -0.13 to +1.33 |
| C5 | Same-day exit for every trade | 37 | 14 | -0.47 | -0.01 | -0.30 | +0.97 | +0.22 | -0.28 | -0.35 to +0.36 | -0.38 to +0.34 |
| C6 | Original | 48 | 25 | +41.70 | +0.87 | +1.43 | +2.30 | +1.14 | +0.57 | +0.21 to +1.58 | -0.10 to +1.60 |
| C6 | With earnings rule, unknown hour = after close | 48 | 25 | +22.94 | +0.48 | +0.06 | +1.85 | +0.75 | +0.18 | -0.05 to +1.07 | -0.15 to +0.99 |
| C6 | With earnings rule, unknown hour = before open | 48 | 25 | +22.94 | +0.48 | +0.06 | +1.85 | +0.75 | +0.18 | -0.05 to +1.07 | -0.15 to +0.99 |
| C6 | Same-day exit for every trade | 51 | 20 | -3.37 | -0.07 | -0.46 | +0.85 | +0.20 | -0.36 | -0.35 to +0.25 | -0.34 to +0.21 |
<!-- /focus -->

## 4. Execution assumptions

- Entry at the next 5m open; stop at the pattern low, hit intrabar; target 2R; a gap through a level fills at that open;
  both levels in one candle counts as the stop; time exit at the close of the third later session.
- Costs per side: low 0% + 0.02% slippage, **primary 0.15% + 0.05%**, stress 0.15% + 0.25%. Corrected stress applies
  costs to a fixed trade (`ERR-033`); the original flawed figures are preserved in the first report.
- Same-day and earnings exits sell at the open of the session's last 5m candle (15:55), a price that exists in the data.
- Stops are tight (C5 and C6 median 1.6% to 1.7%), so costs are about 0.27 to 0.30R per trade.
- Not modelled: spread, size, halts, auction fills, your broker's real fees.

## 5. Overnight dependency

- Original rule: overnight gaps give +27.6R of C5's +31.4R net and +42.6R of C6's +41.7R.
- Without the best 3 sessions little is left; without the best 10 trades both are negative.
- Under the earnings rule, 2 of C5's 6 overnight gap wins and 4 of C6's 10 are cut. The 4 and 6 that remain give +18.8R
  of +21.4R (C5) and +24.2R of +22.9R (C6).
- So the remaining positive average is still an overnight effect, on a small number of events.

## 6. Earnings restrictions

### What the teacher said (his own messages in the course group)

| Message | Date | Words | What it covers |
|---|---|---|---|
| `g#4765` | 2025-07-20 | «بالنسبة لي شخصيا ... فلا أدع السوق يغلق وعندي بالمحفظة سهم من ذوات الأعلام» | results period; flagged stocks; not held at the close |
| `g#5705` | 2025-07-26 | «لا يغلق السوق وفي محفظتي سهم من ذوات الاعلام في فترة الاعلانات» | the same, called his way of managing the portfolio |
| `g#5953` | 2025-07-29 | «فقررت عدم الاحتفاظ بسهم من ذوات الاعلان أوقات الاعلانات» | his own decision; "ذوات الاعلان" is probably "ذوات الأعلام" |
| `g#7445` | 2025-08-11 | «وهذا ما اعمله وقت الاعلانات ما ينام سهم بالمحفظة يكون ما أعلن» | announcement time; any stock that has not announced is not held overnight |

Against your four options:

- **Opening a position before an announcement:** not prohibited by these words.
- **Holding through an announcement:** covered, as part of the last item below.
- **Trading during an earnings session:** not prohibited.
- **The condition actually stated:** in announcement time, do not keep overnight a stock that has not yet announced (or,
  in the narrower statements, a flagged stock). It is framed as his own practice, not an order to students.

"Flagged stocks" (ذوات الأعلام) I understand to be the Saudi market's marking of companies with accumulated losses; the
messages do not define it. It has no US equivalent, so I did not map it. **Under the narrow reading no US trade is
affected and the original figures stand. The rule-applied figures use the broad `g#7445` reading.**

`CANDLES_VOLUME_RULES.md` cites `g#3551` for this; that message is about sectors he avoids, not earnings. A dated note
was added there.

### Data used

A public earnings calendar was queried **by date only**, so no stock symbol was sent to it. Afterwards, searches for
company releases sent the symbol or company name and the quarter, for 17 development stocks. No strategy setting,
trade, decision, case date or statement about project membership was sent.

**One point you should know:** 3 of those 17 are development stocks that also supply a case in the frozen 23-case set.
If you count them as protected examination symbols, searching them went beyond your condition. The queries read like any
earnings lookup and did not link them to the set. No stock from the 12-stock evaluation reserve was searched.

- Calendar: `https://api.nasdaq.com/api/calendar/earnings?date=YYYY-MM-DD`, every weekday 2026-07-01 to 09-30.
- These are **actual dates known afterwards**. The rule only asks whether results were already public at a given close,
  so no later information enters a decision. Schedules announced in advance were found for a few stocks and were not
  needed.
- The calendar gives no hour. Where the hour was not established, "after close" and "before open" were both computed.
- Date, hour, source URL and source grade per checked stock are in a private file on your Desktop.
- Sources were read through search results and summaries, not opened page by page. Hours are therefore weaker evidence
  than dates; one hour rests on an aggregator only.
- Not checked individually: the other stocks, which rest on the calendar alone. One stock has no date at all; treating
  it as pending or not does not change C5 or C6.

<!-- coverage -->
| Item | Count |
|---|---|
| Development stocks | 99 |
| With a date (calendar 1 July to 30 September 2026, or a company release) | 98 |
| Without any date (insufficient evidence) | 1 |
| Without a date and with at least one hypothetical trade | 1 |
| Release hour supplied by the calendar | 0 |
| Stocks checked against a release, filing or notice | 16 |
| Of those in the calendar, date confirmed | 15 of 15 |
| Of those checked, release hour established | 7 |
| Of those checked, advance schedule notice also found | 5 |
<!-- /coverage -->

### Effect on the C5 and C6 trades

<!-- affected -->
| Config | Group | Original trades | Original sum R | Same trades with the rule (sum R) | Not taken with the rule |
|---|---|---|---|---|---|
| C5 | All original trades | 34 | +31.41 | +21.44 | 0 |
| C5 | Carried overnight | 21 | +29.56 | +19.60 | 0 |
| C5 | Changed by the rule | 7 | +7.94 | -2.03 | 0 |
| C5 | Held across the release | 1 | -1.42 | -0.82 | 0 |
| C5 | Overnight gap wins | 6 | +30.21 | +18.87 | 0 |
| C5 | Gap wins held across the release | 0 | +0.00 | +0.00 | 0 |
| C5 | Gap wins removed by the rule | 2 | +11.45 | +0.11 | 0 |
| C5 | Gap wins not affected | 4 | +18.76 | +18.76 | 0 |
| C6 | All original trades | 48 | +41.70 | +22.94 | 0 |
| C6 | Carried overnight | 31 | +39.52 | +20.76 | 0 |
| C6 | Changed by the rule | 12 | +16.09 | -2.67 | 0 |
| C6 | Held across the release | 3 | +1.40 | -0.24 | 0 |
| C6 | Overnight gap wins | 10 | +47.65 | +23.62 | 0 |
| C6 | Gap wins held across the release | 1 | +4.12 | +0.08 | 0 |
| C6 | Gap wins removed by the rule | 4 | +23.42 | -0.60 | 0 |
| C6 | Gap wins not affected | 6 | +24.23 | +24.23 | 0 |
<!-- /affected -->

"Held across the release" counts trades that actually sat through the announcement, seen afterwards. It is very few.
Most trades the rule cuts were held days **before** an announcement.

### Does it change the conclusion?

**It changes the size, not the decision.** Both averages fall by roughly a third to a half, and the ranges that excluded
zero by stock now include it. The conclusion stays: not shown to be profitable, nothing to promote.

### Every configuration

<!-- views -->
| View | Original n | Carried overnight | Changed by rule (late) | Changed (early) | Held across the release | Original mean R | With rule, late | With rule, early | Late, unknown stocks pending | Same-day for all | With rule, stress | n with rule |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +8.72 | +8.72 | +8.72 | +0.57 | +8.06 | 1 |
| B0 · ENGINE | 20 | 10 | 2 | 2 | 0 | +1.40 | +0.84 | +0.84 | +0.84 | +0.05 | +0.49 | 20 |
| B0_5m · V1 | 23 | 6 | 4 | 2 | 0 | -0.20 | -0.27 | -0.24 | -0.27 | -0.58 | -0.79 | 23 |
| B0_5m · ENGINE | 211 | 41 | 16 | 12 | 2 | -0.49 | -0.50 | -0.49 | -0.50 | -0.66 | -1.03 | 210 |
| T_trend_grid · strict_both:1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +8.72 | +8.72 | +8.72 | +0.57 | +8.06 | 1 |
| T_trend_grid · daily_up_60m_not_down:1 | 10 | 7 | 2 | 2 | 0 | +3.18 | +2.05 | +2.05 | +2.05 | +0.38 | +1.70 | 10 |
| T_trend_grid · daily_up_60m_info_only:1 | 20 | 13 | 4 | 4 | 1 | +1.72 | +0.81 | +0.81 | +0.81 | +0.07 | +0.45 | 20 |
| T_trend_grid · strict_both:2 | 2 | 1 | 0 | 0 | 0 | +0.24 | +0.24 | +0.24 | +0.24 | -0.12 | -0.19 | 2 |
| T_trend_grid · daily_up_60m_not_down:2 | 11 | 7 | 3 | 3 | 1 | +0.45 | +0.11 | +0.11 | +0.11 | +0.03 | -0.20 | 11 |
| T_trend_grid · daily_up_60m_info_only:2 | 15 | 8 | 3 | 3 | 1 | +0.59 | +0.34 | +0.34 | +0.34 | +0.10 | +0.04 | 15 |
| T_trend_grid · strict_both:3 | 1 | 1 | 0 | 0 | 0 | +1.96 | +1.96 | +1.96 | +1.96 | +0.56 | +1.66 | 1 |
| T_trend_grid · daily_up_60m_not_down:3 | 9 | 5 | 1 | 1 | 1 | -0.25 | -0.05 | -0.05 | -0.05 | +0.10 | -0.36 | 9 |
| T_trend_grid · daily_up_60m_info_only:3 | 12 | 5 | 1 | 1 | 1 | -0.23 | -0.09 | -0.09 | -0.09 | +0.04 | -0.38 | 12 |
| H1_no_2R · V1 | 11 | 7 | 3 | 2 | 2 | +0.17 | +0.15 | +0.33 | +0.15 | -0.55 | -0.16 | 11 |
| H1_no_2R · ENGINE | 69 | 42 | 19 | 18 | 3 | +0.31 | +0.07 | +0.10 | +0.07 | -0.24 | -0.22 | 70 |
| H2_seller_k2 · V1 | 3 | 2 | 0 | 0 | 0 | +2.03 | +2.03 | +2.03 | +2.03 | -0.12 | +1.67 | 3 |
| H2_seller_k2 · ENGINE | 34 | 20 | 5 | 5 | 0 | +0.50 | +0.14 | +0.14 | +0.14 | -0.13 | -0.17 | 34 |
| H2_seller_k3 · V1 | 7 | 3 | 1 | 1 | 0 | +0.07 | +0.28 | +0.28 | +0.28 | -0.58 | -0.05 | 7 |
| H2_seller_k3 · ENGINE | 61 | 35 | 12 | 12 | 0 | +0.27 | +0.08 | +0.08 | +0.07 | -0.14 | -0.21 | 61 |
| H2_buyer_k2 · ENGINE | 19 | 10 | 3 | 3 | 0 | +1.18 | +0.55 | +0.55 | +0.55 | +0.12 | +0.23 | 19 |
| H2_buyer_k3 · ENGINE | 21 | 12 | 3 | 3 | 0 | +1.33 | +0.75 | +0.75 | +0.75 | +0.21 | +0.38 | 21 |
| H3_reclaimed_zones · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +8.72 | +8.72 | +8.72 | +0.57 | +8.06 | 1 |
| H3_reclaimed_zones · ENGINE | 20 | 11 | 3 | 3 | 0 | +1.51 | +0.86 | +0.86 | +0.86 | +0.04 | +0.52 | 20 |
| H4_all_mothers · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +8.72 | +8.72 | +8.72 | +0.57 | +8.06 | 1 |
| H4_all_mothers · ENGINE | 20 | 10 | 2 | 2 | 0 | +1.40 | +0.84 | +0.84 | +0.84 | +0.05 | +0.49 | 20 |
| H5_cross_session · V1 | 2 | 2 | 0 | 0 | 0 | +5.29 | +5.29 | +5.29 | +5.29 | +0.71 | +4.88 | 2 |
| H5_cross_session · ENGINE | 23 | 12 | 3 | 3 | 0 | +1.20 | +0.77 | +0.77 | +0.77 | +0.05 | +0.45 | 23 |
| H6A_three_candle · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +8.72 | +8.72 | +8.72 | +0.57 | +8.06 | 1 |
| H6A_three_candle · ENGINE | 25 | 11 | 2 | 2 | 0 | +1.36 | +0.91 | +0.91 | +0.91 | +0.17 | +0.55 | 25 |
| H6A_three_candle_5m · V1 | 23 | 6 | 4 | 2 | 0 | -0.20 | -0.27 | -0.24 | -0.27 | -0.58 | -0.79 | 23 |
| H6A_three_candle_5m · ENGINE | 222 | 42 | 17 | 13 | 2 | -0.46 | -0.49 | -0.48 | -0.49 | -0.63 | -1.02 | 221 |
| H6B_separate_sweep · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +8.72 | +8.72 | +8.72 | +0.57 | +8.06 | 1 |
| H6B_separate_sweep · ENGINE | 20 | 10 | 2 | 2 | 0 | +1.40 | +0.84 | +0.84 | +0.84 | +0.05 | +0.49 | 20 |
| H6B_separate_sweep_5m · V1 | 22 | 6 | 4 | 2 | 0 | -0.13 | -0.20 | -0.17 | -0.20 | -0.53 | -0.70 | 22 |
| H6B_separate_sweep_5m · ENGINE | 203 | 40 | 16 | 12 | 2 | -0.49 | -0.51 | -0.49 | -0.51 | -0.66 | -1.03 | 202 |
| H7_duration_80 · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +8.72 | +8.72 | +8.72 | +0.57 | +8.06 | 1 |
| H7_duration_80 · ENGINE | 24 | 14 | 3 | 3 | 0 | +0.92 | +0.54 | +0.54 | +0.54 | -0.05 | +0.21 | 24 |
| H4L_all_mothers_80 · V1 | 1 | 1 | 0 | 0 | 0 | +8.72 | +8.72 | +8.72 | +8.72 | +0.57 | +8.06 | 1 |
| H4L_all_mothers_80 · ENGINE | 24 | 14 | 3 | 3 | 0 | +0.92 | +0.54 | +0.54 | +0.54 | -0.05 | +0.21 | 24 |
| C0_combined_with_2R · V1 | 2 | 2 | 0 | 0 | 0 | +5.29 | +5.29 | +5.29 | +5.29 | +0.71 | +4.88 | 2 |
| C0_combined_with_2R · ENGINE | 26 | 13 | 4 | 4 | 0 | +1.32 | +0.88 | +0.88 | +0.88 | +0.21 | +0.54 | 26 |
| C1_combined · V1 | 15 | 9 | 3 | 2 | 2 | +0.42 | +0.40 | +0.53 | +0.40 | -0.35 | +0.12 | 15 |
| C1_combined · ENGINE | 91 | 51 | 22 | 22 | 2 | +0.32 | +0.10 | +0.10 | +0.10 | -0.18 | -0.18 | 92 |
| C2_combined_seller_k2 · V1 | 18 | 11 | 5 | 4 | 2 | +0.29 | +0.26 | +0.37 | +0.26 | -0.36 | +0.00 | 18 |
| C2_combined_seller_k2 · ENGINE | 130 | 79 | 33 | 33 | 3 | +0.14 | -0.04 | -0.04 | -0.04 | -0.25 | -0.31 | 131 |
| C3_combined_seller_k3 · V1 | 24 | 14 | 7 | 6 | 3 | +0.30 | +0.21 | +0.29 | +0.21 | -0.32 | -0.06 | 25 |
| C3_combined_seller_k3 · ENGINE | 167 | 102 | 42 | 42 | 4 | +0.09 | -0.03 | -0.03 | -0.03 | -0.21 | -0.30 | 169 |
| C4_combined_80 · V1 | 23 | 15 | 5 | 4 | 2 | +0.25 | +0.32 | +0.41 | +0.32 | -0.35 | +0.08 | 23 |
| C4_combined_80 · ENGINE | 115 | 66 | 28 | 28 | 2 | +0.06 | -0.06 | -0.06 | -0.06 | -0.24 | -0.32 | 116 |
| C5_combined_60m_not_down · daily_up_60m_not_down:1 | 34 | 21 | 7 | 7 | 1 | +0.92 | +0.63 | +0.63 | +0.63 | -0.01 | +0.36 | 34 |
| C6_combined_daily_only · daily_up_60m_info_only:1 | 48 | 31 | 12 | 12 | 3 | +0.87 | +0.48 | +0.48 | +0.48 | -0.07 | +0.18 | 48 |
| R0_pattern_only · none | 979 | 608 | 327 | 318 | 24 | -0.20 | -0.24 | -0.24 | -0.24 | -0.33 | -0.54 | 995 |
<!-- /views -->

## 7. Unresolved uncertainties

- Whether `g#7445` is a general rule or shorthand for the flagged-stock habit.
- When "announcement time" starts and ends. I used: from the end of a fiscal quarter until that company announces.
- Applying a Saudi-market practice to US stocks. He says his own US experience is none (`g#4222`).
- Close-based against intrabar stop; whether a 15m entry should be carried overnight at all.
- Which timeframes must trend up, what makes a seller zone significant, which mother candle sets the stop.
- Data: one seven-week stretch, 65 previously examined stocks, no independence, B002/B003 overlap unchecked.
- C5 and C6 were picked from about 70 views because they looked good; no range corrects for that.

## Record

| Item | Where |
|---|---|
| Experiment results and tables | `V2_01_RESULTS_2026-12-08.md`, `V2_01_RESULTS_TABLES.md` |
| Robustness audit | `V2_01_ROBUSTNESS_AUDIT_2026-12-08.md` |
| Frozen manifest | `V2_01_MANIFEST.json` |
| Earnings rule, fixed before results | `V2_01_EARNINGS_METHOD_D128.md` |

Reproduce: `PYTHONPATH=scripts:. python scripts/v2_earnings_report.py --fill docs/V2_01_FINAL_REPORT_2026-12-08.md`
(needs the private data folder).

## Addendum: owner closure (`D-129`, 2026-12-08)

V2-HYPOTHESIS-01 is formally closed by the owner. No configuration is promoted. V1 and all results are preserved. No
further Fakey-only parameter optimization. The perception code (`core/perception.py`, `core/zone_verifier.py`) is kept
for the wider system.

**Accepted distinction:** what the teacher described is their own overnight-holding practice, not a universal trading rule.
Both readings stay on record: broad (`g#7445`, no stock that has not announced is held overnight in results time) and
narrow (`g#4765`, `g#5705`, `g#5953`, flagged stocks, ذوات الأعلام).

**Earnings-date limitations**
- Source: mostly one public calendar, not checked company by company; 16 stocks were checked through search-result
  summaries rather than the filings.
- Point in time: the dates were collected afterwards. The rule asks only whether a company had already announced, but
  no record exists of what a calendar showed in advance on each day.
- Missing: no announcement hour from the calendar; one stock has no date.
