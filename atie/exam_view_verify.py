"""Trusted-operator verifier for the examiner-approved knowledge view and screened expansions (TL-INT-48). The OPERATOR runs this locally on the examiner's allowlist files; it prints COUNTS and DIGESTS only,
never a unit id list (unless --show-missing) and never any text, so the allowlist and the passages are not exposed to the candidate runtime or to the person reading the report.
  python -m atie.exam_view_verify --allowlist units.txt --expansions rule_ids.txt [--expect-digest HEX --convention native_v1|ids_sorted_lf|id_text_sha_lines]
The production library is opened read-only and is never modified."""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "runtime"))
from atie import exam_wire as W  # noqa: E402


def read_ids(p: Path) -> List[str]:
    t = Path(p).read_text(encoding="utf-8").strip()
    if t.startswith("["):
        return [str(x) for x in json.loads(t)]
    return [l.strip() for l in t.splitlines() if l.strip() and not l.startswith("#")]


def verify(lib, unit_ids: List[str], rule_ids: List[str], expect_digest: str = None, convention: str = "native_v1", show_missing: bool = False, expect_commitment: str = None) -> Dict[str, Any]:
    present = [u for u in dict.fromkeys(unit_ids) if u in lib.units]
    missing = [u for u in dict.fromkeys(unit_ids) if u not in lib.units]
    if not present:
        out = {"allowlist_unit_ids_given": len(unit_ids), "distinct": len(set(unit_ids)), "found_in_library": 0, "missing_from_library": len(missing), "view_built": False, "reason": "no allowlisted id is in the library"}
        if show_missing:
            out["missing_ids"] = missing
        return out
    view = W.TeachingView(lib, allowed_unit_ids=present, screened_rule_ids=[r for r in dict.fromkeys(rule_ids) if r in (getattr(lib, "expansions", {}) or {})])
    exp = getattr(lib, "expansions", {}) or {}
    known = [r for r in dict.fromkeys(rule_ids) if r in exp]
    unknown = [r for r in dict.fromkeys(rule_ids) if r not in exp]
    out = {"allowlist_unit_ids_given": len(unit_ids), "distinct": len(set(unit_ids)), "found_in_library": len(present), "missing_from_library": len(missing),
           "authorities_in_view": dict(collections.Counter(lib.units[u]["authority"] for u in present)), "sources_in_view": len(collections.Counter(lib.units[u]["source"].split(":")[0] for u in present)),
           "digests": view.all_digests(), "projection_commitment": view.commitment(), "authority_composition": view.authority_composition(), "expansions_given": len(rule_ids), "expansions_known_to_the_library": len(known), "expansions_unknown": len(unknown),
           "library_unchanged": "read-only: this verifier never writes to the library"}
    if show_missing:
        out["missing_ids"], out["unknown_expansions"] = missing, unknown
    if expect_commitment:
        out["projection_commitment_matches"] = view.commitment() == expect_commitment
    if expect_digest:
        out["expected_digest_matches"] = {c: (d == expect_digest) for c, d in view.all_digests().items()}
        out["selected_convention_matches"] = view.digest(convention) == expect_digest
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--allowlist", required=True); ap.add_argument("--expansions"); ap.add_argument("--library", default=str(Path.home() / "TradingLab_Data" / "knowledge_library"))
    ap.add_argument("--expect-digest"); ap.add_argument("--expect-commitment"); ap.add_argument("--convention", default="native_v1"); ap.add_argument("--show-missing", action="store_true")
    a = ap.parse_args(argv)
    from core.knowledge_library import load_library
    lib = load_library(Path(a.library))
    print(json.dumps(verify(lib, read_ids(Path(a.allowlist)), read_ids(Path(a.expansions)) if a.expansions else [], a.expect_digest, a.convention, a.show_missing, a.expect_commitment), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
