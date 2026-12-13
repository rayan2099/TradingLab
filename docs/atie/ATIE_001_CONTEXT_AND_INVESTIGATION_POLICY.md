> **Superseded in part (2026-12-13, TL-MAC-001).** The mandatory `zone.broken_high` and `pattern.fakey`, and the 15m-only trigger, no longer apply to ATIE. See `docs/atie/METHODOLOGY_AUTHORITY_CORRECTION.md`. The text below is the historical design.

# ATIE-001 dynamic context and investigation policy

Replaces the context-saturation approach (TL-ISSUE-002/003 packed the 31,000-token bound with observations, leaving about 1,000 characters for round 2).

## Initial brief (about 1,400 tokens for 2 symbols, about 3,600 for 22 with the system text)
Clock (ET), portfolio (equity, cash, drawdown, open positions with stops and targets, pending orders, limits), the last 5 decisions with the agent's own notes, a neutral alphabetical universe overview (last price, change vs previous close, 5-day change, distance above the 20-day high and low, day volume vs the 20-day median, held flag; no ranking, no scores, no host selection), and the tool menu. Enough to understand the environment; the rest is on demand.

## On-demand access (all causal, same cutoff; plus `rules`, the registry with mandatory-for-ENTER marks)
Market candles, structure, pivots and swings, candidate areas and gaps, volume, SMA/RSI/Fibonacci/patterns/shapes, breaks, weekly (every `MarketView` op, any symbol); knowledge search, fetch, provenance; `portfolio`; `journal` (earlier decisions and notes). Candle ids and knowledge unit ids shown become the only citable ground for that tick.

## Bounded, never silently truncated
- Per call input bound: `max_input_tokens_per_call` = 31,000, a PROPOSED number for ATIE (the owner approved 31,000 for the earlier perception path only). Checked on the raw estimator before every call; the ledger reserves est x 1.10.
- A tool answer above `max_result_tokens` (6,000) is refused with its true size and a hint (smaller `n`, `limit`, `offset`). It is not cut.
- If adding results would exceed the call bound, the results are withheld, the model is told `CONTEXT_FULL` with the reason, and nothing from them is citable.
- Up to 4 request rounds of 4 requests, then one forced decision. In a paid run the round count per tick is paced (disclosed in the brief) so the authorized call allowance reaches the last tick. The estimate bound is 31,000 / 1.10 so that the reserved figure stays inside the authorized 31,000, and billed input above 31,000 halts the run. Every limit is configuration and is reported.

## Missing information
The model declares `uncertainty.kind` and `missing[]`, may ask for the missing data in the same tick, and may revise its decision after the answer. Not trading is a valid, journaled decision. Notes persist to the next tick through `notes_for_next_tick`.

## Cutoff integrity and provenance
A test falsifies every bar after a chosen cutoff and proves the conversation up to that cutoff is byte-identical. Every journal row is SHA-256 chained; every PTDP report is frozen before the next bar is read.
