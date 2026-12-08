"""Robustness audit arithmetic for V2-HYPOTHESIS-01 (D-127). Standard library only; creates no position or order.

core/v2_outcomes.py is frozen and keeps its defect (ERR-033). Here the walk through later candles (which sets the
levels, the 3% check and the R unit from an "anchor" slippage) is separated from pricing (which applies a cost
setting to a fixed trade). walk(anchor=s) + price(s) reproduces the frozen function exactly for any setting s.
"""
from __future__ import annotations

from typing import Any, Dict, Sequence

HOLD_SESSIONS = 3
TARGET_R = 2.0
MAX_FILL_RISK = 0.03


def walk(path: Sequence[Dict[str, Any]], stop: float, anchor_slip: float, target_first: bool = False,
         mode: str = "hold") -> Dict[str, Any]:
    """mode "hold": the frozen rules. "intraday": leave at the OPEN of the entry session's last 5m candle.
    "intraday_close": leave at that session's closing price (a bound; not an order that is sure to fill)."""
    if not path:
        return {"status": "incomplete"}
    entry = path[0]["o"]
    fill = entry * (1 + anchor_slip)
    risk = fill - stop
    if risk <= 0 or risk / fill > MAX_FILL_RISK:
        return {"status": "skipped_fill_risk"}
    target = fill + TARGET_R * risk
    forced = None
    if mode != "hold":
        path = [b for b in path if b["et_date"] == path[0]["et_date"]]
        if not path[-1].get("closes_session", False):
            return {"status": "incomplete"}
        if mode == "intraday":
            if len(path) == 1:
                return {"status": "skipped_no_time"}
            forced = len(path) - 1
    days, held, previous = [], [], None
    price = reason = exit_bar = None
    ambiguous = False
    for i, bar in enumerate(path):
        if bar["et_date"] not in days:
            if len(days) == 1 + HOLD_SESSIONS:
                price, reason, exit_bar = previous["c"], "time", previous
                break
            days.append(bar["et_date"])
        if bar["o"] <= stop:
            price, reason = bar["o"], "gap_stop" if previous else "stop"
        elif bar["o"] >= target:
            price, reason = bar["o"], "gap_target"
        elif i == forced:
            price, reason = bar["o"], "session_exit"
        elif bar["l"] <= stop and bar["h"] >= target:
            ambiguous = True
            price, reason = (target, "target") if target_first else (stop, "stop")
        elif bar["l"] <= stop:
            price, reason = stop, "stop"
        elif bar["h"] >= target:
            price, reason = target, "target"
        held.append(bar)
        if price is not None:
            exit_bar = bar
            break
        previous = bar
    if price is None:
        if mode == "intraday_close" and previous is not None:
            price, reason, exit_bar = previous["c"], "session_exit", previous
        elif len(days) == 1 + HOLD_SESSIONS and previous is not None and previous.get("closes_session", False):
            price, reason, exit_bar = previous["c"], "time", previous
        else:
            return {"status": "incomplete", "entry": entry, "fill": fill, "risk": risk,
                    "last_close": previous["c"] if previous else entry}
    return {"status": "complete", "reason": reason, "ambiguous_bar": ambiguous, "entry": entry, "fill": fill,
            "risk": risk, "target": target, "stop": stop, "exit": price, "exit_end": exit_bar["end"],
            "entry_date": path[0]["et_date"], "exit_date": exit_bar["et_date"],
            "exit_kind": exit_kind(held, exit_bar, price, stop, target, reason),
            **segments(held, entry, price, exit_bar)}


def segments(held, entry, price, exit_bar) -> Dict[str, float]:
    """exit - entry = movement inside regular sessions + overnight gaps (previous close to next open)."""
    regular = overnight = 0.0
    start, last = entry, None
    for bar in held:
        if bar["t"] > exit_bar["t"]:
            break
        if last is not None and bar["et_date"] != last["et_date"]:
            regular += last["c"] - start
            overnight += bar["o"] - last["c"]
            start = bar["o"]
        last = bar
    regular += price - start
    return {"regular_move": regular, "overnight_move": overnight}


def exit_kind(held, exit_bar, price, stop, target, reason) -> str:
    """Classified from prices and sessions, not from the frozen reason label."""
    if reason in ("time", "session_exit"):
        return reason
    first_of_later_session = (exit_bar["et_date"] != held[0]["et_date"]
                              and not any(b["et_date"] == exit_bar["et_date"] and b["t"] < exit_bar["t"] for b in held))
    opened_through = price == exit_bar["o"] and (exit_bar["o"] <= stop or exit_bar["o"] >= target)
    side = "target" if price >= target else "stop"
    if opened_through:
        return f"{'overnight' if first_of_later_session else 'intraday'}_gap_{side}"
    return f"touch_{side}"


def price(trade: Dict[str, Any], fee: float, slip: float) -> Dict[str, float]:
    """Costs on a fixed trade. Everything in R uses the trade's own R unit; net_pct is per unit of money paid."""
    buy, sell = trade["entry"] * (1 + slip), trade["exit"] * (1 - slip)
    net = sell - buy - fee * (buy + sell)
    risk = trade["risk"]
    return {"net_r": net / risk, "net_pct": 100.0 * net / buy,
            "fee_r": fee * (buy + sell) / risk, "slip_r": slip * (trade["entry"] + trade["exit"]) / risk}


def breakeven_slip(trades, fee: float):
    """Slippage per side at which the summed R is zero, with this fee. Exact: the sum is linear in slippage."""
    if not trades:
        return None
    at = lambda s: sum(price(t, fee, s)["net_r"] for t in trades)
    zero, one = at(0.0), at(0.01)
    return None if zero == one else 0.01 * zero / (zero - one)


def sequence(signals, path_of, walker):
    """One trade per sweep low and per symbol at a time, as in the frozen run.
    signals: [(symbol, group, cut, day, stop, mother)]; walker(path, stop) -> walk result."""
    trades, tally, open_rows = [], {}, []
    used, open_until = set(), {}
    count = lambda k: tally.__setitem__(k, tally.get(k, 0) + 1)
    for signal in sorted(signals, key=lambda s: (s[0], s[2], s[4])):
        symbol, group, cut, day, stop, mother = signal
        if (symbol, mother["low_t"]) in used:
            count("duplicate_same_sweep_low")
            continue
        if open_until.get(symbol, 0) > cut:
            count("skipped_trade_already_open")
            continue
        result = walker(path_of(symbol, cut), stop)
        count(result["status"])
        if result["status"].startswith("skipped"):
            continue
        used.add((symbol, mother["low_t"]))
        row = {**result, "symbol": symbol, "group": group, "cut": cut, "day": day, "stop": stop, "mother": mother}
        if result["status"] == "incomplete":
            open_until[symbol] = float("inf")
            open_rows.append(row)
            continue
        open_until[symbol] = result["exit_end"]
        trades.append(row)
    return trades, tally, open_rows
