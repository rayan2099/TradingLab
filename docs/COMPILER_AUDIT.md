# COMPILER_AUDIT.md — TradingLab

> Independent review of the 30 "coded" concepts against the actual codebase. **Finding: the compiler
> overstates executability.** Only concepts whose `deterministic` reference resolves to a real,
> verifiable callable are "complete executables"; the rest are *partial measurement functions* or
> *described-but-not-implemented*.

## Verified callable inventory (measured, not assumed)

- `methodology_v12`: `engulf`, `false_break`, `false_breakout`, `close_above_sell`, `close_below_buy`,
  `broken_buy`, `mother_sequence`, `qualify`.
- `chart_v53`: `classify` (gap up/down, buying/selling), `volume_rank`, `candle`, `engulf`, `render_svg`.
- `paper`: `Account` (sizing/stop), `RiskLimitError` (5 % halt).
- `evidence_v52`: `build`, `compact_rules`, `relevant_rule_ids`.

## Audit result (30 coded concepts)

| Verdict | Concepts | Count |
|---|---|---|
| **Complete executable** (verifiable callable) | engulf_bull/bear, false_break/out, above_sell, below_buy, broken_buy, gap_up/down_sell, prominent_buy, sell, volume.definition/high, method.stop/stop5/management | **16** |
| **Partial / described-only** (no dedicated callable) | **zone.uptrend, zone.downtrend, zone.prior_low, zone.prior_high, zone.broken_high, zone.broken_low**, pattern.failed_bear, pattern.inside, method.confluence | **9** |
| **Not coded** (class C/D/F, honestly flagged) | doji, fakey, pin, shooting, divergence, volume.cause, fib, current/opposite zone | 10 |

## The critical gap

The **zone rules** — the teacher's market-maker zones, the *foundation* of the methodology — are the
main over-stated group: `uptrend/downtrend/prior_low/prior_high/broken_high/broken_low` have no
dedicated deterministic function; `qualify` touches some of this but is not a per-rule implementation.
Only the **candle and pattern** rules are truly executable. This means the deterministic engine can
own candle/pattern conventions today, but the *zone* layer is still inferred by the model, which is
exactly where the ~6 % retrieval/investigation failures concentrate.

## Consequence

1. The compiler must mark zone rules as **partial** until each has a verified function.
2. "Deterministic measurement" must not be read as "complete trading qualification" — a coded candle
   function is a measurement, not a qualification (per `METHODOLOGY_INTEGRITY_POLICY.md`).
3. The next implementation (after this experimental phase) targets the 6 zone functions.
