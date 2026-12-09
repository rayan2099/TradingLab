"""TL-ISSUE-002: no developed operational path may run without the perception observations unless it says so in writing. Scans every Python file of the
repository for AIDecisionProvider(...) and Agent(...) constructions: perception omitted (default on), perception=True, or perception=False together
with a legacy_perception_ack / legacy ack. Anything else fails this test."""
from __future__ import annotations

import ast
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TARGETS = {"AIDecisionProvider": "legacy_perception_ack", "Agent": "legacy_perception_ack"}
SKIP = {".venv", "node_modules", "__pycache__", ".git"}


def calls():
    for p in REPO.rglob("*.py"):
        if SKIP & set(p.parts) or p.name == "test_perception_path_guard.py":
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        lines = p.read_text(encoding="utf-8").splitlines()
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and "guard-exempt" not in lines[n.lineno - 1]:
                f = n.func
                name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
                if name in TARGETS:
                    yield p.relative_to(REPO), n, name


class TestPathGuard(unittest.TestCase):
    def test_every_construction_is_default_on_or_explicitly_legacy(self):
        seen, bad = 0, []
        for path, n, name in calls():
            if name == "Agent" and not any(isinstance(a, ast.Attribute) or True for a in n.args) and not n.keywords:
                continue
            kw = {k.arg: k.value for k in n.keywords if k.arg}
            if name == "Agent" and not (n.args and len(n.args) >= 2 or "platform" in kw):      # not our runtime Agent (other classes called Agent)
                continue
            seen += 1
            per = kw.get("perception")
            if per is None:
                continue                                                                        # default: perception on
            if isinstance(per, ast.Constant) and per.value is True:
                continue
            ack = kw.get(TARGETS[name])
            if isinstance(per, ast.Constant) and per.value is False:
                if ack is None:
                    bad.append(f"{path}:{n.lineno} perception=False without an acknowledgement")
                continue
            if ack is None:                                                                     # a computed value: must come with an ack so the opt-out is written
                bad.append(f"{path}:{n.lineno} computed perception without an acknowledgement")
        self.assertGreater(seen, 5)
        self.assertEqual(bad, [])

    def test_frozen_exam_runner_opts_out_explicitly(self):
        src = (REPO / "scripts/run_deepseek_v1_exam.py").read_text()
        self.assertIn("perception=False", src)
        self.assertIn("legacy_perception_ack=", src)
        self.assertIn('int(PROPOSED_INFERENCE_SPEC["max_input_tokens_per_request"])', src)      # and keeps the frozen 9,000 bound


class TestPilotDesign(unittest.TestCase):
    def test_truth_scoring_and_no_live_path(self):
        import sys
        sys.path[:0] = [str(REPO / "scripts"), str(REPO / "runtime"), str(REPO / "practice")]
        import perception_pilot_score as S
        from core.market_tools import MarketView
        from core.test_structure_reference import legs_to_bars
        bars = legs_to_bars([100, 110, 105, 115, 108, 120, 112, 125])
        v = MarketView({15: bars}, "T", bars[-1]["end"])
        truth = {"structure": {"60m": "ESTABLISHED_UP"}, "shapes_60m_last12": [["c", "pin_bar", "confirmed"]]}
        good = S.score_against_truth(v, {"reasoning": "ESTABLISHED_UP with a pin bar; NO_TRADE"}, truth, "positive", [{"op": "shapes"}])
        self.assertTrue(good["structure_named_matches_engine"])
        self.assertEqual(good["pattern_claims_supported"], ["pin_bar"])
        bad = S.score_against_truth(v, {"reasoning": "bullish doji and ESTABLISHED_DOWN, go LONG"}, truth, "negative", [])
        self.assertFalse(bad["structure_named_matches_engine"])
        self.assertEqual(bad["pattern_claims_unsupported"], ["doji"])
        self.assertTrue(bad["unsupported_conclusion"])
        import subprocess
        r = subprocess.run([sys.executable, str(REPO / "scripts/perception_pilot.py"), "--live"], capture_output=True, text=True)
        self.assertIn("NOT AUTHORIZED", r.stderr + r.stdout)


if __name__ == "__main__":
    unittest.main()
