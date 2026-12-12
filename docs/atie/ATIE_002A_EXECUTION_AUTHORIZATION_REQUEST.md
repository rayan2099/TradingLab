---
type: authorization request (NOT an authorization)
status: nothing here is approved. No live run, no paid inference, no protected data has been used or will be without the owner's written decision.
date: 2026-12-12
---
# ATIE-002A execution authorization request

**Code under request:** the integrated commit named in the thread report (branch `atie-002/integrated`, local only, not pushed). Offline evidence: `docs/atie/ATIE_002A_READINESS.md`, `docs/atie/ATIE_002A_EVENT_DELIVERY_CORRECTION.md`, `artifacts/atie_002a_readiness/`.

## What the owner would be authorizing (all fields are proposals for the owner to set or change)
| item | proposal | basis |
|---|---|---|
| authorization id | owner-issued, containing `ATIE-002A`, single use | the live runner refuses an id with no recorded limits and any consumed id |
| mode | `atie/run_examination.py --mode live --monitor` with the model config of ATIE-001 (DeepSeek Flash) | the monitor flag is the only live-path change; wake calls count inside the same call and USD ceiling |
| universe | the six symbols of ATIE-001 (AAPL, MSFT, NVDA, AMZN, META, GOOGL) or the owner's list | owner decision |
| window | 5 sessions, owner to name the dates | owner decision |
| unexposed data | none exists to my knowledge: vendor data through 2026-12-02 has been exposed to development and ATIE-001 | the runner classifies a run with no unseen data `DEVELOPMENT_SMOKE_TEST` and needs `--accept-smoke-test` on the owner's explicit decision. 2022 and 2023 partitions stay untouched. |
| call ceiling | 220 calls (180 scheduled worst case plus 40 wake calls) | `max_tool_rounds + 2` calls per tick, 30 ticks |
| USD ceiling | USD 3.00 | worst case per call USD 0.014215 (31,000 input at 0.30/M, 4,096 output at 1.20/M): scheduled worst case USD 2.56, wake spend bounded at USD 0.107, observed ATIE-001 USD 0.0027 per call, expected spend about USD 0.6 |
| token bounds | 31,000 input and 4,096 output per call, as ATIE-001 | existing |
| wake limits | gap 30 min, 3 per day, 8 events per batch, 2 tool rounds, 40 wake calls, USD 0.05 checked before each wake | `MonitorConfig`; owner may change |
| risk and policy | long only, 1% risk, 3% stop, 5% drawdown halt, 3 positions, no leverage, 2.0R gross minimum, target evidence verified, PTDP permit, paper only | unchanged, enforced by tests |

## Remaining decisions for the owner
1. Authorize or decline the run, and set each proposal above.
2. Accept `DEVELOPMENT_SMOKE_TEST` classification (no unseen data) or provide a window that has not been exposed.
3. Whether withdrawn invalidated Fakey candidates should instead be pushed with an `invalidated` label (currently retrievable only).
4. Keep freshness at 240 in-session minutes for all classes, or set a class-specific value.
5. Supply the original DeepSeek diagnosis text for the correction record.
6. DeepSeek-authored independent knowledge examinations, lessons 6 onward and any transcription remain open and unauthorized.
7. D-116 verification and approval before it may replace any trend restriction.
8. Push and merge of the local branches (not authorized).

Not requested: any change to risk limits, any real-money trading, any protected data.
