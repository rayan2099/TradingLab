# INTEGRATION_PLAN.md — TradingLab

> Reconciliation of all branches and local working directories into one coherent repository,
> without losing accumulated research or introducing regressions. Verified against the remote and
> the owner's local machine on 2026-12-02.

## 1. Branch map (what exists and where it is)

| Source | Contents | In PR #8 (`deepseek/baseline`)? |
|---|---|---|
| `main` | Phase 1 Freqtrade lab (7 bots, risk v2) | ✅ (base) |
| `codex/comprehensive-knowledge-extraction` (PR #5) | `research/` knowledge-extraction layer + `docs/CANDLES_VOLUME_RULES.md` | ✅ restored |
| `claude/v52-controller-recovery` + `claude/v53-chart-tools-arabic` (PR #6/#7) | `runtime/` V5.1→V5.3 reasoning engine | ✅ (base) |
| `claude/project-thread-ohwu8c` / `jvxaag` / `gwnxhe` (PR #2/#3/#4) | Phase 2 Freqtrade lab + course-to-code mapping | ⚠️ **partially omitted** |
| `~/Downloads/TradingLab_v03/` (local, not a branch) | **existing benchmark/adjudication program** | ❌ not in any branch |

## 2. What PR #8 omitted (and the fix)

The Phase-2 Freqtrade-lab branches added files PR #8 did not carry. The valuable ones, now restored:

- `docs/COURSE_TO_CODE.md` — the **course→code mapping** with a per-rule coverage table (7 buyer
  zones, 12 intraday patterns, stop ≤3%, exits). **Restored this session.**
- `docs/history/PHASE1_AUDIT.md`, `docs/history/PHASE2_RESEARCH.md` — phase history. **Restored.**

The following Phase-2 *indicator-lab* artifacts remain in their branches and are **deliberately not
merged into the methodology line** (they are the "conventional indicator strategy" the mission says
is *not* the goal, kept only as a yardstick):

- `user_data/strategies/CandleVolumeV1.py`, `TrendRiderV1.py`, `lab_regime.py` + `archive/` strategies
- `scripts/scorecard.py`, `scripts/mtm_drawdown.py`, `scripts/paper.sh`, `scripts/setup_local.py`
- `tests/test_risk_unit.py`, `requirements.txt`

They are preserved in `origin/claude/project-thread-gwnxhe` and can be re-introduced under a clearly
labelled `lab/` path if the owner wants the indicator baseline in the same tree.

## 3. The existing benchmark program (previously unknown to the repo)

`~/Downloads/TradingLab_v03/` is a **working examination/adjudication program** that no branch
captures. Key pieces:

- `benchmark_B001/B002/B003/{exam,restricted}` — 100 exam images + the teacher's replies (see
  `docs/ANNOTATION_PROTOCOL.md`).
- `B00001_reviews.json`, `v04_adjudication.json`, `development_results_v13.json` — review/adjudication
  records (the `B00001` schema is adopted by the annotation protocol).
- `benchmark_v09.py`, `consolidate_v11.py`, `knowledge_v10.py`, `methodology_v12.py` — the research
  tooling whose outputs became the `research/` layer.
- `TradingLab_Knowledge.zip`, `TradingLab_DeepSeek_Exam.zip`, `TradingLab_Phase_A_Inputs.zip` + ~27
  more archives — accumulated history.

## 4. Integration strategy (no loss, no regressions)

1. **One methodology tree.** PR #8 keeps `runtime/` (engine) + `research/` (knowledge) + the durable
   docs + the restored `docs/COURSE_TO_CODE.md` + phase history. This is the authoritative tree.
2. **Indicator lab stays separate.** The Freqtrade Phase-2 strategies stay in the Claude branches,
   documented here; merge only if the owner explicitly wants the yardstick in-tree.
3. **Benchmark data stays out of the repo.** Exam images and `answers.json` are restricted; only
   their **schema + tooling** are captured (this doc + `ANNOTATION_PROTOCOL.md` + `registry.py`).
   Leakage isolation is `holdout_guard.py`.
4. **Regression guard.** The reconciliation changes only additive files + docs; the 188-test suite is
   the regression gate. Any merge of the Phase-2 lab must also pass `tests/run_checks.sh`.
5. **Local program re-entry.** The `~/Downloads/TradingLab_v03` tooling is re-entered via the
   annotation protocol and `registry.py`, not by copying its private outputs.

## 5. Corrected resource assessment

Earlier sessions marked the private data "blocked on the owner's machine". **That was wrong.** The
`scripts/setup_resources.sh` discovery run shows the data is on *this* machine:

- Alpaca V5 datasets — **present, 3/3 sha256 verified** (`~/TradingLab_Data/experiments/alpaca_v5_*`)
- Telegram export, `research.sqlite`, X corpus, benchmark exam images, teacher replies, style guide,
  holdout exclusion manifest — **present**

Only the **API keys** (`DEEPSEEK_API_KEY`, `ALPACA_*`) and the **lesson transcripts** are genuinely
absent. See `OWNER_SETUP.md` (updated).
