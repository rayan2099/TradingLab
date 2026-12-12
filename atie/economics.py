"""Gross and net reward-to-risk for a proposed long, using the PTDP gate's own arithmetic (runtime/ptdp.py compute_risk, size_for_risk), so the
numbers reported here are the ones the gate recomputes. Reporting only: this module never accepts or refuses an entry.
gross R = (target - entry) / (entry - stop): prices only, costs ignored.
net R   = net reward at the first target (commission both sides, slippage both sides) / loss at the stop (same costs): the costs-aware figure."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Optional

_RT = str(Path(__file__).resolve().parents[1] / "runtime")
if _RT not in sys.path:
    sys.path.insert(0, _RT)
import ptdp  # noqa: E402


def reward_to_risk(entry: float, stop: float, target: float, equity: float, costs: Dict[str, Any], max_risk_pct: float, seller_lo: Optional[float] = None) -> Dict[str, Any]:
    if not (stop < entry < target):
        return {"gross_r": None, "net_r": None, "note": "needs stop < entry < target"}
    qty = ptdp.size_for_risk(entry, stop, equity, costs, max_risk_pct)
    sc = ptdp.compute_risk("long", [{"price": entry, "qty": qty}], stop, target, equity, costs)
    out: Dict[str, Any] = {"gross_r": round((target - entry) / (entry - stop), 4), "qty": round(qty, 6)}
    if sc:
        out.update({"net_r": sc[0]["rr_net"], "loss_at_stop_usd": sc[0]["loss_at_stop"], "net_reward_at_target_usd": sc[0]["reward_first_target_net"],
                    "round_trip_cost_at_stop_usd": sc[0]["fees_round_trip_at_stop"]})
    else:
        out.update({"net_r": None, "note": "quantity below the cost-aware sizing minimum"})
    if isinstance(seller_lo, (int, float)) and seller_lo > entry:
        out["seller_clearance_r"] = round((seller_lo - entry) / (entry - stop), 4)   # arithmetic on the agent's stated seller zone; the 2R clearance judgment stays the agent's (zone.seller)
    return out
