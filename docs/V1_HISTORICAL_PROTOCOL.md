# V1 Historical Experiment Protocol (`v1-bullish-fakey-paper`)

> **Governance Status:** **FINAL DRAFT FOR OWNER APPROVAL — NOT APPROVED / NOT ACTIVATED.**  
> Adding or activating this PTDP protocol entry requires explicit owner PR review & merge ([ptdp_protocols.json](../runtime/ptdp_protocols.json)). This agent does **not** self-approve or activate autonomous trading authorization.  
> Autonomous simulation currently runs only under `runtime-walkforward-hypothesis` (`practice/ptdp_bridge.py#L30`).

---

## 1. Complete Protocol Scope

- **Replay Mode:** Historical closed-bar causal replay only (`Alpaca SIP` pre-Period-B US equities; `Period B` `2026-10-01..2026-12-02` permanently quarantined).
- **Strategy Scope:** Long-only completed `5m`/`15m` Bullish Fakey (`pattern.fakey`) inside valid `60m`/`daily` broken-high buyer zones (`zone.broken_high`).
- **Real-Money Status:** **Strictly disabled** (`real_money = false`, `runtime/ptdp.LIVE_EXECUTION_ENABLED = False`, zero broker connections/keys).
- **Inference Authorization:** Default `$0.00` offline (`allow_network=False`, `max_budget_usd=0.0`). Any paid DeepSeek exam requires separate explicit owner authorization (`<= $0.20` proposed / `$0.1596` operational envelope, active single-use `authorization_id`, `BudgetReservationLedger`).

---

## 2. Approved V1 Engineering Restrictions & Risk Limits (Provenance Separated)

| Parameter / Restriction | Rule / Threshold | Provenance / Classification | Enforcement |
|---|---|---|---|
| **Reference virtual capital** | SAR `1,000.00` (`$266.67` USD at `3.75` peg) | Experimental reference | `scripts/v1_paper_trader.py` |
| **Position sizing & leverage** | `1x` long spot (`no_short`, `no_margin`); `1.0%` equity risked per trade incl. `0.3%` fee buffer (`0.40%` simulated RT friction) | Repository risk control (`RISK_POLICY.md`) | `runtime/paper.py#L22-23, L73-84` |
| **Drawdown halt circuit-breaker** | `>= 5.0%` drawdown from peak equity exits open positions and latches `halted = True` pending human reset | Portfolio emergency trigger (not a guaranteed intratrade max loss cap) | `runtime/paper.py#L24, L156-172` |
| **Mandatory PTDP permits** | Frozen Arabic PTDP report & single-use signed permit required per fill; stale fills `> 0.5R` / `> 30m` refused | PTDP v1.0 (`ptdp.py`) | `practice/ptdp_bridge.py` |
| **Methodological 3% pattern stop** | `(mother_high - observed_low) / mother_high <= 3.0%` | **Teacher rule** (`msg 43/44`, `CVR#L157, L198`) | `core/deterministic_engine.py` |
| **Independent execution risk stop** | `(confirm_close - observed_low) / confirm_close <= 3.0%` (checked separately from `mother_high`) | **Approved V1 execution risk limit** | `core/deterministic_engine.py`, `runtime/paper.py` |
| **Protective vs methodological stop** | Intrabar `touch` + `stop_first` (`paper.py`) retained for V1; distinguished from teacher close-below-stop (`g#2137, 25823`) | **Engineering protective stop** | `runtime/paper.py#L142-147` |
| **Conflicting inner seller zone** | Reject `ENTER` when an unbroken HTF seller zone intersects `[buyer_zone.lo, buyer_zone.hi]` | **Approved V1 engineering restriction** (inspired by `g#3686`) | `core/deterministic_engine.py` |
| **Confirmation close vs zone low** | Reject `ENTER` when `confirm_close < buyer_zone.lo`; preserve wick sweeps where `observed_low < buyer_zone.lo` and close returns inside | **Approved V1 engineering restriction** + teacher close rule (`CVR#L23`) | `core/deterministic_engine.py` |
| **Zone age & HTF width** | No age-based expiration (`CVR#L411`); no invented numeric max HTF width; `ABSTAIN` when extreme zone width (`> 8%`) creates unresolved ambiguity | Source-aligned + **V1 uncertainty policy** | `core/deterministic_engine.py` |
| **Strict confirmation close & 2R policy** | Strictly `confirm_close > mother_high` (`CVR#L174, L200`); `2R` target and `>= 2R` seller clearance | Teacher close rule + **engineering policy** | `core/deterministic_engine.py` |

---

## 3. Owner Approval Requirements

1. Review and merge `v1-bullish-fakey-paper` in [runtime/ptdp_protocols.json](../runtime/ptdp_protocols.json).
2. No autonomous historical or live trading authorizes itself prior to explicit owner merge.
