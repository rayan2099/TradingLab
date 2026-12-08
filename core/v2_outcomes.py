"""Arithmetic on hypothetical outcomes of research signals. Standard library only, on purpose.

It creates no position, order, account or permit, and imports nothing from the engine, the runtime, the terminal or
PTDP. Input is a list of later 5m candles; output is numbers.
"""
from __future__ import annotations

from typing import Any, Dict, List, Sequence

HOLD_SESSIONS = 3          # exit at the close of the 3rd session after the entry session
TARGET_R = 2.0
MAX_FILL_RISK = 0.03
SCENARIOS = {              # per side
    "low_cost": {"fee": 0.0, "slip": 0.0002},      # round 3: zero commission, 2 bp slippage
    "base": {"fee": 0.0015, "slip": 0.0005},       # paper-account defaults (primary, conservative)
    "stress": {"fee": 0.0015, "slip": 0.0025},
}


def outcome(path: Sequence[Dict[str, Any]], stop: float, fee: float, slip: float, target_first: bool = False,
            session_end_minute_ok=lambda bar: bar.get("closes_session", False)) -> Dict[str, Any]:
    """path: 5m candles from the first one that opens at or after the signal close.

    Fill at that open. Intrabar protective stop and 2R target; a gap through either level fills at the open. A candle
    that touches both is "ambiguous": the stop is taken unless target_first. Missing data means "incomplete".
    """
    if not path:
        return {"status": "incomplete"}
    fill = path[0]["o"] * (1 + slip)
    risk = fill - stop
    if risk <= 0 or risk / fill > MAX_FILL_RISK:
        return {"status": "skipped_fill_risk"}
    target = fill + TARGET_R * risk
    days: List[str] = []
    high, low, previous = fill, fill, None
    exit_price = reason = exit_bar = None
    ambiguous = False
    for bar in path:
        if bar["et_date"] not in days:
            if len(days) == 1 + HOLD_SESSIONS:
                exit_price, reason, exit_bar = previous["c"], "time", previous
                break
            days.append(bar["et_date"])
        if bar["o"] <= stop:
            exit_price, reason = bar["o"], "gap_stop" if previous else "stop"
        elif bar["o"] >= target:
            exit_price, reason = bar["o"], "gap_target"
        elif bar["l"] <= stop and bar["h"] >= target:
            ambiguous = True
            exit_price, reason = (target, "target") if target_first else (stop, "stop")
        elif bar["l"] <= stop:
            exit_price, reason = stop, "stop"
        elif bar["h"] >= target:
            exit_price, reason = target, "target"
        if exit_price is not None:
            exit_bar = bar
            break
        high, low, previous = max(high, bar["h"]), min(low, bar["l"]), bar
    if exit_price is None:
        if len(days) == 1 + HOLD_SESSIONS and previous is not None and session_end_minute_ok(previous):
            exit_price, reason, exit_bar = previous["c"], "time", previous
        else:
            return {"status": "incomplete"}
    # excursions use candles before the exit candle plus the exit price: the order inside a candle is unknown
    high, low = max(high, exit_price), min(low, exit_price)
    net_exit = exit_price * (1 - slip)
    return {"status": "complete", "reason": reason, "ambiguous_bar": ambiguous, "fill": fill,
            "net_r": (net_exit - fill - fee * (fill + net_exit)) / risk,
            "mfe_r": (high - fill) / risk, "mae_r": (low - fill) / risk,
            "exit_end": exit_bar["end"], "fill_risk_pct": risk / fill * 100.0}
