"""TL-ISSUE-002 pilot scorer (offline, no network). Scores whether a model response USED the perception information and whether what it
cites is TRUE, not merely whether the information reached the request. Deterministic checks only; judging the methodological
interpretation is left to the independent verifier and the owner (this script never decides that an interpretation is right)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "runtime"), str(ROOT / "practice")]

from core.market_tools import FRAME_NAME, MarketView  # noqa: E402

ID_RE = re.compile(r"\b(1d:\d{4}-\d{2}-\d{2}|(?:5|15|60)m:\d{4}-\d{2}-\d{2}T\d{2}:\d{2})\b")
NUM_RE = re.compile(r"(?<![\w.:-])(\d+\.\d{1,4})(?![\w:-])")
FRAME_OF = {"1d": 1440, "60m": 60, "15m": 15, "5m": 5}


def texts(node: Any) -> List[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [t for v in node.values() for t in texts(v)]
    if isinstance(node, list):
        return [t for v in node for t in texts(v)]
    return []


def candle(view: MarketView, cid: str):
    f = FRAME_OF[cid.split(":")[0]]
    for b in view.bars(f):
        if view.cid(b, f) == cid:
            return b
    return None


def score_decision(view: MarketView, decision: Dict[str, Any], request_log: List[Dict[str, Any]]) -> Dict[str, Any]:
    """`view` is the MarketView at the decision cutoff; `request_log` the knowledge_requests the model made (op dicts)."""
    all_text = " \n".join(texts(decision))
    ids = sorted(set(ID_RE.findall(all_text)))
    exist, missing = [], []
    for cid in ids:
        (exist if candle(view, cid) else missing).append(cid)
    numbers_matched = numbers_unverified = 0
    for sent in re.split(r"(?<!\d)\.(?!\d)|[\n؟!؛]", all_text):
        cited = [candle(view, c) for c in ID_RE.findall(sent)]
        cited = [b for b in cited if b]
        if not cited:
            continue
        ohlc = {round(b[k], 2) for b in cited for k in ("o", "h", "l", "c")}
        for x in NUM_RE.findall(sent):
            if round(float(x), 2) in ohlc:
                numbers_matched += 1
            else:
                numbers_unverified += 1
    sections = set(view.sections())
    named_sections = sorted(n for n in sections if n in all_text)
    ops_used = sorted({str(r.get("op")) for r in request_log})
    labels = {f"structure.{FRAME_NAME[f]}": view.op_structure({"frame": f})["result"].get("state") for f in (1440, 60) if len(view.bars(f)) >= 3}
    return {"candle_ids_cited": len(ids), "candle_ids_existing_at_cutoff": len(exist), "candle_ids_missing_or_future": missing,
            "numbers_in_cited_sentences_matching_a_cited_candle": numbers_matched, "numbers_in_cited_sentences_not_matching": numbers_unverified,
            "sections_named": named_sections, "market_ops_requested": ops_used, "request_count": len(request_log),
            "structure_labels_at_cutoff": labels,
            "uses_perception": bool(ids or named_sections or ops_used),
            "note": "deterministic fact checks only; whether the interpretation follows the methodology is judged by the independent verifier"}


def summarize(scored: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(scored)
    return {"decisions": n, "decisions_using_perception": sum(s["uses_perception"] for s in scored),
            "decisions_with_a_false_candle_reference": sum(bool(s["candle_ids_missing_or_future"]) for s in scored),
            "decisions_requesting_market_ops": sum(bool(s["market_ops_requested"]) for s in scored),
            "numbers_matching": sum(s["numbers_in_cited_sentences_matching_a_cited_candle"] for s in scored),
            "numbers_not_matching": sum(s["numbers_in_cited_sentences_not_matching"] for s in scored)}
