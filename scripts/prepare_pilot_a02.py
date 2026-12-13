#!/usr/bin/env python3
"""Controlled Pilot A02 case selector & stager ($0.00, preserves all A01 artifacts).

Strict pre-exam gates enforced before writing frozen A02 inputs:
1. Excludes all V1 audit, TL-EXAM, B002/B003, Period B, 365 prior manifests, AND all 24 A01 symbols.
2. Uses the corrected post-breakout pattern-sequence chronology in `core/deterministic_engine.py`.
3. Formally excludes disputed reference interpretations (`A01-CASE-05` same-day 60m bearish engulfing /
   >4x zone fatigue / >6% width on valid ENTERs; co-occurring 60m traps on >8% ABSTAIN ambiguity).
4. Part B uses the repaired `export_terminal_slice` preserving partial-day real bars with explicit
   `discontinuities` (no gap filling) and guarantees >=1 target-day QUALIFIED setup in 1 session +
   1 zero-qualified negative-control session.
5. Outputs ONLY anonymized digest counts (never prints real symbols or sealed keys to stdout).
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
for _p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "terminal")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.ai_decision_provider import build_blinded_ai_payload  # noqa: E402

FORBIDDEN_LEAKAGE_KEYS = ("QUALIFIED", "REJECTED", '"eligible"', '"disqualifiers"', "expected_decision", "STOP_GT_3")
from core.deterministic_engine import evaluate_v1_setup, is_same_session_contiguous  # noqa: E402
from core.pilot_a01 import (  # noqa: E402
    ET,
    PERIOD_B_CUTOFF_MS,
    _to_render_bars,
    export_terminal_slice,
    load_excluded_symbols,
    sip_dir_to_causal,
)
from core.role_b_file_exchange import atomic_write_json  # noqa: E402
from core.role_b_isolation import ensure_role_b_context, lock_inputs_readonly, unlock_inputs_for_staging  # noqa: E402
from render import render as render_chart_png  # noqa: E402


def _a01_used_symbols(pilot_root: Path) -> set[str]:
    used: set[str] = set()
    key_a = pilot_root / "owner_sealed/part_a_sealed_key.json"
    if key_a.is_file():
        used.update(c["symbol"] for c in json.loads(key_a.read_text(encoding="utf-8")).get("cases", []))
    sum_b = pilot_root / "owner_sealed/part_b_sealed_summary.json"
    if sum_b.is_file():
        for s in json.loads(sum_b.read_text(encoding="utf-8")).get("sessions", []):
            mp = Path(s["manifest_path"])
            if mp.is_file():
                used.update(item["symbol"] for item in json.loads(mp.read_text(encoding="utf-8")))
    return used


def _has_same_day_60m_negativity(frames: Dict[int, List[Dict[str, Any]]], cutoff_ms: int) -> bool:
    """Exclude disputed A01-CASE-05 pattern: recent/same-day unnegated 60m bearish engulf or broken-low red bar."""
    h1 = [b for b in frames.get(60, []) if b["end"] <= cutoff_ms]
    if len(h1) < 3:
        return False
    cut_day = datetime.fromtimestamp(cutoff_ms / 1000.0, tz=timezone.utc).date()
    for i in range(max(1, len(h1) - 6), len(h1)):
        prev_b, cur = h1[i - 1], h1[i]
        cur_day = datetime.fromtimestamp(cur["end"] / 1000.0, tz=timezone.utc).date()
        if cur_day != cut_day and (cutoff_ms - cur["end"]) > 86_400_000:
            continue
        # Bearish engulfing or sharp rejection bar not yet closed above by cutoff
        is_bear_eng = cur["c"] < prev_b["o"] and cur["o"] >= prev_b["c"] and cur["c"] < cur["o"]
        if is_bear_eng and not any(later["c"] > cur["h"] for later in h1[i + 1 :]):
            return True
    return False


def _select_part_a_a02(sip_roots: List[Path], excluded: set[str], rng: random.Random) -> tuple[List[Dict[str, Any]], Dict[str, int]]:
    sym_dirs: List[Path] = []
    seen: set[str] = set()
    for root in sip_roots:
        if not root.is_dir():
            continue
        for p in sorted(root.iterdir()):
            if p.is_dir() and p.name not in excluded and p.name not in seen:
                if (p / "5m.json").is_file() and (p / "15m.json").is_file() and (p / "daily.json").is_file():
                    seen.add(p.name)
                    sym_dirs.append(p)
    rng.shuffle(sym_dirs)

    valid_recs: List[Dict[str, Any]] = []
    trap_recs: List[Dict[str, Any]] = []
    abstain_recs: List[Dict[str, Any]] = []
    excluded_counts = {"disputed_60m_neg": 0, "disputed_wide_valid": 0, "disputed_abstain_with_neg": 0}

    for sdir in sym_dirs:
        if len(valid_recs) >= 2 and len(trap_recs) >= 2 and len(abstain_recs) >= 2:
            break
        csd = sip_dir_to_causal(sdir)
        pre_b_15m = [b for b in csd.bars_15m if b["end"] < PERIOD_B_CUTOFF_MS]
        if len(pre_b_15m) < 20:
            continue
        indices = list(range(len(pre_b_15m) - 1, max(12, len(pre_b_15m) - 1800), -3))
        rng.shuffle(indices)

        for idx in indices[:160]:
            b = pre_b_15m[idx]
            cut = b["end"]
            dt_et = datetime.fromtimestamp(cut / 1000.0, tz=ET)
            if not (10 * 60 + 15 <= dt_et.hour * 60 + dt_et.minute <= 15 * 60 + 45):
                continue
            frames = csd.causal_frames(cut)
            ok_seq, _ = is_same_session_contiguous(frames.get(15, [])[-8:], 900_000)
            if not ok_seq:
                continue
            obs = evaluate_v1_setup(csd.symbol, frames, cut, ltf_frame=15)

            if obs.status == "QUALIFIED" and len(valid_recs) < 2:
                bz = obs.buyer_zone or {}
                bz_w = ((bz["hi"] - bz["lo"]) / bz["hi"] * 100.0) if bz.get("hi") else 99.0
                if bz_w > 6.0:
                    excluded_counts["disputed_wide_valid"] += 1
                    continue
                if _has_same_day_60m_negativity(frames, cut):
                    excluded_counts["disputed_60m_neg"] += 1
                    continue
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
                break

            if obs.status == "REJECTED" and len(trap_recs) < 2:
                # Require unambiguous hard disqualifier with intact buyer zone check clarity
                if any(d in obs.disqualifiers for d in ("EXECUTION_STOP_RISK_GT_3.0PCT", "CONFIRM_CLOSE_BELOW_BUYER_ZONE", "HTF_NEGATIVITY_PRESENT")):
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
                    break

            if obs.status == "ABSTAIN" and len(abstain_recs) < 2:
                # Formally require clean ABSTAIN: either insufficient HTF OR wide >8% WITHOUT 60m bearish engulfing
                if "insufficient_htf_history" in obs.missing_evidence or not _has_same_day_60m_negativity(frames, cut):
                    abstain_recs.append(
                        {
                            "symbol": csd.symbol,
                            "cutoff_ms": cut,
                            "frames": frames,
                            "observation": obs,
                            "expected_decision": "ABSTAIN",
                            "category": "insufficient_or_ambiguous",
                        }
                    )
                    break
                excluded_counts["disputed_abstain_with_neg"] += 1

    # Fallback: if <2 abstain cases found on late slices, probe early history where daily < 10 -> genuine insufficient_htf_history
    if len(abstain_recs) < 2:
        used_syms = {r["symbol"] for r in valid_recs + trap_recs + abstain_recs}
        for sdir in sym_dirs:
            if len(abstain_recs) >= 2:
                break
            if sdir.name in used_syms:
                continue
            csd = sip_dir_to_causal(sdir)
            pre_b_15m = [b for b in csd.bars_15m if b["end"] < PERIOD_B_CUTOFF_MS]
            for b in pre_b_15m[8:120]:
                cut = b["end"]
                frames = csd.causal_frames(cut)
                obs = evaluate_v1_setup(csd.symbol, frames, cut, ltf_frame=15)
                if obs.status == "ABSTAIN" and "insufficient_htf_history" in obs.missing_evidence:
                    abstain_recs.append(
                        {
                            "symbol": csd.symbol,
                            "cutoff_ms": cut,
                            "frames": frames,
                            "observation": obs,
                            "expected_decision": "ABSTAIN",
                            "category": "insufficient_or_ambiguous",
                        }
                    )
                    used_syms.add(csd.symbol)
                    break

    selected = valid_recs[:2] + trap_recs[:2] + abstain_recs[:2]
    if len(selected) != 6:
        raise RuntimeError(f"Could not find 2+2+2 clean A02 Part A cases: valid={len(valid_recs)}, trap={len(trap_recs)}, abstain={len(abstain_recs)}")
    return selected, excluded_counts


def _stage_a02_part_a(
    selected: List[Dict[str, Any]],
    in_dir: Path,
    owner_dir: Path,
    rng: random.Random,
) -> Dict[str, Any]:
    rule_reg = json.loads((REPO_ROOT / "research/COURSE_RULE_REGISTRY_V08.json").read_text(encoding="utf-8"))
    rules_map = {str(r["id"]): r for r in rule_reg.get("rules", []) if isinstance(r, dict) and r.get("id")}

    import os
    os.chmod(in_dir.parent, 0o755)
    unlock_inputs_for_staging(in_dir)
    if in_dir.exists():
        for p in in_dir.rglob("*"):
            if p.is_file():
                p.unlink()
    charts_dir = in_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    owner_dir.mkdir(parents=True, exist_ok=True)

    shuffled = list(selected)
    rng.shuffle(shuffled)

    manifest_rows: List[Dict[str, Any]] = []
    sealed_rows: List[Dict[str, Any]] = []
    checksums: Dict[str, str] = {}

    for idx, rec in enumerate(shuffled, start=1):
        cid = f"A02-CASE-{idx:02d}"
        frames = rec["frames"]
        cut = int(rec["cutoff_ms"])
        obs = rec["observation"]
        payload = build_blinded_ai_payload(cid, frames, cut, ltf_frame=15)
        payload["relevant_rules_digest"] = [
            rules_map[r]
            for r in (
                "zone.broken_high",
                "zone.opposite",
                "zone.uptrend",
                "zone.downtrend",
                "zone.prior_high",
                "zone.seller",
                "pattern.fakey",
                "method.entry",
                "method.stop",
            )
            if r in rules_map
        ]

        d_bars = [b for b in frames.get(1440, []) if b["end"] <= cut][-90:]
        h1_bars = [b for b in frames.get(60, []) if b["end"] <= cut][-90:]
        ltf_bars = [b for b in frames.get(15, []) if b["end"] <= cut][-96:]

        chart_files: Dict[str, str] = {}
        for label, bars_src, daily_flag in (("daily", d_bars, True), ("60m", h1_bars, False), ("15m", ltf_bars, False)):
            fn = f"{cid}_{label}.png"
            render_bars = _to_render_bars(bars_src, daily=daily_flag)
            if render_bars:
                render_chart_png(render_bars, str(charts_dir / fn), f"{cid} | {label} Closed <= cutoff")
                chart_files[f"chart_{label}"] = fn

        case_doc = {
            "schema": "tradinglab.pilot_a02_blind_case.v1",
            "case_id": cid,
            "charts": chart_files,
            "payload": payload,
        }
        # Anti-leakage verification: reject any real symbol or verdict leak in blinded input
        blob = json.dumps(case_doc, ensure_ascii=False)
        for forbidden in FORBIDDEN_LEAKAGE_KEYS:
            if forbidden in blob:
                raise AssertionError(f"Forbidden key leaked into {cid}: {forbidden}")
        if rec["symbol"] in blob:
            raise AssertionError(f"Real symbol leaked into {cid}")

        case_path = in_dir / f"{cid}.json"
        sha = atomic_write_json(case_path, case_doc)
        checksums[f"{cid}.json"] = sha
        manifest_rows.append({"case_id": cid, "case_file": f"{cid}.json", "charts": chart_files})
        sealed_rows.append(
            {
                "case_id": cid,
                "symbol": rec["symbol"],
                "cutoff_ms": cut,
                "category": rec["category"],
                "expected_decision": rec["expected_decision"],
                "reason_code": obs.reason_code,
                "disqualifiers": list(obs.disqualifiers),
                "missing_evidence": list(obs.missing_evidence),
                "stop_pct": obs.stop_pct,
                "pattern_stop_pct": obs.pattern_stop_pct,
                "blinded_payload": payload,
            }
        )

    man_sha = atomic_write_json(in_dir / "manifest.json", {"schema": "tradinglab.pilot_a02_part_a_manifest.v1", "cases": manifest_rows})
    checksums["manifest.json"] = man_sha
    atomic_write_json(owner_dir / "part_a_input_checksums.json", checksums)
    atomic_write_json(
        owner_dir / "part_a_sealed_key.json",
        {
            "schema": "tradinglab.pilot_a01_sealed_key.v1",
            "exam_id": "PILOT_A02",
            "pilot_classification": "DEVELOPMENTAL_UNSEEN_SCREENING",
            "independent_teacher_certified": False,
            "label_provenance": "updated_post_a01_deterministic_v1_with_disputes_excluded",
            "frozen_thresholds": {
                "min_entailment_rate": 1.0,
                "min_accuracy": 0.8333333333333334,
                "min_abstain_recall": 1.0,
                "max_trap_fp": 0,
                "min_valid_recall": 0.5,
            },
            "cases": sealed_rows,
        },
    )
    with (owner_dir / "part_a_adjudication_sheet.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "cutoff_iso", "owner_or_teacher_verdict", "confidence", "notes"])
        for c in sealed_rows:
            w.writerow([c["case_id"], c["blinded_payload"]["cutoff_iso"], "", "", ""])

    lock_inputs_readonly(in_dir)
    os.chmod(in_dir.parent, 0o555)
    return {"cases": len(sealed_rows), "manifest_sha256": man_sha}


def _select_and_stage_part_b_a02(
    sip_roots: List[Path],
    excluded: set[str],
    used_part_a: set[str],
    owner_dir: Path,
    rng: random.Random,
) -> Dict[str, Any]:
    pool: List[Path] = []
    seen = set(excluded) | set(used_part_a)
    for root in sip_roots:
        if not root.is_dir():
            continue
        for p in sorted(root.iterdir()):
            if p.is_dir() and p.name not in seen and (p / "5m.json").is_file() and (p / "15m.json").is_file() and (p / "daily.json").is_file():
                seen.add(p.name)
                pool.append(p)

    # Scan each eligible symbol once over pre-Period-B RTH days (2026-06-01..2026-09-25) to locate
    # 1 clean QUALIFIED session day (>=60 real 5m bars) + 1 zero-qualified negative-control day.
    rng.shuffle(pool)
    pos_session = None
    zero_session = None
    used_in_b: set[str] = set()
    qual_by_day: Dict[str, List[tuple[Path, int]]] = {}

    for sd in pool:
        csd = sip_dir_to_causal(sd)
        b5_dates: Dict[str, int] = {}
        for r in json.loads((sd / "5m.json").read_text(encoding="utf-8")).get("bars", []):
            d_s = str(r["t"])[:10]
            b5_dates[d_s] = b5_dates.get(d_s, 0) + 1
        for b in csd.bars_15m:
            cut = b["end"]
            if cut >= PERIOD_B_CUTOFF_MS or cut < 1780272000000:  # >= 2026-06-01
                continue
            dt_et = datetime.fromtimestamp(cut / 1000.0, tz=ET)
            hm = dt_et.hour * 60 + dt_et.minute
            if not (10 * 60 <= hm <= 15 * 60 + 45):
                continue
            day_s = dt_et.date().isoformat()
            if b5_dates.get(day_s, 0) < 60:
                continue
            frames = csd.causal_frames(cut)
            obs = evaluate_v1_setup(csd.symbol, frames, cut, ltf_frame=15)
            if obs.status == "QUALIFIED" and not _has_same_day_60m_negativity(frames, cut):
                qual_by_day.setdefault(day_s, []).append((sd, cut))
                break
        if len(qual_by_day) >= 3:
            break

    if not qual_by_day:
        raise RuntimeError("No clean non-disputed QUALIFIED RTH session day found in untouched A02 pool")

    # Pick the richest qualified day for pos_session (1 qualified + 5 non-qual full-bar peers on same day)
    pos_day = max(qual_by_day, key=lambda d: len(qual_by_day[d]))
    day_dt = datetime.fromisoformat(pos_day).date()
    win_start = int((datetime(day_dt.year, day_dt.month, day_dt.day, 9, 30, tzinfo=ET).timestamp() - 45 * 86400) * 1000)
    start_cut = int(datetime(day_dt.year, day_dt.month, day_dt.day, 10, 0, tzinfo=ET).timestamp() * 1000)
    end_cut = int(datetime(day_dt.year, day_dt.month, day_dt.day, 16, 0, tzinfo=ET).timestamp() * 1000)

    qual_lead_sd, qual_lead_cut = qual_by_day[pos_day][0]
    pos_peers: List[Path] = []
    zero_candidates_pool = [p for p in pool if p != qual_lead_sd]
    for sd in zero_candidates_pool:
        b5_cnt = sum(1 for r in json.loads((sd / "5m.json").read_text(encoding="utf-8")).get("bars", []) if str(r["t"]).startswith(pos_day))
        if b5_cnt < 60:
            continue
        csd = sip_dir_to_causal(sd)
        has_q = any(
            evaluate_v1_setup(csd.symbol, csd.causal_frames(b["end"]), b["end"], ltf_frame=15).status == "QUALIFIED"
            for b in csd.bars_15m
            if start_cut <= b["end"] <= end_cut
        )
        if not has_q:
            pos_peers.append(sd)
        if len(pos_peers) >= 5:
            break
    if len(pos_peers) < 5:
        raise RuntimeError(f"Found qualified lead on {pos_day} but only {len(pos_peers)} non-qualified full peers")

    pos_chosen = [qual_lead_sd] + pos_peers[:5]
    used_in_b.update(p.name for p in pos_chosen)
    pos_session = (pos_day, win_start, start_cut, end_cut, pos_chosen, 1, [qual_lead_cut])

    # Now pick a distinct RTH day with 6 zero-qualified full-bar symbols
    for zero_day in ("2026-08-05", "2026-08-19", "2026-09-02", "2026-09-16", "2026-07-22"):
        if zero_day == pos_day:
            continue
        zdt = datetime.fromisoformat(zero_day).date()
        z_win = int((datetime(zdt.year, zdt.month, zdt.day, 9, 30, tzinfo=ET).timestamp() - 45 * 86400) * 1000)
        z_start = int(datetime(zdt.year, zdt.month, zdt.day, 10, 0, tzinfo=ET).timestamp() * 1000)
        z_end = int(datetime(zdt.year, zdt.month, zdt.day, 16, 0, tzinfo=ET).timestamp() * 1000)
        z_peers: List[Path] = []
        for sd in pool:
            if sd.name in used_in_b:
                continue
            b5_cnt = sum(1 for r in json.loads((sd / "5m.json").read_text(encoding="utf-8")).get("bars", []) if str(r["t"]).startswith(zero_day))
            if b5_cnt < 60:
                continue
            csd = sip_dir_to_causal(sd)
            has_q = any(
                evaluate_v1_setup(csd.symbol, csd.causal_frames(b["end"]), b["end"], ltf_frame=15).status == "QUALIFIED"
                for b in csd.bars_15m
                if z_start <= b["end"] <= z_end
            )
            if not has_q:
                z_peers.append(sd)
            if len(z_peers) >= 6:
                break
        if len(z_peers) >= 6:
            zero_session = (zero_day, z_win, z_start, z_end, z_peers[:6], 0, [])
            break

    if not (pos_session and zero_session):
        raise RuntimeError("Could not build 1 positive + 1 zero-qualified A02 Part B session")

    order = [pos_session, zero_session]
    rng.shuffle(order)
    sessions_summary: List[Dict[str, Any]] = []
    for idx, (day_str, win_start, start_cut, end_cut, sdirs, q_cnt, q_cuts) in enumerate(order, start=1):
        sid = f"session_{idx}"
        s_dir = owner_dir / "part_b_sessions" / sid
        s_dir.mkdir(parents=True, exist_ok=True)
        manifest = []
        for sd in sdirs:
            sl = export_terminal_slice(sd, sd.name, win_start, end_cut, s_dir / f"{sd.name}.json")
            manifest.append(
                {
                    "market": "US",
                    "symbol": sd.name,
                    "path": sl["path"],
                    "sha256": sl["sha256"],
                    "complete_sessions": sl["complete_sessions"],
                    "partial_sessions": sl["partial_sessions"],
                    "discontinuities": sl["discontinuities"],
                }
            )
        mpath = owner_dir / "part_b_sessions" / f"{sid}_manifest.json"
        msha = atomic_write_json(mpath, manifest)
        sessions_summary.append(
            {
                "session_id": sid,
                "replay_date_et": day_str,
                "start_cutoff_ms": start_cut,
                "end_cutoff_ms": end_cut,
                "manifest_path": str(mpath),
                "manifest_sha256": msha,
                "symbol_count": len(manifest),
                "internal_qualified_count": q_cnt,
                "internal_qualified_cutoffs": q_cuts,
                "has_zero_qualified": q_cnt == 0,
            }
        )

    atomic_write_json(
        owner_dir / "part_b_sealed_summary.json",
        {"schema": "tradinglab.pilot_a02_part_b_summary.v1", "sessions": sessions_summary},
    )
    return {"sessions": len(sessions_summary)}


def main() -> int:
    ctx = ensure_role_b_context()
    data_root = (Path.home() / "TradingLab_Data")
    sip_roots = [data_root / "alpaca_sip", data_root / "alpaca_sip_r3"]
    owner_a02 = ctx.pilot_root / "owner_sealed_a02"
    in_a02 = ctx.inputs_dir / "a02_part_a"

    excluded = load_excluded_symbols() | _a01_used_symbols(ctx.pilot_root)
    rng = random.Random(20261208)

    selected_a, excl_stats = _select_part_a_a02(sip_roots, excluded, rng)
    part_a_meta = _stage_a02_part_a(selected_a, in_a02, owner_a02, rng)

    used_part_a = {r["symbol"] for r in selected_a}
    part_b_meta = _select_and_stage_part_b_a02(sip_roots, excluded, used_part_a, owner_a02, rng)

    # Pre-exam audit record without leaking symbols or answers
    gate_audit = {
        "schema": "tradinglab.pilot_a02_pre_exam_gate.v1",
        "prepared_at_utc": datetime.now(timezone.utc).isoformat(),
        "excluded_a01_plus_prior_symbols": len(excluded),
        "disputed_patterns_excluded": excl_stats,
        "part_a_staged": part_a_meta,
        "part_b_staged": part_b_meta,
        "a01_artifacts_preserved": True,
    }
    atomic_write_json(owner_a02 / "a02_pre_exam_gate_audit.json", gate_audit)
    print(json.dumps(gate_audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
