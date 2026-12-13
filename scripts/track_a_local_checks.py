"""Three offline Track A checks on data already on disk (owner message 2026-12-13T10:34Z). No network, no model, no 2022/2023 data.

Committed BEFORE it is run, so the specification is fixed. Signal, zone, stop, target, filters and exit code are imported unchanged from audit_track1_edge_and_universe.py (track1 v3);
this file only chooses symbols and dates and, for crypto, supplies the candles.

above16   the frozen row c_iv_EXPLORATORY_above_sell_15m_qualified on the 16 large caps outside the original six: development (<= 2026-08-01) and validation (2026-08-02..10-01), each once.
          Only pattern.above_sell is enumerated (the other patterns cannot change its records); `above16 check` confirms that on the original six (must give n=29, net 0.5123).
spec      the 150 speculative names of alpaca_sip_r3 (SPY excluded), signals on their 15m bars 2026-05-15..2026-08-01. Their evaluation period (2026-09-01 on) is never loaded.
crypto    BTC/ETH/SOL 1h through 2026-08-01 UTC: trigger 1h, zones on 1h, daily and weekly built from the 1h bars, fill at the next 1h open, the same 0.30% costs.

Usage: track_a_local_checks.py above16 check|run | spec | crypto        (a run refuses to overwrite its output)"""
from __future__ import annotations

import collections
import json
import multiprocessing as mp
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_track1_edge_and_universe as A  # noqa: E402

DATA = Path.home() / "TradingLab_Data"
ORIGINAL = list(A.SYMS)
ms = lambda iso: int(datetime.fromisoformat(iso).replace(tzinfo=A.ET).timestamp() * 1000)


def output(name):
    p = Path.home() / "Downloads" / f"track_a_{name}.json"
    if p.exists():
        raise SystemExit(f"{p} exists: each check is run once")
    return p


def one_symbol(job):
    """(symbol, Series, {tf: (setups, fresh, per_pattern)}) for one equity symbol."""
    root, sym, tfs = job
    try:
        series = {sym: A.Series(A.ReplayData(DATA / root, [sym]), sym)}
        if not series[sym].bars[15]:
            return sym, None, "no 15m bars in the window"
        built = {}
        for tf in tfs:
            s, f, pp = A.build(series, tf)
            built[tf] = (s, f, dict(pp))
        return sym, series[sym], built
    except Exception as e:                                      # a symbol that cannot be read is reported, never silently dropped
        return sym, None, f"{type(e).__name__}: {e}"


def equities(root, syms, tfs):
    series, built, failed = {}, {tf: ([], [], collections.defaultdict(list)) for tf in tfs}, {}
    with mp.get_context("fork").Pool() as pool:
        for sym, s, got in pool.imap(one_symbol, [(root, x, tfs) for x in syms]):
            if s is None:
                failed[sym] = got
                continue
            series[sym] = s
            for tf in tfs:
                built[tf][0].extend(got[tf][0])
                built[tf][1].extend(got[tf][1])
                for k, v in got[tf][2].items():
                    built[tf][2][k].extend(v)
    return series, built, failed


def above16(mode):
    full = A.M.BULL_PATTERNS
    A.M.BULL_PATTERNS = {"pattern.above_sell": full["pattern.above_sell"]}
    everyone = sorted(p.name for p in (DATA / "alpaca_sip").iterdir() if p.is_dir())
    if mode == "check":
        series, built, _ = equities("alpaca_sip", ORIGINAL, [15])
        r = A.row(built[15][2]["pattern.above_sell"], series)
        print(json.dumps(r))
        assert r["n"] == 29 and r["net_mean_r"] == 0.5123, r
        return print("REPRODUCED")
    out = output("above_sell_16")
    others = [s for s in everyone if s not in ORIGINAL]
    report = {"schema": "atie.above_sell_16.v1", "symbols": others, "periods": {}}
    for label, first, end in (("development <= 2026-08-01", 0, ms("2026-08-01T23:59:00")), ("validation 2026-08-02..10-01", ms("2026-08-02T00:00:00"), ms("2026-10-01T23:59:00"))):
        A.FIRST_MS, A.END_MS = first, end
        series, built, failed = equities("alpaca_sip", others, [15])
        assert all(s.bars[15][-1]["end"] <= end for s in series.values())
        recs = built[15][2]["pattern.above_sell"]
        report["periods"][label] = {"failed_symbols": failed, "verified_setups_before_filters": len(recs), "qualified": A.row(recs, series),
                                    "no_filters_stop_3pct": A.row([x for x in recs if x["stop_pct"] <= 0.03], series, prefiltered=True)}
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


