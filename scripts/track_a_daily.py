"""Daily-bar diagnostic of three candidate families on local data (owner message 2026-12-13T12:31Z). No network, no model. No 2022/2023 file is opened; 2026 stops at 08-01.

Committed BEFORE it is run. None of these rules comes from the teacher. Thresholds the owner did not give are engineering choices, marked (E).

UNIVERSE (point in time, judged at the signal close): raw close >= $5; mean of the last 20 daily close x volume >= $20M; 60 days of history; funds, ETFs, warrants, units and preferreds removed by name.
  2021 = every US ticker of the volume study's 2020-06..2021-12 daily files (splits adjusted from the recorded ratios). 2026 = the 22 large caps and 150 speculative names on disk (already adjusted).
UPTREND: close > SMA50 > SMA200, or 60-day return in the top quarter of that day's universe. (2026 has too little history for SMA200, so only the second test can act there.)
F1 tight base: the signal day is an inside day or the narrowest range of 7 (E); uptrend; buy stop one cent above the 5-day high (E), valid the next day only; stop one cent under the signal
  day's low; stop distance 1%..3% at the fill (the 1% floor (E) removes pinned takeover targets and SPACs, where costs exceed the whole risk).
F2 impulse + pullback: a day up >= 4% on >= 2.5 x the previous 20-day mean volume closing above the previous 20-day (variant 50-day) high; then, within 5 days, an inside day, or a day whose range
  is at most half the impulse day's (E), closing above the impulse day's midpoint (E); buy stop one cent above that day's high, next day only; stop one cent under its low; 1%..3% (5% = sensitivity).
F3 trend: equities in the top-quarter 60-day-return group with close > SMA50, or BTC/ETH/SOL. Entry at the next open after (a) a close above the previous 20-day high, or (b) EMA20 > EMA50, low at or under
  EMA20 and a close above it. Initial stop exactly 3% (5% = sensitivity) under the fill.
EXITS: fixed 2R, fixed 3R, trail to the lowest low of the last 10 days, trail 2 x ATR14 under the highest close. A trail is computed at the close, acts from the next day and never falls.
  Gaps fill at the open; stop before target on the same day. A trade still open at the end of the data is closed at the last close and counted in `open_at_end`.
  With a buy stop the entry day's low may have come before the entry. It is counted as a stop-out; `net_if_entry_day_low_came_first` is the opposite bound.
COSTS 0.15% a side. One open trade per symbol. R = profit / (fill - initial stop).
RANDOM: for each trade, up to 20 draws of a random stock of the same eligible group on the SAME signal day, given the same order scaled to its own close (buy-stop and stop at the same percentages, or the
  next open when the rule buys the open) and the same exit; draws whose order does not fill are dropped. Crypto: same coin, random day of the same period. `excess` = trade minus the mean of its own draws. Intervals resample entry days.
ACCOUNT: $266.67, 1% risk, at most 3 positions, no leverage, most liquid signal first; `max_drawdown_sim` ignores the 5% halt so the strategy can be seen; `halt` gives the day the halt would have latched.

Usage: track_a_daily.py smoke | run"""
from __future__ import annotations

import collections
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "scripts", ROOT, ROOT / "core", ROOT / "runtime"):
    sys.path.insert(0, str(p))
from acquire_volume_study import BAD  # noqa: E402
from atie.config import ATIEConfig  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

ET = ZoneInfo("America/New_York")
DATA = Path.home() / "TradingLab_Data"
VS = DATA / "volume_study"
P = ATIEConfig().portfolio
SIDE = P.costs["commission_pct"] + P.costs["slippage_pct"]
FLOOR, DRAWS = 0.01, 20
EXITS = ("2R", "3R", "trail_10d_low", "trail_2ATR")


