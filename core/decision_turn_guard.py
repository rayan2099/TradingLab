"""Host-side lifecycle guard for new Role B decisions (contract v2 only).

One place where a new decision becomes usable. A submission is accepted only when all of these hold:
the turn was opened by the host, it is not fenced, it has not been consumed, the invocation finished
`ok`/`completed`, the host clock is within the deadline, and the snapshot passes
`validate_and_gate_ai_response(..., require_contract_v2=True)`. Everything else fails closed.

State lives under `<pilot_root>/host_state/`, outside the Role B writable tree, and survives restarts.
A turn that was opened but never closed (host killed mid-turn) is fenced when the guard starts again.

Limits, stated plainly: fencing does NOT cancel model inference and does NOT enforce token ceilings.
It only guarantees that a late, interrupted, duplicate or stale submission can never be accepted.
An accepted outcome is a gated decision, never a PTDP permit; `paper.Account.open_long` still needs one.
Legacy semantics remain available only to the frozen pilot runners for historical reproducibility.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.ai_decision_provider import validate_and_gate_ai_response


def _safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in str(name)) or "_"


def _write_exclusive(path: Path, data: Dict[str, Any]) -> bool:
    """Create `path` once. Returns False if it already exists (atomic across processes)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.flush()
        os.fsync(fh.fileno())
    return True


@dataclass
class GuardOutcome:
    case_id: str
    accepted: bool
    gated_decision: Optional[str]
    reasons: List[str] = field(default_factory=list)
    submission_sha256: Optional[str] = None
    report: Any = None

    @property
    def enter_candidate(self) -> bool:
        """True only for an accepted, gated ENTER. Still requires a PTDP permit downstream."""
        return self.accepted and self.gated_decision == "ENTER"


class DecisionTurnGuard:
    def __init__(self, host_state_dir: Path, run_id: str, *, clock: Callable[[], float] = time.time) -> None:
        self.dir = Path(host_state_dir) / "decision_turns" / _safe(run_id)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.recovered: List[str] = self._recover()

    # ---- paths -------------------------------------------------------------
    def _p(self, case_id: str, kind: str) -> Path:
        return self.dir / f"{_safe(case_id)}.{kind}.json"

    def _read(self, case_id: str, kind: str) -> Optional[Dict[str, Any]]:
        p = self._p(case_id, kind)
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    def _recover(self) -> List[str]:
        fenced = []
        for op in sorted(self.dir.glob("*.open.json")):
            cid = json.loads(op.read_text(encoding="utf-8"))["case_id"]
            if self._read(cid, "closed") is None:
                self.fence(cid, "host_restart_unterminated_turn")
                fenced.append(cid)
        return fenced

    # ---- lifecycle ---------------------------------------------------------
    def open_turn(self, case_id: str, cutoff_ms: int, timeout_s: float, submission_path: Path) -> Dict[str, Any]:
        submission_path = Path(submission_path)
        if self._p(case_id, "open").exists():
            raise RuntimeError(f"duplicate turn refused: {case_id!r} was already opened in this run")
        if submission_path.exists():
            raise RuntimeError(f"stale submission file present before the turn opened: {submission_path.name}")
        now = self.clock()
        turn = {
            "case_id": case_id,
            "turn_id": secrets.token_hex(8),
            "cutoff_ms": int(cutoff_ms),
            "opened_at": now,
            "deadline": now + float(timeout_s),
            "submission_path": str(submission_path),
            "contract": "v2_polarity",
        }
        if not _write_exclusive(self._p(case_id, "open"), turn):
            raise RuntimeError(f"duplicate turn refused: {case_id!r}")
        return turn

    def fence(self, case_id: str, reason: str) -> Dict[str, Any]:
        """Permanently invalidate a turn. Idempotent; never overrides an accepted closure."""
        marker = {"case_id": case_id, "reason": reason, "fenced_at": self.clock()}
        _write_exclusive(self._p(case_id, "fence"), marker)
        _write_exclusive(self._p(case_id, "closed"), {"case_id": case_id, "outcome": "fenced", "reason": reason})
        return self._read(case_id, "fence") or marker

    def is_fenced(self, case_id: str) -> bool:
        return self._p(case_id, "fence").exists()

    def lifecycle_callback(self, case_id: str) -> Callable[[str], None]:
        """Pass as `RoleBController.invoke_once(on_finish_or_timeout=...)`: fences on timeout."""
        def _cb(event: str) -> None:
            if event != "completed":
                self.fence(case_id, f"invocation_{event}")
        return _cb

    def run_turn(self, case_id: str, invoke: Callable[[Callable[[str], None]], Dict[str, Any]]) -> Dict[str, Any]:
        """Call `invoke(callback)`; any exception or interrupt fences the turn before propagating."""
        try:
            return invoke(self.lifecycle_callback(case_id))
        except BaseException as exc:
            self.fence(case_id, f"invocation_interrupted:{type(exc).__name__}")
            raise

    def accept(
        self,
        case_id: str,
        invocation: Dict[str, Any],
        blinded_payload: Dict[str, Any],
        deterministic_obs: Any,
        host_facts: Optional[Dict[str, Any]] = None,
    ) -> GuardOutcome:
        """Validate the snapshot under contract v2. `host_facts` are the host-only structural trend
        facts (`core.structural_trend.build_host_structural_facts`); without them every trend claim
        fails entailment, so the response can never be usable as ENTER."""
        def reject(reason: str, *, fence: bool = True) -> GuardOutcome:
            if fence:
                self.fence(case_id, reason)
            return GuardOutcome(case_id, False, None, [reason])

        try:
            turn = self._read(case_id, "open")
            if turn is None:
                return reject("turn_never_opened", fence=False)
            if self.is_fenced(case_id):
                return reject(f"fenced:{(self._read(case_id, 'fence') or {}).get('reason')}", fence=False)
            if self._read(case_id, "closed") is not None:
                return reject("duplicate_submission_already_consumed", fence=False)
            if not (invocation.get("ok") is True and invocation.get("status") == "completed"):
                return reject(f"invocation_not_ok:{invocation.get('status')}")
            if self.clock() > float(turn["deadline"]):
                return reject("late_after_deadline")
            sub = Path(turn["submission_path"])
            if not sub.is_file():
                return reject("no_submission_file")
            raw = sub.read_bytes()  # read exactly once; validate this snapshot, not the live file
            sha = hashlib.sha256(raw).hexdigest()
            snap = self.dir / f"{_safe(case_id)}.submission.{sha[:16]}.json"
            if not snap.exists():
                snap.write_bytes(raw)
            if int(blinded_payload.get("cutoff_ms", turn["cutoff_ms"])) != int(turn["cutoff_ms"]):
                return reject("cutoff_mismatch_between_turn_and_payload")
            env = json.dumps(
                {"model": "role_b", "choices": [{"finish_reason": "stop", "message": {"content": raw.decode("utf-8")}}]},
                ensure_ascii=False,
            )
            res, rep = validate_and_gate_ai_response(env, blinded_payload, deterministic_obs, require_contract_v2=True, host_facts=host_facts)
            if self.clock() > float(turn["deadline"]):
                return reject("late_after_deadline")
            closure = {
                "case_id": case_id,
                "turn_id": turn["turn_id"],
                "outcome": "accepted",
                "submission_sha256": sha,
                "raw_decision": rep.raw_decision,
                "gated_decision": res.decision,
                "valid_schema": rep.valid_schema,
                "entailment": rep.entailment_overall,
                "errors": list(rep.errors),
            }
            if not _write_exclusive(self._p(case_id, "closed"), closure):
                return reject("duplicate_submission_already_consumed", fence=False)
            reasons = list(rep.errors)
            # A schema-invalid or non-entailed response is recorded but never usable as ENTER.
            usable = rep.valid_schema and rep.entailment_overall == "pass"
            decision = res.decision if usable else ("ABSTAIN" if res.decision == "ENTER" else res.decision)
            return GuardOutcome(case_id, True, decision, reasons, sha, rep)
        except Exception as exc:  # noqa: BLE001 - fail closed on anything unexpected
            return reject(f"guard_error:{type(exc).__name__}:{exc}")


