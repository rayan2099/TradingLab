# registries/ — machine-readable examination & error store

Append-only, integrity-checked JSONL files behind `EXAMINATION_REGISTRY.md` and
`ERROR_REGISTRY.md`. Written by `runtime/registry.py`; never hand-edited.

## Files

| File | Created by | Contents |
|---|---|---|
| `examinations.jsonl` | `registry.record_examination()` | one examination per line, sha256-chained |
| `outcomes.jsonl` | `registry.record_outcome()` | later market behavior, keyed by `exam_id`, kept SEPARATE from the decision record |
| `errors.jsonl` | `registry.record_error()` | one error entry per line, sha256-chained |

These files are created on first use (empty until then). They are committed project
data: records reference chart evidence by **sha256 only**, never private market data,
Telegram/X material, transcripts, or credentials.

## Rules enforced by `runtime/registry.py`

1. **Unique, never-reused exam ids** (`EX-0001`, `EX-0002`, …).
2. **Required-field validation** (instrument, timeframe, decision cutoff, chart evidence,
   rules invoked, observations, investigation sequence, decision).
3. **Future behavior is forbidden inside an examination record** (`later_market_behavior`,
   `outcome`, `pnl`, `return`, …) — it must go to `outcomes.jsonl` so a decision can never
   be retroactively rescored.
4. **Duplicate counting is prevented** — duplicate exam ids are rejected.
5. **Tamper evidence** — every line is sha256-chained (`verify_chain()`).
6. **Leakage isolation** — an optional `HoldoutGuard` rejects records that reference a
   held-out message id or image.

## Usage

```python
from registry import record_examination, record_outcome, record_error, summary
record_examination('registries/examinations.jsonl', {
    'instrument': 'AAPL', 'timeframe': [5, 15],
    'decision_cutoff': '2026-11-27T18:00:00+03:00',
    'chart_evidence': 'sha256:…', 'rules_invoked': ['zone.buyer', 'method.entry'],
    'system_observations': {'pattern': 'engulf_bull'},
    'investigation_sequence': ['view 15', 'inspect candle'],
    'decision': 'ABSTAIN', 'agreement': 'UNLABELED',
})
record_outcome('registries/outcomes.jsonl', 'EX-0001', {'close_after_5_bars': 101.2})
summary('registries/examinations.jsonl')
```

## Current state

- Examinations recorded: **0** (no private data/labels in this environment yet).
- See `EXAMINATION_REGISTRY.md` for the field definitions and the 1,000-case program rules.
