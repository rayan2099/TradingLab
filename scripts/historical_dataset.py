"""Offline: exposure ledger, development evidence-sufficiency audit, and sealed evaluation-session selection.

No model calls, no network. Reads local Alpaca SIP data; writes case lists, slices and the sealed selection
under ~/TradingLab_Data/research_historical (never committed). Prints aggregate counts and hashes only.

  python scripts/historical_dataset.py seal    # choose the evaluation session mechanically (once)
  python scripts/historical_dataset.py audit   # audit development symbols and write strata case lists
"""
from __future__ import annotations

import bisect
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

from core.ai_decision_provider import zones_trend  # noqa: E402
from core.deterministic_engine import (detect_broken_high_buyer_zones, evaluate_v1_setup,  # noqa: E402
                                       scan_bullish_fakey_at)
from core.pilot_a01 import export_terminal_slice, load_excluded_symbols  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402
from core.structural_trend import UP_STRUCTURE, build_host_structural_facts, downtrend_fact  # noqa: E402
from core.historical_investigation import decorate, lab_frames  # noqa: E402

HOME = Path.home()
DATA = HOME / "TradingLab_Data"
SIP = DATA / "alpaca_sip_r3"
OUT = DATA / "research_historical"
SEALED = OUT / "owner_sealed_eval" / "session_selection.json"

SEED = "tradinglab-hist-2026-12-08"
HISTORY_START = date(2026, 5, 15)          # first 5m session on disk
DEV_FIRST, DEV_LAST = date(2026, 7, 15), date(2026, 8, 31)   # >= 40 daily bars inside the replay history
EVAL_FIRST, EVAL_LAST = date(2026, 9, 1), date(2026, 11, 25)
EVAL_SYMBOLS = 6
EVAL_RESERVE = 12                          # symbols held back from development altogether
PER_STRATUM = 6


def _ms(d: date, hh: int, mm: int) -> int:
    return int(datetime(d.year, d.month, d.day, hh, mm, tzinfo=ET).timestamp() * 1000)


def _h(*parts) -> str:
    return hashlib.sha256("|".join((SEED, *map(str, parts))).encode()).hexdigest()


def exposure_ledger():
    """Symbols and dates already shown to a model or used to score or tune. Identities only, no labels."""
    symbols, dates = {}, {}

    def add(sym, source):
        symbols.setdefault(str(sym).split(":")[-1], set()).add(source)

    for s in load_excluded_symbols():
        add(s, "v1_audit_or_TL-L003")
    tl = json.loads((DATA / "benchmarks/TL-L003-RESET/dataset_25.json").read_text())
    for c in tl["cases"] if isinstance(tl, dict) else tl:
        add(c["symbol"], "TL-L003")
    pilot = DATA / "role_b_pilot"
    for tag, folder in (("A01", pilot / "owner_sealed"), ("A02", pilot / "owner_sealed_a02")):
        for c in json.loads((folder / "part_a_sealed_key.json").read_text())["cases"]:
            add(c["symbol"], f"{tag}-partA")
            dates.setdefault(datetime.fromtimestamp(c["cutoff_ms"] / 1000, ET).date(), set()).add(f"{tag}-partA")
        for m in sorted((folder / "part_b_sessions").glob("*manifest*.json")):
            d = json.loads(m.read_text())
            for e in d if isinstance(d, list) else d.get("entries", d.get("manifest", [])):
                add(e["symbol"], f"{tag}-partB")
        for s in json.loads((folder / "part_b_sealed_summary.json").read_text())["sessions"]:
            dates.setdefault(date.fromisoformat(s["replay_date_et"]), set()).add(f"{tag}-partB")
    for part in ("dev", "eval"):
        for d in (DATA / "experiments/round3_20261203" / part).iterdir():
            if d.is_dir() and "_" in d.name:
                sym, day = d.name.rsplit("_", 1)
                add(sym, "round3-blind")
                dates.setdefault(date.fromisoformat(day), set()).add("round3-blind")
    for folder in ("forward", "forward_rehearsal"):  # forward-test material
        for f in (DATA / folder).rglob("*"):
            if f.suffix in (".json", ".jsonl") and f.is_file():
                for sym in set(re.findall(r'"symbol"\s*:\s*"(?:US:)?([A-Z]{1,5})"', f.read_text(errors="ignore"))):
                    add(sym, folder)
    return symbols, dates