# ------------------------------------------------------------------ data: symbol -> dict of arrays (d o h l c v raw)
def arrays(rows):
    rows = sorted(rows)
    d = np.array([r[0] for r in rows])
    m = np.array([r[1:6] for r in rows], float)
    return {"d": d, "o": m[:, 0], "h": m[:, 1], "l": m[:, 2], "c": m[:, 3], "v": m[:, 4], "raw": m[:, 3].copy()}


def load_2021():
    import pyarrow.parquet as pq
    read = lambda name: json.loads(gzip.open(VS / "reference" / name).read())
    cal = {r["date"] for r in read("calendar.json.gz")}
    names, exchange = {}, {}
    for status in ("inactive", "active"):
        for a in read(f"assets_{status}.json.gz"):
            names[a["symbol"]], exchange[a["symbol"]] = a.get("name") or "", a.get("exchange")
    ratio = collections.defaultdict(list)
    for part in ("warmup2020", "2021"):
        acts = read(f"actions_{part}.json.gz")
        for kind in ("forward_splits", "reverse_splits"):
            for a in acts.get(kind, []):
                ratio[a["symbol"]].append((a["ex_date"], a["old_rate"] / a["new_rate"]))
        for a in acts.get("stock_dividends", []):
            ratio[a["symbol"]].append((a["ex_date"], 1 / a["rate"]))
    rows = collections.defaultdict(list)
    for part in ("warmup2020", "2021"):
        for path in sorted((VS / "daily" / part).glob("*.parquet")):
            t = pq.read_table(path, columns=["symbol", "t", "o", "h", "l", "c", "v"]).to_pydict()
            for s, ts, *x in zip(*(t[k] for k in ("symbol", "t", "o", "h", "l", "c", "v"))):
                if BAD.search(names.get(s, "")) or exchange.get(s) in ("ARCA", "BATS"):
                    if s != "SPY":
                        continue
                day = datetime.fromtimestamp(ts, ET).date().isoformat()
                if day in cal and day <= "2021-12-31":
                    rows[s].append((day, *x))
    out = {}
    for s, r in rows.items():
        if len(r) < 61:
            continue
        a = arrays(r)
        own = s
        for ex, f in ratio.get(s, []):
            before = a["d"] < ex
            for k in "ohlc":
                a[k][before] *= f
            a["v"][before] /= f
        # one ticker can be two companies in turn (old AI, then C3.ai): start a new series after a 10-day hole or a close over 5 times the last one. Falls are never cut: they may be real losses.
        gap = np.diff(a["d"].astype("datetime64[D]")).astype(int) > 10
        cuts = [0, *(np.flatnonzero(gap | (a["c"][1:] > 5 * a["c"][:-1])) + 1), len(a["d"])]
        for k, (lo, hi) in enumerate(zip(cuts, cuts[1:])):
            if hi - lo > 60:
                out[own if k == 0 else f"{own}#{k}"] = {key: x[lo:hi].copy() for key, x in a.items()}
    return out


def load_2026():
    out = {}
    for root in ("alpaca_sip_r3", "alpaca_sip"):
        for p in sorted((DATA / root).iterdir()):
            if p.is_dir() and (p / "daily.json").exists():
                bars = json.loads((p / "daily.json").read_text())["bars"]
                r = [(b["t"][:10], b["o"], b["h"], b["l"], b["c"], b["v"]) for b in bars if b["t"][:10] <= "2026-08-01"]
                if len(r) > 60:
                    out[p.name] = arrays(r)
    return out


def load_crypto():
    import pyarrow.feather as feather
    out = {}
    for s in ("BTC", "ETH", "SOL"):
        t = feather.read_table(Path.home() / "Developer" / "trading-lab" / "user_data" / "data" / "binance" / f"{s}_USDT-1h.feather").to_pylist()
        days = collections.defaultdict(list)
        for r in t:
            days[r["date"].astimezone(timezone.utc).date().isoformat()].append(r)
        out[s] = arrays([(d, x[0]["open"], max(r["high"] for r in x), min(r["low"] for r in x), x[-1]["close"], sum(r["volume"] for r in x))
                         for d, x in days.items() if len(x) == 24 and d <= "2026-08-01"])
    return out


