"""Opportunity inventory for a historical window, built from the project's PRE-EXISTING V1 bullish-fakey screen (core/deterministic_engine.evaluate_v1_setup, protocol docs/V1_HISTORICAL_PROTOCOL.md).

Separate from the candidate: it reads market bars only (never a journal, transcript or model reply), is not imported by anything under atie/, places no order and calls no model or network.
At every closed regular-session 15m bar it asks the V1 screen whether a bullish fakey completed there and what it rejects. For each screen-qualified case it then applies the additional host gates the current agent
policy would apply (D-116 downtrend on daily and 60m, a visible market level at or above the 2R target, gross R at the next bar's open). A case that passes all of this is NOT a qualified trade: zone validity,
his wider reading and the golden rule are judgements this code does not make. No outcome after the decision bar is computed, except the single next-bar open that a fill would have had.

Usage: python3 -IB scripts/opportunity_inventory_v1.py DATA_DIR FIRST_DATE LAST_DATE OUT_DIR"""
import collections
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "runtime", ROOT / "core", ROOT / "scripts"):
    sys.path.insert(0, str(p))

from atie.context import measure_structure                                # noqa: E402  (the host's D-116 measurement)
from atie.replay import ET, ReplayData                                    # noqa: E402
from core import deterministic_engine as DE                               # noqa: E402
from core.deterministic_engine import evaluate_v1_setup                   # noqa: E402
from v1_paper_trader import CausalSymbolData, load_symbol_dataset         # noqa: E402

SYMS = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
data_dir, first, last, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
replay = ReplayData(data_dir, SYMS)


def when(ms):
    return datetime.fromtimestamp(ms / 1000.0, ET).strftime("%Y-%m-%d %H:%M")


def market(sym):
    raw = load_symbol_dataset(data_dir, sym, ltf_frame=15)
    return CausalSymbolData(sym, raw["15m"], raw["15m"], raw["daily"], ltf_frame=15)


fakeys, rejected, cases, abstained, turned_down = 0, collections.Counter(), [], [], []
per_symbol = collections.defaultdict(collections.Counter)
bars_seen = 0
for sym in SYMS:
    m = market(sym)
    for i, bar in enumerate(m.ltf_bars):
        if not (first <= bar["et_date"] <= last):
            continue
        bars_seen += 1
        t = bar["end"]
        obs = evaluate_v1_setup(sym, m.causal_frames(t), t, ltf_frame=15)
        if obs.pattern is None:
            continue
        fakeys += 1
        per_symbol[sym][obs.status] += 1
        if obs.status == "REJECTED":
            rejected.update(obs.disqualifiers)
            d116 = {"1d": measure_structure(replay, sym, t, 1440), "60m": measure_structure(replay, sym, t, 60)}
            trend_down = "down" in obs.htf_trends.values()                   # V1's own trend reading, which is NOT the owner's D-116 definition
            others = [d for d in obs.disqualifiers if d != "HTF_NEGATIVITY_PRESENT"]
            inside_seller = "HTF_NEGATIVITY_PRESENT" in obs.disqualifiers and not trend_down
            turned_down.append({"symbol": sym, "confirmed_at": when(t), "entry_ref": obs.entry_ref, "stop": obs.stop_ref, "stop_pct": obs.stop_pct, "v1_disqualifiers": list(obs.disqualifiers),
                                "v1_trend": obs.htf_trends, "d116": d116, "d116_downtrend": "ESTABLISHED_DOWN" in d116.values(), "seller_distance_R": obs.rr_to_seller,
                                "buyer_zone": ({k: obs.buyer_zone.get(k) for k in ("timeframe", "lo", "hi", "formed")} if obs.buyer_zone else None),
                                "would_clear_if_D116_replaced_the_V1_trend_reading": not others and not inside_seller and "ESTABLISHED_DOWN" not in d116.values()})
            continue
        if obs.status == "ABSTAIN":
            abstained.append({"symbol": sym, "confirmed_at": when(t), "reason": obs.reason_code})
            continue
        entry, stop, target = obs.entry_ref, obs.stop_ref, obs.target_ref
        d116 = {"1d": measure_structure(replay, sym, t, 1440), "60m": measure_structure(replay, sym, t, 60)}
        daily = replay.frames_at(sym, t)[1440]
        nxt = m.ltf_bars[i + 1] if i + 1 < len(m.ltf_bars) else None
        opened = nxt["o"] if nxt is not None else None
        need_at_open = opened + 2 * (opened - stop) if opened is not None and opened > stop else None
        level_at_confirm = sum(1 for b in daily if b["h"] >= target)
        level_at_open = sum(1 for b in daily if need_at_open is not None and b["h"] >= need_at_open)
        fails = []
        if "ESTABLISHED_DOWN" in d116.values():
            fails.append("D-116 downtrend on " + " and ".join(k for k, v in d116.items() if v == "ESTABLISHED_DOWN"))
        if not level_at_confirm:
            fails.append("no visible daily high at or above the 2R target")
        if need_at_open is None:
            fails.append("next open at or below the stop")
        elif not level_at_open:
            fails.append("no visible daily high at or above 2R from the next open")
        # causality check: the same verdict from data truncated at the cutoff
        cut = CausalSymbolData(sym, [b for b in m.ltf_bars if b["end"] <= t], [b for b in m.bars_15m if b["end"] <= t], [], ltf_frame=15)
        cut.daily_bars, cut.daily_ends = [b for b in m.daily_bars if b["end"] <= t], [e for e in m.daily_ends if e <= t]
        again = evaluate_v1_setup(sym, cut.causal_frames(t), t, ltf_frame=15)
        cases.append({"symbol": sym, "confirmed_at": when(t), "entry_ref": entry, "stop": stop, "stop_pct": obs.stop_pct, "pattern_stop_pct": obs.pattern_stop_pct, "target_2R": target,
                      "buyer_zone": {k: obs.buyer_zone.get(k) for k in ("timeframe", "lo", "hi", "formed", "htf_retested")},
                      "nearest_seller": ({k: obs.seller_zone.get(k) for k in ("timeframe", "lo", "hi", "formed")} if obs.seller_zone else None), "seller_distance_R": obs.rr_to_seller,
                      "v1_trend": obs.htf_trends, "d116": d116, "next_open": opened, "level_needed_at_next_open": round(need_at_open, 4) if need_at_open else None,
                      "daily_bars_with_high_at_or_above_2R_target": level_at_confirm, "daily_bars_with_high_at_or_above_2R_from_next_open": level_at_open,
                      "agent_policy_gates_failed": fails, "class": "PASSES_ALL_MECHANICAL_GATES_NEEDS_METHODOLOGY_REVIEW" if not fails else "V1_QUALIFIED_BUT_FAILS_AGENT_POLICY_GATE",
                      "same_verdict_on_data_cut_at_the_decision": again.status == obs.status and again.entry_ref == entry and again.stop_ref == stop})

