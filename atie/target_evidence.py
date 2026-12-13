"""Mechanical verification of the MARKET evidence behind a proposed target (owner economic policy, 2026-12-12: the target needs methodological AND market-evidence support).

The agent cites ONE market level in `pretrade.target_evidence` = {"kind", "frame", "ref", "price"}:
  kind "candle_high": `ref` is the id of a CLOSED candle visible at the decision cutoff on `frame` (15, 60 or 1440); `price` must equal that candle's high.
  kind "area_low" / "area_high": `ref` is the origin-candle id of an area listed by the `areas` op on `frame` (60 or 1440); `price` must equal that area's low / high.
The host checks only: the reference exists in data visible at the cutoff, the cited price is that candle's or area's own number (to the cent), the cited level is above the entry, and the target
does NOT exceed the cited level. It does not judge whether the level is a good or methodologically meaningful target: that is the agent's `target_rationale_ar`, kept separate. The host never
moves the target. Rounding to the cent is price-tick representation, not a methodological threshold."""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from core import perception as PERC
from core.market_tools import MarketView
from core.perception import rows_of

KINDS = ("candle_high", "area_low", "area_high")
TICK = 0.005


def verify_target_evidence(ev: Any, entry: float, target: float, frames: Dict[int, List[Dict[str, Any]]], symbol: str, cutoff_ms: int) -> Tuple[List[str], Dict[str, Any]]:
    if not isinstance(ev, dict):
        return ["pretrade.target_evidence missing: cite one market level {kind, frame, ref, price} that the target does not exceed"], {}
    kind, frame, ref, price = ev.get("kind"), ev.get("frame"), ev.get("ref"), ev.get("price")
    if kind not in KINDS:
        return [f"target_evidence.kind must be one of {list(KINDS)}"], {}
    if frame not in (5, 15, 60, 1440, 10080) or (kind != "candle_high" and frame not in (60, 1440)):
        return ["target_evidence.frame must be 5, 15, 60, 1440 or 10080 (areas: 60 or 1440)"], {}
    if not isinstance(ref, str) or isinstance(price, bool) or not isinstance(price, (int, float)):
        return ["target_evidence.ref must be a candle id string and price a number"], {}
    found = None
    if kind == "candle_high":
        view = MarketView(frames, symbol, cutoff_ms)
        for b in (view.frames.get(frame) or []):
            if b["end"] <= cutoff_ms and view.cid(b, frame) == ref:
                found = b["h"]
                break
        if found is None:
            return [f"target_evidence.ref {ref!r} is not a closed {frame}m candle visible at the decision cutoff"], {}
    else:
        res = MarketView(frames, symbol, cutoff_ms).execute([{"op": "areas", "frame": frame, "limit": 100}])[0]["results"][0]
        for a in rows_of(res["areas"]) if res.get("areas") else []:
            if a["origin_candle"] == ref:
                found = a["low"] if kind == "area_low" else a["high"]
                break
        if found is None:
            return [f"target_evidence.ref {ref!r} is not the origin candle of an area listed by the areas op on {frame}m at the cutoff"], {}
    facts = {"kind": kind, "frame": frame, "ref": ref, "cited_price": price, "market_value_at_ref": found}
    errs = []
    if abs(float(price) - float(found)) > TICK:
        errs.append(f"target_evidence.price {price} is not the {kind} of {ref} (market value {found})")
    if float(found) <= entry:
        errs.append(f"the cited market level {found} is not above the entry {entry}")
    if target > float(found) + TICK:
        errs.append(f"the target {target} exceeds the cited market level {found}: the target must rest on market evidence and the host never moves it")
    facts["target_not_above_cited_level"] = target <= float(found) + TICK
    return errs, facts
