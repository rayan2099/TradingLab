# INDEPENDENT_EVALUATION_PROTOCOL.md — TradingLab

> The gate that must be satisfied BEFORE B002 is accessed. It freezes the configuration, defines the
> metrics (not recall alone), and enforces isolation of the teacher's reference answers from the system
> under evaluation.

## 1. Frozen configuration (record commit + these before any B002 run)

- Model: `deepseek-v4-pro` (reasoning) + `deepseek-flash` (dev only). `thinking: disabled`, json_object.
- Knowledge: `runtime/learning.py` (40 concepts), `runtime/glossary.py`, `runtime/compiler.py` (A/B/C/D/E/F).
- Perception: OCR-header identity (`scripts/ocr_headers.py`) + alignment (`runtime/align.py`, date+OHLC).
- Deterministic layer: `runtime/zones.py`, `runtime/chart_v53.py`, `runtime/methodology_v12.py`.
- Scoring: isolated reference labels (`registries/b001_reference_labels.json`) + independent semantic grader.
- Commit of each frozen component is recorded in the run manifest; any change reclassifies affected cases.

## 2. Metrics (a case must report all, not recall alone)

- **Perception accuracy** — did the OCR/alignment recover the correct symbol/timeframe/date/OHLC?
- **Methodological precision** — of the rules the system asserts, how many match the reference?
- **Methodological recall** — of the reference rules, how many did the system assert?
- **False positives** — asserted rules not in the reference (direction/type confusion counts).
- **Appropriate abstention** — UNKNOWN/abstain when evidence is insufficient, and NOT abstaining when
  evidence is sufficient.
- **Data integrity** — reconstruction only counted when symbol/timeframe/date/OHLC are verified.
- **Generalization** — scored on unseen (B002) cases, never on cases used for development.

## 3. Isolation rules (no self-scoring)

- Reference labels derive ONLY from the teacher's reply + course source, never from the model's output.
- The grader is a separate prompt that checks meaning/convention/conclusion against the teacher-derived
  reference; its agreement is itself audited (partial vs full vs incorrect-convention vs unsupported).
- Deterministic self-labeling is reported separately and is NEVER counted as independent competence.

## 4. Acceptance thresholds (from ACCEPTANCE_CRITERIA.md)

- Frozen quantitative thresholds are declared BEFORE scoring; a result that misses them is FAILED, not
  re-scored. No retroactive threshold adjustment.

## 5. B002 access conditions

- Access B002 only after: (a) the frozen config is committed, (b) the independent-labeling process is
  established and audited, (c) the metrics above are implemented and run on B001 first, and (d) the
  owner is notified. B002 is consumed at most once per frozen config. B003 stays untouched.

## 6. Reconstruction-data reality (current)

- Reconstruction is PROVEN on synthetic fixtures (round 28). Real teacher examples (~2025) are NOT yet
  reconstructible: US needs historical OHLCV (Alpaca credentials absent) and Saudi needs SAHMK deep
  history (90-day intraday limit vs 1.5-year-old corpus). Until data/credentials are provided, the
  evaluation proceeds on synthetic fixtures + any example whose history is obtainable.