def partitions():
    """(evaluation reserve, development). Hash order and the reserve boundary were fixed at the first seal;
    forward-test symbols found afterwards are removed from both sides, so nothing moves between them."""
    exposed, _ = exposure_ledger()
    late = {s for s, src in exposed.items() if src <= {"forward", "forward_rehearsal"}}
    ordered = sorted((p.name for p in SIP.iterdir() if (p / "5m.json").is_file() and p.name != "SPY"
                      and (p.name not in exposed or p.name in late)), key=lambda s: _h("symbol", s))
    return ([s for s in ordered[:EVAL_RESERVE] if s not in late],
            [s for s in ordered[EVAL_RESERVE:] if s not in late])


def build_slice(symbol: str, end_day: date, folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{symbol}.json"
    info = export_terminal_slice(SIP / symbol, symbol, _ms(HISTORY_START, 9, 30), _ms(end_day, 16, 0), dest)
    data = json.loads(dest.read_text())
    entry = {"market": "US", "symbol": symbol, "path": str(dest), "sha256": hashlib.sha256(dest.read_bytes()).hexdigest()}
    return entry, len(data["discontinuities"]), info


def seal() -> None:
    if SEALED.exists():
        raise SystemExit(f"Already sealed; sha256={hashlib.sha256(SEALED.read_bytes()).hexdigest()}")
    _, exposed_dates = exposure_ledger()
    spy = json.loads((SIP / "SPY" / "daily.json").read_text())["bars"]
    days = [date.fromisoformat(str(b["t"])[:10]) for b in spy]
    days = [d for d in days if EVAL_FIRST <= d <= EVAL_LAST and d not in exposed_dates]
    day = min(days, key=lambda d: _h("date", d))
    reserve, _ = partitions()
    chosen = []
    for s in reserve:  # completeness only (bar timestamps); prices are not examined
        _, gaps, _ = build_slice(s, day, SEALED.parent / "slices")
        if gaps == 0 and len(chosen) < EVAL_SYMBOLS:
            chosen.append(s)
    SEALED.write_text(json.dumps({"seed": SEED, "date_et": day.isoformat(), "symbols": chosen,
                                  "reserve": reserve, "eligible_dates": len(days)}, indent=1))
    SEALED.chmod(0o400)
    print(json.dumps({"sealed_sha256": hashlib.sha256(SEALED.read_bytes()).hexdigest(),
                      "symbols": len(chosen), "eligible_dates": len(days)}))


def _upto(bars, ends, cut, keep=500):
    i = bisect.bisect_right(ends, cut)
    return bars[max(0, i - keep):i]


def audit() -> None:
    exposed, exposed_dates = exposure_ledger()
    _, dev = partitions()
    count, legacy, states, strata = Counter(), Counter(), Counter(), {}
    gapped = 0
    for sym in dev:
        entry, gaps, _ = build_slice(sym, DEV_LAST, OUT / "dev" / "slices")
        if gaps:
            gapped += 1
            continue
        journal = OUT / "dev" / "journals" / f"{sym}_{entry['sha256'][:8]}.jsonl"
        journal.parent.mkdir(parents=True, exist_ok=True)
        for f in journal.parent.glob(journal.name + "*"):
            f.unlink()
        lab = Lab([entry], _ms(DEV_LAST, 16, 0), journal, discovery_mode=True)
        full = lab_frames(lab, f"US:{sym}")
        # lab_frames keeps the last 500 bars; intraday needs the whole window
        for f in (15, 60):
            full[f] = [decorate(b) for b in lab.feeds[f"US:{sym}"].read_frame(f)]
        ends = {k: [b["end"] for b in v] for k, v in full.items()}
        count["symbols_audited"] += 1
        for bar in full[15]:
            cut = bar["end"]
            when = datetime.fromtimestamp(cut / 1000, ET)
            day = when.date()
            if not DEV_FIRST <= day <= DEV_LAST or day in exposed_dates:
                continue
            grid = (when.hour, when.minute) == (12, 0)
            frames = {k: _upto(v, ends[k], cut) for k, v in full.items()}
            fakey = scan_bullish_fakey_at(frames, 15, cut)
            if not grid and fakey is None:
                continue
            facts = build_host_structural_facts(frames, cut)
            fact = downtrend_fact(facts)
            case = {"symbol": f"US:{sym}", "cutoff_ms": cut, "date": day.isoformat()}
            zones = (detect_broken_high_buyer_zones(frames[60][-120:], "60m", cut)
                     + detect_broken_high_buyer_zones(frames[1440][-120:], "daily", cut))
            if grid:
                count["grid_points"] += 1
                count[f"grid_structure_{fact}"] += 1
                count["grid_daily_bars_min40"] += len(frames[1440]) >= 40
                for key, tf in (("daily", 1440), ("60m", 60)):
                    st = facts["frames"][key]["state"]
                    states[f"{key}:{st}"] += 1
                    lab_dir = zones_trend(frames[tf][-80:], lookback=1)["dir"] if len(frames[tf]) >= 5 else "insufficient"
                    legacy[f"{lab_dir} -> {st}"] += 1
                corrective = any(v["state"] == "CORRECTIVE_IN_UPTREND" for v in facts["frames"].values())
                last = frames[15][-1]["c"]
                in_zone = any(z["lo"] <= last <= z["hi"] for z in zones)
                if corrective and fact == "clear" and in_zone and fakey is None:
                    strata.setdefault("corrective_in_buyer_zone_no_pattern", []).append(case)
                if fact == "unknown" and fakey is None:
                    strata.setdefault("mixed_or_insufficient_structure", []).append(case)
            if fakey is not None:
                count["fakey_cutoffs"] += 1
                count[f"fakey_structure_{fact}"] += 1
                start = fakey["sequence_bars"][0]["t"]
                touched = any(z["broken_at"] <= start and fakey["stop_ref"] <= z["hi"]
                              and fakey["entry_ref"] >= z["lo"] for z in zones)
                obs = evaluate_v1_setup(f"US:{sym}", frames, cut, ltf_frame=15)
                count[f"fakey_engine_{obs.status}"] += 1
                if obs.eligible:
                    count[f"engine_eligible_structure_{fact}"] += 1
                if fact == "present" and obs.eligible:
                    count["disagree_engine_eligible_but_structural_downtrend"] += 1
                name = ("fakey_without_buyer_zone" if not touched else
                        "fakey_in_buyer_zone_structure_clear" if fact == "clear" else
                        "fakey_in_buyer_zone_structure_not_clear")
                count[name] += 1
                strata.setdefault(name, []).append(case)
                for dq in obs.disqualifiers:
                    count[f"fakey_disqualifier_{dq}"] += 1
                if any("seller" in str(dq).lower() for dq in obs.disqualifiers):
                    strata.setdefault("fakey_obstructed_by_seller", []).append(case)
            if grid:
                strata.setdefault("unconditioned_midday", []).append(case)
    chosen = {}
    for name, cases in sorted(strata.items()):
        seen, picks = set(), []
        for c in sorted(cases, key=lambda c: _h(name, c["symbol"], c["cutoff_ms"])):
            if c["symbol"] not in seen:
                seen.add(c["symbol"])
                picks.append(c)
            if len(picks) == PER_STRATUM:
                break
        chosen[name] = {"population": len(cases), "cases": picks}
    cases_path = OUT / "dev" / "development_cases.json"
    cases_path.write_text(json.dumps({"seed": SEED, "strata": chosen}, indent=1))
    report = {
        "exposed_symbols": len(exposed), "exposed_dates": len(exposed_dates),
        "dev_symbols": len(dev), "dev_symbols_excluded_for_data_gaps": gapped,
        "counts": dict(sorted(count.items())),
        "structure_states_at_grid": dict(sorted(states.items())),
        "legacy_label_to_structural_state": dict(sorted(legacy.items())),
        "strata": {k: {"population": v["population"], "selected": len(v["cases"])} for k, v in chosen.items()},
        "development_cases_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
    }
    (OUT / "dev" / "audit_report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    {"seal": seal, "audit": audit}[sys.argv[1]]()
