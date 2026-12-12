"""TL-INT-48 examination adapter (minimum necessary). Runs the PRODUCTION tool architecture (market, rules, knowledge, area_history through atie.tools.ToolHost, the same budget ledger and the
same tool-round protocol) over one examination item at a time, under the examiner's blind conditions:

- fresh context for every item (no memory, journal, portfolio or earlier item in any message);
- the symbol is the examiner's alias only; the evidence service is read-only and bars after the cutoff are never served;
- two stages: (1) independent methodological analysis, which is hash-locked and written read-only BEFORE (2) the engineering-policy comparison is shown;
- every model call, request, observation, lock and answer is recorded;
- no parameter exists that could carry reference answers, expected classifications or grading criteria (item payloads with such keys are refused);
- spend goes through BudgetedModel and the persistent ledger; a per-item call cap and a run cap apply.
The examiner supplies an ExaminerService (interface below); the interface is a PROPOSAL until the examiner confirms it. Nothing here changes a methodological policy."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Sequence

from atie.config import ATIEConfig
from atie import contract as C
from atie.models import BudgetBreach
from atie.replay import iso_et
from atie.tools import TOOL_MENU, ToolHost

ALLOWED_TOOLS = ("market", "rules", "knowledge", "area_history")          # no portfolio, journal or events: nothing carries state between items
ALLOWED_ITEM_KEYS = {"item_id", "alias", "cutoff_ms", "prompt", "stage2_prompt"}
FORBIDDEN_ITEM_KEY_PATTERN = re.compile(r"expected|reference|rubric|grading|answer_key|gold|classification|truth|score|alias_map|real_symbol|other_item", re.I)
FRAMES = (15, 60, 1440)


class ExaminerService(Protocol):
    """Proposed administration interface (to be confirmed with the independent examiner)."""

    def order(self) -> List[str]: ...                                       # item ids in the examiner's randomized order
    def item(self, item_id: str) -> Dict[str, Any]: ...                     # {item_id, alias, cutoff_ms, prompt, stage2_prompt}
    def bars(self, item_id: str, frame: int) -> List[Dict[str, Any]]: ...   # read-only OHLCV rows {t, end, o, h, l, c, v} for the alias, frame in (15, 60, 1440), end <= cutoff


class NullJournal:
    def recent(self, *a, **k):
        return []

    def append(self, *a, **k):
        return None


class ExamData:
    """The only market object a tool can reach: one alias, bars from the service, filtered again to end <= cutoff here (defence in depth)."""

    def __init__(self, service: ExaminerService, item_id: str, alias: str, cutoff_ms: int):
        self.symbols, self.alias, self.cutoff = [alias], alias, int(cutoff_ms)
        self._frames: Dict[int, List[Dict[str, Any]]] = {}
        self.violations: List[str] = []
        for f in FRAMES:
            rows = []
            for b in service.bars(item_id, f):
                if int(b["end"]) > self.cutoff:
                    self.violations.append(f"service returned a {f}m bar ending after the cutoff: {b.get('end')}")
                    continue
                rows.append({**b, "t_iso": b.get("t_iso") or "", "end_iso": b.get("end_iso") or "", "et_date": b.get("et_date") or iso_et(int(b["t"]))[:10], "short_session_bar": bool(b.get("short_session_bar", False))})
            self._frames[f] = sorted(rows, key=lambda x: x["t"])

    def frames_at(self, symbol: str, cutoff_ms: int):
        if symbol != self.alias:
            raise ValueError(f"unknown symbol {symbol!r}; this item's symbol is {self.alias!r}")
        return {f: [b for b in v if b["end"] <= min(cutoff_ms, self.cutoff)] for f, v in self._frames.items()}


class ExcludingLibrary:
    """The approved knowledge library under the examiner's retrieval restrictions: excluded unit ids, sources and authorities are never returned by search, fetch or provenance."""

    def __init__(self, lib, excluded_unit_ids: Sequence[str] = (), excluded_sources: Sequence[str] = ()):
        self._lib, self.ex_ids, self.ex_src = lib, set(excluded_unit_ids), tuple(excluded_sources)
        self.excluded_hits = 0

    def _bad(self, uid: str) -> bool:
        u = self._lib.units[uid]
        return uid in self.ex_ids or any(u["source"].startswith(s) for s in self.ex_src)

    def search(self, *a, **k):
        res = self._lib.search(*a, **k)
        keep = [(i, s) for i, s in res if not self._bad(i)]
        self.excluded_hits += len(res) - len(keep)
        return keep

    def fetch(self, uid, **k):
        if self._bad(uid):
            raise KeyError(uid)
        return [u for u in self._lib.fetch(uid, **k) if not self._bad(u["id"])]

    def provenance(self, uid):
        orig, missing = self._lib.provenance(uid)
        return [u for u in orig if not self._bad(u["id"])], missing

    def __getattr__(self, name):
        return getattr(self._lib, name)


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def parse_json_reply(text: str) -> Dict[str, Any]:
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    obj = json.loads(t)
    if not isinstance(obj, dict):
        raise ValueError("reply must be one JSON object")
    return obj


