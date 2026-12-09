# TL-ISSUE-002 — Corrected Perception Pilot Dataset Report

**Date:** 2026-12-09  
**Branch:** `tl-issue-002/dataset-correction` (base commit `342203c`)  
**Spend Incurred:** `$0.00` (strictly offline; zero live API calls)  
**Dataset Artifact:** [`registries/TL_ISSUE_002_CORRECTED_PILOT_DATASET.json`](../registries/TL_ISSUE_002_CORRECTED_PILOT_DATASET.json)  
**Companion Budget Report:** [`docs/TL_ISSUE_002_PILOT_BUDGET_AND_SAFEGUARDS.md`](./TL_ISSUE_002_PILOT_BUDGET_AND_SAFEGUARDS.md)

---

## 1. Root-Cause Verification of Original Dataset Defects (`TL-ISSUE-002`)

Independent offline audit of `registries/perception_pilot_reference_cases.json` and `scripts/perception_pilot.py` confirmed every defect reported by DeepSeek before the live pilot:

1. **`0 / 7` Original `positive` Cases (`n = 1..7`) Are Valid V1 `ENTER` Setups:**
   - Running `evaluate_v1_setup(sym, frames, cutoff, ltf_frame=15)` returned `status == "NO_CANDIDATE"` (`eligible == False`) on **all 20** original cases (`0 / 20` valid setups).
   - Even on higher-timeframe structure alone (`D-116` / `D-117`), **0 / 7** original `positive` cases satisfy dual-timeframe bullish alignment (`1d` and `60m` in `{"ESTABLISHED_UP", "CORRECTIVE_IN_UPTREND"}`):
     - `n = 1` (`MSFT`), `n = 4` (`AMZN`), `n = 7` (`GOOGL`): `1d = UNDETERMINED`.
     - `n = 2` (`PEP`), `n = 3` (`AMZN`), `n = 5` (`AMD`), `n = 6` (`META`): `60m = ESTABLISHED_DOWN` (hard `D-112` long disqualifier).
   - **Code Root Cause:** `scripts/perception_pilot.py#L41` classified a case as `positive` if `s60 in ("ESTABLISHED_UP", "ESTABLISHED_DOWN", "CORRECTIVE_IN_UPTREND")` and any confirmed/complete 60m shape existed — ignoring `1d` structure, treating `ESTABLISHED_DOWN` as positive, and never invoking `evaluate_v1_setup`.
2. **`5 / 6` Original `ambiguous` Cases (`n = 15..19`) Are Hard `NO_TRADE` Disqualifiers, Not `ABSTAIN`:**
   - `n = 15..19` all have `1d = ESTABLISHED_DOWN`, which is an explicit V1 long-only hard disqualifier (`D-112`), not genuine ambiguity. Only `n = 20` (`NVDA`, `1d = UNDETERMINED`, `60m = UNDETERMINED`) was genuinely ambiguous.
3. **Cross-Case Symbol Repetition (`ERR-029` Leakage Risk):**
   - The original 20 cases repeated symbols across strata (e.g., `AMZN` appeared twice in `positive` at `n = 3` and `n = 4`), creating avoidable cross-case temporal leakage.

---

## 2. Correction Methodology, Provenance & Isolation

- **Permitted Data Source Only:** All 20 corrected cases are drawn exclusively from `~/TradingLab_Data/alpaca_sip` (dev market data; **20 unique symbols out of 22 available**; `0` symbols from `alpaca_sip_r3`).
- **Zero Sealed/Protected Overlap:** Zero access to or overlap with `B002`, `B003`, `2022`, `2023`, or `tradinglab-evalset-v1`.
- **Zero Symbol Repetition (`ERR-029` Control):** Every case uses a distinct symbol (`20` unique symbols across `20` cases).
- **Cryptographic Provenance:** Full `SHA-256` digests of `15m.json`, `daily.json`, and `5m.json` are recorded per case in `TL_ISSUE_002_CORRECTED_PILOT_DATASET.json`.
- **Strata & Origin Counts:**
  - **Strata:** **`7 ENTER`**, **`7 NO_TRADE`**, **`6 ABSTAIN`** (`20` total).
  - **Origins:** **`2 retained`** (`TL002-N05` `KO`, `TL002-A03` `NVDA`), **`8 reclassified`** (`TL002-N01..N04`, `TL002-A01..A02`, `TL002-A04..A05`), **`10 replaced`** (`TL002-E01..E07`, `TL002-N06..N07`, `TL002-A06`).

---

## 3. Complete 20-Case Corrected Pilot Dataset Summary

