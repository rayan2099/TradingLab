"""One ETF test on local 2020-06..2021-12 daily bars (owner message 2026-12-13T12:52Z). No network, no model; no 2022/2023 file is opened. Committed BEFORE it is run.
None of these rules comes from the teacher. Choices the owner left open are marked (E).

ETFs (22): the 16 the owner named plus the other six SPDR sectors (E). Groups: broad = SPY QQQ IWM DIA EEM; sector = XLE XLF XLK XLV XLI XLP XLU XLB XLY XLRE XLC; other = GLD SLV USO TLT IEF SHY.
Prices are raw; none of them split in the period. Dividends are ignored for trades and benchmarks alike (this understates bond funds).
ETF_1 momentum rotation: the ETF is among the 3 highest 60-day returns of those with a positive one and close > SMA50; and that day it either touched EMA20 and closed above it, or closed above the
      previous 20-day high. Next open; stop 3% under the fill. Exit: trail 2.5 x ATR14, or the first close under SMA50 (out at the next open).
ETF_2 trend pullback: close > SMA50 > SMA200, low <= EMA20, close > EMA20. Next open; stop 3% under the fill. Exit: fixed 3R, or trail. SMA200 exists only from mid-March 2021.
ETF_3 tight range: inside day or narrowest range of 7; close > SMA50 and 60-day return > 0 (E: SMA200 would erase most of H1). Buy stop one cent above that day's high, next day only; stop one cent
      under its low; 1%..3% at the fill. Exit: trail.
TRAIL: highest close since entry - 2.5 x ATR14, set at the close, acts from the next day, never falls. The first stop always stays. Stop before target on one day; gaps fill at the open. With a buy stop,
      an entry-day low under the stop counts as a loss. Trades open on 2021-12-31 are closed at that close.
TRADE ROWS: every signal, one open trade per ETF, no group limit. R = profit / (fill - first stop). Intervals resample entry days.
ACCOUNT: $266.67, risk 0.35% of equity at the stop including costs, no leverage, at most one position per group (so three), highest 60-day return first (E); idle cash earns nothing. `sim_return` and
      `max_drawdown_sim` ignore the 5% halt; `halt_date` is the close at which it would have latched.
RANDOM, per trade: (a) same signal day, another ETF of the same group; (b) same ETF, another day of the same period. Same order geometry and exit, 50 draws each; unfilled draws dropped. (a) tests the
      choice of ETF, (b) the choice of day.
BENCHMARKS from the first to the last day of the period: SPY; 60% SPY + 40% IEF rebalanced daily; SPY held at the strategy's own average invested share.
COSTS: 0.05% a side; sensitivity 0.15% a side.

Usage: track_a_etf.py smoke | run"""
from __future__ import annotations

import collections
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import track_a_daily as T  # noqa: E402

GROUP = {**dict.fromkeys("SPY QQQ IWM DIA EEM".split(), "broad"), **dict.fromkeys("XLE XLF XLK XLV XLI XLP XLU XLB XLY XLRE XLC".split(), "sector"),
         **dict.fromkeys("GLD SLV USO TLT IEF SHY".split(), "other")}
PERIODS = {"H1": ("2021-01-01", "2021-06-30"), "H2": ("2021-07-01", "2021-12-31"), "full 2021": ("2021-01-01", "2021-12-31")}
RISK, CAP, FLOOR, HALT, CAPITAL, DRAWS = 0.0035, 0.03, 0.01, 0.05, 266.67, 50
STRATEGIES = {"ETF_1 trail": ("ETF_1", "trail"), "ETF_1 close<SMA50": ("ETF_1", "sma50"), "ETF_2 3R": ("ETF_2", "3R"), "ETF_2 trail": ("ETF_2", "trail"), "ETF_3 trail": ("ETF_3", "trail")}


def load():
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    rows = collections.defaultdict(list)
    for part in ("warmup2020", "2021"):
        for path in sorted((T.VS / "daily" / part).glob("*.parquet")):
            t = pq.read_table(path)
            for r in t.filter(pc.is_in(t["symbol"], value_set=pa.array(list(GROUP)))).to_pylist():
                rows[r["symbol"]].append((datetime.fromtimestamp(r["t"], T.ET).date().isoformat(), r["o"], r["h"], r["l"], r["c"], r["v"]))
    data = {s: T.arrays(r) for s, r in sorted(rows.items())}
    assert set(data) == set(GROUP) and all(np.array_equal(a["d"], data["SPY"]["d"]) for a in data.values()) and data["SPY"]["d"][-1] == "2021-12-31"
    for a in data.values():
        T.features(a)
    return data