SYSTEM_EXAM = """You are the TradingLab agent (Abu Abdullah's intraday method) sitting an independently administered diagnostic examination. Each item is one fresh case: you know nothing about other items and
you have no memory. The symbol is an alias. Market evidence exists only through your tools, as of the item's cutoff: daily, hourly and 15m OHLCV. Your tools: market, rules, knowledge, area_history (same as in
production; knowledge searches answer first with Abu Abdullah's own verbatim words). You cannot see any answer key, grading criterion or other case.
Replies are ONE JSON object: {"requests":[{...tool calls...}]} to look something up, or {"answer":{...}} to answer. Cite candle ids and knowledge unit_ids you were actually shown in "evidence_refs".
Stage 1: an independent methodological analysis from the teaching and the evidence only; do not use engineering policies. Your stage-1 answer is locked (hashed) before stage 2 is shown and cannot be changed.
Stage 2: compare your locked analysis with the engineering policy text you are given; say where they agree and differ; you may not rewrite stage 1."""


class ExamAdapter:
    def __init__(self, service: ExaminerService, library, model, out_dir: Path, cfg: Optional[ATIEConfig] = None, *, excluded_unit_ids: Sequence[str] = (), excluded_sources: Sequence[str] = (),
                 max_calls_per_item: int = 8, tool_rounds_stage1: int = 3, tool_rounds_stage2: int = 1):
        self.service, self.model, self.out = service, model, Path(out_dir)
        self.cfg = cfg or ATIEConfig()
        self.lib = ExcludingLibrary(library, excluded_unit_ids, excluded_sources) if library is not None else None
        self.max_calls_item, self.r1, self.r2 = max_calls_per_item, tool_rounds_stage1, tool_rounds_stage2
        self.out.mkdir(parents=True, exist_ok=True)
        self.lock_chain_prev: Optional[str] = None
        self.halt: Optional[str] = None
        self.results: List[Dict[str, Any]] = []

    # ---------------------------------------------------------------- recording
    def _rec(self, item_dir: Path, kind: str, payload: Dict[str, Any]) -> None:
        with open(item_dir / "record.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"kind": kind, **payload}, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    def _validate_item(self, it: Dict[str, Any]) -> None:
        bad = [k for k in it if k not in ALLOWED_ITEM_KEYS or FORBIDDEN_ITEM_KEY_PATTERN.search(k)]
        if bad:
            raise ValueError(f"item payload refused: keys not allowed (could carry reference or grading material): {bad}")
        for k in ("item_id", "alias", "cutoff_ms", "prompt"):
            if k not in it:
                raise ValueError(f"item payload missing {k}")

    def _lock(self, item_dir: Path, item_id: str, answer: Dict[str, Any]) -> Dict[str, Any]:
        body = json.dumps(answer, ensure_ascii=False, sort_keys=True)
        h = sha(body)
        entry = {"item_id": item_id, "stage": 1, "sha256": h, "prev": self.lock_chain_prev}
        entry["chain_sha256"] = sha(json.dumps(entry, sort_keys=True))
        self.lock_chain_prev = entry["chain_sha256"]
        p = item_dir / "stage1_locked.json"
        p.write_text(body, encoding="utf-8")
        os.chmod(p, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        with open(self.out / "locks.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
        return entry

    # ---------------------------------------------------------------- one stage
    def _stage(self, item_dir: Path, msgs: List[Dict[str, str]], tools: ToolHost, rounds: int, ep, calls: List[int], stage: int) -> Optional[Dict[str, Any]]:
        for rnd in range(rounds + 2):
            if calls[0] >= self.max_calls_item:
                self._rec(item_dir, "item_call_cap", {"stage": stage, "calls": calls[0]})
                return None
            force = rnd >= rounds + 1
            if force:
                msgs.append({"role": "user", "content": "TOOL_ROUNDS_EXHAUSTED: reply with your answer JSON now."})
            try:
                comp = self.model.complete(msgs, self.cfg.context.max_output_tokens)
            except BudgetBreach as e:
                self.halt = str(e)
                self._rec(item_dir, "budget_halt", {"stage": stage, "reason": str(e)})
                return None
            calls[0] += 1
            self._rec(item_dir, "model_call", {"stage": stage, "call": calls[0], "round": rnd, "messages": msgs, "reply_text": comp.text, "usage": getattr(comp, "usage", None)})
            try:
                obj = parse_json_reply(comp.text)
            except (ValueError, json.JSONDecodeError) as e:
                self._rec(item_dir, "malformed_reply", {"stage": stage, "error": str(e)})
                msgs += [{"role": "assistant", "content": comp.text or ""}, {"role": "user", "content": f"FORMAT_ERROR: {e}. Reply with one JSON object with either requests or answer."}]
                continue
            if "answer" in obj and "requests" not in obj:
                return obj["answer"] if isinstance(obj["answer"], dict) else {"text": obj["answer"]}
            if "requests" in obj and "answer" not in obj and isinstance(obj["requests"], list) and not force:
                reqs = []
                for r in obj["requests"]:
                    if isinstance(r, dict) and r.get("tool") not in ALLOWED_TOOLS:
                        reqs.append({"request": r, "refused": f"tool {r.get('tool')!r} is not available in the examination; available: {list(ALLOWED_TOOLS)}"})
                    elif isinstance(r, dict) and r.get("tool") in ("market", "area_history") and r.get("symbol") != tools.data.alias:
                        reqs.append({"request": r, "refused": f"unknown symbol {r.get('symbol')!r}; this item's symbol is {tools.data.alias!r}"})
                    else:
                        reqs.append(r)
                run = tools.run([r for r in reqs if "refused" not in r or not isinstance(r, dict) or "request" not in r])
                it = iter(run)
                res = [next(it) if not (isinstance(r, dict) and "refused" in r and "request" in r) else {"request": r["request"], "result": {"ok": False, "error": r["refused"]}} for r in reqs]
                for r in res:
                    self._rec(item_dir, "tool_observation", {"stage": stage, "request": r["request"], "result": r["result"]})
                msgs += [{"role": "assistant", "content": comp.text}, {"role": "user", "content": "RESULTS:" + json.dumps(res, ensure_ascii=False, separators=(",", ":"))}]
                continue
            msgs += [{"role": "assistant", "content": comp.text}, {"role": "user", "content": "FORMAT_ERROR: reply with requests OR answer, not both and not neither."}]
        return None

    # ---------------------------------------------------------------- one item
    def run_item(self, item_id: str) -> Dict[str, Any]:
        it = self.service.item(item_id)
        self._validate_item(it)
        item_dir = self.out / "items" / re.sub(r"[^A-Za-z0-9_.-]", "_", item_id)
        item_dir.mkdir(parents=True, exist_ok=True)
        data = ExamData(self.service, item_id, it["alias"], it["cutoff_ms"])
        ep = C.Episode()                                                    # fresh evidence store: nothing from another item is citable
        tools = ToolHost(data, self.lib, NullJournal(), lambda: {}, self.cfg.context, int(it["cutoff_ms"]), ep)
        menu = {k: TOOL_MENU[k] for k in ALLOWED_TOOLS if k in TOOL_MENU}
        brief = {"item_id": it["item_id"], "symbol": it["alias"], "cutoff_et": iso_et(int(it["cutoff_ms"])), "stage": 1, "task": it["prompt"], "tools": menu,
                 "limits": {"tool_rounds": self.r1, "requests_per_round": self.cfg.context.max_requests_per_round, "result_token_cap": self.cfg.context.max_result_tokens}}
        msgs = [{"role": "system", "content": SYSTEM_EXAM}, {"role": "user", "content": json.dumps(brief, ensure_ascii=False, separators=(",", ":"))}]
        self._rec(item_dir, "item_start", {"item_id": item_id, "alias": it["alias"], "cutoff_ms": it["cutoff_ms"], "service_violations": data.violations, "brief_sha256": sha(msgs[1]["content"])})
        if hasattr(self.model, "tag"):
            self.model.tag = item_id
        calls = [0]
        a1 = self._stage(item_dir, msgs, tools, self.r1, ep, calls, 1)
        result = {"item_id": item_id, "alias": it["alias"], "stage1_locked": False, "stage2_done": False, "calls": 0, "halt": self.halt}
        if a1 is None:
            result["calls"] = calls[0]
            self._rec(item_dir, "item_end", result)
            self.results.append(result)
            return result
        shown = set(ep.candle_ids) | set(ep.units)
        refs = [r for r in (a1.get("evidence_refs") or []) if isinstance(r, str)]
        a1_rec = {"answer": a1, "evidence_refs_shown_to_you": [r for r in refs if r in shown], "evidence_refs_NOT_shown": [r for r in refs if r not in shown]}
        lock = self._lock(item_dir, item_id, a1)
        self._rec(item_dir, "stage1_locked", {"lock": lock, **a1_rec})
        result["stage1_locked"] = True
        if it.get("stage2_prompt"):
            msgs += [{"role": "assistant", "content": json.dumps({"answer": a1}, ensure_ascii=False)},
                     {"role": "user", "content": json.dumps({"stage": 2, "stage1_locked_sha256": lock["sha256"], "note": "your stage-1 answer is locked and cannot be changed", "task": it["stage2_prompt"]}, ensure_ascii=False)}]
            a2 = self._stage(item_dir, msgs, tools, self.r2, ep, calls, 2)
            if a2 is not None:
                echo = a2.get("stage1_sha256") if isinstance(a2, dict) else None
                self._rec(item_dir, "stage2_answer", {"answer": a2, "echoed_stage1_sha256_matches_lock": echo in (None, lock["sha256"]), "stage1_file_sha256_unchanged": sha((item_dir / "stage1_locked.json").read_text(encoding="utf-8")) == lock["sha256"]})
                result["stage2_done"] = True
        result["calls"], result["halt"] = calls[0], self.halt
        result["requests_made"] = tools.requests_made
        self._rec(item_dir, "item_end", result)
        self.results.append(result)
        return result

    def run_all(self) -> List[Dict[str, Any]]:
        for iid in self.service.order():
            if self.halt:
                break
            self.run_item(iid)
        (self.out / "run_summary.json").write_text(json.dumps({"items": self.results, "halt": self.halt, "model_calls": getattr(self.model, "calls", None), "spent_usd": getattr(self.model, "spent_usd", None)}, indent=1))
        return self.results
