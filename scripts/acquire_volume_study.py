#!/usr/bin/env python3
"""Resumable Alpaca SIP acquisition for the volume and zone-location study (D-131, D-132).

Partitions (by folder, by bar date): warmup2020, 2021 development, 2022 validation, 2023 reserve.
Warm-up is daily from 2020-06-01 (120-candle zone history plus the 10-day volume window) and 5-minute from
2020-10-01. Nothing outside 2020-06-01..2023-12-31 is downloaded as price data. 5-minute bars from 09:30 to the
16:00 bar inclusive, so the closing-auction bar is kept; study code classifies bars by the exchange calendar. UNADJUSTED bars, ticker as traded at the time (asof="-"), zstd Parquet, one copy.
Corporate actions from 2024 on are read for TICKER NAMES ONLY, to widen the candidate list (owner-approved).
Refuses to start or continue when free disk space would fall below 5 GB. Prints counts only.

  set -a; source ~/.tradinglab_secrets.env; set +a
  python scripts/acquire_volume_study.py all        # reference, daily, universe, intraday; safe to re-run
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
DATA_URL = "https://data.alpaca.markets"
TRADING_URL = "https://paper-api.alpaca.markets"      # read-only reference lists; no order endpoint is used
FIRST_DAY, LAST_DAY = "2020-06-01", "2023-12-31"
DAILY = {"warmup2020": ("2020-06-01", "2020-12-31"), "2021": ("2021-01-01", "2021-12-31"),
         "2022": ("2022-01-01", "2022-12-31"), "2023": ("2023-01-01", "2023-12-31")}
INTRADAY = dict(DAILY, warmup2020=("2020-10-01", "2020-12-31"))
PREVIOUS = {"2021": "warmup2020", "2022": "2021", "2023": "2022"}
MIN_FREE = 5 * 1000 ** 3
DAILY_BATCH, WORKERS, SPACING = 100, 6, 0.33          # 0.33 s between requests: under 200 a minute
N_PICK, MIN_BARS, MIN_PX, MIN_DV = 150, 55, 5.0, 20e6  # round 3 universe rule (engineering)
ACTION_TYPES = ("forward_split,reverse_split,unit_split,stock_dividend,cash_dividend,spin_off,cash_merger,"
                "stock_merger,stock_and_cash_merger,redemption,name_change,worthless_removal,rights_distribution")
BAD = re.compile(r"\b(ETF|ETN|FUND|TRUST|WARRANT|WARRANTS|UNIT|UNITS|RIGHT|RIGHTS|PREFERRED|PFD|NOTES?|"
                 r"DEPOSITARY SHARES? REPRESENTING|PROSHARES|ISHARES|DIREXION|LEVERAGED|INVERSE|2X|3X)\b", re.I)
OUT = Path.home() / "TradingLab_Data" / "volume_study"


class DiskFloor(RuntimeError):
    pass


class BadSymbol(RuntimeError):
    pass


def check_disk(path, need=0, free=None):
    probe = Path(path)
    while not probe.exists():
        probe = probe.parent
    free = shutil.disk_usage(probe).free if free is None else free
    if free - need < MIN_FREE:
        raise DiskFloor(f"{free / 1e9:.1f} GB free; at least {MIN_FREE / 1e9:.0f} GB must remain")


_lock, _next = threading.Lock(), [0.0]


def _pace():
    with _lock:
        wait = _next[0] - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _next[0] = time.monotonic() + SPACING


def request(path, params, base=DATA_URL):
    """curl, because urllib stalled on some responses here. Keys go through stdin, never the command line."""
    config = "".join(f'header = "{name}: {os.environ[var]}"\n' for name, var in
                     (("APCA-API-KEY-ID", "ALPACA_API_KEY"), ("APCA-API-SECRET-KEY", "ALPACA_SECRET_KEY")))
    url = f"{base}{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(8):
        _pace()
        r = subprocess.run(["curl", "-sS", "--compressed", "--max-time", "90", "-K", "-", "-w", "\n%{http_code}", url],
                           input=config, capture_output=True, text=True)
        body, _, status = r.stdout.rpartition("\n")
        if r.returncode == 0 and status == "200":
            return json.loads(body)
        if r.returncode == 0 and status != "429" and status.startswith("4"):
            bad = re.search(r"invalid symbol: ([A-Z0-9./\-]+)", body)
            if status == "400" and bad:
                raise BadSymbol(bad.group(1))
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


def session_bar(ts):
    t = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(ET)
    return 9 * 60 + 30 <= t.hour * 60 + t.minute <= 16 * 60      # 16:00 bar = closing auction plus 5 minutes after


def bars(symbols, timeframe, start, end, fetch=request):
    if start < FIRST_DAY or end > LAST_DAY or start > end:
        raise ValueError(f"{start}..{end} is outside the authorized period {FIRST_DAY}..{LAST_DAY}")
    symbols = list(symbols)
    while symbols:
        params = {"symbols": ",".join(symbols), "timeframe": timeframe, "feed": "sip", "adjustment": "raw",
                  "asof": "-", "start": f"{start}T00:00:00Z", "end": f"{end}T23:59:59Z", "limit": 10000}
        rows = []
        try:
            for data in pages("/v2/stocks/bars", params, fetch):
                for symbol, items in (data.get("bars") or {}).items():
                    rows += [dict(b, symbol=symbol) for b in items if timeframe == "1Day" or session_bar(b["t"])]
            return rows
        except BadSymbol as e:
            if str(e) not in symbols:
                raise
            symbols.remove(str(e))
    return []


def epoch(ts):
    return int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp())


def write_parquet(rows, path):
    import pyarrow as pa
    import pyarrow.parquet as pq
    rows = sorted(rows, key=lambda r: (r["symbol"], r["t"]))
    columns = {"symbol": pa.array([r["symbol"] for r in rows], pa.string()),
               "t": pa.array([epoch(r["t"]) for r in rows], pa.int64())}
    for k, kind in (("o", pa.float64()), ("h", pa.float64()), ("l", pa.float64()), ("c", pa.float64()),
                    ("v", pa.int64()), ("n", pa.int64()), ("vw", pa.float64())):
        columns[k] = pa.array([r.get(k) for r in rows], kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    pq.write_table(pa.table(columns), tmp, compression="zstd", compression_level=9)
    tmp.replace(path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_checkpoint(out):
    mark = Path(out) / "checkpoint.json"
    return json.loads(mark.read_text()) if mark.exists() else {}


def acquire(kind, units, out=OUT, fetch=request, free=None, workers=WORKERS):
    """units: (period, file name, symbols, start, end). A unit whose file matches its recorded hash is skipped."""
    check_disk(out, free=free)
    timeframe = "1Day" if kind == "daily" else "5Min"
    done, guard, count = load_checkpoint(out), threading.Lock(), [0, 0]

    def one(unit):
        period, name, symbols, start, end = unit
        key = f"{kind}/{period}/{name}.parquet"
        path, asked = Path(out) / key, hashlib.sha256(f"{','.join(symbols)}|{start}|{end}".encode()).hexdigest()
        with guard:
            old = done.get(key)
        if old and old["asked"] == asked and path.exists() and sha(path) == old["sha256"]:
            return
        check_disk(out, need=100 * 1000 ** 2, free=free)
        rows = bars(symbols, timeframe, start, end, fetch)
        write_parquet(rows, path)
        with guard:
            done[key] = {"rows": len(rows), "asked": asked, "sha256": sha(path)}
            tmp = Path(out) / "checkpoint.tmp"
            tmp.write_text(json.dumps(done))
            tmp.replace(Path(out) / "checkpoint.json")
            count[0] += 1
            if count[0] % 50 == 0:
                print(f"  {kind}: {count[0]} files fetched this run, {shutil.disk_usage(out).free / 1e9:.1f} GB free",
                      flush=True)

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, units))
    return {"units": len(units), "fetched": count[0]}


def write_gz(obj, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(json.dumps(obj, sort_keys=True).encode(), mtime=0))


def read_gz(path):
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def actions_between(start, end, fetch=request, types=ACTION_TYPES):
    found = {}
    for data in pages("/v1/corporate-actions", {"types": types, "start": start, "end": end, "limit": 1000}, fetch):
        for kind, items in (data.get("corporate_actions") or {}).items():
            found.setdefault(kind, []).extend(items)
    return found


def tickers_in(actions):
    return {v for items in actions.values() for a in items for k, v in a.items()
            if k.endswith("symbol") and isinstance(v, str) and v}


def reference(out=OUT, free=None):
    """Asset lists, exchange calendar, corporate actions (full inside the period, ticker names only after it)."""
    check_disk(out, free=free)
    ref = Path(out) / "reference"
    for status in ("active", "inactive"):
        path = ref / f"assets_{status}.json.gz"
        if not path.exists():
            raw = request("/v2/assets", {"status": status, "asset_class": "us_equity"}, base=TRADING_URL)
            write_gz([{k: x.get(k) for k in ("symbol", "name", "exchange", "status")} for x in raw], path)
    path = ref / "calendar.json.gz"
    if not path.exists():
        write_gz(request("/v2/calendar", {"start": FIRST_DAY, "end": LAST_DAY}, base=TRADING_URL), path)
    for period, (start, end) in DAILY.items():
        path = ref / f"actions_{period}.json.gz"
        if not path.exists():
            write_gz(actions_between(start, end), path)
            print(f"corporate actions {period} saved", flush=True)
    path = ref / "tickers_after_2023.json.gz"
    if not path.exists():
        later, today = {}, date.today().isoformat()
        for year in range(2024, int(today[:4]) + 1):
            found = actions_between(f"{year}-01-01", min(f"{year}-12-31", today),
                                    types=ACTION_TYPES.replace("cash_dividend,", ""))
            for t in tickers_in(found):
                later[t] = True
            print(f"ticker names {year} read", flush=True)
        write_gz(sorted(later), path)                       # names only; no record or price is kept


def load_reference(out=OUT):
    ref = Path(out) / "reference"
    assets = {}
    for status in ("inactive", "active"):                    # an active record wins over an inactive one
        assets.update({x["symbol"]: x for x in read_gz(ref / f"assets_{status}.json.gz")})
    actions = {}
    for period in DAILY:
        for kind, items in read_gz(ref / f"actions_{period}.json.gz").items():
            actions.setdefault(kind, []).extend(items)
    return assets, actions, read_gz(ref / "tickers_after_2023.json.gz")


def candidates(assets, actions, later):
    names = set(assets) | tickers_in(actions) | set(later)
    return sorted(s for s in names if re.fullmatch(r"[A-Z]{1,5}", s))


def daily_units(symbols):
    return [(period, f"batch{i // DAILY_BATCH:04d}", symbols[i:i + DAILY_BATCH], start, end)
            for period, (start, end) in DAILY.items() for i in range(0, len(symbols), DAILY_BATCH)]


def quarters():
    """(universe quarter, first day, last day, screen window start, screen window end)."""
    def bounds(y, q):
        return f"{y}-{3 * q - 2:02d}-01", f"{y}-{3 * q:02d}-{31 if q in (1, 4) else 30}"
    out = []
    for y in (2021, 2022, 2023):
        for q in (1, 2, 3, 4):
            py, pq = (y, q - 1) if q > 1 else (y - 1, 4)
            out.append((f"{y}Q{q}", *bounds(y, q), *bounds(py, pq)))
    return out


def renames(actions):
    return [(a["old_symbol"], a["new_symbol"], a["process_date"]) for a in actions.get("name_changes", [])
            if a.get("old_symbol") and a.get("new_symbol") and a["old_symbol"] != a["new_symbol"]]


def screen(window_start, window_end, series, assets, actions, later_names):
    """Point-in-time pick from the previous quarter only. series: symbol -> [(day, close, volume)] sorted."""
    changes = renames(actions)
    gone = {o for o, _, d in changes if d <= window_end}
    came = {n: (o, d) for o, n, d in changes if window_start <= d <= window_end}
    # A ticker that changed hands later may carry another company's name today: do not filter it by that name.
    reused = {o for o, _, d in changes if d > window_end} | set(later_names)
    splits = {(a["symbol"], a["ex_date"]) for k in ("forward_splits", "reverse_splits") for a in actions.get(k, [])}
    rows = []
    for symbol, own in series.items():
        if symbol in gone and symbol not in came:
            continue
        info = assets.get(symbol)
        if info and symbol not in reused:
            if BAD.search(info.get("name") or "") or info.get("exchange") in ("ARCA", "BATS"):
                continue
        bars_ = [b for b in own if window_start <= b[0] <= window_end]
        if symbol in came:
            old, day = came[symbol]
            bars_ = [b for b in series.get(old, []) if window_start <= b[0] < day] + [b for b in bars_ if b[0] >= day]
        if len(bars_) < MIN_BARS:
            continue
        price = statistics.median(c for _, c, _ in bars_)
        value = statistics.median(c * v for _, c, v in bars_)
        if price < MIN_PX or value < MIN_DV:
            continue
        moves = [abs(b[1] / a[1] - 1) for a, b in zip(bars_, bars_[1:]) if (symbol, b[0]) not in splits]
        rows.append((statistics.median(moves), symbol))
    rows.sort(key=lambda r: (-r[0], r[1]))
    return [s for _, s in rows[:N_PICK]], len(rows)


def load_daily(out=OUT):
    import pyarrow.parquet as pq
    series = {}
    for path in sorted((Path(out) / "daily").glob("*/*.parquet")):
        d = pq.read_table(path, columns=["symbol", "t", "c", "v"]).to_pydict()
        for s, t, c, v in zip(d["symbol"], d["t"], d["c"], d["v"]):
            series.setdefault(s, []).append((datetime.fromtimestamp(t, ET).date().isoformat(), c, v))
    for s in series:
        series[s].sort()
    return series


def build_universe(out=OUT):
    assets, actions, later = load_reference(out)
    series = load_daily(out)
    result = {}
    for name, first, last, wstart, wend in quarters():
        picked, passing = screen(wstart, wend, series, assets, actions, later)
        successors = [n for o, n, d in renames(actions) if o in picked and first <= d <= last]
        result[name] = {"picked": picked, "successors": sorted(set(successors)), "passing": passing,
                        "not_in_asset_lists": sorted(s for s in picked if s not in assets)}
    path = Path(out) / "universe.json"
    path.write_text(json.dumps(result, indent=1, sort_keys=True))
    return result


def intraday_units(universe):
    """Each universe symbol: the whole year it is used, plus the quarter before it for warm-up."""
    by_year = {}
    for quarter, entry in universe.items():
        by_year.setdefault(quarter[:4], set()).update(entry["picked"], entry["successors"], ["SPY"])
    units = [(year, s, [s], *INTRADAY[year]) for year in sorted(by_year) for s in sorted(by_year[year])]
    for year, symbols in sorted(by_year.items()):
        before = PREVIOUS[year]
        for s in sorted(symbols - by_year.get(before, set())):
            end = DAILY[before][1]
            units.append((before, f"{s}.q4", [s], f"{end[:4]}-10-01", end))
    return units


def run_all(out=OUT):
    reference(out)
    assets, actions, later = load_reference(out)
    symbols = candidates(assets, actions, later)
    print(f"candidates {len(symbols)}", flush=True)
    print("daily", acquire("daily", daily_units(symbols), out), flush=True)
    universe = build_universe(out)
    print("universe sizes", {q: len(v["picked"]) for q, v in universe.items()}, flush=True)
    units = intraday_units(universe)
    print(f"intraday units {len(units)}", flush=True)
    print("intraday", acquire("intraday", units, out), flush=True)
    print("DONE", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("step", choices=("all",))
    ap.parse_args()
    try:
        run_all()
    except DiskFloor as e:
        raise SystemExit(f"STOPPED: {e}")


if __name__ == "__main__":
    main()
