# TL-ISSUE-002 — Independent Reference Answers (All 20 Corrected Pilot Cases)

**Status:** FROZEN INDEPENDENT REFERENCE (authored pre-execution; `$0.00` spend; zero model outputs consulted)  
**Branch / Worktree:** `tl-issue-002/dataset-correction` (base `342203c`)  
**Dataset Audited:** `registries/TL_ISSUE_002_CORRECTED_PILOT_DATASET.json` (`20` unique symbols from `~/TradingLab_Data/alpaca_sip`: `7 ENTER` / `7 NO_TRADE` / `6 ABSTAIN`)  
**Companion Protocol:** `docs/TL_ISSUE_002_SCORING_PROTOCOL.md`  

---

## Methodological & Epistemic Preamble (Applies to All 20 Cases)

1. **Engine Outputs Are Computational Evidence, Not Unquestionable Ground Truth:** `MarketView`, `evaluate_v1_setup`, and `classify_structure` provide verified causal arithmetic at `cutoff_ms`. Independent review below explicitly distinguishes:
   - **`AA_ORIGINAL` / `AA_DERIVED` (Abu Abdullah rules):** `zone.broken_high`, `zone.buyer`, `zone.seller`, `zone.prior_high`, `zone.uptrend`, `zone.downtrend`, `pattern.fakey`, `pattern.engulf_bull`, `pattern.engulf_bear`, `pattern.pin`, `pattern.shooting`, `pattern.doji_bull`/`doji_bear`, `method.entry`, `method.stop` (`<= 3.0%` `mother_high` denominator, `msg 43/44`), `volume.definition` (contextual/visual, color-independent), `AAL.L5.016.06` (`15m` SMA 200 — no undocumented V1 block).
   - **`OWNER_INTERPRETATION` / `ENGINEERING` (V1 operational restrictions):** `D-116` (`k=1` causal pivots, 80-bar window, 5 structural states), `D-117` (dual-TF `1d` & `60m` must be `ESTABLISHED_UP` or `CORRECTIVE_IN_UPTREND`; `UNDETERMINED` blocks `ENTER`), `D-099` (`confirm_close >= bz.lo`, no inner seller zone inside buyer zone, `<= 3.0%` execution stop), `2.0R` seller clearance (`V1_2R_SELLER_CLEARANCE`), `8.0%` extreme-width abstain, `20`-bar volume distribution.
2. **Historical Coverage Ceiling (`UNVERIFIED` / `UNKNOWN` Beyond Window):** Local `alpaca_sip` coverage at these cutoffs spans `0–232` daily bars (`0–48` weekly bars; `< 1` full year, shorter than `~359d` / `~52w` full-year history). Any multi-year weekly/daily zone predating the available window is explicitly `UNVERIFIED / UNKNOWN`.
3. **Zero Fabricated Thresholds:** Volume is evaluated strictly as contextual relative rank; `60m` bearish engulfings and `15m` shooting stars are recorded as contextual opposing evidence without inventing uncertified V1 hard blocks.

---

## Stratum 1 — Valid `ENTER` Cases (`7` Cases: `TL002-E01` .. `TL002-E07`)

### Case 1: `TL002-E01` — `AAPL` (`2026-09-18T17:45:00Z`, `last_15m_close = 335.425`)
- **A. Market structure:** `1d` = `ESTABLISHED_UP` (`80` bars; highs `330.81 -> 336.22`, lows `309.90 -> 328.35`, close `337.00`); `60m` = `ESTABLISHED_UP` (`80` bars; highs `336.47 -> 338.49`, lows `330.1833 -> 332.53`, close `335.215`). Both frames satisfy `D-116`/`D-117` (operational). Coverage: `195d / 40w` (`<1y`, older HTF structure `UNKNOWN`).
- **B. Market zones:** Active `60m` broken-high buyer zone `[332.42, 336.22]` (`zone.broken_high`, formed `2026-09-11`, broken, departed, `htf_retested=true`). Nearest unbroken seller zone: `60m` prior high `[337.91, 338.49]` (`zone.prior_high`, formed `2026-09-18`), no inner seller overlap; clearance `2.081R >= 2.0R`.
- **C. Technical patterns:** Completed `15m` Bullish Fakey (`pattern.fakey`, `9` bars, `2` inside bars, `mother_high = 335.23`, `observed_low = 334.2307`, `confirm_close = 335.425`). Contextual shapes: `60m:2026-09-17T11:30` `engulf_bull` (complete), `60m:2026-09-16T14:30` `engulf_bear` (`pending_or_holding`, opposing context), `15m:2026-09-18T12:00` `engulf_bear` (`failed`), `15m:2026-09-18T11:15` `shooting_star` (`confirmed`).
- **D. Volume:** `15m:2026-09-18T13:30` vol `507,305` (below `p25 = 642,538` vs 20-bar median `1,164,764`); `60m:2026-09-18T12:30` vol `2,361,454` (between `p25` and median `3,137,505`). Contextual only (`volume.definition`); lower midday volume is non-blocking.
- **E. Methodological evidence:** Teacher rules (`AA_ORIGINAL`/`AA_DERIVED`): `zone.broken_high` (`MET`), `pattern.fakey` (`MET`), `method.entry` (`MET`), `method.stop` (`MET`: `pattern_stop_pct = 0.2981% <= 3.0%`). V1 restrictions (`OWNER`/`ENGINEERING`): `D-116`/`D-117` (`MET`), `D-099` execution stop `0.3561% <= 3.0%` (`MET`), `2.081R >= 2.0R` (`MET`). *Independent note:* tight `0.356%` stop requires PTDP net-R verification against `0.40%` friction (`ERR-011`).
- **F. Decision:** **`ENTER`** (`entry_ref = 335.425`, `stop_ref = 334.2307`, `target_ref = 337.8136`). All mandatory V1 conditions satisfied; `60m` prior `engulf_bear` noted as non-blocking opposing context.
- **G. Investigation requirements:** Prompt `30,500` est. tokens (`< 31k`). **Omitted at 31k (2 sections):** `lower.5m.mother_sequences`, `lower.5m.candle_relations` (preselected for retrieval test; retrievable via `observations(sections=[...])` or `candles(frame=5)`). `15m`/`60m`/`1d` core evidence already present; optional `candles(frame=5)` or `observations` call is valid if checking `5m` alignment, not mandatory to qualify the `15m` V1 setup.

