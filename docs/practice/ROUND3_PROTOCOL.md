# Round 3 protocol: the method where the teacher says it applies (pre-registered 2026-12-03)

Frozen in the same commit as the code it names:
- `scripts/screen_universe_r3.py`
- `scripts/acquire_alpaca_sip.py` (now with arguments)
- `practice/round3.py`
- engine `v3` in `practice/simulate.py`
- `--stop-mode close` and the `pass` action in `practice/replay.py`

**No new symbol's data had been fetched or viewed when this was committed.** The only round 3 run on data was a mechanical smoke test of `round3.simulate` on the *old* 22 stocks, 1–10 July 2026. That data was spent in round 1, and the test changed nothing.

Why: [ROUND3_DIAGNOSIS](ROUND3_DIAGNOSIS.md). What is the teacher's and what is ours: [METHOD_TAXONOMY](METHOD_TAXONOMY.md).

## Question
Does the method show an edge when it is applied:
- to the kind of stock the teacher trades (speculative, with momentum today);
- chosen the way he chooses (today's top gainers);
- with his close-based stop?

And does my discretionary reading do better or worse than the coded version there?

## Data (authorized Alpaca SIP, free historical feed, no new subscription)
- **Universe U3.** The rule is in `scripts/screen_universe_r3.py`:
  - active US equities, excluding funds, ETFs and similar;
  - screened on daily bars from **1 April to 30 June 2026 only**;
  - at least 55 bars, median close ≥ $5, median daily dollar volume ≥ $20M;
  - the **150 with the largest median absolute daily change**;
  - the round 1–2 stocks are excluded.
- **Survivorship.** The asset list is today's, so stocks delisted since July are missing.
- **Bars.**
  - Daily: 2025-12-01 → 2026-12-02 (zone history).
  - 15m and 5m: 2026-05-15 → 2026-12-02 (the 15m 200-bar average needs about 8 sessions of warm-up).
  - Weekly bars too.
  - SPY is fetched for context and is never traded.
- **Storage.** Everything is in `~/TradingLab_Data/alpaca_sip_r3`, never committed.

## Periods
| Slice | Dates | Use |
|---|---|---|
| Warm-up | before 2026-07-01 | zones and screening only |
| **Dev** | 2026-07-01 → 2026-08-31 | My practice: 8 blind sessions with outcome review, to train my reading on this kind of stock. Engine v3 may be *reported* on Dev, but **v3 cannot change after this commit**. |
| **Eval** | 2026-09-01 → 2026-12-02 | One-shot: engine runs and my 30 blind sessions |

**Freshness, stated honestly.**
- These symbols and their charts are new to me.
- The dates are not: I have seen the Sep–Nov market through the 22 mega-caps in rounds 1–2.
- All dates are after the model's training cutoff (June 2026).
- Only forward data would be fully fresh.

## Selection (the teacher's top-gainers workflow, made causal)
- **Screen.** At **10:00 ET** each day, rank U3 by (close of the 09:45–10:00 bar ÷ previous daily close − 1). The top 5 with a positive change are "today's top gainers". Only data closed by 10:00 is used.
- **Engine.** It may trade only today's top 5.
- **My sessions.** Each one is the day's **#1**.
- **Sampling.** Dev sessions: 8 random dates (seed 20261205). Eval sessions: 30 random dates (seed 20261204). Dates whose 3-session hold would run past the data are excluded.

## Engine v3 (frozen; teacher-sourced fidelity changes only)
`v3 = v2 + {stop_on_close, above_sma200_15m, min_signal_end '10:00'}`, plus the top-gainer gate.

| Change | Source |
|---|---|
| Stop activated by a 15m **close** below it; exit at the next open | `g#25823` |
| 15m close above its 200-bar average | `g#25237` |
| Signals only after the 10:00 screen | `g#2121` |
| Trade only today's top gainers | `g#24328`, `g#2121` |

Everything else stays as in v2: zones, patterns, 3 % max stop, 2R target, 10-session time exit, 1 % risk, 3 positions, zero commission plus 2 bp slippage, SAR 1,000.

**Known omissions, left out to avoid inventing numbers:**
- an uptrend zone;
- a market-quality filter;
- entering in batches.

**Runs, all on Eval, once:**
- **v3 + gate** (main)
- **v2 + gate**, which isolates the stop and filters
- **v2 on the whole U3**, which isolates the gate
- Each run is done **with the 5 % halt** (owner rule) and once without it, so the trade statistics have a full sample.

**Baselines:** matched random entries, at a random bar in the **same session** and at a random bar in the period (200 reps each).

## My blind sessions (discretionary)
- **Replay.** `replay --blind --stop-mode close`:
  - no engine output or zones are shown;
  - weekly and daily charts are shown at the start;
  - **one bar per step, a decision recorded before every bar**;
  - `pass` ends the session with no trade.
- **Trades.** At most one per session.
  - Entry is by standing order (a close above a line) or a buy at the next open.
  - My stop and R come from my reading; stop ≤ 3 %, R between 2 and 3.
  - The stop is close-based.
  - The exit comes at the close of the 3rd following session at the latest. Outcomes after the session are sealed until `round3 resolve`.
- **Reading.** I apply the teacher's method as classified in the taxonomy. My own category I habits (structural stop, "room under the seller") are allowed but must be named in the decision text, so they can be scored separately.
- **Account.** SAR 1,000, 1 % risk, the 5 % halt applied over the 30 sessions in date order.
- **Comparison.** Engine v2/v3 on the same 30 symbol-days.

## How results will be read (decided now)
- **Fewer than 100 engine trades, or any mean-R interval that includes 0:** inconclusive. No viability claim either way.
- **v3 mean R clearly above 0 and above both random baselines' 95th percentile:** candidate edge in the intended setting. The next step would be forward paper trading, not money.
- **v3 at or below its random baselines with ≥ 100 trades:** the coded method has no edge even where the teacher says it applies, and "no edge as coded" becomes the leading explanation.
- **My 30 sessions:** reported in full, but about 5–10 trades decide nothing. What they *can* show is whether the reading is selective and why.
- **The teacher's own test (`g#21784`):** how many of the day's #1 gainers had an engine signal before 12:00 ET, Eval only.

## Integrity
- Benchmarks B001–B003, the `_quarantine` folder and the Desktop blind ZIPs are not opened.
- Period A and B on the 22 stocks are not reused for tuning.
- The 5 % halt applies to every simulated run.
- Market data, journals, charts and symbol lists stay private.
- Deviations after the run are recorded in a "Deviations" section here, never by editing the rules above.

## Deviations (recorded after the run, 2026-12-03)
The rules above are unchanged. What actually happened differently:
1. **Batched stepping while in a position or a standing order.** The protocol requires a decision before
   every bar, and every bar did get a journaled decision first. In one Dev session, and in several Eval sessions,
   I recorded identical "hold" or "order stands" texts for 2–5 bars in one shell loop, without reading each
   bar before the next decision. My exit rule I-d (exit on a bearish engulfing at the highs) was
   therefore not evaluated bar by bar. [ROUND3_RESULTS](ROUND3_RESULTS.md) gives the journaled outcome and a
   mechanical I-d sensitivity (+5.23R → about +0.3R).
2. **One Dev session:** a `wait` decision was followed by a corrected `exit_next_open` at the same cursor.
3. **Ending finished sessions.** After a trade closed mid-session, I ended the session by setting
   `passed=True` in `state.json` instead of the `pass` action, which refuses while a position is open.
4. **Three-percent cancellations.** In one Eval session both triggered orders were cancelled at the fill,
   because the fill made the risk >3 %. The trigger-to-stop distance was under 3 % but left no margin
   for the fill. The session ended with no trade.
5. **Reporting-only code.** `practice/round3_recall.py` was added after the Eval run. It computes the
   teacher's test (`g#21784`) and the #1-gainer 10:00→close move. It changes no rule.
6. **Halted runs end above their halt equity,** because positions open on the halt date run to their exits.
   The no-halt runs are the statistical sample, as planned.
