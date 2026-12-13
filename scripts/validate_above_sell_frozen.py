"""ONE pre-registered check of `c_iv_EXPLORATORY_above_sell_15m_qualified` (track1_audit_v3) on the validation split, owner message 2026-12-13T10:10Z.

Frozen: everything in scripts/audit_track1_edge_and_universe.py as used for that row (15m pattern.above_sell with a verified zone; stop at the pattern low, <= 3%; a prior high at the 2.05R target;
daily and 60m not in an established downtrend; 2R at the next open; fixed target; one open trade per symbol; 0.30% costs; six symbols). Only the dates differ:
signals 2026-08-02..2026-10-01, outcomes on bars up to 2026-10-01 only. Nothing after that date is loaded into a signal or an outcome.

Usage: validate_above_sell_frozen.py reproduce | validate      (`validate` refuses to run if its output file exists)"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_track1_edge_and_universe as A  # noqa: E402

ms = lambda iso: int(datetime.fromisoformat(iso).replace(tzinfo=A.ET).timestamp() * 1000)
mode = sys.argv[1]
out = Path.home() / "Downloads" / "above_sell_validation.json"
if mode == "validate":
    if out.exists():
        raise SystemExit(f"{out} exists: the validation check is run once")
    A.FIRST_MS, A.END_MS = ms("2026-08-02T00:00:00"), ms("2026-10-01T23:59:00")
elif mode != "reproduce":
    raise SystemExit("reproduce | validate")

data = A.ReplayData(Path.home() / "TradingLab_Data" / "alpaca_sip", A.SYMS)
series = {s: A.Series(data, s) for s in A.SYMS}
assert all(s.bars[15][-1]["end"] <= A.END_MS for s in series.values())
_, _, per_pattern = A.build(series, 15)
result = A.row(per_pattern["pattern.above_sell"], series)
report = {"schema": "atie.above_sell_frozen_check.v1", "mode": mode, "signals": "2026-08-02..2026-10-01" if mode == "validate" else "development (<= 2026-08-01)", "symbols": A.SYMS,
          "verified_setups_before_filters": len(per_pattern["pattern.above_sell"]), "result": result}
if mode == "validate":
    out.write_text(json.dumps(report, indent=1))
print(json.dumps(report, indent=1))
