# PTDP v1.0 gate (runtime enforcement of the pre-trade decision protocol)

[docs/PRE_TRADE_DECISION_PROTOCOL.md](../docs/PRE_TRADE_DECISION_PROTOCOL.md) is the standard. This directory makes it a gate: **no position can be opened in TradingLab without a permit issued for a frozen, valid, approved pre-trade report.** Real-money execution stays disabled (`ptdp.LIVE_EXECUTION_ENABLED = False`, no setter).

| File | Role |
|---|---|
| `ptdp_schema.json` | JSON Schema of the report (the ten sections of the protocol, keys in English, narrative `*_ar` fields in Arabic). |
| `ptdp.py` | Validator, risk arithmetic, Arabic rendering, hash-chained store, `Gate` and `Permit`. |
| `ptdp_builder.py` | Builds a report from deterministic evidence (simulations, replays). |
| `ptdp_protocols.json` | Experimental protocols under which autonomous historical runs may simulate execution. Adding one is an owner decision through a reviewed PR. |
| `fixtures/ptdp_synthetic_long.json` | Complete example report on synthetic data (the protocol's 88.85 / 88.65 / 88.20 / 89.50 numbers). |
| `test_ptdp.py` | 43 tests. `practice/test_ptdp_sim.py` runs the gate inside the simulator on synthetic bars. |

## Flow

```
report (agent or builder) ──► Gate.submit(report, account, now)
                                 │  validate → attach `computed` → freeze (sha256, journal, .json + .ar.md)
                                 ├─ invalid / rejected / incomplete / insufficient data → stored, no permit
                                 ├─ complete + historical_experiment + registered protocol → Permit
                                 └─ complete + paper_user → waits for Gate.approve(sha, by=<human>, at)
Permit.redeem(symbol, price, stop, target, at, account)   ← called by paper.Account.open_long
   revalidates: same plan, not expired, price within 0.5 × planned risk/unit, drawdown < 5 %,
   loss at the stop (costs included) ≤ 1 % of equity at THIS price → executable quantity; single use
Gate.record_outcome(sha, {...})                            ← exits, P&L, R, linked to the report
```

## What the gate rejects (error prefix = protocol section)

- **Structure** (`schema:`): missing field or wrong type. A *complete* opportunity needs all of §1–§8 and §10 non-empty; `insufficient_data` needs only the header, references, evidence and reasons.
- **Time** (`safeguard:`): naive timestamps; data cutoff after the analysis time; any chart, candle, trigger or golden-rule time after the data cutoff; analysis time ahead of the replay clock.
- **Arabic**: any `*_ar` field that is not Arabic.
- **Terminology** (§3, §9): a pattern name, entry-trigger description or cited term that does not contain Abu Abdullah's term for its rule (registry term or a spoken form in `terms_v53.SPOKEN`); a rule id not in the registry; a pattern or trigger rule not cited in `methodology_refs`.
- **Sources** (§9): `منصوص عليها` without a source; a teacher attribution with neither a registry rule nor a source. The entry trigger must be classed `منصوص عليها` or `مستنبطة` (never an engineering addition or hypothesis).
- **Golden rule** (§2): neither تحقق الإيجابية nor انتفاء السلبية established, or one still forming.
- **Zone** (§1): a long relying on a zone marked مخترقة or ملغاة.
- **Opposing evidence** (§4): none listed; a blocking item on a complete opportunity; a non-blocking item without the reason.
- **Plan** (§5): several orders without an allocation rationale (50/50 is not a rule); cost of all orders above cash (no leverage).
- **Risk** (§6): any fill scenario (first order only … all orders) losing more than 1 % of equity at the stop with commission and slippage, or a stop wider than 5 %; a close-based stop that does not say execution at the stop is not guaranteed; drawdown at or past the 5 % halt; a stated number (`risk.claimed`) the prices do not support (the protocol's "2.5:1" case).
- **Targets** (§7): a first target that earns nothing after costs.
- **Decision** (§10): no `valid_until`, no `invalidate_if_ar`, or an approval question other than «هل تعتمد تنفيذ الصفقة وفق الخطة الموضحة أعلاه؟».
- **Mode**: `live` always; `historical_experiment` under a protocol not in `ptdp_protocols.json`.

Limits come from [docs/RISK_POLICY.md](../docs/RISK_POLICY.md). The one number the protocol does not give, how far the price may move before an approval expires (0.5 × planned risk per unit), is a TradingLab engineering assumption and is labelled so.

## Where it is enforced

| Path | How |
|---|---|
| `runtime/paper.py` `Account.open_long` | Raises `PTDPError` without a permit; quantity = min(own sizing, permit's revalidated quantity). |
| `runtime/walkforward.py` | Builds a report per candidate (protocol `runtime-walkforward-hypothesis`), freezes it, trades only with a permit. Summary has a `ptdp` block. |
| `practice/simulate.py` (+ `practice/ptdp_bridge.py`) | Report built and frozen on the signal bar's close, before the next bar; next-open fill redeems the permit. The target is the frozen plan's target. `main()` writes every report to `<out>/ptdp_<version>_<cost>/`. No switch turns it off. |
| `terminal/server.py` `paper_intent` | Needs `ptdp_report`; the report's data cutoff may not be after the replay cutoff. Logged as `paper_intent` or `paper_intent_rejected`; nothing executes. |
| `scripts/{ai_trader,autonomous_paper_trader,compare_traders,methodology_test,viability_test}.py` | Retired: they opened trades without reports and now exit with a message until they are rebuilt on `ptdp_builder`. |

## Writing a report as a reasoning agent

Fill the schema; write every `*_ar` field the way Abu Abdullah talks over a chart (the project style guide is private; the public terms are in `terms_v53.py`). Cite each rule with its registry id. Put the numbers you claim in `risk.claimed` (`rr_gross_first`, `rr_gross_all`, `rr_net_all`, `loss_at_stop_all`, `loss_pct_of_equity_all`, `avg_entry_all`): the gate recomputes them. Submit with the replay clock as `now`. A complete opportunity ends with the approval question; for user-facing paper trades a person answers it through `Gate.approve`.

```bash
cd runtime && python3 -m unittest test_ptdp test_paper test_walkforward
cd .. && python3 -m unittest practice.test_ptdp_sim practice.test_practice
cd terminal && python3 -m unittest test_server
```

## Effect on earlier results

Earlier practice rounds were run before the gate and are reproducible at their own commits. Under the gate the simulator differs in three ways: position size includes costs (≤ 1 % loss at the stop with fees), the target is the frozen signal-time target (not recomputed from the fill), and a fill more than 0.5 × risk/unit away from the signal close is refused as an expired approval. Runs with `halt=0` still stop opening trades at a 5 % drawdown, because the gate applies the owner's halt rule to every simulation.
