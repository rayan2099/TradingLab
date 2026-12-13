"""Structural diagnostic on local data (owner message 2026-12-13T11:41Z). No network, no model, no 2022/2023 file is opened.

Committed BEFORE it is run. Signals, trigger patterns, stop, target, exits, costs and the trend filter are track1 v3's (audit_track1_edge_and_universe.py); this file adds two definitions
and one data adapter. All numbers below are engineering choices made here, not the teacher's.

STRICT MAJOR ZONE  daily or weekly candle that is a swing low (prior bottom) or a later-broken swing high (broken top) with 3 or 5 candles on each side, among the last 120; accepted by
                   atie.methodology.verify_entry; no earlier return to it; before the return price had risen above it by >= 2 x the zone height or >= 5%.
                   Row "strict" = that zone. Row "strict_vol_or_stop" adds: the completing candle's volume is 1st or 2nd of itself and the 20 before, OR the stop is >= 1.5%.
MOD-MP-001         (research/TRADING_RULES_MASTER.json, a moderator experiment, not the teacher) a rise >= 12% over 3..7 daily closes with a day of volume above the 50-day average, the peak
                   1..10 days old; then a pullback: at least 2 closes under the peak close, the low giving back >= 25% of the rise, closes still above where the rise began.
                   15m trigger: first verified bullish pattern of a day in that state, stop <= 3% (one per symbol and day). Daily trigger: a day closing +3% or more on more volume than the day
                   before, stop at its low (not capped at 3%), filled at the next session's open.
Sets: spec = 150 speculative names, 2026-05-15..07-31. caps = 22 large caps through 2026-08-01. 2021 = the first 100 names of the point-in-time 2021Q1 list of the volume study that have a 2021
5m file and no split between 2020-06 and 2021-12; signals in 2021, warm-up from 2020.

Usage: track_a_structural.py smoke | spec | caps | 2021     (a set is run once; smoke prints counts only)"""
from __future__ import annotations

import collections
import gzip
import json
import multiprocessing as mp
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_track1_edge_and_universe as A  # noqa: E402

DATA = Path.home() / "TradingLab_Data"
VS = DATA / "volume_study"
ms = lambda iso: int(datetime.fromisoformat(iso).replace(tzinfo=A.ET).timestamp() * 1000)
V3_ZONES = A.zones_for
ALL_PATTERNS = dict(A.M.BULL_PATTERNS)
PIVOT_WIDTHS, PIVOT_LOOKBACK = (3, 5), 120


def strict_zones(s, sym, e, k, low, trigger, tf=15):
    conf, start = s.bars[tf][e], s.bars[tf][k]["t"]
    for frame in (1440, 10080):
        bars, n = s.bars[frame], s.n(frame, start)
        for w in PIVOT_WIDTHS:
            for rid, key, sign in (("zone.prior_low", "l", -1), ("zone.broken_high", "h", 1)):
                for i in range(n - w - 1, max(w, n - PIVOT_LOOKBACK) - 1, -1):
                    x = bars[i]
                    if low > x["h"] or conf["c"] < x["l"] or not all((bars[i + d][key] - x[key]) * sign <= 0 for d in range(-w, w + 1)):
                        continue
                    zone = {"rule_id": rid, "frame": frame, "origin": [s.ids[frame][i]], "lo": x["l"], "hi": x["h"]}
                    res = A.M.verify_entry({"stop": low, "pretrade": {"zone": zone, "trigger": trigger}}, None, sym, conf["end"])
                    if res["pattern_problems"] or res["zone_problems"] or res["stop_problems"] or res["zone"]["computed_state"] != A.M.STATE_FRESH:
                        continue
                    confirmed = s.index[frame][res["zone"]["break_or_confirmation_candle"]]
                    peak = max((b["h"] for b in bars[confirmed:n]), default=0)
                    if peak - x["h"] >= 2 * (x["h"] - x["l"]) or peak >= 1.05 * x["h"]:
                        return [(rid, frame, True)]
    return []


