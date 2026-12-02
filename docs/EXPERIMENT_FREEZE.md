# EXPERIMENT_FREEZE.md — TradingLab

> Frozen configuration for the experimental-validation phase. Do not introduce major architectural
> components until the A/B/C/D/E comparison, perception experiments, and unseen-chart evaluation are
> complete. Only documented, experimentally-justified bug fixes are allowed.

- **Commit:** recorded at freeze time (see DECISION_LOG D-029).
- **Model:** `deepseek-flash`, `thinking: disabled`, `response_format: json_object`.
- **Knowledge inventory:** `runtime/learning.py` (40 concepts), `runtime/glossary.py` (59 entries / 39 rule ids).
- **Compiler:** `runtime/compiler.py` (A/B/C/D/E/F classification; 30 coded / 10 not-coded).
- **Retrieval:** `runtime/retrieval.py` (hybrid: feature + Arabic term + token overlap + relationship + context).
- **Investigation:** `runtime/investigation.py` (observe → hypothesize → prioritize → retrieve → reject → conclude).
- **Scoring:** semantic grader (`scripts/diagnostic_17.py`) + isolated reference labels (`registries/b001_reference_labels.json`).
- **Partition:** B001 = development; B002 = frozen evaluation (used once per frozen config); B003 = final holdout.
