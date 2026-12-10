# ATIE-001 offline readiness verification (2026-12-10)

Status: TESTED offline. NOT a competence or profitability result. The stub agents are scripts, not models, and no model was called ($0.00).

Command: `PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python -m unittest atie.tests.test_atie` (22 tests OK). Other suites unchanged and green: `core` 385, `runtime` paper/ptdp/holdout 59, `practice` 40.

| Check | Test |
|---|---|
| Investigate then revise (tool round, then decision) | `test_enter_manage_exit...`, `test_tool_result_too_large...` |
| Duplicate-key reply fails closed, one repair, loop continues | `test_malformed_reply_fails_closed...` |
| Enter, manage, exit with PTDP permit, fill at next open | `test_enter_manage_exit...` |
| No order without a permit, host does not fill missing narrative | `test_no_order_without_permit...` |
| Undelivered evidence or citation ids refused, nothing substituted | `test_uncited_or_unseen_evidence...`, `test_host_renders_exact_passage...` |
| Gap through stop: fill at the open, loss above plan | `test_gap_through_stop...` |
| 5% drawdown halt latches, no calls afterwards | `test_drawdown_halt_latches...` |
| Ledger refusal and token-estimate breach halt the model safely; single-use authorization | `test_ledger_refusal...`, `test_underestimate_breach...` |
| Falsified future bars change nothing before the cutoff | `test_no_bar_after_cutoff...` |
| Accounting reconciles with closed trades | `test_enter_manage_exit...` |
| Hash chain detects tampering | `test_journal_chain_detects_tampering` |
| Config loosening refused | `test_config_tighten_only` |
| Live mode refuses without every guard and opens no socket | `test_live_mode_refuses...` |
| Novelty audit never opens protected windows | `test_novelty_audit...` |
| Context-full is explicit and results withheld | `test_context_full...` |

Real-data wiring run (stub agent, development smoke test): `artifacts/atie_001/readiness_real/` (48 ticks, 6 symbols, 3 entries, 3 fills, 0 human interventions, journal and PTDP chains verified, net USD -6.66 on 3 trades). It proves the data, loop, gate, fills and reporting run end to end on real bars. The P&L means nothing.

Known limits: the loop was never driven by a real model, so format drift, Arabic narrative quality and tool use patterns are UNVERIFIED. `ChatCompletionsClient` is tested only through an injected transport. Walk-forward in `runtime/` is absent.
