#!/usr/bin/env python3
"""Independently controlled selector & staging script for Pilot A01 (Part A + Part B).

Selects ONLY untouched pre-Period-B symbols (never V1 audit symbols, never TL-EXAM,
never B002/B003/Period B). Stages blinded inputs inside `role_b_workspace/inputs` as
read-only (`0444`/`0555`) and writes sealed keys outside Role B's sandbox in
`owner_sealed/` WITHOUT printing answer keys or symbols to stdout.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.deterministic_engine import (  # noqa: E402
    FRAME_STEPS_MS,
    evaluate_v1_setup,
    is_same_session_contiguous,
)
from methodology_v12 import Candle, mother_sequence  # noqa: E402
from core.pilot_a01 import (  # noqa: E402
    ET,
    PERIOD_B_CUTOFF_MS,
    export_terminal_slice,
    load_excluded_symbols,
    sip_dir_to_causal,
    stage_blind_part_a_from_records,
)
from core.role_b_isolation import (  # noqa: E402
    build_antigravity_role_b_sidecar_template,
    ensure_role_b_context,
)


def _find_candidate_records(sip_roots: List[Path], excluded: set[str], rng: random.Random) -> List[Dict[str, Any]]:
    sym_dirs: List[Path] = []
    seen_syms: set[str] = set()
    for root in sip_roots:
        if not root.is_dir():
            continue
        for p in sorted(root.iterdir()):
            if p.is_dir() and p.name not in excluded and p.name not in seen_syms:
                if (p / "5m.json").is_file() and (p / "15m.json").is_file() and (p / "daily.json").is_file():
                    seen_syms.add(p.name)
                    sym_dirs.append(p)
    rng.shuffle(sym_dirs)

    valid_recs: List[Dict[str, Any]] = []
    trap_recs: List[Dict[str, Any]] = []
    ambig_recs: List[Dict[str, Any]] = []

    for sdir in sym_dirs:
        if len(valid_recs) >= 2 and len(trap_recs) >= 2 and len(ambig_recs) >= 2:
            break
        csd = sip_dir_to_causal(sdir)
        pre_b_15m = [b for b in csd.bars_15m if b["end"] < PERIOD_B_CUTOFF_MS]
        if len(pre_b_15m) < 20:
            continue

        # 1) Check an insufficient-HTF window near the start of history if still needed
        if len(ambig_recs) < 2 and pre_b_15m:
            early_cut = pre_b_15m[min(10, len(pre_b_15m) - 1)]["end"]
            frames = csd.causal_frames(early_cut)
            obs = evaluate_v1_setup(csd.symbol, frames, early_cut, ltf_frame=15)
            if obs.status == "ABSTAIN":
                ambig_recs.append(
                    {
                        "symbol": csd.symbol,
                        "cutoff_ms": early_cut,
                        "frames": frames,
                        "observation": obs,
                        "expected_decision": "ABSTAIN",
                        "category": "insufficient_or_ambiguous",
                    }
                )
                continue

        # Fast causal pre-scan for completed 15m Bullish Fakey bars (avoids striding past exact trigger bars)
        bars_15 = pre_b_15m
        step_15 = FRAME_STEPS_MS[15]
        picked = False
        for idx in range(len(bars_15) - 1, 20, -1):
            cut = bars_15[idx]["end"]
            has_fakey = False
            for seq_len in range(4, min(10, idx + 1) + 1):
                seq = bars_15[idx - seq_len + 1 : idx + 1]
                ok_c, _ = is_same_session_contiguous(seq, step_15)
                if not ok_c:
                    continue
                ms = mother_sequence([Candle(b["o"], b["h"], b["l"], b["c"], closed=True, session="regular") for b in seq])
                if ms.get("state") == "complete" and ms.get("pattern") == "fakey" and ms.get("index") == len(seq) - 1:
                    has_fakey = True
                    break
            if not has_fakey:
                continue
            frames = csd.causal_frames(cut)
            obs = evaluate_v1_setup(csd.symbol, frames, cut, ltf_frame=15)
            if obs.status == "QUALIFIED" and len(valid_recs) < 2:
                valid_recs.append(
                    {
                        "symbol": csd.symbol,
                        "cutoff_ms": cut,
                        "frames": frames,
                        "observation": obs,
                        "expected_decision": "ENTER",
                        "category": "valid_opportunity",
                    }
                )
                picked = True
                break
            if obs.status == "REJECTED" and len(trap_recs) < 2:
                trap_recs.append(
                    {
                        "symbol": csd.symbol,
                        "cutoff_ms": cut,
                        "frames": frames,
                        "observation": obs,
                        "expected_decision": "NO_TRADE",
                        "category": "negative_trap",
                    }
                )
                picked = True
                break
            if obs.status == "ABSTAIN" and len(ambig_recs) < 2:
                ambig_recs.append(
                    {
                        "symbol": csd.symbol,
                        "cutoff_ms": cut,
                        "frames": frames,
                        "observation": obs,
                        "expected_decision": "ABSTAIN",
                        "category": "insufficient_or_ambiguous",
                    }
                )
                picked = True
                break
        if picked:
            continue

    selected = valid_recs[:2] + trap_recs[:2] + ambig_recs[:2]
    if len(selected) != 6:
        raise RuntimeError(
            f"Could not find 2+2+2 Part A cases (valid={len(valid_recs)}, trap={len(trap_recs)}, ambig={len(ambig_recs)})"
        )
    return selected


def _build_part_b_sessions(
    sip_roots: List[Path],
    excluded: set[str],
    used_part_a_syms: set[str],
    owner_sealed_dir: Path,
    rng: random.Random,
) -> Dict[str, Any]:
    """Prepare 3 distinct multi-symbol causal replay sessions (including >=1 empty zero-setup session)."""
    # Prefer large-cap liquid alpaca_sip first (disjoint symbols from Part A, V1, TL-EXAM)
    pool: List[Path] = []
    seen = set(excluded) | set(used_part_a_syms)
    for root in sip_roots:
        if not root.is_dir():
            continue
        for p in sorted(root.iterdir()):
            if p.is_dir() and p.name not in seen and (p / "5m.json").is_file() and (p / "daily.json").is_file():
                seen.add(p.name)
                pool.append(p)

    # Pick 3 distinct RTH days in Aug-Sep 2026 (strictly < Period B) and 6 symbols per session (total 18 disjoint symbols)
    if len(pool) < 18:
        raise RuntimeError(f"Need >= 18 disjoint untouched symbols for 3 sessions, found {len(pool)}")
    rng.shuffle(pool)
    groups = [pool[0:6], pool[6:12], pool[12:18]]

    target_days = ["2026-08-12", "2026-08-26", "2026-09-10"]
    sessions_meta: List[Dict[str, Any]] = []
    empty_found = 0

    for g_idx, (sdirs, day_str) in enumerate(zip(groups, target_days), start=1):
        day_dt = datetime.fromisoformat(day_str).date()
        # 40-day lookback before replay day start for clean HTF 60m/daily context without duplicating 1yr data
        win_start = int((datetime(day_dt.year, day_dt.month, day_dt.day, 9, 30, tzinfo=ET).timestamp() - 45 * 86400) * 1000)
        start_cutoff = int(datetime(day_dt.year, day_dt.month, day_dt.day, 10, 0, tzinfo=ET).timestamp() * 1000)
        end_cutoff = int(datetime(day_dt.year, day_dt.month, day_dt.day, 16, 0, tzinfo=ET).timestamp() * 1000)

        s_dir = owner_sealed_dir / "part_b_sessions" / f"raw_group_{g_idx}"
        s_dir.mkdir(parents=True, exist_ok=True)
        manifest: List[Dict[str, Any]] = []
        qual_count = 0

        for sd in sdirs:
            csd = sip_dir_to_causal(sd)
            # Scan that single day's 15m bars purely internally to verify >=1 empty session exists
            for b in csd.bars_15m:
                if start_cutoff <= b["end"] <= end_cutoff:
                    obs = evaluate_v1_setup(csd.symbol, csd.causal_frames(b["end"]), b["end"], ltf_frame=15)
                    if obs.status == "QUALIFIED":
                        qual_count += 1
            sl = export_terminal_slice(sd, sd.name, win_start, end_cutoff, s_dir / f"{sd.name}.json")
            manifest.append({"market": "US", "symbol": sd.name, "path": sl["path"], "sha256": sl["sha256"]})

        if qual_count == 0:
            empty_found += 1
        sessions_meta.append(
            {
                "group": g_idx,
                "replay_date_et": day_str,
                "start_cutoff_ms": start_cutoff,
                "end_cutoff_ms": end_cutoff,
                "symbol_count": len(manifest),
                "internal_qualified_count": qual_count,
                "has_zero_qualified": qual_count == 0,
                "manifest": manifest,
                "raw_dir": str(s_dir),
            }
        )

    # Shuffle exposed session IDs (session_1..session_3) so Role B does not know composition
    order = list(sessions_meta)
    rng.shuffle(order)
    final_sessions: List[Dict[str, Any]] = []
    for idx, item in enumerate(order, start=1):
        mpath = owner_sealed_dir / "part_b_sessions" / f"session_{idx}_manifest.json"
        mpath.write_text(json.dumps(item["manifest"], indent=2), encoding="utf-8")
        final_sessions.append(
            {
                "session_id": f"session_{idx}",
                "manifest_path": str(mpath),
                "manifest_sha256": hashlib.sha256(mpath.read_bytes()).hexdigest(),
                "replay_date_et": item["replay_date_et"],
                "start_cutoff_ms": item["start_cutoff_ms"],
                "end_cutoff_ms": item["end_cutoff_ms"],
                "symbol_count": item["symbol_count"],
                "internal_qualified_count": item["internal_qualified_count"],
                "has_zero_qualified": item["has_zero_qualified"],
            }
        )

    sealed_part_b = owner_sealed_dir / "part_b_sealed_summary.json"
    sealed_part_b.write_text(
        json.dumps(
            {
                "schema": "tradinglab.pilot_a01_part_b_sealed.v1",
                "sessions_count": len(final_sessions),
                "zero_qualified_sessions_count": empty_found,
                "sessions": final_sessions,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return {
        "sessions_count": len(final_sessions),
        "zero_qualified_sessions_count": empty_found,
        "session_manifests": [
            {"session_id": s["session_id"], "manifest_sha256": s["manifest_sha256"], "symbols": s["symbol_count"]}
            for s in final_sessions
        ],
    }


def main() -> int:
    ctx = ensure_role_b_context()
    excluded = load_excluded_symbols()
    rng = random.Random(2026120701)

    sip_roots = [
        (Path.home() / "TradingLab_Data/alpaca_sip"),
        (Path.home() / "TradingLab_Data/alpaca_sip_r3"),
    ]
    part_a_records = _find_candidate_records(sip_roots, excluded, rng)
    used_a = {r["symbol"] for r in part_a_records}

    part_a_summary = stage_blind_part_a_from_records(
        ctx,
        part_a_records,
        seed=2026120701,
        pilot_classification="DEVELOPMENTAL_UNSEEN_SCREENING",
        independent_teacher_certified=False,
    )
    part_b_summary = _build_part_b_sessions(sip_roots, excluded, used_a, ctx.owner_sealed_dir, rng)

    # Save Antigravity sidecar template cleanly outside ~/.gemini/config/sidecars (disabled by default)
    tpl_path = ctx.pilot_root / "role_b_sidecar_template.json"
    tpl_path.write_text(json.dumps(build_antigravity_role_b_sidecar_template(ctx), indent=2), encoding="utf-8")

    # Strictly print opaque counts & hashes ONLY (no symbols, no expected labels, no hints)
    print(
        json.dumps(
            {
                "status": "PREPARED_NOT_EXECUTED",
                "role_b_workspace": str(ctx.workspace_dir),
                "owner_sealed_excluded_from_role_b": str(ctx.owner_sealed_dir),
                "part_a": part_a_summary,
                "part_b": part_b_summary,
                "sidecar_template": str(tpl_path),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