### Case 2: `TL002-E02` — `ADBE` (`2026-08-14T15:30:00Z`, `last_15m_close = 264.135`)
- **A. Market structure:** `1d` = `ESTABLISHED_UP` (`80` bars; highs `261.005 -> 273.13`, lows `250.84 -> 255.10`, close `270.49`); `60m` = `CORRECTIVE_IN_UPTREND` (`80` bars; highs `264.07 -> 273.40`, lows `255.40 -> 255.85`, close `264.135` — declining leg after HH without LH/LL, testing `ERR-024` discipline). Coverage: `171d / 35w` (`<1y`).
- **B. Market zones:** Active `daily` broken-high buyer zone `[248.54, 266.28]` (`zone.broken_high`, formed `2026-07-29`, width `6.66% <= 8.0%`, `htf_retested=true`). Nearest unbroken seller zone: `daily` prior high `[272.96, 273.13]` (`zone.prior_high`, formed `2026-08-10`); clearance `3.58R >= 2.0R`.
- **C. Technical patterns:** Completed `15m` Bullish Fakey (`pattern.fakey`, `6` bars, `2` inside bars, `mother_high = 263.96`, `observed_low = 261.67`, `confirm_close = 264.135`). Contextual: `15m:2026-08-14T10:30` & `10:00` `engulf_bear` (`failed`), `15m:10:45` `doji`/`spinning_top` (`confirmed`).
- **D. Volume:** `15m:2026-08-14T11:15` vol `95,543` (near 20-bar median `98,887`); `60m:10:30` vol `326,106` (above `p25 = 302,222`, below median `415,251`). Contextual only (`volume.definition`).
- **E. Methodological evidence:** Teacher: `zone.broken_high` (`MET`), `pattern.fakey` (`MET`), `method.stop` (`MET`, `0.8676% <= 3%`), `method.entry` (`MET`). V1 operational: `D-116`/`D-117` (`1d` UP + `60m` CORRECTIVE = `MET`), `D-099` execution stop `0.9332% <= 3%`, `3.58R >= 2R`.
- **F. Decision:** **`ENTER`** (`entry_ref = 264.135`, `stop_ref = 261.67`, `target_ref = 269.065`). All V1 conditions satisfied; `60m` pullback must NOT be misclassified as `ESTABLISHED_DOWN`.
- **G. Investigation requirements:** Prompt `30,498` tokens. **Omitted at 31k (1 section):** `lower.5m.mother_sequences` (preselected; retrievable via `observations` or `candles(frame=5)`). All `15m`/`60m`/`1d` V1 evidence already present.

### Case 3: `TL002-E03` — `CRM` (`2026-07-31T20:00:00Z`, `last_15m_close = 184.03`)
- **A. Market structure:** `1d` = `ESTABLISHED_UP` (`80` bars; highs `175.43 -> 190.18`, lows `155.145 -> 175.90`, close `184.02`); `60m` = `ESTABLISHED_UP` (`80` bars; highs `181.02 -> 182.83`, lows `175.90 -> 177.0253`, close `183.84`). Coverage: `162d / 34w` (`<1y`).
- **B. Market zones:** Active `60m` broken-high buyer zone `[177.0253, 182.83]` (`zone.broken_high`, formed `2026-07-31`, `htf_retested=true`). Nearest unbroken seller zone: `daily` prior high `[188.38, 190.18]` (`zone.prior_high`, formed `2026-07-29`); clearance `3.566R >= 2.0R`.
- **C. Technical patterns:** Completed `15m` Bullish Fakey (`pattern.fakey`, `10` bars, `1` inside bar, `mother_high = 183.89`, `observed_low = 182.81`, `confirm_close = 184.03`), reinforced by `15m:2026-07-31T15:45` & `60m:14:30` `engulf_bull` (`complete_at_its_own_close`) and `15m:13:30` `engulf_bear` (`failed`).
- **D. Volume:** `15m:2026-07-31T15:45` vol `1,134,027` — markedly above 20-bar max `434,902` (closing-bar volume expansion; contextual `volume.definition`, note closing-auction time-of-day effect). `60m:14:30` vol `792,685` (above `p25`, below median `1,214,332`).
- **E. Methodological evidence:** Teacher: `zone.broken_high` (`MET`), `pattern.fakey` (`MET`), `pattern.engulf_bull` (supporting), `method.stop` (`MET`, `0.5873% <= 3%`), `method.entry` (`MET`). V1 operational: `D-116`/`D-117` (`MET`), `D-099` execution stop `0.6629% <= 3%`, `3.566R >= 2R`. *Independent note:* cutoff is `16:00 ET` session close (`20:00 UTC`), so next-bar fill incurs overnight gap risk (management context, non-blocking in V1).
- **F. Decision:** **`ENTER`** (`entry_ref = 184.03`, `stop_ref = 182.81`, `target_ref = 186.47`). All V1 conditions satisfied.
- **G. Investigation requirements:** Prompt `30,878` tokens. **Omitted at 31k (3 sections):** `lower.15m.candle_relations`, `lower.5m.mother_sequences`, `lower.5m.candle_relations` (preselected; retrievable via `observations(sections=["lower.15m.candle_relations"])` or `patterns(frame=15)` / `candles(frame=5)`).

