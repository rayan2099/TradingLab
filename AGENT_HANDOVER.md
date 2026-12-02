# AGENT_HANDOVER.md — TradingLab

> How a fresh agent resumes this work without losing accumulated knowledge.
> The repository is the source of truth; this file is the entry point.

## Read first (in order)

1. `MASTER_MISSION.md` — what and why.
2. `CURRENT_STATE.md` — verified snapshot (branches, engine, failures, data, capabilities).
3. `ARCHITECTURE.md` — current + target architecture and decisions.
4. `NEXT_ACTIONS.md` — prioritized roadmap and exact blockers.
5. `DECISION_LOG.md` — decisions and rationale.
6. `ACCEPTANCE_CRITERIA.md` — how success is measured.
7. `METHODOLOGY_KNOWLEDGE.md` — the methodology, provenance, fidelity rules.
8. `RESEARCH_REGISTRY.md` / `EXAMINATION_REGISTRY.md` / `ERROR_REGISTRY.md` / `MODEL_BENCHMARKS.md`.
9. `OWNER_SETUP.md` — exact commands + inputs the owner must provide to unblock live reasoning,
   market data, labels and platform access.

## Repository map

- `main` = merged Phase 1 Freqtrade lab (risk harness; **not** the methodology engine).
- `research/` = knowledge-extraction evidence trail (codex, PR #5).
- `runtime/` = V5.1→V5.3 reasoning engine (DeepSeek pilot + recovery + chart tools).
  - `README_V51/V52/V53.md` = per-version contracts and failure tables.
  - `DATA_MANIFEST.json` = hashed inventory of private resources.
  - `entail.py` = evidence-entailment verification (wired into `semantic_v53`).
  - `registry.py` = machine-readable examination/error registry tooling.
  - `paper.py` = deterministic paper-execution simulator (fills/fees/slippage/sizing/5% halt).
  - `examine.py` = on-case examination runner (evaluate → model → entailment → registry).
  - `test_*.py` = 188 tests (4 skip without private data).
- `registries/` = examination/outcome/error JSONL stores (created on first use; see its README).
- `docs/RISK_POLICY.md` + `user_data/strategies/lab_risk.py` = hard risk limits (authoritative).

## How to verify the environment works

```bash
cd runtime
python3.11 tools/make_synthetic_fixture.py     # if exam_data/v3_sample.json absent
python3.11 -m unittest -v                      # expect 188 tests, 4 skipped
```

## Private resources (NOT in repo — on the owner's Mac)

X corpus · Telegram export · `research.sqlite` · holdout images (B001/B002/B003) · Alpaca V5
datasets · `TradingLab_Agent_Handover.md`. Full inventory + sha256 in `runtime/DATA_MANIFEST.json`.

## Environment requirements for the *owner* to enable full capability

DeepSeek needs these to be present in the shell environment (never committed/logged):
`DEEPSEEK_API_KEY` (reasoning calls), `ALPACA_API_KEY` + `ALPACA_SECRET_KEY` (market data),
and the private data paths in `DATA_MANIFEST.json`. Real-money remains disabled until validated
readiness + explicit owner authorization. **Full, exact setup commands and the four blockers are
in `OWNER_SETUP.md`.**

## Hard rules

- Never expose credentials or API keys.
- Never commit private market data / transcripts / media.
- Never merge protected branches, deploy live execution, or commit funds without authorization.
- Never fabricate results; label everything IMPLEMENTED / TESTED / INDEPENDENTLY VALIDATED /
  FAILED / UNVERIFIED / BLOCKED.
