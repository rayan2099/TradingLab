---
type: preflight record
status: PREFLIGHT COMPLETE OFFLINE. NO PAID EXECUTION HAS OCCURRED. Execution needs the owner's explicit authorization of the exact command below. DEVELOPMENT_SMOKE_TEST on previously exposed data: not an out-of-sample, generalization or profitability examination.
date: 2026-12-12
owner directive: "ATIE-002A, Final Preflight and Execution Preparation", 2026-12-12T12:06Z, with the owner's rulings of 12:08Z
---
# ATIE-002A preflight

## 0. Owner rulings applied
1. The corrected event-delivery architecture is retained (D-159 to D-162).
2. Already-invalidated Fakey candidates are not pushed as active opportunities; they stay retrievable with their invalidation evidence; an invalidation touching something the agent was shown, or an open or pending position, raises an alert (D-163).
3. DeepSeek's original diagnosis is preserved verbatim in `docs/atie/historical/DEEPSEEK_ORIGINAL_EVENT_AUDIT.md` (sha256 prefix 328f28091fccc9c4 of the file as supplied) and is superseded, not the current verdict. The three layers (original, corrected audit, reproduction) are kept separate in `ATIE_002A_EVENT_DELIVERY_CORRECTION.md` section 1. The 20-tick fixture is recorded as an **examination-design defect**; the first-in-first-out and no-priority weaknesses are recorded as **separate, real engineering weaknesses**.
4. The broader state-driven market architecture is deferred (`ATIE_STRATEGIC_PROPOSAL_STATE_DRIVEN_MARKET_ARCHITECTURE.md`). No further architectural development was done.