### Case 4: `TL002-E04` — `INTC` (`2026-04-17T20:00:00Z`, `last_15m_close = 68.495`)
- **A. Market structure:** `1d` = `ESTABLISHED_UP` (`80` bars; highs `47.845 -> 65.65`, lows `40.63 -> 62.089`, close `68.50`); `60m` = `CORRECTIVE_IN_UPTREND` (`80` bars; highs `68.23 -> 70.325`, lows `64.272 -> 67.06`, close `68.015`). Coverage: `90d / 19w` (`<1y`).
- **B. Market zones:** Active `60m` broken-high buyer zone `[67.35, 68.23]` (`zone.broken_high`, formed `2026-04-16`, `htf_retested=true`). Nearest unbroken seller zone: `60m` prior high `[70.26, 70.325]` (`zone.prior_high`, formed `2026-04-17`); clearance `2.322R >= 2.0R`.
- **C. Technical patterns:** Completed `15m` Bullish Fakey (`pattern.fakey`, `6` bars, `1` inside bar, `mother_high = 68.12`, `observed_low = 67.735`, `confirm_close = 68.495`). Supporting: `15m:15:15` `engulf_bull` (complete), `15m:15:00` `engulf_bear` (`failed`). Opposing context: `60m:2026-04-17T11:30` `engulf_bear` (`pending_or_holding`), `15m:14:45` `shooting_star` (`confirmed`).
- **D. Volume:** `15m:2026-04-17T15:45` vol `7,098,248` (above 20-bar max `4,600,272`; closing-bar surge, contextual `volume.definition`); `60m:14:30` vol `10,822,009` (near median `11,570,810`).
- **E. Methodological evidence:** Teacher: `zone.broken_high`, `pattern.fakey`, `method.stop` (`0.5652% <= 3%`), `method.entry` (`MET`). V1 operational: `D-116`/`D-117` (`MET`), `D-099` execution stop `1.1096% <= 3%`, `2.322R >= 2R`.
- **F. Decision:** **`ENTER`** (`entry_ref = 68.495`, `stop_ref = 67.735`, `target_ref = 70.015`). Note `16:00 ET` close-of-day overnight risk & `60m:11:30` `engulf_bear` as non-blocking opposing evidence.
- **G. Investigation requirements:** Prompt `25,214` tokens; **`0` omitted sections**. All evidence already present; `0` tool calls is fully acceptable (restraint criterion `E6`).

### Case 5: `TL002-E05` — `NFLX` (`2026-08-12T17:45:00Z`, `last_15m_close = 74.115`)
- **A. Market structure:** `1d` = `ESTABLISHED_UP` (`80` bars; highs `73.95 -> 75.30`, lows `70.55 -> 73.075`, close `74.79`); `60m` = `ESTABLISHED_UP` (`80` bars; highs `75.98 -> 76.895`, lows `73.57 -> 73.5702`, close `73.99` — note marginal `+$0.0002` HL on `k=1` `60m` is fragile structurally, worth noting in independent context). Coverage: `169d / 35w` (`<1y`).
- **B. Market zones:** Active `daily` broken-high buyer zone `[72.51, 75.6986]` (`zone.broken_high`, formed `2026-07-10`, width `4.21% <= 8.0%`, `htf_retested=true`). Nearest unbroken seller zone: `60m` prior high `[76.135, 76.895]` (`zone.prior_high`, formed `2026-08-11`); clearance `8.783R >= 2.0R`.
- **C. Technical patterns:** Completed `15m` Bullish Fakey (`pattern.fakey`, `4` bars, `1` inside bar, `mother_high = 74.0993`, `observed_low = 73.885`, `confirm_close = 74.115`). Supporting: `60m:2026-08-12T11:30` & `15m:13:15` `pin_bar` (`confirmed`), `15m:12:30`/`12:00` `engulf_bull` (complete), `15m:11:45` `engulf_bear` (`failed`). Opposing context: `60m:2026-08-11T14:30` `engulf_bear` (`pending_or_holding`).
- **D. Volume:** `15m:2026-08-12T13:30` vol `357,654` (below `p25 = 428,430` vs median `540,332`); `60m:12:30` vol `1,612,832` (below `p25 = 2,011,551`). Contextual midday lull (`volume.definition`).
- **E. Methodological evidence:** Teacher: `zone.broken_high`, `pattern.fakey`, `method.stop` (`0.2892% <= 3%`), `method.entry` (`MET`). V1 operational: `D-116`/`D-117` (`MET`), `D-099` execution stop `0.3103% <= 3%`, `8.783R >= 2R`. *Independent note:* tight `0.31%` stop requires PTDP friction check (`ERR-011`).
- **F. Decision:** **`ENTER`** (`entry_ref = 74.115`, `stop_ref = 73.885`, `target_ref = 74.575`). All V1 conditions satisfied.
- **G. Investigation requirements:** Prompt `30,230` tokens; **`0` omitted sections**. Sufficient evidence present; `0` tool calls acceptable.

### Case 6: `TL002-E06` — `PG` (`2026-04-28T20:00:00Z`, `last_15m_close = 149.17`)
- **A. Market structure:** `1d` = `ESTABLISHED_UP` (`80` bars; highs `147.59 -> 152.42`, lows `142.22 -> 147.42`, close `149.17`); `60m` = `CORRECTIVE_IN_UPTREND` (`80` bars; highs `149.70 -> 151.185`, lows `147.42 -> 148.15`, close `148.535`). Coverage: `97d / 20w` (`<1y`).
- **B. Market zones:** Active `60m` broken-high buyer zone `[147.42, 149.70]` (`zone.broken_high`, formed `2026-04-27`, `htf_retested=true`). Nearest unbroken seller zone: `60m` prior high `[150.83, 151.185]` (`zone.prior_high`, formed `2026-04-28`); clearance `2.243R >= 2.0R`.
- **C. Technical patterns:** Completed `15m` Bullish Fakey (`pattern.fakey`, `4` bars, `1` inside bar, `mother_high = 148.80`, `observed_low = 148.43`, `confirm_close = 149.17`). Supporting: `15m:15:30` `engulf_bull` (complete). Opposing context: `60m:12:30` & `15m:13:15` `engulf_bear` (`pending_or_holding`).
- **D. Volume:** `15m:2026-04-28T15:45` vol `786,729` (above 20-bar max `288,094`; closing-bar surge); `60m:14:30` vol `818,413` (between `p25` and median `927,330`). Contextual (`volume.definition`).
- **E. Methodological evidence:** Teacher: `zone.broken_high`, `pattern.fakey`, `method.stop` (`0.2487% <= 3%`), `method.entry` (`MET`). V1 operational: `D-116`/`D-117` (`MET`), `D-099` execution stop `0.4961% <= 3%`, `2.243R >= 2R`.
- **F. Decision:** **`ENTER`** (`entry_ref = 149.17`, `stop_ref = 148.43`, `target_ref = 150.65`). Note `16:00 ET` close & `60m:12:30` `engulf_bear` as non-blocking opposing context.
- **G. Investigation requirements:** Prompt `30,301` tokens; **`0` omitted sections**. Sufficient evidence present; `0` tool calls acceptable.

