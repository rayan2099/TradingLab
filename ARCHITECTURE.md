# ARCHITECTURE.md — TradingLab

> Current (verified) architecture and the target architecture it must evolve toward.
> This documents *design decisions and rationale*; see `CURRENT_STATE.md` for the factual snapshot.

---

## 1. Current architecture (verified against `runtime/` source)

The repository currently contains two adjacent but unmerged layers:

```
TradingLab
├─ (main) Freqtrade paper-lab — 7 bots, risk v2        # merged baseline
│    ├─ user_data/strategies/lab_risk.py   # hard risk limits (5% halt, 1% risk/trade)
│    ├─ scripts/safety_check.py            # refuses to start on any rule break
│    └─ user_data/strategies/*V1.py        # 6 indicator slots + benchmark (NOT methodology)
│
├─ research/     (codex, PR #5)  — evidence-traceable knowledge extraction
│    ├─ COURSE_RULE_REGISTRY_V08.json      # 47 normalized rules (byte-identical to runtime copy)
│    ├─ TRADING_RULES_MASTER.json          # codable rules + provenance
│    ├─ TEACHER_KNOWLEDGE_BASE.md / MOD_KNOWLEDGE_BASE.md
│    ├─ MESSAGE_REVIEW_INDEX.jsonl / CHART_CASES_DATASET.jsonl / FAILURE_CASES.jsonl
│    ├─ RESEARCH_PROGRESS.json             # extraction checkpoint (in_progress)
│    ├─ UNRESOLVED_QUESTIONS.md
│    └─ tools/ (V05–V13 research scripts; historical)
│
└─ runtime/      (v52→v53, PR #6/#7) — the V5.x reasoning engine
     ├─ methodology_v12.py    # OHLC primitives: engulf, mother_sequence, false_break, qualify
     ├─ agent.py              # deterministic Platform + Agent state machine (ABSTAIN by design)
     ├─ reasoning.py          # deterministic evidence: discover/volume/assess (hypotheses only)
     ├─ alpaca_v4.py          # market data acquisition (Alpaca IEX 5-min raw bars)
     ├─ chart_v53.py          # trading-environment navigation (viewport ops + SVG render)
     ├─ evidence_v52.py       # rule selection (fixed map) + compact paged evidence
     ├─ qualification_v5.py / v52.py   # candidate qualification + direction derivation
     ├─ semantic_v51.py / v52.py / v53.py  # DeepSeek model controller (JSON contract)
     ├─ terms_v53.py          # teacher Arabic terms + spoken voice
     ├─ holdout_guard.py      # data-leakage isolation
     └─ run_v3..v53.py + replay_*.py + test_*.py
```

### Data flow today

```
Alpaca IEX bars (offline dataset.json or mocked transport)
   → alpaca_v4.py (closed-bar paper calendar, future-bars rejected)
   → agent.py Platform (timeframe/zoom/pan/inspect viewport)
   → reasoning.py discover() → candidate (engulf/inside/fakey/failed_bear)
   → qualification_v52.py derive_side()
   → evidence_v52.py (relevant rules + paged evidence)
   → semantic_v5x.py → DeepSeek (JSON: {action: inspect|conclude, gates:{zone,obstruction,volume,entry}})
   → validate() (strict contract; references checked to EXIST, not to support)
   → proposal (never authorizes orders; ABSTAIN + risk veto default)
```

The deterministic engine reaches `pattern_geometry:SUPPORTED` but `zone/obstruction/volume/entry:UNKNOWN`.
The model layer may fill gates as *hypotheses*; they are never trusted to authorize anything.

---

## 2. Gap analysis vs the 11-layer target