## 1. Identity of the run (what the command pins)
| item | value |
|---|---|
| examination id | `ATIE-002A-LIVE-001` (prepared in `AUTH_LIMITS`, single use, refused without `--owner-authorization-ref`) |
| model | `deepseek-flash` via `atie/model_config_deepseek_flash.json`: base_url `https://api.deepseek.com/chat/completions`, pricing USD 0.30 per million input tokens (cache miss, no cache credit), USD 1.20 per million output tokens |
| integrated commit | the commit named in the thread report; the runner freezes `git HEAD`, the code fingerprint, config, system prompt and tool menu hashes into `window_freeze.json` and refuses a tree with uncommitted tracked changes |
| universe | AAPL, MSFT, NVDA, AMZN, META, GOOGL (must equal the authorization) |
| session window | last 5 sessions up to 2026-12-02: 2026-11-25, 11-27 (early close 13:00), 11-30, 12-01, 12-02; rule fixed in `atie/freeze.py`, chosen without reference to prices; 27 scheduled ticks. The same sessions were used by ATIE-001 and by development: exposed data. |
| class | DEVELOPMENT_SMOKE_TEST, needs `--accept-smoke-test` (the owner's explicit decision, given 2026-12-12T12:06Z in the request that names it) |
| limits | at most 220 inference calls and USD 3.00 |
| protected data | 2022 and 2023 partitions, B001 to B003, `eval_set_v1` and every sealed file are not read |

## 2. Cost: reconciling USD 0.0142, 220 calls and USD 2.67, and the USD 3.00 ceiling
- **Per call worst case.** The ledger reserves `ceil(1.10 x estimated input tokens)` at USD 0.30 per million plus 4,096 output tokens at USD 1.20 per million. The estimate is bounded at 28,181 tokens (31,000 / 1.10), so the largest reservation is 31,000 input tokens: 0.0093 + 0.004915 = **USD 0.014215** per call.
- **Three different quantities, now separated.**
  1. *220 calls* is a call ceiling (180 scheduled worst case = 30 ticks x (4 tool rounds + 2), plus 40 wake calls). At the worst-case reservation 220 calls would cost 220 x 0.014215 = **USD 3.127**, which is above USD 3.00. The two ceilings therefore cannot both be reached at worst case.
  2. *USD 2.67* is the plan-level worst case of the loop's own limits: 180 scheduled calls x 0.014215 = 2.559, plus the wake spend bound 0.107 (wake USD cap 0.05 is checked before a wake, and one wake can add at most wake_tool_rounds + 2 = 4 calls). The real window has 27 ticks, not 30, so the same arithmetic gives 2.303 + 0.107 = 2.41. It depends on loop assumptions and is not the safeguard.
  3. *USD 3.00* is enforced by the ledger, independent of those assumptions: before every call (scheduled, tool round, format repair, wake) `BudgetReservationLedger.reserve_call` takes a file lock and refuses unless `committed + reserved + worst-case(this call) <= cap` and `requests <= 220`. If every call reserved the maximum, **210 calls** fit under the ledger cap; the test `test_calls_at_the_reservation_bound_stop_before_the_cap_and_the_call_ceiling` shows exactly floor(3.00 / per-call) calls are made and then the ledger refuses with no call made.
- **Observed cost.** ATIE-001: 77 calls, USD 0.2079 (USD 0.0027 per call). The offline rehearsal's 74 fake calls at about 1/3 characters per token committed USD 0.204. A realistic run is about USD 0.2 to 0.6; neither ceiling is expected to bind.
- **Hard limit argument (assumptions stated).** Every model call goes through `BudgetedModel.complete` (checked: the only caller is `Examination.run_tick`; the knowledge loop transport is not used by ATIE). The ledger cap used by the runner is **USD 2.985785 = USD 3.00 minus one maximum call**. Billing can only pass the cap if a call is billed above its own reservation; the overshoot is then at most the excess, after which the run halts (`RESERVATION_UNDERESTIMATE_BREACH`, `BILLED_INPUT_ABOVE_AUTHORIZED_BOUND`, `OUTPUT_ABOVE_RESERVED_MAX`; test `test_a_billed_overrun_is_bounded_and_halts_the_run`). One margin call (USD 0.014215) absorbs an input billed up to about 2.5 times its reservation; the ATIE-001 call-1 ratio was 1.02. USD 3.00 is therefore not passable unless the provider bills a single call more than about 2.5 times the tokens that we sent, charges more than the configured prices, or ignores `max_tokens`. **Not verified:** the provider's current prices (the configured prices were last verified 2026-12-07; the owner should confirm them before authorizing) and the provider's behaviour under billing anomalies; no network was used.

## 3. Verification table
| requirement | evidence | status |
|---|---|---|
| model, commit, id, universe, window | section 1; `window_freeze.json` written by the runner; `atie/tests/test_execution_gates.py::LiveGuards` (refusal without owner reference, limits above authorization refused, rehearsal id cannot reach the provider) | TESTED |
| hard expenditure reservation over calls, repairs, tool rounds, wake-ups | section 2; `HardUsdCeiling` tests; all four call kinds use the same `complete` | TESTED offline against the real ledger; billing-anomaly behaviour UNVERIFIED |
| consistent observation and decision windows | the 20-tick defect is fixed: the readiness fixture runs the whole window; the live runner refuses `--max-ticks`; one `ReplayData` bounds observation and decisions; rehearsal: 708 of 708 symbol-bars observed, 27 of 27 ticks completed | TESTED |
| target evidence on in production | `PortfolioConfig.require_target_evidence` defaults True; the runner refuses a configuration with it off; `test_production_configuration_has_target_evidence_monitor_and_all_limits`; recorded in the freeze config | TESTED |
| offline end-to-end entry with target evidence | (a) synthetic: proposal, verification, PTDP permit, fill at next open, agent exit, journal and PTDP chain intact (`test_entry_with_verified_evidence_is_accepted_and_the_facts_are_journaled`); (b) real window, injected fake client, live entry point: AMZN entry citing the daily high of `1d:2026-11-09` as target evidence, accepted, filled, closed at the end; P&L is rehearsal arithmetic and carries no meaning | TESTED |
| risk and economic eligibility at execution, including gaps | PTDP already revalidates at the actual open: price beyond stop, deviation from plan in R, stop distance at the open, size at the open, drawdown halt. **Gap added to close a hole:** the 2.0R gross minimum was only checked at proposal; it is now re-evaluated at the actual open and the fill is refused with the reason (`fills_refused_min_gross_rr_at_open`, `test_gap_that_pushes_the_open_above_the_plan_refuses_the_fill_on_economic_grounds`). | TESTED |
| exchange calendar and cutoff | `test_calendar_data_path.py` (8 tests, mutation-checked); rehearsal on the real window: 5,918 candle ids in model-visible requests checked, 0 candles not closed at the cutoff (15m, 60m, daily), no decision at or after the close or after 12:45 on the 2026-11-27 early close. One example id in the system prompt that fell inside the window was changed to a date outside it. | TESTED |
| original methodological knowledge in model-visible requests | rehearsal: 12 units delivered, 7 of them Abu Abdullah's verbatim Arabic (`AA_ORIGINAL`), text identical to the library; named-rule slots and lexical floor (12 of 12 V1-entry rules). Reach only: relevance and understanding stay UNVERIFIED. | TESTED for reach, UNVERIFIED for relevance |
| independent reference answers isolated | no independent reference answers exist yet (DeepSeek has not authored the exams). Structural isolation: no `atie` code or knowledge tool references `eval_set`, `B003`, `corpus_inventory`, `TESTS_PREPARED`, gold ids or reference answers (static grep, empty); none of those markers appear in any model-visible request in the rehearsal; the knowledge library holds only teaching and project sources; the examination agent is never scored against reference answers. | TESTED structurally; nothing to isolate yet |

## 4. Event system on the preflight data
- Real window, rehearsal (fake client, production config): 473 unique events over 708 symbol-bars, 282 delivered, 235 investigated; 36 expired unseen, 113 expired while a wake was budget-blocked. **Finding for the owner:** the wake USD cap (0.05) was reached after 10 wakes (about two and a half sessions) in the rehearsal, after which 24 wake opportunities were blocked and events waited for the hourly review. Scheduled reviews were unaffected. Raising the wake cap (for example to USD 0.30) is within the USD 3.00 ceiling, but I did not change it: it is the owner's setting.
- Invalidation alerts (D-163): on the synthetic fixture 190 alerts for invalidations touching shown candidates; high-priority accounting 520 of 520, 512 delivered, 8 invalidated before any delivery with their reasons.

## 5. Verdict
**READY FOR OWNER AUTHORIZATION (offline preflight passed), with these conditions stated plainly:** (1) no paid call has been made; (2) the run is a development smoke test on exposed data and says nothing about out-of-sample competence or profitability; (3) provider prices must be confirmed by the owner on the day; (4) the wake USD cap decision above; (5) delivery of knowledge and events is verified as reach, not as use or understanding.

## 6. Execution command (do not run without the owner's explicit authorization; the runner refuses without the reference)
```bash
cd ~/TradingLab-Training/wt_tl_issue_003 && PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python -m atie.run_examination --mode live --auth-id ATIE-002A-LIVE-001 --owner-authorization-ref <id of the owner's authorizing message> --model-config atie/model_config_deepseek_flash.json --cap-usd 3.00 --max-calls 220 --symbols AAPL,MSFT,NVDA,AMZN,META,GOOGL --sessions 5 --out artifacts/atie_002a_live/ATIE-002A-LIVE-001 --accept-smoke-test --monitor
```
Before running: the working tree must be clean at the frozen commit (the runner refuses otherwise), `DEEPSEEK_API_KEY` must be in the environment or `~/.tradinglab_secrets.env` (never printed), and the output directory must be new. The runner records the consumed id in `~/TradingLab_Data/atie_consumed_auth_ids.txt` as soon as it binds the ledger.
