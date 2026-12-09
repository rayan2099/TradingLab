# DeepSeek independent verification brief: TL-ISSUE-002 (market perception)
Branch `tl-issue-002/perception-wiring` (local, built on `tl-issue-001/knowledge-wiring`). Do not push, do not trade, do not read sealed or 2022/2023 data. Report in Arabic with English terms where useful.

Verify independently (do not reuse the author's scripts as proof; write your own checks where you can):
1. **Diagnosis:** confirm on the base commit that nothing on the model path or live agent imported `core/perception.py`.
2. **Reach:** the `observations.v1` sections appear in the request the transport receives (`PERCEPTION_JSON`), are whole and equal to `core.perception.observe`, and the manifest lists every computed section as delivered or omitted.
3. **On-demand:** the model can ask for market information; answers are closed-candle only and echo parameters. Try bad inputs: unknown op, missing period for `sma`, a future candle id, a non-positive level.
4. **Accuracy:** re-derive from raw OHLC (pivots, SMA, RSI, gaps, volume rank, weekly versus the vendor weekly file, Fibonacci) and the D-116 structural classifier from its docstring. Look for cases where the classifier's label contradicts what a careful reader of the candles would say, and report them.
5. **No invented numbers:** confirm no volume class, structural-versus-internal pivot, moving-average period, RSI period or Fibonacci anchor rule is hard-coded. Check the coverage matrix `registries/perception_coverage_matrix.json` for rows marked PROVIDED that should be PARTIAL.
6. **Causality:** append future bars to the inputs and confirm no output changes.
7. **Limits:** at the 9,000 bound confirm nothing is silently lost (manifest present, omissions named, knowledge reserve logged); confirm the claim that nothing is omitted at the recommended bound.
8. **No regression and frozen V1:** run `scripts/knowledge_minimum_checks.py`; confirm the frozen files are byte-identical to `a8662c3` and the default prompt is unchanged.

One-command gate: `PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python scripts/perception_acceptance.py` (offline, about 1 minute, exit 0 = all eight pass). Not provable offline: that a live model asks for or uses the observations.
Report: `docs/PERCEPTION_WIRING_TL_ISSUE_002_2026-12-09.md`. Records: `DECISION_LOG.md` D-143.

## Update: owner-approved bound
Verify item 6 against the approved 28,000-token bound (`PERCEPTION_MAX_INPUT_TOKENS`, perception path only; default for `perception=True`, frozen 9,000 untouched for all other paths). Also check that `AIDecisionProvider(perception=False)` still defaults to 9,000. No paid pilot is authorized.


## Final additions (owner final corrective instructions)
Also verify: (a) with `RealFiveMinute` every 5m bar is a vendor row and none ends after the cutoff (gate T5 fields `real_5m_*`); no 5m bar is derived from 15m. (b) `AAL.L5.016.06` really says a simple 200 average on the 15-minute screen, and that no meaning for it is attributed to him anywhere in `core/market_tools.py`. (c) At 28,000 knowledge is identical to the run without perception (10 of 10) and any omitted section (3 of 10 cases: `lower.5m.mother_sequences`) is named in the manifest. (d) `scripts/knowledge_wiring_acceptance.py` still exits 0 (TL-ISSUE-001). (e) The pilot plan (`docs/PERCEPTION_PILOT_PLAN_TL_ISSUE_002.md`) measures use and citation truth, the runner cannot spend, and the cap arithmetic is right. (f) Grade the interpretation questions the scorer leaves open. Commands: `scripts/perception_acceptance.py`, `scripts/perception_pilot.py --dry-run`, `python -m unittest core.test_market_tools`.

## Round 3 (after your PARTIAL verdict): what changed and what to verify independently
Run from the repo root with `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python`. Data is private and not committed.
1. Default-on perception: `core/test_perception_path_guard.py` (AST scan of every `AIDecisionProvider(` and `Agent(`), gate T9. Confirm the frozen V1 exam runner opts out with a written ack and keeps 9,000; T8 byte identity with `a8662c3`.
2. Real 5m: `scripts/frame_history_audit.py` and `registries/frame_history_completeness.json` (5m/15m/60m complete; daily 359 days and weekly 52 weeks are shorter than his one year and five years; nothing synthesised).
3. Candle shapes (`core/candle_shapes.py`, op `shapes`): read each SPEC entry against the cited source ids; check that every numeric threshold is labelled `engineering_candidate_not_methodologically_approved`; gate T10 recomputes geometry, flags and completion by brute force on real data.
4. Swings and structure (`core/swing_levels.py`, op `swings`; `core/test_structure_reference.py`): check the 7 constructed cases against the D-116 text yourself; confirm no swing is labelled structural or internal; confirm the 40-bar close change does not decide.
5. Volume: op `volume` with lookbacks, distribution and same-time-of-day; confirm no multiplier or class is applied.
6. Cap: at 28,000 some sections are omitted whole and named in the manifest (4 of 10 cases); knowledge is identical in 10 of 10; about 35,000 holds all. The 31,000 bound is NOT applied (owner confirmation pending).
7. Regression: core suite (344 tests), runtime suite (299, 4 skipped), `scripts/perception_acceptance.py` (10 tests), `scripts/knowledge_wiring_acceptance.py`, `scripts/knowledge_minimum_checks.py`.
8. Register: `registries/perception_capability_register.json` lists proven and unproven capabilities. Model use of the perception is UNVERIFIED. Please judge whether this closes the PARTIAL blockers; do not treat passing offline tests as proof of competence.

## Round 3 addendum (owner thread 2026-12-09T19:39Z)
- Bound is now 31,000 (perception path only). Ten-case test: 6 of 10 cases deliver everything; the other 4 omit only `lower.5m.mother_sequences` (3 cases) and `lower.5m.candle_relations` (2 cases), named in the manifest and fetchable on demand; knowledge identical 10 of 10, none displaced. At 35,000 nothing is omitted.
- Please review `registries/perception_pilot_reference_cases.json` independently of the engine before the pilot, and report disagreements.
- History gap: daily is 359 days against one year and weekly 52 against five years. No longer history exists in the permitted local dev sets (alpaca_sip and alpaca_sip_r3 both start 2025-12-01); longer history would come only from the 2021-2023 download (blocked on disk, D-131) or the protected sets, which are not touched. Nothing synthesised.
- Development is stopped; this is the final state for your verification.
