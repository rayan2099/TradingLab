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
            "knowledge": {"authority_composition": view.authority_composition() if view else None, "view_digest": view.digest() if view else None, "projection_commitment": view.commitment() if view else None, "units_in_view": len(view.units) if view else None,
                          "native_semantics": "core.knowledge_loop.KnowledgeTools(original_first=True); search, fetch, provenance only; no all_authorities", "allowed_expansion_rule_ids_count": len(list(allowed_rule_ids))},
            "limits": {"items": ITEMS, "max_calls_per_item": PER_ITEM_CALLS, "max_calls_run": ITEMS * PER_ITEM_CALLS, "worst_case_usd_per_call": round(per_call, 6), "worst_case_usd_run": round(ITEMS * PER_ITEM_CALLS * per_call, 3)}}


class OfflineBudgetedModel:
    """Inference-disabled stand-in with the surface of BudgetedModel: it can only return canned text from a script; it never constructs a client or touches a ledger. `synthetic_only` marks it for the dummy
    binder (the marker is not a sandbox)."""
    synthetic_only = True
    paid = False

    def __init__(self, script, name: str = "offline-script"):
        self.script, self.name = script, name
        self.calls = self.failures = 0
        self.spent_usd, self.halted, self.tag, self.transcript_path = 0.0, None, None, None
        self.log: list = []

    def complete(self, messages, max_output_tokens):
        from atie.models import Completion
        self.calls += 1
        text = self.script(messages, self.calls)
        self.log.append({"est_in": None, "usage": None})
        return Completion(text, None)

    def remaining_calls(self):
        return None

    def close(self):
        return None


class ZeroAuthorizationModel:
    """What a candidate has until the owner authorizes spending: any call is refused. Effective authorization: 0 calls, USD 0.00."""
    synthetic_only = False
    paid = False
    name = "zero-authorization"
    calls, failures, spent_usd, halted, tag, transcript_path = 0, 0, 0.0, "authorization is zero", None, None

    def complete(self, messages, max_output_tokens):
        from atie.models import BudgetBreach
        raise BudgetBreach("LEDGER_NOT_BOUND: effective authorization is zero (no owner authorization reference); no call was made")

    def remaining_calls(self):
        return 0

    def close(self):
        return None


class RunBudget:
    """ONE persistent run-wide ledger for the whole administration (all aliases share it): at most 480 calls and, proposed, USD 7.00 (the ledger cap is the ceiling minus one maximum call). It is NOT bound
    until `model()` is given an owner authorization reference and an authorization id: by default the effective authorization is zero."""
    MAX_CALLS = ITEMS * PER_ITEM_CALLS
    CEILING_USD = 7.00

    def __init__(self, ledger_path: Path, model_config: Path):
        self.ledger_path = Path(ledger_path)
        self.cfgm = json.loads(Path(model_config).read_text())
        cx = ATIEConfig().context
        pr = self.cfgm["pricing_usd_per_1m"]
        self.pricing, self.cx = pr, cx
        self.one_max_call = cx.max_input_tokens_per_call / 1e6 * pr["input_cache_miss"] + cx.max_output_tokens / 1e6 * pr["output"]
        self.ledger_cap = round(self.CEILING_USD - self.one_max_call, 6)

    def describe(self) -> Dict[str, Any]:
        st = json.loads(self.ledger_path.read_text()) if self.ledger_path.exists() else {}
        return {"ledger_path": str(self.ledger_path), "max_requests": self.MAX_CALLS, "usd_ceiling_proposed": self.CEILING_USD, "ledger_cap_used": self.ledger_cap, "worst_case_usd_per_call": round(self.one_max_call, 6),
                "authorization_bound": bool(st.get("active_authorization_id")), "effective_authorization_calls": 0 if not st.get("active_authorization_id") else self.MAX_CALLS,
                "effective_authorization_usd": 0.0 if not st.get("active_authorization_id") else self.CEILING_USD, "committed_usd": st.get("committed_usd", 0.0), "requests_committed": st.get("requests_committed", 0)}

    def model(self, client=None, *, owner_authorization_ref: Optional[str] = None, auth_id: Optional[str] = None):
        """Two non-empty strings are NOT authority: this never builds a paid model. Authority is a verified capability redeemed at the trusted broker (atie.exam_authz.Broker), which owns the ledger, the credentials
        and the provider access. Without one, the candidate holds only the zero-authorization model."""
        return ZeroAuthorizationModel()


def confine_market_service(svc) -> None:
    """The candidate runtime may receive ONLY a transport proxy: a callable taking raw request bytes. Never the examiner's service object, a path, a mapping or an object exposing stores or items."""
    import collections.abc as cabc
    bad_types = (str, bytes, Path, cabc.Mapping, list, tuple, set)
    exposed = [a for a in ("order", "item", "items", "bars", "store", "root", "path", "bank", "answers", "reference", "rubric") if hasattr(svc, a)]
    if svc is None or isinstance(svc, bad_types) or not callable(svc) or exposed:
        raise W.WireError("ISOLATION", f"market service must be a transport proxy (a callable on raw request bytes); got {type(svc).__name__} exposing {exposed}")