def signals(data):
    """{rule: {symbol: [(i, trigger, stop)]}}; trigger None = next open with the stop 3% under the fill."""
    days = len(data["SPY"]["d"])
    out = {k: collections.defaultdict(list) for k in ("ETF_1", "ETF_2", "ETF_3")}
    for i in range(60, days - 1):
        good = [s for s, a in data.items() if a["ret60"][i] > 0 and a["c"][i] > a["sma50"][i]]
        top = set(sorted(good, key=lambda s: -data[s]["ret60"][i])[:3])
        for s, a in data.items():
            touch = a["l"][i] <= a["ema20"][i] < a["c"][i]
            if s in top and (touch or a["c"][i] > a["hi20p"][i]):
                out["ETF_1"][s].append((i, None, None))
            if touch and a["c"][i] > a["sma50"][i] > a["sma200"][i]:
                out["ETF_2"][s].append((i, None, None))
            if s in good and (a["inside"][i] or a["nr7"][i]):
                out["ETF_3"][s].append((i, a["h"][i] + 0.01, a["l"][i] - 0.01))
    return out


def play(a, i, trigger, stop, exit_):
    """(entry index, fill, first stop, exit index, exit price, still open) or None."""
    o, h, l, c, e = a["o"], a["h"], a["l"], a["c"], i + 1
    if e >= len(c) or (trigger is not None and h[e] < trigger):
        return None
    fill = o[e] if trigger is None else max(o[e], trigger)
    if stop is None:
        stop = fill * (1 - CAP)
    elif not FLOOR - 1e-12 <= (fill - stop) / fill <= CAP + 1e-12:
        return None
    sl, target, top = stop, fill + 3 * (fill - stop) if exit_ == "3R" else np.inf, 0.0
    for j in range(e, len(c)):
        if j > e and o[j] <= sl:
            return e, fill, stop, j, o[j], False
        if l[j] <= sl:
            return e, fill, stop, j, sl, False
        if h[j] >= target:
            return e, fill, stop, j, max(o[j], target) if j > e else target, False
        leave = exit_ == "sma50" and c[j] < a["sma50"][j]
        if exit_ == "trail" and not np.isnan(a["atr"][j]):
            top = max(top, c[j])
            sl = max(sl, top - 2.5 * a["atr"][j])
            leave = sl >= c[j]
        if leave and j + 1 < len(c):
            return e, fill, stop, j + 1, o[j + 1], False
    return e, fill, stop, len(c) - 1, c[-1], True


def net(t, side):
    return (t[4] * (1 - side) - t[1] * (1 + side)) / (t[1] - t[2])


def account(data, sig, exit_, span, side):
    """Daily simulation with the group limit. A slot freed during a day can be used from the next day."""
    cal = data["SPY"]["d"]
    lo, hi = np.searchsorted(cal, span[0]), np.searchsorted(cal, span[1], side="right") - 1
    orders = collections.defaultdict(list)
    for s, xs in sig.items():
        for i, trig, stop in xs:
            if lo <= i <= hi and (t := play(data[s], i, trig, stop, exit_)):
                orders[t[0]].append((-data[s]["ret60"][i], s, t))
    cash, pos, eq, peak, dd, halt, invested, taken, at_halt = CAPITAL, {}, CAPITAL, CAPITAL, 0.0, None, [], 0, None
    for k in range(lo, len(cal)):
        for _r, s, t in sorted(orders.get(k, []), key=lambda x: x[:2]):
            if GROUP[s] in pos:
                continue
            qty = min(eq * RISK / (t[1] * (1 + side) - t[2] * (1 - side)), cash / (t[1] * (1 + side)))
            if qty * t[1] > 1:
                cash -= qty * t[1] * (1 + side)
                pos[GROUP[s]] = (s, t, qty)
                taken += 1
        for g, (s, t, qty) in list(pos.items()):
            if t[3] == k:
                cash += qty * t[4] * (1 - side)
                del pos[g]
        held = sum(q * data[s]["c"][k] for s, _t, q in pos.values())
        eq = cash + held
        if k <= hi:
            invested.append(held / eq)
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak)
        if halt is None and eq <= peak * (1 - HALT):
            halt, at_halt = str(cal[k]), eq / CAPITAL - 1
        if k >= hi and not pos:
            break
    r = lambda x: round(float(x), 4)
    share = float(np.mean(invested))
    c = data["SPY"]["c"]
    spy = c[lo:hi + 1] / c[lo - 1:hi] - 1
    return {"sim_trades": taken, "sim_return": r(eq / CAPITAL - 1), "max_drawdown_sim": r(dd), "halt_date": halt, "return_if_halted": None if at_halt is None else r(at_halt), "average_invested": r(share),
            "spy_at_same_invested_share": r(np.prod(1 + share * spy) - 1)}


