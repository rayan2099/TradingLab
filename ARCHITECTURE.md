# ARCHITECTURE.md — TradingLab

> Current (verified) architecture, measured findings, and the target it evolves toward.
> Factual snapshot in `CURRENT_STATE.md`; decisions in `DECISION_LOG.md`; frozen config in
> `docs/EXPERIMENT_FREEZE.md`; partition in `docs/BENCHMARK_PARTITION.md`.

---

## 1. The measured result (what the architecture is FOR)

Same 18-case set, three information paths into `deepseek-v4-pro`:

| Supply | Rule recall |
|---|---|
| Raw vision (pixels) | 6–33 % |
| Prose observation | 61–67 % |
| **Deterministic computed facts (Config E)** | **93.3 %** |

Conclusion: **the reasoning layer is not the bottleneck.** Interpretation reaches 93 % when given
computed facts; the open problem is **observation/perception** (turning a chart into precise facts).

---

## 2. Current architecture (the two-stage pipeline)

```
                    ┌─────────────────────────────────────────────────────────────┐
                    │  PERCEPTION (observation layer)                              │
  OHLCV / screenshot │  zones.py   — swing/trend/broken-level observations         │
          │         │  chart_v53.py — gap/engulf/volume classify + SVG render      │
          │         │  align.py  — date+OHLC alignment (reconstruction validation) │
          │         │  scripts/ocr_headers.py — tesseract header identity          │
          └────────►┴─────────────────────────────────────────────────────────────┘
                    │  DETERMINISTIC FACTS (objective, never interpreted)
                    ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│  KNOWLEDGE (teacher-grounded, frozen)                                              │
│  glossary.py  — 59 entries / 39 rule ids (Arabic→English→rule→lesson→definition)    │
│  learning.py  — 40 concept modules (term, defn, measurement convention, triggers,  │
│                 examples, counterexamples, exceptions, mistakes, relationships,     │
│                 deterministic hook, exam cases)                                     │
│  compiler.py  — A/B/C/D/E/F executability classification + source→exec traceability │
│  retrieval.py — hybrid ranking (feature + Arabic + token-overlap + relationships)   │
│  investigation.py — dynamic loop (observe→hypothesize→prioritize→reject→conclude)   │
└───────────────────────────────────────────────────────────────────────────────────┘
                    │  structured facts + retrieved concepts
                    ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│  INTERPRETATION (deepseek-v4-pro, thinking:disabled + json_object)                 │
│  → structure / zone / completed pattern / decision / rules / reason                │
└───────────────────────────────────────────────────────────────────────────────────┘
                    │  fail-closed decision (observation|no_entry|abstain|exit)
                    ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│  EXECUTION (terminal/, paper-only)                                                 │
│  terminal/server.py — multi-instrument replay Lab (platform_v3 + chart_v53)        │
│  advance/halt/analysis/zone/trendline/paper_intent; SHA256-chained journal;         │
│  live_execution=False by design; paper intents are NOT fills.                      │
└───────────────────────────────────────────────────────────────────────────────────┘
```

### Key runtime modules (verified)
- `methodology_v12.py` — OHLC primitives (engulf, false_break/out, close_above/below, broken_buy, qualify).
- `platform_v3.py` — ScheduledPlatform (closed-bar viewport, multi-timeframe read).
- `entail.py` — deterministic evidence-entailment (verdicts ok/overclaim/contradicts/unverifiable).
- `paper.py` — Account simulator (stop-first fill, sizing, 5% halt, slippage+fee).
- `registry.py` — append-only SHA256-chained JSONL store (exam/outcome/error records).

### Scripts (the operational loop)
- `autonomous_navigation.py` — agent-driven: selects instrument/timeframe + hypothesis each step.
- `autonomous_session.py` — fixed multi-timeframe (5m/15m/60m) investigation.
- `autonomous_replay.py` — agent-driven navigation journaled through the terminal Lab.
- `config_e.py` / `investigate_deterministic.py` — deterministic-facts interpretation (the 93.3 % path).
- `diagnostic_17.py`, `stage_b.py`, `root_cause.py`, `compare_architectures.py` — the controlled experiments.

---

## 3. Workstreams (owner-directed split, 2026-12-02)

- **A — Historical teacher research:** Saudi data (SAHMK Tadawul-licensed, 90-day intraday cap),
  OCR identity, screenshot reconstruction. Blocked on: >1-year Saudi intraday data, US historical
  credentials, PaddleOCR (needs a dedicated non-hardened venv + ~1.5 GiB).
- **B — Terminal:** merged PR #10 (paper-only replay shell, 3/3 tests).
- **C — Autonomous intelligence:** demonstrated (agent-driven multi-timeframe, fail-closed).
- **D — Operational:** replay + journal + paper intents + halt, integrated.
- **E — Separation:** B001 dev / B002 frozen / B003 untouched; `docs/INDEPENDENT_EVALUATION_PROTOCOL.md`.

---

## 4. Target architecture (what remains)

1. **Perception floor:** replace OCR/vision identity extraction with a reliable multi-lingual OCR
   (PaddleOCR in a venv) or manual annotation of the ~75 unreadable corpus cases.
2. **Independent validation:** reconstruct teacher examples (Saudi + US) from authorized historical
   OHLCV, run Config E against isolated teacher-derived labels, score precision/recall/FP/abstention.
3. **Autonomous navigation → live:** extend the terminal with authorized live-feed + broker adapters
   (never enabled without owner authorization + independent validation).

Real-money execution remains disabled until independent validation + explicit owner authorization.
