"""ATIE-001 performance, autonomy and intelligence reporting with non-AI baselines.

A short run is never evidence of sustainable profitability: every financial figure carries `meaningful` (>= 30 closed trades) and the run
class (development smoke test vs unseen). Baselines are computed with the same costs: cash, equal-weight buy-and-hold of the universe, and a
risk- and exposure-matched randomized entry baseline (same count of trades, same stop and target distances, same holding bars)."""
from __future__ import annotations

import random
import statistics
from typing import Any, Dict, List, Optional

MIN_TRADES = 30


def drawdown(curve: List[Dict[str, Any]]) -> float:
    peak, mdd = 0.0, 0.0
    for p in curve:
        peak = max(peak, p["equity"])
        if peak > 0:
            mdd = max(mdd, 1 - p["equity"] / peak)
    return mdd


def performance(account, curve: List[Dict[str, Any]], initial: float, inference_cost_usd: float = 0.0) -> Dict[str, Any]:
    tr = account.closed_trades
    pnl = [t["pnl"] for t in tr]
    wins, losses = [x for x in pnl if x > 0], [x for x in pnl if x < 0]
    final = curve[-1]["equity"] if curve else initial
    held = sum(1 for p in curve if p["positions"]) / len(curve) if curve else 0.0
    return {"trades": len(tr), "meaningful": len(tr) >= MIN_TRADES, "net_pnl_usd": round(sum(pnl), 4), "net_return_pct": round((final / initial - 1) * 100, 4),
            "final_equity": round(final, 4), "max_drawdown_pct": round(drawdown(curve) * 100, 4), "win_rate": round(len(wins) / len(pnl), 4) if pnl else None,
            "profit_factor": round(sum(wins) / -sum(losses), 4) if losses else (None if not wins else "inf"), "expectancy_usd": round(statistics.mean(pnl), 4) if pnl else None,
            "fees_usd": round(sum(t["fees"] for t in tr), 4), "time_in_market_fraction": round(held, 4), "inference_cost_usd": round(inference_cost_usd, 6),
            "net_after_inference_usd": round(sum(pnl) - inference_cost_usd, 4), "halted": account.halted,
            "risk_adjusted": "NOT_REPORTED: fewer than 30 trades" if len(tr) < MIN_TRADES else {"expectancy_per_risk": None},
            "gap_exits": sum(1 for t in tr if t["reason"].endswith("_gap")), "end_of_examination_exits": sum(1 for t in tr if t["reason"] == "end_of_examination")}


def buy_and_hold(data, initial: float, costs: Dict[str, float]) -> Dict[str, Any]:
    r = []
    for s in data.symbols:
        b = data.bars15[s]
        if len(b) >= 2:
            r.append((b[-1]["c"] * (1 - costs["slippage_pct"]) * (1 - costs["commission_pct"])) / (b[0]["o"] * (1 + costs["slippage_pct"]) * (1 + costs["commission_pct"])) - 1)
    return {"name": "equal_weight_buy_and_hold", "return_pct": round(statistics.mean(r) * 100, 4) if r else None, "symbols": len(r), "note": "fully invested, no risk limit: a different risk profile"}


def _sim_trade(bars, i0: int, stop_pct: float, target_pct: float, hold: int, costs: Dict[str, float]) -> Optional[float]:
    """Return net return per unit notional of one random trade entered at bars[i0] open, same exit semantics as RealisticAccount."""
    if i0 >= len(bars):
        return None
    slip, com = costs["slippage_pct"], costs["commission_pct"]
    entry = bars[i0]["o"]
    stop, target = entry * (1 - stop_pct), entry * (1 + target_pct)
    fill = entry * (1 + slip)
    for k in range(i0, min(len(bars), i0 + max(1, hold))):
        b = bars[k]
        if k > i0 and b["o"] <= stop: px = b["o"]
        elif b["l"] <= stop: px = stop
        elif k > i0 and b["o"] >= target: px = b["o"]
        elif b["h"] >= target: px = target
        else: continue
        return (px * (1 - slip) * (1 - com)) / (fill * (1 + com)) - 1
    px = bars[min(len(bars), i0 + max(1, hold)) - 1]["c"]
    return (px * (1 - slip) * (1 - com)) / (fill * (1 + com)) - 1


