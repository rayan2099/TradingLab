"""Offline tests for the V2-HYPOTHESIS-01 research copy. Synthetic candles only."""
import ast
import contextlib
import io
import json
import pickle
import random
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

from core import deterministic_engine as de
from core import v2_hypothesis as v2
from core import v2_outcomes as vo
from methodology_v12 import Candle, mother_sequence

REPO = Path(__file__).resolve().parents[1]
STEP = {5: 300_000, 15: 900_000, 60: 3_600_000}


def bar(t, end, o, h, l, c, day):
    return {"t": t, "end": end, "o": o, "h": h, "l": l, "c": c, "v": 1000.0, "et_date": day, "short_session_bar": False,
            "t_iso": str(t), "end_iso": str(end)}


def series(frame, days, seed, price=100.0, swing=0.006):
    """Random walk of regular-session candles."""
    rng, out = random.Random(seed), []
    day = datetime(2026, 6, 1, 9, 30, tzinfo=de.ET)
    made = 0
    while made < days:
        if day.weekday() < 5:
            t = int(day.timestamp() * 1000)
            for _ in range((390 if frame != 60 else 360) // frame):
                o = price
                c = o * (1 + rng.uniform(-swing, swing))
                h, l = max(o, c) * (1 + rng.uniform(0, swing / 2)), min(o, c) * (1 - rng.uniform(0, swing / 2))
                out.append(bar(t, t + STEP[frame], o, h, l, c, day.date().isoformat()))
                price, t = c, t + STEP[frame]
            made += 1
        day += timedelta(days=1)
    return out


def daily_of(bars):
    out = {}
    for b in bars:
        d = out.get(b["et_date"])
        if d is None:
            out[b["et_date"]] = dict(b)
        else:
            d.update(end=b["end"], h=max(d["h"], b["h"]), l=min(d["l"], b["l"]), c=b["c"])
    return list(out.values())


def frames_for(seed):
    m15 = series(15, 45, seed)
    h1 = de.aggregate_rth_60m_causal(m15, m15[-1]["end"])
    return {15: m15, 60: h1, 1440: daily_of(m15)}


def view(frames, cut):
    return {f: [b for b in v if b["end"] <= cut][-500:] for f, v in frames.items()}


class Parity(unittest.TestCase):
    def test_switches_off_equals_frozen_engine(self):
        statuses = set()
        for seed in range(6):
            frames = frames_for(seed)
            for b in frames[15][-300:]:
                seen = view(frames, b["end"])
                a = de.evaluate_v1_setup("X", seen, b["end"])
                r = v2.evaluate("X", seen, b["end"])
                self.assertEqual(asdict(a), asdict(r))
                statuses.add(a.status)
        self.assertTrue({"NO_CANDIDATE", "REJECTED"} <= statuses)

    def test_zone_detectors_default_to_v1(self):
        for seed in range(4):
            frames = frames_for(seed)
            cut = frames[15][-1]["end"]
            for tf, name in ((60, "60m"), (1440, "daily")):
                self.assertEqual(v2.buyer_zones(frames[tf], name, cut), de.detect_broken_high_buyer_zones(frames[tf], name, cut))
                self.assertEqual(v2.seller_zones(frames[tf], name, cut), de.detect_unbroken_seller_zones(frames[tf], name, cut))

    def test_missing_history(self):
        frames = {15: series(15, 1, 1)[:5], 60: [], 1440: []}
        cut = frames[15][-1]["end"]
        self.assertEqual(asdict(de.evaluate_v1_setup("X", frames, cut)), asdict(v2.evaluate("X", frames, cut)))

    def test_enumeration_prefilter_matches_brute_force(self):
        bars = series(15, 12, 7)
        for n in range(30, len(bars)):
            seen = bars[:n]
            got = {m["len"] for m in v2.completed_mothers(seen, 15)}
            brute = set()
            for length in range(3, 81):
                seq = seen[-length:]
                if len(seq) < length or not all(v2._joins(a, b, STEP[15]) for a, b in zip(seq, seq[1:])):
                    continue
                x = mother_sequence([Candle(b["o"], b["h"], b["l"], b["c"], session="regular") for b in seq])
                if x.get("state") == "complete" and x.get("pattern") == "fakey" and x.get("index") == length - 1:
                    brute.add(length)
            self.assertEqual(got, brute)


def candles(rows, day="2026-07-20", hour=10):
    t0 = int(datetime(2026, 7, 20, hour, 0, tzinfo=de.ET).timestamp() * 1000)
    return [bar(t0 + i * 900_000, t0 + (i + 1) * 900_000, *r, day) for i, r in enumerate(rows)]


THREE = [(10, 11, 9, 10.5), (10, 10.5, 9.5, 10), (10, 11.3, 8.8, 11.2)]


class Switches(unittest.TestCase):
    def test_three_candle_and_separate_sweep(self):
        found = v2.completed_mothers(candles(THREE), 15)
        self.assertEqual([(m["len"], m["separate_sweep"]) for m in found], [(3, False)])
        self.assertEqual(v2.select(found, v2.V1_PATTERN), [])
        self.assertEqual(len(v2.select(found, v2.PatternRule(min_len=3))), 1)
        self.assertEqual(v2.select(found, v2.PatternRule(min_len=3, separate_sweep=True)), [])

    def test_cross_session(self):
        first = candles(THREE[:2], "2026-07-20", 15)
        for i, b in enumerate(first):  # 15:30 to 16:00
            t = int(datetime(2026, 7, 20, 15, 30 + 15 * i, tzinfo=de.ET).timestamp() * 1000)
            b.update(t=t, end=t + 900_000)
        t = int(datetime(2026, 7, 21, 9, 30, tzinfo=de.ET).timestamp() * 1000)
        found = v2.completed_mothers(first + [bar(t, t + 900_000, *THREE[2], "2026-07-21")], 15)
        self.assertEqual([m["cross"] for m in found], [True])
        self.assertEqual(v2.select(found, v2.PatternRule(min_len=3)), [])
        self.assertEqual(len(v2.select(found, v2.PatternRule(min_len=3, cross_session=True))), 1)

    def test_reclaimed_zone_needs_reclaim_departure_and_is_off_by_default(self):
        rows = [(9, 9.5, 8.9, 9.2), (9.2, 10, 9.4, 9.8), (9.8, 9.9, 9.3, 9.5),  # pivot high 10, low 9.4
                (9.5, 10.4, 9.5, 10.2), (10.2, 10.6, 10.1, 10.5),               # break, departure
                (10.5, 10.5, 9.0, 9.1),                                          # close below: lost
                (9.1, 10.3, 9.1, 10.1), (10.1, 10.8, 10.0, 10.7)]                # reclaim, departure
        bars = candles(rows)
        cut = bars[-1]["end"]
        pivot = bars[1]["t"]
        self.assertNotIn(pivot, [z["pivot_t"] for z in v2.buyer_zones(bars, "60m", cut)])
        zone = next(z for z in v2.buyer_zones(bars, "60m", cut, reclaim=True) if z["pivot_t"] == pivot)
        self.assertEqual((zone["broken_at"], zone["touch_from"]), (bars[6]["end"], bars[7]["end"]))
        early = v2.buyer_zones(bars[:7], "60m", bars[6]["end"], reclaim=True)
        self.assertNotIn(pivot, [z["pivot_t"] for z in early])

    def test_wider_pivot_is_known_later(self):
        rows = [(9, 9.2, 8.9, 9.1), (9.1, 9.4, 9, 9.3), (9.3, 10, 9.2, 9.6), (9.6, 9.7, 9.3, 9.4), (9.4, 9.5, 9.2, 9.3),
                (9.3, 9.4, 9.1, 9.2)]
        bars = candles(rows)
        top = lambda n, k: [z["known_at"] for z in v2.seller_zones(bars[:n], "60m", bars[n - 1]["end"], k) if z["hi"] == 10]
        self.assertEqual(top(4, 1), [bars[3]["end"]])
        self.assertEqual(top(4, 2), [])
        self.assertEqual(top(5, 2), [bars[4]["end"]])

    def test_signals_do_not_depend_on_later_candles(self):
        frames = frames_for(3)
        for b in frames[15][-120::7]:
            cut = b["end"]
            later = {f: [x for x in v if x["end"] <= cut] for f, v in frames.items()}
            for rule in (v2.PatternRule(min_len=3, cross_session=True), v2.V1_PATTERN):
                self.assertEqual(asdict(v2.evaluate("X", view(later, cut), cut, pattern_rule=rule)),
                                 asdict(v2.evaluate("X", view(frames, cut), cut, pattern_rule=rule)))

    def test_trend_definitions_equal_the_earlier_study(self):
        source = (REPO / "scripts" / "trend_sensitivity.py").read_text()
        mine = (REPO / "core" / "v2_hypothesis.py").read_text()
        pick = lambda text, name: ast.dump(ast.parse(next(
            ast.get_source_segment(text, n) for n in ast.parse(text).body
            if getattr(n, "name", None) == name or any(getattr(t, "id", None) == name for t in getattr(n, "targets", [])))))
        for name in ("ALIGN",):
            self.assertEqual(pick(source, name), pick(mine, name))
        namespace = {}
        for name in ("pivots", "classify"):
            node = next(n for n in ast.parse(source).body if getattr(n, "name", None) == name)
            exec(compile(ast.Module([node], []), "t", "exec"), {"TREND_WINDOW": 80, **namespace}, namespace)
        namespace["classify"].__globals__.update(namespace, TREND_WINDOW=80)
        for seed in range(5):
            bars = frames_for(seed)[60]
            for n in range(20, len(bars), 5):
                for k in (1, 2, 3):
                    self.assertEqual(namespace["classify"](bars[:n], k), v2.classify(bars[:n], k))


def path(*rows):
    """(day, o, h, l, c) 5m candles; the last candle of each listed day closes the session."""
    out = [{"et_date": d, "o": o, "h": h, "l": l, "c": c, "end": i + 1} for i, (d, o, h, l, c) in enumerate(rows)]
    for i, b in enumerate(out):
        b["closes_session"] = i + 1 == len(out) or out[i + 1]["et_date"] != b["et_date"]
    return out


class Outcomes(unittest.TestCase):
    def run_one(self, *rows, stop=98.0, **kw):
        return vo.outcome(path(*rows), stop, fee=0.0, slip=0.0, **kw)

    def test_stop_target_gap_and_ambiguity(self):
        self.assertEqual(self.run_one(("d1", 100, 101, 97, 99))["net_r"], -1.0)
        self.assertEqual(self.run_one(("d1", 100, 105, 99, 104))["net_r"], 2.0)
        both = ("d1", 100, 105, 97, 100)
        self.assertEqual((self.run_one(both)["net_r"], self.run_one(both)["ambiguous_bar"]), (-1.0, True))
        self.assertEqual(self.run_one(both, target_first=True)["net_r"], 2.0)
        gap = self.run_one(("d1", 100, 101, 99, 100), ("d2", 95, 96, 94, 95))
        self.assertEqual((gap["reason"], gap["net_r"]), ("gap_stop", -2.5))

    def test_time_exit_and_incomplete(self):
        flat = [(f"d{i}", 100, 101, 99, 100.5) for i in range(1, 5)]
        self.assertEqual(self.run_one(*flat)["reason"], "time")
        self.assertEqual(self.run_one(*flat[:3])["status"], "incomplete")
        self.assertEqual(vo.outcome([], 98.0, 0.0, 0.0)["status"], "incomplete")
        self.assertEqual(self.run_one(("d1", 105, 106, 104, 105))["status"], "skipped_fill_risk")

    def test_costs_and_excursions(self):
        r = vo.outcome(path(("d1", 100, 101.5, 99, 101), ("d1", 101, 106, 100, 105)), 98.0, **vo.SCENARIOS["base"])
        self.assertLess(r["net_r"], 2.0)
        self.assertGreater(r["mfe_r"], 1.9)
        self.assertLess(r["mae_r"], 0)


def runner():
    sys.path.insert(0, str(REPO / "scripts"))
    import v2_experiment
    return v2_experiment


def mother(low, mother_t=1, low_t=10, length=5, frozen=False, rules=(v2.V1_ZONES,), **facts):
    base = dict(entry=100.0, stop=low, stop_pattern=False, stop_exec=False, no_bz=False, below_bz=False,
                legacy_down=False, inside_seller=False, conflicting=False, clearance=False, wide=False)
    return {"len": length, "cross": False, "separate_sweep": True, "observed_low": low, "mother_t": mother_t,
            "low_t": low_t, "candles_after_low": 1, "frozen_touch": frozen,
            "facts": {r: {**base, **facts} for r in rules}}


def symbol(*events):
    return {"symbol": "X", "group": "g", "closes": {15: 10, 5: 0},
            "events": {15: [{"cut": c, "day": "2026-07-20", "states": {k: ("ESTABLISHED_UP",) * 2 for k in (1, 2, 3)},
                             "mothers": m} for c, m in events], 5: []}}


class Runner(unittest.TestCase):
    def setUp(self):
        self.x = runner()
        self.cfg = {c.name: c for c in self.x.CONFIGS}

    def test_any_and_all_bounds_and_lowest_stop(self):
        events = symbol((100, [mother(98.0, 1), mother(98.0, 2, no_bz=True), mother(97.5, 3, length=6)]))
        cfg = self.cfg["H4_all_mothers"]
        any_ = self.x.evaluate_view(cfg, [events], "V1", "any")
        all_ = self.x.evaluate_view(cfg, [events], "V1", "all")
        self.assertEqual((any_["funnel"]["eligible_opportunities"], all_["funnel"]["eligible_opportunities"]), (2, 1))
        self.assertEqual(any_["eligible"][0][4], 97.5)
        self.assertEqual(all_["rejections"]["no_retested_buyer_zone"], 1)

    def test_v1_selection_and_frozen_drop(self):
        events = symbol((100, [mother(98.0, 1, frozen=True), mother(97.0, 2, length=6)]))
        view = self.x.evaluate_view(self.cfg["B0"], [events], "V1", "any")
        self.assertEqual((view["funnel"]["opportunities"], view["funnel"]["mothers_dropped_for_frozen_case"]), (0, 1))
        kept = self.x.evaluate_view(self.cfg["B0"], [events], "V1", "any", drop_frozen=False)
        self.assertEqual(kept["funnel"]["eligible_closes"], 1)

    def test_trend_settings_and_clearance_switch(self):
        events = symbol((100, [mother(98.0, legacy_down=True, clearance=True)]))
        why = lambda n, trend: self.x.evaluate_view(self.cfg[n], [events], trend, "any")["rejections"]
        self.assertEqual(set(why("B0", "V1")), {"legacy_trend_down", "seller_nearer_than_2R"})
        self.assertEqual(set(why("H1_no_2R", "V1")), {"legacy_trend_down"})
        self.assertEqual(set(why("T_trend_grid", "strict_both:1")), {"seller_nearer_than_2R"})

    def test_sequencing(self):
        flat = [{"et_date": f"d{i}", "o": 100, "h": 101, "l": 99, "c": 100, "end": 1000 + i, "closes_session": True}
                for i in range(1, 5)]
        sig = lambda sym, cut, low_t: (sym, "g", cut, "2026-07-20", 98.0, mother(98.0, low_t=low_t))
        paths = {"X": flat, "Y": flat[:2]}
        trades, tally = self.x.run_trades([sig("X", 1, 10), sig("X", 2, 10), sig("X", 3, 11), sig("Y", 1, 5), sig("Y", 2, 6)],
                                          lambda s, c: paths[s], "base")
        self.assertEqual(len(trades), 1)
        self.assertEqual((tally["duplicate_same_sweep_low"], tally["skipped_trade_already_open"], tally["incomplete"]),
                         (1, 2, 1))

    def test_stats_verdict_threshold(self):
        trade = lambda i, r: {"net_r": r, "cut": i, "symbol": f"S{i % 5}", "day": "d", "mfe_r": 1.0, "mae_r": -1.0,
                              "ambiguous_bar": False, "reason": "stop"}
        few = self.x.stats([trade(i, 2.0 if i % 2 else -1.0) for i in range(10)])
        many = self.x.stats([trade(i, 2.0 if i % 2 else -1.0) for i in range(40)])
        self.assertEqual((few["n"], few["profit_factor"], "mean_95pct_interval_by_symbol" in few), (10, 2.0, False))
        self.assertIn("mean_95pct_interval_by_symbol", many)


class EndToEnd(unittest.TestCase):
    """The whole pipeline (parity, signals, every configuration, outcomes) on synthetic candles in a temp folder."""

    def test_pipeline(self):
        x = runner()
        made = {}
        for i, name in enumerate(("AAA", "BBB")):
            m5 = [dict(b, closes_session=False) for b in series(5, 90, 11 + i, swing=0.004)]
            for a, b in zip(m5, m5[1:] + [None]):
                a["closes_session"] = b is None or b["et_date"] != a["et_date"]
            group = lambda n: [dict(chunk[0], end=chunk[-1]["end"], h=max(c["h"] for c in chunk),
                                    l=min(c["l"] for c in chunk), c=chunk[-1]["c"])
                               for day in sorted({b["et_date"] for b in m5})
                               for rows in [[b for b in m5 if b["et_date"] == day]]
                               for chunk in [rows[j:j + n] for j in range(0, len(rows), n)]]
            made[name] = {5: m5, 15: group(3), 60: group(12), 1440: daily_of(m5)}
        frozen_day = sorted({b["et_date"] for b in made["AAA"][5] if b["et_date"] >= "2026-07-20"})[3]
        rows = [{"symbol": "AAA", "group": "frozen_case_stock", "slice_sha256": "", "frozen_days": [frozen_day]},
                {"symbol": "BBB", "group": "previously_examined", "slice_sha256": "", "frozen_days": []}]
        saved = (x.OUT, x.PUBLIC_MANIFEST, x.load_frames, x.require_frozen, x.universe)
        with tempfile.TemporaryDirectory() as tmp:
            try:
                x.OUT, x.PUBLIC_MANIFEST = Path(tmp), Path(tmp) / "m.json"
                x.load_frames = lambda name, _: made[name]
                x.require_frozen, x.universe = (lambda: "h"), (lambda: {"symbols": rows})
                counts, mismatches = Counter(), []
                for row in rows:
                    c, m = x.parity_symbol(row)
                    counts.update(c)
                    mismatches += m
                self.assertEqual(mismatches, [])
                x.PUBLIC_MANIFEST.write_text(json.dumps({"parity": {"counts": counts}}))
                data = [x.signals_symbol(row) for row in rows]
                (x.OUT / "signals.pkl").write_bytes(pickle.dumps({"manifest": "h", "symbols": data}))
                with contextlib.redirect_stdout(io.StringIO()):
                    x.outcomes()
                results = json.loads((x.OUT / "results.json").read_text())["results"]
            finally:
                x.OUT, x.PUBLIC_MANIFEST, x.load_frames, x.require_frozen, x.universe = saved
        self.assertEqual(len(results), sum(len(list(x.views(c))) for c in x.CONFIGS))
        base = results["B0|ENGINE"]["eligibility_vs_baseline"]
        self.assertEqual((base["opportunities_added"], base["opportunities_removed"]), (0, 0))
        self.assertGreater(results["R0_pattern_only|none"]["performance"]["base"]["n"], 0)


class Isolation(unittest.TestCase):
    def test_no_research_source_uses_ptdp_permits_or_accounts(self):
        for rel in ("core/v2_hypothesis.py", "core/v2_outcomes.py", "scripts/v2_experiment.py"):
            tree = ast.parse((REPO / rel).read_text())
            used = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Name):
                    used.add(n.id)
                elif isinstance(n, ast.Attribute):
                    used.add(n.attr)
                elif isinstance(n, ast.alias):
                    used.add(n.name)
                elif isinstance(n, ast.ImportFrom):
                    used.add(n.module)
            self.assertFalse([u for u in used if u and any(w in u.lower() for w in ("ptdp", "permit", "account", "open_long"))], rel)

    def test_outcome_module_uses_only_the_standard_library(self):
        tree = ast.parse((REPO / "core" / "v2_outcomes.py").read_text())
        names = {(n.module if isinstance(n, ast.ImportFrom) else n.names[0].name)
                 for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))}
        self.assertEqual(names, {"__future__", "typing"})

    def test_runner_loads_no_execution_path(self):
        code = ("import sys; sys.path.insert(0, 'scripts'); import v2_experiment; "
                "print(sorted(m for m in sys.modules if not m.startswith('http') and m.split('.')[-1] in "
                "('server','portfolio','paper','forward','role_b_file_exchange')))")
        out = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip().splitlines()[-1], "[]")

    def test_nothing_active_imports_the_research_copy(self):
        users = [p.relative_to(REPO).as_posix() for d in ("core", "runtime", "terminal", "practice", "scripts")
                 for p in (REPO / d).rglob("*.py")
                 if any(s in p.read_text(errors="ignore") for s in ("v2_hypothesis", "v2_outcomes"))]
        self.assertEqual(sorted(users), sorted(["core/test_v2_hypothesis.py", "scripts/v2_experiment.py",
                                          "scripts/v2_report.py",
                                          "core/test_v2_audit.py", "core/v2_audit.py",
                                          "scripts/v2_audit_report.py"]))


if __name__ == "__main__":
    unittest.main()