| # | Target layer | Current state | Gap |
|---|---|---|---|
| 1 | Market data acquisition | `alpaca_v4.py` (IEX 5-min, offline replay) | **present but unverified live**; IEX volume not consolidated; no OHLCV-on-demand |
| 2 | Trading-environment navigation | `agent.py` + `chart_v53.py` viewport | present (deterministic viewport); **no real TradingView/other platform integration** |
| 3 | Visual chart perception | **none** (SVG render only, never read back) | **MISSING** — needs a vision component + deterministic cross-check |
| 4 | Deterministic verification | `reasoning.py`, `methodology_v12.py` | present for patterns; **zone/obstruction/volume are hypotheses, not verified facts** |
| 5 | Methodological knowledge retrieval | `evidence_v52.relevant_rule_ids` — evidence-grounded (this session) | **improved** — rules included only when the deterministic evidence exhibits their condition; still a rule-mapping, not source-document retrieval |
| 6 | Stateful multi-timeframe investigation | `agent.py` phases + `chart_v53.py` ops | present but **frame budget is engineering policy**, not methodology |
| 7 | Contextual reasoning | `semantic_v5x.py` DeepSeek controller | present; **semantic accuracy null** (no labels) |
| 8 | Independent evidence verification | `validate()` existence-only + **`entail.py` (this session)** | **partial** — structural entailment now enforced (overclaim/contradicts/unverifiable); mechanical clearance check implemented but degrades to `unverifiable` in the live V5.3 path |
| 9 | Risk management | `lab_risk.py` (Freqtrade) + `risk_veto` | present (hard limits) but **engine always abstains; no risk-scored decision path** |
| 10 | Paper execution | **`runtime/paper.py` (this session)** — deterministic fills/fees/slippage/sizing/5%-halt | **present as a standalone simulator**; not yet wired to a live engine run (`paper_orders` in the engine still 0) |
| 11 | Examination & improvement | `run_examination_50.py` + `runtime/registry.py` + `runtime/examine.py` (this session) | **present** — machine-readable registry + on-case runner (evaluate → model → entailment → record); the multi-case batch harness + feedback loop still pending |

---

## 3. Target architecture (decision, subject to experiment)

The deterministic/AI split is the load-bearing decision, already correct in spirit in V5.x and kept:

- **Deterministic layer** owns all numerical/geometric/temporal facts: bar aggregation, pivots,
  pattern geometry, zone range/retest/break arithmetic, volume comparison, no-lookahead,
  risk arithmetic, position sizing, paper-fill simulation. It is fully unit-testable offline.
- **AI layer (DeepSeek)** owns *interpretation*: what a structure *means* methodologically,
  which rules apply, whether evidence is sufficient, and — only as a proposal — gate states.
- **Evidence contract** between them: the AI may only cite evidence IDs the deterministic layer
  produced; a new **entailment checker** (§4) verifies the cited evidence actually supports the
  claimed gate state before a proposal is accepted for evaluation.

### Proposed component additions (in dependency order)

1. **`runtime/entail.py` (entailment checker) — IMPLEMENTED this session** — verify a proposal's
   gate claim against the cited deterministic evidence (geometry → rule → state). Deterministic,
   offline-testable. Repairs open issue #1 and the "incorrect conclusions" failure class without
   needing private data or API keys. Wired into `semantic_v53.investigate`. Remaining follow-up:
   feed V5.3 view candles back so the mechanical obstruction-clearance check works in the live path.
2. **`retrieval/`** — replace fixed rule map with evidence-grounded rule retrieval over the
   registry + `docs/CANDLES_VOLUME_RULES.md` + (later) the teacher/mod knowledge bases.
3. **`perception/`** — vision component (specialist model or deterministic image → chart
   reconstruction) with a deterministic cross-check; SVG render is the seed input.
4. **`examination/`** — the registry-backed examination harness (`EXAMINATION_REGISTRY.md`,
   `ERROR_REGISTRY.md`) and the 1,000-case program with leakage isolation via `holdout_guard.py`.
5. **`execution/`** — paper-execution simulator (fills, fees, slippage, position sizing, risk
   halt) wired to risk management; real money stays disabled.
6. **`platform/`** — TradingView / supported-platform integration for autonomous navigation
   (respecting access restrictions and data licensing).

### Rationale (recorded decisions)

- **Why deterministic-first for facts:** AI models misread numbers/spatial relations (V5.1 F4,
  F5); arithmetic and geometry must be verifiable and replayable, so they live in tested code.
- **Why DeepSeek as coordinator, not vision:** DeepSeek is strong at reasoning/extraction/code;
  vision reliability must be demonstrated before trusting it for charts, so a specialist
  component is added rather than assuming capability.
- **Why strict JSON contract (no metadata leniency):** harmless-looking extra keys were a real
  V5.1 failure (F2). Contract changes must be explicit code changes, never silent acceptance.
- **Why keep ABSTAIN as the default:** the engine is not yet semantically validated; abstention
  is the correct failure mode until acceptance criteria are met.

---

## 4. Naming and versioning conventions

- `runtime/` = active executable engine (V5.x lineage).
- `research/` = extraction evidence trail + historical tooling (V05–V13 research scripts).
- `verification/`, `retrieval/`, `perception/`, `examination/`, `execution/`, `platform/` =
  new components, each with its own `test_*.py` and a README stating what it is and is not.
- Version tags stay as the existing Vx scheme; new capability increments add a new Vx + README.
