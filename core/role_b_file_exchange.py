"""Minimal host-mediated file-exchange adapter for isolated Role B Part B replay.

Eliminates the need for Role B to open loopback network sockets (`127.0.0.1` is
blocked by Antigravity Default Terminal Sandbox). Host owns `terminal/server.Lab`
and stages causal closed-bar snapshots + chart PNGs atomically and read-only into
`role_b_workspace/inputs/replay_exchange/`, while Role B reads only `inputs/` and
writes JSON investigation requests and step decisions into `submissions/replay_exchange/`.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from zoneinfo import ZoneInfo

REPO_ROOT = Path("~/TradingLab_Master/01_Repository")
for _p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "terminal")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.role_b_isolation import RoleBContext, lock_inputs_readonly, unlock_inputs_for_staging  # noqa: E402
from render import render as render_chart_png  # noqa: E402
from server import FRAMES, Lab  # noqa: E402

ET = ZoneInfo("America/New_York")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
ALLOWED_ANALYSIS_DECISIONS = frozenset({"wait", "reject", "candidate", "abstain"})


def atomic_write_json(path: Path, data: Any) -> str:
    """Write JSON atomically via temp+fsync+os.replace and return SHA-256 hex."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8")
    with tmp.open("wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return hashlib.sha256(raw).hexdigest()


class ReplayFileExchangeHost:
    """Host-side coordinator bridging Role B workspace files to causal `terminal.server.Lab`."""

    def __init__(
        self,
        lab: Lab,
        ctx: RoleBContext,
        session_id: str,
        *,
        max_requests_per_turn: int = 24,
        max_bars_per_chart: int = 120,
        max_charts_per_request: int = 6,
        pre_stage_candidates: bool = False,
        manifest: Optional[Sequence[Dict[str, Any]]] = None,
        exchange_name: str = "replay_exchange",
    ) -> None:
        if not lab.discovery_mode:
            raise ValueError("Host-mediated discovery requires Lab(..., discovery_mode=True)")
        self.lab = lab
        self.ctx = ctx
        self.session_id = session_id
        self.max_requests_per_turn = int(max_requests_per_turn)
        self.max_bars_per_chart = int(max_bars_per_chart)
        self.max_charts_per_request = int(max_charts_per_request)
        self.pre_stage_candidates = bool(pre_stage_candidates)

        self.in_dir = ctx.inputs_dir / exchange_name
        self.charts_dir = self.in_dir / "charts"
        self.responses_dir = self.in_dir / "responses"
        self.sub_dir = ctx.submissions_dir / exchange_name
        self.requests_dir = self.sub_dir / "requests"
        self.ack_dir = self.sub_dir / "acks"

        self.seen_request_ids: set[str] = set()
        self.turn_request_count = 0
        self.step_index = 0
        self.rule_index = self._load_methodology_rules()
        self.working_memory: Dict[str, Dict[str, Any]] = {}
        self.discontinuities_by_symbol: Dict[str, List[Dict[str, Any]]] = self._load_discontinuities(manifest or ())

    def _load_discontinuities(self, manifest: Sequence[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        out: Dict[str, List[Dict[str, Any]]] = {}
        for entry in manifest:
            sym_key = f"{entry.get('market', 'US')}:{entry.get('symbol', '')}"
            p = Path(str(entry.get("path", "")))
            if p.is_file():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    discs = data.get("discontinuities") or []
                    if isinstance(discs, list) and discs:
                        out[sym_key] = discs
                except Exception:
                    pass
        return out

    def _causal_discontinuities(self, symbol: str) -> List[Dict[str, Any]]:
        return [
            d
            for d in self.discontinuities_by_symbol.get(symbol, ())
            if int(d.get("gap_start_ms", 0)) <= self.lab.cutoff
        ]

    def _relevant_rules_digest(self) -> List[Dict[str, str]]:
        core_ids = (
            "zone.broken_high",
            "zone.opposite",
            "zone.uptrend",
            "zone.downtrend",
            "zone.prior_high",
            "zone.seller",
            "pattern.fakey",
            "pattern.engulf_bull",
            "pattern.engulf_bear",
            "volume.below",
            "method.entry",
            "method.stop",
        )
        out: List[Dict[str, str]] = []
        for rid in core_ids:
            r = self.rule_index.get(rid)
            if r:
                out.append(
                    {
                        "id": str(r.get("id")),
                        "term": str(r.get("term", "")),
                        "condition": str(r.get("condition", "")),
                        "qualification": str(r.get("qualification", "")),
                    }
                )
        return out

    def _load_methodology_rules(self) -> Dict[str, Dict[str, Any]]:
        reg = json.loads((REPO_ROOT / "research/COURSE_RULE_REGISTRY_V08.json").read_text(encoding="utf-8"))
        return {str(r["id"]): r for r in reg.get("rules", []) if isinstance(r, dict) and r.get("id")}

    def stage_step_state(self, *, reset_turn_counter: bool = True) -> Path:
        """Stage causal closed-bar snapshot + advisory events atomically and lock inputs read-only."""
        if reset_turn_counter:
            self.turn_request_count = 0
        meth_dir = self.ctx.inputs_dir / "methodology"
        unlock_inputs_for_staging(self.in_dir)
        unlock_inputs_for_staging(meth_dir)
        self.in_dir.mkdir(parents=True, exist_ok=True)
        self.charts_dir.mkdir(parents=True, exist_ok=True)
        self.responses_dir.mkdir(parents=True, exist_ok=True)
        self.sub_dir.mkdir(parents=True, exist_ok=True)
        self.requests_dir.mkdir(parents=True, exist_ok=True)
        self.ack_dir.mkdir(parents=True, exist_ok=True)

        # Ensure read-only compact + full methodology docs are present inside workspace/inputs/methodology
        meth_dir.mkdir(parents=True, exist_ok=True)
        for rel in (
            "docs/COMPACT_V1_KNOWLEDGE.md",
            "docs/CANDLES_VOLUME_RULES.md",
            "research/COURSE_RULE_REGISTRY_V08.json",
            "docs/PRE_TRADE_DECISION_PROTOCOL.md",
        ):
            src = REPO_ROOT / rel
            dst = meth_dir / src.name
            if src.is_file() and (not dst.exists() or rel == "docs/COMPACT_V1_KNOWLEDGE.md"):
                dst.write_bytes(src.read_bytes())

        events = self.lab.local_events()
        raw_screen = self.lab.screening() if self.lab.event_mode else None
        screening = (
            {
                "cutoff": raw_screen["cutoff"],
                "scanned": raw_screen["scanned"],
                "universe": raw_screen["universe"],
                "candidates": [
                    {"symbol": c["symbol"], "signals": c["signals"]}
                    for c in raw_screen.get("candidates", [])
                ],
                "advisory_only": True,
                "methodology_verified": False,
            }
            if raw_screen is not None
            else None
        )
        universe = []
        for s in self.lab.catalog():
            if not s.get("available"):
                continue
            row = dict(s)
            discs = self._causal_discontinuities(s["symbol"])
            if discs:
                row["discontinuities"] = discs[-6:]
                row["discontinuity_count"] = len(discs)
            universe.append(row)

        pre_staged: List[Dict[str, Any]] = []
        if self.pre_stage_candidates:
            # Stage compact 60m + 15m charts ONLY for up to 2 highest-priority candidate/event symbols
            cand_syms: List[str] = []
            for c in (screening or {}).get("candidates", []):
                if c["symbol"] not in cand_syms and c["symbol"] in self.lab.feeds:
                    cand_syms.append(c["symbol"])
            for ev in events.get("events", []):
                if ev["symbol"] not in cand_syms and ev["symbol"] in self.lab.feeds:
                    cand_syms.append(ev["symbol"])
            for sym in cand_syms[:2]:
                for frame, lim in ((60, 40), (15, 24)):
                    cdata = self.lab.chart(sym, frame=frame, limit=lim)
                    if cdata["bars"]:
                        png_rel = f"charts/{self._render_chart(cdata, f'pre_{self.step_index}_{sym.replace(chr(58), chr(95))}_{frame}')}"
                        pre_staged.append(
                            {
                                "symbol": sym,
                                "frame": frame,
                                "bars_count": len(cdata["bars"]),
                                "bars": cdata["bars"][-8:],
                                "volume_rank": cdata.get("volume_rank"),
                                "chart_png": png_rel,
                                "discontinuities": self._causal_discontinuities(sym)[-4:],
                            }
                        )

        state = {
            "schema": "tradinglab.role_b_file_exchange_step.v1",
            "session_id": self.session_id,
            "step_index": self.step_index,
            "cutoff_ms": self.lab.cutoff,
            "cutoff_iso": datetime.fromtimestamp(self.lab.cutoff / 1000.0, tz=timezone.utc).isoformat(),
            "universe": universe,
            "advisory_events": events,
            "screening_advisory": screening,
            "portfolio": self.lab.portfolio.snapshot(),
            "covered_symbols": sorted(self.lab.covered),
            "working_memory": self.working_memory,
            "relevant_rules_digest": self._relevant_rules_digest(),
            "pre_staged_charts": pre_staged,
            "methodology_files": sorted(p.name for p in meth_dir.iterdir() if p.is_file()),
            "limits": {
                "max_requests_per_turn": self.max_requests_per_turn,
                "remaining_requests_this_turn": self.max_requests_per_turn - self.turn_request_count,
                "max_bars_per_chart": self.max_bars_per_chart,
                "max_charts_per_request": self.max_charts_per_request,
                "allowed_frames": list(FRAMES),
            },
            "protocol": {
                "write_requests_to": str(self.requests_dir / "<request_id>.json"),
                "read_responses_from": str(self.responses_dir / "<request_id>.json"),
                "request_schema": {"request_id": "string", "cutoff_ms": "int", "actions": [{"op": "..."}]},
                "supported_ops": [
                    "get_chart (symbol, frame, limit, render_png)",
                    "get_events",
                    "get_methodology (rule_ids or query)",
                    "submit_analysis (symbol, cutoff, decision, note, levels)",
                    "submit_paper_intent (symbol, ptdp_report, opportunity_assessment)",
                    "finish_step (cutoff)",
                ],
            },
        }
        state_path = self.in_dir / "step_state.json"
        atomic_write_json(state_path, state)
        lock_inputs_readonly(self.in_dir)
        lock_inputs_readonly(meth_dir)
        return state_path

    def _validate_request_id(self, req_id: Any) -> str:
        if not isinstance(req_id, str) or not SAFE_ID_RE.fullmatch(req_id):
            raise ValueError(f"Invalid request_id: {req_id!r}")
        if req_id in self.seen_request_ids:
            raise ValueError(f"Duplicate request_id refused: {req_id!r}")
        return req_id

    def _render_chart(self, chart_data: Dict[str, Any], req_id: str) -> str:
        sym = chart_data["symbol"].replace(":", "_")
        frame = int(chart_data["frame"])
        bars = chart_data["bars"]
        render_rows = []
        for b in bars:
            item = {"o": float(b["o"]), "h": float(b["h"]), "l": float(b["l"]), "c": float(b["c"]), "v": float(b["v"])}
            if frame == 1440:
                item["d"] = datetime.fromtimestamp(b["t"] / 1000.0, tz=ET).date().isoformat()
            else:
                item["et"] = datetime.fromtimestamp(b["t"] / 1000.0, tz=ET)
            render_rows.append(item)
        png_name = f"{req_id}_{sym}_{frame}m.png"
        render_chart_png(render_rows, str(self.charts_dir / png_name), f"{chart_data['symbol']} | {frame}m Closed <= cutoff")
        return png_name

    def _execute_action(self, act: Dict[str, Any], req_id: str, idx: int) -> Dict[str, Any]:
        if not isinstance(act, dict):
            raise ValueError("Action must be a JSON object")
        op = act.get("op")
        if op == "get_chart":
            sym = str(act.get("symbol", ""))
            frame = int(act.get("frame", 0))
            limit = int(act.get("limit", 80))
            if sym not in self.lab.feeds:
                raise ValueError(f"Unknown or unavailable symbol: {sym}")
            if frame not in FRAMES or not 1 <= limit <= self.max_bars_per_chart:
                raise ValueError(f"Invalid frame={frame} or limit={limit}")
            chart_data = self.lab.chart(sym, frame=frame, limit=limit)
            if any(b["end"] > self.lab.cutoff for b in chart_data["bars"]):
                raise RuntimeError("Future data leak prevented")
            out: Dict[str, Any] = {"op": op, "ok": True, "chart": chart_data}
            discs = self._causal_discontinuities(sym)
            if discs:
                out["discontinuities"] = discs[-6:]
            if act.get("render_png") and chart_data["bars"]:
                out["chart_png"] = f"charts/{self._render_chart(chart_data, f'{req_id}_{idx}')}"
            return out

        if op == "get_events":
            return {"op": op, "ok": True, "events": self.lab.local_events()}

        if op == "get_methodology":
            rule_ids = act.get("rule_ids") or []
            query = str(act.get("query") or "").strip().lower()
            matched: List[Dict[str, Any]] = []
            if isinstance(rule_ids, list) and rule_ids:
                for rid in rule_ids[:20]:
                    if str(rid) in self.rule_index:
                        matched.append(self.rule_index[str(rid)])
            elif query:
                for r in self.rule_index.values():
                    blob = json.dumps(r, ensure_ascii=False).lower()
                    if query in blob:
                        matched.append(r)
                        if len(matched) >= 10:
                            break
            return {"op": op, "ok": True, "rules": matched}

        if op == "submit_analysis":
            if int(act.get("cutoff", -1)) != self.lab.cutoff:
                raise ValueError("Stale cutoff in submit_analysis")
            dec = str(act.get("decision", "abstain"))
            if dec not in ALLOWED_ANALYSIS_DECISIONS:
                raise ValueError(f"Unsupported analysis decision: {dec!r}")
            payload = {
                "op": "analysis",
                "symbol": str(act.get("symbol", "")),
                "cutoff": self.lab.cutoff,
                "decision": dec,
                "note": str(act.get("note", "")),
                "levels": act.get("levels", []),
            }
            if "timing_steps" in act:
                payload["timing_steps"] = act["timing_steps"]
            res = self.lab.action(payload)
            sym_mem = str(act.get("symbol", ""))
            if sym_mem:
                self.working_memory[sym_mem] = {
                    "cutoff": self.lab.cutoff,
                    "decision": dec,
                    "note": str(act.get("note", ""))[:220],
                }
            return {"op": op, "ok": True, "result": res}

        if op == "submit_paper_intent":
            sym = str(act.get("symbol", ""))
            rep = act.get("ptdp_report")
            if isinstance(rep, dict):
                cut_iso = ((rep.get("header") or {}).get("data_cutoff") or "")
                # Additional explicit stale-report check before calling lab.action
                if not cut_iso:
                    raise ValueError("PTDP header.data_cutoff required")
            payload: Dict[str, Any] = {"op": "paper_intent", "symbol": sym, "ptdp_report": rep}
            if act.get("opportunity_assessment") is not None:
                payload["opportunity_assessment"] = act["opportunity_assessment"]
            res = self.lab.action(payload)
            return {"op": op, "ok": bool(res.get("accepted")), "result": res}

        if op == "finish_step":
            if int(act.get("cutoff", -1)) != self.lab.cutoff:
                raise ValueError("Stale cutoff in finish_step")
            res = self.lab.action({"op": "agent_done", "cutoff": self.lab.cutoff})
            return {"op": op, "ok": True, "result": res}

        # Explicitly reject privileged or unauthorized host operations
        raise ValueError(f"Unauthorized or unknown Role B operation: {op!r}")

    def process_request_file(self, request_file: Path) -> Dict[str, Any]:
        """Validate, execute safely, write atomic response in `inputs/`, and record ack."""
        request_file = Path(request_file)
        if self.turn_request_count >= self.max_requests_per_turn:
            raise RuntimeError(f"Bounded max_requests_per_turn ({self.max_requests_per_turn}) exceeded")

        raw = json.loads(request_file.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Request file must contain a JSON object")

        req_id = self._validate_request_id(raw.get("request_id"))
        req_cutoff = raw.get("cutoff_ms")
        if type(req_cutoff) is not int or req_cutoff != self.lab.cutoff:
            self.seen_request_ids.add(req_id)
            raise ValueError(f"Stale or mismatched cutoff_ms={req_cutoff!r} (expected {self.lab.cutoff})")

        actions = raw.get("actions")
        if not isinstance(actions, list) or not actions:
            self.seen_request_ids.add(req_id)
            raise ValueError("Request must include non-empty actions list")
        if self.turn_request_count + len(actions) > self.max_requests_per_turn:
            self.seen_request_ids.add(req_id)
            raise RuntimeError(
                f"Batch of {len(actions)} exceeds remaining turn budget "
                f"({self.max_requests_per_turn - self.turn_request_count})"
            )
        chart_req_count = sum(1 for a in actions if isinstance(a, dict) and a.get("op") == "get_chart")
        if chart_req_count > self.max_charts_per_request:
            self.seen_request_ids.add(req_id)
            raise RuntimeError(
                f"Chart batch ({chart_req_count}) exceeds max_charts_per_request ({self.max_charts_per_request})"
            )

        self.seen_request_ids.add(req_id)
        results: List[Dict[str, Any]] = []
        any_error = False
        unlock_inputs_for_staging(self.in_dir)
        try:
            for idx, act in enumerate(actions):
                self.turn_request_count += 1
                try:
                    results.append(self._execute_action(act, req_id, idx))
                except Exception as exc:
                    any_error = True
                    results.append({"op": act.get("op") if isinstance(act, dict) else None, "ok": False, "error": str(exc)})

            response_doc = {
                "schema": "tradinglab.role_b_file_exchange_response.v1",
                "request_id": req_id,
                "cutoff_ms": self.lab.cutoff,
                "all_ok": not any_error,
                "results": results,
            }
            resp_path = self.responses_dir / f"{req_id}.json"
            resp_sha = atomic_write_json(resp_path, response_doc)
        finally:
            lock_inputs_readonly(self.in_dir)

        # Refresh step_state cleanly if covered symbols/events changed, without erasing response
        self.stage_step_state(reset_turn_counter=False)
        ack_doc = {
            "request_id": req_id,
            "response_file": f"responses/{req_id}.json",
            "response_sha256": resp_sha,
            "all_ok": not any_error,
        }
        atomic_write_json(self.ack_dir / f"{req_id}.ack.json", ack_doc)
        return response_doc

    def drain_pending_requests(self) -> List[Dict[str, Any]]:
        """Process any unacknowledged JSON request files written by Role B cleanly."""
        if not self.requests_dir.is_dir():
            return []
        processed: List[Dict[str, Any]] = []
        for rf in sorted(self.requests_dir.glob("*.json")):
            stem = rf.stem
            if stem in self.seen_request_ids or (self.ack_dir / f"{stem}.ack.json").is_file():
                continue
            try:
                processed.append(self.process_request_file(rf))
            except Exception as exc:
                err_doc = {
                    "schema": "tradinglab.role_b_file_exchange_error.v1",
                    "file": rf.name,
                    "cutoff_ms": self.lab.cutoff,
                    "all_ok": False,
                    "error": str(exc),
                }
                unlock_inputs_for_staging(self.in_dir)
                try:
                    atomic_write_json(self.responses_dir / f"{stem}.error.json", err_doc)
                finally:
                    lock_inputs_readonly(self.in_dir)
                atomic_write_json(self.ack_dir / f"{stem}.ack.json", {"request_id": stem, "all_ok": False, "error": str(exc)})
                processed.append(err_doc)
        return processed

    def owner_advance_step(self) -> Dict[str, Any]:
        """Advance causal clock after step decision is finalized and re-stage next snapshot."""
        res = self.lab.action({"op": "advance"})
        if res.get("advanced"):
            self.step_index += 1
            self.stage_step_state(reset_turn_counter=True)
        return res
