"""D-127 financial robustness audit of V2-HYPOTHESIS-01. Offline arithmetic on the frozen signals.

  PYTHONPATH=scripts:. python scripts/v2_audit_report.py
Reads the frozen run, changes nothing in it, and fills the marked tables of
docs/V2_01_ROBUSTNESS_AUDIT_2026-12-08.md. Per-trade rows go to a private folder. Every figure is post hoc.
"""
from __future__ import annotations

import bisect
import csv
import json
import pickle
import random
import re
import statistics as st
from collections import Counter, defaultdict
from datetime import datetime

import v2_experiment as x
from core import v2_audit as va
from core import v2_outcomes as vo

OUT = x.OUT.parent / "v2_01_audit"
REPORT = x.REPO / "docs" / "V2_01_ROBUSTNESS_AUDIT_2026-12-08.md"
SC = vo.SCENARIOS
FOCUS = {"C5": "C5_combined_60m_not_down|daily_up_60m_not_down:1|any",
         "C6": "C6_combined_daily_only|daily_up_60m_info_only:1|any"}
V1_ZONES = x.v2.V1_ZONES


def table(head, rows):
    cell = lambda v: "–" if v is None else (f"{v:+.2f}" if isinstance(v, float) else str(v))
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                     + ["| " + " | ".join(cell(v) for v in r) + " |" for r in rows])


def money(trades, cost="base"):
    values = [va.price(t, **SC[cost])["net_r"] for t in trades]
    if not values:
        return {"n": 0, "wins": 0, "sum": 0.0, "mean": None, "median": None, "pf": None, "pct": None}
    gains, losses = sum(v for v in values if v > 0), -sum(v for v in values if v < 0)
    return {"n": len(values), "wins": sum(v > 0 for v in values), "sum": float(sum(values)),
            "mean": st.mean(values), "median": st.median(values),
            "pf": gains / losses if losses else None,
            "pct": st.mean(va.price(t, **SC[cost])["net_pct"] for t in trades)}


def r(t, cost="base"):
    return va.price(t, **SC[cost])["net_r"]


def interval(trades, key):
    if len(trades) < x.MIN_FOR_PRELIMINARY:
        return None
    groups = defaultdict(list)
    for t in trades:
        groups[t[key]].append(r(t))
    rng, names, means = random.Random(1), sorted(groups), []
    for _ in range(4000):
        means.append(st.mean(v for k in rng.choices(names, k=len(names)) for v in groups[k]))
    means.sort()
    return f"{means[99]:+.2f} to {means[3899]:+.2f}"


def ident(t):
    return (t["symbol"], t["cut"], t["stop"])


def compute():
    frozen = x.require_frozen()
    data = pickle.loads((x.OUT / "signals.pkl").read_bytes())
    original = json.loads((x.OUT / "results.json").read_text())
    if data["manifest"] != frozen or original["manifest_sha256"] != frozen:
        raise SystemExit("not the frozen run")
    original = original["results"]
    paths = {}
    for row in x.universe()["symbols"]:
        bars = x.load_frames(row["symbol"], row["slice_sha256"])[5]
        paths[row["symbol"]] = (bars, [b["t"] for b in bars])

    def path_of(symbol, cut):
        bars, starts = paths[symbol]
        i = bisect.bisect_left(starts, cut)
        return bars[i:i + 400]

    def run(eligible, slip, first=False, mode="hold"):
        return va.sequence(eligible, path_of, lambda p, s: va.walk(p, s, slip, first, mode))

    views, checked = {}, 0
    for config in x.CONFIGS:
        for trend, bound in x.views(config):
            name = x.label(config, trend, bound)
            view = x.evaluate_view(config, data["symbols"], trend, bound)
            eligible = view["eligible"]
            old = {}
            # 1. reproduce all four frozen runs exactly with the separated walk and pricing
            for key, cost, first in (("low_cost", "low_cost", False), ("base", "base", False),
                                     ("stress", "stress", False), ("first", "base", True)):
                theirs, tally = x.run_trades(eligible, path_of, cost, first)
                mine, my_tally, _ = run(eligible, SC[cost]["slip"], first)
                same = (dict(tally) == my_tally and len(theirs) == len(mine) and all(
                    (a["symbol"], a["cut"], a["net_r"], a["reason"], a["exit_end"])
                    == (b["symbol"], b["cut"], r(b, cost), b["reason"], b["exit_end"]) for a, b in zip(theirs, mine)))
                if not same:
                    raise SystemExit(f"reproduction failed: {name} {key}")
                old[key] = mine
                checked += len(mine)
            stored = original[name]["performance"]["base"]
            if stored["n"] != len(old["base"]) or (stored["n"] and abs(stored["mean_net_r"] - money(old["base"])["mean"]) > 0.001):
                raise SystemExit(f"stored result differs: {name}")
            # 2. corrected: one trade set and one set of levels (primary), costs applied afterwards
            hold, tally, unresolved = run(eligible, SC["base"]["slip"])
            for t in hold:
                if not r(t, "stress") <= r(t, "base") <= r(t, "low_cost"):
                    raise SystemExit("costs not monotonic")
            intraday, i_tally, i_open = run(eligible, SC["base"]["slip"], mode="intraday")
            by_id = {(s[0], s[2], s[4]): s for s in eligible}
            same_trades = []
            for t in hold:
                s = by_id[ident(t)]
                res = va.walk(path_of(s[0], s[2]), s[4], SC["base"]["slip"], mode="intraday")
                if res["status"] == "complete":
                    same_trades.append({**t, **res})
            views[name] = {
                "config": config, "view": view, "eligible": eligible, "hold": hold, "tally": tally,
                "unresolved": unresolved, "old": old, "intraday": intraday, "i_tally": i_tally,
                "at_close": run(eligible, SC["base"]["slip"], mode="intraday_close")[0],
                "same_trades": same_trades, "unslipped": run(eligible, 0.0)[0]}
    return views, data, checked


