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
