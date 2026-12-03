"""PTDP v1.0 gate tests. Synthetic data only (runtime/fixtures/ptdp_synthetic_long.json)."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import ptdp
from ptdp import AccountState, Gate, PTDPError, ReportStore, compute_risk, render_ar
from ptdp_builder import build_long_report

FIX = json.loads((Path(__file__).with_name('fixtures') / 'ptdp_synthetic_long.json').read_text(encoding='utf-8'))
ACCT = AccountState(equity=10000.0, peak_equity=10000.0, cash=10000.0)
NOW = '2026-12-03T11:16:00+03:00'
PROTOS = {'test-protocol': {'id': 'test-protocol'}}


def rep(**edits):
    r = copy.deepcopy(FIX)
    for path, v in edits.items():
        node = r
        keys = path.split('__')
        for k in keys[:-1]:
            node = node[int(k)] if isinstance(node, list) else node[k]
        last = keys[-1]
        if isinstance(node, list):
            node[int(last)] = v
        else:
            node[last] = v
    return r


def submit(r, acct=ACCT, gate=None):
    g = gate or Gate(protocols=PROTOS)
    return g, g.submit(r, acct, now=NOW)


def has(errors, text):
    return any(text in e for e in errors)


class ValidReport(unittest.TestCase):
    def test_fixture_passes_and_needs_human_approval(self):
        g, rv = submit(rep())
        self.assertTrue(rv.ok, rv.errors)
        self.assertIsNone(rv.permit)  # paper_user: no permit before the human answers
        p = g.approve(rv.sha256, by='rayan', at='2026-12-03T11:20:00+03:00')
        self.assertIsNotNone(p)
        self.assertGreater(p.redeem('SYNTH', 88.85, 88.20, 89.50, '2026-12-03T11:21:00+03:00', ACCT), 0)

    def test_protocol_numerical_example(self):
        """docs/PRE_TRADE_DECISION_PROTOCOL.md §5: 1.00:1 first order only, 1.36:1 both, before costs."""
        sc = compute_risk('long', [{'price': 88.85, 'qty': 1}, {'price': 88.65, 'qty': 1}], 88.20, 89.50, 1e9, {'slippage_pct': 0})
        self.assertAlmostEqual(sc[0]['risk_per_unit'], 0.65); self.assertAlmostEqual(sc[0]['rr_gross'], 1.0)
        self.assertAlmostEqual(sc[1]['avg_entry'], 88.75); self.assertAlmostEqual(sc[1]['risk_per_unit'], 0.55)
        self.assertAlmostEqual(sc[1]['reward_per_unit'], 0.75); self.assertAlmostEqual(sc[1]['rr_gross'], 1.3636, places=4)

    def test_claimed_ratio_not_supported_by_prices_is_rejected(self):
        _, rv = submit(rep(risk__claimed={'rr_gross_all': 2.5}))
        self.assertFalse(rv.ok); self.assertTrue(has(rv.errors, 'claimed rr_gross_all = 2.5'))

    def test_insufficient_data_is_a_valid_abstention(self):
        r = {k: FIX[k] for k in ('schema', 'report_id', 'mode', 'header', 'methodology_refs', 'evidence')}
        r['header'] = dict(r['header'], pattern_status='غير موجود')
        r['decision'] = {'status': 'insufficient_data', 'reasons_ar': ['ما عندنا بيانات اليومي، فما نحكم']}
        _, rv = submit(r)
        self.assertTrue(rv.ok, rv.errors); self.assertIsNone(rv.permit)


class Rejections(unittest.TestCase):
    def test_missing_section(self):
        r = rep(); del r['opposing_evidence']
        _, rv = submit(r); self.assertTrue(has(rv.errors, 'opposing_evidence is required'))

    def test_empty_opposing_evidence(self):
        _, rv = submit(rep(opposing_evidence=[])); self.assertTrue(has(rv.errors, '§4'))

    def test_blocking_opposing_evidence_forces_rejection(self):
        r = rep(); r['opposing_evidence'][0]['blocking'] = True
        _, rv = submit(r); self.assertTrue(has(rv.errors, 'is blocking'))

    def test_english_narrative_rejected(self):
        _, rv = submit(rep(htf__why_here_ar='price is at a prior low on the daily'))
        self.assertTrue(has(rv.errors, 'arabic: $.htf.why_here_ar'))

    def test_wrong_term_rejected(self):
        r = rep(); r['patterns'][0]['name_ar'] = 'نموذج شرائي قوي'
        _, rv = submit(r); self.assertTrue(has(rv.errors, "does not use Abu Abdullah's term"))

    def test_trigger_must_be_teacher_rule(self):
        r = rep(); r['methodology_refs'][1]['classification'] = 'إضافة هندسية'
        _, rv = submit(r); self.assertTrue(has(rv.errors, 'must be a teacher rule'))

    def test_uncited_rule_rejected(self):
        r = rep(); del r['methodology_refs'][1]
        _, rv = submit(r); self.assertTrue(has(rv.errors, 'not cited'))

    def test_unknown_rule_rejected(self):
        r = rep(); r['methodology_refs'][0]['rule_id'] = 'zone.invented'
        _, rv = submit(r); self.assertTrue(has(rv.errors, 'not in the course rule registry'))

    def test_future_candle_rejected(self):
        r = rep(); r['patterns'][0]['candles'].append('2026-12-03T11:30:00+03:00')
        _, rv = submit(r); self.assertTrue(has(rv.errors, 'future information'))

    def test_naive_time_rejected(self):
        _, rv = submit(rep(header__analysis_time='2026-12-03T11:15:00'))
        self.assertTrue(has(rv.errors, 'no time zone'))

    def test_risk_over_one_percent_in_any_fill_scenario(self):
        r = rep(); r['execution_plan']['orders'][1]['qty'] = 120
        _, rv = submit(r)
        self.assertTrue(has(rv.errors, 'scenario 2/2 orders: loss at the stop'))
        self.assertFalse(has(rv.errors, 'scenario 1/2 orders: loss'))

    def test_drawdown_halt(self):
        _, rv = submit(rep(), AccountState(equity=9490, peak_equity=10000, cash=9490))
        self.assertTrue(has(rv.errors, 'halt'))

    def test_several_orders_need_a_rationale(self):
        _, rv = submit(rep(execution_plan__allocation_rationale_ar=''))
        self.assertTrue(has(rv.errors, 'allocation_rationale_ar'))

    def test_close_stop_must_admit_gap_risk(self):
        _, rv = submit(rep(risk__gap_risk_ar='الوقف واضح'))
        self.assertTrue(has(rv.errors, 'close-based stop'))

    def test_approval_question_required(self):
        _, rv = submit(rep(decision__approval_question_ar='نفذ؟'))
        self.assertTrue(has(rv.errors, 'approval_question_ar'))

    def test_schema_missing_field(self):
        r = rep(); del r['header']['data_source']
        _, rv = submit(r); self.assertTrue(has(rv.errors, 'header.data_source: required'))

    def test_live_mode_refused(self):
        _, rv = submit(rep(mode='live')); self.assertTrue(has(rv.errors, 'live (real-money)'))

    def test_unregistered_protocol(self):
        _, rv = submit(rep(mode='historical_experiment', experimental_protocol='made-up'))
        self.assertTrue(has(rv.errors, 'not registered'))

    def test_broken_zone_cannot_carry_a_long(self):
        _, rv = submit(rep(htf__zone_state='ملغاة')); self.assertTrue(has(rv.errors, 'ملغاة'))

    def test_incomplete_pattern_cannot_be_complete(self):
        _, rv = submit(rep(header__pattern_status='قيد التكون')); self.assertTrue(has(rv.errors, 'pattern_status'))


class Permits(unittest.TestCase):
    def setUp(self):
        self.g, self.rv = submit(rep(mode='historical_experiment', experimental_protocol='test-protocol'))
        self.assertTrue(self.rv.ok, self.rv.errors)
        self.p = self.rv.permit

    def test_registered_protocol_issues_permit(self):
        self.assertIsNotNone(self.p)
        kinds = [e['kind'] for e in self.g.store.entries]
        self.assertEqual(kinds, ['report', 'approval'])

    def test_permit_single_use(self):
        self.p.redeem('SYNTH', 88.85, 88.20, 89.50, '2026-12-03T11:20:00+03:00', ACCT)
        with self.assertRaises(PTDPError):
            self.p.redeem('SYNTH', 88.85, 88.20, 89.50, '2026-12-03T11:20:00+03:00', ACCT)

    def test_expired(self):
        with self.assertRaisesRegex(PTDPError, 'expired'):
            self.p.redeem('SYNTH', 88.85, 88.20, 89.50, '2026-12-03T12:01:00+03:00', ACCT)

    def test_material_price_change(self):
        with self.assertRaisesRegex(PTDPError, 'moved materially'):
            self.p.redeem('SYNTH', 89.30, 88.20, 89.50, '2026-12-03T11:20:00+03:00', ACCT)

    def test_plan_change(self):
        with self.assertRaisesRegex(PTDPError, 'does not match'):
            self.p.redeem('SYNTH', 88.85, 88.00, 89.50, '2026-12-03T11:20:00+03:00', ACCT)

    def test_drawdown_at_execution(self):
        with self.assertRaisesRegex(PTDPError, 'halt'):
            self.p.redeem('SYNTH', 88.85, 88.20, 89.50, '2026-12-03T11:20:00+03:00', AccountState(9400, 10000, 9400))

    def test_forged_permit(self):
        fake = ptdp.Permit(**{k: getattr(self.p, k) for k in ('report_sha256', 'report_id', 'mode', 'symbol', 'side', 'planned_price',
                                                              'stop', 'target', 'max_qty', 'valid_until', 'risk_per_unit', 'costs')},
                           _gate=self.g)
        with self.assertRaisesRegex(PTDPError, 'not issued'):
            fake.redeem('SYNTH', 88.85, 88.20, 89.50, '2026-12-03T11:20:00+03:00', ACCT)

    def test_quantity_capped_by_risk_at_execution_price(self):
        q = self.p.redeem('SYNTH', 88.85, 88.20, 89.50, '2026-12-03T11:20:00+03:00', ACCT)
        sc = compute_risk('long', [{'price': 88.85, 'qty': q}], 88.20, 89.50, ACCT.equity, FIX['risk']['costs'])
        self.assertLessEqual(sc[0]['loss_pct_of_equity'], 0.01 + 1e-9)

    def test_human_approval_paths(self):
        g, rv = submit(rep())
        with self.assertRaises(PTDPError):
            g.approve(rv.sha256, by='', at=NOW)
        self.assertIsNone(g.approve(rv.sha256, by='rayan', at=NOW, decision='rejected'))
        g2, bad = submit(rep(opposing_evidence=[]))
        with self.assertRaises(PTDPError):
            g2.approve(bad.sha256, by='rayan', at=NOW)


class Store(unittest.TestCase):
    def test_freezes_accepted_and_rejected_with_arabic_rendering(self):
        with tempfile.TemporaryDirectory() as d:
            g = Gate(ReportStore(d), protocols=PROTOS)
            ok = g.submit(rep(), ACCT, now=NOW)
            bad = g.submit(rep(opposing_evidence=[]), ACCT, now=NOW)
            for rv in (ok, bad):
                self.assertTrue((Path(d) / f'{rv.sha256}.json').exists())
                self.assertTrue((Path(d) / f'{rv.sha256}.ar.md').exists())
            again = ReportStore(d)
            self.assertEqual(len(again.entries), 2); self.assertTrue(again.verify_chain())
            again.entries[0]['payload']['ok'] = False
            self.assertFalse(again.verify_chain())

    def test_hash_excludes_approval_and_outcome(self):
        r = rep(); h = ptdp.report_hash(r)
        r['approval'] = {'by': 'x'}; r['outcome'] = {'R': 1}
        self.assertEqual(h, ptdp.report_hash(r))

    def test_caller_cannot_edit_frozen_report(self):
        r = rep(); g, rv = submit(r)
        r['risk']['stop']['level'] = 1.0
        self.assertEqual(g.store.report(rv.sha256)['risk']['stop']['level'], 88.20)


class Rendering(unittest.TestCase):
    def test_all_ten_sections_and_question(self):
        g, rv = submit(rep())
        md = render_ar(g.store.report(rv.sha256))
        for h in ('أولاً: قراءة الفاصل الكبير', 'ثانياً: القانون الذهبي', 'ثالثاً: القراءة اللحظية', 'رابعاً: الأدلة المعارضة',
                  'خامساً: خطة التنفيذ', 'سادساً: إدارة المخاطر', 'سابعاً: الأهداف', 'ثامناً: السيناريوهات',
                  'تاسعاً: المرجعية المنهجية', 'عاشراً: القرار النهائي', ptdp.APPROVAL_QUESTION_AR, 'الأمر الأول فقط', 'كل الأوامر'):
            self.assertIn(h, md)

    def test_rejected_report_shows_gate_errors_and_no_question(self):
        g, rv = submit(rep(opposing_evidence=[]))
        md = render_ar(g.store.report(rv.sha256))
        self.assertIn('البوابة رفضت التقرير', md); self.assertNotIn(ptdp.APPROVAL_QUESTION_AR, md)


class Builder(unittest.TestCase):
    def build(self, **kw):
        t = '2026-12-01T10:30:00-05:00'
        args = dict(report_id='b1', mode='historical_experiment', protocol='test-protocol', symbol='SYN', asset_name='SYN',
                    market='US (synthetic)', currency='USD', price=100.0, analysis_time=t, data_cutoff=t,
                    timezone='America/New_York', data_source='synthetic',
                    zone={'lo': 99.0, 'hi': 100.2, 'rule_id': 'zone.prior_low', 'type_ar': 'قاع سابق صعد منه السعر وعاد له'},
                    trigger={'rule_id': 'pattern.engulf_bull', 'tf': 15, 'at': t, 'level': 100.0, 'pattern_low': 99.0, 'candles': [t]},
                    stop=99.0, target=102.0, equity=10000.0, costs={'commission_pct': 0.001, 'slippage_pct': 0.0005})
        args.update(kw)
        return build_long_report(**args)

    def test_builder_report_passes_and_sizes_within_one_percent(self):
        _, rv = Gate(protocols=PROTOS).submit(self.build(), ACCT), None
        g = Gate(protocols=PROTOS); rv = g.submit(self.build(), ACCT)
        self.assertTrue(rv.ok, rv.errors); self.assertIsNotNone(rv.permit)
        self.assertLessEqual(rv.computed['scenarios'][0]['loss_pct_of_equity'], 0.01 + 1e-9)

    def test_seller_zone_before_target_rejects(self):
        r = self.build(seller_zone={'lo': 101.0, 'hi': 101.5, 'type_ar': 'قمة سابقة', 'rule_id': 'zone.prior_high'})
        rv = Gate(protocols=PROTOS).submit(r, ACCT)
        self.assertTrue(rv.ok, rv.errors); self.assertEqual(rv.status, 'rejected'); self.assertIsNone(rv.permit)

    def test_fixed_fee_too_large_rejects(self):
        r = self.build(equity=200.0, costs={'commission_fixed': 1.99, 'slippage_pct': 0.0002})
        rv = Gate(protocols=PROTOS).submit(r, AccountState(200, 200, 200))
        self.assertEqual(rv.status, 'rejected'); self.assertIsNone(rv.permit)


class NoLive(unittest.TestCase):
    def test_live_flag_is_off(self):
        self.assertIs(ptdp.LIVE_EXECUTION_ENABLED, False)

    def test_registered_protocols_are_paper_only(self):
        for p in ptdp.load_protocols().values():
            self.assertIs(p['real_money'], False)


if __name__ == '__main__':
    unittest.main()
