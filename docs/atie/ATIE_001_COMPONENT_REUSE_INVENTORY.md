# ATIE-001 existing-component reuse inventory

Status words: REUSED (imported by `atie/` and exercised by its tests), REUSED-UNCHANGED (also has its own passing suite), NOT REUSED (with the reason). Verified 2026-12-10 by import and by running the suites, not from READMEs. Suites run: `core` 385 tests OK; `runtime` test_paper + test_ptdp + test_holdout_guard 59 OK; `practice` test_ptdp_sim + test_practice + test_forward 40 OK; `atie` 22 OK.

| DeepSeek capability | Component | Verdict | Interface actually used |
|---|---|---|---|
| Market perception, structure, swings, zones, volume, indicators | `core/market_tools.py` `MarketView`, `load_developed_market` | REUSED-UNCHANGED | `MarketView(frames, symbol, cutoff).execute([...])`; frames from `CausalSymbolData.causal_frames(cutoff)` (bars with `end <= cutoff` only) |
| Causal bar loading | `scripts/v1_paper_trader.py` `CausalSymbolData`, `core/deterministic_engine.py normalize_rth_bars` | REUSED | RTH-normalized closed 15m, 60m (aggregated), daily bars |
| Knowledge retrieval | `core/knowledge_loop.py KnowledgeTools`, `core/knowledge_library.py Library` | REUSED-UNCHANGED | `search`, `fetch`, `provenance`; units carry id, authority, source, text |
| Rule roles and status vocabularies | `core/rule_roles.py` via `core/ai_decision_provider` (`RULE_ROLE_REGISTRY`, `ROLE_STATUSES`) | REUSED | host assigns roles; observation slips are warnings |
| Strict JSON parsing | `core/ai_decision_provider` `unique_object`, `reject_constant` | REUSED | duplicate key and NaN rejection |
| Token estimation and budget | `core/ai_decision_provider` `estimate_tokens`, `BudgetReservationLedger` | REUSED | persistent single-use ledger, 1.10 reservation factor added in `atie/models.py` |
| Position sizing, costs, slippage, halt | `runtime/paper.py Account` | REUSED (subclassed) | `RealisticAccount` overrides only `on_bar` (gap-aware) and `_close` (adds report sha); entry, sizing, fees, halt latch and the permit requirement are inherited |
| Pre-trade gate | `runtime/ptdp.py Gate/ReportStore`, `ptdp_builder` helpers `_ref`, `tf_ar`, `terms_v53` | REUSED-UNCHANGED | `Gate.submit`, `Permit.redeem` (inside `Account.open_long`), `record_outcome` |
| Universe monitoring and scanning | `practice/forward_scan.py`, `scripts/screen_universe_r3.py` | NOT REUSED | they rank and select (the scan is host discovery); ATIE gives a neutral alphabetical overview instead (`atie/tools.py universe_overview`) |
| Single-clock replay and journal | `practice/forward.py` | NOT REUSED | bound to the forward tracks, a hand-driven CLI and its own protocol; its ideas (one clock, mechanical exits, hash chain) are reproduced in about 80 lines (`replay.py`, `journal.py`) to keep a separate state directory |
| Autonomous trader scripts | `scripts/autonomous_*.py`, `ai_trader.py`, `replay_integrated.py` | NOT REUSED | retired by PTDP v1.0 or hard-wired to one vendor and model with no ledger |
| Walk-forward | `runtime/walkforward.py` | NOT FOUND | referenced by `runtime/README_PTDP.md` but absent from the tree |
| Legacy decision validation | `validate_and_gate_ai_response` (v3_role_aware) | NOT REUSED for ATIE | its mechanical quote check blocked five of seven live ENTERs; the new contract renders quotes on the host |

## Components created, and why none existed
`atie/contract.py` (a smaller contract with host-side citation rendering), `atie/report.py` (the PTDP report must carry the agent's own judgments; `ptdp_builder` writes canned claims), `atie/replay.py` (gap-aware fills), `atie/loop.py` (the one continuous loop), `atie/metrics.py` (baselines). Each fills a critical operational gap named here.