def mod_days(s):
    """{ET date: True} for days whose state at the PREVIOUS close satisfies MOD-MP-001's rise + volume + pullback."""
    d = s.bars[1440]
    c, v = [b["c"] for b in d], [b["v"] for b in d]
    high_volume = [i >= 50 and v[i] > sum(v[i - 50:i]) / 50 for i in range(len(d))]
    peaks = {}                                                    # peak index -> close where the rise began
    for p in range(7, len(d)):
        for n in range(3, 8):
            if c[p] / c[p - n] - 1 >= 0.12 and any(high_volume[p - n + 1:p + 1]):
                peaks[p] = c[p - n]
                break
    days = set()
    for today in range(1, len(d)):
        last = today - 1
        for p in range(last, max(last - 10, 6), -1):
            if p not in peaks or last - p < 2:
                continue
            base, since = peaks[p], d[p + 1:today]
            if (sum(x["c"] < c[p] for x in since) >= 2 and min(x["l"] for x in since) <= c[p] - 0.25 * (c[p] - base) and min(x["c"] for x in since) > base and max(x["h"] for x in since) <= d[p]["h"]):
                days.add(d[today]["et_date"])
                break
    return days


def mod_signals(s, sym):
    days = mod_days(s)
    b, d = s.bars[15], s.bars[1440]
    intraday, daily, done = [], [], set()
    hint = {"k": 0}
    A.M.Frames = lambda _data, _sym, cutoff: A.Frames(s, cutoff, hint["k"], 15)
    last_bar = {}
    for e in range(len(b)):
        day = A.iso_et(b[e]["t"])[:10]
        last_bar[day] = e
        if day in done or day not in days or e < A.PATTERN_PAD + A.KEY_LOOKBACK or b[e]["end"] < A.FIRST_MS:
            continue

        def check(rid, k, level, low):
            return not A.M.verify_pattern(A.trigger_for(s, k, e, rid, level, low), A.Frames(s, b[e]["end"], k))[0]
        found = A.patterns_at(s, e, check)
        lows = [low for _k, _l, low in found.values() if 0 < (b[e]["c"] - low) / b[e]["c"] <= 0.03]
        if lows:
            done.add(day)
            intraday.append({"symbol": sym, "e": e, "close": b[e]["c"], "stop": min(lows), "stop_pct": (b[e]["c"] - min(lows)) / b[e]["c"]})
    for i in range(1, len(d)):
        day = d[i]["et_date"]
        x, prev = d[i], d[i - 1]
        if day in days and day in last_bar and x["end"] >= A.FIRST_MS and x["c"] / prev["c"] - 1 >= 0.03 and x["v"] > prev["v"] and x["l"] < b[last_bar[day]]["c"]:
            e = last_bar[day]
            intraday_close = b[e]["c"]
            daily.append({"symbol": sym, "e": e, "close": intraday_close, "stop": x["l"], "stop_pct": (intraday_close - x["l"]) / intraday_close})
    return intraday, daily, len(days)


# ------------------------------------------------------------------ data
class Bars:
    """What audit Series needs from a ReplayData: closed frames at a cutoff."""

    def __init__(self, frames):
        self.frames = frames

    def frames_at(self, sym, cutoff):
        return {f: [b for b in v if b["end"] <= cutoff] for f, v in self.frames.items()}


