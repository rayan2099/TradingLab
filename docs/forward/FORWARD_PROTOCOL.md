# Forward discretionary paper-trading protocol v1

**Authorised by** the owner's message of 2026-12-03 (`cmsg_01HQSEBXCPjGGo16mFvVNwDuYESQrDrqALyW14N2SaGVKQ`,
"Transition to forward discretionary paper trading"). It is registered as PTDP protocol
`forward-discretionary-v1` in `runtime/ptdp_protocols.json`. Merging that entry is the owner's review.

**What runs:**
- Claude is the trader.
- Deterministic code holds data, clocks, fills, costs, risk limits, the PTDP gate and the evidence chain.
- Paper only. `ptdp.LIVE_EXECUTION_ENABLED` stays `False`.
- Nothing is bought, and no order reaches any broker.

## 1. Tracks
| | Evaluation track | Learning track |
|---|---|---|
| Method | [FORWARD_METHOD_V1](FORWARD_METHOD_V1.md), frozen | may change between sessions |
| Plan | hash pushed **before the open**, or the day is excluded | hash pushed, timing recorded |
| Scored | yes | no; reported separately |
| Account | its own SAR 1,000 ledger | its own ledger |
| Corrections | written to `LEARNING_LOG.md`; they change only a future method version | applied freely |

- **First session.** The evaluation track starts with the first US session after the commit tagged
  `forward-freeze-v1`.
- **Shakedown.** 2026-12-03 is a learning-track shakedown of the harness.

## 2. Data and timing
- **Data:** Alpaca SIP via the free historical endpoint (`scripts/acquire_alpaca_sip.py`), with no new
  subscription. Bars for a session are fetched after that session closes, because the free feed cannot
  query the most recent 15 minutes.
- **Before the open:**
  - scan, charts and plan from daily and weekly bars closed before the session;
  - push the plan's hash to `PLAN_LEDGER.md`.
- **After the close:** fetch the day's 15m and 5m bars for U3 and SPY. Then run the session in
  `practice/forward.py` on one clock.
- **The clock:**
  - Each step reveals one completed 15m bar for every watched symbol, SPY and every open position.
  - A decision for every watched symbol and position must be recorded first. A decision is never edited.
  - The `decide` call must quote the last revealed bar's time.
  - Data after the cursor is never loaded into any view.
  - **One `decide` and one `step` per tool call.** I never loop them in a script. The harness cannot tell a
    loop from reading, so this is my rule, and a breach is a deviation.
- **Session order.** One track per date. Sessions run in date order, and the previous session must be
  finished first. With a position open, the next session must be the next trading day, so no bar of a
  position is skipped.
- **Missing bars.** A symbol with no trade in a 15m bar gets no bar that step:
  - an order for it expires unused;
  - a pending exit waits for the next bar that trades;
  - a D4 time exit due at a missing close happens at the next bar that trades.
- **Half days** (2026-11-27, 2026-12-24, 2027-11-26) end at 13:00 ET with 14 bars. Bars after the close are
  after-hours trades and are dropped.
- **Plan timing evidence:**
  - the ledger commit must be earlier than 09:30 ET and contained in a remote branch;
  - the push time shown on GitHub is the independent evidence;
  - the evaluation track also requires the `forward-freeze-v1` tag before the session, with the frozen
    files unchanged from it (the harness checks `git diff`).
  - The watchlist is read from the hashed plan file, so it cannot change after the open.
- **Missed run:** a missed post-close run delays a session; it never leaves a position unmanaged, because
  every bar is still decided in order.
- **Integrity limit:** the bars are on disk when the session is replayed. The guarantee is the harness's
  refusal to reveal them plus the hash-chained journal, not physical absence. A real-time feed would remove
  this; see § 8.

## 3. Orders, fills and costs (E, pre-registered)
- **Entry:**
  - at the next 15m open after the trigger close, plus slippage;
  - refused by the gate if the open is more than 0.5 × the planned risk per share away from the planned
    entry (approval expired);
  - refused if it pushes the stop beyond 3 %.
- **Exits:**
  - stop and engulfing exits at the next 15m open, minus slippage;
  - target exits at the target, or the open if price gapped through, minus slippage;
  - time exits at the session close, minus slippage.
- **Fractional shares** are allowed (Alpaca supports fractional market orders), sized by the gate to
  ≤ 1 % equity loss at the stop.
- **Partial fills:** an order of more than 1 % of the fill bar's volume fills only up to 1 % of it. At these
  sizes this never binds; it is recorded if it does.