def evaluate(data, sig, exit_, span, side, seed=7):
    rng = np.random.default_rng(seed)
    cal = data["SPY"]["d"]
    lo, hi = np.searchsorted(cal, span[0]), np.searchsorted(cal, span[1], side="right") - 1
    trades, day_ctl, time_ctl = [], [], []
    for s in sorted(sig):
        a, free = data[s], -1
        peers = [x for x in GROUP if GROUP[x] == GROUP[s] and x != s]
        for i, trig, stop in sig[s]:
            if not lo <= i <= hi or i < free or (t := play(a, i, trig, stop, exit_)) is None:
                continue
            free = t[3]
            trades.append((s, t))
            up, down = (None, None) if trig is None else (trig / a["c"][i], stop / a["c"][i])

            def draw(b, k):
                return play(b, k, *((None, None) if up is None else (b["c"][k] * up, b["c"][k] * down)), exit_)
            for pool, kept in (([(data[p], i) for p in rng.choice(peers, DRAWS)], day_ctl), ([(a, int(k)) for k in rng.integers(lo, min(hi, len(cal) - 2) + 1, DRAWS)], time_ctl)):
                got = [net(g, side) for b, k in pool if (g := draw(b, k))]
                kept.append(np.mean(got) if got else np.nan)
    acct = account(data, sig, exit_, span, side)
    if not trades:
        return {"n": 0, **acct}
    x = np.array([net(t, side) for _s, t in trades])
    days = np.array([cal[t[0]] for _s, t in trades])
    med = float(np.median([(t[1] - t[2]) / t[1] for _s, t in trades]))
    loss = -x[x < 0].sum()
    r = lambda v: round(float(v), 4)

    def excess(ctl):
        ctl = np.array(ctl)
        ok = ~np.isnan(ctl)
        return r((x - ctl)[ok].mean()), T.interval(days[ok], (x - ctl)[ok], rng)
    (e1, c1), (e2, c2) = excess(day_ctl), excess(time_ctl)
    return {"n": len(x), "win_rate": r((x > 0).mean()), "gross_mean_r": r(np.mean([net(t, 0.0) for _s, t in trades])), "net_mean_r": r(x.mean()), "net_95": T.interval(days, x, rng),
            "profit_factor": r(x[x > 0].sum() / loss) if loss else None, "median_stop_pct": r(100 * med), "ftsr": r(2 * side / med), **acct, "excess_vs_random_etf": e1, "excess_etf_95": c1,
            "excess_vs_random_day": e2, "excess_day_95": c2, "by_group": dict(collections.Counter(GROUP[s] for s, _ in trades)), "open_at_end": sum(t[5] for _s, t in trades),
            "median_days_held": float(np.median([t[3] - t[0] for _s, t in trades]))}


def curve(ret):
    c = np.concatenate([[1.0], np.cumprod(1 + ret)])
    return {"return": round(float(c[-1] - 1), 4), "max_drawdown": round(float(np.max(1 - c / np.maximum.accumulate(c))), 4)}


def main(smoke):
    out = Path.home() / "Downloads" / "track_a_etf.json"
    if out.exists() and not smoke:
        raise SystemExit(f"{out} exists: the test is run once")
    data = load()
    sig = signals(data)
    cal = data["SPY"]["d"]
    if smoke:
        return print({k: {"signals": sum(map(len, v.values())), "in 2021": sum(cal[i] >= "2021" for x in v.values() for i, *_ in x), "first": min(cal[i] for x in v.values() for i, *_ in x)} for k, v in sig.items()})
    report = {"schema": "atie.track_a_etf.v1", "definitions": __doc__, "etfs": GROUP, "benchmarks": {}, "rows": {}}
    for p, span in PERIODS.items():
        lo, hi = np.searchsorted(cal, span[0]), np.searchsorted(cal, span[1], side="right") - 1
        ret = lambda s: data[s]["c"][lo:hi + 1] / data[s]["c"][lo - 1:hi] - 1
        report["benchmarks"][p] = {"SPY": curve(ret("SPY")), "60% SPY + 40% IEF": curve(0.6 * ret("SPY") + 0.4 * ret("IEF"))}
        for label, side in (("0.05% a side", 0.0005), ("0.15% a side SENSITIVITY", 0.0015)):
            for name, (rule, exit_) in STRATEGIES.items():
                report["rows"][f"{p} | {name} | {label}"] = evaluate(data, sig[rule], exit_, span, side)
    out.write_text(json.dumps(report, indent=1, default=float))
    print("rows", len(report["rows"]))


if __name__ == "__main__":
    main(sys.argv[1] == "smoke")
