"""D-128: apply the earnings exit rule to the frozen V2-HYPOTHESIS-01 trades. Offline arithmetic only.

  PYTHONPATH=scripts:. python scripts/v2_earnings_report.py [--fill docs/FILE.md]
Calendar files and per-stock rows stay in the private data folder. Verified announcement hours, where found, are read
from the private file earnings/verified.json: {symbol: {"date", "timing", "source"}}.
"""
from __future__ import annotations

import bisect
import csv
import json
import re
import sys
from collections import Counter, defaultdict

import v2_audit_report as audit
import v2_experiment as x
from core import v2_audit as va
from core import v2_earnings as ve

HOME = x.OUT.parent / "v2_01_audit" / "earnings"
SC = audit.SC
FOCUS = audit.FOCUS
LAST_DATA = x.LAST


def next_quarter(period_end: str) -> str:
    y, m = int(period_end[:4]), int(period_end[5:7]) + 3
    y, m = y + (m > 12), (m - 1) % 12 + 1
    return ve.month_end(f"{ve.calendar.month_abbr[m]}/{y}")


def load_releases(symbols):
    """{symbol: [(period_end, release_date, timing)]}; stocks without any calendar entry are left out."""
    found = defaultdict(list)
    for f in sorted((HOME / "cal").glob("*.json")):
        for row in ((json.loads(f.read_text()).get("data") or {}).get("rows")) or []:
            if row["symbol"] in symbols:
                found[row["symbol"]].append((ve.month_end(row["fiscalQuarterEnding"]), f.stem, None))
    checked = json.loads((HOME / "verified.json").read_text()) if (HOME / "verified.json").exists() else {}
    for symbol, info in checked.items():
        if symbol in found:
            found[symbol][0] = (found[symbol][0][0], info["date"], info.get("timing"))
        elif info.get("period"):                     # a company release for a stock the calendar lacks
            found[symbol].append((info["period"], info["date"], info.get("timing")))
    for rows in found.values():
        # a quarter that ends inside the data but is released after the calendar range is still pending
        following = next_quarter(max(r[0] for r in rows))
        if following <= LAST_DATA:
            rows.append((following, "9999-12-31", None))
    return dict(found), checked


def run():
    views, data, _ = audit.compute()
    symbols = {r["symbol"]: r for r in x.universe()["symbols"]}
    releases, checked = load_releases(set(symbols))
    paths = {}
    for symbol, row in symbols.items():
        bars = x.load_frames(symbol, row["slice_sha256"])[5]
        paths[symbol] = (bars, [b["t"] for b in bars])

    def path_with(flag):
        cache = {}

        def path_of(symbol, cut):
            if symbol not in cache:
                bars = paths[symbol][0]
                days = {b["et_date"]: flag(symbol, b["et_date"]) for b in bars}
                cache[symbol] = [{**b, "pending": days[b["et_date"]]} for b in bars]
            i = bisect.bisect_left(paths[symbol][1], cut)
            return cache[symbol][i:i + 400]
        return path_of

    def rule(unknown_time, unknown_stock):
        return path_with(lambda s, d: ve.pending(d, releases[s], unknown_time) if s in releases else unknown_stock)

    walker = lambda p, stop: ve.restrict(p, stop, SC["base"]["slip"])
    key = lambda trades: [(t["symbol"], t["cut"], t["exit"], t["exit_end"]) for t in trades]
    never, always = path_with(lambda s, d: False), path_with(lambda s, d: True)
    bounds = {"late": rule("after_close", False), "early": rule("before_open", False),
              "late_unknown_pending": rule("after_close", True)}
    out = {}
    for name, v in views.items():
        # anchors on the real trades: nothing pending = original, everything pending = same-day
        if key(va.sequence(v["eligible"], never, walker)[0]) != key(v["hold"]):
            raise SystemExit(f"anchor failed (never): {name}")
        if key(va.sequence(v["eligible"], always, walker)[0]) != key(v["intraday"]):
            raise SystemExit(f"anchor failed (always): {name}")
        out[name] = {b: va.sequence(v["eligible"], p, walker)[0] for b, p in bounds.items()}
    return views, out, releases, checked, symbols


def crossed(trade, releases):
    """Was the position held across the stock's release? A fact seen afterwards, not a rule applied at the time."""
    for _, released, timing in releases.get(trade["symbol"], []):
        if trade["entry_date"] < released < trade["exit_date"]:
            return True
        if released == trade["exit_date"] > trade["entry_date"] and timing != "after_close":
            return True          # held over the night before a release on the exit day
        if released == trade["entry_date"] < trade["exit_date"] and timing != "before_open":
            return True          # entered on the release day, held over that night
    return False