# ---- sensitivity pass: the V1 screen only accepts a fakey of 4-10 bars inside ONE session. Here the SAME gates run on any sequence the core mother-sequence detector completes, up to 40 bars,
# including across sessions (the agent's host events use such sequences). This is NOT the V1 protocol: its session-contiguity and geometry checks are switched off for this pass only.
strict = {(c["symbol"], c["confirmed_at"]) for c in cases + turned_down + abstained}
keep = (DE.is_same_session_contiguous, DE.scan_bullish_fakey_at, DE.evaluate_canonical_candidate)
DE.evaluate_canonical_candidate = lambda frames, cutoff_ms, candidate: {"side": "buy", "gates": {"pattern_geometry": {"state": "SUPPORTED"}}}
DE.is_same_session_contiguous = lambda bars, step_ms: (True, "ok")
DE.scan_bullish_fakey_at = lambda frames, frame_min, cutoff_ms, min_len=4, max_len=40: keep[1](frames, frame_min, cutoff_ms, min_len, 40)
wider = []
try:
    for sym in SYMS:
        m = market(sym)
        for bar in m.ltf_bars:
            t = bar["end"]
            if not (first <= bar["et_date"] <= last) or (sym, when(t)) in strict:            # strict cases are already listed above
                continue
            obs = evaluate_v1_setup(sym, m.causal_frames(t), t, ltf_frame=15)
            if obs.pattern is None:
                continue
            d116 = {"1d": measure_structure(replay, sym, t, 1440), "60m": measure_structure(replay, sym, t, 60)}
            gates = []
            if obs.status == "QUALIFIED":
                daily = replay.frames_at(sym, t)[1440]
                i = next(k for k, b in enumerate(m.ltf_bars) if b["end"] == t)
                o = m.ltf_bars[i + 1]["o"] if i + 1 < len(m.ltf_bars) else None
                if "ESTABLISHED_DOWN" in d116.values():
                    gates.append("D-116 downtrend")
                if not any(b["h"] >= obs.target_ref for b in daily):
                    gates.append("no visible daily high at or above the 2R target")
                if o is None or o <= obs.stop_ref:
                    gates.append("no usable next open")
                elif not any(b["h"] >= o + 2 * (o - obs.stop_ref) for b in daily):
                    gates.append("no visible daily high at or above 2R from the next open")
            wider.append({"symbol": sym, "confirmed_at": when(t), "status": obs.status, "v1_disqualifiers": list(obs.disqualifiers), "d116": d116, "entry_ref": obs.entry_ref, "stop": obs.stop_ref,
                          "stop_pct": obs.stop_pct, "seller_distance_R": obs.rr_to_seller, "sequence_bars": len(obs.pattern["sequence_bars"]), "crosses_sessions": len({b["et_date"] for b in obs.pattern["sequence_bars"]}) > 1,
                          "target_2R": obs.target_ref, "agent_policy_gates_failed": gates,
                          "buyer_zone": ({k: obs.buyer_zone.get(k) for k in ("timeframe", "lo", "hi", "formed")} if obs.buyer_zone else None)})