def random_matched(data, trades: List[Dict[str, Any]], initial: float, risk: float, costs: Dict[str, float], reps: int = 200, seed: int = 7) -> Dict[str, Any]:
    """`trades`: dicts with stop_pct, target_pct, hold_bars (from the agent's own closed trades). Same count, same distances, random symbol and start."""
    if not trades:
        return {"name": "random_matched", "note": "no agent trades to match", "samples": 0}
    rng, totals = random.Random(seed), []
    for _ in range(reps):
        total = 0.0
        for tr in trades:
            s = rng.choice(data.symbols)
            bars = data.bars15[s]
            if len(bars) < 3:
                continue
            i0 = rng.randrange(0, len(bars) - 1)
            r = _sim_trade(bars, i0, tr["stop_pct"], tr["target_pct"], tr["hold_bars"], costs)
            if r is not None:
                notional = initial * risk / (tr["stop_pct"] + costs["slippage_pct"] * 2 + costs["commission_pct"] * 2)   # 1% risk sizing on initial capital
                total += notional * r
        totals.append(total)
    totals.sort()
    return {"name": "random_matched_entries", "samples": reps, "trades_matched": len(trades), "mean_pnl_usd": round(statistics.mean(totals), 4),
            "p05": round(totals[int(0.05 * (reps - 1))], 4), "p50": round(totals[reps // 2], 4), "p95": round(totals[int(0.95 * (reps - 1))], 4), "seed": seed}


def agent_trade_shapes(account, data=None) -> List[Dict[str, Any]]:
    from datetime import datetime
    out = []
    for t in account.closed_trades:
        if not (t.get("stop") and t.get("entry_fill") and t.get("target")):
            continue
        try:
            hold = max(1, round((t["closed_at"] - datetime.fromisoformat(t["opened_at"]).timestamp() * 1000) / (15 * 60 * 1000))) if t.get("closed_at") else 1
        except Exception:
            hold = 1
        out.append({"stop_pct": max(1e-4, (t["entry_fill"] - t["stop"]) / t["entry_fill"]), "target_pct": max(1e-4, (t["target"] - t["entry_fill"]) / t["entry_fill"]), "hold_bars": hold})
    return out


def autonomy_intelligence(stats: Dict[str, int], ticks, citations: List[Dict[str, Any]], human_interventions: int) -> Dict[str, Any]:
    n = len(ticks) or 1
    return {"autonomy": {"human_interventions": human_interventions, "ticks": len(ticks), "ticks_with_investigation": sum(1 for t in ticks if t.tool_rounds), "tool_requests": stats.get("tool_requests", 0),
                         "independent_focus_symbols": stats.get("focus_symbols", 0), "format_recoveries": sum(1 for t in ticks if t.kind == "decision" and t.calls > 1 and t.tool_rounds == 0),
                         "malformed_replies": stats.get("malformed_replies", 0), "ticks_abstained_malformed": sum(1 for t in ticks if t.kind.startswith("abstain")), "model_halted": any(t.kind == "model_halted" for t in ticks),
                         "failures_handled_without_stopping": stats.get("malformed_replies", 0) + stats.get("context_full", 0) + stats.get("entries_refused", 0) + stats.get("fills_refused", 0)},
            "investigation_basis": {"note": "measurement labels from atie/investigation.py; a label is not a verdict and never a gate",
                                    "counts": {k[len("basis_"):]: v for k, v in sorted(stats.items()) if k.startswith("basis_")},
                                    "coverage_follow_ups": stats.get("coverage_nudges", 0), "investigation_nudges_missing_evidence": stats.get("investigation_nudges", 0),
                                    "entry_repair_rounds": stats.get("entry_repair_rounds", 0), "entry_repairs_resent": stats.get("entry_repairs_resent", 0)},
            "intelligence": {"entries_proposed": stats.get("entries_proposed", 0), "entries_accepted": stats.get("entries_accepted", 0), "entries_refused": stats.get("entries_refused", 0),
                             "citations_rendered": len(citations), "citation_problems": stats.get("citation_problems", 0), "mechanical_citation_validity": "host-rendered from delivered units",
                             "semantic_support": "UNREVIEWED: exported for independent review (citations.json), never auto-scored",
                             "uncertainty_declared_ticks": stats.get("uncertainty_declared", 0), "decision_consistency": "to be assessed by repeat runs; not measured in one run"}}