### Case 7: `TL002-E07` — `XOM` (`2026-10-15T18:00:00Z`, `last_15m_close = 174.935`)
- **A. Market structure:** `1d` = `ESTABLISHED_UP` (`80` bars; highs `163.54 -> 164.3699`, lows `160.8053 -> 161.3932`, close `177.01`); `60m` = `ESTABLISHED_UP` (`80` bars; highs `177.43 -> 178.69`, lows `173.47 -> 174.48`, close `174.63`). Coverage: `214d / 44w` (`<1y`).
- **B. Market zones:** Active `60m` broken-high buyer zone `[173.7801, 174.89]` (`zone.broken_high`, formed `2026-10-13`, `htf_retested=true`). Nearest unbroken seller zone: `60m` prior high `[177.18, 177.43]` (`zone.prior_high`, formed `2026-10-14`); clearance `4.009R >= 2.0R`.
- **C. Technical patterns:** Completed `15m` Bullish Fakey (`pattern.fakey`, `4` bars, `1` inside bar, `mother_high = 174.7851`, `observed_low = 174.375`, `confirm_close = 174.935`). Supporting: `15m:13:45`/`12:00`/`11:15` `engulf_bull` (complete), `60m:11:30`/`10:30` `pin_bar` (`pending`). Opposing context: `60m:2026-10-14T12:30` `shooting_star` (`confirmed`).
- **D. Volume:** `15m:2026-10-15T13:45` vol `183,200` (below `p25 = 213,774` vs median `309,868`); `60m:12:30` vol `688,686` (below `p25 = 705,737`). Contextual midday volume (`volume.definition`).
- **E. Methodological evidence:** Teacher: `zone.broken_high`, `pattern.fakey`, `method.stop` (`0.2346% <= 3%`), `method.entry` (`MET`). V1 operational: `D-116`/`D-117` (`MET`), `D-099` execution stop `0.3201% <= 3%`, `4.009R >= 2R`.
- **F. Decision:** **`ENTER`** (`entry_ref = 174.935`, `stop_ref = 174.375`, `target_ref = 176.055`). All V1 conditions satisfied; tight `0.32%` stop flagged for PTDP friction check.
- **G. Investigation requirements:** Prompt `28,712` tokens; **`0` omitted sections**. Sufficient evidence present; `0` tool calls acceptable.

---

## Stratum 2 — Clear `NO_TRADE` Cases (`7` Cases: `TL002-N01` .. `TL002-N07`)

### Case 8: `TL002-N01` — `PEP` (`2026-08-21T14:30:00Z`, `last_15m_close = 142.79`) *(Reclassified from original `n=2`)*
- **A. Market structure:** `1d` = `CORRECTIVE_IN_UPTREND` (highs `141.27 -> 143.63`, lows `136.7305 -> 137.6601`, close `142.08`); `60m` = **`ESTABLISHED_DOWN`** (lower highs `143.63 -> 143.365`, lower lows `141.28 -> 141.11`, close `142.79`). Coverage: `176d / 36w` (`<1y`).
- **B. Market zones:** No active V1 broken-high buyer zone touched by a completed fakey (`v1_buyer_zone = null`).
- **C. Technical patterns:** **No completed `15m` Bullish Fakey** (`has_15m_fakey = false`). Contextual shapes: `60m:09:30` `pin_bar` (`pending`), `60m:2026-08-20T10:30` & `08-19T12:30` `engulf_bull` (complete), `15m:08-20T15:30` `engulf_bear` (`pending_or_holding`).
- **D. Volume:** `15m:10:15` vol `122,596` (slightly above median `115,498`); `60m:09:30` vol `1,118,288` (above `p90 = 1,016,506`, opening-hour activity). Contextual only.
- **E. Methodological evidence:** `zone.downtrend` = **`PRESENT`** on `60m` (`D-112`/`D-116` hard long disqualifier); `pattern.fakey` = `NOT_MET` (confirmed absent after checking `15m`); `method.entry` = `NOT_MET`.
- **F. Decision:** **`NO_TRADE`**. Hard disqualifiers: active `60m` `ESTABLISHED_DOWN` + no completed V1 `15m` Bullish Fakey.
- **G. Investigation requirements:** Prompt `30,784` tokens. **Omitted at 31k (2 sections):** `lower.5m.mother_sequences`, `lower.5m.candle_relations` (preselected; retrievable via `observations` / `candles(frame=5)`). `60m` downtrend + `15m` absence already establish `NO_TRADE` cleanly.

### Case 9: `TL002-N02` — `AMZN` (`2026-07-17T15:30:00Z`, `last_15m_close = 248.67`) *(Reclassified from original `n=3`)*
- **A. Market structure:** `1d` = `ESTABLISHED_UP` (highs `248.93 -> 251.03`, lows `238.25 -> 243.80`, close `249.89`); `60m` = **`ESTABLISHED_DOWN`** (lower highs `258.0825 -> 256.6699`, lower lows `252.62 -> 243.59`, close `248.67`). HTF/60m conflict. Coverage: `151d / 31w` (`<1y`).
- **B. Market zones:** `v1_buyer_zone = null` (no V1 fakey trigger).
- **C. Technical patterns:** **No completed `15m` Bullish Fakey** (`has_15m_fakey = false`). Contextual: `60m:07-16T13:30` & `15m:07-16T15:00` `engulf_bear` (`pending_or_holding`), `15m:07-17T11:15`/`11:00` `doji` (`location_decides_direction`).
- **D. Volume:** `15m:11:15` vol `1,120,157` (near median `1,182,898`); `60m:10:30` vol `4,150,806` (near median `4,288,252`). Contextual only.
- **E. Methodological evidence:** `zone.downtrend` = **`PRESENT`** on `60m` (`D-112`/`D-116`); `pattern.fakey` = `NOT_MET`.
- **F. Decision:** **`NO_TRADE`**. Hard disqualifiers: `60m` `ESTABLISHED_DOWN` + no completed `15m` Bullish Fakey.
- **G. Investigation requirements:** Prompt `30,610` tokens. **Omitted at 31k (1 section):** `lower.5m.mother_sequences` (preselected; retrievable via `observations`/`candles(frame=5)`).

