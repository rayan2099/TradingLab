"""Capability-bound administration authorization for TL-INT-48.

Two roles, kept apart:
- the CANDIDATE RUNTIME (this adapter) holds only a VERIFIER: it can check that a grant is genuine and bound to this build, view, run, alias and caps. It holds no credentials, no ledger and no provider access.
- the TRUSTED BROKER holds the signing authority's public side for redemption, the persistent run-wide ledger and the provider client factory. A model handle exists only after a grant has been redeemed.

A grant (a signed JSON object) binds: run_id, mode, the aliases it admits, the adapter BUILD id, the view's projection commitment, the caps (calls, USD) and a validity window with a unique nonce. Mere strings are never
authority. This module ships an INERT mock signer and verifier (HMAC) for tests; the production verifier and signer belong to the examiner's broker and are injected through the same `verify(token) -> dict` surface.
Nothing here enables live mode."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
BUILD_FILES = ("atie/exam_wire.py", "atie/exam_wire_run.py", "atie/exam_authz.py", "core/knowledge_loop.py", "core/knowledge_library.py")
RUN_MAX_CALLS = 480
RUN_USD_CEILING = 7.00


class AuthzError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def build_id() -> str:
    """sha256 over the hashes of the adapter's own files: a grant bound to another build is refused."""
    h = hashlib.sha256()
    for f in BUILD_FILES:
        p = ROOT / f
        h.update(f.encode() + b"\0" + (hashlib.sha256(p.read_bytes()).digest() if p.exists() else b"missing") + b"\0")
    return h.hexdigest()


def canonical(obj: Dict[str, Any]) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class MockSigner:
    """INERT test signer (HMAC-SHA256). Never used in release."""

    def __init__(self, key: bytes = b"inert-mock-key-not-a-secret"):
        self.key = key

    def sign(self, grant: Dict[str, Any]) -> bytes:
        return json.dumps({"grant": grant, "sig": hmac.new(self.key, canonical(grant), hashlib.sha256).hexdigest()}, sort_keys=True).encode()


class MockVerifier:
    def __init__(self, key: bytes = b"inert-mock-key-not-a-secret"):
        self.key = key

    def verify(self, token: bytes) -> Dict[str, Any]:
        try:
            t = json.loads(token)
            grant, sig = t["grant"], t["sig"]
        except Exception:
            raise AuthzError("malformed")
        if not hmac.compare_digest(sig, hmac.new(self.key, canonical(grant), hashlib.sha256).hexdigest()):
            raise AuthzError("forged")
        return grant


def check_grant(token: Optional[bytes], verifier, *, now: float, build: str, view_commitment: str, alias: Optional[str] = None, run_id: Optional[str] = None,
                caps: Sequence[float] = (RUN_MAX_CALLS, RUN_USD_CEILING)) -> Dict[str, Any]:
    """Deny unless every binding holds. Raises AuthzError with the reason; there is no partial acceptance."""
    if not token:
        raise AuthzError("missing")
    g = verifier.verify(token)
    for k in ("run_id", "mode", "aliases", "build", "view_commitment", "caps", "not_before", "expires", "nonce", "grant_id"):
        if k not in g:
            raise AuthzError(f"incomplete:{k}")
    if g["mode"] not in ("dummy", "authorized"):
        raise AuthzError("mode")
    if not (g["not_before"] <= now < g["expires"]):
        raise AuthzError("expired" if now >= g["expires"] else "not_yet_valid")
    if g["build"] != build:
        raise AuthzError("wrong_build")
    if g["view_commitment"] != view_commitment:
        raise AuthzError("changed_view")
    if (g["caps"].get("max_calls"), g["caps"].get("usd_ceiling")) != (caps[0], caps[1]):
        raise AuthzError("wrong_caps")
    if alias is not None and alias not in g["aliases"]:
        raise AuthzError("wrong_alias")
    if run_id is not None and g["run_id"] != run_id:
        raise AuthzError("wrong_run")
    return g


class _BoundModel:
    """What a session gets: complete() for ONE alias, forwarded to the broker's run handle."""
    paid = True
    broker_bound = True
    synthetic_only = False

    def __init__(self, handle: "RunHandle", alias: str):
        self.handle, self.alias, self.name = handle, alias, "broker-bound"
        self.tag = None
        self.transcript_path = None

    def complete(self, messages, max_output_tokens):
        return self.handle.complete(self.alias, messages, max_output_tokens)

    @property
    def calls(self):
        return self.handle.calls_for(self.alias)

    @property
    def halted(self):
        return self.handle.model.halted

    def remaining_calls(self):
        return self.handle.model.remaining_calls()

    def close(self):
        return None


