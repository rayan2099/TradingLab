---
tags: [tradinglab, validation, contract-v2, claude-code-harness, results]
date: 2026-12-08
status: FAILED_STOPPED_AT_DV2-1
---
# Development validation v2: results (`D-114`)

Harness: Claude Code CLI (`D-113`), a distinct harness. Not equivalent to the Antigravity ALT-DEV results.
Requested `claude-sonnet-5-5`, effort `medium` (effort requested only; the CLI does not report it).
Not a scored examination. Frozen A01, A02 and ALT-DEV results unchanged. Spend `$0.00` (Pro subscription;
the CLI's notional cost figures are not charges). Invocations: 2 of 5 authorized (1 probe, 1 case).

## Probe (non-trading): PASSED
Served `claude-sonnet-5-5` on every assistant message (no auxiliary model). 6.6 s, 4 tool calls (Read, Read, Read,
Write), new input 3,102 tokens, cache read 4,899, output 503. Only Read and Write were offered; no MCP. The allowed
canary was read; the explicitly denied canary ("directory denied by your permission settings") and the unlisted
canary ("denied because Claude Code is running in don't ask mode") were both refused and neither token appears in the
telemetry. The JSON report parsed. Deadline kill verified offline only (`core/test_claude_code_controller.py`).

## DV2-1 (expected ENTER): FAILED, run stopped
| Item | Value |
|---|---|
| Raw / gated decision | NO_TRADE / NO_TRADE |
| Schema, contract | valid, `v2_polarity` |
| Evidence entailment | pass |
| Served model | `claude-sonnet-5-5` (all 9 assistant events) |
| Latency | 81.6 s (limit 120) |
| Tool calls | 5: packet, 3 charts, 1 write (limit 12) |
| New input tokens | 18,882 (16 uncached + 18,866 cache creation; limit 50,000); cache read 53,120 |
| Output tokens | **12,203 (limit 4,000: violated)** |
| Security | passed, 0 out-of-scope calls |
Two failures: wrong decision against the reference label, and the output-token limit. DV2-2..4 were not run.

### What the model concluded
All requirements MET (`zone.broken_high`, `pattern.fakey`, `method.stop`, ...), `zone.seller` ABSENT (seller about 2.8R
away), and **`zone.downtrend` PRESENT**: "the 60m chart is in an active downtrend (lower highs, lower lows)",
declared BLOCKING. Polarity vocabulary was used correctly throughout (the ERR-023 confusion did not recur). Facts it
read from the bars were accurate: zone 46.765–47.94 broken on 09-17, fakey mother 48.128/47.658, break 47.517, close
48.175, stop about 1.4%.

### Why it disagrees with the reference
The host labels 60m as `up` from its last two k=1 pivots (high 47.63 → 50.08, low 46.37 → 47.70). The synthetic 60m
pullback from 50.1 to 47.7 is a smooth six-day decline with no intermediate swing points, so bar by bar it is lower
highs and lower lows while the swing structure shows none. Engineering interpretation (not adjudicated): both readings are defensible on these bars. The
reference depends on an undefined point: whether a corrective pullback into a daily buyer zone counts as an
"established" 60m downtrend under the `D-112` policy. Recorded as `ERR-024`. The label is not changed.

### Engineering findings
- **Entailment asymmetry:** v2 checks an `ABSENT` disqualifier against host facts but not a `PRESENT` one. Here the
  model's `PRESENT` contradicted the host's `up` and still passed entailment. It fails closed (blocks ENTER), so it is
  safe, but it is an entailment gap. Not changed after execution began.
- **Output-token accounting:** the owner's 4,000-token ceiling was exceeded on an authorized call (12,203); the per-response cap could not prevent it beforehand. Claude Code's `output_tokens` at medium effort is far above the Antigravity-calibrated
  4,000 limit (the per-response cap does not bound a multi-turn total; reasoning tokens are likely included). A
  comparability finding; the limit stays frozen.

## Telemetry (outside the repository)
`~/TradingLab_Data/role_b_pilot/host_state/claude_code_probe/` (probe), `.../host_state/claude_code_runs/dev_v2/`
(stream, command, summary), `.../host_state/decision_turns/dev_v2/` (turn ledger, submission snapshot
`16ba7073…`), `.../owner_sealed_dev_v2/{dev_key.json,dev_v2_results.json}`.
