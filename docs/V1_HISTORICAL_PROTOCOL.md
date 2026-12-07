# V1 Historical Experiment Protocol (`v1-bullish-fakey-paper`)

> **Governance status:** Prepared 2026-12-07 for **owner pull-request review**.  
> Not yet owner-approved; `practice/ptdp_bridge.py` continues executing under `runtime-walkforward-hypothesis` until an owner PR merges/activates this dedicated protocol entry in `runtime/ptdp_protocols.json`.

## 1. Scope & Non-Contamination

- **Protocol ID:** `v1-bullish-fakey-paper`
- **Canonical Engine:** `core/deterministic_engine.py` (`evaluate_v1_setup`, causal closed-bar replay, RTH 09:30-16:00 ET, contiguous same-session LTF bars)
- **Simulation Harness:** `scripts/v1_paper_trader.py` + `practice/ptdp_bridge.py` + `practice/paper.py` + `runtime/ptdp.py` (`real_money=False`, `LIVE_EXECUTION_ENABLED=False`)
- **Holdout Isolation:** Period B (`2026-10-01`..`2026-12-02` US equities) is permanently excluded and quarantined.

## 2. Capital, Friction & Execution Semantics

- **Reference Capital:** SAR 1,000.00 (USD 266.67 at USD/SAR 3.75 fixed peg)
- **Direction:** Long only
- **Entry Execution:** Next-bar open fill with causal 30-minute signal order expiry (`valid_minutes=30`), `0.15%` commission + `0.05%` slippage per leg (`0.40%` round-trip)
- **Risk Sizing:** 1% account equity risk per trade (`$2.67` on peak/initial `$266.67`), capped against fees/slippage
- **Drawdown Halt Governance (Trigger vs Loss Cap Clarification):**
  - The 5% max drawdown rule is a **new-entry halt trigger** (`account.halted` triggers once cumulative drawdown from high-water mark reaches or exceeds `5.0%` after a closed trade).
  - It is **not** a guaranteed maximum realized loss cap: if an active trade enters while drawdown is below `5.0%` (for example `4.30%` prior to Trade #8 `AMD` in `runtime/runs/v1_integration_sar1000`) and hits its stop or gaps adversely, settled drawdown may overshoot `5.0%` (e.g., `5.2253%`), at which point all subsequent new entries are blocked.

## 3. Classification of Rules vs Engineering Policies

| Component | Exact Rule / Parameter | Classification |
|---|---|---|
| Buyer zone identity | HTF (60m/daily) k=1 broken high closed & departed, unbroken on close | **Teacher-confirmed (`zone.broken_high`)** |
| Entry pattern | Completed 5m/15m Bullish Fakey (`mother` -> `inside(s)` -> `wick break below mother low` -> `close > mother high`) | **Teacher-confirmed (`pattern.fakey`)** |
| Stop level | Below Fakey observed low (`method.stop`) | **Teacher-confirmed (`method.stop`)** |
| Stop distance cap | `<= 3.0%` (`confirm_close` denominator conservative vs teacher `mother_high` denominator) | **Owner-approved V1 rule** |
| Stop exit execution | Intrabar `touch` (conservative) vs teacher `CLOSE` below stop (`g#2137,25823`) | **Engineering policy choice** |
| Target & opposing clearance | Fixed `2R` target and `>= 2R` clearance to nearest unbroken seller zone | **Engineering policy choice (not teacher rule)** |
| AI DecisionProvider default | `allow_network=False`, `max_budget_usd=0.0`, offline deterministic control fallback | **PTDP & spending safeguard** |
