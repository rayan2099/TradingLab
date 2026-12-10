# TL-ISSUE-002 — Live Pilot Actual Spending & Operational Telemetry Report

**Generated:** `2026-12-10T06:47:08.596821+00:00`  
**Authorization ID:** `TL-ISSUE-002-LIVE-PILOT-20261210-001` (single-use; closed & consumed in `budget_ledger.json`)  
**Owner Authorized Hard Ceiling (`CAP_USD`):** **`$0.600000 USD`**  
**Execution Window (UTC):** `2026-12-10T06:38Z – 06:42Z` *(Peak billing window 06:00–10:00 UTC Mon–Fri)*  
**Served Model Verified on Every Response:** `deepseek-flash` (`22/22` calls; `0` fallback events)  

---

## 1. Aggregate Token & Cost Summary

| Metric | Observed Value | Authorized Limit | Margin / Status |
|---|---:|---:|---|
| Total Paid Inference Calls | **`22`** (`20` R1 + `2` R2 + `0` retries) | `40` calls | `18` calls unused (PASS) |
| Prompt Tokens (Total) | `653,398` | `<= 31,000` R1 bound | PASS |
| Prompt Cache-Hit Tokens | `54,400` (`8.33%`) | — | Prefix caching active |
| Prompt Cache-Miss Tokens | `598,998` | — | — |
| Completion Tokens (Total) | `45,017` (mean `2046.2` / call) | `4,096` / call | `0` truncations (`ERR-017` cured) |
| Total Tokens | `698,415` | — | — |
| Cumulative Pre-Call Reserved USD | `$0.295651` | `$0.600000` | Peak sequential reservation |
| **Committed Ledger Cost (Peak, 0% Cache Discount)** | **`$0.250040`** | **`$0.600000`** | **`58.3%` below cap (`$0.34996` unused)** |
| **Actual Estimated Cost (Peak, Cache-Aware)** | **`$0.234045`** | **`$0.600000`** | **Applicable window (06:38–06:42 UTC)** |
| Reference Cost (Off-Peak, Cache-Aware) | `$0.117024` | — | Informational comparison |
| End-to-End API Latency (22 calls) | `240.96s` total (`min=1.59s`, `mean=10.95s`, `max=14.94s`) | `120s` / call timeout | `0` timeouts |

---

## 2. Per-Call Spending Breakdown (All 22 Paid HTTP Calls)

| # | Case | Sym | Rnd | Finish | Latency (s) | Prompt Tok | Cache Hit | Comp Tok | Reserved USD | Ledger Peak USD | Peak Cache USD |
|---:|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | `TL002-E01` | `AAPL` | 1 | `stop` | 13.98 | 32,569 | 640 | 2,744 | `$0.014111` | `$0.013064` | `$0.012875` |
| 2 | `TL002-E02` | `ADBE` | 1 | `stop` | 10.21 | 32,614 | 640 | 2,029 | `$0.014132` | `$0.012219` | `$0.012031` |
| 3 | `TL002-E03` | `CRM` | 1 | `stop` | 14.09 | 32,873 | 640 | 2,605 | `$0.014132` | `$0.012988` | `$0.012800` |
| 4 | `TL002-E04` | `INTC` | 1 | `stop` | 13.03 | 25,907 | 640 | 2,594 | `$0.012525` | `$0.010885` | `$0.010697` |
| 5 | `TL002-E05` | `NFLX` | 1 | `stop` | 14.94 | 31,994 | 640 | 1,877 | `$0.014051` | `$0.011851` | `$0.011662` |
| 6 | `TL002-E06` | `PG` | 1 | `stop` | 11.54 | 32,371 | 640 | 2,208 | `$0.014073` | `$0.012361` | `$0.012173` |
| 7 | `TL002-E07` | `XOM` | 1 | `stop` | 1.59 | 30,398 | 640 | 64 | `$0.013596` | `$0.009196` | `$0.009008` |
| 8 | `TL002-E07` | `XOM` | 2 | `stop` | 12.95 | 31,996 | 30,336 | 2,494 | `$0.014226` | `$0.012592` | `$0.003673` |
| 9 | `TL002-N01` | `PEP` | 1 | `stop` | 11.05 | 32,869 | 640 | 2,301 | `$0.014209` | `$0.012622` | `$0.012434` |
| 10 | `TL002-N02` | `AMZN` | 1 | `stop` | 12.28 | 32,677 | 640 | 2,312 | `$0.014171` | `$0.012577` | `$0.012389` |
| 11 | `TL002-N03` | `META` | 1 | `stop` | 10.40 | 33,354 | 640 | 1,970 | `$0.014186` | `$0.012370` | `$0.012182` |
| 12 | `TL002-N04` | `DIS` | 1 | `stop` | 10.30 | 32,647 | 640 | 2,066 | `$0.014135` | `$0.012273` | `$0.012085` |
| 13 | `TL002-N05` | `KO` | 1 | `stop` | 13.03 | 31,270 | 640 | 2,432 | `$0.013654` | `$0.012299` | `$0.012111` |
| 14 | `TL002-N06` | `JNJ` | 1 | `stop` | 14.04 | 30,561 | 640 | 2,791 | `$0.013730` | `$0.012518` | `$0.012329` |
| 15 | `TL002-N07` | `WMT` | 1 | `stop` | 11.56 | 32,238 | 640 | 2,268 | `$0.014123` | `$0.012393` | `$0.012205` |
| 16 | `TL002-A01` | `MSFT` | 1 | `stop` | 11.79 | 29,424 | 640 | 2,272 | `$0.013449` | `$0.011554` | `$0.011365` |
| 17 | `TL002-A02` | `GOOGL` | 1 | `stop` | 10.05 | 31,152 | 640 | 1,877 | `$0.013839` | `$0.011598` | `$0.011410` |
| 18 | `TL002-A03` | `NVDA` | 1 | `stop` | 11.28 | 32,742 | 640 | 2,143 | `$0.014125` | `$0.012394` | `$0.012206` |
| 19 | `TL002-A04` | `AVGO` | 1 | `stop` | 10.10 | 28,203 | 640 | 1,937 | `$0.013106` | `$0.010785` | `$0.010597` |
| 20 | `TL002-A05` | `COST` | 1 | `stop` | 11.02 | 31,611 | 640 | 2,205 | `$0.013766` | `$0.012129` | `$0.011941` |
| 21 | `TL002-A06` | `TSLA` | 1 | `stop` | 1.73 | 11,334 | 640 | 39 | `$0.008900` | `$0.003447` | `$0.003259` |
| 22 | `TL002-A06` | `TSLA` | 2 | `stop` | 10.00 | 12,594 | 11,264 | 1,789 | `$0.009411` | `$0.005925` | `$0.002613` |