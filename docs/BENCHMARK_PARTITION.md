# BENCHMARK_PARTITION.md — TradingLab

> Frozen data-partitioning strategy. Established **before** B002/B003 are accessed.

## Partition

| Set | Cases | Role | Status |
|---|---|---|---|
| **B001** | 20 | **diagnostic / development** — failures already analysed | used (failures under root-cause analysis) |
| **B002** | 20 | **frozen development-evaluation** — first generalization check, used once per improvement | **untouched** |
| **B003** | 60 | **final holdout** — used only when a candidate is frozen and no further tuning is allowed | **untouched** |

## Rules (no leakage, no self-scoring)

1. **A chart used to train, tune or improve the system is never counted as evidence of
   generalization.** B001 results may drive corrections, but the corrected system is only judged on
   B002 (then B003).
2. **B002 is consumed at most once per frozen correction.** Each correction is scored on a fresh,
   unseen B002 concept before it is accepted (per the learning-cycle rules).
3. **B003 is opened only at the end** for the final holdout evaluation, with the acceptance
   thresholds already frozen (`ACCEPTANCE_CRITERIA.md`).
4. **Perceptual/source-overlap audit** is run before any set is scored: image sha256 collisions and
   shared `source_message_id` across sets are flagged. (`benchmark_manifest.json` already carries
   `image_sha256` and `source_message_id` per case; the audit compares them across B001/B002/B003.)
5. Unresolved cases (insufficient evidence) are reported separately and never enter accuracy.

## Why

The first blind benchmark (B001) showed 5.6 % rule recognition. Treating B001 as development and
freezing B002/B003 prevents that low baseline from being "improved" by memorizing B001 — and gives a
clean, honest generalization measurement.
