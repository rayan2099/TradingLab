# V1 Historical Experiment Protocol (`v1-bullish-fakey-paper`)

> **Governance Status:** **DRAFTED FOR OWNER PR REVIEW — NOT APPROVED.**  
> Adding or activating a PTDP protocol entry requires an explicit owner-reviewed pull request ([ptdp_protocols.json](../runtime/ptdp_protocols.json)).  
> Autonomous simulation currently routes through `runtime-walkforward-hypothesis` (`practice/ptdp_bridge.py#L30`) and **NEVER self-activates `v1-bullish-fakey-paper`** or live trading.

---

## 1. Exact Scope & Boundaries

- **Protocol ID:** `v1-bullish-fakey-paper`
- **Paper Only / Real Money Disabled:** `real_money = false`, `runtime/ptdp.LIVE_EXECUTION_ENABLED = False`, zero broker credentials, zero live execution adapters.
- **Market & Universe:** Historical US equities Alpaca SIP 15m / 60m / daily closed bars strictly prior to Period B (`2026-10-01`..`2026-12-02` permanently quarantined). No live market scanning.
- **Canonical Signal Engine:** `core/deterministic_engine.py` (`evaluate_v1_setup`, strictly causal closed-bar slicing, RTH `09:30-16:00 ET`, contiguous same-session LTF Bullish Fakey at `60m`/`daily` broken-high buyer zones, HTF negativity checks, and AI `DecisionProvider` disabled by default at `$0.00` budget).

---

## 2. Hard Risk Limits & Three-Layer Stop Governance

| Parameter | Limit / Convention | Enforcement Point | Classification |
|---|---|---|---|
| **Reference virtual capital** | SAR `1,000.00` (`$266.67` USD at `3.75` peg) | `scripts/v1_paper_trader.py` | Experimental baseline |
| **Direction & leverage** | Long only, `1x` spot (`no_short`, `no_margin`) | `runtime/paper.py`, `runtime/ptdp.py` | Portfolio safety |
| **Max stop distance (V1 cap)** | `<= 3.0%` from entry risk (`confirm_close` denominator) **strictly enforced** alongside `pattern_stop_pct` (`mother_high` denominator) telemetry | `core/deterministic_engine.py`, `runtime/paper.py` | Approved V1 limit (`3%`) |
| **Per-trade equity risk** | `1.0%` equity at stop (incl. `0.3%` fee buffer in sizing; simulated `0.15%` fee + `0.05%` slippage/leg = `0.40%` round-trip) | `runtime/paper.py#L22-23, L73-84` | Engineering risk cap |
| **Protective stop mechanism** | Intrabar `touch` + conservative `stop_first` (distinct from teacher close-below-stop invalidation `g#25823`) | `runtime/paper.py#L142-147` | Engineering protective stop |
| **Portfolio drawdown halt** | `>= 5.0%` drawdown from `peak_equity` latches `halted = True` after bar/trade close and exits open positions | `runtime/paper.py#L24, L156-172` | **Emergency halt trigger** (not a guaranteed max realized loss cap; overshoot possible on open positions) |
| **Signal order expiry** | `valid_minutes = 30`, plus PTDP `0.5 * risk_unit` fill deviation guard | `practice/ptdp_bridge.py`, `runtime/ptdp.py` | Execution fidelity |
| **Opposing-seller & target policy** | `2R` fixed target and `>= 2R` clearance to nearest unbroken seller zone above entry | `core/deterministic_engine.py#L464` | Engineering policy (not teacher rule) |

---

## 3. Permitted vs Forbidden Operations

### Permitted (Strictly Offline / Under Owner PR Approval)
- Offline causal historical bar replay and PTDP hash-chained journal/report verification (`verify_chain`).
- Blinded AI `DecisionProvider` replay (`OfflineReplayTransport`) at `$0.00` spend with non-overridable deterministic & PTDP gates.

### Forbidden (Requires Separate Explicit Owner Authorization)
- Real-money orders, broker connections, or setting `LIVE_EXECUTION_ENABLED = True`.
- Using Period B (`2026-10-01..2026-12-02`) for tuning under any protocol.
- Paid API inference without explicit USD ceiling, active `authorization_id`, and `BudgetReservationLedger`.
- Weakening the `<= 3.0%` entry-risk stop ceiling or switching `touch` stops to unhedged `close` stops without explicit risk sign-off.

---

## 4. Owner Approval Requirements Before Activation

1. Owner PR review and merge of the `v1-bullish-fakey-paper` entry in [runtime/ptdp_protocols.json](../runtime/ptdp_protocols.json).
2. Owner policy decision on any V2 transition regarding: (a) close-below-stop (`g#25823`) vs conservative touch stops, (b) inner-seller-zone exclusion across entire `[bz.lo, bz.hi]`, and (c) `confirm_close >= bz.lo` strictness vs tolerance (`TL-EXAM-030 ASST`).