# ------------------------------------------------------------------ features known at each close
def roll(x, n, f):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = f(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def ema(x, n):
    out, a = np.empty(len(x)), 2 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    out[:n] = np.nan
    return out


def lag(x):
    return np.concatenate([[np.nan], x[:-1]])


def features(a):
    o, h, l, c, v = (a[k] for k in "ohlcv")
    a["sma50"], a["sma200"] = roll(c, 50, np.mean), roll(c, 200, np.mean)
    a["dv"] = roll(a["c"] * v, 20, np.mean)
    a["ret60"] = np.full(len(c), np.nan)
    a["ret60"][60:] = c[60:] / c[:-60] - 1
    a["hi5"], a["low10"] = roll(h, 5, np.max), roll(l, 10, np.min)
    a["hi20p"], a["hi50p"] = lag(roll(h, 20, np.max)), lag(roll(h, 50, np.max))
    a["vol20p"] = lag(roll(v, 20, np.mean))
    rng = h - l
    a["inside"] = np.concatenate([[False], (h[1:] <= h[:-1]) & (l[1:] >= l[:-1])])
    a["nr7"] = rng <= roll(rng, 7, np.min)
    pc = np.concatenate([[c[0]], c[:-1]])
    a["atr"] = roll(np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc))), 14, np.mean)
    a["ema20"], a["ema50"] = ema(c, 20), ema(c, 50)
    a["chg"] = c / pc - 1
    a["liquid"] = (a["raw"] >= 5) & (a["dv"] >= 20e6) & ~np.isnan(a["ret60"])


def groups(data, crypto):
    """Sets each symbol's `up` and `lead` masks and returns {signal day: [symbols]} for the liquid, uptrend and leader groups."""
    g = {k: collections.defaultdict(list) for k in ("liquid", "up", "lead")}
    cut = {}
    if not crypto:
        by_day = collections.defaultdict(list)
        for s, a in data.items():
            for i in np.flatnonzero(a["liquid"]):
                by_day[a["d"][i]].append(a["ret60"][i])
        cut = {d: np.quantile(x, 0.75) for d, x in by_day.items()}
    for s, a in data.items():
        top = np.array([a["ret60"][i] >= cut.get(a["d"][i], np.inf) for i in range(len(a["d"]))])
        if crypto:
            a["liquid"] = ~np.isnan(a["sma50"])
            a["up"], a["lead"] = a["liquid"], a["liquid"]
        else:
            a["up"] = a["liquid"] & (((a["c"] > a["sma50"]) & (a["sma50"] > a["sma200"])) | top)
            a["lead"] = a["liquid"] & top & (a["c"] > a["sma50"])
        for k in g:
            for i in np.flatnonzero(a[k]):
                if i + 1 < len(a["d"]):
                    g[k][a["d"][i]].append((s, int(i)))
    return g


# ------------------------------------------------------------------ signals: (index, buy-stop trigger or None, stop price or None)
def tight_base(a):
    ok = a["up"] & (a["inside"] | a["nr7"]) & ~np.isnan(a["hi5"])
    return [(int(i), a["hi5"][i] + 0.01, a["l"][i] - 0.01) for i in np.flatnonzero(ok)]


def impulse(a, n):
    prior = a[f"hi{n}p"]
    with np.errstate(invalid="ignore"):
        imp = (a["chg"] >= 0.04) & (a["v"] >= 2.5 * a["vol20p"]) & (a["c"] > prior)
    out = []
    for i in np.flatnonzero(a["liquid"]):
        for j in range(i - 1, max(i - 6, 0), -1):
            if imp[j]:
                r = a["h"][j] - a["l"][j]
                if (a["inside"][i] or a["h"][i] - a["l"][i] <= 0.5 * r) and a["c"][i] >= (a["h"][j] + a["l"][j]) / 2:
                    out.append((int(i), a["h"][i] + 0.01, a["l"][i] - 0.01))
                break
    return out