finally:
    DE.is_same_session_contiguous, DE.scan_bullish_fakey_at, DE.evaluate_canonical_candidate = keep

summary = {"window": [first, last], "symbols": SYMS, "closed_15m_bars_screened": bars_seen, "completed_bullish_fakeys": fakeys,
           "rejected_by_v1": sum(c["REJECTED"] for c in per_symbol.values()), "abstained_by_v1": len(abstained), "v1_qualified": len(cases),
           "passing_all_mechanical_gates": sum(1 for c in cases if not c["agent_policy_gates_failed"]),
           "rejection_reasons_a_case_can_have_several": dict(rejected.most_common()),
           "sensitivity_longer_or_session_crossing_sequences": {"completed": len(wider), "crossing_sessions": sum(w["crosses_sessions"] for w in wider), "status": dict(collections.Counter(w["status"] for w in wider)),
                                                                "qualified_and_passing_agent_policy_gates": sum(1 for w in wider if w["status"] == "QUALIFIED" and not w["agent_policy_gates_failed"]),
                                                                "rejection_reasons": dict(collections.Counter(r for w in wider for r in w["v1_disqualifiers"]))},
           "rejected_for_one_reason_only": dict(collections.Counter(c["v1_disqualifiers"][0] for c in turned_down if len(c["v1_disqualifiers"]) == 1)),
           "rejected_but_would_clear_with_D116_as_the_trend_definition": sum(c["would_clear_if_D116_replaced_the_V1_trend_reading"] for c in turned_down),
           "rejected_and_in_D116_downtrend": sum(c["d116_downtrend"] for c in turned_down), "per_symbol": {s: dict(c) for s, c in per_symbol.items()}}
res = {"generator": "scripts/opportunity_inventory_v1.py", "screen": "core/deterministic_engine.evaluate_v1_setup (pre-existing; engineering restrictions listed in docs/V1_HISTORICAL_PROTOCOL.md, not activated for trading)",
       "not_computed": "outcomes after the fill; zone validity and other methodological judgement; 60m-triggered or other long patterns; shorts", "summary": summary, "v1_qualified_cases": cases, "rejected_cases": turned_down, "sensitivity_cases": wider, "abstentions": abstained}
(out / "OPPORTUNITY_INVENTORY.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(summary, indent=1))
for c in turned_down:
    print(c["symbol"], c["confirmed_at"], c["stop_pct"], c["v1_disqualifiers"], c["v1_trend"], c["d116"], "seller_R", c["seller_distance_R"], c["would_clear_if_D116_replaced_the_V1_trend_reading"])
for w in wider:
    if w["status"] != "REJECTED" or w["symbol"] == "META":
        print("WIDE", w["symbol"], w["confirmed_at"], w["status"], w["sequence_bars"], w["crosses_sessions"], w["v1_disqualifiers"], w["agent_policy_gates_failed"], w["d116"], w["entry_ref"], w["stop"], w["target_2R"], w["seller_distance_R"], w["buyer_zone"])
for c in cases:
    print(c["symbol"], c["confirmed_at"], "stop%", c["stop_pct"], c["buyer_zone"]["timeframe"], "seller_R", c["seller_distance_R"], c["d116"], c["class"][:12], c["agent_policy_gates_failed"], c["same_verdict_on_data_cut_at_the_decision"])
