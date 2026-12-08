#!/usr/bin/env python3
"""Resumable Alpaca SIP download for the volume and zone-location study (D-131). 2021-2023 only.

Stores UNADJUSTED bars once, as zstd Parquet, with the corporate-action records beside them. Split adjustment is to
be applied by the study code (not written), using only splits inside the study years. No second adjusted copy.
Refuses to start or continue when free disk space would fall below 5 GB. Prints counts only.

  set -a; source ~/.tradinglab_secrets.env; set +a
  python scripts/acquire_volume_study.py daily    --year 2021 --symbols FILE   # for the universe screen
  python scripts/acquire_volume_study.py intraday --year 2021 --symbols FILE   # 5m regular session
  python scripts/acquire_volume_study.py actions  --year 2021
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
DATA_URL = "https://data.alpaca.markets"
YEARS = (2021, 2022, 2023)          # authorized period; 2021 development, 2022 validation, 2023 reserve
MIN_FREE = 5 * 1000 ** 3
DAILY_BATCH = 200
ACTION_TYPES = "forward_split,reverse_split,stock_dividend,cash_merger,stock_merger,name_change,worthless_removal,spin_off"
OUT = Path.home() / "TradingLab_Data" / "volume_study"


class DiskFloor(RuntimeError):
    pass


def check_disk(path, need=0, free=None):
    probe = Path(path)
    while not probe.exists():
        probe = probe.parent
    free = shutil.disk_usage(probe).free if free is None else free
    if free - need < MIN_FREE:
        raise DiskFloor(f"{free / 1e9:.1f} GB free; at least {MIN_FREE / 1e9:.0f} GB must remain")


def request(path, params):
    """curl, because urllib stalled on some responses here. Keys go through stdin, never the command line."""
    config = "".join(f'header = "{name}: {os.environ[var]}"\n' for name, var in
                     (("APCA-API-KEY-ID", "ALPACA_API_KEY"), ("APCA-API-SECRET-KEY", "ALPACA_SECRET_KEY")))
    url = f"{DATA_URL}{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(6):
        r = subprocess.run(["curl", "-sS", "--compressed", "--max-time", "60", "-K", "-", "-w", "\n%{http_code}", url],
                           input=config, capture_output=True, text=True)
        body, _, status = r.stdout.rpartition("\n")
        if r.returncode == 0 and status == "200":
            time.sleep(0.35)        # stays under the free plan's 200 requests a minute
            return json.loads(body)
        if r.returncode == 0 and status != "429" and status.startswith("4"):
            raise RuntimeError(f"HTTP {status}: not permitted or bad request; stopping")    # never work around
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("request failed after retries; run again to resume")


def pages(path, params, fetch=request):
    token = None
    while True:
        data = fetch(path, dict(params, **({"page_token": token} if token else {})))
        yield data
        token = data.get("next_page_token")
        if not token:
            return


def regular_session(ts):
    t = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(ET)
    return 9 * 60 + 30 <= t.hour * 60 + t.minute < 16 * 60       # the 16:00 bar (closing auction) is left out


def bars(symbols, timeframe, year, fetch=request):
    if year not in YEARS:
        raise ValueError(f"{year} is outside the authorized years {YEARS}")
    params = {"symbols": ",".join(symbols), "timeframe": timeframe, "feed": "sip", "adjustment": "raw",
              "start": f"{year}-01-01T00:00:00Z", "end": f"{year}-12-31T23:59:59Z", "limit": 10000}
    rows = []
    for data in pages("/v2/stocks/bars", params, fetch):
        for symbol, items in (data.get("bars") or {}).items():
            rows += [dict(b, symbol=symbol) for b in items if timeframe == "1Day" or regular_session(b["t"])]
    return rows


def write_parquet(rows, path):
    import pyarrow as pa
    import pyarrow.parquet as pq
    columns = {"symbol": pa.array([r["symbol"] for r in rows], pa.string()),
               "t": pa.array([int(datetime.fromisoformat(r["t"].replace("Z", "+00:00")).timestamp()) for r in rows], pa.int64())}
    for k, kind in (("o", pa.float64()), ("h", pa.float64()), ("l", pa.float64()), ("c", pa.float64()),
                    ("v", pa.int64()), ("n", pa.int64()), ("vw", pa.float64())):
        columns[k] = pa.array([r.get(k) for r in rows], kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    pq.write_table(pa.table(columns), tmp, compression="zstd", compression_level=9)
    tmp.replace(path)


def acquire(kind, year, symbols, out=OUT, fetch=request, free=None):
    """One Parquet file per unit; a unit recorded in the checkpoint with a matching hash is never fetched again."""
    check_disk(out, free=free)
    timeframe, size = ("1Day", DAILY_BATCH) if kind == "daily" else ("5Min", 1)
    symbols = sorted(set(symbols))
    units = [symbols[i:i + size] for i in range(0, len(symbols), size)]
    mark = Path(out) / "checkpoint.json"
    done = json.loads(mark.read_text()) if mark.exists() else {}
    fetched = 0
    for unit in units:
        key = f"{kind}/{year}/{hashlib.sha256(','.join(unit).encode()).hexdigest()[:16]}.parquet"
        path = Path(out) / key
        if key in done and path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == done[key]["sha256"]:
            continue
        check_disk(out, need=50 * 1000 ** 2, free=free)
        rows = bars(unit, timeframe, year, fetch)
        write_parquet(rows, path)
        done[key] = {"rows": len(rows), "symbols": len(unit), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        tmp = mark.with_suffix(".tmp")
        tmp.write_text(json.dumps(done, indent=1))
        tmp.replace(mark)
        fetched += 1
    return {"units": len(units), "fetched": fetched, "skipped": len(units) - fetched}


def acquire_actions(year, out=OUT, fetch=request, free=None):
    check_disk(out, free=free)
    if year not in YEARS:
        raise ValueError(f"{year} is outside the authorized years {YEARS}")
    found = {}
    for data in pages("/v1/corporate-actions", {"types": ACTION_TYPES, "start": f"{year}-01-01",
                                                "end": f"{year}-12-31", "limit": 1000}, fetch):
        for kind, items in (data.get("corporate_actions") or {}).items():
            found.setdefault(kind, []).extend(items)
    path = Path(out) / "actions" / f"{year}.json.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(json.dumps(found).encode()))
    return {k: len(v) for k, v in found.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("kind", choices=("daily", "intraday", "actions"))
    ap.add_argument("--year", type=int, required=True, choices=YEARS)
    ap.add_argument("--symbols", help="JSON list of symbols")
    a = ap.parse_args()
    try:
        if a.kind == "actions":
            print(acquire_actions(a.year))
        else:
            print(acquire(a.kind, a.year, json.loads(Path(a.symbols).read_text())))
    except DiskFloor as e:
        raise SystemExit(f"STOPPED: {e}")


if __name__ == "__main__":
    main()
