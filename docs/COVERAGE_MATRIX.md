# COVERAGE_MATRIX.md — TradingLab

> Knowledge-coverage audit across the teacher-derived sources. Counts only **unique rule ids** that
> appear in the glossary (which is the organized index of the transcripts), against what the Learning
> Engine and Retrieval Engine actually encode. Frozen evaluation labels (B002/B003) are **not** used
> to expand coverage — only development sources (transcripts, X posts, glossary, registry).

## Sources (development-only)

`runtime/glossary.py` (59 entries, 39 unique rule ids) ← lesson 1–5 transcripts + discussions;
`runtime/COURSE_RULE_REGISTRY_V08.json` (47 rules); `runtime/learning.py` (concept modules).

## Matrix

| Layer | Count | Note |
|---|---|---|
| Total glossary rule ids (methodological concepts) | **39** | unique rule ids across the 59 glossary entries |
| Registry rules (normalized) | **47** | incl. non-glossary rule ids |
| **Learning Engine concepts** | **7** (18 % of glossary) | gap up/down, volume.above, engulf_bull, zone.buyer, shooting, doji |
| **Retrieval Engine concepts** | **7** | same index as Learning Engine |
| Deterministic verification (coded) | **5 / 7** | gap, volume.above, engulf, zone.buyer (shooting/doji not yet coded) |
| Visual examples (exam_cases) | **6 / 7** | all but one module |
| Independently examined (benchmark) | **18** B001 cases | first measured accuracy 5.6 % rule recognition |

## Missing / incomplete (the 32 not yet module-ized)

Zones: `zone.uptrend`, `zone.downtrend`, `zone.prior_low`, `zone.prior_high`, `zone.broken_high`,
`zone.broken_low`, `zone.seller`, `zone.fib`, `zone.current`, `zone.opposite`.
Patterns: `pattern.engulf_bear`, `pattern.failed_bear`, `pattern.false_break`, `pattern.false_breakout`,
`pattern.inside`, `pattern.fakey`, `pattern.pin`, `pattern.above_sell`, `pattern.below_buy`,
`pattern.broken_buy`, `pattern.div_bull`, `pattern.div_bear`.
Candles/volume/method: `candle.prominent_buy`, `candle.sell`, `volume.below`, `volume.definition`,
`volume.high`, `volume.cause`, `method.entry`, `method.stop`, `method.stop5`, `method.confluence`,
`method.management`.

## Why coverage is the retrieval limiter

Retrieval top-1 = 50 % is bounded by the 7-concept index: a reference label whose rule is not a
module can never be retrieved. Expanding the modules (in development order: zones → patterns →
candles/volume → method) is the direct fix; it must be done from transcripts/X/glossary only, never
from frozen labels.