def shown_names(views):
    def sig(v):
        return (len(v["eligible"]), [(ident(t), t["exit"]) for t in v["hold"]], [ident(t) for t in v["intraday"]])
    return [k for k in views if not (k.endswith("|all") and sig(views[k]) == sig(views[k[:-3] + "any"]))]


def short(name):
    return name.replace("|any", "").replace("|", " · ")


def overnight_r(t):
    return t["overnight_move"] / t["risk"]


def build(views, data, checked):
    names = shown_names(views)
    t = {}
    t["checked"] = f"{checked:,} hypothetical trades across {len(views)} views and the four original runs: identical."

    rows = []
    for k in names:
        v = views[k]
        rows.append([short(k), v["view"]["funnel"].get("eligible_opportunities", 0), len(v["eligible"]),
                     v["tally"].get("duplicate_same_sweep_low", 0), v["tally"].get("skipped_trade_already_open", 0),
                     v["tally"].get("skipped_fill_risk", 0), len(v["hold"]), len(v["unresolved"]),
                     len(v["intraday"]), len(v["i_tally"]) and v["i_tally"].get("skipped_no_time", 0),
                     v["i_tally"].get("incomplete", 0)])
    t["counts"] = table(["View", "Eligible opportunities", "Eligible closes", "Same-sweep duplicates",
                         "Skipped: trade open", "Skipped: fill risk > 3%", "Completed", "Unresolved",
                         "Intraday completed", "Intraday: no time left", "Intraday unresolved"], rows)
    rows = []
    for k in names:
        v = views[k]
        b, i = money(v["hold"]), money(v["intraday"])
        rows.append([short(k), b["n"], b["wins"], b["mean"], b["median"], b["pf"], b["pct"],
                     money(v["hold"], "low_cost")["mean"], money(v["hold"], "stress")["mean"],
                     st.mean(map(overnight_r, v["hold"])) if v["hold"] else None,
                     i["n"], i["mean"], i["median"], money(v["intraday"], "stress")["mean"]])
    t["money"] = table(["View", "n", "Wins", "Mean R", "Median R", "Profit factor", "Mean % of price",
                        "Low cost R (corrected)", "Stress R (corrected)", "Overnight gaps, R per trade",
                        "Intraday n", "Intraday mean R", "Intraday median R", "Intraday stress R"], rows)

    rows = []
    for k in names:
        v = views[k]
        old_base = {(a["symbol"], a["cut"], a["stop"]): a for a in v["old"]["base"]}
        old_stress = {(a["symbol"], a["cut"], a["stop"]): a for a in v["old"]["stress"]}
        shared = old_base.keys() & old_stress.keys()
        if not old_base:
            continue
        rows.append([short(k), len(old_base), len(shared), len(old_base.keys() - old_stress.keys()),
                     len(old_stress.keys() - old_base.keys()),
                     sum((old_base[s]["exit_end"], old_base[s]["reason"]) != (old_stress[s]["exit_end"], old_stress[s]["reason"]) for s in shared),
                     money(v["old"]["base"])["mean"], money(v["old"]["stress"], "stress")["mean"],
                     money(v["hold"], "stress")["mean"],
                     money(v["old"]["low_cost"], "low_cost")["mean"], money(v["hold"], "low_cost")["mean"]])
    t["stress"] = table(["View", "Primary trades", "Also in old stress run", "Dropped by old stress",
                         "Added by old stress", "Shared with a different exit", "Primary mean R", "Stress, ORIGINAL",
                         "Stress, CORRECTED", "Low cost, ORIGINAL", "Low cost, CORRECTED"], rows)

    f = {s: views[k] for s, k in FOCUS.items()}
    two = ["Measure", *f]
    per = lambda fn: [fn(v) for v in f.values()]
    total = lambda ts, fn: float(sum(map(fn, ts)))
    t["decompose"] = table(two, [
        ["Completed trades", *per(lambda v: len(v["hold"]))],
        ["Movement inside regular sessions (sum R)", *per(lambda v: total(v["hold"], lambda a: a["regular_move"] / a["risk"]))],
        ["Overnight gaps while holding (sum R)", *per(lambda v: total(v["hold"], overnight_r))],
        ["Fees and slippage (sum R)", *per(lambda v: -total(v["hold"], lambda a: va.price(a, **SC["base"])["fee_r"] + va.price(a, **SC["base"])["slip_r"]))],
        ["Net (sum R)", *per(lambda v: total(v["hold"], r))]])
    rows = []
    for s, v in f.items():
        for label, sel in (("Closed the same session", lambda a: a["exit_date"] == a["entry_date"]),
                           ("Carried over at least one night", lambda a: a["exit_date"] != a["entry_date"])):
            m = money([a for a in v["hold"] if sel(a)])
            rows.append([s, label, m["n"], m["wins"], m["sum"], m["mean"], m["median"]])
    t["carried"] = table(["Config", "Group", "n", "Wins", "Sum R", "Mean R", "Median R"], rows)
    kinds = ["touch_target", "intraday_gap_target", "overnight_gap_target", "touch_stop", "intraday_gap_stop",
             "overnight_gap_stop", "time"]
    rows = []
    for kind in kinds:
        row = [kind.replace("_", " ")]
        for v in f.values():
            sel = [a for a in v["hold"] if a["exit_kind"] == kind]
            beyond = (total(sel, lambda a: (a["exit"] - (a["target"] if kind.endswith("target") else a["stop"])) / a["risk"])
                      if "gap" in kind else None)
            row += [len(sel), total(sel, r), beyond]
        rows.append(row)
    t["exits"] = table(["Exit", "C5 n", "C5 sum R", "C5 R beyond the level", "C6 n", "C6 sum R", "C6 R beyond the level"], rows)
    rows = []
    for s, v in f.items():
        for label, sel in (("Signal during the session (next 5m open)", lambda a: not at_close(a)),
                           ("Signal at 16:00, filled next morning", at_close)):
            part = [a for a in v["hold"] if sel(a)]
            gaps = [(a["entry"] - a["mother"]["facts"][v["config"].zones]["entry"]) / a["risk"] for a in part]
            m = money(part)
            rows.append([s, label, m["n"], m["sum"], m["mean"], st.mean(gaps) if gaps else None,
                         max(map(abs, gaps)) if gaps else None])
    t["entry"] = table(["Config", "Entry", "n", "Sum R", "Mean R", "Mean entry gap from signal close (R)", "Largest (R)"], rows)

    rows = []
    for s, v in f.items():
        shared = {ident(a) for a in v["hold"]} & {ident(a) for a in v["intraday"]}
        for label, trades in (("Original (up to 3 more sessions)", v["hold"]),
                              ("Intraday, same original trades", v["same_trades"]),
                              ("Intraday, own sequence (main)", v["intraday"]),
                              ("Intraday at closing price (bound)", v["at_close"])):
            m = money(trades)
            rows.append([s, label, m["n"], m["wins"], m["sum"], m["mean"], m["median"], m["pf"],
                         money(trades, "low_cost")["mean"], money(trades, "stress")["mean"],
                         interval(trades, "symbol"), interval(trades, "day")])
        t.setdefault("shared", [])
        t["shared"].append(f"{s}: the intraday sequence has {len(v['intraday'])} trades, {len(shared)} also in the original and "
                           f"{len(v['intraday']) - len(shared)} that the original skipped or left unresolved.")
        t.setdefault("intraday_exits", [])
        t["intraday_exits"].append(f"{s} intraday exits: " + ", ".join(f"{k.replace('_', ' ')} {n}" for k, n in Counter(a["exit_kind"] for a in v["intraday"]).most_common()) + ".")
    t["shared"] = " ".join(t["shared"])
    t["intraday_exits"] = " ".join(t["intraday_exits"])
    t["intraday"] = table(["Config", "Outcome rule", "n", "Wins", "Sum R", "Mean R", "Median R", "Profit factor",
                           "Low cost", "Stress", "95% range, by stock", "95% range, by session"], rows)

    rows = []
    for s, v in f.items():
        for rule, trades in (("original", v["hold"]), ("intraday", v["intraday"])):
            for unit, key in (("R", "net_r"), ("% of price", "net_pct")):
                values = sorted((va.price(a, **SC["base"])[key] for a in trades), reverse=True)
                for k in (1, 3, 5, 10):
                    top, rest = sum(values[:k]), values[k:]
                    gains = sum(a for a in values if a > 0)
                    losses = -sum(a for a in rest if a < 0)
                    rows.append([s, rule, unit, k, float(top), f"{100 * top / gains:.0f}%", float(sum(values)),
                                 float(sum(rest)), st.mean(rest), st.median(rest),
                                 sum(a for a in rest if a > 0) / losses if losses else None])
    t["top"] = table(["Config", "Rule", "Unit", "Best k trades", "Their sum", "Share of all gains", "Net, all",
                      "Net without them", "Mean without", "Median without", "Profit factor without"], rows)

    for key, field, word in (("stocks", "symbol", "stocks"), ("sessions_summary", "day", "sessions")):
        rows = []
        for s, v in f.items():
            for rule, trades in (("original", v["hold"]), ("intraday", v["intraday"])):
                sums, n = defaultdict(float), Counter()
                for a in trades:
                    sums[a[field]] += r(a)
                    n[a[field]] += 1
                ordered = sorted(sums.values(), reverse=True)
                gains = sum(a for a in ordered if a > 0)
                rows.append([s, rule, len(sums), sum(a > 0 for a in ordered), sum(a <= 0 for a in ordered),
                             max(n.values()), st.median(ordered),
                             *[f"{100 * sum(ordered[:k]) / gains:.0f}%" for k in (1, 3, 5)],
                             *[float(sum(ordered[k:])) for k in (1, 3, 5)]])
        t[key] = table(["Config", "Rule", f"{word.title()} traded", "Positive", "Zero or negative", f"Most trades in one",
                        "Median net R", "Best 1 share of gains", "Best 3", "Best 5", "Net without best 1",
                        "without best 3", "without best 5"], rows)
    days = sorted({b for v in f.values() for b in [a["day"] for a in v["hold"] + v["intraday"]]})
    rows = []
    for day in days:
        row = [day]
        for v in f.values():
            for trades in (v["hold"], v["intraday"]):
                part = [a for a in trades if a["day"] == day]
                row.append(f"{len(part)}: {sum(map(r, part)):+.2f}" if part else "–")
        rows.append(row)
    t["sessions"] = table(["Signal session", "C5 original (n: sum R)", "C5 intraday", "C6 original", "C6 intraday"], rows)

    rows = []
    for s, v in f.items():
        for rule, trades in (("original", v["hold"]), ("intraday", v["intraday"])):
            risks = sorted(100 * a["risk"] / a["fill"] for a in trades)
            q = st.quantiles(risks, n=4)
            costs = {c: [va.price(a, **SC[c]) for a in trades] for c in SC}
            be = [va.breakeven_slip(trades, fee) for fee in (0.0, 0.0015)]
            rows.append([s, rule, f"{risks[0]:.2f} / {q[0]:.2f} / {q[1]:.2f} / {q[2]:.2f} / {risks[-1]:.2f}",
                         *[float(sum(c["fee_r"] + c["slip_r"] for c in costs[name])) for name in ("low_cost", "base", "stress")],
                         st.mean(c["fee_r"] + c["slip_r"] for c in costs["base"]),
                         *[("below zero" if b < 0 else f"{100 * b:.3f}%") for b in be]])
    t["costs"] = table(["Config", "Rule", "Stop distance %: min / q1 / median / q3 / max", "Total cost R, low",
                        "primary", "stress", "Mean cost R per trade (primary)", "Break-even slippage per side, no fee",
                        "with 0.15% fee"], rows)
    slips = (0.0, 0.0002, 0.0005, 0.001, 0.0025, 0.005)
    rows = []
    for s, v in f.items():
        for rule, trades in (("original", v["hold"]), ("intraday", v["intraday"])):
            for fee in (0.0, 0.0015):
                rows.append([s, rule, f"{100 * fee:.2f}%",
                             *[st.mean(va.price(a, fee, sl)["net_r"] for a in trades) for sl in slips]])
    t["grid"] = table(["Config", "Rule", "Fee per side", *[f"slip {100 * s:.2f}%" for s in slips]], rows)
    rows = []
    for s, v in f.items():
        m = money(v["unslipped"])
        rows.append([s, m["n"], m["mean"], money(v["unslipped"], "low_cost")["mean"], money(v["unslipped"], "stress")["mean"]])
    t["unslipped"] = table(["Config", "n", "Primary mean R", "Low cost", "Stress"], rows)

    rows = []
    for s, v in f.items():
        marks = [(va.price({**a, "exit": a["last_close"]}, **SC["base"])["net_r"]) for a in v["unresolved"]]
        done = sum(map(r, v["hold"]))
        n = len(v["hold"]) + len(marks)
        rows.append([s, len(v["hold"]), len(marks), float(sum(marks)), (done + sum(marks)) / n, (done - len(marks)) / n,
                     len(v["intraday"]), v["i_tally"].get("incomplete", 0)])
    t["unresolved"] = table(["Config", "Completed", "Unresolved", "Unresolved at last available close (sum R)",
                             "Mean R incl. those marks", "Mean R if each lost 1R", "Intraday completed",
                             "Intraday unresolved"], rows)

    pick = lambda prefix, trend: next(k for k in names if k.startswith(prefix + "|") and f"|{trend}" in k)
    pairs = []
    for trend_name in ("daily_up_60m_not_down:1", "daily_up_60m_info_only:1", "strict_both:2", "strict_both:3",
                       "daily_up_60m_not_down:2", "daily_up_60m_info_only:2", "daily_up_60m_not_down:3",
                       "daily_up_60m_info_only:3"):
        pairs.append(("Trend alignment", "B0|V1", f"T_trend_grid|{trend_name}"))
    for family, cfg in (("Seller-zone definition", "H2_seller_k2"), ("Seller-zone definition", "H2_seller_k3"),
                        ("Buyer-zone definition", "H2_buyer_k2"), ("Buyer-zone definition", "H2_buyer_k3"),
                        ("Buyer-zone definition", "H3_reclaimed_zones"), ("Seller clearance (2R off)", "H1_no_2R"),
                        ("Pattern duration (80)", "H7_duration_80"), ("Multiple mothers", "H4_all_mothers"),
                        ("Cross-session", "H5_cross_session"), ("Three-candle", "H6A_three_candle"),
                        ("Separate sweep", "H6B_separate_sweep")):
        for trend in ("V1", "ENGINE"):
            pairs.append((family, f"B0|{trend}", pick(cfg, trend)))
    pairs += [("Mothers at 80 candles", "H7_duration_80|V1", pick("H4L_all_mothers_80", "V1")),
              ("Mothers at 80 candles", "H7_duration_80|ENGINE", pick("H4L_all_mothers_80", "ENGINE"))]
    for trend in ("V1", "ENGINE"):
        c1 = pick("C1_combined", trend)
        pairs += [("Clearance inside the combination", pick("C0_combined_with_2R", trend), c1),
                  ("Seller k=2 inside the combination", c1, pick("C2_combined_seller_k2", trend)),
                  ("Seller k=3 inside the combination", c1, pick("C3_combined_seller_k3", trend)),
                  ("Duration inside the combination", c1, pick("C4_combined_80", trend))]
    pairs += [("Trend inside the combination", pick("C1_combined", "V1"), FOCUS["C5"]),
              ("Trend inside the combination", pick("C1_combined", "V1"), FOCUS["C6"])]
    rows = []
    for family, a, b in pairs:
        va_, vb = views[a], views[b]
        ea, eb = ({(s[0], s[2], s[4]) for s in v["eligible"]} for v in (va_, vb))
        row = [family, f"{short(a)} → {short(b)}",
               vb["view"]["funnel"].get("closes_with_pattern", 0) - va_["view"]["funnel"].get("closes_with_pattern", 0),
               f"+{len(eb - ea)} / -{len(ea - eb)}"]
        ta, tb = ({ident(q): q for q in v["hold"]} for v in (va_, vb))
        added, removed = [tb[k] for k in tb.keys() - ta.keys()], [ta[k] for k in ta.keys() - tb.keys()]
        row += [len(added), float(sum(map(r, added))), len(removed), float(sum(map(r, removed))),
                float(sum(map(r, vb["hold"])) - sum(map(r, va_["hold"]))),
                float(sum(r(q, "stress") for q in vb["hold"]) - sum(r(q, "stress") for q in va_["hold"])),
                float(sum(map(r, vb["intraday"])) - sum(map(r, va_["intraday"])))]
        rows.append(row)
    t["attribution"] = table(["Restriction", "Change", "Extra pattern closes", "Eligible added / removed",
                              "Trades added", "Their R", "Trades removed", "Their R", "Net change, sum R",
                              "Net change, stress", "Net change, intraday"], rows)

    events = {(sym["symbol"], ev["cut"]): ev for sym in data["symbols"] for ev in sym["events"][15]}
    tags = {s: defaultdict(list) for s in f}
    for s, v in f.items():
        for a in v["hold"]:
            ev = events[(a["symbol"], a["cut"])]
            mine = x.v2.select(ev["mothers"], x.v2.V1_PATTERN)
            if not mine:
                why = ["no V1-shaped pattern at this close"]
            else:
                why = x.v2.blockers(mine[0]["facts"][V1_ZONES], ev["states"], "V1", True)
            if not why:
                why = ["V1 would also allow it"]
            for w in why:
                tags[s][w].append(a)
            if len(why) == 1:
                tags[s]["only: " + why[0]].append(a)
    keys = sorted({k for s in tags for k in tags[s]})
    t["tags"] = table(["What V1 would object to", "C5 n", "C5 sum R", "C6 n", "C6 sum R"],
                      [[k.replace("_", " "), *[val for s in f for val in (len(tags[s][k]), float(sum(map(r, tags[s][k]))))]]
                       for k in keys])
    return t


