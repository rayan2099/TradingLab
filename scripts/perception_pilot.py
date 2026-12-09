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


def preselect():
    mk = A.markets(23)
    pool = [(s, f) for s in sorted(mk) for f in (0.3, 0.55, 0.8)]
    random.Random(SEED).shuffle(pool)
    return mk, sorted(pool[:N_DECISIONS])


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
    for s, f in picks:
        m = mk[s]
        cut = m.ltf_bars[int(len(m.ltf_bars) * f)]["end"]
        fr = m.causal_frames(cut)
        t = A.Seq([_envelope(_valid_ai_payload("NO_TRADE"))])
        prov = AIDecisionProvider(transport=KnowledgeLoopTransport(t, lib, max_rounds=1, allow_unmetered_rounds=True), allow_network=True, max_budget_usd=CAP_USD,
                                  knowledge_library=lib, perception=True)
        A.decide(prov, s, m, cut)
        v = MarketView(fr, s, cut)
        scored.append(S.score_decision(v, _valid_ai_payload("NO_TRADE"), []))
    return {"mode": "dry-run (scripted transport, no network, 0 USD)", "plan": plan(), "cases": [{"symbol": s, "fraction": f} for s, f in picks], "scored_summary_of_scripted_answers": S.summarize(scored)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args()
    if a.live or not a.dry_run:
        raise SystemExit("NOT AUTHORIZED: the live pilot needs independent verification of TL-ISSUE-002 and the owner's explicit authorization. Nothing was called.")
    print(json.dumps(dry_run(), ensure_ascii=False, indent=1))