# ---- multi-step file exchange ------------------------------------------------
def run_guarded_exchange_turn(
    host: Any,
    step_cutoff: int,
    invoke: Callable[[Callable[[str], None]], Dict[str, Any]],
    *,
    final_round: bool = True,
) -> Dict[str, Any]:
    """Run one exchange round with fence-on-failure semantics.

    The host must be built with `durable_request_ledger=True` (duplicates refused across restarts).
    Non-ok outcome: fence first, then drain (late files are refused and acked as errors).
    Ok outcome: drain first; on the final round, a step that did not finish is fenced so it cannot be
    revived later. A non-final round (e.g. one that only requests charts) leaves the step open.
    An open marker is persisted so a host killed mid-turn fences this cutoff on restart
    (`ReplayFileExchangeHost.__init__`).
    """
    if getattr(host, "request_ledger_dir", None) is None:
        raise ValueError("guarded exchange turns require ReplayFileExchangeHost(durable_request_ledger=True)")
    open_marker = host.fence_dir / f"{int(step_cutoff)}.open.json"
    host.fence_dir.mkdir(parents=True, exist_ok=True)
    if int(step_cutoff) in host.fenced_cutoffs:
        raise RuntimeError(f"cutoff_ms={step_cutoff} is fenced; no further rounds")
    _write_exclusive(open_marker, {"cutoff_ms": int(step_cutoff), "step_index": host.step_index})

    def _cb(event: str) -> None:
        if event != "completed":
            host.fence_current_step(f"invocation_{event}")

    try:
        inv = invoke(_cb)
    except BaseException as exc:
        host.fence_current_step(f"invocation_interrupted:{type(exc).__name__}")
        host.drain_pending_requests()
        open_marker.unlink(missing_ok=True)
        raise
    ok = inv.get("ok") is True and inv.get("status") == "completed"
    if not ok:
        host.fence_current_step(f"invocation_not_ok:{inv.get('status')}")
        drained = host.drain_pending_requests()
    else:
        drained = host.drain_pending_requests()
        if final_round and host.lab.agent_cutoff != step_cutoff:
            host.fence_current_step("step_not_finished")
    open_marker.unlink(missing_ok=True)
    return {"invocation": inv, "ok": ok, "drained": drained, "finished": host.lab.agent_cutoff == step_cutoff}
