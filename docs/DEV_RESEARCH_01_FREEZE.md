---
tags: [tradinglab, development-run, freeze, sonnet]
date: 2026-12-08
status: FROZEN before execution
---
# Development research run 01: frozen inputs, dimensions and resource policy

Owner authorization (2026-12-08 14:15Z): up to 9 Sonnet 5.5 invocations on real development data, unscored, `$0.00`
beyond the subscription. Not an independent qualification.

## Inputs (local, never committed)
- Plan `~/TradingLab_Data/research_historical/dev_run_01/plan.json`, sha256
  `8cc8374c875e38f5c26a3db729c1435562ade93c2a9cc2e63004ebde8cf8e395` (symbols, cutoffs, slice, runner, controller
  and compact-rules hashes; the run refuses to start if any changed).
- Three sessions of 4 symbols each, focal case = first case of a documented stratum: (a) fakey in a buyer zone with
  upward structure, 2 cutoffs 60 minutes apart, 2 rounds each; (b) fakey in a buyer zone with unclear structure,
  3 rounds; (c) correction in a buyer zone with no pattern, 2 rounds.
- Review packet for ChatGPT, built before any model call: 16 (symbol, cutoff) cases, sha256
  `d9ff220d57657ab2c0a12da2d8b6c66841a6d91ce873a146add7c1eb893861f5`.
- **Policy: current V1 unchanged.** No sensitivity-analysis configuration is used in the run.

## Evaluation dimensions (unscored)
`HISTORICAL_INVESTIGATION_PROCEDURE.md` §6, items 1 to 6, reported separately: integrity; chart reading against raw
candles; methodology judgement (pending independent labels); engine agreement (diagnostic only); investigation
coverage; efficiency.

## Resource policy
| Item | Value | Kind |
|---|---|---|
| Invocations | 9 at most, no retries, no model switch | enforced |
| Deadline per invocation | 120 s, local process killed | enforced locally; remote inference may continue |
| Output per response | 16,000 | enforced by the CLI |
| Cumulative output | reported against the 4,000 target | observed |
| New input per invocation > 80,000, or output > 48,000 | stops the batch | observed after the call |
| Paid overage | account flag off before the run; every call must report no overage | checked before and after |
| Served model | every assistant message `claude-sonnet-5-5` | checked after each call |

Stop at once on: out-of-scope file access, any bar at or after the cutoff, overage or unknown billing, another served
model, timeout or failed process, envelope breach. Analytical errors are recorded and the batch continues.