class CandidateFactory:
    """One isolated session per alias. The examiner owns the channel, the market service and the lock. The mode and the admitted aliases come ONLY from a verified capability (atie.exam_authz); without
    one the factory is dummy-only and accepts only synthetic or zero-authorization models. The view is verified (examiner digest AND projection commitment) at construction, before any session or model use.
    CandidateFactory(root, model, view, view_digest, market_service=market_rpc, expected_projection_commitment=...).session(alias)"""

    def __init__(self, root: Path, model, view: Optional[W.TeachingView], expected_view_digest: Optional[str], *, market_service, allowed_rule_ids: Sequence[str] = (), schemas: Optional[W.Schemas] = None,
                 audit_channel=None, evidence_sync=None, view_digest_convention: str = "native_v1", expected_projection_commitment: Optional[str] = None,
                 grant_token: Optional[bytes] = None, verifier=None, now=None, build: Optional[str] = None):
        from atie import exam_authz as Z
        confine_market_service(market_service)
        self.root, self.model, self.view, self.digest, self.commitment = Path(root), model, view, expected_view_digest, expected_projection_commitment
        self.market, self.rules, self.schemas = market_service, tuple(allowed_rule_ids), schemas or W.Schemas()
        self.audit, self.sync, self.convention = audit_channel, evidence_sync, view_digest_convention
        self.grant_token, self.verifier, self.now, self.build = grant_token, verifier, now, build or Z.build_id()
        self.mode, self.run_id, self.aliases = "dummy", None, None
        if view is not None:
            W.verify_view(view, expected_view_digest, view_digest_convention, expected_projection_commitment)       # drift is refused before any session or model use
        self._authorize(None)
        if self.mode == "dummy" and not (getattr(model, "synthetic_only", False) or isinstance(model, ZeroAuthorizationModel)):
            raise W.WireError("ISOLATION", "dummy mode accepts only a synthetic or zero-authorization model")

    def _authorize(self, alias: Optional[str]) -> None:
        """Mode comes only from a verified grant; recovery calls this again, so an expired, wrong-build, wrong-view or wrong-alias grant is refused there too."""
        from atie import exam_authz as Z
        if self.grant_token is None:
            self.mode, self.run_id, self.aliases = "dummy", None, None
            return
        if self.verifier is None or self.now is None:
            raise W.WireError("ISOLATION", "a grant needs a verifier and a clock")
        try:
            g = Z.check_grant(self.grant_token, self.verifier, now=self.now(), build=self.build, view_commitment=(self.view.commitment() if self.view is not None else ""), alias=alias,
                              caps=(Z.RUN_MAX_CALLS, Z.RUN_USD_CEILING))
        except Z.AuthzError as e:
            raise W.WireError("ISOLATION", f"authorization denied: {e.reason}")
        self.mode, self.run_id, self.aliases = g["mode"], g["run_id"], tuple(g["aliases"])
        if self.mode == "authorized" and not getattr(self.model, "broker_bound", False):
            raise W.WireError("ISOLATION", "an authorized mode needs a broker-bound run handle")

    def _model(self, alias: str):
        return self.model.model_for(alias) if hasattr(self.model, "model_for") else self.model

    def _kw(self) -> Dict[str, Any]:
        return dict(schemas=self.schemas, market_service=self.market, view=self.view, expected_view_digest=self.digest, view_digest_convention=self.convention,
                    expected_projection_commitment=self.commitment, allowed_rule_ids=self.rules, audit_channel=self.audit, evidence_sync=self.sync, max_calls=MAX_CALLS_METHOD,
                    mode=self.mode, bound_aliases=self.aliases, run_id=self.run_id)

    def session(self, alias: str) -> W.AdapterSession:
        self._authorize(alias)
        return W.AdapterSession(self.root, alias, self._model(alias), **self._kw())

    def recover(self, alias: str) -> W.AdapterSession:
        self._authorize(alias)                                                  # the same checks again: expiry, build, view, alias
        return W.AdapterSession.recover(self.root, alias, self._model(alias), **self._kw())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--self-check", action="store_true", required=True)
    ap.add_argument("--model-config", default=str(ROOT / "atie" / "model_config_deepseek_flash.json"))
    ap.add_argument("--out")
    ap.add_argument("--allowlist", help="examiner-approved unit ids (operator-run; the file is read locally, never printed)")
    ap.add_argument("--expansions", help="screened expansion rule ids (operator-run)")
    ap.add_argument("--convention", default="native_v1", choices=list(W.TeachingView.CONVENTIONS))
    a = ap.parse_args(argv)
    from core.knowledge_library import load_library
    lib = load_library(Path.home() / "TradingLab_Data" / "knowledge_library")
    if a.allowlist:
        from atie.exam_view_verify import read_ids
        ids = read_ids(Path(a.allowlist))
    else:
        ids = None
    rules = __import__("atie.exam_view_verify", fromlist=["read_ids"]).read_ids(Path(a.expansions)) if a.expansions else []
    view = W.TeachingView(lib, TEACHING_AUTHORITIES, allowed_unit_ids=ids, screened_rule_ids=rules)           # fails closed on a missing id, an unknown expansion, an empty view
    rec = frozen_description(Path(a.model_config), view, rules)
    rec["knowledge"]["digest_convention"] = a.convention
    rec["knowledge"]["view_digest"] = view.digest(a.convention)
    rec["knowledge"]["all_digests"] = view.all_digests()
    rec["knowledge"]["allowed_expansion_ids_count"] = len(rules)
    rec["knowledge"]["snapshot"] = view.snapshot()
    rec["knowledge"]["production_library_units_sha256"] = sha_file(Path.home() / "TradingLab_Data" / "knowledge_library" / "units.jsonl")
    out = json.dumps(rec, indent=1)
    if a.out:
        Path(a.out).write_text(out)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
