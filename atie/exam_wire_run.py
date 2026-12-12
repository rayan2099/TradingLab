"""TL-INT-48 candidate assembly for the wire contract: builds the frozen description of the candidate (hashes, limits, the isolated teaching-only view) and a factory of per-alias sessions. NO transport and NO
administration live here: the examiner drives the exchange through local callbacks (atie.exam_wire.AdapterSession methods). `--self-check` is offline and reads local files only; it never calls a model.
Nothing in this module is authorized to administer anything."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "runtime"))
from atie import exam_wire as W  # noqa: E402
from atie.config import ATIEConfig  # noqa: E402

TEACHING_AUTHORITIES = ("AA_ORIGINAL",)          # PROPOSED default: Abu Abdullah's own verbatim words only; the owner or examiner decides whether other authorities belong in the frozen view
MAX_CALLS_METHOD, MAX_CALLS_COMPARISON = 8, 2
PER_ITEM_CALLS = MAX_CALLS_METHOD + MAX_CALLS_COMPARISON
ITEMS = 48


def sha_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def frozen_description(model_config: Path, view: Optional[W.TeachingView], allowed_rule_ids: Sequence[str] = ()) -> Dict[str, Any]:
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    cfgm = json.loads(Path(model_config).read_text())
    pr = cfgm["pricing_usd_per_1m"]
    cx = ATIEConfig().context
    per_call = cx.max_input_tokens_per_call / 1e6 * pr["input_cache_miss"] + cx.max_output_tokens / 1e6 * pr["output"]
    return {"schema": "tl_int_48.wire_candidate_freeze.v1", "git_head": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "dirty_tracked": [l for l in git("status", "--porcelain").splitlines() if not l.startswith("??")], "wire_contract": "TL-INT-48 r2.0 Sonnet Adapter Implementation Kit v1.0",
            "kit_sha256sums_file_sha256": sha_file(W.KIT / "SHA256SUMS"), "adapter_sha256": {f: sha_file(ROOT / f) for f in ("atie/exam_wire.py", "atie/exam_wire_stub.py", "atie/exam_wire_run.py", "core/knowledge_loop.py", "atie/models.py", "atie/contract.py")},
            "model": {"name": cfgm["name"], "model": cfgm["model"], "base_url": cfgm["base_url"], "pricing_usd_per_1m": pr}, "settings": {"max_output_tokens": cx.max_output_tokens, "input_bound_per_call": cx.max_input_tokens_per_call, "provider_token_safety": cx.provider_token_safety,
                                                                                                                       "result_token_cap": 6000, "max_calls_method": MAX_CALLS_METHOD, "max_calls_comparison": MAX_CALLS_COMPARISON, "temperature": "provider default (unchanged from production)"},
            "system_wire_sha256": hashlib.sha256(W.SYSTEM_WIRE.encode()).hexdigest(), "system_comparison_sha256": hashlib.sha256(W.SYSTEM_COMPARISON.encode()).hexdigest(),
            "knowledge": {"allowed_authorities": list(TEACHING_AUTHORITIES), "view_digest": view.digest() if view else None, "units_in_view": sum(1 for u in view._lib.units if view.ok(u)) if view else None,
                          "native_semantics": "core.knowledge_loop.KnowledgeTools(original_first=True); search, fetch, provenance only; no all_authorities", "allowed_expansion_rule_ids": list(allowed_rule_ids)},
            "limits": {"items": ITEMS, "max_calls_per_item": PER_ITEM_CALLS, "max_calls_run": ITEMS * PER_ITEM_CALLS, "worst_case_usd_per_call": round(per_call, 6), "worst_case_usd_run": round(ITEMS * PER_ITEM_CALLS * per_call, 3)}}


class CandidateFactory:
    """One isolated session per alias. The examiner owns the channel, the market service and the lock; this factory only wires the production model client and the frozen teaching-only view."""

    def __init__(self, root: Path, model, view: W.TeachingView, expected_view_digest: str, *, market_service, allowed_rule_ids: Sequence[str] = (), schemas: Optional[W.Schemas] = None):
        self.root, self.model, self.view, self.digest = Path(root), model, view, expected_view_digest
        self.market, self.rules, self.schemas = market_service, tuple(allowed_rule_ids), schemas or W.Schemas()

    def session(self, alias: str) -> W.AdapterSession:
        return W.AdapterSession(self.root, alias, self.model, schemas=self.schemas, market_service=self.market, view=self.view, expected_view_digest=self.digest, allowed_rule_ids=self.rules,
                                max_calls=MAX_CALLS_METHOD)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--self-check", action="store_true", required=True)
    ap.add_argument("--model-config", default=str(ROOT / "atie" / "model_config_deepseek_flash.json"))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    from core.knowledge_library import load_library
    lib = load_library(Path.home() / "TradingLab_Data" / "knowledge_library")
    view = W.TeachingView(lib, TEACHING_AUTHORITIES)
    rec = frozen_description(Path(a.model_config), view)
    out = json.dumps(rec, indent=1)
    if a.out:
        Path(a.out).write_text(out)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