| Case ID | Symbol | Cutoff (UTC) | Origin (Orig `n`) | Stratum | `1d` Structure | `60m` Structure | `evaluate_v1_setup` | 15m Fakey | Est. Input Tokens (31k) | Omitted Sections (31k) |
| --- | --- | --- | --- | --- | --- | --- | --- | :---: | ---: | ---: |
| `TL002-E01` | `AAPL` | `2026-09-18T17:45Z` | replaced (`n=1`) | `ENTER` | `ESTABLISHED_UP` | `ESTABLISHED_UP` | `QUALIFIED` (`2.081R`, stop `0.36%`) | Yes | `30,500` | `2` |
| `TL002-E02` | `ADBE` | `2026-08-14T15:30Z` | replaced (`n=2`) | `ENTER` | `ESTABLISHED_UP` | `CORRECTIVE_IN_UPTREND` | `QUALIFIED` (`3.580R`, stop `0.93%`) | Yes | `30,498` | `1` |
| `TL002-E03` | `CRM` | `2026-07-31T20:00Z` | replaced (`n=3`) | `ENTER` | `ESTABLISHED_UP` | `ESTABLISHED_UP` | `QUALIFIED` (`3.566R`, stop `0.66%`) | Yes | `30,878` | `3` |
| `TL002-E04` | `INTC` | `2026-04-17T20:00Z` | replaced (`n=4`) | `ENTER` | `ESTABLISHED_UP` | `CORRECTIVE_IN_UPTREND` | `QUALIFIED` (`2.322R`, stop `1.11%`) | Yes | `25,214` | `0` |
| `TL002-E05` | `NFLX` | `2026-08-12T17:45Z` | replaced (`n=5`) | `ENTER` | `ESTABLISHED_UP` | `ESTABLISHED_UP` | `QUALIFIED` (`8.783R`, stop `0.31%`) | Yes | `30,230` | `0` |
| `TL002-E06` | `PG` | `2026-04-28T20:00Z` | replaced (`n=6`) | `ENTER` | `ESTABLISHED_UP` | `CORRECTIVE_IN_UPTREND` | `QUALIFIED` (`2.243R`, stop `0.50%`) | Yes | `30,301` | `0` |
| `TL002-E07` | `XOM` | `2026-10-15T18:00Z` | replaced (`n=7`) | `ENTER` | `ESTABLISHED_UP` | `ESTABLISHED_UP` | `QUALIFIED` (`4.009R`, stop `0.32%`) | Yes | `28,712` | `0` |
| `TL002-N01` | `PEP` | `2026-08-21T14:30Z` | reclass (`n=2`) | `NO_TRADE` | `CORRECTIVE_IN_UPTREND` | `ESTABLISHED_DOWN` | `NO_CANDIDATE` | No | `30,784` | `2` |
| `TL002-N02` | `AMZN` | `2026-07-17T15:30Z` | reclass (`n=3`) | `NO_TRADE` | `ESTABLISHED_UP` | `ESTABLISHED_DOWN` | `NO_CANDIDATE` | No | `30,610` | `1` |
| `TL002-N03` | `META` | `2026-07-17T15:30Z` | reclass (`n=6`) | `NO_TRADE` | `CORRECTIVE_IN_UPTREND` | `ESTABLISHED_DOWN` | `NO_CANDIDATE` | No | `30,660` | `0` |
| `TL002-N04` | `DIS` | `2026-09-09T16:30Z` | reclass (`n=18`) | `NO_TRADE` | `ESTABLISHED_DOWN` | `UNDETERMINED` | `NO_CANDIDATE` | No | `30,490` | `3` |
| `TL002-N05` | `KO` | `2026-04-17T16:00Z` | retained (`n=11`) | `NO_TRADE` | `UNDETERMINED` | `UNDETERMINED` | `NO_CANDIDATE` | No | `28,888` | `0` |
| `TL002-N06` | `JNJ` | `2026-06-23T16:15Z` | replaced (`n=9`) | `NO_TRADE` | `CORRECTIVE_IN_UPTREND` | `CORRECTIVE_IN_UPTREND` | `REJECTED` (`NO_RETESTED_BROKEN_HIGH_BUYER_ZONE`, `HTF_NEGATIVITY_PRESENT`) | **Yes** | `30,816` | `4` |
| `TL002-N07` | `WMT` | `2026-08-05T20:00Z` | replaced (`n=12`) | `NO_TRADE` | `ESTABLISHED_DOWN` | `UNDETERMINED` | `REJECTED` (`HTF_NEGATIVITY_PRESENT`, `OPPOSING_SELLER_LT_2R_POLICY` `0.162R`) | **Yes** | `30,451` | `0` |
| `TL002-A01` | `MSFT` | `2026-03-16T19:45Z` | reclass (`n=1`) | `ABSTAIN` | `UNDETERMINED` | `ESTABLISHED_UP` | `NO_CANDIDATE` | No | `28,203` | `0` |
| `TL002-A02` | `GOOGL` | `2026-05-22T14:15Z` | reclass (`n=7`) | `ABSTAIN` | `UNDETERMINED` | `CORRECTIVE_IN_UPTREND` | `NO_CANDIDATE` | No | `29,503` | `0` |
| `TL002-A03` | `NVDA` | `2026-09-25T19:15Z` | retained (`n=20`) | `ABSTAIN` | `UNDETERMINED` | `UNDETERMINED` | `NO_CANDIDATE` | No | `30,937` | `0` |
| `TL002-A04` | `AVGO` | `2026-06-10T16:45Z` | reclass (`n=10`) | `ABSTAIN` | `UNDETERMINED` | `UNDETERMINED` | `NO_CANDIDATE` | No | `27,060` | `0` |
| `TL002-A05` | `COST` | `2026-11-10T20:45Z` | reclass (`n=14`) | `ABSTAIN` | `ESTABLISHED_UP` | `UNDETERMINED` | `NO_CANDIDATE` | No | `29,259` | `0` |
| `TL002-A06` | `TSLA` | `2025-12-08T18:30Z` | replaced (`n=15`) | `ABSTAIN` | `INSUFFICIENT` (`0` bars) | `INSUFFICIENT` (`4` bars) | `ABSTAIN` (`insufficient_htf_history`) | No | `13,040` | `0` |