def summarise(series, built, tfs):
    rows = {}
    for tf in tfs:
        setups, fresh, pp = built[tf]
        clear = [x for x in setups if A.qualifies(x) and A.seller_clear(series[x["symbol"]], x)]
        mains = {"baseline": setups, "a_seller_clearance_2R": clear, "b_stop_at_least_1pct": [x for x in setups if x["stop_pct"] >= 0.01], "b_fresh_zone_only": fresh,
                 "c_confluence_2_or_more": [x for x in setups if x["confluence"] >= 2], "c_volume_rank_3_or_better": [x for x in setups if x["volume_rank"] <= 3],
                 "c_above_sma200": [x for x in setups if x["above_sma200"]]}
        for name, pop in mains.items():
            rows[f"{name}_{tf}m"] = A.row(pop, series, control_draws=5)
        for mode in ("fixed2R", "breakeven_at_1R", "half_at_2R_trail"):
            rows[f"d_{mode}_{tf}m"] = A.row(setups, series, mode=mode, control_draws=5)
        for rid in A.M.BULL_PATTERNS:
            rows[f"pattern {rid}_{tf}m"] = A.row(pp.get(rid, []), series, control_draws=5)
    return rows


def correlation(series, first_ms):
    """Participation ratio of daily-return correlations over the days every symbol has from `first_ms`; with fewer days than symbols it cannot exceed the number of days."""
    rets = {}
    for sym, s in series.items():
        d = s.bars[1440]
        rets[sym] = {d[i]["end"]: d[i]["c"] / d[i - 1]["c"] - 1 for i in range(1, len(d)) if d[i]["end"] >= first_ms}
    days = sorted(set.intersection(*[set(v) for v in rets.values()]))
    z = []
    for sym in series:
        x = [rets[sym][t] for t in days]
        m, sd = statistics.mean(x), statistics.pstdev(x)
        z.append([(v - m) / sd for v in x])
    n = len(z)
    total, off = float(n), 0.0
    for i in range(n):
        for j in range(i + 1, n):
            c = sum(a * b for a, b in zip(z[i], z[j])) / len(days)
            total += 2 * c * c
            off += c
    return {"n_eff": round(n * n / total, 2), "mean_offdiag_corr": round(off / (n * (n - 1) / 2), 4), "days": len(days), "symbols": n}


def spec():
    out = output("speculative")
    A.END_MS = ms("2026-08-01T23:59:00")
    syms = sorted(p.name for p in (DATA / "alpaca_sip_r3").iterdir() if p.is_dir() and p.name != "SPY")
    series, built, failed = equities("alpaca_sip_r3", syms, [15, 60])
    bars = [b for s in series.values() for b in (s.bars[15][0], s.bars[15][-1])]
    assert max(b["end"] for b in bars) <= A.END_MS
    report = {"schema": "atie.track1_speculative.v1",
              "span_15m": [datetime.fromtimestamp(min(b["t"] for b in bars) / 1000, A.ET).date().isoformat(), datetime.fromtimestamp(max(b["end"] for b in bars) / 1000, A.ET).date().isoformat()],
              "symbols_used": len(series), "failed_symbols": failed,
              "correlation_over_the_15m_span": correlation(series, min(b["t"] for b in bars)), "correlation_over_all_daily_history": correlation(series, 0),
              "setups_before_filters": {f"{tf}m": len(built[tf][0]) for tf in built},
              "rows": summarise(series, built, [15, 60]),
              "caveats": ["The universe was screened on 2026-04-01..06-30 daily bars, which overlaps this window (volatility and liquidity selected, names delisted since are missing).",
                          "0.30% round-trip costs understate real spreads and slippage on these names.", "Warm-up and development months of the round 3 protocol only."]}
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


