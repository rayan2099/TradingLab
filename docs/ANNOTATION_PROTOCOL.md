# ANNOTATION_PROTOCOL.md — TradingLab

> How independent labels are produced from the teacher's own words. Source-grounded, never
> system-invented. Uncertain cases stay separate and are never scored as ground truth.

## 1. Clarification: B001/B002/B003 are benchmark cases, not exclusion ids

The three batches are **independently labelled benchmark cases**, *not* exclusion identifiers:

| Batch | Exam images | Location (owner machine) | Ground-truth source |
|---|---|---|---|
| B001 | 20 | `~/Downloads/TradingLab_v03/benchmark_B001/exam/` | `benchmark_B001/restricted_answers/answers.json` |
| B002 | 20 | `…/benchmark_B002/exam/` | `benchmark_B002/restricted/` |
| B003 | 60 | `…/benchmark_B003/exam/` (reserved) | `benchmark_B003/restricted/` |

Each answer entry is the **teacher's original reply**, not a finished label:

```json
{"case_id": "B001-001", "source_message_id": 205, "source_date": "…",
 "expert": "Abu Abdullah",
 "expert_replies": [{"id": 208, "date": "…", "expert": "Abu Abdullah",
                     "text": "… كجمالك مع التذكير بان الشمعة ذات الفجوة تحدد من افتتاحها وحتى اغلاقها …",
                     "edited": "…"}],
 "status": "pending_adjudication"}
```

A **separate** mechanism — `holdout_exclusions_v1.json` (salted message-id hashes + image sha256) —
exists purely for **leakage isolation** (which records/images to exclude from learning). Do not
conflate the two: the batches provide *answers to examine against*; the exclusion manifest prevents
those answers from leaking into training/retrieval.

## 2. Label schema (aligned with the existing `B00001_reviews.json`)

The prior review pass already uses a sound schema; the protocol adopts and extends it. One label per case:

```yaml
case_id: B001-001
image_sha256: <hex>
classification: chart | not_chart | ambiguous
symbol: <or null when not legible>
timeframe: <or null>
observations: <what is visible — deterministic facts only>
expert_interpretation: <the teacher's reply, paraphrased with its message id>
rules_cited: [<registry rule ids the reply invokes>]
decision: <zone/pattern/volume conclusion, or ABSTAIN>
outcome: <null unless the reply states a result>
uncertainties: [<what is not legible or not stated>]
evidence_message_ids: [<source ids>]
review_method: visual | visual + reply-connected
review_stage: pending_adjudication | adjudicated | disputed
adjudicator: <who froze the label>
```

## 3. Annotation rules (source-grounded)

1. **The teacher's reply is the only ground truth.** A label records what *he* said, with the
   message id. System interpretation is written in `observations`/`decision` and marked as such.
2. **No rule is invented.** If a reply cannot be mapped to a registry rule id, the case is marked
   `uncertain` and its text is kept verbatim for later reconciliation — never forced into a rule.
3. **Deterministic facts first.** `observations` records only what the image + bars show
   (candle classes, pivots, volume rank, timeframe); the AI fills this, but a human verifies it.
4. **Uncertain cases are separate.** `pending_adjudication` and `disputed` labels never enter a
   scored benchmark. Only `adjudicated` labels with an `adjudicator` count as ground truth.
5. **Leakage isolation.** Labels reference `image_sha256` and `evidence_message_ids`; before use,
   `runtime/holdout_guard.py` checks them against `holdout_exclusions_v1.json`. The restricted
   `answers.json` is **never committed** to the repository.
6. **Outcome is recorded separately** and never used to rescore the original decision (same rule
   as `registries/outcomes.jsonl`).

## 4. Procedure (per batch)

1. Copy exam images + `charts.json` into a working dir (never commit).
2. For each case, connect the image to its teacher reply via `source_message_id` / message id.
3. Produce `observations` (deterministic: candle classes, pivots, volume, timeframe) and
   `expert_interpretation` (the reply).
4. Map the reply to registry rule ids; if none fit, mark `uncertain`.
5. A human (or the owner acting as adjudicator) freezes `decision` + `adjudicated` status.
6. Run `holdout_guard.assert_clean` before any label enters a benchmark.
7. Append the frozen label to `registries/` (only the non-restricted fields; `answers.json` stays
   local and hash-referenced).

## 5. Current state

- **B001/B002** have `restricted_answers`/`restricted` with the teacher's replies; `status` is
  `pending_adjudication` — labels are **not yet frozen**.
- `B00001_reviews.json` (20 records) is the prior review pass; it is `review_stage`-tagged and has
  `outcome: null` throughout, so it is **not** a scored benchmark yet.
- Therefore **no scored, independently-labelled benchmark exists yet**; `semantic_accuracy` is
  correctly `null`. The protocol above is how to produce the first scored set.
