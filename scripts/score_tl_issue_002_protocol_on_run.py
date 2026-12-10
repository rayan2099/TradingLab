"""Run the FROZEN TL-ISSUE-002 scoring protocol (scripts/score_tl_issue_002_live_pilot.py, unmodified) on another run directory.
The frozen scorer hard-codes its input paths; this wrapper only substitutes those path constants and its output directory, so the protocol logic is untouched.
Usage: python scripts/score_tl_issue_002_protocol_on_run.py --run-dir DIR [--out-dir DIR]
(--out-dir defaults to the run dir; for a check against the baseline use a copy, because the scorer writes OFFLINE_FORENSIC_SCORE_AUDIT.json.)"""
import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import score_tl_issue_002_live_pilot as S  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=None)
    a = ap.parse_args()
    d = a.run_dir
    if (d / "TL_ISSUE_003_LIVE_VALIDATION_RESULTS.json").exists():
        S.RESULTS_PATH, S.RAW_PATH, S.TOOL_PATH = d / "TL_ISSUE_003_LIVE_VALIDATION_RESULTS.json", d / "TL_ISSUE_003_RAW_MODEL_RESPONSES.jsonl", d / "TL_ISSUE_003_TOOL_CALL_JOURNAL.jsonl"
    else:
        S.RESULTS_PATH, S.RAW_PATH, S.TOOL_PATH = d / "TL_ISSUE_002_LIVE_PILOT_RESULTS.json", d / "TL_ISSUE_002_RAW_MODEL_RESPONSES.jsonl", d / "TL_ISSUE_002_TOOL_CALL_JOURNAL.jsonl"
    S.ART_DIR = a.out_dir or d
    S.ART_DIR.mkdir(parents=True, exist_ok=True)
    return S.main()


if __name__ == "__main__":
    raise SystemExit(main())