class Crypto:
    """Same attributes as audit Series. The '15m' slot holds the 1h bars: the exit code walks the finest bars there are."""

    def __init__(self, hourly):
        days = collections.OrderedDict()
        for b in hourly:
            days.setdefault(datetime.fromtimestamp(b["t"] / 1000, timezone.utc).date(), []).append(b)
        merge = lambda xs, end: {"t": xs[0]["t"], "end": end, "o": xs[0]["o"], "h": max(x["h"] for x in xs), "l": min(x["l"] for x in xs), "c": xs[-1]["c"], "v": sum(x["v"] for x in xs),
                                 "short_session_bar": False, "et_date": xs[0]["et_date"]}
        daily = [merge(v, v[0]["t"] - v[0]["t"] % 86_400_000 + 86_400_000) for d, v in days.items() if len(v) == 24]
        weeks = collections.OrderedDict()
        for d in daily:
            weeks.setdefault(datetime.fromtimestamp(d["t"] / 1000, timezone.utc).date().isocalendar()[:2], []).append(d)
        weekly = [{**merge(v, v[-1]["end"]), "d0": v[0]["et_date"]} for v in weeks.values() if len(v) == 7]
        self.bars = {15: hourly, 60: hourly, 1440: daily, 10080: weekly}
        self.ends = {f: [b["end"] for b in v] for f, v in self.bars.items()}
        self.ids = {f: [A.MarketView.cid(b, 60 if f == 15 else f) for b in v] for f, v in self.bars.items()}
        self.index = {f: {c: i for i, c in enumerate(v)} for f, v in self.ids.items()}

    def n(self, f, cutoff):
        return A.bisect.bisect_right(self.ends[f], cutoff)


def crypto():
    import pyarrow.feather as feather
    out = output("crypto_1h")
    A.END_MS = int(datetime(2026, 8, 2, tzinfo=timezone.utc).timestamp() * 1000)
    original = A.classify_structure
    A.classify_structure = lambda bars, cut: original(bars[-1500:], cut)          # only recent swings decide the state; the full two-year list per bar is too slow
    series = {}
    for sym in ("BTC", "ETH", "SOL"):
        t = feather.read_table(Path.home() / "Developer" / "trading-lab" / "user_data" / "data" / "binance" / f"{sym}_USDT-1h.feather").to_pylist()
        bars = []
        for r in t:
            start = int(r["date"].timestamp() * 1000)
            if start + 3_600_000 <= A.END_MS:
                bars.append({"t": start, "end": start + 3_600_000, "o": r["open"], "h": r["high"], "l": r["low"], "c": r["close"], "v": r["volume"], "short_session_bar": False,
                             "et_date": datetime.fromtimestamp(start / 1000, A.ET).date().isoformat()})
        series[sym] = Crypto(bars)
    built = {}
    s, f, pp = A.build(series, 60)
    built[60] = (s, f, dict(pp))
    first = min(x.bars[15][0]["t"] for x in series.values())
    report = {"schema": "atie.track1_crypto_1h.v1", "span": [datetime.fromtimestamp(first / 1000, timezone.utc).date().isoformat(), "2026-08-01"], "symbols": list(series),
              "correlation": correlation(series, 0), "setups_before_filters": {"60m": len(s)}, "rows": summarise(series, built, [60]),
              "caveats": ["The methodology is the teacher's for exchange sessions; a 24/7 market has no sessions or opening gaps.", "Spot data, long only, no funding."]}
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    {"above16": lambda: above16(sys.argv[2]), "spec": spec, "crypto": crypto}[sys.argv[1]]()
