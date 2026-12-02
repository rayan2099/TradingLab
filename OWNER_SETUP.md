# OWNER_SETUP.md — TradingLab

> Consolidated specification of what the owner must provide to unblock the next phase.
> The deterministic, offline layer is built and tested (187 tests, 4 skip); the remaining
> work — live reasoning, live market data, independent labels, visual perception and
> platform navigation — requires the resources below. Nothing here asks for credentials to
> be committed or shared; they are read from the shell environment only.

## 1. Current state (verified 2026-12-02)

- Repository `deepseek/baseline` (PR #8) consolidates the two unmerged workstreams
  (`research/` knowledge extraction + `runtime/` V5.1→V5.3 engine) and adds: evidence
  entailment, 9-pattern detection, evidence-grounded rule retrieval, a paper-execution
  simulator, and a machine-readable examination/error registry.
- `cd runtime && python3.11 -m unittest` → **188 pass, 4 skip**. The 4 skips need private data
  (see §3.4). Everything else runs offline on the synthetic fixture.
- No live DeepSeek call, no live market data, no real/paper trade has been executed.

> **Correction (2026-12-02, `scripts/setup_resources.sh` discovery run):** the private research data
> is **on this machine**, not on a remote owner box. Alpaca V5 datasets verified **3/3 sha256**;
> Telegram export, `research.sqlite`, the X corpus, the benchmark exam images + the teacher's replies,
> the holdout exclusion manifest and the style guide are all present. Only the API keys and the lesson
> transcripts are genuinely missing. See `docs/INTEGRATION_PLAN.md` §5.

## 2. The remaining blockers (and what each unblocks)

| # | Blocker | Needed for | Unblocks |
|---|---|---|---|
| 1 | No `DEEPSEEK_API_KEY` | live reasoning calls | semantic accuracy measurement, real gate proposals, error analysis (§5, §8 of the mission) |
| 2 | No `ALPACA_API_KEY` / `ALPACA_SECRET_KEY` | live market data (historical datasets are present and verified) | live-data acquisition; the V5.x runs and 1,000-case program already have their offline datasets |
| 3 | Lesson transcripts not located | spoken-voice term counts (`terms_v53`) | the 1 skipped `test_spoken_counts_match_private_transcripts`; voice fidelity |
| 4 | No TradingView/platform access | autonomous chart navigation | the operational environment (§6) |

The benchmark exam images and the teacher's replies exist but their labels are
`pending_adjudication` — see `docs/ANNOTATION_PROTOCOL.md` for how they become scored ground truth.

## 3. Exact setup

### 3.1 Live reasoning (DeepSeek)

```bash
# in the shell that runs TradingLab, never committed
export DEEPSEEK_API_KEY='sk-...'
```

- The engine calls `deepseek-flash`, non-thinking JSON mode, capped (≤24 calls, ≤400 KB total)
  and checks ceilings **before** any network call. Usage is logged; the key is never logged.
- A paid run requires explicit ceilings:

```bash
cd runtime
python3.11 run_v53.py --v5-dir "$V5_RUN" --out "$OUT" --execute-model \
  --max-calls 24 --max-total-request-bytes 400000
```

### 3.2 Market data (Alpaca)

```bash
export ALPACA_API_KEY='...'
export ALPACA_SECRET_KEY='...'
```

- Deterministic replay needs no keys (offline `dataset.json` files). The owner's V5 datasets are
  already inventoried in `runtime/DATA_MANIFEST.json` (`~/TradingLab_Data/experiments/alpaca_v5_*`).
- Reproduce the documented V5.1/V5.2 replay:

```bash
cd runtime
python3.11 replay_v5_datasets.py \
  --v5-dir ~/TradingLab_Data/experiments/alpaca_v5_20261202_114756 \
  --v51-dir ~/TradingLab_Data/experiments/reasoning_v51_20261202_115405
```

### 3.3 Private research corpus & labels (present, verified on this machine)

| Resource | Location | Status (this session) |
|---|---|---|
| X corpus | `~/Downloads/twitter-UserTweets-*.json` | ✅ found |
| Telegram export | `~/Downloads/Telegram Desktop/ChatExport_2026-11-28` | ✅ found |
| `research.sqlite` | `~/Downloads/TradingLab_v03/research.sqlite` | ✅ found |
| Benchmark exam images (B001=20, B002=20, B003=60) + teacher replies | `~/Downloads/TradingLab_v03/benchmark_B00{1,2,3}/` | ✅ found (`restricted_answers`/`restricted`, status `pending_adjudication`) |
| `holdout_exclusions_v1.json` | `~/TradingLab_Data/manifests/holdout_exclusions_v1.json` | ✅ found |

```bash
export TRADINGLAB_HOLDOUT_EXCLUSIONS="$HOME/TradingLab_Data/manifests/holdout_exclusions_v1.json"
```

- **Independent labels are the single highest-value unblock.** They convert the current
  `semantic_accuracy: null` into a measured number, which is the prerequisite for the
  acceptance criteria and for any competence claim.

### 3.4 Un-skip the four skipped tests (optional, for full verification)

```bash
export TRADINGLAB_V51_EVIDENCE='/path/to/the/original/V5.1/evidence'   # 3 replay tests
export TRADINGLAB_TRANSCRIPTS='/path/to/lesson/transcripts.json'        # 1 spoken-voice test
export TRADINGLAB_STYLE_GUIDE='/path/to/style-guide.json'               # optional, voice tuning
```

### 3.5 TradingView / platform navigation

The mission names TradingView as the intended operational environment. This is **not yet
integrated**. Before building it, verify (a) an authorized/ToS-compliant access method and
(b) data licensing. Automated chart captures are acceptable as an internal observation
mechanism; manual screenshots must not become an operational dependency.

## 4. Security & policy (non-negotiable)

- Never commit keys, transcripts, market data, Telegram/X material, or the style guide.
  The repository is public; private inputs are referenced by sha256 in `DATA_MANIFEST.json`.
- Real-money execution stays disabled until: independently validated evidence + the owner's
  explicit authorization. The paper simulator (`runtime/paper.py`) and Freqtrade harness
  (`user_data/strategies/lab_risk.py`) enforce the SAR 1,000 → 1,100 experiment's hard limits.

## 5. After setup — the next executable steps

Once §3.1–§3.4 are provided, the order of execution is:

1. Re-run the full suite to confirm 187/187 (0 skipped).
2. Run a paid DeepSeek case (`run_v53.py --execute-model`) → record the proposal + entailment.
3. Acquire the 30–50-case diagnostic benchmark labels → first semantic-accuracy measurement
   (`EXAMINATION_REGISTRY.md`, `runtime/examine.py`).
4. Batch the 1,000-case program (~50/batch) with `holdout_guard.py` isolation.
5. Wire `runtime/paper.py` into an engine run for the paper financial experiment.