def at_close(a):
    when = datetime.fromtimestamp(a["cut"] / 1000.0, tz=x.de.ET)
    return (when.hour, when.minute) == (16, 0)


def main():
    guard = lambda: [x.sha(x.OUT / n) for n in ("results.json", "signals.pkl", "results_by_symbol.json")]
    before = guard()
    views, data, checked = compute()
    tables = build(views, data, checked)
    text = REPORT.read_text()
    for key, body in tables.items():
        pattern = re.compile(rf"(<!-- {key} -->\n).*?(<!-- /{key} -->)", re.S)
        if pattern.search(text):
            text = pattern.sub(lambda m: m.group(1) + body + "\n" + m.group(2), text)
        else:
            print("no marker for", key)
    REPORT.write_text(text)
    OUT.mkdir(exist_ok=True)
    with (OUT / "trades_C5_C6.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["config", "rule", "symbol", "signal_session", "entry_date", "exit_date", "exit_kind",
                    "stop_pct", "regular_r", "overnight_r", "net_r_low", "net_r_primary", "net_r_stress", "net_pct"])
        for s, k in FOCUS.items():
            for rule, trades in (("original", views[k]["hold"]), ("intraday", views[k]["intraday"])):
                for a in trades:
                    w.writerow([s, rule, a["symbol"], a["day"], a["entry_date"], a["exit_date"], a["exit_kind"],
                                round(100 * a["risk"] / a["fill"], 3), round(a["regular_move"] / a["risk"], 3),
                                round(overnight_r(a), 3), *[round(r(a, c), 3) for c in ("low_cost", "base", "stress")],
                                round(va.price(a, **SC["base"])["net_pct"], 3)])
    if guard() != before:
        raise SystemExit("a frozen output changed")
    print(tables["checked"])


if __name__ == "__main__":
    main()