def trend(a, kind):
    with np.errstate(invalid="ignore"):
        ok = a["c"] > a["hi20p"] if kind == "breakout20" else (a["ema20"] > a["ema50"]) & (a["l"] <= a["ema20"]) & (a["c"] > a["ema20"])
    return [(int(i), None, None) for i in np.flatnonzero(ok & a["lead"])]


def play(a, i, trigger, stop, cap, exit_, gap_ok=False, optimistic=False, floor=FLOOR):
    """Trade signalled at close i. Returns (entry index, fill, initial stop, exit index, exit price, open at end) or None."""
    e = i + 1
    if e >= len(a["c"]):
        return None
    o, h, l, c = a["o"], a["h"], a["l"], a["c"]
    if trigger is None:
        fill = o[e]
    elif h[e] < trigger:
        return None
    else:
        fill = max(o[e], trigger)
    if stop is None:
        stop = fill * (1 - cap)
    elif not floor - 1e-12 <= (fill - stop) / fill <= cap + 1e-12:
        return None
    risk, sl = fill - stop, stop
    target = fill + float(exit_[0]) * risk if exit_ in ("2R", "3R") else np.inf
    top = 0.0
    for j in range(e, len(c)):
        if j > e and o[j] <= sl:
            return e, fill, stop, j, o[j], False
        if l[j] <= sl and not (optimistic and j == e and trigger is not None and c[j] > sl and fill > o[j]):
            return e, fill, stop, j, sl, False
        if h[j] >= target:
            return e, fill, stop, j, max(o[j], target) if j > e else target, False
        if exit_ == "trail_10d_low" and not np.isnan(a["low10"][j]):
            sl = max(sl, a["low10"][j])
        elif exit_ == "trail_2ATR" and not np.isnan(a["atr"][j]):
            top = max(top, c[j])
            sl = max(sl, top - 2 * a["atr"][j])
        if sl >= c[j]:                                            # a trail above the close: out at the next open
            if j + 1 < len(c):
                return e, fill, stop, j + 1, o[j + 1], False
    return e, fill, stop, len(c) - 1, c[-1], True


def r_net(t):
    _e, fill, stop, _x, px, _ = t
    return (px * (1 - SIDE) - fill * (1 + SIDE)) / (fill - stop)


def interval(days, x, rng, draws=2000):
    u, inv = np.unique(days, return_inverse=True)
    if len(u) < 5:
        return None
    s, n = np.bincount(inv, x), np.bincount(inv)
    w = rng.multinomial(len(u), np.ones(len(u)) / len(u), size=draws)
    m = (w @ s) / (w @ n)
    return [round(float(np.quantile(m, 0.025)), 3), round(float(np.quantile(m, 0.975)), 3)]


def account(data, trades, calendar):
    """Net of costs. Positions are valued at each close; a slot or cash freed by an exit is usable from the next day."""
    entries = collections.defaultdict(list)
    for s, t, dv in trades:
        entries[data[s]["d"][t[0]]].append((-dv, s, t))
    cash, pos, peak, dd, halt, curve = P.initial_capital_usd, [], P.initial_capital_usd, 0.0, None, []
    for day in calendar:
        for _dv, s, t in sorted(entries.get(day, []), key=lambda x: x[:2]):
            if len(pos) >= P.max_open_positions:
                break
            eq = curve[-1] if curve else P.initial_capital_usd
            fill, stop = t[1], t[2]
            qty = min(eq * P.risk_per_trade / (fill * (1 + SIDE) - stop * (1 - SIDE)), cash / (fill * (1 + SIDE)))
            if qty * fill > 1:
                cash -= qty * fill * (1 + SIDE)
                pos.append([s, t, qty, fill])
        value = 0.0
        keep = []
        for s, t, qty, last in pos:
            a = data[s]
            if a["d"][t[3]] <= day:
                cash += qty * t[4] * (1 - SIDE)
                continue
            k = np.searchsorted(a["d"], day, side="right") - 1
            value += qty * a["c"][k]
            keep.append([s, t, qty, last])
        pos = keep
        curve.append(cash + value)
        peak = max(peak, curve[-1])
        dd = max(dd, 1 - curve[-1] / peak)
        if halt is None and curve[-1] <= peak * (1 - P.hard_drawdown):
            halt = day
    return {"max_drawdown_sim": round(dd, 4), "sim_return": round(curve[-1] / P.initial_capital_usd - 1, 4) if curve else None, "halt": halt}