- **Costs** apply in every scenario; the primary profile is used for scoring:

  | Profile | Commission | Regulatory fees (sells) | Slippage per side |
  |---|---|---|---|
  | **primary** | 0 (Alpaca self-directed) | SEC $20.60 per $1M + FINRA TAF $0.000195/share, each rounded **up** to $0.01; modelled as a $0.02 minimum per side | 0.10 % |
  | **stress** | same | same | 0.25 % |

  Sources:
  - [SEC fee rate advisory 2026-2](https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2)
  - [FINRA fee adjustment schedule](https://www.finra.org/rules-guidance/rule-filings/sr-finra-2024-019/fee-adjustment-schedule)
  - [Alpaca regulatory fees](https://docs.alpaca.markets/docs/regulatory-fees)

  FX: SAR is pegged at 3.75 per USD. A one-time funding conversion cost is ignored, because it does not
  depend on trading.

## 4. PTDP route (mandatory)
Every trade, accepted or rejected:
1. A full Arabic PTDP report (`runtime/ptdp_schema.json`), mode `historical_experiment`, protocol
   `forward-discretionary-v1`, `analysis_time` = the revealed bar's close.
   - `forward.py draft` computes the size and draws the actual charts: daily with the zones, 15m with
     entry, stop and target.
   - Every judgement field starts as `TODO` (including zone state, golden-rule side, opposing evidence), and
     an order with a `TODO` left or a missing chart is refused.
2. `Gate.submit` freezes it before the next bar is revealed.
3. The fill redeems the permit.
4. Outcomes are written back with `Gate.record_outcome`.

**Storage:**
- Reports, charts and journals stay in `~/TradingLab_Data/forward/` (private).
- Only hashes and aggregates are committed.
- **Rejected opportunities** are recorded too, as a report with status `rejected` or `incomplete_waiting`,
  or a journal line naming the rule that blocked it.

## 5. Scoring (decided now)
- **Primary metric:** mean R per trade after primary costs, and SAR equity.
- **Uncertainty:** a **day-clustered bootstrap** of mean R, with 10,000 resamples of session-days, which
  covers trades on the same day being dependent. Max drawdown and losing streak are reported.
- **Baselines**, all with the same costs, sizing, stop distance and exit rules:
  - (a) **matched random entry:** same symbol, same session, a random 15m bar from 10:00 to 15:00 ET, the
    same stop distance in %; 1,000 reps per trade.
  - (b) **random watchlist entry:** a random name from that day's plan, random bar, same rules.
  - (c) **SPY buy-and-hold** over the evaluation period, scaled to SAR 1,000.
  - (d) **the day's #1 gainer at 10:00:** buy at the next open, with the 1 % rule, a 3 % stop and exit at the
    close.
- **Claim levels:**
  - Fewer than 30 trades: descriptive only.
  - 30 or more: a claim needs the lower bound of the 95 % interval above 0 **and** above baseline (a)'s 95th
    percentile.
- **Stopping rule:** whichever comes first:
  - 30 evaluation trades;
  - 60 evaluation sessions;
  - 2027-03-31;
  - the 5 % halt.

  The track is not extended to chase significance.
- **Not just profit.** Each decision is also scored on the fidelity rubric (§ 6).

## 6. Fidelity rubric (per decision, 0/1 each; reported as rates)
1. **Zone:** the buyer zone is named and is a registry zone.
2. **Golden rule:** complete by a close.
3. **Trigger:** a registry pattern, completed on a close.
4. **Stop:** per `method.stop`, close-based, ≤ 3 %.
5. **Room:** ≥ 2R to the nearest seller.
6. **Opposing evidence:** listed, with honest blocking flags.
7. **Planned:** the trade was in the pre-session plan, or added at 10:00 with a written plan.
8. **Stepping:** every bar of the session was decided before the next was revealed (harness-enforced).
9. **Exits:** followed D1–D4 (harness prints the mechanical checks each bar).
10. **Passes:** declined trades name the rule that blocked them.

## 7. Deviations
Recorded in `docs/forward/DEVIATIONS.md` with date, what happened and its effect. They are never fixed by
editing past journals.

## 8. Operating without constant owner intervention: requirements
See [OPERATIONS](OPERATIONS.md).

## Freeze
Frozen at the commit tagged `forward-freeze-v1`, together with:
- `FORWARD_METHOD_V1.md`;
- `practice/forward.py`, `practice/forward_scan.py`, `practice/forward_score.py`, `scripts/forward_fetch.sh`
  and `practice/test_forward.py`;
- `runtime/ptdp.py` and `runtime/ptdp_schema.json` as they stand at the tag;
- the `forward-discretionary-v1` protocol entry.
