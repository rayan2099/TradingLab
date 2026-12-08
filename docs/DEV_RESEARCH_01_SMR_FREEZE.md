---
tags: [tradinglab, development-run, freeze, sonnet]
date: 2026-12-08
status: FROZEN before execution
---
# Run 01 continuation on SMR: frozen inputs and policy

Owner authorization (2026-12-08 14:38Z): the 4 unused calls of the 9-call envelope, on SMR, at most 4 rounds, no
retries, Sonnet 5.5, subscription only. Unscored. The 5 earlier calls and their telemetry stay untouched.

- Plan `~/TradingLab_Data/research_historical/dev_run_01/plan_smr.json`, sha256
  `f5abbb91b9561021df7beefd08d8a15740fd6c0ca1e4e78a0aa1b6fccc0d09d5` (cutoff, data slice, runner, controller and
  compact-rules hashes). Cutoff = run 01's SMR cutoff.
- Resource policy: unchanged from [DEV_RESEARCH_01_FREEZE.md](DEV_RESEARCH_01_FREEZE.md) (120 s, 16,000 output per
  response, 80,000 new input and 48,000 output stop thresholds, same stop conditions).
- V1 strategy and acceptance criteria: unchanged.
- Offline check of the runner fix: the SMR part of run 01's failing request (charts plus `finish_step`) on the real
  slice is answered, `finish_step` is refused and a second round follows. `core` 140 tests (1 skip), `practice` 40.

## What differs from run 01
1. `finish_step` is refused beside a data request (`ERR-025`).
2. Prompt adds the owner's investigation discipline: model chooses timeframes; NOT_MET/ABSENT only for what was
   checked; INSUFFICIENT with `NOT_EXAMINED` for what was not; decide only after examining what the decision rests on.
   It does not name any timeframe to inspect.
3. Prompt states calls left for the step and the session; chart requests carry a `reason`.
4. After a finished step the replay advances 60 minutes only if at least 2 calls remain.
5. One-symbol universe (SMR).
6. Compact rules: the "Mod" line and a "Mod" citation removed (`ERR-026`).
7. Records note which timeframes had been served and whether the pattern was called absent without 15m (diagnostic,
   not a gate).