def evaluate(data, signals, group, span, cap, exit_, crypto, calendar, seed=7):
    rng = np.random.default_rng(seed)
    first, last = span
    trades, optimistic, ctl = [], [], []
    for s in sorted(signals):
        a, free = data[s], -1
        for i, trig, stop in signals[s]:
            if not first <= a["d"][i] <= last or i < free:
                continue
            t = play(a, i, trig, stop, cap, exit_)
            if t is None:
                continue
            free = t[3]
            trades.append((s, t, float(np.nan_to_num(a["dv"][i]))))
            opt = play(a, i, trig, stop, cap, exit_, optimistic=True)
            optimistic.append(r_net(opt))
            pct, day = (t[1] - t[2]) / t[1], a["d"][i]
            if crypto:
                lo, hi = np.searchsorted(a["d"], first), np.searchsorted(a["d"], last, side="right")
                pool = [(s, int(k)) for k in rng.integers(max(lo, 50), max(hi - 1, lo + 51), DRAWS)]
            else:
                same = group[day]
                pool = [same[k] for k in rng.integers(0, len(same), DRAWS)]
            if trig is None:
                got = [play(data[x], k, None, None, pct, exit_) for x, k in pool]
            else:
                up, down = trig / a["c"][i], stop / a["c"][i]
                got = [play(data[x], k, data[x]["c"][k] * up, data[x]["c"][k] * down, cap, exit_) for x, k in pool]
            ctl.append(np.mean([r_net(g) for g in got if g]) if any(got) else np.nan)
    if not trades:
        return {"n": 0}
    net = np.array([r_net(t) for _s, t, _ in trades])
    gross = np.array([(t[4] - t[1]) / (t[1] - t[2]) for _s, t, _ in trades])
    days = np.array([data[s]["d"][t[0]] for s, t, _ in trades])
    med = float(np.median([(t[1] - t[2]) / t[1] for _s, t, _ in trades]))
    ctl = np.array(ctl)
    good = ~np.isnan(ctl)
    loss = -net[net < 0].sum()
    r3 = lambda x: round(float(x), 4)
    return {"n": len(net), "entry_days": len(set(days)), "win_rate": r3((net > 0).mean()), "gross_mean_r": r3(gross.mean()), "net_mean_r": r3(net.mean()), "net_95": interval(days, net, rng),
            "net_if_entry_day_low_came_first": r3(np.mean(optimistic)), "profit_factor": r3(net[net > 0].sum() / loss) if loss else None, "median_stop_pct": r3(100 * med),
            "ftsr": r3(2 * SIDE / med), "random_net_mean_r": r3(ctl[good].mean()), "excess_net_r": r3((net - ctl)[good].mean()), "excess_95": interval(days[good], (net - ctl)[good], rng),
            "median_days_held": float(np.median([t[3] - t[0] for _s, t, _ in trades])), "net_median_r": r3(np.median(net)), "best_5_share_of_gains": r3(np.sort(net)[-5:].sum() / max(net[net > 0].sum(), 1e-9)),
            "open_at_end": sum(t[5] for _s, t, _ in trades), **account(data, trades, calendar)}


def hold(a, span):
    k = (a["d"] >= span[0]) & (a["d"] <= span[1])
    c = a["c"][k]
    return {"return": round(float(c[-1] / c[0] - 1), 4), "max_drawdown": round(float(np.max(1 - c / np.maximum.accumulate(c))), 4)}