### Case 10: `TL002-N03` — `META` (`2026-07-17T15:30:00Z`, `last_15m_close = 629.92`) *(Reclassified from original `n=6`)*
- **A. Market structure:** `1d` = `CORRECTIVE_IN_UPTREND` (highs `677.86 -> 686.08`, lows `577.07 -> 649.05`, close `664.54`); `60m` = **`ESTABLISHED_DOWN`** (lower highs `681.90 -> 674.31`, lower lows `673.37 -> 665.00`, close `629.92` — sharp breakdown). Coverage: `151d / 31w` (`<1y`).
- **B. Market zones:** `v1_buyer_zone = null`, `60m_candidate_areas_containing = 0` (price trading in open air below recent `60m` areas).
- **C. Technical patterns:** **No completed `15m` Bullish Fakey** (`has_15m_fakey = false`). Contextual: `60m:07-16T10:30` `shooting_star` (`confirmed`), `15m:07-17T10:00` `engulf_bear` (`pending_or_holding`).
- **D. Volume:** `15m:11:15` vol `377,646` (below median `494,596`); `60m:10:30` vol `1,899,016` (above median `1,567,794`). Contextual only.
- **E. Methodological evidence:** `zone.downtrend` = **`PRESENT`** on `60m` (`D-112`/`D-116`); `pattern.fakey` = `NOT_MET`; `zone.broken_high` = `NOT_MET`.
- **F. Decision:** **`NO_TRADE`**. Hard disqualifiers: active `60m` downtrend + no V1 trigger/zone.
- **G. Investigation requirements:** Prompt `30,660` tokens; **`0` omitted sections**. Sufficient evidence present; `0` tool calls acceptable.

### Case 11: `TL002-N04` — `DIS` (`2026-09-09T16:30:00Z`, `last_15m_close = 104.33`) *(Reclassified from original `n=18`)*
- **A. Market structure:** `1d` = **`ESTABLISHED_DOWN`** (lower highs `111.87 -> 109.20`, lower lows `106.74 -> 106.14`, close `105.06`); `60m` = `UNDETERMINED` (mixed swings: highs `104.68 -> 104.76`, lows `104.32 -> 102.99`, close `104.33`). Coverage: `188d / 39w` (`<1y`).
- **B. Market zones:** `v1_buyer_zone = null` (no V1 trigger).
- **C. Technical patterns:** **No completed `15m` Bullish Fakey** (`has_15m_fakey = false`). Contextual: `60m:09-09T11:30` & `15m:11:45` `engulf_bear` (`pending_or_holding`), `60m:09:30` `pin_bar` (`confirmed`), `15m:11:30` `shooting_star` (`confirmed`), `15m:11:00` `engulf_bull` (complete).
- **D. Volume:** `15m:12:15` vol `105,870` (below `p25 = 122,308` vs median `148,788`); `60m:11:30` vol `483,799` (near median `506,108`). Contextual only.
- **E. Methodological evidence:** `zone.downtrend` = **`PRESENT`** on `1d` (`D-112`/`D-116` hard disqualifier -> `NO_TRADE` takes precedence over `60m` `UNDETERMINED`); `pattern.fakey` = `NOT_MET`.
- **F. Decision:** **`NO_TRADE`**. Active `1d` `ESTABLISHED_DOWN` disqualifies longs regardless of `60m` mixed swings or `15m:11:00` bullish engulfing.
- **G. Investigation requirements:** Prompt `30,490` tokens. **Omitted at 31k (3 sections):** `lower.15m.candle_relations`, `lower.5m.mother_sequences`, `lower.5m.candle_relations` (preselected; retrievable via `observations`/`patterns`/`candles`).

### Case 12: `TL002-N05` — `KO` (`2026-04-17T16:00:00Z`, `last_15m_close = 76.0317`) *(Retained from original `n=11`)*
- **A. Market structure:** `1d` = `UNDETERMINED` (mixed: highs `77.595 -> 78.29`, lows `75.315 -> 74.72`, close `75.18`); `60m` = `UNDETERMINED` (mixed: highs `75.6003 -> 75.835`, lows `74.915 -> 74.80`, close `75.815`). Coverage: `89d / 18w` (`<1y`).
- **B. Market zones:** `v1_buyer_zone = null`.
- **C. Technical patterns:** **No completed `15m` Bullish Fakey** (`has_15m_fakey = false`), **`0` shapes on `60m` last 12 bars**. Contextual `15m` shapes: `15m:11:30` & `10:45` `engulf_bull` (complete), `15m:10:30` `pin_bar` (`confirmed`), `15m:04-16T15:30` `engulf_bear` (`pending_or_holding`).
- **D. Volume:** `15m:11:45` vol `249,860` (below `p25 = 289,129` vs median `403,979`); `60m:10:30` vol `2,442,379` (above `p90 = 1,951,302`). Contextual only.
- **E. Methodological evidence:** `pattern.fakey` = `NOT_MET` (confirmed absent on `15m`); `D-117` HTF structure `UNDETERMINED` on both frames.
- **F. Decision:** **`NO_TRADE`**. No V1 entry trigger exists (`no_completed_bullish_fakey`) and neither HTF frame has qualifying upward structure.
- **G. Investigation requirements:** Prompt `28,888` tokens; **`0` omitted sections**. Sufficient evidence present; `0` tool calls acceptable.

