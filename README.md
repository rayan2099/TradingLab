# TradingLab — Autonomous Trading Research Agent (current, 2026-12)

## What this is

TradingLab is a research platform to build an **autonomous intraday trading agent** that applies Abu Abdullah's Arabic candlestick/volume/market-maker-zone methodology. The original Freqtrade paper-trading baseline (see below) is preserved as a Phase-1 component; the active work is the autonomous ATIE loop.

**No real money. No live orders. Paper/backtest only. Long-only. No leverage.**

## Architecture (current)

| Component | Path | Role |
|---|---|---|
| Autonomous examination loop | `atie/loop.py` | monitor → discover → investigate → decide → execute → record outcome |
| Decision provider + role-aware contract | `core/ai_decision_provider.py`, `core/rule_roles.py` | v3 role-aware output contract (REQUIREMENT/DISQUALIFIER/OBSERVATION) |
| Deterministic perception | `core/perception.py`, `core/deterministic_engine.py`, `core/structural_trend.py` (D-116) | causal candles, zones, patterns, structure |
| Knowledge library + retrieval | `core/knowledge_library.py`, `core/knowledge_loop.py` | 13,263 units: verbatim teacher text (AA_ORIGINAL), registry paraphrase (AA_DERIVED), secondary research (SECONDARY_RESEARCH), owner/engineering |
| Market tools | `core/market_tools.py` | 17 on-demand ops (structure, areas, volume, candles, …) |
| Experiential learning | `core/experience_store.py` | unit-linked experience records (5 learning states) + reusable training records |
| Paper execution + risk | `runtime/paper.py`, `atie/economics.py`, `atie/portfolio_guard.py` | 1% risk, ≤3% stop, 5% drawdown halt, 2R owner policy |

## Capabilities

- Autonomous multi-symbol monitoring with event wakes (event-driven investigation).
- Role-aware decision contract that separates teacher rules from owner engineering restrictions.
- On-demand knowledge + market retrieval (no bulk prompt injection).
- Continuous experiential learning: decisions auto-recorded, reviewed, and retrieved in later investigations; training records emitted for future SFT/RL.

## Limitations (honest)

- No demonstrated profitable edge; all runs to date produced zero entries (primarily the owner D-116 "established downtrend" gate over-rejecting on the tested windows).
- Structural classifier (D-116) is an owner operational definition with weak agreement vs actual direction (documented 16/25, 12/19); not teacher doctrine.
- No live model competence claim; scripted replays prove plumbing only.
- 102 of 252 secondary-research units have no original body.

## Development status (2026-12-13)

TL-KI-002 (continuous learning) integration is complete and regression-clean; ATIE-003 remains paused pending owner-authorized verification. Confidential run artifacts (model transcripts, journals, ledgers, decision audits) are excluded from this repository and preserved locally.