def load_2021(sym, daily_rows, sessions):
    import pyarrow.parquet as pq
    from core import deterministic_engine as de
    five = []
    for year, name in (("warmup2020", f"{sym}.q4"), ("warmup2020", sym), ("2021", sym)):
        p = VS / "intraday" / year / f"{name}.parquet"
        if p.exists():
            five += pq.read_table(p, columns=["t", "o", "h", "l", "c", "v"]).to_pylist()
    five.sort(key=lambda r: r["t"])
    buckets = collections.OrderedDict()
    for r in five:
        t = datetime.fromtimestamp(r["t"], A.ET)
        span = sessions.get(t.date().isoformat())
        minute = t.hour * 60 + t.minute
        if span and span[0] <= minute < span[1]:
            buckets.setdefault((t.date().isoformat(), (minute - span[0]) // 15), []).append(r)
    fifteen = []
    for (day, i), xs in buckets.items():
        start = datetime.fromisoformat(day).replace(tzinfo=A.ET).timestamp() + (sessions[day][0] + 15 * i) * 60
        fifteen.append({"t": int(start * 1000), "end": int((start + 900) * 1000), "o": xs[0]["o"], "h": max(x["h"] for x in xs), "l": min(x["l"] for x in xs), "c": xs[-1]["c"],
                        "v": sum(x["v"] for x in xs), "et_date": day, "short_session_bar": False,
                        "t_iso": datetime.fromtimestamp(start, timezone.utc).isoformat(), "end_iso": datetime.fromtimestamp(start + 900, timezone.utc).isoformat(), "first": i == 0, "last": False})
    daily = []
    for r in sorted(daily_rows, key=lambda r: r["t"]):
        day = datetime.fromtimestamp(r["t"], A.ET).date().isoformat()
        span = sessions.get(day)
        if span:
            at = datetime.fromisoformat(day).replace(tzinfo=A.ET).timestamp()
            daily.append({"t": int(r["t"] * 1000), "end": int((at + span[1] * 60) * 1000), "o": r["o"], "h": r["h"], "l": r["l"], "c": r["c"], "v": r["v"], "et_date": day, "short_session_bar": False})
    return Bars({15: fifteen, 60: de.aggregate_rth_60m_causal(fifteen, cutoff_ms=10 ** 18), 1440: daily})


def sample_2021(n=100):
    universe = json.loads((VS / "universe.json").read_text())["2021Q1"]["picked"]
    split = set()
    for name in ("actions_warmup2020", "actions_2021"):
        actions = json.loads(gzip.open(VS / "reference" / f"{name}.json.gz").read())
        split |= {a.get("symbol") or a.get("old_symbol") for k in ("forward_splits", "reverse_splits", "unit_splits", "stock_dividends") for a in actions.get(k, [])}
    have = [s for s in universe if (VS / "intraday" / "2021" / f"{s}.parquet").exists()]
    return [s for s in have if s not in split][:n], sorted(set(have) & split)


def sessions_2021():
    cal = json.loads(gzip.open(VS / "reference" / "calendar.json.gz").read())
    mins = lambda x: int(x.replace(":", "")[:2]) * 60 + int(x.replace(":", "")[2:4])
    return {r["date"]: (mins(r["open"]), mins(r["close"])) for r in cal if "2020-06-01" <= r["date"] <= "2021-12-31"}


def daily_2021(symbols):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    want = pa.array(sorted(symbols))
    rows = collections.defaultdict(list)
    for year in ("warmup2020", "2021"):
        for p in sorted((VS / "daily" / year).glob("*.parquet")):
            t = pq.read_table(p)
            for r in t.filter(pc.is_in(t["symbol"], value_set=want)).to_pylist():
                rows[r["symbol"]].append(r)
    return rows


# ------------------------------------------------------------------ one symbol
def one(job):
    which, sym, extra = job
    try:
        if which == "2021":
            data = load_2021(sym, *extra)
        else:
            data = A.ReplayData(DATA / ("alpaca_sip_r3" if which == "spec" else "alpaca_sip"), [sym])
        s = A.Series(data, sym)
        if not s.bars[15]:
            return sym, None, "no 15m bars"
        series = {sym: s}
        got = {}
        A.zones_for = strict_zones
        for tf in (15, 60):
            got[f"strict_{tf}"] = A.build(series, tf)[0]
        A.zones_for = V3_ZONES
        if which == "2021":
            got["v3_60"] = A.build(series, 60)[0]
            A.M.BULL_PATTERNS = {"pattern.above_sell": ALL_PATTERNS["pattern.above_sell"]}
            got["above_sell_15"] = A.build(series, 15)[2].get("pattern.above_sell", [])
            A.M.BULL_PATTERNS = ALL_PATTERNS
        if which != "caps":
            got["mod_15"], got["mod_daily"], got["mod_state_days"] = mod_signals(s, sym)
        return sym, s, got
    except Exception as e:
        import traceback
        return sym, None, f"{type(e).__name__}: {e} {traceback.format_exc()[-400:]}"


def run(which, smoke=False):
    A.M_REAL = A.M.Frames
    extra = {}
    meta = {}
    if which == "spec":
        A.END_MS = ms("2026-08-01T23:59:00")
        syms = sorted(p.name for p in (DATA / "alpaca_sip_r3").iterdir() if p.is_dir() and p.name != "SPY")
    elif which == "caps":
        A.END_MS = ms("2026-08-01T23:59:00")
        syms = sorted(p.name for p in (DATA / "alpaca_sip").iterdir() if p.is_dir())
    else:
        A.FIRST_MS, A.END_MS = ms("2021-01-04T00:00:00"), ms("2021-12-31T23:59:00")
        syms, dropped = sample_2021(100)
        sessions, rows = sessions_2021(), daily_2021(syms)
        extra = {x: (rows[x], sessions) for x in syms}
        meta["excluded_for_splits"] = dropped
    if smoke:
        syms = syms[:2]
    out = Path.home() / "Downloads" / f"track_a_structural_{which}.json"
    if out.exists() and not smoke:
        raise SystemExit(f"{out} exists: each set is run once")
    series, got, failed, mod_state = {}, collections.defaultdict(list), {}, 0
    with mp.get_context("fork").Pool() as pool:
        for sym, s, res in pool.imap(one, [(which, x, extra.get(x)) for x in syms]):
            if s is None:
                failed[sym] = res
                continue
            series[sym] = s
            mod_state += res.pop("mod_state_days", 0)
            for k, v in res.items():
                got[k].extend(v)
    if smoke:
        return print(json.dumps({"set": which, "failed": failed, "counts": {k: len(v) for k, v in got.items()}, "mod_state_days": mod_state,
                                 "bars": {k: {f: len(v) for f, v in s.bars.items()} for k, s in series.items()}}))
    assert all(s.bars[15][-1]["end"] <= A.END_MS for s in series.values())
    rows = {}
    for tf in (15, 60):
        pop = got[f"strict_{tf}"]
        rows[f"strict_{tf}m"] = A.row(pop, series, control_draws=10)
        rows[f"strict_vol_or_stop_{tf}m"] = A.row([x for x in pop if x["volume_rank"] <= 2 or x["stop_pct"] >= 0.015], series, control_draws=10)
    if which == "2021":
        rows["baseline_60m"] = A.row(got["v3_60"], series, control_draws=5)
        rows["above_sell_15m"] = A.row(got["above_sell_15"], series, control_draws=10)
    if which != "caps":
        rows["MOD-MP-001_15m_trigger"] = A.row(got["mod_15"], series, control_draws=10, prefiltered=True)
        valid = A.CFG.context.order_valid_minutes
        A.CFG.context.order_valid_minutes = 5 * 24 * 60
        rows["MOD-MP-001_daily_trigger"] = A.row(got["mod_daily"], series, control_draws=10, prefiltered=True)
        A.CFG.context.order_valid_minutes = valid
    first = min(s.bars[15][0]["t"] for s in series.values())
    report = {"schema": "atie.track_a_structural.v1", "set": which, "symbols_used": len(series), "failed_symbols": failed,
              "signals": [datetime.fromtimestamp(max(first, A.FIRST_MS) / 1000, A.ET).date().isoformat(), datetime.fromtimestamp(A.END_MS / 1000, A.ET).date().isoformat()],
              "setups_before_filters": {k: len(v) for k, v in got.items()}, "mod_state_symbol_days": mod_state, **meta, "rows": rows,
              "multiple_comparisons": f"{len(rows)} rows here, on top of every earlier row on these rules"}
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "smoke":
        for w in ("caps", "spec", "2021"):
            run(w, smoke=True)
            A.FIRST_MS = 0
    else:
        run(sys.argv[1])
