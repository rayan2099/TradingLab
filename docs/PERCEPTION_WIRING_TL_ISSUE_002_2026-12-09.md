---
tags: [tradinglab, perception, tl-issue-002]
date: 2026-12-09
status: IMPLEMENTED and TESTED offline; NOT closed (DeepSeek verification and one owner decision pending); $0.00, no model call
---
# TL-ISSUE-002: market perception wired to the agent (branch `tl-issue-002/perception-wiring`, built on `tl-issue-001/knowledge-wiring`)

## 1. Diagnosis checked against the code
DeepSeek's finding is correct. `core/perception.py` (`observations.v1`, D-123) had no caller on the model path or the live agent: its only importers were its own tests and `core/perception_exchange.py`, a research exchange host that no runtime uses. The V1 provider sent the model one narrow payload (trend label, V1 buyer and seller zones, one pattern, rule labels). The structural classifier (D-116) was host-only by design ("never written into a model-visible packet").

## 2. What now exists (all opt-in; frozen V1 untouched)
| Piece | File | What it does |
|---|---|---|
| Market tools | `core/market_tools.py` | `MarketView` over closed candles at one cutoff; 17 on-demand ops; whole-section packing; manifest |
| Prompt | `core/ai_decision_provider.py` | `build_ai_prompt(..., observations=None)` (byte-identical when off); provider `perception=True` |
| Request loop | `core/knowledge_loop.py` | the model may ask for market ops in the same rounds as knowledge ops; extra rounds still refused without a budget hook |
| Live agent | `runtime/agent.py` | default-on: `PERCEPTION_OBSERVE` (every section) and `MARKET_REQUEST` events; `agent.market(op, **params)`; `POST /agent/market`; `--frozen` turns it off |
| Small additive change | `core/perception.py` | `pivot_candidates` and `candidate_areas` accept caller-supplied width, lookback, distance and volume lookback; defaults unchanged (output proved identical to `a8662c3`) |

Ops: `describe, observations, candles, structure, pivots, areas, gaps, volume, breaks, candle_history, nearby, sma, rsi, divergence_inputs, fib, patterns, weekly`. Every answer says its kind (`fact`, `candidate`, `operational_definition`), echoes every parameter, and reports `rows_total`, `rows_returned`, `next_offset`. Missing data is `kind: data_missing`, never an empty success.

Reused rather than rebuilt: `core.perception`, `core.structural_trend`, `practice.engine` (swings, RSI, weekly), `practice.forward.sma`, `runtime.chart_v53` (teacher candle classes, volume rank), `core.volume_study.gap_range`, `runtime.reasoning` and `methodology_v12` (pattern detectors).

Where the teacher gave no number the caller must supply it and there is no hidden default: moving-average period, RSI period, volume lookback, swing width, Fibonacci anchors, level for a break. No volume class and no structural-versus-internal pivot is computed.

## 3. The limit that matters: the 9,000-token bound
Measured on 12 development symbols (real data): the full observation is 11.5k to 15.3k tokens; the V1 request with everything delivered is 22.9k to 26.4k tokens. The frozen bound is 9,000.
- **At 9,000:** the manifest of all 9 sections is always sent (every section named, delivered or not), but no section fits (median 9 of 9 omitted), and reserving the manifest displaces 12 of 31 knowledge units. The omitted sections are reachable only through extra request rounds, which are paid calls and are not authorized. This is the exact kind of gap item 7 forbids, so **the issue stays open** until the owner decides.
- **At about 24,000 (perception, no knowledge) or 28,000 (perception plus the 3,000-token knowledge block):** nothing is omitted in 10 of 10 cases and knowledge is identical to the run without perception. Worst-case cost per decision at ledger rates: 0.0086 and 0.0098 USD against 0.0041 today.
- A 30-decision pilot would cost at most about 0.26 to 0.30 USD, above the owner's 0.20 cap, so a pilot of about 20 decisions fits under it. Not authorized, not run.

## 4. Verification (`scripts/perception_acceptance.py`, offline, no spend; all 8 pass)
| # | Owner test | Result |
|---|---|---|
| 1 | `observations.v1` reaches the actual request | read back out of the request the transport receives; delivered sections equal the computed ones, whole and exact |
| 2 | On-demand market information | one scripted model round asks all 17 ops (plus a knowledge search) through the real provider and loop; 18 of 18 answers equal a direct computation; paging reconstructs all rows; an extra round is refused without a budget hook. Not proven: that a live model chooses to ask |
| 3 | Against raw data and independent references | 432 pivot sets, 144 SMA, 144 RSI, 720 gaps, 720 volume ranks re-derived naively: 0 mismatches. V1 engine pivots equal width-1 pivots in 144 of 144. Derived weekly candles equal the vendor's own weekly bars in 1,716 of 1,716 (o, h, l, c, v). Structural classifier equals an independent re-implementation of the D-116 text in 96 of 96. Hand-computed fixtures in the unit tests |
| 4 | Coverage matrix | 25 rows, 21 probes run live, all pass; `registries/perception_coverage_matrix.json` |
| 5 | No future information | outputs identical with six more days in the input, no bar ends after the cutoff, a future candle id is refused (24 symbol-cutoff cases) |
| 6 | No loss to limits | see section 3; no silent loss, one open owner decision |
| 7 | No regression of knowledge and operation | `scripts/knowledge_minimum_checks.py` 7 of 7 (includes the three suites, now with the new tests) |
| 8 | Frozen V1 preserved | the engine, trend classifier, zone verifier, turn guard, paper trader, PTDP and paper account are byte-identical to `a8662c3`; default prompt byte-identical; agent decisions identical with and without perception |

