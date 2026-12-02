# AGENT_HANDOVER.md — TradingLab

> How a fresh agent resumes this work without losing accumulated knowledge.
> The repository is the source of truth; this file is the entry point.

## Read first (in order)

Start with [AGENTS.md](AGENTS.md) and [TradingLab Home](TRADINGLAB_HOME.md). The repository root is an Obsidian-compatible vault; see [workflow](docs/OBSIDIAN_WORKFLOW.md). Verify historical claims against HEAD and registries before relying on them.

1. `MASTER_MISSION.md` — what and why.
2. `CURRENT_STATE.md` — verified snapshot (branches, engine, failures, data, capabilities).
3. `ARCHITECTURE.md` — current + target architecture and decisions.
4. `NEXT_ACTIONS.md` — prioritized roadmap and exact blockers.
5. `DECISION_LOG.md` — decisions and rationale.
6. `ACCEPTANCE_CRITERIA.md` — how success is measured.
7. `METHODOLOGY_KNOWLEDGE.md` — the methodology, provenance, fidelity rules.
8. `RESEARCH_REGISTRY.md` / `EXAMINATION_REGISTRY.md` / `ERROR_REGISTRY.md` / `MODEL_BENCHMARKS.md`.
9. `OWNER_SETUP.md` — exact commands + inputs to unblock live reasoning and platform access.
10. `docs/INTEGRATION_PLAN.md` — branch reconciliation (what PR #8 carries vs. the Claude Phase-2 lab
    and the local benchmark program).
11. `docs/ANNOTATION_PROTOCOL.md` — how B001/B002/B003 (benchmark cases + teacher replies) become
    scored ground truth; distinct from the exclusion manifest.
12. `docs/TRADINGVIEW_SETUP.md` — platform integration requirements + acceptance test.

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
  - `test_*.py` = 196 tests (4 skip without private data).
- `registries/` = examination/outcome/error JSONL stores (created on first use; see its README).
- `scripts/setup_resources.sh` = one-command resource discovery/validation/configure/report.
- `docs/RISK_POLICY.md` + `user_data/strategies/lab_risk.py` = hard risk limits (authoritative).

## How to verify the environment works

```bash
bash scripts/setup_resources.sh --skip-prompts   # discover + validate resources (one command)
cd runtime
python3.11 tools/make_synthetic_fixture.py       # if exam_data/v3_sample.json absent
python3.11 -m unittest -v                        # expect 196 tests, 4 skipped
```

## Private resources (on this machine, NOT committed)

X corpus · Telegram export · `research.sqlite` · benchmark exam images + teacher replies
(B001/B002/B003, `~/Downloads/TradingLab_v03/`) · Alpaca V5 datasets (`~/TradingLab_Data/`, sha256
verified 3/3) · holdout exclusion manifest · style guide. The lesson transcripts are not located.
Full inventory + sha256 in `runtime/DATA_MANIFEST.json`; discovery via `scripts/setup_resources.sh`.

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
