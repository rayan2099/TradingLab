# ATIE-001 live-model examination execution plan and maximum cost

Nothing here is authorized. Live execution needs a new unique owner authorization id containing `ATIE-001`, a stated cap and call limit, a chosen model (model-agnostic; no comparison), and the owner's decision to run a DEVELOPMENT_SMOKE_TEST because no unseen data exists.

## Preconditions (all checked by `python -m atie.run_examination --mode live`, which refuses otherwise)
1. PTDP protocol `atie-001` registered in `runtime/ptdp_protocols.json` by an owner-reviewed change (proposal: `atie/ptdp_protocol_atie001_proposal.json`).
2. `--model-config FILE`: `{"base_url","model","key_env","pricing_usd_per_1m":{"input_cache_miss":x,"output":y},"name"}`; the key sits in the named environment variable and is never printed.
3. Empty output directory, new ledger, new auth id, `--cap-usd`, `--max-calls`, `--accept-smoke-test`.
4. Decide the data window (all permitted data is exposed; see the audit). Options: (a) accept a smoke test on the most recent exposed sessions; (b) authorize a post-2026-12-02 Alpaca fetch once free disk is above the 5 GB floor (now about 3.7 GB), which would give genuinely unseen forward bars; (c) authorize 2022 or 2023 protected partitions (not recommended, owner decision).

## Command
```
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python -m atie.run_examination --mode live \
  --auth-id ATIE-001-<OWNER-ISSUED> --model-config <file> --cap-usd <cap> --max-calls <n> \
  --symbols AAPL,MSFT,NVDA,AMZN,META,GOOGL --start <ET date> --end <ET date> --accept-smoke-test --out artifacts/atie_001/live_<id>
```
`python -m atie.run_examination --mode plan` prints the table below for the configured prices.

## Cost (DeepSeek-flash style prices USD 0.30 / 1M input, 1.20 / 1M output; replace with the chosen model's)
Assumptions: 6 ticks per day, up to 6 calls per tick (4 tool rounds plus decision plus one repair), about 3,600 base prompt tokens for 22 symbols, 31,000 input bound per call (PROPOSED, needs owner confirmation for ATIE), reservation factor 1.10, 4,096 output tokens reserved per call.

| Sessions | Ticks | Expected cost | Suggested hard cap | Suggested max calls | Worst case if every call hit the bound |
|---|---|---|---|---|---|
| 5 | 30 | about USD 0.24 | USD 0.49 | 105 | USD 2.73 |
| 10 | 60 | about USD 0.49 | USD 0.97 | 210 | USD 5.45 |
| 20 | 120 | about USD 0.97 | USD 1.95 | 420 | USD 10.90 |

The ledger reserves the worst case of each call before it is made and refuses past the cap, so spend cannot exceed the cap; if the cap is below what the run needs it ends early and says so. Recommended first run: 5 sessions, cap USD 0.50, 105 calls. Inference spend is subtracted in the reported net result. Estimates come from token arithmetic, not from a measured live run; the first live run measures them.
