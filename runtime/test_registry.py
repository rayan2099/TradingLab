"""Tests for the append-only, integrity-checked registry (registry.py)."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import registry
from holdout_guard import HoldoutGuard, SCHEMA as HG_SCHEMA


def exam(**kw):
    r = {'exam_id': '', 'instrument': 'AAPL', 'timeframe': [5, 15], 'decision_cutoff': '2026-11-27T18:00:00+03:00',
         'chart_evidence': 'sha256:abc123', 'rules_invoked': ['zone.buyer', 'method.entry'],
         'system_observations': {'pattern': 'engulf_bull'}, 'investigation_sequence': ['view 15', 'inspect candle'],
         'decision': 'ABSTAIN', 'confidence': None, 'agreement': 'UNLABELED'}
    r.update(kw)
    return r


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        self.ex = self.d / 'examinations.jsonl'
        self.out = self.d / 'outcomes.jsonl'
        self.err = self.d / 'errors.jsonl'


class RecordExamination(Base):
    def test_auto_assigns_unique_ids(self):
        a = registry.record_examination(self.ex, exam()); b = registry.record_examination(self.ex, exam())
        self.assertEqual(a['record']['exam_id'], 'EX-0001'); self.assertEqual(b['record']['exam_id'], 'EX-0002')
        self.assertTrue(registry.verify_chain(self.ex))

    def test_rejects_duplicate_exam_id(self):
        registry.record_examination(self.ex, exam(exam_id='EX-0007'))
        with self.assertRaises(registry.RegistryError):
            registry.record_examination(self.ex, exam(exam_id='EX-0007'), auto_id=False)

    def test_rejects_missing_required(self):
        with self.assertRaises(registry.RegistryError):
            registry.record_examination(self.ex, exam(instrument=None))

    def test_rejects_future_behavior_in_exam_record(self):
        for key in ('later_market_behavior', 'outcome', 'pnl', 'return'):
            with self.assertRaises(registry.RegistryError):
                registry.record_examination(self.ex, exam(**{key: 'rose 5%'}))

    def test_rejects_unknown_field_and_bad_confidence(self):
        with self.assertRaises(registry.RegistryError):
            registry.record_examination(self.ex, exam(invented=True))
        with self.assertRaises(registry.RegistryError):
            registry.record_examination(self.ex, exam(confidence=1.5))

    def test_outcome_recorded_separately_and_does_not_touch_exam(self):
        registry.record_examination(self.ex, exam())
        registry.record_outcome(self.out, 'EX-0001', {'close_after_5_bars': 101.2})
        self.assertEqual(len(registry.records(self.ex)), 1)  # outcome is not an examination
        self.assertNotIn('close_after_5_bars', registry.records(self.ex)[0])


class Integrity(Base):
    def test_tamper_detected(self):
        registry.record_examination(self.ex, exam())
        lines = self.ex.read_text().splitlines(); rec = json.loads(lines[0])
        rec['record']['decision'] = 'PROPOSAL'  # mutate without re-hashing
        self.ex.write_text(json.dumps(rec) + '\n')
        self.assertFalse(registry.verify_chain(self.ex))

    def test_guard_rejects_held_out_record(self):
        salt = 's'; h = hashlib.sha256(f'{salt}:101'.encode()).hexdigest()
        m = self.d / 'ex.json'
        m.write_text(json.dumps({'schema': HG_SCHEMA, 'salt': salt, 'excluded_message_id_hashes': [h], 'excluded_image_sha256': {}}))
        g = HoldoutGuard.load(m)
        rec = exam(); rec['system_observations'] = {'pattern': 'engulf_bull', 'source_message_id': 101}
        from holdout_guard import HoldoutLeak
        with self.assertRaises(HoldoutLeak):
            registry.record_examination(self.ex, rec, guard=g)


class ErrorRegistry(Base):
    def test_error_records_and_validates_taxonomy(self):
        registry.record_error(self.err, {'id': 'ERR-100', 'failure': 'test', 'layer': 'reasoning', 'status': 'TESTED'})
        self.assertEqual(len(registry.records(self.err)), 1)
        with self.assertRaises(registry.RegistryError):
            registry.record_error(self.err, {'id': 'ERR-101', 'failure': 'x', 'layer': 'bogus', 'status': 'TESTED'})
        with self.assertRaises(registry.RegistryError):
            registry.record_error(self.err, {'id': 'ERR-102', 'failure': 'x', 'layer': 'reasoning', 'status': 'maybe'})


class SummaryAndRender(Base):
    def test_summary_counts(self):
        registry.record_examination(self.ex, exam(decision='ABSTAIN', agreement='UNLABELED'))
        registry.record_examination(self.ex, exam(decision='PROPOSAL', agreement='MATCH'))
        registry.record_examination(self.ex, exam(decision='PROPOSAL', agreement='MISMATCH'))
        s = registry.summary(self.ex)
        self.assertEqual(s['total'], 3); self.assertEqual(s['labelled'], 2); self.assertEqual(s['validated_success'], 1)
        self.assertEqual(s['decisions'], {'ABSTAIN': 1, 'PROPOSAL': 2})

    def test_render_markdown(self):
        registry.record_examination(self.ex, exam())
        registry.render_exam_markdown(self.ex, self.d / 'EXAMINATION_REGISTRY.md')
        text = (self.d / 'EXAMINATION_REGISTRY.md').read_text()
        self.assertIn('EX-0001', text); self.assertIn('ABSTAIN', text)


if __name__ == '__main__':
    unittest.main()
