# ATIE-001 live examination report (ATIE-001-LIVE-001)

**Class: DEVELOPMENT_SMOKE_TEST on exposed data. This run establishes no out-of-sample competence, generalization or profitability.**

**Headline limits stated first.** (1) The agent took no trade in 30 ticks, so position management, entry quality, stop and target selection, and citation semantic support were NOT exercised and cannot be assessed from this run. (2) Because the existing registry's mandatory entry set is the V1 bullish-fakey setup, entries were limited to that setup. (3) Perception and methodology judgments are UNREVIEWED: nothing below is independent validation.

## Execution facts (evidence: `ATIE_001_COST_AND_AUTONOMY_REPORT.json`, `window_freeze.json`, `budget_ledger.json`)
- Window frozen before the first call (rule in `atie/freeze.py`, chosen without prices): 2026-11-25, 11-27, 11-30, 12-01, 12-02 (ET). Six symbols AAPL, MSFT, NVDA, AMZN, META, GOOGL. Code head `90a3dc1`, clean tree, freeze record sha256 `b7ebcbe5...c568a`. Model `deepseek-flash`, thinking disabled.
- Ticks: 30 of 30 planned run (one, 2026-12-02 12:30, abstained after a failed repair). Human interventions: 0. Model halts: 0. Budget terminations: 0. Context-limit incidents: 0.
- Calls: 77 billed of 105 (28 left). Spend: USD 0.2079 of 0.50 (USD 0.2921 left). Tokens: 597,105 in, 23,987 out, 0 reasoning. Largest billed prompt 17,669 (bound 31,000); billed/estimated input at most 0.967, so the 1.10 reservation was never approached. No second paid run was made.
- Paper result: 0 entries proposed, 0 accepted, 0 trades, equity USD 266.67, inference cost USD 0.2079 (net after inference -0.2079). Equal-weight buy-and-hold over the window +5.26% (a different risk profile, not a target). Random matched baseline: none (no agent trades). P&L is not the evaluation basis.
- Mechanical: 6 malformed replies (5 repaired, 1 not), 6 repair calls, 3 tool refusals (`shapes` frame 15 without a limit, 11,780 to 13,168 tokens against the 6,000 cap), 0 gate rejections of any kind, 0 host exceptions, 0 transport errors.

## What the agent did (counts from the audit; judgments pending review)
28 of 30 ticks used tools (159 requests: structure 59, `rules` 27, nearby 24, candles 22, shapes 11, areas 10, knowledge search 3, volume 2, journal 1). It declared uncertainty on 26 ticks (CONFIRMED_NEGATIVE 14, MISSING_EVIDENCE 12). Its stated reasons for not entering were the mandatory zone.downtrend disqualifier (daily or 60m structure down) for most names, seller zones overhead, and no completed fakey trigger for NVDA (12-01, structure up) and AAPL (12-02). It asked for the rule registry 27 times and searched knowledge only 3 times, so knowledge use was thin.
Four spot checks of numbers it stated against the data (GOOGL 286.77 and +4.3%, META 605.63 and +2.68%, NVDA 149.68 and -4.46%, AAPL 351.85) matched exactly. Structure, zone and trend claims were not independently recomputed.

## Findings
- **Contract friction, mechanical:** five of six malformed replies were the agent echoing `{"type":"json_object"...}` inside its answer (the API's response-format setting leaked into the JSON); strict unknown-key rejection correctly refused them. One tick was lost. This is a contract and prompt issue, not intelligence, and was not changed during the run (frozen).
- **Tool design:** `shapes` at frame 15 with no limit exceeds the result cap; the refusal explained why. Whether the agent re-asked smaller is in the transcripts.
- **Not exercised:** entry path with a real model (trigger ids, mandatory-rule assessments, Arabic narrative, PTDP gate), position management, citations.

## Unresolved limitations
Missed valid opportunities cannot be determined without independent review (engine reference per decision is in the audit for reviewers only). Decision consistency needs repeats. Novelty none. The `atie-001` protocol entry is a local commit awaiting the file's reviewed-PR step. 2026-11-27 is a low-volume day but a full 26-bar session by the stated rule.

Files: `ATIE_001_DECISION_BY_DECISION_AUDIT.json`, `ATIE_001_FAILURE_CLASSIFICATION.json`, `ATIE_001_COST_AND_AUTONOMY_REPORT.json`, `ATIE_001_AGENT_INTELLIGENCE_ASSESSMENT.md`, `SHA256SUMS.txt`, `journal.jsonl`, `window_freeze.json`, `budget_ledger.json`, `ATIE_001_RESULTS.json`; `transcripts.jsonl` (complete model-visible messages and raw replies; contains market data excerpts, delivered privately, not committed).