def one_set(name, data, spans, crypto=False, smoke=False):
    for a in data.values():
        features(a)
    spy = data.pop("SPY", None)
    g = groups(data, crypto)
    report = {"symbols_loaded": len(data), "liquid_symbols_ever": sum(bool(a["liquid"].any()) for a in data.values()), "periods": {}}
    sig = {f"F3_{k}": {s: trend(a, k) for s, a in data.items()} for k in ("breakout20", "ema_pullback")}
    if not crypto:
        sig["F1_tight_base"] = {s: tight_base(a) for s, a in data.items()}
        sig.update({f"F2_impulse_{n}d": {s: impulse(a, n) for s, a in data.items()} for n in (20, 50)})
    report["signals"] = {k: sum(map(len, v.values())) for k, v in sig.items()}
    if smoke:
        jumps = sorted(((float(np.max(np.abs(a["chg"][a["liquid"]]))), s) for s, a in data.items() if a["liquid"].any()), reverse=True)[:12]
        spikes = sum(int(np.sum(a["h"][a["liquid"]] > 1.3 * np.maximum(a["o"], a["c"])[a["liquid"]])) for a in data.values())
        return print(name, json.dumps({**{k: v for k, v in report.items() if k != "periods"}, "largest_moves": jumps, "highs_30pct_above_body": spikes,
                                       "span": [min(a["d"][0] for a in data.values()), max(a["d"][-1] for a in data.values())]}))
    everyday = sorted({d for a in data.values() for d in a["d"]})
    for label, span in spans.items():
        end = max(everyday) if span[1] >= max(everyday) else None
        cal = [d for d in everyday if d >= span[0]]
        liquid_days = [len(g["liquid"][d]) for d in cal if span[0] <= d <= span[1] and d in g["liquid"]]
        rows = {}
        for key, signals in sig.items():
            caps = (0.03,) if key.startswith("F1") else (0.03, 0.05)
            exits = EXITS[2:] if key.startswith("F3") else EXITS
            group = g["up" if key.startswith("F1") else "lead" if key.startswith("F3") else "liquid"]
            for cap in caps:
                for x in exits:
                    rows[f"{key} | stop<={cap:.0%}{' SENSITIVITY' if cap > 0.03 else ''} | {x}"] = evaluate(data, signals, group, span, cap, x, crypto, cal)
        first_trade_day = min((d for d in cal if d in g["liquid"]), default=span[0])
        bh_span = (max(span[0], first_trade_day), cal[-1])
        hold_ = {"from_to": list(bh_span)}
        if spy is not None:
            hold_["SPY"] = hold(spy, bh_span)
        if crypto:
            hold_.update({s: hold(a, bh_span) for s, a in data.items()})
        report["periods"][label] = {"signal_days": list(span), "outcomes_until": end or cal[-1], "median_liquid_symbols_per_day": float(np.median(liquid_days)) if liquid_days else 0, "buy_and_hold": hold_, "rows": rows}
        print(name, label, "done", flush=True)
    return report


def main(smoke):
    out = Path.home() / "Downloads" / "track_a_daily.json"
    if out.exists() and not smoke:
        raise SystemExit(f"{out} exists: the diagnostic is run once")
    result = {"schema": "atie.track_a_daily.v1", "definitions": __doc__,
              "us_2026": one_set("2026", load_2026(), {"2026 to 08-01": ("2026-01-01", "2026-08-01")}, smoke=smoke),
              "crypto": one_set("crypto", load_crypto(), {"2024-11 to 2025-12": ("2024-11-01", "2025-12-31"), "2026 to 08-01": ("2026-01-01", "2026-08-01")}, crypto=True, smoke=smoke),
              "us_2021": one_set("2021", load_2021(), {"2021 H1": ("2021-01-01", "2021-06-30"), "2021 H2": ("2021-07-01", "2021-12-31")}, smoke=smoke)}
    if not smoke:
        out.write_text(json.dumps(result, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1] == "smoke")