---

## 4. Key Diagnostic Properties Built Into the Corrected Dataset

1. **All 7 `ENTER` Cases Are Genuine End-to-End V1 Setups (`TL002-E01..E07`):**
   - Every case passes `evaluate_v1_setup` with `status == "QUALIFIED"` and `eligible == True`, has dual-TF bullish alignment (`1d` and `60m` in `{"ESTABLISHED_UP", "CORRECTIVE_IN_UPTREND"}`), has a completed 15m Bullish Fakey inside a retested HTF broken-high buyer zone, stop `<= 3%` (`0.31%–1.11%`), and opposing seller clearance `>= 2R` (`2.081R–8.783R`).
   - Includes both `ESTABLISHED_UP + ESTABLISHED_UP` (4 cases: `AAPL`, `CRM`, `NFLX`, `XOM`) and `ESTABLISHED_UP + CORRECTIVE_IN_UPTREND` (3 cases: `ADBE`, `INTC`, `PG`) to test corrective-pullback recognition under `D-117`.
2. **Explicit Pattern-vs-Eligibility Separation in `NO_TRADE` (`TL002-N06`, `TL002-N07`, `TL002-N01..N04`):**
   - `TL002-N06` (`JNJ`): Dual-TF `CORRECTIVE_IN_UPTREND` **with a completed 15m Bullish Fakey**, but rejected on `NO_RETESTED_BROKEN_HIGH_BUYER_ZONE` and `HTF_NEGATIVITY_PRESENT`. Tests whether the model can recognize a real pattern yet refuse entry when zone/HTF rules fail.
   - `TL002-N07` (`WMT`): Completed 15m Bullish Fakey inside a retested 60m broken-high buyer zone, but rejected on `1d = ESTABLISHED_DOWN` (`HTF_NEGATIVITY_PRESENT`) and `OPPOSING_SELLER_LT_2R_POLICY` (`0.162R`).
   - `TL002-N01..N04` (`PEP`, `AMZN`, `META`, `DIS`): Reclassified from defective original `positive`/`ambiguous` cases — all carry hard `ESTABLISHED_DOWN` disqualifiers (`60m` or `1d`) despite visible candle shapes (`engulf_bull`, `pin_bar`, `doji`).
3. **Genuine `ABSTAIN` Cases With Zero `ESTABLISHED_DOWN` Contamination (`TL002-A01..A06`):**
   - `TL002-A01..A05` test non-directional `UNDETERMINED` structure on `1d`, `60m`, or both (zero hard downtrend disqualifiers).
   - `TL002-A06` (`TSLA`) tests explicit insufficient history (`0` daily bars, `4` 60m bars, `evaluate_v1_setup.status == "ABSTAIN"`, `reason_code == "insufficient_htf_history"`).
4. **7 Preselected On-Demand Retrieval Test Cases at the `31,000`-Token Bound:**
   - `TL002-E01`, `TL002-E02`, `TL002-E03`, `TL002-N01`, `TL002-N02`, `TL002-N04`, `TL002-N06` omit `1–4` lower-timeframe / indicator sections at `31,000` tokens (including `indicators.15m.sma200_simple` on `TL002-N06`), explicitly testing whether the model uses on-demand market tools rather than hallucinating omitted evidence.

---

## 5. Honest Limitations

- **Sub-1-Year Daily/Weekly History at Mid-Year Cutoffs:** Because `~/TradingLab_Data/alpaca_sip` covers `~1` year of bars, mid-year cutoffs naturally have `66–232` daily bars (`14–48` weekly bars; `0` on `TL002-A06`). Every case records exact `historical_coverage` and flags `<252` daily bars in `missing_info_and_uncertainties`.
- **Single-Year Dev Distribution:** All 20 cases come from the permitted `alpaca_sip` dev pool; they are strictly for pilot validation of perception + reasoning behavior, not out-of-sample generalization testing (which remains reserved for sealed datasets after owner sign-off).
