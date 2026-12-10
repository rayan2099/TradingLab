# ATIE-001 paper portfolio, risk configuration and performance reporting

Configuration source: `atie/config.py`; resolved values: `docs/atie/ATIE_001_PORTFOLIO_AND_RISK_CONFIG.json`.

## Portfolio and risk (approved limits are ceilings; the config may only tighten them)
Capital USD 266.67 (SAR 1,000); risk per trade 1% including costs; stop at most 5% from entry; hard drawdown 5% (latched halt, no reset); max 3 positions; total open risk at most 3%; gross exposure at most equity (1x, cash-limited, no leverage); daily loss stop 3%; long only spot; no averaging down. `validate_config` raises on any looser value (tested). Costs: commission 0.05% (min USD 0.02) and 0.1% adverse slippage per side. Fills: next 15m bar open; a gap through a stop fills at the open, so the loss can exceed the planned risk (tested, labelled `stop_gap`); stop beats target inside one bar; open positions are marked to the last bar and closed at the end as `end_of_examination`.
Emergency stops: drawdown latch, daily loss stop, model halt (budget or ledger refusal, breach of the reserved token estimate) which keeps protective stops running and stops model calls only.

## Reported per run (`ATIE_001_RESULTS.json`)
- FINANCIAL: net P&L after costs, return, max drawdown, profit factor, expectancy, fees, time in market, inference cost and net after inference. Sharpe-type figures appear only with at least 30 trades; otherwise `NOT_REPORTED`.
- AUTONOMY: human interventions (counted by the runner, 0 in a clean run), independent discovery (symbols the agent put in focus), independent investigation (ticks with tool use), format recoveries, malformed and abstained ticks, failures handled without stopping, model halts.
- INTELLIGENCE: only mechanical facts are scored automatically (citation mechanical validity, evidence-id validity, assessment validity, entry refusal reasons, decision consistency counts). Contextual understanding, reasoning quality and semantic support of every citation are written to `citations.json` as `UNREVIEWED` for independent human or separately validated review. They are not auto-scored and nothing here claims them.
- BASELINES: cash; equal-weight buy-and-hold (labelled a different risk profile); randomized risk- and exposure-matched baseline (same number of trades, same hold lengths and the same stop-distance and reward-multiple shapes, same costs and 1% sizing, 200 draws, fixed seed, reports mean and p05/p50/p95).
- Every report carries `run_class: DEVELOPMENT_SMOKE_TEST` while no unseen data exists, and the rule that a short profitable run is not sustainable profitability. Results are never used to tune.
