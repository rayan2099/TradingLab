"""Examination window and configuration freeze. The window is the most recent N eligible sessions of the exposed data, chosen by a rule that never
looks at prices or outcomes; the freeze record is written (and hashed) BEFORE the first model call."""
from __future__ import annotations

import collections
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Sequence

from atie.replay import ReplayData, iso_et

ROOT = Path(__file__).resolve().parents[1]
LAST_EXPOSED_DATE = "2026-12-02"           # atie/data_exposure_registry.json: nothing later exists locally


def eligible_sessions(data: ReplayData, symbols: Sequence[str], last_date: str = LAST_EXPOSED_DATE) -> List[str]:
    """A session is eligible when it is a trading day per atie/calendar.py and EVERY symbol has exactly the calendar's expected number of regular-session
    15m bars (26 on a full day, 14 on a 13:00 early close), none flagged short-session. Prices are never consulted."""
    from atie import calendar as CAL
    per = {}
    for s in symbols:
        c = collections.Counter(b["et_date"] for b in data.market[s].bars_15m if not b.get("short_session_bar"))
        per[s] = {d for d, n in c.items() if n == CAL.expected_bars(d)}
    return sorted(d for d in set.intersection(*per.values()) if d <= last_date)


def window(data: ReplayData, symbols: Sequence[str], sessions: int, last_date: str = LAST_EXPOSED_DATE) -> Dict[str, Any]:
    dates = eligible_sessions(data, symbols, last_date)[-sessions:]
    bars = [b for s in symbols for b in data.market[s].bars_15m if b["et_date"] in dates]
    return {"dates": dates, "start_ms": min(b["t"] for b in bars), "end_ms": max(b["end"] for b in bars), "start_et": iso_et(min(b["t"] for b in bars)),
            "end_et": iso_et(max(b["end"] for b in bars)), "rule": f"last {sessions} sessions, <= {last_date}, trading days per atie/calendar.py with the calendar's expected regular 15m bar count for every symbol and none flagged short; chosen without reference to prices or outcomes"}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def code_fingerprint() -> Dict[str, str]:
    files = sorted((ROOT / "atie").glob("*.py")) + [ROOT / "core" / "rule_roles.py", ROOT / "core" / "market_tools.py", ROOT / "core" / "knowledge_loop.py", ROOT / "runtime" / "ptdp.py", ROOT / "runtime" / "paper.py",
                                                    ROOT / "runtime" / "ptdp_protocols.json"]
    return {str(f.relative_to(ROOT)): sha256_file(f) for f in files}


def git_state() -> Dict[str, Any]:
    def g(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {"head": g("rev-parse", "HEAD"), "branch": g("rev-parse", "--abbrev-ref", "HEAD"), "dirty_tracked_files": [l for l in g("status", "--porcelain").splitlines() if not l.startswith("??")]}


def write_freeze(out: Path, *, cfg_json: str, model_cfg_public: Dict[str, Any], auth: Dict[str, Any], symbols: Sequence[str], win: Dict[str, Any], system_prompt: str, tool_menu: Any,
                 novelty: str, run_class: str = "DEVELOPMENT_SMOKE_TEST", data_note: str = "Protected 2022/2023 partitions and new fetches are not used.") -> Dict[str, Any]:
    rec = {"schema": "atie.freeze.v1", "frozen_at_utc": datetime.now(timezone.utc).isoformat(), "run_class": run_class, "novelty_audit": novelty,
           "authorization": auth, "symbols": list(symbols), "window": win, "config_sha256": hashlib.sha256(cfg_json.encode()).hexdigest(), "config": json.loads(cfg_json),
           "model": model_cfg_public, "system_prompt_sha256": hashlib.sha256(system_prompt.encode()).hexdigest(), "tool_menu_sha256": hashlib.sha256(json.dumps(tool_menu, sort_keys=True).encode()).hexdigest(),
           "code_sha256": code_fingerprint(), "git": git_state(),
           "statement": "Window, prompts, contract, configuration and methodology are frozen before the first model call. Nothing here was selected using prices or outcomes. " + data_note}
    out.mkdir(parents=True, exist_ok=True)
    p = out / "window_freeze.json"
    if p.exists():
        raise RuntimeError("freeze record already exists; a window is frozen once")
    p.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
    rec["freeze_file_sha256"] = sha256_file(p)
    return rec
