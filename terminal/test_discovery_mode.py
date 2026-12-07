"""Tests for advisory event-driven discovery_mode in terminal/server.py."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from server import Lab
from opportunity_memory import STEP


class DiscoveryModeTests(unittest.TestCase):
    def _build_fixture(self, root: Path):
        start = int(datetime(2026, 9, 1, 13, 30, tzinfo=timezone.utc).timestamp() * 1000)
        manifest = []
        # AAA..EEE so shortlist (limit=3) picks top-3 while EEE remains unshortlisted on bar 2
        for sym, delta in (("AAA", 1.0), ("BBB", 0.9), ("CCC", 0.8), ("DDD", 0.0), ("EEE", 0.0)):
            rows = []
            for i in range(6):
                c = 10.0 + i * delta
                o = c - (0.2 if i == 1 and delta > 0 else 0.0)
                if sym in ("AAA", "BBB", "CCC") and i == 1:
                    # Trigger bullish_body_engulf on bar 1 by making bar 0 bearish and bar 1 bullish engulfing
                    rows[0] = dict(t=start, o=10.5, h=10.6, l=9.9, c=10.0, v=100)
                    rows.append(dict(t=start + STEP, o=9.95, h=11.0, l=9.9, c=10.8, v=300))
                else:
                    rows.append(dict(t=start + i * STEP, o=10.0, h=max(10.1, c + 0.1), l=min(9.9, c - 0.1), c=c or 10.0, v=100))
            fp = root / f"{sym}.json"
            fp.write_text(json.dumps(dict(symbol=sym, source="synthetic test", sessions=[dict(start=start, end=start + 6 * STEP)], rows=rows)))
            manifest.append(dict(market="US", symbol=sym, path=str(fp), sha256=hashlib.sha256(fp.read_bytes()).hexdigest()))
        return manifest, start

    def test_discovery_allows_unshortlisted_symbol_while_preserving_ptdp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest, start = self._build_fixture(root)
            journal = root / "disc.jsonl"
            lab = Lab(manifest, start + 2 * STEP, journal, event_mode=True, discovery_mode=True)

            ev = lab.local_events()
            self.assertFalse(ev["methodology_verified"])
            self.assertTrue(ev["advisory_only"])
            self.assertTrue(any(e["symbol"] == "US:AAA" and e["kind"] == "bullish_body_engulf" for e in ev["events"]))

            screen = lab.screening()
            req = set(screen["required_symbols"])
            self.assertNotIn("US:EEE", req)

            # Without discovery_mode, US:EEE fails; WITH discovery_mode, US:EEE succeeds
            cut = lab.cutoff
            for sym in sorted(req):
                lab.action(dict(op="analysis", symbol=sym, cutoff=cut, note="trap review", decision="abstain"))
            r_extra = lab.action(
                dict(
                    op="analysis",
                    symbol="US:EEE",
                    cutoff=cut,
                    note="independent multi-TF discovery",
                    decision="reject",
                    levels=[dict(frame=5, price=10.0, bar_end=cut, kind="support", reason_ar="دعم") , dict(frame=5, price=999.9, bar_end=cut, kind="support", reason_ar="وهمي")],
                )
            )
            self.assertTrue(r_extra["recorded"])
            # Fabricated 999.9 level must still be rejected by OHLC verification
            self.assertEqual(lab.observations["US:EEE"]["rejected_levels"], 1)
            self.assertEqual(len(lab.observations["US:EEE"]["levels"]), 1)

            # PTDP still strictly rejects paper_intent lacking valid report
            bad_intent = lab.action(dict(op="paper_intent", symbol="US:EEE"))
            self.assertFalse(bad_intent["accepted"])
            self.assertFalse(bad_intent["executed"])

            done = lab.action(dict(op="agent_done", cutoff=cut))
            self.assertTrue(done["finalized"])
            self.assertEqual(done["independent_discoveries"], ["US:EEE"])

            # Checkpoint recovery preserves discovery_mode
            recovered = Lab(manifest, 0, journal, event_mode=True, discovery_mode=True)
            self.assertTrue(recovered.discovery_mode)
            with self.assertRaises(ValueError):
                Lab(manifest, 0, journal, event_mode=True, discovery_mode=False)


if __name__ == "__main__":
    unittest.main()
