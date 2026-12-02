# OPEN_SOURCE_EVALUATION.md — TradingLab

> Evaluation of the six open-source repositories against the actual deficiencies (retrieval,
> investigation, rendering, navigation). Conclusion first: **none needs to be adopted now** — the
> existing stdlib + Pillow components already demonstrate autonomous investigation — but several are
> targeted future infrastructure. Abu Abdullah's methodology stays the sole authority; no external
> trading strategy is adopted (see `METHODOLOGY_INTEGRITY_POLICY.md`).

| Repo | What it is | Value for TradingLab | Verdict |
|---|---|---|---|
| **lightweight-charts** | TradingView's chart renderer (JS) | nicer interactive web rendering | future (optional); our Pillow/SVG render already works for vision |
| **playwright** | browser automation | the future **TickerChart/TradingView adapter** (needs a logged-in session) | adopt **when** browser navigation is authorized; not blocking — we render our own charts |
| **browser-use** | LLM-driven browser agent on top of Playwright | higher-level autonomous navigation | future (only if manual Playwright selectors prove brittle) |
| **qdrant** | vector DB | semantic retrieval (Arabic embeddings) | future (only if token-overlap retrieval proves insufficient) |
| **langgraph** | graph agent orchestration | formalize the Investigation Engine loop/revisit | reference (our `investigation.py` already does observe→hypothesize→prioritize→reject→conclude) |
| **TradingAgents** | multi-agent LLM trading framework (fundamental/social/news/technical analysts + bull/bear debate + risk mgr) | its *orchestration pattern* (debate, risk manager) is a design reference | **do NOT adopt its strategies/analysts** — they import external trading opinions |

## Proof-of-concept already run (this session)

- **Self-rendered chart investigation** (`scripts/autonomous_investigate.py`): rendered AAPL 5m from
  Alpaca OHLCV with Pillow, read it with deepseek-flash vision, cross-checked 12 gaps + 5 engulfing
  deterministically, retrieved `volume.above` + `zone.buyer`, and concluded — no external platform.

## Decision rule

Adopt an external component only when a **measured** deficiency remains after the stdlib approach is
tried, and only as infrastructure (never as a source of trading signals). Each adoption must pass the
`METHODOLOGY_INTEGRITY_POLICY.md` regression checklist.
