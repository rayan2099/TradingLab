---
tags: [tradinglab, dataset, development, audit]
date: 2026-12-08
status: IMPLEMENTED (offline audit); no model has seen this data
---
# Historical development dataset and evidence-sufficiency audit (`D-117`)

Reproduce: `python scripts/historical_dataset.py audit` (venv, offline). Case lists and slices live in
`~/TradingLab_Data/research_historical/dev/` and are not committed. Case-list sha256
`99322c79ead12ede087052e52510513222efc7789733c6356c7a1f7228a04e4d`.

## 1. Source and partition
- Alpaca SIP, `alpaca_sip_r3` (5m bars from 2026-05-15). The replay builds 15m, 60m and daily from the same 5m bars,
  so the host and the model see identical candles.
- **Exposure ledger** (identities only, no labels): V1 audit and TL-L003 symbols, A01/A02 Part A and B, round 3 blind
  sessions, forward-test and rehearsal material. 110 symbols and 52 dates are excluded. B003 answers were not opened.
- Of the unexposed symbols, 10 are held back for evaluation. 43 are for development: 34 audited, 9 dropped for
  intraday gaps (a gap would split a daily candle).
- **Development dates:** 2026-07-15 to 2026-08-31 minus exposed dates, so every case has at least 40 daily candles.
  Limit: daily history starts 2026-05-15, so older daily zones are not visible.
- Holdouts: the 22-symbol `DATA_PARTITIONS.md` set shares no symbol with this universe. Telegram chart benchmarks
  (B001 to B003) are not used. Round 3's mechanical simulations did run over the whole universe, so these symbols are
  unseen by a trader model, not by the engine.

## 2. Case strata (selected by what is on the chart, not by agreement with the engine)
Fixed seed, at most one case per symbol, no reference labels attached.

| Stratum | Population | Selected |
|---|---|---|
| Fakey in a buyer zone, structure upward or corrective | 10 | 6 |
| Fakey in a buyer zone, structure down or undetermined | 190 | 6 |
| Fakey with no buyer zone (convincing invalid) | 134 | 6 |
| Correction inside a buyer zone, no pattern yet (wait) | 6 | 6 |
| Mixed or insufficient structure | 303 | 6 |
| Fakey obstructed by a seller zone | 273 | 6 |
| Midday sample, no condition at all | 782 | 6 |

"Buyer zone", "fakey" and "structure" here are engine detections used to find material. They are not the reference
answer. Reference labels from the source methodology do not exist yet (see blockers).

## 3. Evidence sufficiency
- History: all 782 midday samples had at least 40 daily candles. No sample was INSUFFICIENT for swings.
- Daily state: down 303, undetermined 351, up 70, corrective 58.
- 60m state: down 211, undetermined 398, up 87, corrective 86.
- **Both frames upward or corrective: 24 of 782 (3.1%).** At fakey closes: 12 of 334 (3.6%).
- Engine on 334 fakey closes: 6 qualified, 327 rejected, 1 abstain. Reasons (a setup can have several): higher
  timeframe negativity 250, seller nearer than 2R 242, seller inside the buyer zone 142, no retested buyer zone 127,
  execution stop over 3% 32, pattern stop over 3% 21, close below the zone 4.
- Higher high with higher low appears in 399 of 1,564 frame samples (25.5%), about what two independent coin flips
  would give. Together with 16% (daily) × 22% (60m) ≈ 3.6% against 3.1% observed, this suggests (not proven) that the
  3-candle pivot rule on real bars reads short-term noise rather than structural swings.
- **All 6 engine-qualified setups have undetermined structure, so V1 as now defined permits no ENTER the engine also
  qualifies in this sample.** Nothing was tuned to change this.

## 4. Disagreement between deterministic interpretations
| Old trend label → `D-116` state (both frames, midday) | Count |
|---|---|
| down → established down | 514 |
| sideways → undetermined | 651 |
| up → established up | 157 |
| up → corrective in uptrend | 144 |
| up → undetermined (swing low broken or mixed) | 98 |

- The old labels still sit inside `evaluate_v1_setup`, which treats sideways as acceptable. That is why it can qualify
  setups that `D-117` blocks. The engine was left unchanged; the structural requirement is applied on top of it.
- Source versus engine: the teacher mentions breakouts after a sideways range; `D-117` excludes them from V1 by owner
  choice, not because the source rejects them.
- Minor engine finding (not changed): `build_blinded_ai_payload` adds daily seller zones twice.
