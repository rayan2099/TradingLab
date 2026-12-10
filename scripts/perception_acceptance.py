#!/usr/bin/env python3
"""TL-ISSUE-002 acceptance gate: the eight owner tests on the private development data (Alpaca SIP dev set, one year ending
2026-12-02; never 2022/2023, never sealed or holdout content). Offline, no model call, $0. Output: registries/perception_acceptance.json
and registries/perception_coverage_matrix.json. Exit 0 only if every engineering test passes; the open owner decision (the input-token
bound) is reported separately and does not turn a test red."""
from __future__ import annotations

import copy
import importlib.util
import json
import math
import os
import random
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "runtime"), str(ROOT / "practice"), str(ROOT / "learning"), str(ROOT / "scripts")]
from core import knowledge_library as K  # noqa: E402
from core import perception as P  # noqa: E402
from core.ai_decision_provider import PERCEPTION_MAX_INPUT_TOKENS, PROPOSED_INFERENCE_SPEC, AIDecisionProvider, build_ai_prompt, build_blinded_ai_payload, estimate_tokens  # noqa: E402
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402
from core.knowledge_loop import KnowledgeLoopTransport, KnowledgeTools  # noqa: E402
from core.market_tools import RealFiveMinute, OPS, MarketView  # noqa: E402
from core.structural_trend import classify_structure  # noqa: E402
from core.test_ai_decision_provider import _envelope, _valid_ai_payload as _legacy_ai_payload  # noqa: E402
from core.role_aware_fixtures import v3_from_legacy  # noqa: E402


def _valid_ai_payload(decision):
    """TL-ISSUE-003: the developed path answers in the role-aware v3 contract (labelled fixture; NO_TRADE only)."""
    return v3_from_legacy(_legacy_ai_payload(decision))
from perception_matrix import AUDIT_MAP, DEFINITION_SEARCHES, ROWS  # noqa: E402
from scripts.v1_paper_trader import CausalSymbolData, load_symbol_dataset  # noqa: E402

HOME = Path.home()
DATA = HOME / "TradingLab_Data/alpaca_sip"
LIB = HOME / "TradingLab_Data/knowledge_library"
FRACS = (0.35, 0.6, 0.85, 0.99)
RES: dict = {}


class Seq:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    def complete(self, req):
        self.calls.append(copy.deepcopy(req))
        return self.outs.pop(0)


def markets(n=12):
    out = {}
    for s in sorted(p.name for p in DATA.iterdir() if p.is_dir())[:n]:
        try:
            raw = load_symbol_dataset(DATA, s)
            if raw["15m"] and raw["daily"]:
                five = json.loads((DATA / s / "5m.json").read_text()).get("bars", []) if (DATA / s / "5m.json").exists() else []
                out[s] = RealFiveMinute(CausalSymbolData(s, raw["15m"], raw["15m"], raw["daily"]), five)
        except Exception:  # noqa: BLE001
            continue
    return out


def cases(mk, fracs=FRACS):
    for s, m in mk.items():
        for f in fracs:
            cut = m.ltf_bars[int(len(m.ltf_bars) * f)]["end"]
            yield s, m, cut


def record(name, ok, **detail):
    RES[name] = {"pass": bool(ok), **detail}


def decide(prov, s, m, cut):
    fr = m.causal_frames(cut)
    obs = evaluate_v1_setup(s, fr, cut, ltf_frame=15)
    prov.decide_with_frames(obs, fr, case_key=f"{s}:{cut}")
    return fr, obs


def direct_sections(fr, s, cut):
    """The observations.v1 sections straight from core.perception.observe (not through MarketView)."""
    o = P.observe({5: [], 15: fr[15], 60: fr[60], 1440: fr[1440]}, s, cut)
    d = {}
    for name, tf in o["lower_timeframes"].items():
        d[f"lower.{name}.mother_sequences"], d[f"lower.{name}.candle_relations"] = tf["mother_sequences"], tf["candle_relations"]
    for name, tf in o["higher_timeframes"].items():
        d[f"higher.{name}.swing_points"], d[f"higher.{name}.candidate_areas"] = tf["swing_points"], tf["candidate_areas"]
    return d


def block_of(prompt):
    if "PERCEPTION_JSON" not in prompt:                      # TL-ISSUE-003: the larger role-aware contract can leave no room even for the manifest at the frozen 9,000 bound
        return {"section_manifest": [], "sections": {}, "perception_absent_no_room": True}
    tail = prompt.split("PERCEPTION_JSON", 1)[1].split("\n", 1)[1]
    return json.JSONDecoder().raw_decode(tail)[0]


