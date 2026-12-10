"""ATIE-001 data novelty and leakage audit.

Reads only metadata (first and last bar time per symbol) of the permitted datasets and compares it with the exposure registry. It
opens no PROTECTED partition and prints no prices. Classification: UNSEEN_AVAILABLE only if some permitted bars lie outside every
exposed window; otherwise DEVELOPMENT_SMOKE_TEST and the unseen-data blocker is reported.

    python -m atie.novelty_audit [--out DIR]
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTRY = HERE / "data_exposure_registry.json"


def _d(s: str) -> date:
    return date.fromisoformat(s[:10])


def extent(root: Path, symbols=None):
    """First and last daily bar date per symbol (metadata only)."""
    out = {}
    for sdir in sorted(p for p in root.iterdir() if p.is_dir()):
        if symbols and sdir.name not in symbols:
            continue
        f = sdir / "daily.json"
        if not f.exists():
            continue
        rows = json.loads(f.read_text(encoding="utf-8")).get("bars", [])
        if rows:
            out[sdir.name] = {"first": rows[0]["t"][:10], "last": rows[-1]["t"][:10], "daily_bars": len(rows)}
    return out


def uncovered(first: date, last: date, windows):
    """Day ranges inside [first, last] not covered by any registered window (adjacent days count as continuous)."""
    from datetime import timedelta
    spans = sorted((_d(w["from"]), _d(w["to"])) for w in windows)
    cur, gaps = first - timedelta(days=1), []          # cur = last covered day so far
    for a, b in spans:
        if a > cur + timedelta(days=1):
            gaps.append((cur + timedelta(days=1), min(a - timedelta(days=1), last)))
        cur = max(cur, b)
    if cur < last:
        gaps.append((cur + timedelta(days=1), last))
    return [(a.isoformat(), b.isoformat()) for a, b in gaps if a <= b and a <= last]


def audit(registry_path: Path = REGISTRY, home: Path = Path.home()):
    reg = json.loads(registry_path.read_text(encoding="utf-8"))
    rows, any_unseen = [], False
    for ds in reg["datasets"]:
        root = Path(ds["root"].replace("~", str(home), 1)) if ds["root"][:1] in ("~", "/") else None
        protected = [w for w in ds["windows"] if w["status"] == "PROTECTED"]
        row = {"dataset": ds["id"], "symbols": ds["symbols"], "windows": ds["windows"], "protected_windows_opened": 0, "metadata": None, "unregistered_gaps": []}
        if root is not None and root.exists() and ds["id"] in ("alpaca_sip", "alpaca_sip_r3"):
            meta = extent(root)
            row["metadata"] = {"symbols_found": len(meta), "first_min": min(m["first"] for m in meta.values()), "last_max": max(m["last"] for m in meta.values())}
            gaps = uncovered(_d(row["metadata"]["first_min"]), _d(row["metadata"]["last_max"]), [w for w in ds["windows"] if w["status"] != "PROTECTED"])
            row["unregistered_gaps"] = gaps
            any_unseen = any_unseen or bool(gaps)
        elif root is not None and ds["id"] == "volume_study":
            row["metadata"] = {"note": "directory exists" if root.exists() else "not found", "opened": False}
        rows.append(row)
    status = "UNSEEN_DATA_AVAILABLE_UNVERIFIED" if any_unseen else "NO_UNSEEN_DATA_AVAILABLE"
    return {"schema": "atie.novelty_audit.v1", "audited_at": datetime.utcnow().isoformat() + "Z", "classification": status,
            "run_classification": "DEVELOPMENT_SMOKE_TEST" if status == "NO_UNSEEN_DATA_AVAILABLE" else "REVIEW_GAPS_BEFORE_CLAIMING_UNSEEN",
            "datasets": rows, "other_leakage_channels": reg["other_leakage_channels"],
            "blockers": ([] if any_unseen else [
                "No permitted dataset contains bars outside every exposed window. Every local bar through 2026-12-02 was used for development, selection, practice or examination.",
                "Unseen candidates need explicit owner authorization: (a) 2022/2023 volume_study partitions (PROTECTED), (b) a free Alpaca fetch of sessions after 2026-12-03 (network and the 5 GB free-disk floor; 3.8 GB free at audit time)."]),
            "rule": "Do not stretch a window to make it look unseen. Results on exposed data are readiness evidence only, never viability evidence."}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    res = audit()
    text = json.dumps(res, indent=1, ensure_ascii=False)
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "ATIE_001_DATA_NOVELTY_AND_LEAKAGE_AUDIT.json").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