def tables(views, out, releases, checked, symbols):
    m, r, table = audit.money, audit.r, audit.table
    names = audit.shown_names(views)
    t = {}
    traded = {tr["symbol"] for v in views.values() for tr in v["hold"] + v["unresolved"]}
    t["coverage"] = table(["Item", "Count"], [
        ["Development stocks", len(symbols)],
        ["With a date (calendar 1 July to 30 September 2026, or a company release)", len(releases)],
        ["Without any date (insufficient evidence)", len(symbols) - len(releases)],
        ["Without a date and with at least one hypothetical trade", len(traded - set(releases))],
        ["Release hour supplied by the calendar", 0],
        ["Stocks checked against a release, filing or notice", len(checked)],
        ["Of those in the calendar, date confirmed", f"{sum(c['calendar_date_confirmed'] for c in checked.values())} of {sum(c['in_calendar'] for c in checked.values())}"],
        ["Of those checked, release hour established", sum(bool(c.get("timing")) for c in checked.values())],
        ["Of those checked, advance schedule notice also found", sum("advance_schedule_source" in c for c in checked.values())]])
    rows = []
    for k in names:
        v = views[k]
        hold = v["hold"]
        if not hold:
            continue
        carried = [a for a in hold if a["exit_date"] != a["entry_date"]]
        late = out[k]["late"]
        changed = [a for a in late if a["restricted"]]
        rows.append([audit.short(k), len(hold), len(carried), len(changed),
                     sum(a["restricted"] for a in out[k]["early"]), sum(crossed(a, releases) for a in hold),
                     m(hold)["mean"], m(late)["mean"], m(out[k]["early"])["mean"],
                     m(out[k]["late_unknown_pending"])["mean"], m(v["intraday"])["mean"],
                     m(late, "stress")["mean"], len(late)])
    t["views"] = table(["View", "Original n", "Carried overnight", "Changed by rule (late)", "Changed (early)",
                        "Held across the release", "Original mean R", "With rule, late", "With rule, early",
                        "Late, unknown stocks pending", "Same-day for all", "With rule, stress", "n with rule"], rows)
    rows = []
    for s, k in FOCUS.items():
        v = views[k]
        for label, trades in (("Original", v["hold"]), ("With earnings rule, unknown hour = after close", out[k]["late"]),
                              ("With earnings rule, unknown hour = before open", out[k]["early"]),
                              ("Same-day exit for every trade", v["intraday"])):
            a = m(trades)
            rows.append([s, label, a["n"], a["wins"], a["sum"], a["mean"], a["median"], a["pf"],
                         m(trades, "low_cost")["mean"], m(trades, "stress")["mean"],
                         audit.interval(trades, "symbol"), audit.interval(trades, "day")])
    t["focus"] = table(["Config", "Rule", "n", "Wins", "Sum R", "Mean R", "Median R", "Profit factor", "Low cost",
                        "Stress", "95% range, by stock", "95% range, by session"], rows)
    rows = []
    for s, k in FOCUS.items():
        hold = views[k]["hold"]
        late = {audit.ident(a): a for a in out[k]["late"]}
        gap = [a for a in hold if a["exit_kind"] == "overnight_gap_target"]
        for label, part in (("All original trades", hold), ("Carried overnight", [a for a in hold if a["exit_date"] != a["entry_date"]]),
                            ("Changed by the rule", [a for a in hold if late.get(audit.ident(a), {}).get("restricted")]),
                            ("Held across the release", [a for a in hold if crossed(a, releases)]),
                            ("Overnight gap wins", gap),
                            ("Gap wins held across the release", [a for a in gap if crossed(a, releases)]),
                            ("Gap wins removed by the rule", [a for a in gap if late.get(audit.ident(a), {}).get("restricted")]),
                            ("Gap wins not affected", [a for a in gap if not late.get(audit.ident(a), {}).get("restricted")])):
            after = [late[audit.ident(a)] for a in part if audit.ident(a) in late]
            rows.append([s, label, len(part), float(sum(map(r, part))), float(sum(map(r, after))), len(part) - len(after)])
    t["affected"] = table(["Config", "Group", "Original trades", "Original sum R", "Same trades with the rule (sum R)",
                           "Not taken with the rule"], rows)
    return t


def main():
    views, out, releases, checked, symbols = run()
    t = tables(views, out, releases, checked, symbols)
    if "--fill" in sys.argv:
        target = x.REPO / sys.argv[sys.argv.index("--fill") + 1]
        text = target.read_text()
        for k, body in t.items():
            text, n = re.subn(rf"(<!-- {k} -->\n).*?(<!-- /{k} -->)", lambda g: g.group(1) + body + "\n" + g.group(2), text, flags=re.S)
            if not n:
                print("no marker", k)
        target.write_text(text)
    else:
        for k, body in t.items():
            print("==", k)
            print(body)
    # private: the stocks whose dates decide the C5/C6 figures, and per-stock dates
    need = defaultdict(set)
    for s, k in FOCUS.items():
        hold = views[k]["hold"]
        for a in hold:
            if a["exit_date"] != a["entry_date"]:
                need[a["symbol"]].add((s, a["entry_date"], a["exit_date"]))
    (HOME / "to_verify.json").write_text(json.dumps(
        {s: {"calendar": releases.get(s), "held": sorted(v)} for s, v in sorted(need.items())}, indent=1))
    with (HOME / "dates_used.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["symbol", "fiscal_period_end", "release_date", "timing", "source"])
        for s, rows in sorted(releases.items()):
            for period, released, timing in rows:
                w.writerow([s, period, released, timing or "unknown",
                            checked.get(s, {}).get("source", f"https://api.nasdaq.com/api/calendar/earnings?date={released}")])


if __name__ == "__main__":
    main()
