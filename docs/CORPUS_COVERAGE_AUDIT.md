# CORPUS_COVERAGE_AUDIT.md — TradingLab

> Complete inventory of the teacher's chart examples vs. what each data provider can reconstruct.
> Produced BEFORE any paid subscription, per owner instruction. No purchase made.

## Corpus inventory

- **Benchmark:** 100 cases (B001 20 + B002 20 + B003 60), each a teacher/student chart screenshot with a
  teacher-authored reference interpretation in the restricted answers. `registries/benchmark_manifest.json`
  carries `image_sha256` + `source_message_id` (0 cross-batch overlap).
- **Teacher reference availability:** B001 has 18 cases with sufficient, isolated reference labels
  (`registries/b001_reference_labels.json`); B002/B003 references remain frozen (not accessed).

## Market / date composition (from OCR headers, B001)

- The corpus is a **mix of Saudi Tadawul (TickerChart) and US (TradingView)** charts.
- Date hints recovered: **2025** (e.g. B001-003 "Jul 03, 2025", B001-020 "Sun 13 Jul", B001-013
  "11:45 2025"). The course corpus is therefore **≈ 1.5 years old** relative to Dec 2026.

## The decisive constraint

**SAHMK intraday history is capped at 90 calendar days (Pro tier), and the corpus is ≈1.5 years old.**
Therefore SAHMK Pro **cannot reconstruct the teacher's intraday examples** (5m/15m patterns). Only
daily/weekly examples are candidates, and only if SAHMK's daily history reaches back to 2025 (depth
"varies by symbol" per the docs).

## Reconstruction feasibility by tier (estimated)

| Provider/tier | Intraday depth | Reconstructs 2025 intraday examples? | Reconstructs 2025 daily/weekly? |
|---|---|---|---|
| SAHMK Starter (149 SAR/mo) | none (daily/weekly/monthly only) | No | Possibly (daily depth unverified) |
| SAHMK Pro (499 SAR/mo) | 90 days (15/30/60min) | **No — corpus is 1.5 y old** | Possibly |
| SAHMK Business | 90 d (5min); 6 mo (15/30min); 1 y (60min) | No | Possibly |
| SAHMK Enterprise | custom depth | possibly (per agreement) | likely |
| Q4 / Argaam | unverified | unverified | unverified |

## What this means

1. **Do not buy SAHMK Pro for intraday reconstruction** — its 90-day limit excludes the 1.5-year-old
   corpus by construction. The subscription must be justified by *daily/weekly* reconstruction or by a
   deeper-history tier (Enterprise / one-time historical purchase), which must be verified first.
2. **US examples** (TradingView/Apple/NASDAQ) are reconstructible today from the already-authorized
   Alpaca IEX data (price geometry) — use these to develop and test the alignment engine now.
3. **Saudi intraday examples** require either (a) an authorized provider with >1-year intraday history,
   (b) a one-time historical export (if any provider offers it), or (c) image-based perception as the
   fallback (which remains necessary for non-reconstructible cases).

## Next actions (no purchase)

1. Quantify the exact Saudi-vs-US split and per-case dates across all 100 cases (refine the OCR date/
   market parser over the full header text, not just 3 lines).
2. Verify whether SAHMK (or Q4/Argaam) offers any extended historical intraday depth (Enterprise or a
   one-time bulk export) — and at what cost — before recommending anything.
3. Build the alignment engine on the US subset (Alpaca) in the meantime.
