"""Offline tests for the observation layer. Synthetic candles reproduce the SMR geometry; a real-data check runs
only where the private development slice exists."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

from core.deterministic_engine import causal_pivots_k1  # noqa: E402
from core.perception import ET, mother_sequences, observe, pivot_candidates, rows_of  # noqa: E402

FORBIDDEN = re.compile(r"eligible|disqualif|verdict[^.]|QUALIFIED|REJECTED|NO_TRADE|\bENTER\b|ABSTAIN|outcome|"
                       r"uptrend|downtrend|ESTABLISHED|CORRECTIVE|expected_decision|reason_code|broken_high|prior_high")


def bar(day, hhmm, minutes, o, h, l, c, v=1000):
    t = int(datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M").replace(tzinfo=ET).timestamp() * 1000)
    return {"t": t, "end": t + minutes * 60_000, "o": o, "h": h, "l": l, "c": c, "v": v}


def smr_like():
    """Mother, inside candle, low broken, close above the mother high (the printed SMR prices)."""
    d = "2026-08-25"
    return [bar(d, "09:30", 15, 9.20, 9.32, 9.10, 9.174), bar(d, "09:45", 15, 9.17, 9.25, 9.13, 9.17),
            bar(d, "10:00", 15, 9.17, 9.22, 9.03, 9.14), bar(d, "10:15", 15, 9.14, 9.3656, 9.11, 9.3399)]


def seq_from(frames_rows, mother):
    return next(r for r in rows_of(frames_rows["sequences"]) if r["mother"] == mother)


class Sequences(unittest.TestCase):
    MOTHER = "15m:2026-08-25T09:30"

    def test_smr_geometry(self):
        r = seq_from(mother_sequences(smr_like(), 15), self.MOTHER)
        self.assertEqual((r["state"], r["shape"]), ("complete", "swept_low"))
        self.assertEqual(r["immediate_inside"], ["15m:2026-08-25T09:45"])
        self.assertEqual(r["first_sweep"], "15m:2026-08-25T10:00")
        self.assertEqual(r["confirm_candle"], "15m:2026-08-25T10:15")
        self.assertEqual((r["line_risk_pct"], r["confirm_close_risk_pct"]), (3.112, 3.318))
        self.assertEqual((r["candles"], r["completed_candles_before_cutoff"]), (4, 0))

    def test_one_candle_earlier_is_incomplete(self):
        r = seq_from(mother_sequences(smr_like()[:3], 15), self.MOTHER)
        self.assertEqual((r["state"], r["shape"], r["confirm_candle"]), ("incomplete", "swept_low", None))

    def test_three_candle_and_cross_session_are_listed_not_filtered(self):
        three = [bar("2026-08-24", "10:00", 5, 10, 11, 9, 10), bar("2026-08-24", "10:05", 5, 10, 10.5, 9.5, 10),
                 bar("2026-08-24", "10:10", 5, 10, 11.5, 8.9, 11.2)]
        r = rows_of(mother_sequences(three, 5)["sequences"])[0]
        self.assertTrue(r["sweep_and_close_same_candle"])
        cross = [bar("2026-08-24", "15:30", 15, 10, 11, 9, 10), bar("2026-08-24", "15:45", 15, 10, 10.5, 9.5, 10),
                 bar("2026-08-25", "09:30", 15, 10, 10.2, 8.9, 10), bar("2026-08-25", "09:45", 15, 10, 11.5, 9.9, 11.2)]
        r = rows_of(mother_sequences(cross, 15)["sequences"])[0]
        self.assertEqual((r["state"], r["crosses_session"]), ("complete", True))


def synthetic_frames():
    def series(minutes, start, n, step_days=0):
        out = []
        for i in range(n):
            base = 100 + (i % 7) - (i % 3) * 1.5 + i * 0.05
            t = int(start.timestamp() * 1000) + i * (step_days * 86_400_000 or minutes * 60_000)
            out.append({"t": t, "end": t + (390 if step_days else minutes) * 60_000, "o": base, "h": base + 2,
                        "l": base - 2, "c": base + ((i % 5) - 2) * 0.8, "v": 1000 + (i * 37) % 900})
        return out
    start = datetime(2026, 7, 1, 9, 30, tzinfo=ET)
    return {5: series(5, start, 300), 15: series(15, start, 100), 60: series(60, start, 60),
            1440: series(1440, start, 40, step_days=1)}


class Package(unittest.TestCase):
    def setUp(self):
        self.frames = synthetic_frames()
        self.cutoff = self.frames[15][70]["end"]
        self.obs = observe(self.frames, "US:TEST", self.cutoff)

    def test_nothing_after_the_cutoff_changes_the_output(self):
        truncated = {f: [b for b in v if b["end"] <= self.cutoff] for f, v in self.frames.items()}
        self.assertEqual(observe(truncated, "US:TEST", self.cutoff), self.obs)
        poisoned = {f: truncated[f] + [{**b, "h": 999, "l": 1, "c": 500, "v": 10 ** 9}
                                       for b in self.frames[f] if b["end"] > self.cutoff] for f in self.frames}
        self.assertEqual(observe(poisoned, "US:TEST", self.cutoff), self.obs)

    def test_no_judgment_vocabulary(self):
        text = json.dumps(self.obs).replace(self.obs["how_to_use"], "")
        self.assertIsNone(FORBIDDEN.search(text), FORBIDDEN.search(text))

    def test_k1_swing_points_match_the_engine_pivots(self):
        bars = [{**b, "et_date": "x"} for b in self.frames[60]]
        engine = causal_pivots_k1(bars, bars[-1]["end"])
        mine = pivot_candidates(bars, 60)
        for side, key in (("high", "highs"), ("low", "lows")):
            self.assertEqual(sorted(p["price"] for p in mine if p["side"] == side),
                             sorted(p["price"] for p in engine[key]))

    def test_broken_areas_are_kept_with_their_history(self):
        rows = rows_of(self.obs["higher_timeframes"]["60m"]["candidate_areas"]["areas"])
        self.assertTrue(any(r["first_close_below"] or r["first_close_above"] for r in rows))


class Exchange(unittest.TestCase):
    def test_op_is_added_and_finish_is_refused_beside_it(self):
        from core.perception_exchange import ObservationExchangeHost
        host = ObservationExchangeHost.__new__(ObservationExchangeHost)
        host._asks_observations = True
        with self.assertRaisesRegex(ValueError, "finish_step refused"):
            host._execute_action({"op": "finish_step", "cutoff": 1}, "r", 0)
        host.lab = type("L", (), {"feeds": {}})()
        with self.assertRaisesRegex(ValueError, "Unknown symbol"):
            host._execute_action({"op": "get_observations", "symbol": "US:NOPE"}, "r", 0)


class ExchangeEndToEnd(unittest.TestCase):
    """Real Lab and file exchange with the scripted fake controller of the runner tests; no model."""

    def test_model_can_read_observations_beside_raw_charts(self):
        from core import test_historical_investigation as t
        from core.historical_investigation import run_investigation
        from core.perception_exchange import ObservationExchangeHost

        case = t.ResearchRunnerTests("test_investigate_decide_and_revisit_after_advance")
        case.setUp()
        self.addCleanup(case.doCleanups)
        host = ObservationExchangeHost(case.lab, case.ctx, "obs1")

        def ask(cut):
            return [{"op": "get_chart", "symbol": t.SYM, "frame": 15, "limit": 40, "render_png": True},
                    {"op": "get_observations", "symbol": t.SYM}, {"op": "finish_step", "cutoff": cut}]

        ctrl = t.FakeController([ask, case._decide()])
        out = run_investigation(host, ctrl, steps=1, rounds_per_step=2, advance_minutes=60)
        self.assertTrue(out["steps"][0]["finished"])
        reply = json.loads(next(host.responses_dir.glob("obs1_s0_r0.json")).read_text())
        by_op = {r.get("op"): r for r in reply["results"] if r.get("op")}
        self.assertEqual(by_op["get_observations"]["observations"]["cutoff_ms"], case.start)
        self.assertTrue(any("finish_step refused" in str(r.get("error")) for r in reply["results"]))
        state = json.loads((host.in_dir / "step_state.json").read_text())
        self.assertIn("get_observations", state["ops"])
        self.assertIsNone(FORBIDDEN.search(json.dumps(by_op["get_observations"]["observations"]["lower_timeframes"])))


SLICE = Path.home() / "TradingLab_Data" / "research_historical" / "dev" / "slices" / "SMR.json"


@unittest.skipUnless(SLICE.is_file(), "private development slice not present")
class RealData(unittest.TestCase):
    def test_smr_package_holds_the_fakey_and_no_verdict(self):
        import build_evidence_package as bep
        when = int(datetime(2026, 8, 25, 10, 30, tzinfo=ET).timestamp() * 1000)
        with tempfile.TemporaryDirectory() as tmp:
            files = bep.build("SMR", when, Path(tmp))
            obs = json.loads((Path(tmp) / "observations.json").read_text())
            r = seq_from(obs["lower_timeframes"]["15m"]["mother_sequences"], "15m:2026-08-25T09:30")
            self.assertEqual((r["mother_high"], r["lowest_low"], r["confirm_close"]), (9.32, 9.03, 9.3399))
            self.assertEqual((r["state"], r["line_risk_pct"], r["confirm_close_risk_pct"]), ("complete", 3.112, 3.318))
            text = json.dumps(obs).replace(obs["how_to_use"], "")
            self.assertIsNone(FORBIDDEN.search(text), FORBIDDEN.search(text))
            for name in files:
                if name.startswith("ohlcv_"):
                    last = (Path(tmp) / name).read_text().strip().splitlines()[-1].split(",")[0]
                    self.assertLessEqual(last.split(":", 1)[1], "2026-08-25T10:25" if "5m" in name else "2026-08-25T10:15")

    # Sequences the independent review described (docs/INDEPENDENT_REVIEW_RECONCILIATION_2026-12-08.md),
    # including shapes the V1 scan does not evaluate. Geometry only; no price and no verdict here.
    REVIEWED = [
        ("TE", "08-17 15:15", 15, "08-17T14:15", "incomplete", "swept_low", None),
        ("LITE", "08-17 15:15", 5, "08-17T14:35", "complete", "swept_low", "08-17T14:45"),
        ("SATL", "08-17 15:15", 5, "08-17T09:35", "complete", "swept_low", "08-17T09:45"),
        ("RMBS", "08-25 10:30", 15, "08-24T15:00", "complete", "swept_low", "08-25T09:30"),
        ("RMBS", "08-25 10:30", 15, "08-25T09:30", "incomplete", "swept_low", None),
        ("MARA", "08-25 10:30", 15, "08-24T15:00", "complete", "swept_low", "08-25T10:00"),
        ("MARA", "08-25 10:30", 15, "08-25T09:30", "complete", "low_not_broken", "08-25T10:00"),
    ]

    def test_reviewed_sequences_are_represented(self):
        import build_evidence_package as bep
        done = {}
        for symbol, cut, frame, mother, state, shape, confirm in self.REVIEWED:
            if (symbol, cut) not in done:
                when = datetime.strptime(f"2026-{cut}", "%Y-%m-%d %H:%M").replace(tzinfo=ET)
                with tempfile.TemporaryDirectory() as tmp:
                    bep.build(symbol, int(when.timestamp() * 1000), Path(tmp))
                    done[symbol, cut] = json.loads((Path(tmp) / "observations.json").read_text())
            seqs = done[symbol, cut]["lower_timeframes"][f"{frame}m"]["mother_sequences"]
            r = seq_from(seqs, f"{frame}m:2026-{mother}")
            self.assertEqual((r["state"], r["shape"], r["confirm_candle"]),
                             (state, shape, confirm and f"{frame}m:2026-{confirm}"), (symbol, mother))

    def test_all_six_smr_mothers_are_preserved_and_none_is_selected(self):
        import pattern_cluster_diagnostic as pcd
        with tempfile.TemporaryDirectory() as tmp:
            smr = pcd.smr_evidence(Path(tmp))
        got = [(r["mother"][4:], r["first_sweep"][4:], r["lowest_low_candle"][4:], r["confirm_candle"][4:],
                r["line_risk_pct"]) for r in smr["sequences"]]
        end = ("2026-08-25T10:00", "2026-08-25T10:15")
        self.assertEqual(got, [("2026-08-24T10:30", "2026-08-24T11:00", *end, 3.215),
                               ("2026-08-24T11:45", "2026-08-24T12:30", *end, 3.008),
                               ("2026-08-24T12:00", "2026-08-24T12:30", *end, 2.955),
                               ("2026-08-24T13:15", "2026-08-24T13:45", *end, 2.114),
                               ("2026-08-24T14:30", "2026-08-24T15:00", *end, 2.167),
                               ("2026-08-25T09:30", "2026-08-25T10:00", *end, 3.112)])
        rel = smr["relations"]
        self.assertEqual((rel["one_entry_one_stop"], rel["straddles_3pct"]), (True, True))
        # current engine behaviour, recorded not endorsed: the shortest same-session sequence (ERR-031)
        self.assertEqual(smr["engine_picks_mother"], "15m:2026-08-25T09:30")

    def test_reference_text_cites_no_mod_message(self):
        export = Path.home() / "TradingLab_Data" / "telegram" / "ChatExport_2026-11-28" / "result.json"
        if not export.is_file():
            self.skipTest("raw export not present")
        from run_dev_research_01 import _excerpts
        authors = {m["id"]: str(m.get("from")) for m in json.loads(export.read_text())["messages"]}
        cited = set()
        for group in re.findall(r"g#([\d\s,–-]+)", _excerpts()):
            cited.update(int(x) for x in re.findall(r"\d+", group))
        self.assertTrue(cited)
        self.assertEqual([i for i in sorted(cited) if authors.get(i, "").startswith("Mod")], [])


if __name__ == "__main__":
    unittest.main()