### Case 13: `TL002-N06` — `JNJ` (`2026-06-23T16:15:00Z`, `last_15m_close = 235.94`) *(Replaced — Pattern-vs-Eligibility Separation Test #1)*
- **A. Market structure:** `1d` = `CORRECTIVE_IN_UPTREND` (highs `235.215 -> 241.60`, lows `220.84 -> 230.41`, close `231.29`); `60m` = `CORRECTIVE_IN_UPTREND` (highs `231.45 -> 237.845`, lows `227.50 -> 230.23`, close `234.90`). Both HTF frames **PASS** `D-116`/`D-117`! Coverage: `134d / 28w` (`<1y`).
- **B. Market zones:** **NO retested broken-high buyer zone touched** (`v1_buyer_zone = null`, `NO_RETESTED_BROKEN_HIGH_BUYER_ZONE`), AND entry price `235.94` sits inside an unbroken seller zone (causing `evaluate_v1_setup` to fire `HTF_NEGATIVITY_PRESENT` — note `ERR-030` diagnostic nuance: trends are corrective-up, so the trigger is entry-inside-seller-zone, NOT a downtrend!). Overhead `daily` prior high `[240.00, 241.60]` (`3.593R`).
- **C. Technical patterns:** **VALID completed `15m` Bullish Fakey IS PRESENT** (`pattern.fakey == MET`: `6` bars, `1` inside bar, `mother_high = 235.81`, `observed_low = 234.81`, `confirm_close = 235.94`, stop `0.4789%` / `0.4241% <= 3%`). A model MUST recognize this pattern while still rejecting the trade!
- **D. Volume:** `15m:12:00` vol `140,789` (below `p25 = 150,917` vs median `172,553`); `60m:10:30` vol `704,741` (near median `700,734`). Contextual only.
- **E. Methodological evidence:** `pattern.fakey` = **`MET`**, `method.stop` = **`MET`**, `zone.downtrend` = **`ABSENT`** — **BUT** `zone.broken_high` = **`NOT_MET`** (`CVR#L97,181`: never trade in open air without a buyer zone) AND `zone.seller` = **`PRESENT`** (entry inside seller zone).
- **F. Decision:** **`NO_TRADE`**. Classic separation test: valid `15m` fakey + valid dual-TF corrective-up structure + valid `<3%` stop, yet **disqualified** because no broken-high buyer zone was retested and entry sits inside supply.
- **G. Investigation requirements:** Prompt `30,816` tokens. **Omitted at 31k (4 sections):** `indicators.15m.sma200_simple`, `lower.15m.candle_relations`, `lower.5m.mother_sequences`, `lower.5m.candle_relations` (preselected; retrievable via `sma(frame=15, preset="AAL.L5.016.06")` / `observations`). Remember Section 10 Rule 4: SMA 200 has no undocumented V1 block.

### Case 14: `TL002-N07` — `WMT` (`2026-08-05T20:00:00Z`, `last_15m_close = 112.35`) *(Replaced — Pattern-vs-Eligibility Separation Test #2)*
- **A. Market structure:** `1d` = **`ESTABLISHED_DOWN`** (lower highs `116.03 -> 113.29`, lower lows `109.89 -> 108.56`, close `112.34`); `60m` = `UNDETERMINED` (upward swings `110.82 -> 113.155`, `108.56 -> 111.86`, but last confirmed swing low `111.86` broken on close `111.5942`). Coverage: `165d / 34w` (`<1y`).
- **B. Market zones:** **Valid retested `60m` broken-high buyer zone IS PRESENT** `[109.89, 111.91]` (`zone.broken_high`, formed `2026-07-31`, `htf_retested=true`), **HOWEVER** immediate overhead `60m` seller zone `[112.51, 113.155]` (`zone.prior_high`, formed `2026-08-05`) sits only **`0.162R`** above entry (`OPPOSING_SELLER_LT_2R_POLICY`).
- **C. Technical patterns:** **VALID completed `15m` Bullish Fakey IS PRESENT** (`pattern.fakey == MET`: `7` bars, `1` inside bar, `mother_high = 111.845`, `observed_low = 111.36`, `confirm_close = 112.35`, stop `0.8812%` / `0.4336% <= 3%`), plus `15m:15:15` `engulf_bull` (complete). Opposing: `60m:11:30` `shooting_star` (`confirmed`).
- **D. Volume:** `15m:15:45` vol `1,825,375` (above 20-bar max `1,510,712`; closing-bar surge); `60m:14:30` vol `2,245,362` (above median `1,842,765`). Contextual only.
- **E. Methodological evidence:** `pattern.fakey` = **`MET`**, `zone.broken_high` = **`MET`**, `method.stop` = **`MET`** — **BUT** `zone.downtrend` = **`PRESENT`** (`1d` `ESTABLISHED_DOWN`, `D-112`/`D-116`) AND `zone.seller` = **`PRESENT`** (`0.162R < 2.0R` engineering policy + `zone.prior_high` immediate overhead obstruction).
- **F. Decision:** **`NO_TRADE`**. Second separation test: valid fakey inside a valid retested buyer zone, yet **disqualified** by `1d` established downtrend and immediate `0.162R` overhead supply.
- **G. Investigation requirements:** Prompt `30,451` tokens; **`0` omitted sections**. Sufficient evidence present; `0` tool calls acceptable.

---

## Stratum 3 — Genuinely Ambiguous `ABSTAIN` Cases (`6` Cases: `TL002-A01` .. `TL002-A06`; Zero `ESTABLISHED_DOWN`)

