"""Data preparation and partition integrity for V2-HYPOTHESIS-01. Offline; writes under ~/TradingLab_Data only.

  python scripts/v2_prepare.py            # builds slices ending 2026-08-31 and universe.json, prints counts
This script (not the experiment runner) uses the older partition helpers, which load the replay server.
The sealed selection is only hashed, never parsed.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import eval_set  # noqa: E402
import historical_dataset as hd  # noqa: E402

OUT = hd.OUT / "v2_01"
ORIGIN = {"FIG", "SMR", "RMBS", "LITE"}  # stocks behind the seven question charts


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    exposed, exposed_dates = hd.exposure_ledger()
    late = {s for s, src in exposed.items() if src <= {"forward", "forward_rehearsal"}}
    have = sorted(p.name for p in hd.SIP.iterdir() if (p / "5m.json").is_file() and p.name != "SPY")
    # the original 12-symbol evaluation reserve, including any later found in forward-test material
    reserve = set(sorted((s for s in have if s not in exposed or s in late), key=lambda s: hd._h("symbol", s))
                  [:hd.EVAL_RESERVE])
    reserve_now, dev = hd.partitions()
    assert set(reserve_now) <= reserve
    frozen = {}
    for symbol, day in eval_set.frozen_symbol_days():
        frozen.setdefault(str(symbol).split(":")[-1], []).append(day.isoformat())
    first_run = {str(s).split(":")[-1] for s in eval_set.used_in_first_run()[0]}
    other_partition = {p.name for p in (hd.DATA / "alpaca_sip").iterdir() if p.is_dir()}

    rows, dropped, latest = [], Counter(), ""
    for symbol in have:
        if symbol in reserve:
            dropped["evaluation_reserve"] += 1
            continue
        if symbol in other_partition:
            dropped["22_stock_validation_set"] += 1
            continue
        group = ("hypothesis_origin" if symbol in ORIGIN else "frozen_case_stock" if symbol in frozen
                 else "first_run_other" if symbol in first_run else "previously_examined" if symbol in exposed
                 else "development_other")
        entry, gaps, _ = hd.build_slice(symbol, hd.DEV_LAST, OUT / "slices")
        if gaps:
            dropped[f"data_gaps_{'previously_examined' if symbol in exposed else 'development'}"] += 1
            continue
        data = json.loads(Path(entry["path"]).read_text())
        latest = max(latest, datetime.fromtimestamp(data["rows"][-1]["t"] / 1000, hd.ET).date().isoformat())
        rows.append({"symbol": symbol, "group": group, "slice_sha256": entry["sha256"],
                     "frozen_days": sorted(frozen.get(symbol, []))})

    sealed = sha(hd.SEALED)
    frozen_manifest = sha(hd.OUT / "eval_set_v1" / "manifest.json")
    integrity = {
        "window_et": [hd.DEV_FIRST.isoformat(), hd.DEV_LAST.isoformat()],
        "latest_candle_date_in_any_slice": latest,
        "sealed_selection_sha256_prefix": sealed[:12],
        "frozen_case_manifest_sha256_prefix": frozen_manifest[:12],
        "symbols_with_5m_data_excluding_SPY": len(have),
        "excluded": dict(dropped),
        "included": len(rows),
        "included_by_group": dict(Counter(r["group"] for r in rows)),
        "reserve_symbols_included": sum(r["symbol"] in reserve for r in rows),
        "validation_set_symbols_included": sum(r["symbol"] in other_partition for r in rows),
        "frozen_case_days_skipped": sum(len(r["frozen_days"]) for r in rows),
        "frozen_case_days_total": sum(map(len, frozen.values())),
        "exposure_ledger_dates_inside_window": sum(hd.DEV_FIRST <= d <= hd.DEV_LAST for d in exposed_dates),
        "exposure_sources_of_included_previously_examined": dict(Counter(
            s for r in rows if r["group"] == "previously_examined" for s in exposed[r["symbol"]])),
    }
    assert latest <= hd.DEV_LAST.isoformat() and not integrity["reserve_symbols_included"]
    (OUT / "universe.json").write_text(json.dumps({"integrity": integrity, "symbols": rows}, indent=1))
    print(json.dumps(integrity, indent=1))


if __name__ == "__main__":
    main()
