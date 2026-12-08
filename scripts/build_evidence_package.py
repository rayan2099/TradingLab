"""Write one offline evidence package for a development symbol and cutoff. No model call.

  python scripts/build_evidence_package.py SYMBOL "YYYY-MM-DD HH:MM" <out_dir>     # time is US Eastern
Contents: raw OHLCV (CSV), raw charts (PNG), observations.json (core/perception.py), teacher excerpts with
references, and the V1 scope labelled as owner and engineering restrictions. out_dir must be outside the repository.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import historical_dataset as hd  # noqa: E402
from core.perception import candle_id, observe_lab  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402
from run_dev_research_01 import V1_SCOPE, _excerpts  # noqa: E402

README = """# Evidence package
- `ohlcv_*.csv`, `chart_*.png`: closed candles up to the cutoff. Nothing after it.
- `observations.json`: measurements and candidates computed from those candles. Not conclusions; check and dispute them.
- `METHOD_EXCERPTS.md`: teacher material with references. `V1_SCOPE.md`: owner and engineering restrictions.
No expected answer, engine verdict or outcome is included. Investigate and decide yourself.
"""
CHART_BARS = {1440: 120, 60: 120, 15: 80, 5: 80}


def build(symbol: str, cutoff_ms: int, out: Path) -> dict:
    from render import render  # noqa: PLC0415
    out = out.resolve()
    if out == REPO or REPO in out.parents:
        raise SystemExit("write packages outside the repository")
    _, dev = hd.partitions()
    if symbol not in dev:
        raise SystemExit("only development-partition symbols (never the evaluation reserve)")
    if datetime.fromtimestamp(cutoff_ms / 1000, ET).date() > hd.DEV_LAST:
        raise SystemExit("only the development date window")
    out.mkdir(parents=True, exist_ok=True)
    slice_path = hd.OUT / "dev" / "slices" / f"{symbol}.json"
    sha = hashlib.sha256(slice_path.read_bytes()).hexdigest()
    scratch = tempfile.TemporaryDirectory()  # the replay journal is not evidence
    journal = Path(scratch.name) / "lab.jsonl"
    lab = Lab([{"market": "US", "symbol": symbol, "path": str(slice_path), "sha256": sha}], cutoff_ms, journal,
              discovery_mode=True)
    sym = f"US:{symbol}"
    for frame, keep in CHART_BARS.items():
        bars = lab.chart(sym, frame=frame, limit=keep)["bars"]
        name = "1d" if frame == 1440 else f"{frame}m"
        (out / f"ohlcv_{name}.csv").write_text("candle_id,o,h,l,c,v\n" + "".join(
            f"{candle_id(b, frame)},{b['o']},{b['h']},{b['l']},{b['c']},{int(b['v'])}\n" for b in bars))
        render([{**{k: float(b[k]) for k in "ohlcv"}, "lab": candle_id(b, frame).split(":", 1)[1][5:]} for b in bars],
               str(out / f"chart_{name}.png"), f"{sym} {name} (closed candles up to the cutoff)",
               label_fmt=lambda b: b["lab"])
    observations = observe_lab(lab, sym)
    observations["source"] = {"data_slice_sha256": sha}
    (out / "observations.json").write_text(json.dumps(observations, separators=(",", ":")))
    (out / "README.md").write_text(README)
    (out / "METHOD_EXCERPTS.md").write_text(_excerpts(), encoding="utf-8")
    (out / "V1_SCOPE.md").write_text(V1_SCOPE)
    scratch.cleanup()
    return {f.name: f.stat().st_size for f in sorted(out.iterdir())}


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    when = datetime.strptime(sys.argv[2], "%Y-%m-%d %H:%M").replace(tzinfo=ET)
    print(json.dumps(build(sys.argv[1], int(when.timestamp() * 1000), Path(sys.argv[3])), indent=1))