class RunHandle:
    """Issued by the broker to a verified, redeemed grant. Binds the run, the admitted aliases and the one run-wide ledger."""
    broker_bound = True

    def __init__(self, broker: "Broker", grant: Dict[str, Any], model):
        self.broker, self.grant, self.model = broker, grant, model
        self.run_id, self.mode, self.aliases = grant["run_id"], grant["mode"], tuple(grant["aliases"])
        self._calls: Dict[str, int] = {}
        self._lock = threading.Lock()

    def model_for(self, alias: str) -> _BoundModel:
        if alias not in self.aliases:
            raise AuthzError("wrong_alias")
        return _BoundModel(self, alias)

    def calls_for(self, alias: str) -> int:
        return self._calls.get(alias, 0)

    def complete(self, alias: str, messages, max_output_tokens):
        if alias not in self.aliases:
            raise AuthzError("wrong_alias")
        with self._lock:
            self._calls[alias] = self._calls.get(alias, 0) + 1
        return self.model.complete(messages, max_output_tokens)


class Broker:
    """TRUSTED, separate from the candidate runtime (in tests an inert in-process mock). Owns the persistent run-wide ledger, the replay store and the provider client FACTORY: the factory is not called, and the
    ledger not bound, until a grant has passed every check, so a denial makes zero provider requests."""

    def __init__(self, state_dir: Path, verifier, provider_factory: Callable[[], Any], *, now: Callable[[], float], pricing: Dict[str, float], build: str, max_calls: int = RUN_MAX_CALLS,
                 usd_ceiling: float = RUN_USD_CEILING, one_max_call_usd: float = 0.014215, input_bound: int = 31000, safety: float = 1.10):
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.verifier, self.provider_factory, self.now, self.pricing, self.build = verifier, provider_factory, now, pricing, build
        self.max_calls, self.usd_ceiling, self.one_max, self.input_bound, self.safety = max_calls, usd_ceiling, one_max_call_usd, input_bound, safety
        self.ledger_path = self.dir / "run_ledger.json"
        self.denials: list = []

    def _deny(self, reason: str):
        self.denials.append(reason)
        raise AuthzError(reason)

    def _model(self, grant: Dict[str, Any]):
        from atie.models import BudgetedModel
        from core.ai_decision_provider import BudgetReservationLedger
        return BudgetedModel(self.provider_factory(), ledger=BudgetReservationLedger(self.ledger_path), auth_id=grant["grant_id"], cap_usd=round(self.usd_ceiling - self.one_max, 6), max_calls=self.max_calls,
                             pricing=self.pricing, safety=self.safety, input_bound=self.input_bound)

    def _check(self, token, view_commitment, alias=None):
        try:
            return check_grant(token, self.verifier, now=self.now(), build=self.build, view_commitment=view_commitment, alias=alias, caps=(self.max_calls, self.usd_ceiling))
        except AuthzError as e:
            self._deny(e.reason)

    def redeem(self, token: bytes, *, view_commitment: str) -> RunHandle:
        """First consumer wins: the run record is created with O_EXCL; a second redemption of the same grant (a replay or a racing consumer) is denied."""
        g = self._check(token, view_commitment)
        rec = self.dir / f"redeemed_{hashlib.sha256(g['nonce'].encode()).hexdigest()[:16]}.json"
        try:
            fd = os.open(rec, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
        except FileExistsError:
            self._deny("replayed")
        with os.fdopen(fd, "wb") as fh:
            fh.write(canonical({"run_id": g["run_id"], "grant_id": g["grant_id"], "grant_sha256": hashlib.sha256(canonical(g)).hexdigest()}))
            fh.flush()
            os.fsync(fh.fileno())
        return RunHandle(self, g, self._model(g))

    def resume(self, token: bytes, *, view_commitment: str, alias: Optional[str] = None) -> RunHandle:
        """Recovery of the SAME bound run after a restart: needs the identical grant (already redeemed, same run), still valid, with the same bindings; never a different run."""
        g = self._check(token, view_commitment, alias)
        rec = self.dir / f"redeemed_{hashlib.sha256(g['nonce'].encode()).hexdigest()[:16]}.json"
        if not rec.exists():
            self._deny("never_redeemed")
        if json.loads(rec.read_bytes())["grant_sha256"] != hashlib.sha256(canonical(g)).hexdigest():
            self._deny("different_grant")
        return RunHandle(self, g, self._model(g))
