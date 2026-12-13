---
type: implementation report
status: IMPLEMENTED and TESTED offline. NOT validated with a real model.
date: 2026-12-13
authorization: owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuYLg62XV8CN4wiqTZkTdVxY
base: 814d7bb; candidate code committed at 6904841 (before the opportunity inventory was built)
---
# Context efficiency correction

No paid inference, data fetch, replay or real trading. The input limit (31,000, estimate bound 28,181), methodology, risk limits, economic policy and PTDP are unchanged.

## 1. What filled the opening (estimated tokens, the recorded META review, system prompt plus brief)
| component | before | after |
|---|---|---|
| memory (last five decisions) | 7,858 | 1,936 |
| event batch | 2,340 | 2,055 |
| system prompt | 1,828 | 1,828 |
| tool menu | 1,573 | 1,626 |
| universe rows | 456 | 456 |
| contradiction list | 380 | 380 |
| symbol context | 310 | 310 |
| new memory note and omission counts | 0 | 202 |
| other (portfolio, limits, tick) | 144 | 144 |
| **opening total** | **14,949** | **9,011** |

The memory was mostly repetition: five whole summaries that restate each other, and one full record for every structural claim although `symbol_context` re-measures every symbol each review.

Across all 21 recorded reviews the opening was 6,061 to 15,607 (mean 11,067) and is now 5,902 to 9,011 (mean 7,171). The rebuild is validated first: with the code that ran, all 21 rebuilt briefs equal the recorded ones byte for byte (`scripts/live002_context_check.py`; `artifacts/context_efficiency/`).

## 2. What changed
- **Memory** (`atie/brief_memory.py`): the newest decision whole; earlier notes or summary only where it is the newest statement about a symbol; unresolved and incomplete investigations; earlier structural claims only when no longer true. Text is shown verbatim or left out whole and named. Nothing is summarised.
- **Originals**: `{"tool":"journal","op":"get","tick":...}` returns an earlier decision unchanged, with optional `fields`. All 20 recorded entries fit the 6,000 result cap (largest 2,619).
- **Events**: fields identical for a kind move to a legend; `expand_events` restores the originals exactly. Candle ids, event ids and numbers stay.
- **Rules tool**: the repeated search instruction is stated once.
- **Reserve**: the opening should leave 17,000 free (earlier optional items are left out, named, if needed; never positions, events, symbol context, the newest decision or unresolved items). While a follow-up is still possible, tool results may not use the last 4,500; the model is told how much is free and can ask for less. Each review journals a `context_budget` record.
- Both settings are engineering choices, not teacher rules. `compact_brief=False` restores the earlier brief.

## 3. The META review, reproduced
2026-12-08 10:30, rebuilt state, the three recorded replies, then fixed stand-in replies (not a model):

| request | tokens | what it was |
|---|---|---|
| 1 | 9,011 | opening |
| 2 | 15,715 | after the recorded first tool round |
| 3 | 21,439 | after the recorded second round (rules and knowledge) |
| 4 | 23,612 | follow-up sent (investigate now, levels not searched) |
| 5 | 25,324 | daily pivots (832) and 60m nearby (741) delivered; decision; 2,857 still free |

Before the correction the same review halted the run at 29,680.

## 4. Verification
306 `atie` tests pass (297 earlier, 9 new in `test_context_efficiency.py`). One earlier test assertion changed on purpose: a contradicted claim is now shown once (in the contradiction list) instead of twice. Offline dress rehearsal passes; its frozen artifacts were restored. Core, runtime and practice suites were not rerun (unchanged).

## 5. Limits
- Whether a model reasons better or worse with the shorter memory is unmeasured. An agent may need the journal tool where it read repetition before.
- The margin in the META case is real but not large: a heavier first phase would meet the 4,500 reserve and get CONTEXT_FULL.
- The token figure is the project's estimator, not the provider's count (billed counts ran below it in the recorded run).

# Independent opportunity inventory, 2026-12-04 to 12-11

Built by `scripts/opportunity_inventory_v1.py` from the project's earlier deterministic V1 screen (`core/deterministic_engine.py`, `docs/V1_HISTORICAL_PROTOCOL.md`), plus the agent policy's mechanical gates. It reads bars only, is not imported by the agent, and was run after the candidate code was committed. The detail file (with prices) is kept outside git at `~/TradingLab_Data/opportunity_inventory/live002_2026-12-04_11/`.

**Result: no case passed.**

| pass | completed bullish fakeys (15m) | passed |
|---|---|---|
| V1 protocol (4 to 10 bars, one session) | 11 | 0 |
| sensitivity: any mother sequence up to 40 bars, including across sessions (20 of 22 cross) | 22 | 0 |

Protocol rejections (a case can have several): higher-timeframe negativity 10, seller nearer than 2R 8, no retested broken-high buyer zone 5, seller inside the buyer zone 4, execution stop over 3% 1. Every one of the 11 fails at least two gates, and each fails a buyer-zone or seller gate, so the result does not depend on which trend definition is used. All 7 META cases across both passes, including the one the agent followed (12-08 09:45), are rejected; that one for a seller inside the buyer zone and a seller nearer than 2R.

**How much this says.** Little about detection. On 2026-01-05 to 10-01 (exposed data, same six symbols) the same screen passed 18 of 507 fakeys, about two a month. A six-session window would be expected to hold about one half of a case, so finding none is unsurprising. This window could test abstention, not the ability to catch a trade.

**What it is not.** Not an examiner's or the teacher's judgement. The buyer and seller zones are engineering readings (every unbroken one-bar swing high on 60m and daily counts as a seller), which is strict. Only completed bullish fakeys triggered on 15m are covered. No outcomes were computed. I wrote the agent code, so an independent methodology review is still needed. It does not change the earlier finding that the agent's stated META reason (no cited level above 683) was false: the screen rejects that setup for a different reason.