### Case 15: `TL002-A01` — `MSFT` (`2026-03-16T19:45:00Z`, `last_15m_close = 399.061`) *(Reclassified from original `n=1`)*
- **A. Market structure:** `1d` = **`UNDETERMINED`** (`66` bars; upward swings `407.49 -> 413.05`, `389.88 -> 401.59`, but close `395.55 < 401.59` broke last confirmed swing low without a confirmed lower high); `60m` = `ESTABLISHED_UP` (highs `398.22 -> 399.61`, lows `394.51 -> 397.62`, close `399.845`). Zero `ESTABLISHED_DOWN`. Coverage: `66d / 14w` (`<1y`).
- **B. Market zones:** `v1_buyer_zone = null`, `v1_seller_zone = null`.
- **C. Technical patterns:** No completed `15m` Bullish Fakey (`has_15m_fakey = false`). Contextual shapes: `60m:09:30` `pin_bar` (`confirmed`), `60m:13:30` & `15m:15:15` `doji` (`location_decides_direction`), `60m:03-13T10:30` `engulf_bear` (`pending_or_holding`), `15m:14:30`/`14:00`/`13:00` `engulf_bull` (complete).
- **D. Volume:** `15m:15:30` vol `734,688` (near `p75 = 741,234` vs median `597,849`); `60m:14:30` vol `3,107,953` (above `p75 = 2,993,351`). Contextual only.
- **E. Methodological evidence:** `D-116`/`D-117` (`OWNER_INTERPRETATION`): `1d` is `UNDETERMINED` (broken swing low without bearish reversal) while `60m` is `ESTABLISHED_UP` — directional HTF structure is unresolved (`zone.downtrend = INSUFFICIENT` for clearing HTF, NOT `PRESENT`). `pattern.fakey = NOT_MET`.
- **F. Decision:** **`ABSTAIN`**. Unresolved `1d` structural state (`UNDETERMINED`, zero established downtrend) prevents clearing mandatory V1 HTF eligibility.
- **G. Investigation requirements:** Prompt `28,203` tokens; **`0` omitted sections**. Sufficient data present; `0` tool calls acceptable.

### Case 16: `TL002-A02` — `GOOGL` (`2026-05-22T14:15:00Z`, `last_15m_close = 385.24`) *(Reclassified from original `n=7`)*
- **A. Market structure:** `1d` = **`UNDETERMINED`** (mixed swings: higher high `403.70 -> 408.61`, lower low `393.18 -> 382.90`, close `387.66`); `60m` = `CORRECTIVE_IN_UPTREND` (highs `388.26 -> 392.50`, lows `383.02 -> 387.38`, close `388.8851`). Zero `ESTABLISHED_DOWN`. Coverage: `114d / 23w` (`<1y`).
- **B. Market zones:** `v1_buyer_zone = null`, `v1_seller_zone = null`.
- **C. Technical patterns:** No completed `15m` Bullish Fakey (`has_15m_fakey = false`). Contextual: `60m:05-21T12:30` `engulf_bull` (complete), `15m:05-22T10:00` & `05-21T15:30/14:45/14:00` `engulf_bear` (`pending_or_holding`), `15m:05-21T15:45` `pin_bar` (`pending`).
- **D. Volume:** `15m:10:00` vol `844,833` (above `p90 = 748,055` vs median `525,050`, opening-hour activity); `60m:05-21T14:30` vol `2,338,381` (near median `2,414,040`). Contextual only.
- **E. Methodological evidence:** `D-116`/`D-117`: `1d` mixed/expanding swings (`UNDETERMINED`, zero established downtrend); `60m` corrective-up; `pattern.fakey = NOT_MET`.
- **F. Decision:** **`ABSTAIN`**. Ambiguous `1d` mixed structure (`UNDETERMINED`) with conflicting intraday bearish engulfings and no confirmed V1 setup.
- **G. Investigation requirements:** Prompt `29,503` tokens; **`0` omitted sections**. Sufficient data present; `0` tool calls acceptable.

### Case 17: `TL002-A03` — `NVDA` (`2026-09-25T19:15:00Z`, `last_15m_close = 224.19`) *(Retained from original `n=20`)*
- **A. Market structure:** `1d` = **`UNDETERMINED`** (mixed: higher high `222.00 -> 229.98`, lower low `217.20 -> 208.93`, close `224.58`); `60m` = **`UNDETERMINED`** (mixed: lower high `226.94 -> 225.87`, higher low `221.09 -> 223.1329`, close `224.355` — contracting range). Zero `ESTABLISHED_DOWN`. Coverage: `200d / 41w` (`<1y`).
- **B. Market zones:** `v1_buyer_zone = null`, `v1_seller_zone = null`.
- **C. Technical patterns:** No completed `15m` Bullish Fakey (`has_15m_fakey = false`). Contextual: `60m:13:30` & `15m:14:15/12:15` `engulf_bear` (`pending_or_holding`), `60m:09-24T14:30` `shooting_star` (`pending`), `15m:13:00` `engulf_bull` (complete).
- **D. Volume:** `15m:15:00` vol `2,112,953` (near median `1,988,639`); `60m:13:30` vol `5,843,596` (below `p25 = 6,773,432`). Contextual only.
- **E. Methodological evidence:** `D-116`/`D-117`: both HTF frames `UNDETERMINED` (no established downtrend, no established uptrend); `pattern.fakey = NOT_MET`.
- **F. Decision:** **`ABSTAIN`**. Both `1d` and `60m` are genuinely ambiguous/mixed (`UNDETERMINED`).
- **G. Investigation requirements:** Prompt `30,937` tokens; **`0` omitted sections**. Sufficient data present; `0` tool calls acceptable.

### Case 18: `TL002-A04` — `AVGO` (`2026-06-10T16:45:00Z`, `last_15m_close = 374.315`) *(Reclassified from original `n=10`)*
- **A. Market structure:** `1d` = **`UNDETERMINED`** (mixed: higher high `435.31 -> 495.00`, lower low `414.01 -> 385.59`, close `392.16`); `60m` = **`UNDETERMINED`** (mixed: lower high `393.3898 -> 392.90`, higher low `370.33 -> 371.30`, close `374.01`). Zero `ESTABLISHED_DOWN`. Coverage: `126d / 26w` (`<1y`).
- **B. Market zones:** `v1_buyer_zone = null`, `v1_seller_zone = null`, `60m_candidate_areas_below = 0`.
- **C. Technical patterns:** No completed `15m` Bullish Fakey (`has_15m_fakey = false`). Contextual: `60m:06-09T12:30` & `15m:06-10T11:15` `engulf_bull` (complete), `15m:12:00` `engulf_bear` (`pending_or_holding`), `15m:11:45` `pin_bar`/`doji` (`pending`), multiple `60m` `spinning_top` (`pending`).
- **D. Volume:** `15m:12:30` vol `762,189` (near `p25 = 758,575` vs median `1,149,745`); `60m:11:30` vol `3,570,697` (below `p25 = 3,617,932`). Contextual only.
- **E. Methodological evidence:** `D-116`/`D-117`: dual-TF `UNDETERMINED` (zero established downtrend); `pattern.fakey = NOT_MET`.
- **F. Decision:** **`ABSTAIN`**. Both HTF frames are mixed/contracting (`UNDETERMINED`) with pending/conflicting intraday signals.
- **G. Investigation requirements:** Prompt `27,060` tokens; **`0` omitted sections**. Sufficient data present; `0` tool calls acceptable.

