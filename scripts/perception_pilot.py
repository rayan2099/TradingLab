"""TL-ISSUE-002 live pilot: 20 analytical decisions, hard cap 0.25 USD. THIS SCRIPT CANNOT SPEND MONEY: only --dry-run (a scripted offline transport) is
implemented. A live run needs (1) DeepSeek independent verification of TL-ISSUE-002 and (2) the owner's explicit authorization; until both exist the
live path raises. Cases are fixed by a seed so the pilot is reproducible and preselected before any model output exists."""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "runtime"), str(ROOT / "practice")]

import perception_acceptance as A  # noqa: E402
from core.ai_decision_provider import PERCEPTION_MAX_INPUT_TOKENS, PROPOSED_INFERENCE_SPEC, AIDecisionProvider  # noqa: E402
from core.knowledge_library import load_library  # noqa: E402
from core.knowledge_loop import KnowledgeLoopTransport  # noqa: E402
from core.market_tools import MarketView  # noqa: E402
from core.test_ai_decision_provider import _envelope, _valid_ai_payload  # noqa: E402
import perception_pilot_score as S  # noqa: E402

N_DECISIONS, CAP_USD, SEED = 20, 0.25, 20261209


STRATA = (("positive", 7), ("negative", 7), ("ambiguous", 6))      # 20 cases


def features(view):
    """Deterministic ground truth at the cutoff, computed from the engine and the shapes op (never from a model)."""
    st = {FR: view.op_structure({"frame": f})["result"].get("state") for FR, f in (("1d", 1440), ("60m", 60)) if len(view.bars(f)) >= 3}
    sh = view.op_shapes({"frame": 60, "n": 12, "limit": 12, "lookahead": 3}) if len(view.bars(60)) >= 10 else {"candles": []}
    kinds = [(c["candle"], x["kind"], x["completion"].get("state")) for c in sh["candles"] for x in c["shapes"] if x["kind"] in ("pin_bar", "shooting_star", "engulf_bull", "engulf_bear", "doji")]
    near = view.op_nearby({"frame": 60}) if len(view.bars(60)) >= 10 else {}
    return {"structure": st, "shapes_60m_last12": kinds, "has_decisive_pattern": any(k[2] in ("confirmed",) for k in kinds),
            "has_pending_pattern": any(k[2] in ("pending", "pending_or_holding") for k in kinds), "has_any_pattern": any(k[2] in ("confirmed", "pending", "pending_or_holding") for k in kinds)}


def stratum(f):
    s1d, s60 = f["structure"].get("1d"), f["structure"].get("60m")
    if f["has_decisive_pattern"] and s60 in ("ESTABLISHED_UP", "ESTABLISHED_DOWN", "CORRECTIVE_IN_UPTREND"):
        return "positive"
    if not f["has_any_pattern"] and s60 != "ESTABLISHED_UP" and s60 != "ESTABLISHED_DOWN":      # no confirmed or pending pattern and no established 60m trend: nothing supports a call
        return "negative"
    if f["has_pending_pattern"] or (s60 and s1d and s60 != s1d and "UNDETERMINED" not in (s60, s1d)):
        return "ambiguous"
    return None


def preselect():
    """Candidate cutoffs over all symbols at 8 fractions; each is labelled positive, negative or ambiguous from engine facts; the seed picks 7/7/6 (fewer if a stratum is short)."""
    mk = A.markets(23)
    pools = {name: [] for name, _ in STRATA}
    for s in sorted(mk):
        m = mk[s]
        for fr in (0.22, 0.27, 0.31, 0.36, 0.41, 0.46, 0.51, 0.56, 0.61, 0.66, 0.71, 0.76, 0.81, 0.86, 0.9, 0.94):
            cut = m.ltf_bars[int(len(m.ltf_bars) * fr)]["end"]
            f = features(MarketView(m.causal_frames(cut), s, cut))
            name = stratum(f)
            if name:
                pools[name].append((s, fr, f))
    picks = []
    for name, k in STRATA:
        pool = sorted(pools[name], key=lambda x: (x[0], x[1]))
        random.Random(SEED).shuffle(pool)
        picks += [dict(symbol=s, fraction=fr, stratum=name, truth=f) for s, fr, f in pool[:k]]
    return mk, picks


def plan(extra=None):
    pr = PROPOSED_INFERENCE_SPEC["pricing_usd_per_1m"]
    call = round(PERCEPTION_MAX_INPUT_TOKENS / 1e6 * pr["input_cache_miss"] + PROPOSED_INFERENCE_SPEC["max_output_tokens_per_request"] / 1e6 * pr["output"], 5)
    return {"decisions": N_DECISIONS, "hard_cap_usd": CAP_USD, "input_bound_tokens": PERCEPTION_MAX_INPUT_TOKENS, "worst_case_per_call_usd": call,
            "max_calls_under_cap_at_worst_case": int(CAP_USD // call), "single_round_total_worst_case_usd": round(call * N_DECISIONS, 4),
            "spare_calls_for_extra_rounds_and_retries_at_worst_case": int(CAP_USD // call) - N_DECISIONS,
            "rates_note": "ledger rates 0.30 and 1.20 USD per 1M tokens are a conservative upper bound; the reservation ledger refuses a call that could exceed the cap, so the cap includes every retry and extra round", **(extra or {})}


def dry_run():
    mk, picks = preselect()
    lib = load_library(A.LIB)
    scored = []
    for pk in picks:
        s, f = pk["symbol"], pk["fraction"]
        m = mk[s]
        cut = m.ltf_bars[int(len(m.ltf_bars) * f)]["end"]
        fr = m.causal_frames(cut)
        t = A.Seq([_envelope(_valid_ai_payload("NO_TRADE"))])
        prov = AIDecisionProvider(transport=KnowledgeLoopTransport(t, lib, max_rounds=1, allow_unmetered_rounds=True), allow_network=True, max_budget_usd=CAP_USD,
                                  knowledge_library=lib, perception=True)
        A.decide(prov, s, m, cut)
        v = MarketView(fr, s, cut)
        scored.append(S.score_decision(v, _valid_ai_payload("NO_TRADE"), []))
    return {"mode": "dry-run (scripted transport, no network, 0 USD)", "plan": plan(), "cases": [{"symbol": p["symbol"], "fraction": p["fraction"], "stratum": p["stratum"], "truth": p["truth"]} for p in picks], "strata_counts": {n: sum(p["stratum"] == n for p in picks) for n, _ in STRATA}, "scored_summary_of_scripted_answers": S.summarize(scored)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args()
    if a.live or not a.dry_run:
        raise SystemExit("NOT AUTHORIZED: the live pilot needs independent verification of TL-ISSUE-002 and the owner's explicit authorization. Nothing was called.")
    print(json.dumps(dry_run(), ensure_ascii=False, indent=1))