Honest limits: the structural classifier is the owner's operational definition, not teacher-certified. It matches its own text exactly, but it is a structure label, not a direction forecast (ESTABLISHED_DOWN agreed with the 40-bar close change in 16 of 25 cases, ESTABLISHED_UP in 12 of 19). The runtime sample data has three days of 5m bars, so its daily and weekly observations are thin and are reported as data gaps. The V1 decision path builds 15m, 60m and daily frames only; 5m exists in the data files but is not supplied there.

## 4b. Coverage matrix summary (25 rows)
PROVIDED 10, PROVIDED with the number supplied by the requester 6, PARTIAL 3, NEEDS OWNER DEFINITION 5, DATA PATH GAP 1. Needs an owner or teacher definition (not invented): uptrend line anchors, structural versus internal tops and bottoms, volume classes (high, very high), sloping lines, zone grading (course B, not Abu Abdullah). Partial: 5m not supplied to the V1 provider path; seller zone types beyond origin candidates; doji, pin and shooting-star have no detector in any engine. Data path gap: news and earnings.

## 5. Owner decisions
1. The input-token bound: raise it (about 24,000 for perception alone, about 28,000 with knowledge) or authorize paid request rounds, or accept that perception reaches the model only as a manifest.
2. Definitions the teacher did not give (section 4b).
3. Whether to supply 5m candles to the V1 provider path.
4. A live-model pilot of about 20 decisions (worst case under 0.20 USD) to test whether a model asks for and uses the observations.

## 6. Reproduce
```
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python scripts/perception_acceptance.py
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python -m unittest core.test_market_tools
```


## Review addendum (after the first commit)
- Definition searches (matrix `definition_searches`, 4 topics, top hits read with and without the AA_ORIGINAL filter): volume classes are five named levels judged by eye against previous candles, no number (AAL.L4.014.04; cvr:L262 AA_DERIVED says "no exact multiplier ... to be confirmed in the audio pass"); MA periods: one message pairs 15m/1h/daily with 200/100/50 (MSG.4632, average type not stated) and another discourages averages (MSG.7103), no lesson rule, quoted as reference only; RSI period: none; structural versus internal pivots: "internal bottoms" used without a definition (MSG.3287), "structural" not found in his words.
- Labels: the candle-class percentages come from the CVR compilation (AA_DERIVED, not verbatim lesson text); the D-116 structure label is "approved" for 60m and daily only, and other frames are labelled as the rule applied outside its approved frames.
- Matrix: 28 rows; all 54 perception-relevant audit concepts (categories 1 to 6) are mapped, 0 unmapped. New rows: candle geometry (body and wick shares provided; shape classes not defined), traded value and market quality, auction and depth data.
- Request loop overhead (its tool protocol, about 700 tokens) is now counted against the input bound.
- Frozen 9,000 recovery route (scripted model asks for the omitted sections by name, 3 per round): 3 request rounds, call sizes 8,827 / 12,846 / 21,223 / 21,998 tokens, only the first call inside 9,000, all 9 sections recovered, worst case about 0.025 USD per decision. That is more than one call at 28,000 (about 0.0098), so paid rounds are the dearer route.
- At 9,000 the manifest and loop protocol displace 14 of 31 knowledge units; do not enable perception at 9,000.
- Not covered: no runner builds the provider with perception on (only the live agent is default-on); 28,000 is the sampled maximum plus 5 percent, and 5m frames would add named omissions.

## Owner decision applied (2026-12-09T18:59Z)
The owner approved an input bound of 28,000 tokens for the isolated TL-ISSUE-002 path (a bound approval only: no paid pilot or model call). `core/ai_decision_provider.py` now defaults `max_input_tokens` to `PERCEPTION_MAX_INPUT_TOKENS = 28000` only when `perception=True`; every other path, and `PROPOSED_INFERENCE_SPEC` (9,000), is unchanged, and an explicit value wins. Test `TestBoundDefaults`; gate field `owner_approved_bound`, `recommended_within_owner_bound` is true (measured need 28,000 at the sampled maximum plus 5 percent; 5m frames or larger cases would show named omissions, never silent ones). Gate still 8 of 8. Open: DeepSeek verification, undefined definitions, 5m on the V1 path, live-model use unproven.
