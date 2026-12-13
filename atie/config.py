"""ATIE-001 configuration. Risk limits come from docs/RISK_POLICY.md and runtime/ptdp.py DEFAULT_LIMITS and may be TIGHTENED here,
never loosened: `validate_config` refuses a looser value. Everything else is an engineering assumption (E) and is listed as such."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Dict, Optional

# Stop distance: the repository safety ceiling is 5% (docs/RISK_POLICY.md, PTDP DEFAULT_LIMITS) but the existing methodological ruling is 3%
# (research/RULE_CONFLICTS.md #2, core/rule_roles.py method.stop, V1 protocol). ATIE enforces the STRICTER 3%; 5% stays only as the outer PTDP gate.
APPROVED = {"risk_per_trade": 0.01, "hard_drawdown": 0.05, "max_stop_pct": 0.03, "repository_stop_ceiling_pct": 0.05, "max_open_positions": 3, "leverage": 1.0}   # RISK_POLICY.md; V1 protocol (3 positions)
USD_PER_SAR = 1 / 3.75
OWNER_MIN_GROSS_RR = 2.0          # OWNER_ECONOMIC_POLICY; kept separate from the seller-clearance restriction (zone.seller, agent-judged)


@dataclass
class PortfolioConfig:
    initial_capital_usd: float = round(1000 * USD_PER_SAR, 2)      # SAR 1,000, approved experimental capital
    risk_per_trade: float = 0.01                                   # approved ceiling 1%
    hard_drawdown: float = 0.05                                    # approved 5% halt, latched
    max_stop_pct: float = 0.03                                     # existing 3% methodological ruling (stricter than the 5% repository ceiling)
    max_open_positions: int = 3                                    # V1 protocol value
    max_total_open_risk_pct: float = 0.03                          # (E) implied by 3 x 1%; tighten-only
    max_gross_exposure_pct: float = 1.0                            # no leverage: cash limited (approved 1x)
    daily_loss_limit_pct: float = 0.03                             # (E) emergency stop for the session day; tighten-only
    long_only: bool = True
    min_gross_rr: float = 2.0                                      # OWNER_ECONOMIC_POLICY (owner 2026-12-12): mechanical minimum gross R = (target-entry)/(entry-stop); NOT a teacher-derived rule; tighten-only
    require_target_evidence: bool = True                           # owner economic policy: the target must not exceed ONE cited, host-verified market level (atie/target_evidence.py); live runs refuse False
    costs: Dict[str, float] = field(default_factory=lambda: {"commission_pct": 0.0005, "commission_min": 0.02, "commission_max": None, "slippage_pct": 0.001})  # (E) per side; forward-protocol style
    fill_rule: str = "next_bar_open"                               # decision on closed bars, fill at the next 15m bar open; gaps fill at the open


@dataclass
class ContextConfig:
    tick_minutes: int = 60                       # (E) decision cadence
    max_tool_rounds: int = 4                     # tool rounds per tick before a forced decision
    max_requests_per_round: int = 4
    max_input_tokens_per_call: int = 31000       # PROPOSED for ATIE; 31,000 was approved for the earlier perception path only
    max_result_tokens: int = 6000                # a larger tool answer is REFUSED with its size, never cut
    max_output_tokens: int = 4096
    brief_universe_rows: int = 200
    memory_decisions: int = 5
    provider_token_safety: float = 1.10
    order_valid_minutes: int = 30                # a pending order not filled on the first bar after the decision (+ this window) expires
    compact_brief: bool = True                   # atie/brief_memory.py: memory without repetition and factored events (False = the previous whole-memory brief, for comparison)
    investigation_reserve_tokens: int = 17000    # the opening (system + brief) should leave at least this much of the input limit free; optional earlier memory is left out, named, to keep it
    closing_reserve_tokens: int = 4500           # while a follow-up is still possible, tool results may not use the last of the input limit: it is kept for the follow-up, one more tool round and the decision
    coverage_follow_up: bool = True              # one neutral message per tick when a terminal decision names a symbol the agent requested no market evidence for (atie/investigation.py); never forces a tool or a conclusion
    multimodal_charts: bool = False              # GTC-001: opt-in cutoff-safe PNG chart attachments (op="chart"); text-only models still get the view table
    experience_retrieval: bool = False           # GTC-001: opt-in retrieval of reviewed experiences (op="experience") via ExperienceStore.retrieve_reviewed(max_cutoff_ms)
    entry_repair_rounds: int = 1                 # 0 = off; at most this many (1) exact-feedback rounds per tick for an entry's completeness or evidence problems; price and risk gates are never repaired


@dataclass
class BudgetConfig:
    cap_usd: float = 0.0                          # default offline: no paid inference
    max_calls: int = 0
    pricing_usd_per_1m: Dict[str, float] = field(default_factory=lambda: {"input_cache_miss": 0.30, "output": 1.20})


@dataclass
class MonitorConfig:
    """Event-driven observation (atie/monitor.py). OFF by default. Limits are engineering settings; none is a methodological threshold."""
    enabled: bool = False
    wake_enabled: bool = False                    # events may wake the agent between scheduled ticks (needs enabled)
    queue_max: int = 200
    freshness_minutes: int = 240                  # an undelivered event older than this expires and is counted as missed
    min_wake_gap_minutes: int = 30                # minimum time since the previous decision call of any kind (tick or wake)
    max_wakes_per_day: int = 3
    max_events_per_batch: int = 8                 # one bounded investigation request per wake or tick, never one call per event
    max_events_per_symbol_in_batch: int = 3
    wake_tool_rounds: int = 2                     # tool rounds in a wake (a scheduled tick keeps context.max_tool_rounds)
    max_wake_calls_total: int = 40                # inference calls spent on wakes in one examination
    max_wake_usd: float = 0.30                    # expenditure spent on wakes in one examination (owner 2026-12-12T12:33Z: USD 0.30, inside the aggregate USD 3.00 ledger ceiling; was 0.05). Checked before each wake; the ledger cap and the 220-call ceiling still apply to every call
    reserve_calls_per_scheduled_tick: int = 3     # calls kept back for every scheduled tick still to come
    log_only_kinds: tuple = ("closed_inside_area", "closed_above_area_high", "closed_below_area_low", "range_touched_area_after_close_above")   # generic area crossings and touches: kept in a retrievable log (events tool, scope "log"), never queued for proactive delivery unless the symbol has an open or pending position; "closed_below_area_low_after_close_above" (an invalidation) stays queued; change by config, never silently
    wake_kinds: tuple = ("mother_sequence_completed_swept_low", "closed_below_area_low_after_close_above", "d116_state_change", "held_close_below_stated_reference", "tracked_candidate_invalidated")


@dataclass
class ATIEConfig:
    portfolio: PortfolioConfig = field(default_factory=PortfolioConfig)
    context: ContextConfig = field(default_factory=ContextConfig)
    budget: BudgetConfig = field(default_factory=BudgetConfig)
    monitor: MonitorConfig = field(default_factory=MonitorConfig)
    protocol_id: str = "atie-001"
    run_class: str = "DEVELOPMENT_SMOKE_TEST"

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=1, ensure_ascii=False)


def validate_config(c: ATIEConfig) -> None:
    p = c.portfolio
    errs = []
    if p.risk_per_trade > APPROVED["risk_per_trade"]: errs.append("risk_per_trade above the approved 1%")
    if p.hard_drawdown > APPROVED["hard_drawdown"]: errs.append("hard_drawdown above the approved 5%")
    if p.max_stop_pct > APPROVED["max_stop_pct"]: errs.append("max_stop_pct above the existing 3% methodological ruling")
    if p.max_open_positions > APPROVED["max_open_positions"]: errs.append("max_open_positions above 3")
    if p.max_gross_exposure_pct > APPROVED["leverage"]: errs.append("gross exposure above 1x (no leverage)")
    if not p.long_only: errs.append("shorting is not approved")
    if p.min_gross_rr < OWNER_MIN_GROSS_RR: errs.append(f"min_gross_rr below the owner economic policy {OWNER_MIN_GROSS_RR}R")
    if p.max_total_open_risk_pct > APPROVED["max_open_positions"] * APPROVED["risk_per_trade"] + 1e-12: errs.append("total open risk above the approved 3 x 1%")
    if p.fill_rule != "next_bar_open": errs.append("only next_bar_open fills are realistic here")
    m = c.monitor
    if m.wake_enabled and not m.enabled: errs.append("wake_enabled needs monitor.enabled")
    if min(m.queue_max, m.freshness_minutes, m.min_wake_gap_minutes, m.max_wakes_per_day, m.max_events_per_batch, m.wake_tool_rounds, m.max_wake_calls_total) < 0 or m.max_wake_usd < 0:
        errs.append("monitor limits must be non-negative")
    if m.max_events_per_batch > 25: errs.append("max_events_per_batch above 25 (one bounded request)")
    if c.context.provider_token_safety < 1.0: errs.append("provider_token_safety must be >= 1")
    if errs:
        raise ValueError("ATIE config refused (limits may only be tightened): " + "; ".join(errs))
