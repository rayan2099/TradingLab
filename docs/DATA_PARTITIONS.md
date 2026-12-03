# DATA_PARTITIONS.md — TradingLab (SIP, 2025-12-08 .. 2026-12-02)

> Chronological, non-overlapping, protected partitions over the 22-symbol SIP dataset. No lookahead;
> development never touches validation/out-of-sample for tuning.

| Partition | Window | Bars (approx) | Role |
|---|---|---|---|
| development | 2025-12-08 .. 2026-08-01 | first ~8 months | tune methodology/architecture |
| validation | 2026-08-02 .. 2026-10-01 | next ~2 months | select frozen config (used once per candidate) |
| out-of-sample | 2026-10-02 .. 2026-12-02 | last ~2 months | final unbiased viability measurement |

## Rules
1. A window is identified by (symbol, timeframe, timestamp); no window appears in two partitions.
2. Results on development are NOT counted as viability evidence; validation selects the config; only
   out-of-sample produces the final expectancy/PF/drawdown.
3. No optimization against out-of-sample; once a config is frozen and run on out-of-sample, it is
   consumed (re-running the same window is not a new result).
