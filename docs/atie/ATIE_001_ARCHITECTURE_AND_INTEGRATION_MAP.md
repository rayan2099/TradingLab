# ATIE-001 architecture and integration map

Branch `atie-001/autonomous-examination`. Package `atie/` (about 1,300 lines) wires existing components into one continuous loop. It adds no research module. `core/` and `runtime/` are unchanged.

## The loop

```
ReplayData clock (one chronological stream of closed 15m bars, all symbols)
  per bar end t:  host processes bars ending at t  -> fills at the bar OPEN, gap-aware exits, equity mark, halt latch
  if t is a tick (every 60 min in RTH):
     brief (portfolio, memory, neutral universe overview, tool menu)            Observe / Discover
     model asks for tools (market, knowledge, portfolio, journal), up to 4 rounds  Hypothesise / Retrieve / Investigate
     model decides (entries, manage, uncertainty, notes)                           Evaluate / Decide
     host verifies: evidence ids shown? assessments valid? guard limits? trigger candles real and closed?
     host assembles the PTDP report from the model's own Arabic narrative -> Gate.submit -> permit or refusal   Verify risk
     permit -> pending order -> fill at next 15m open -> Account.on_bar each bar    Execute paper / Monitor
     model may EXIT (next open) or TIGHTEN_STOP (raise only)                       Manage / Exit
     outcome -> journal + Gate.record_outcome                                      Record
  loop continues; model halt or budget refusal stops model calls only, open positions keep their protective stops, flat at the end
```

## Who does what

| Model (intelligence) | Host (mechanics) |
|---|---|
| market understanding, what to look at, hypotheses | exact calculations (all `MarketView` ops), data formatting |
| which knowledge to apply, by `unit_id` and optional span | quotation retrieval and citation rendering (`atie/contract.py resolve_knowledge`) |
| rule assessments (`rule_id`, `status`) | rule roles, status vocabularies, role-semantic checks (`core/rule_roles`) |
| entry, stop, target, hypothesis, Arabic pre-trade narrative | sizing, costs, times, cutoff, PTDP report assembly, evidence-id validation |
| whether to hold, tighten or exit | risk enforcement (PTDP gate, `PortfolioGuard`, 5% halt latch), fills, accounting, journal |

The host never writes an analytical sentence and never fills a missing mandatory field. A report with a missing model field is frozen as `insufficient_data`, no permit is issued, and the refusal is journaled.

## Module map (`atie/`)

| File | Role |
|---|---|
| `config.py` | portfolio, context and budget configuration; refuses any looser-than-approved limit |
| `contract.py` | response contract `atie_v1`, strict parse (duplicate keys, NaN, unknown keys fail closed), `Episode` (what the model was actually shown), citation rendering, rule roles |
| `tools.py` | on-demand tools at one cutoff, refuse-not-cut size policy, neutral universe overview |
| `report.py` | PTDP v1.0 report assembly from model narrative plus mechanical fields; trigger candle verification |
| `replay.py` | `ReplayData` clock, `RealisticAccount` (gap-aware exits), `PortfolioGuard` |
| `loop.py` | the tick and bar loop |
| `models.py` | `ModelClient` protocol, `ChatCompletionsClient` (generic), `BudgetedModel` (ledger, 1.10 reservation factor, breach halt), `ScriptedModel` (offline) |
| `metrics.py` | performance, autonomy, intelligence, non-AI baselines |
| `journal.py` | SHA-256 chained JSONL |
| `novelty_audit.py`, `data_exposure_registry.json` | dataset novelty and leakage audit |
| `run_examination.py` | readiness, plan and guarded live runner |
| `tests/` | 22 offline readiness checks, fixtures and scripted agents |

Reuse, with exact import paths and test evidence, is in `ATIE_001_COMPONENT_REUSE_INVENTORY.md`.

## Model independence
The loop sees only `ModelClient.complete(messages, max_output_tokens)`. `ChatCompletionsClient` is configured by base URL, model id, key environment variable and prices (no vendor name in code). No model comparison is run or prepared.
