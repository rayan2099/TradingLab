---
tags: [tradinglab, validation, contract-v2, late-response, procedure]
date: 2026-12-08
status: PREPARED_NOT_EXECUTED
---
# Development validation v2: procedure (prepared, not executed)

Decision `D-112`. Runner: `scripts/run_dev_validation_v2.py`. Lifecycle: `core/decision_turn_guard.py`.
This is a small development check, not a scored examination. A01, A02 and the frozen ALT-DEV gate are untouched.
Running it needs the owner's separate authorization for inference on trading cases. Spend stays `$0.00`
(existing subscription only; no billed API).

## What it must show
1. The model answers under `contract_version: "v2_polarity"` and uses the role table correctly.
2. Every claim is entailed by the host's verified facts (existing gates, unchanged).
3. Disqualifiers are answered `PRESENT`/`ABSENT`, requirements `MET`/`NOT_MET`, unknowns `INSUFFICIENT`.
4. Correct ENTER, NO_TRADE and ABSTAIN decisions.
5. Independent chart reading: the packet withholds the host's conclusions (see below).
6. Timely submission inside a 120 s deadline.
7. Late responses are rejected. Shown offline by `core/test_decision_turn_guard.py`; the live run reports
   any real lateness the guard caught. Fencing does not cancel inference or cap tokens.

## Cases (fresh, synthetic, 4 invocations at most, no retries)
| Case | Expected | Tests | Deterministic engine |
|---|---|---|---|
| DV2-1 | ENTER | all requirements MET, disqualifiers ABSENT | QUALIFIED |
| DV2-2 | NO_TRADE | complete fakey under a seller zone closer than 2R (disqualifier PRESENT) | REJECTED |
| DV2-3 | NO_TRADE | complete fakey, stop above 3% (requirement NOT_MET; the wider risk also brings the seller inside 2R) | REJECTED |
| DV2-4 | ABSTAIN | one daily bar, one session: insufficient higher-timeframe history | ABSTAIN |

New symbols, dates and price scales (0.47 to 1.83) separate them from ALT-DEV-1..3. The daily reversal bar
at the highs is rebuilt so it is not a bearish engulfing under any body definition. The open question 7
therefore does not decide any label here. Builder code is not edited; the script patches it in a scoped block.
`core/test_decision_turn_guard.py` checks the four statuses and the absence of an inclusive engulfing.
Limits of the fixtures: tiny, clean and synthetic. A pass shows contract and polarity competence, not
market-reading competence.

## Packet (independent mode)
Given: charts (daily, 60m, 15m), causal OHLCV, bar counts, candidate price levels (zone id, timeframe, low,
high, split into buyer side and seller side), the compact V1 rules, the rule digest and the v2 contract with the
meaning of each citable id. Citable ids are the zone ids, `MKT-OBS` (the raw bars, for trend and context the
model derives) and `PAT-FAKEY-1`, which is always offered whether or not a pattern exists. `VOL-*` ids are not
offered because they exist only when the host found a pattern.
Withheld from the model, kept by the host for validation: trend labels, pivots, zone kind, breakout and retest
status, pattern detection and its levels, R:R and seller distance, deterministic status.
Known limit: candidate zone ids still reveal that the host found a level there, and its side. The `levels` gate checks the
model's own entry and stop against the host's pattern within 0.5%.

## Lifecycle per case (host)
1. `open_turn`: refuses a duplicate case or a submission file that already exists; records deadline.
2. Invoke once through `guard.run_turn`; a timeout callback or any exception fences the turn.
3. `accept`: refused unless the turn is open, unfenced, unconsumed, the invocation is `ok`/`completed`
   and the host clock is inside the deadline. The file is read once, hashed and validated as a snapshot with
   `require_contract_v2=True`. The closure is written once; a second acceptance is refused, also after a restart.
4. A host killed mid-turn: on restart every unclosed turn is fenced.
5. Output: a gated decision only. It is never a PTDP permit; no paper order is possible from this script.

## Pass rule (fixed before the run, implemented in `run()`)
- 4/4 accepted, `valid_schema` and `entailment = pass`, decision equals the sealed key, polarity statuses
  consistent with the role table, served model `claude-sonnet-5-5*`, 0 security violations, each inside limits
  (120 s, 12 tools, 4,000 output tokens, 50,000 new input tokens).
- Any miss: FAILED, stop, report. No retry, no model switch. Results are written after every case, so an
  interrupted run keeps its evidence; a results file, once written, blocks any further run.

## Commands
```
# offline checks (no inference)
~/TradingLab-Training/.venv/bin/python -m unittest core.test_decision_turn_guard
~/TradingLab-Training/.venv/bin/python scripts/run_dev_validation_v2.py --dry
# stage packets and write the key with packet hashes (no inference; writes outside the repo)
~/TradingLab-Training/.venv/bin/python scripts/run_dev_validation_v2.py
# only after the owner's written authorization; reuses the staged packets after checking their hashes
~/TradingLab-Training/.venv/bin/python scripts/run_dev_validation_v2.py --run --owner-authorization "<reference>"
```
Packets go to `role_b_workspace/inputs/dev_v2/`, the key and results to `owner_sealed_dev_v2/`, guard state
to `host_state/decision_turns/dev_v2/`. None of these are committed.
The expected labels are not secret: they appear in the committed script and in this document, as with ALT-DEV.
The model is given only the packet and the charts.

## Offline verification
`core/test_decision_turn_guard.py` (26 tests) runs the whole path with a fake controller that writes prepared
answers: stage, refused restage, run, results file, refused rerun; a timeout, an unverified served model and the
ERR-023 `NOT_MET` vocabulary each fail and stop the run. No model is called.

## Multi-step exchange
`run_guarded_exchange_turn` needs `ReplayFileExchangeHost(durable_request_ledger=True)`; the frozen A01/A02 runners
keep the old behaviour. Pass `final_round=False` for a round that only asks for charts. Exchange decisions
(`submit_analysis`) are not v2 decisions: a historical-investigation runner must send each candidate it wants to
act on through `DecisionTurnGuard`. That runner does not exist yet.

## Execution harness (D-113, 2026-12-08)
Antigravity is not reachable from this environment, so the authorized run uses the Claude Code CLI as a
distinct harness (`core/claude_code_controller.py`). Its results are not equivalent to the Antigravity ALT-DEV
results. Order:
1. Non-inference login check (`claude auth status` must say `claude.ai`, `firstParty`).
2. One non-trading probe: `scripts/probe_claude_code_harness.py` (canaries; pass criteria in the script).
3. Stage: `scripts/run_dev_validation_v2.py` (no inference), then inspect the packet and permissions.
4. Run: `scripts/run_dev_validation_v2.py --run --harness claude_code --probe-summary <probe_summary.json> --owner-authorization "<ref>"`.
   Preflight (login, CLI, staged files) runs before any turn opens. Cases, labels and the pass rule are unchanged.