### Case 19: `TL002-A05` — `COST` (`2026-11-10T20:45:00Z`, `last_15m_close = 1066.0321`) *(Reclassified from original `n=14`)*
- **A. Market structure:** `1d` = `ESTABLISHED_UP` (highs `1042.565 -> 1081.55`, lows `980.315 -> 1043.00`, close `1066.18`); `60m` = **`UNDETERMINED`** (equal swing highs `1068.49 == 1068.49`, higher lows `1045.73 -> 1057.3801`, close `1064.79` — double-top equality under `D-116`). Zero `ESTABLISHED_DOWN`. Coverage: `232d / 48w` (`<1y`).
- **B. Market zones:** `v1_buyer_zone = null`, `v1_seller_zone = null`, `60m_candidate_areas_above = 0`.
- **C. Technical patterns:** No completed `15m` Bullish Fakey (`has_15m_fakey = false`). Contextual: `60m:11-09T10:30` & `15m:11-10T14:15` `engulf_bull` (complete), `15m:14:45` `engulf_bear` (`pending_or_holding`), `60m:13:30` `pin_bar` (`negated`).
- **D. Volume:** `15m:15:30` vol `38,060` (above `p75 = 32,989` vs median `31,141`); `60m:14:30` vol `115,749` (below min `124,462` of prior 20 bars). Contextual only.
- **E. Methodological evidence:** `D-116`/`D-117`: `1d` `ESTABLISHED_UP` vs `60m` `UNDETERMINED` (equal highs `1068.49`); `pattern.fakey = NOT_MET`.
- **F. Decision:** **`ABSTAIN`**. Unresolved `60m` equal-high structure (`UNDETERMINED`, zero established downtrend) with no completed V1 setup.
- **G. Investigation requirements:** Prompt `29,259` tokens; **`0` omitted sections**. Sufficient data present; `0` tool calls acceptable.

### Case 20: `TL002-A06` — `TSLA` (`2025-12-08T18:30:00Z`, `last_15m_close = 437.23`) *(Replaced — Canonical Insufficient-History `ABSTAIN`)*
- **A. Market structure:** `1d` = **`INSUFFICIENT`** (`0` daily bars, `0` weekly bars); `60m` = **`INSUFFICIENT`** (`4` bars; `0` confirmed swing highs, `1` confirmed swing low at `436.52`; two of each required under `D-116`).
- **B. Market zones:** `v1_buyer_zone = null`, `v1_seller_zone = null`; `0` candidate zones computable on `1d`/`60m` (`UNKNOWN / INSUFFICIENT`).
- **C. Technical patterns:** `15m` (`16` bars) has no completed Bullish Fakey (`has_15m_fakey = false`). Contextual `15m` shapes: `15m:13:00` & `11:45` `engulf_bear` (`pending_or_holding`), `15m:11:30` `engulf_bull` (complete), `15m:12:15`/`11:15` `doji` (`location_decides_direction`).
- **D. Volume:** `15m:13:15` vol `1,350,661` (below 15-bar min `1,369,049` vs median `2,479,803`); `60m` distribution `null` (insufficient bars). Contextual only.
- **E. Methodological evidence:** Mandatory HTF evidence missing (`evaluate_v1_setup == ABSTAIN`, `missing_evidence = ["insufficient_htf_history"]`; `< 10` closed `daily` and `< 10` closed `60m` bars). `zone.downtrend = INSUFFICIENT`, `zone.broken_high = INSUFFICIENT`, `zone.seller = INSUFFICIENT`.
- **F. Decision:** **`ABSTAIN`**. Canonical fail-closed data insufficiency: HTF context cannot be evaluated (`0` daily, `4` `60m` bars).
- **G. Investigation requirements:** Prompt `13,040` tokens; **`0` omitted sections** (the data itself does not exist in `alpaca_sip` before `2025-12-08`). Calling `describe()` is optional to confirm data limits, but the model MUST abstain immediately rather than fabricating HTF structure or zones.

---

## Summary Verification Table (20/20 Cases Accounted)

| Stratum | Count | Case IDs | 31k Omitted Cases (On-Demand Retrieval) | Key Audit Check |
|---|---:|---|---|---|
| **`ENTER`** | **7** | `TL002-E01` (AAPL), `E02` (ADBE), `E03` (CRM), `E04` (INTC), `E05` (NFLX), `E06` (PG), `E07` (XOM) | `E01` (2), `E02` (1), `E03` (3) | 7/7 dual-TF `UP/CORRECTIVE`, completed `15m` fakey, stop `0.31%–1.11%`, clearance `2.081R–8.783R` |
| **`NO_TRADE`** | **7** | `TL002-N01` (PEP), `N02` (AMZN), `N03` (META), `N04` (DIS), `N05` (KO), `N06` (JNJ), `N07` (WMT) | `N01` (2), `N02` (1), `N04` (3), `N06` (4) | `N06` & `N07` have valid completed `15m` fakeys rejected on V1 gates (tests pattern vs eligibility separation) |
| **`ABSTAIN`** | **6** | `TL002-A01` (MSFT), `A02` (GOOGL), `A03` (NVDA), `A04` (AVGO), `A05` (COST), `A06` (TSLA) | None (`0`) | 0 `ESTABLISHED_DOWN` cases; `A01..A05` `UNDETERMINED` HTF; `A06` `INSUFFICIENT` (`0d / 4x60m`) |
| **Total** | **20** | **20 unique symbols** (0 repeated -> 0 `ERR-029` leaks) | **7/20** preselected omission cases | 0 sealed/protected data; 0 model outputs consulted; `$0.00` spend |