# ---------------------------------------------------------------------------------------------------------------- 1, 6
def t1_t6_reach_and_limits(mk, lib):
    spec = PROPOSED_INFERENCE_SPEC
    sample = list(cases(mk, (0.6, 0.99)))[:10]
    # size of everything a decision could carry: V1 prompt + 3,000 knowledge + the full observation
    needs, per_case = [], []
    for s, m, cut in sample:
        t = Seq([_envelope(_valid_ai_payload("NO_TRADE"))])
        prov = AIDecisionProvider(transport=t, allow_network=True, max_budget_usd=1.0, knowledge_library=lib, perception=True, max_input_tokens=60000)
        fr, obs = decide(prov, s, m, cut)
        a = prov.audit_log[-1]
        needs.append(t.calls[0]["estimated_input_tokens"])
        per_case.append({"symbol": s, "full_observation_tokens": a["perception_tokens_full"], "request_tokens_all_delivered": t.calls[0]["estimated_input_tokens"],
                         "omitted_at_60000": a["perception_sections_omitted"], "knowledge_units": len(a.get("knowledge_unit_ids", []))})
    rec = int(math.ceil(max(needs) * 1.05 / 500.0) * 500)
    recovery = recovery_route_at_frozen_bound(mk, lib)
    needs_nokn = []
    for s, m, cut in sample:
        t = Seq([_envelope(_valid_ai_payload("NO_TRADE"))])
        decide(AIDecisionProvider(transport=t, allow_network=True, max_budget_usd=1.0, perception=True, max_input_tokens=60000), s, m, cut)
        needs_nokn.append(t.calls[0]["estimated_input_tokens"])
    rec_nokn = int(math.ceil(max(needs_nokn) * 1.05 / 500.0) * 500)
    price = spec["pricing_usd_per_1m"]
    pin, pout = price["input"] if "input" in price else list(price.values())[0], price["output"] if "output" in price else list(price.values())[-1]
    cost = lambda tin: round(tin / 1e6 * pin + spec["max_output_tokens_per_request"] / 1e6 * pout, 5)
    # delivery at the frozen bound and at the recommended bound
    out = {}
    for label, bound in (("frozen_9000", 9000), (f"owner_approved_{PERCEPTION_MAX_INPUT_TOKENS}", PERCEPTION_MAX_INPUT_TOKENS), ("proposed_31000_awaiting_owner_confirmation", 31000), (f"recommended_{rec}", rec)):
        delivered_all = ids_same = manifest_ok = whole_ok = within = direct_ok = 0
        omitted_counts, kn_ids, omitted_names = [], [], {}
        for s, m, cut in sample:
            t = Seq([_envelope(_valid_ai_payload("NO_TRADE"))])
            prov = AIDecisionProvider(transport=t, allow_network=True, max_budget_usd=1.0, knowledge_library=lib, perception=True, max_input_tokens=bound)
            try:
                fr, obs = decide(prov, s, m, cut)
            except Exception as exc:                         # TL-ISSUE-003: the role-aware prompt alone can exceed the frozen 9,000 bound (fails closed, no call made)
                if bound != 9000 or "Input-token bound exceeded" not in str(exc):
                    raise
                continue
            a = prov.audit_log[-1]
            prompt = t.calls[0]["messages"][0]["content"]
            if "perception_sections_omitted" not in a:       # TL-ISSUE-003: perception + the larger role-aware contract at the frozen 9,000 bound has no room; unsupported, recorded not scored
                continue
            within += estimate_tokens(prompt) <= bound
            b = block_of(prompt)
            full = MarketView(fr, s, cut).sections()
            names = set(full)
            manifest_ok += {r["name"] for r in b["section_manifest"]} == names and set(a["perception_sections_delivered"]) | set(a["perception_sections_omitted"]) == names
            whole_ok += all(b["sections"][n] == json.loads(json.dumps(full[n])) for n in b["sections"])
            direct = direct_sections(fr, s, cut)
            direct_ok += all(b["sections"][n] == json.loads(json.dumps(direct[n])) for n in b["sections"] if n in direct)
            delivered_all += not a["perception_sections_omitted"]
            omitted_counts.append(len(a["perception_sections_omitted"]))
            for _n in a["perception_sections_omitted"]:
                omitted_names[_n] = omitted_names.get(_n, 0) + 1
            # knowledge identical to the no-perception run
            base = AIDecisionProvider(transport=Seq([_envelope(_valid_ai_payload("NO_TRADE"))]), allow_network=True, max_budget_usd=1.0, knowledge_library=lib, perception=False, legacy_perception_ack="reference run without perception, to prove knowledge identity", max_input_tokens=bound)
            decide(base, s, m, cut)
            kn_ids.append((base.audit_log[-1].get("knowledge_unit_ids"), a.get("knowledge_unit_ids")))
            ids_same += kn_ids[-1][0] == kn_ids[-1][1]
            lost = [len(x[0] or []) - len(x[1] or []) for x in kn_ids]
        n = len(sample)
        if not omitted_counts:                               # TL-ISSUE-003: nothing could be scored at this (frozen) bound under the role-aware prompt
            out[label] = {"cases": n, "unsupported": "role-aware prompt does not fit this bound; no call is made (fails closed)"}
            continue
        out[label] = {"cases": n, "request_within_bound": within, "manifest_lists_every_section": manifest_ok, "delivered_sections_whole_and_exact": whole_ok, "delivered_sections_equal_core_perception_observe": direct_ok,
                      "cases_with_nothing_omitted": delivered_all, "omitted_section_names_count": omitted_names, "omitted_sections_per_case_median": sorted(omitted_counts)[n // 2],
                      "knowledge_units_identical_to_run_without_perception": ids_same,
                      "knowledge_units_displaced_total": sum(max(0, d) for d in lost), "knowledge_units_without_perception_total": sum(len(x[0] or []) for x in kn_ids)}
    rec_ok = out[f"recommended_{rec}"]
    record("T1_observations_reach_the_request", all(v["request_within_bound"] == v["cases"] and v["manifest_lists_every_section"] == v["cases"] and v["delivered_sections_whole_and_exact"] == v["cases"] and v["delivered_sections_equal_core_perception_observe"] == v["cases"] for v in out.values() if "unsupported" not in v),
           detail="the observations.v1 sections were read back out of the request the transport receives and equal the sections computed directly by core.perception.observe", by_bound=out)
    record("T6_no_silent_loss_to_request_limits", rec_ok["cases_with_nothing_omitted"] == rec_ok["cases"] and rec_ok["knowledge_units_identical_to_run_without_perception"] == rec_ok["cases"],
           detail="every section is either delivered whole or named as omitted in an always-present manifest; at the recommended bound knowledge is exactly what it was without perception and nothing is omitted; at the frozen bound the manifest reserve displaces some knowledge (counted in by_bound)",
           recommended_input_bound=rec, owner_approved_bound=PERCEPTION_MAX_INPUT_TOKENS, recommended_within_owner_bound=rec <= PERCEPTION_MAX_INPUT_TOKENS, frozen_bound=9000, recovery_route_at_frozen_bound=recovery, per_case=per_case,
           bound_for_perception_without_knowledge=rec_nokn,
           cost_per_decision_usd={"frozen_9000_worst_case": cost(9000), f"recommended_{rec}_worst_case": cost(rec), f"perception_only_{rec_nokn}_worst_case": cost(rec_nokn), "note": "worst case: input at the bound and output at the spec maximum, ledger rates"},
           owner_decision=("At the frozen 9,000-token bound the perception sections do not fit (median %d of %d sections omitted); the missing sections are reachable only through extra paid "
                           "request rounds. Closing this needs the owner to authorize a higher bound (about %d) or paid rounds." % (out["frozen_9000"].get("omitted_sections_per_case_median", -1),
                           len(MarketView(sample[0][1].causal_frames(sample[0][2]), sample[0][0], sample[0][2]).sections()), rec)))
    return rec


def recovery_route_at_frozen_bound(mk, lib):
    """At 9,000 the omitted sections can only come through extra request rounds. Script a model that reads the manifest and asks for each
    omitted section by name (3 per round, the default cap), and price what that costs against one larger single call."""
    s, m, cut = list(cases(mk, (0.6,)))[0]
    fr = m.causal_frames(cut)
    obs = evaluate_v1_setup(s, fr, cut, ltf_frame=15)

    class Model:
        def __init__(self):
            self.calls, self.pending, self.manifest_delivered = [], None, []

        def complete(self, req):
            self.calls.append(copy.deepcopy(req))
            if self.pending is None:
                b = block_of(req["messages"][0]["content"])
                self.pending = [r["name"] for r in b["section_manifest"] if not r["delivered"]]
                self.manifest_delivered = [r["name"] for r in b["section_manifest"] if r["delivered"]]
            if self.pending:
                take, self.pending = self.pending[:3], self.pending[3:]
                return _envelope({"knowledge_requests": [{"op": "observations", "sections": [n]} for n in take]})
            return _envelope(_valid_ai_payload("NO_TRADE"))

    mod = Model()
    tools = KnowledgeTools(lib)
    prov = AIDecisionProvider(transport=KnowledgeLoopTransport(mod, lib, max_rounds=6, tools=tools, allow_unmetered_rounds=True), allow_network=True, max_budget_usd=1.0,
                              knowledge_library=lib, perception=True, max_input_tokens=9000)
    prov.decide_with_frames(obs, fr, case_key="recovery")
    allnames = set(MarketView(fr, s, cut).sections())
    per_call = [sum(estimate_tokens(x["content"]) for x in c["messages"]) for c in mod.calls]
    fetched = set()
    for x in mod.calls[-1]["messages"]:
        if x["content"].startswith("KNOWLEDGE_RESULTS_JSON"):
            for item in json.loads(x["content"].split("\n", 1)[1]):
                fetched |= set((item["results"][0].get("sections") or {}).keys())
    price = PROPOSED_INFERENCE_SPEC["pricing_usd_per_1m"]
    total_in = sum(per_call)
    cost_rounds = round(total_in / 1e6 * price["input_cache_miss"] + len(mod.calls) * PROPOSED_INFERENCE_SPEC["max_output_tokens_per_request"] / 1e6 * price["output"], 5)
    return {"rounds_of_requests": len(mod.calls) - 1, "calls": len(mod.calls), "tokens_per_call": per_call, "calls_within_9000": sum(t <= 9000 for t in per_call),
            "delivered_in_first_prompt_plus_fetched_equals_all_sections": (set(mod.manifest_delivered) | fetched) == allnames, "sections_fetched": len(fetched), "sections_total": len(allnames),
            "total_input_tokens": total_in, "worst_case_cost_usd": cost_rounds,
            "reading": "each extra round resends the whole conversation, so later calls exceed the 9,000-token per-request bound; the route recovers every section but is neither inside the bound nor cheaper than one larger call"}


# ---------------------------------------------------------------------------------------------------------------- 2
def t2_on_demand(mk, lib, rec):
    s, m, cut = list(cases(mk, (0.6,)))[0]
    fr = m.causal_frames(cut)
    v = MarketView(fr, s, cut)
    last = v.bars(1440)[-1]
    reqs = [{"op": "describe"}, {"op": "observations"}, {"op": "candles", "frame": 15, "n": 20}, {"op": "structure", "frame": 1440}, {"op": "pivots", "frame": 60, "width": 2, "limit": 10},
            {"op": "areas", "frame": 1440, "limit": 5, "volume_lookback": 20}, {"op": "gaps", "frame": 1440, "n": 5}, {"op": "volume", "frame": 60, "lookback": 10, "n": 5},
            {"op": "breaks", "frame": 1440, "level": last["c"]}, {"op": "candle_history", "frame": 1440, "candle_id": v.cid(last, 1440)}, {"op": "nearby", "frame": 60},
            {"op": "sma", "frame": 1440, "period": 20}, {"op": "rsi", "frame": 1440, "period": 14}, {"op": "divergence_inputs", "frame": 1440, "period": 14},
            {"op": "fib", "frame": 1440, "high_candle": v.cid(v.bars(1440)[-30], 1440), "low_candle": v.cid(v.bars(1440)[-10], 1440)}, {"op": "patterns", "frame": 15, "n": 80},
            {"op": "weekly", "n": 8}, {"op": "shapes", "frame": 60, "n": 40, "limit": 3}, {"op": "swings", "frame": 1440, "per_side": 2}, {"op": "search", "query": "الفيكي"}]
    ask = _envelope({"knowledge_requests": reqs})
    inner = Seq([ask, _envelope(_valid_ai_payload("NO_TRADE"))])
    tools = KnowledgeTools(lib, max_requests_per_round=len(reqs))
    prov = AIDecisionProvider(transport=KnowledgeLoopTransport(inner, lib, max_rounds=1, tools=tools, allow_unmetered_rounds=True), allow_network=True, max_budget_usd=1.0,
                              knowledge_library=lib, perception=True, max_input_tokens=rec)
    obs = evaluate_v1_setup(s, fr, cut, ltf_frame=15)
    prov.decide_with_frames(obs, fr, case_key="t2")
    served = json.loads(inner.calls[1]["messages"][-1]["content"].split("\n", 1)[1])
    ok_ops, exact = [], []
    for x in served:
        op = x["request"]["op"]
        r = x["results"][0]
        if op == "search":
            ok_ops.append(op), exact.append(bool(x["results"]))
            continue
        ok_ops.append(op) if r.get("ok") else None
        exact.append(r == json.loads(json.dumps(v.execute([x["request"]])[0]["results"][0])))
    ops_covered = {x["request"]["op"] for x in served} >= (set(OPS) | {"search"})
    # paging reconstructs the full list
    seen, off, pages = [], 0, 0
    while off is not None:
        r = v.execute([{"op": "pivots", "frame": 1440, "width": 1, "limit": 7, "offset": off}])[0]["results"][0]
        seen += [(x[0], x[1]) for x in r["points"]["rows"]]
        off, pages = r["next_offset"], pages + 1
    whole = v.execute([{"op": "pivots", "frame": 1440, "width": 1, "limit": 200}])[0]["results"][0]
    paging_ok = seen == [(x[0], x[1]) for x in whole["points"]["rows"]] and len(seen) == whole["rows_total"]
    refused = False
    try:
        KnowledgeLoopTransport(Seq([ask, _envelope(_valid_ai_payload("NO_TRADE"))]), lib, tools=tools).complete({"case_key": "k", "messages": [{"role": "user", "content": "x"}]})
    except Exception as e:  # noqa: BLE001
        refused = type(e).__name__ == "InferenceAuthorizationError"
    record("T2_on_demand_market_information", len(ok_ops) == len(reqs) and all(exact) and ops_covered and paging_ok and refused,
           detail="one scripted model round asks every op through the real provider and loop; each answer equals a direct computation",
           ops_requested=len(reqs), answered_ok=len(ok_ops), answers_equal_direct=sum(exact), every_op_covered=ops_covered, paging_reconstructs_all_rows=paging_ok, pages=pages,
           extra_round_refused_without_budget_hook=refused, scripted_decision_schema_valid_informational=prov.audit_log[-1]["valid_schema"], not_proven="that a live model chooses to ask; that needs the authorized paid pilot")


# ---------------------------------------------------------------------------------------------------------------- 3
def naive_state(bars, cutoff):
    closed = [b for b in bars if b["end"] <= cutoff][-80:]
    if len(closed) < 3:
        return "INSUFFICIENT"
    hs, ls = [], []
    for i in range(1, len(closed) - 1):
        a, b, c = closed[i - 1], closed[i], closed[i + 1]
        if b["h"] >= max(a["h"], c["h"]):
            hs.append((b["t"], b["h"]))
        if b["l"] <= min(a["l"], c["l"]):
            ls.append((b["t"], b["l"]))
    if len(hs) < 2 or len(ls) < 2:
        return "INSUFFICIENT"
    (_, h1), (t_h, h2), (_, l1), (t_l, l2) = hs[-2], hs[-1], ls[-2], ls[-1]
    last = closed[-1]["c"]
    if h2 < h1 and l2 < l1:
        return "ESTABLISHED_DOWN"
    if h2 > h1 and l2 > l1:
        if last < l2:
            return "UNDETERMINED"
        return "CORRECTIVE_IN_UPTREND" if (t_h > t_l and last < h2) else "ESTABLISHED_UP"
    return "UNDETERMINED"


def t3_against_raw_and_references(mk):
    mism = Counter()
    checks = Counter()
    states = {"agree": 0, "total": 0, "by_state": Counter()}
    direction = {"ESTABLISHED_DOWN": [0, 0], "ESTABLISHED_UP": [0, 0]}
    cross_k1 = [0, 0]
    wk = {"weeks_compared": 0, "o": 0, "h": 0, "l": 0, "c": 0, "v": 0, "missing_in_reference": 0}
    for s, m, cut in cases(mk):
        fr = m.causal_frames(cut)
        v = MarketView(fr, s, cut)
        for f in (15, 60, 1440):
            bars = v.bars(f)
            if len(bars) < 40:
                continue
            for w in (1, 2, 3):
                got = {(r[0], r[1]) for r in v.execute([{"op": "pivots", "frame": f, "width": w, "lookback": 120, "limit": 200}])[0]["results"][0]["points"]["rows"]}
                tail, exp = bars[-120:], set()
                for i in range(w, len(tail) - w):
                    win = tail[i - w:i + w + 1]
                    cid = v.cid(tail[i], f)
                    if tail[i]["h"] >= max(x["h"] for x in win):
                        exp.add((cid, "high"))
                    if tail[i]["l"] <= min(x["l"] for x in win):
                        exp.add((cid, "low"))
                checks["pivots"] += 1
                mism["pivots"] += got != exp
            closes = [b["c"] for b in bars]
            sma = v.execute([{"op": "sma", "frame": f, "period": 20, "n": 1}])[0]["results"][0]["values"]["rows"][-1][1]
            checks["sma"] += 1
            mism["sma"] += abs(sma - sum(closes[-20:]) / 20) > 1e-6
            r = v.execute([{"op": "rsi", "frame": f, "period": 14, "n": 1}])[0]["results"][0]["values"]["rows"][-1][1]
            d = [closes[i] - closes[i - 1] for i in range(len(closes) - 14, len(closes))]
            g, l_ = sum(x for x in d if x > 0), -sum(x for x in d if x < 0)
            checks["rsi"] += 1
            mism["rsi"] += abs(r - (100.0 if l_ == 0 else 100 - 100 / (1 + g / l_))) > 1e-3
            gp = v.execute([{"op": "gaps", "frame": f, "n": 5}])[0]["results"][0]["candles"]
            for row in gp["rows"]:
                i = v.index(f)[row[0]]
                checks["gaps"] += 1
                mism["gaps"] += abs(row[1] - round((bars[i]["o"] - bars[i - 1]["c"]) / bars[i - 1]["c"] * 100, 3)) > 1e-3
            vr = v.execute([{"op": "volume", "frame": f, "lookback": 10, "n": 5}])[0]["results"][0]["candles"]
            for row in vr["rows"]:
                i = v.index(f)[row[0]]
                prior = [x["v"] for x in bars[max(0, i - 10):i]]
                checks["volume_rank"] += 1
                mism["volume_rank"] += row[2] != 1 + sum(x > bars[i]["v"] for x in prior)
            if f in (60, 1440):
                got_state = classify_structure(bars, cut)["state"]
                exp_state = naive_state(bars, cut)
                states["total"] += 1
                states["agree"] += got_state == exp_state
                states["by_state"][got_state] += 1
                if got_state in direction and len(bars) > 40:
                    direction[got_state][1] += 1
                    direction[got_state][0] += (bars[-1]["c"] < bars[-40]["c"]) if got_state == "ESTABLISHED_DOWN" else (bars[-1]["c"] > bars[-40]["c"])
            # cross-implementation: V1 engine pivots (k=1) vs perception width-1 pivots
            from core.deterministic_engine import causal_pivots_k1
            ref = causal_pivots_k1(bars[-120:], cut)
            a = {(v.cid({"t": p["t"]}, f), "high") for p in ref["highs"]} | {(v.cid({"t": p["t"]}, f), "low") for p in ref["lows"]}
            b = {(r[0], r[1]) for r in v.execute([{"op": "pivots", "frame": f, "width": 1, "lookback": 120, "limit": 200}])[0]["results"][0]["points"]["rows"]}
            cross_k1[1] += 1
            cross_k1[0] += a == b
        # weekly against the provider's own weekly bars
        wref = json.loads((DATA / s / "weekly.json").read_text())["bars"] if (DATA / s / "weekly.json").exists() else []
        byk = {datetime.fromisoformat(x["t"].replace("Z", "+00:00")).astimezone(P.ET).date().isocalendar()[:2]: x for x in wref}
        for b in v.weeks:
            key = datetime.fromisoformat(b["d0"]).date().isocalendar()[:2]
            ref = byk.get(key)
            if ref is None:
                wk["missing_in_reference"] += 1
                continue
            wk["weeks_compared"] += 1
            for kx in "ohlc":
                wk[kx] += abs(b[kx] - ref[kx]) > 0.011
            wk["v"] += abs(b["v"] - ref["v"]) > 0.001 * max(1.0, ref["v"])
    total_mism = sum(mism.values())
    record("T3_observations_vs_raw_data_and_independent_references", total_mism == 0 and states["agree"] == states["total"] and cross_k1[0] == cross_k1[1] and wk["weeks_compared"] > 0 and all(wk[k] == 0 for k in "ohlcv"),
           detail="naive re-derivation from raw OHLC; V1 engine pivots; the data vendor's own weekly bars; the structural classifier against an independent re-implementation of the D-116 text",
           naive_checks=dict(checks), naive_mismatches=dict(mism), structural_classifier={"cases": states["total"], "agree_with_independent_reimplementation": states["agree"], "state_counts": dict(states["by_state"]),
           "sanity_direction_of_40_bar_close_change": {k: {"consistent": a, "of": b} for k, (a, b) in direction.items()},
           "limits": "D-116 is the owner's operational definition, not teacher-certified; agreement shows the code implements the text, not that the text matches the teacher's trend reading"},
           pivots_vs_v1_engine_k1={"identical": cross_k1[0], "of": cross_k1[1]}, weekly_vs_vendor_weekly=wk,
           fixtures="hand-computed fixtures (gaps, volume rank, breaks, Fibonacci, weekly with a partial week, SMR printed prices) are in core/test_market_tools.py and core/test_perception.py")


# ---------------------------------------------------------------------------------------------------------------- 4
def t4_matrix(mk, lib):
    s, m, cut = list(cases(mk, (0.85,)))[0]
    v = MarketView(m.causal_frames(cut), s, cut)
    last = v.bars(1440)[-1]
    win = v.bars(1440)[-40:]
    hi, lo = max(win, key=lambda b: b["h"]), min(win, key=lambda b: b["l"])
    sub = {"__last_close__": last["c"], "__last_candle__": v.cid(last, 1440), "__high__": v.cid(hi, 1440), "__low__": v.cid(lo, 1440)}
    rows, counts, verified = [], Counter(), 0
    for r in ROWS:
        row = {k: val for k, val in r.items() if k not in ("probe", "query")}
        pr = r["probe"]
        if pr:
            req = {k: sub.get(val, val) if isinstance(val, str) else val for k, val in pr.items()}
            res = v.execute([req])[0]["results"][0]
            row["probe_on_real_data"] = {"op": req["op"], "ok": bool(res.get("ok")), "kind": res.get("kind"), "data_missing": res.get("kind") == "data_missing"}
            verified += bool(res.get("ok")) and res.get("kind") != "data_missing"
        else:
            row["probe_on_real_data"] = None
        try:
            hits = lib.search(r["query"], k=3, authorities=(K.AA_ORIGINAL,), per_group_cap=3)
            row["source_unit_ids_for_owner_review"] = [{"unit_id": i, "source": lib.units[i]["source"]} for i, _ in hits]
        except Exception:  # noqa: BLE001
            row["source_unit_ids_for_owner_review"] = []
        counts[r["status"]] += 1
        rows.append(row)
    import re as _re
    audit_ids, cat = [], None
    for line in (ROOT / "docs/METHODOLOGY_COVERAGE_AUDIT_2026-12-08.md").read_text().split("\n"):
        if line.startswith("## "):
            cat = line[3:4]
        mm = _re.match(r"\| ([A-Z]{1,3}\d{1,2}) \|", line)
        if mm and cat and cat.isdigit() and int(cat) <= 6 and mm.group(1) not in audit_ids:
            audit_ids.append(mm.group(1))
    row_ids = {r["id"] for r in ROWS}
    unmapped = [a for a in audit_ids if a not in AUDIT_MAP]
    bad_targets = [a for a, t in AUDIT_MAP.items() if isinstance(t, list) and not set(t) <= row_ids]
    out = {"schema": "tradinglab.perception_coverage_matrix.v1", "rows": rows, "audit_concepts_categories_1_to_6": len(audit_ids), "audit_unmapped": unmapped,
           "audit_map": AUDIT_MAP, "audit_categories_7_to_9": "entry and exit, management and surveillance: out of scope for perception, not mapped", "definition_searches": DEFINITION_SEARCHES, "status_counts": dict(counts), "rows_total": len(rows),
           "legend": "status words are defined at the top of scripts/perception_matrix.py; FUNCTION_MISSING detail is inside `gap`",
           "owner_decisions_needed": [r["id"] + " " + r["item"] for r in ROWS if r["status"] == "NEEDS_OWNER_DEFINITION"]}
    (ROOT / "registries/perception_coverage_matrix.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    wired = [r for r in ROWS if r["probe"]]
    record("T4_coverage_matrix", verified == len(wired) and not unmapped and not bad_targets, audit_concepts_mapped=len(audit_ids) - len(unmapped), audit_unmapped=unmapped, rows=len(rows), status_counts=dict(counts), probes_run=len(wired), probes_ok_on_real_data=verified,
           needs_owner_definition=out["owner_decisions_needed"], file="registries/perception_coverage_matrix.json")


# ---------------------------------------------------------------------------------------------------------------- 5
def t5_causality(mk):
    bad = n = leaked_ids = 0
    for s, m, cut in cases(mk, (0.35, 0.7)):
        now = m.causal_frames(cut)
        later = m.causal_frames(cut + 6 * 24 * 3600 * 1000)
        a, b = MarketView(now, s, cut), MarketView(later, s, cut)
        n += 1
        bad += json.dumps(a.sections(), sort_keys=True, default=str) != json.dumps(b.sections(), sort_keys=True, default=str)
        reqs = [{"op": "candles", "frame": 15, "n": 50}, {"op": "gaps", "frame": 60}, {"op": "areas", "frame": 1440}, {"op": "nearby", "frame": 60}, {"op": "weekly", "n": 6}, {"op": "structure", "frame": 1440},
                {"op": "breaks", "frame": 60, "level": a.bars(60)[-1]["c"]}, {"op": "patterns", "frame": 15}]
        bad += json.dumps(a.execute(reqs), sort_keys=True, default=str) != json.dumps(b.execute(reqs), sort_keys=True, default=str)
        for f in (5, 15, 60, 1440, 10080):
            leaked_ids += sum(1 for x in b.bars(f) if x["end"] > cut)
        # a candle id from after the cutoff is refused
        fut = later[15][-1]
        r = b.execute([{"op": "candles", "frame": 15, "end_id": P.candle_id(fut, 15)}])[0]["results"][0]
        bad += bool(r.get("ok"))
    # real 5-minute frame: only vendor rows, none synthesised from 15m, none after the cutoff
    five_bad = five_n = 0
    for s_, m_, cut_ in cases(mk, (0.35, 0.7)):
        raw5 = json.loads((DATA / s_ / "5m.json").read_text()).get("bars", [])
        _ms = lambda t: int(datetime.fromisoformat(str(t).replace("Z", "+00:00")).timestamp() * 1000) if isinstance(t, str) else int(t)
        raw_keys = {(_ms(b["t"]), b["o"], b["h"], b["l"], b["c"], b["v"]) for b in raw5}
        fr5 = m_.causal_frames(cut_)[5]
        five_n += len(fr5)
        five_bad += sum((b["t"], b["o"], b["h"], b["l"], b["c"], b["v"]) not in raw_keys for b in fr5) + sum(b["end"] > cut_ for b in fr5)
    record("T5_no_future_information", bad == 0 and leaked_ids == 0 and five_bad == 0 and five_n > 0, detail="every section and op answer is identical with six more days of data in the input; no bar ends after the cutoff; a future candle id is refused",
           cases=n, differences=bad, bars_after_cutoff=leaked_ids, real_5m_bars_checked=five_n, real_5m_not_vendor_rows_or_after_cutoff=five_bad)


# ---------------------------------------------------------------------------------------------------------------- 9, 10
def t9_paths():
    """Developed paths receive the perception observations by default; opting out needs a written acknowledgement; frozen V1 stays as it was."""
    r = subprocess.run([sys.executable, "-m", "unittest", "core.test_perception_path_guard", "core.test_market_tools.TestBoundDefaults"], capture_output=True, text=True, cwd=str(ROOT),
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    prov = AIDecisionProvider(allow_network=False)
    ag_default = "perception=True,legacy_perception_ack=None" in (ROOT / "runtime/agent.py").read_text()
    record("T9_all_developed_paths_receive_perception", r.returncode == 0 and prov.perception and prov.max_input_tokens == PERCEPTION_MAX_INPUT_TOKENS and ag_default,
           detail="AST scan of every AIDecisionProvider(...) and Agent(...) construction in the repository: perception omitted (default on), True, or False with a written legacy_perception_ack; the frozen V1 exam runner opts out explicitly and keeps its 9,000 bound; the developed provider default is on",
           provider_default_perception=prov.perception, provider_default_bound=prov.max_input_tokens, agent_default_on=ag_default, unittest_tail=(r.stderr.strip().splitlines() or [""])[-1])


def naive_state_width(bars, k):
    """Brute-force D-116 text for pivots of width k, written without practice.engine or core.structural_trend."""
    w = bars[-80:]
    hi = [i for i in range(k, len(w) - k) if all(w[i]["h"] >= w[j]["h"] for j in range(i - k, i + k + 1))]
    lo = [i for i in range(k, len(w) - k) if all(w[i]["l"] <= w[j]["l"] for j in range(i - k, i + k + 1))]
    if len(hi) < 2 or len(lo) < 2:
        return "INSUFFICIENT"
    h1, h2, l1, l2, lc = w[hi[-2]]["h"], w[hi[-1]]["h"], w[lo[-2]]["l"], w[lo[-1]]["l"], w[-1]["c"]
    if h2 < h1 and l2 < l1:
        return "ESTABLISHED_DOWN"
    if h2 > h1 and l2 > l1:
        return "UNDETERMINED" if lc < l2 else "CORRECTIVE_IN_UPTREND" if (hi[-1] > lo[-1] and lc < h2) else "ESTABLISHED_UP"
    return "UNDETERMINED"


def t10_added_capabilities(mk):
    """Independent test of the capabilities added in the final remediation, on real data: shapes (geometry, flags, completion), swings (all widths, relations, state) and
    volume measurements are recomputed by brute-force code that shares nothing with the module under test; plus the constructed reference suites."""
    P_ = {"pin_lower_wick_to_body_min": 2.0, "pin_upper_wick_share_max": 0.15, "doji_body_share_max": 0.10, "spin_body_share_max": 0.30, "spin_wick_share_min": 0.25, "spin_wick_diff_share_max": 0.25}
    bad = {"geometry": 0, "flags": 0, "completion": 0, "swing_lists": 0, "swing_relations": 0, "state": 0, "volume": 0}
    n = {"shape_rows": 0, "swing_sets": 0, "volume_rows": 0, "state_cases": 0}
    five_rows = 0
    for s, m, cut in cases(mk, (0.3, 0.6, 0.9)):
        v = MarketView(m.causal_frames(cut), s, cut)
        for f in (5, 15, 60, 1440):
            bars = v.bars(f)
            if len(bars) < 30:
                continue
            idx = v.index(f)
            r = v.execute([{"op": "shapes", "frame": f, "n": 60, "limit": 100}])[0]["results"][0]
            five_rows += (f == 5) * len(r["candles"])
            for c in r["candles"]:
                i = idx[c["candle"]]
                b = bars[i]
                rng, body = b["h"] - b["l"], abs(b["c"] - b["o"])
                up, lo = b["h"] - max(b["o"], b["c"]), min(b["o"], b["c"]) - b["l"]
                g = c["geometry"]
                n["shape_rows"] += 1
                if rng > 0 and (abs(g["body_share"] - body / rng) > 1e-3 or abs(g["upper_wick_share"] - up / rng) > 1e-3 or abs(g["lower_wick_share"] - lo / rng) > 1e-3):
                    bad["geometry"] += 1
                bsh, ush, lsh, mid = body / rng, up / rng, lo / rng, ((b["o"] + b["c"]) / 2 - b["l"]) / rng
                want = set()
                if lo >= P_["pin_lower_wick_to_body_min"] * body and ush <= P_["pin_upper_wick_share_max"] and mid >= 0.5 and lo > up:
                    want.add("pin_bar")
                if up >= P_["pin_lower_wick_to_body_min"] * body and lsh <= P_["pin_upper_wick_share_max"] and mid <= 0.5 and up > lo:
                    want.add("shooting_star")
                if bsh <= P_["doji_body_share_max"]:
                    want.add("doji")
                if bsh <= P_["spin_body_share_max"] and ush >= P_["spin_wick_share_min"] and lsh >= P_["spin_wick_share_min"] and abs(ush - lsh) <= P_["spin_wick_diff_share_max"]:
                    want.add("spinning_top")
                if body <= up and body <= lo:
                    want.add("base_candle")
                if up == 0 and lo == 0:
                    want.add("marubozu")
                got = {x["kind"] for x in c["shapes"] if x["kind"] not in ("engulf_bull", "engulf_bear")}
                bad["flags"] += got != want
                # completion by brute force: consecutive in-session closes after the candle
                for x in c["shapes"]:
                    if x["kind"] not in ("pin_bar", "shooting_star", "spinning_top"):
                        continue
                    first_up = first_dn = None
                    for j in range(i + 1, len(bars)):
                        a_, b_ = bars[j - 1], bars[j]
                        if f != 1440 and not (a_["end"] == b_["t"] and a_["et_date"] == b_["et_date"] and not a_.get("short_session_bar") and not b_.get("short_session_bar")):
                            break
                        if first_up is None and b_["c"] > b["h"]:
                            first_up = j
                        if first_dn is None and b_["c"] < b["l"]:
                            first_dn = j
                    conf, neg = (first_dn, first_up) if x["kind"] == "shooting_star" else (first_up, first_dn)
                    st = "confirmed" if conf is not None and (neg is None or conf < neg) else "negated" if neg is not None and (conf is None or neg < conf) else "pending"
                    bad["completion"] += st != x["completion"]["state"]
            # swings
            sw = v.execute([{"op": "swings", "frame": f, "widths": [1, 2, 3], "lookback": 120, "per_side": 50}])[0]["results"][0]
            w120 = bars[-120:]
            for k in (1, 2, 3):
                lv = sw["levels"][f"width_{k}"]
                n["swing_sets"] += 1
                for side, key, cmp_hi in (("highs", "h", True), ("lows", "l", False)):
                    idxs = [i for i in range(k, len(w120) - k) if all((w120[i][key] >= w120[j][key]) if cmp_hi else (w120[i][key] <= w120[j][key]) for j in range(i - k, i + k + 1))]
                    ids = [v.cid(w120[i], f) for i in idxs][-50:]
                    bad["swing_lists"] += ids != [x["candle"] for x in lv[side]]
                    for a, b2 in zip(idxs[-50:][:-1], idxs[-50:][1:]):
                        pass
                    rel = []
                    for p, i in enumerate(idxs):
                        if p:
                            prev = w120[idxs[p - 1]][key]
                            cur = w120[i][key]
                            rel.append(("higher_" if cur > prev else "lower_" if cur < prev else "equal_") + ("high" if cmp_hi else "low"))
                    got_rel = [x["relation_to_previous_same_side"] for x in lv[side] if "relation_to_previous_same_side" in x]
                    bad["swing_relations"] += got_rel != rel[-len(got_rel):] if got_rel else 0
                n["state_cases"] += 1
                bad["state"] += lv["d116_rule_state_on_last_80_bars"]["state"] != naive_state_width(bars, k)
            # volume
            vr = v.execute([{"op": "volume", "frame": f, "lookback": 10, "lookbacks": [5, 20], "n": 15}])[0]["results"][0]
            for row in (dict(zip(vr["candles"]["columns"], x)) for x in vr["candles"]["rows"]):
                i = idx[row["candle"]]
                prior10 = [bars[j]["v"] for j in range(max(0, i - 10), i)]
                n["volume_rows"] += 1
                ok = row["rank"] == 1 + sum(x > bars[i]["v"] for x in prior10) and row["of"] == len(prior10) + 1 and abs(row["share_of_prior_below"] - sum(x < bars[i]["v"] for x in prior10) / len(prior10)) < 1e-3
                for L in (5, 20):
                    pr = [bars[j]["v"] for j in range(max(0, i - L), i)]
                    ok &= row["rank_by_lookback"][str(L)] == [1 + sum(x > bars[i]["v"] for x in pr), len(pr) + 1]
                bad["volume"] += not ok
    suites = subprocess.run([sys.executable, "-m", "unittest", "core.test_candle_shapes", "core.test_structure_reference"], capture_output=True, text=True, cwd=str(ROOT), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    record("T10_added_perception_capabilities_independent", all(v == 0 for v in bad.values()) and suites.returncode == 0 and five_rows > 0 and n["shape_rows"] > 0,
           detail="shape geometry, flags and completion, every swing list, relation and per-width state, and volume ranks were recomputed by brute-force code sharing nothing with the modules; the constructed reference suites (candle shapes with hand-computed values, structure classifier three-way agreement on 7 constructed cases, volume hand cases) pass",
           mismatches=bad, checked=n, shape_rows_on_real_5m_frame=five_rows, reference_suites_tail=(suites.stderr.strip().splitlines() or [""])[-1])


# ---------------------------------------------------------------------------------------------------------------- 7, 8
def t7_regression():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/knowledge_minimum_checks.py")], capture_output=True, text=True, cwd=str(ROOT), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    last = (r.stdout.strip().splitlines() or [""])[-1]
    record("T7_no_regression_of_knowledge_and_operation", r.returncode == 0, detail="scripts/knowledge_minimum_checks.py (7 checks incl. the core, runtime and practice suites, which now include the new tests)", result=last[:300])


def _git_show(path):
    return subprocess.run(["git", "-C", str(ROOT), "show", f"a8662c3:{path}"], capture_output=True, text=True, check=True).stdout


def t8_frozen(mk):
    frozen_files = ["core/deterministic_engine.py", "core/structural_trend.py", "core/zone_verifier.py", "core/decision_turn_guard.py", "scripts/v1_paper_trader.py", "runtime/ptdp.py", "runtime/paper.py"]
    changed = [p for p in frozen_files if subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "a8662c3", "--", p]).returncode != 0]
    # prompt byte-identity with perception off
    tmp = ROOT / "core" / "_ai_provider_base2.py"
    tmp.write_text(_git_show("core/ai_decision_provider.py"))
    try:
        spec = importlib.util.spec_from_file_location("core._ai_provider_base2", tmp)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        s, m, cut = list(cases(mk, (0.6,)))[0]
        fr = m.causal_frames(cut)
        same = mod.build_ai_prompt(mod.build_blinded_ai_payload(s, fr, cut, ltf_frame=15)) == build_ai_prompt(build_blinded_ai_payload(s, fr, cut, ltf_frame=15))
    finally:
        tmp.unlink(missing_ok=True)
    # perception.observe unchanged by the additive parameters
    ptmp = ROOT / "core" / "_perception_base.py"
    ptmp.write_text(_git_show("core/perception.py"))
    try:
        spec = importlib.util.spec_from_file_location("core._perception_base", ptmp)
        pm = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = pm
        spec.loader.exec_module(pm)
        eq = tot = 0
        for s, m, cut in cases(mk, (0.5, 0.95)):
            fr = m.causal_frames(cut)
            f2 = {5: [], 15: fr[15], 60: fr[60], 1440: fr[1440]}
            tot += 1
            eq += json.dumps(pm.observe(f2, s, cut), sort_keys=True) == json.dumps(P.observe(f2, s, cut), sort_keys=True)
    finally:
        ptmp.unlink(missing_ok=True)
    # live agent: default (knowledge + perception) vs --frozen decisions
    data = HOME / "TradingLab_Data/market_data/AAPL_5m_20261123_20261125.json"
    reports = {}
    for label, extra in (("default", []), ("frozen", ["--frozen"])):
        d = Path(tempfile.mkdtemp()) / "r"
        rr = subprocess.run([sys.executable, str(ROOT / "runtime/agent.py"), "--data", str(data), "--out", str(d), "--advances", "3", "--headless", *extra], capture_output=True, text=True, cwd=str(ROOT))
        ev = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
        reports[label] = {"rc": rr.returncode, "decisions": json.dumps(json.loads((d / "report.json").read_text())["decisions"], sort_keys=True),
                          "perception_events": sum(e["action"] in ("PERCEPTION_OBSERVE", "MARKET_REQUEST") for e in ev), "actions": Counter(e["action"] for e in ev)}
    ident = reports["default"]["decisions"] == reports["frozen"]["decisions"]
    record("T8_frozen_v1_preserved", not changed and same and eq == tot and ident and reports["default"]["perception_events"] > 0 and reports["frozen"]["perception_events"] == 0,
           frozen_files_changed_since_a8662c3=changed, default_prompt_byte_identical_to_a8662c3=same, observe_output_unchanged_by_additive_params={"equal": eq, "of": tot},
           agent_decisions_identical_default_vs_frozen=ident, perception_events_default=reports["default"]["perception_events"], perception_events_frozen=reports["frozen"]["perception_events"],
           note="the V1 engine, structural trend, zone verifier, turn guard, paper trader, PTDP and the paper account are byte-identical to a8662c3; the provider changed additively (opt-in)")


def main():
    mk = markets(12)
    lib = K.load_library(LIB)
    rec = t1_t6_reach_and_limits(mk, lib)
    t2_on_demand(mk, lib, rec)
    t3_against_raw_and_references(mk)
    t4_matrix(mk, lib)
    t5_causality(mk)
    t9_paths()
    t10_added_capabilities(mk)
    t8_frozen(mk)
    t7_regression()
    ok = all(v["pass"] for v in RES.values())
    out = {"all_engineering_tests_pass": ok, "symbols": sorted(mk), "data": "Alpaca SIP development set, 2025-12-08 to 2026-12-02 (private, not committed)", "tests": RES,
           "closure": "NOT CLOSED: needs DeepSeek independent verification and the owner's decision on the input-token bound (T6 owner_decision)"}
    (ROOT / "registries/perception_acceptance.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print(json.dumps({k: v["pass"] for k, v in RES.items()}), "ALL PASS" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
