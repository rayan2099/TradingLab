"""V5.3 tests: chart tools and the teacher's terms. All model replies are MOCKED.

Market data is the synthetic exam_data fixture (CI) or hand-built candles,
so these tests check the controller, the chart session and the terminology
contract, not trading semantics.
"""
import copy, json, os, unittest

import semantic_v53 as v53
import terms_v53 as T
import evidence_v52 as ev
from chart_v53 import ChartSession, classify, render_svg, MAX_WIDTH, MIN_WIDTH
from mock_policy_v53 import Scripted, compliant, conclude
from test_v52 import platform, first_candidate


def bar(t, o, h, l, c, v=100, short=False):
    return {'t': t, 'end': t + 1, 'o': o, 'h': h, 'l': l, 'c': c, 'v': v, 'short_session_bar': short}


class Base(unittest.TestCase):
    def setUp(self):
        self.p = platform(); self.c = first_candidate(self.p)

    def run_case(self, *replies):
        pol = Scripted(replies); r = v53.investigate(self.p, self.c, pol); return r, pol

    def codes(self, r):
        return [d['code'] for d in r['diagnostics']]


class ChartToolsTests(Base):
    def test_compliant_policy_works_the_chart_and_concludes(self):
        r, pol = self.run_case()
        self.assertEqual(r['status'], 'proposal'); self.assertEqual(r['terminology_validation'], 'passed')
        m = r['metrics']
        self.assertGreaterEqual(len(m['frames_viewed']), 3)
        self.assertEqual(set(m['op_counts']), {'set_timeframe', 'zoom', 'inspect_candle', 'volume_profile', 'render'})
        self.assertLessEqual(m['ops_used'], v53.OP_BUDGET); self.assertFalse(r['approved_for_trading'])
        self.assertIn('render1', r['renders']); self.assertTrue(r['renders']['render1'].startswith('<svg'))

    def test_no_view_ever_shows_a_candle_after_the_cutoff(self):
        r, _ = self.run_case({'action': 'chart', 'ops': [{'op': 'pan', 'direction': 'right', 'bars': 50}, {'op': 'zoom', 'to': 'out'},
                                                          {'op': 'pan', 'to_t': self.p.cutoff + 10 ** 9}]})
        for v in r['views'].values():
            for row in v['rows']:
                self.assertLess(row[0], self.p.cutoff)
        _, pol = self.run_case({'action': 'chart', 'ops': [{'op': 'zoom', 'to': 'out'}, {'op': 'pan', 'direction': 'right', 'bars': 50}]})
        self.assertTrue(pol.payloads[1]['state']['history'][0]['result'][1]['clamped_at_cutoff'])

    def test_pan_right_reports_clamp(self):
        s = ChartSession(self.p, 5)
        self.assertEqual(s.apply({'op': 'pan', 'direction': 'right', 'bars': 5}).get('clamped_at_cutoff'), True)
        self.assertEqual(s.apply({'op': 'pan', 'to_t': self.p.cutoff + 1}).get('clamped_at_cutoff'), True)
        self.assertTrue(s.view()['right_edge_is_latest_closed'])

    def test_platform_future_candle_fails_closed(self):
        p = copy.copy(self.p); real = self.p.read_frame
        p.read_frame = lambda f: real(f) + [bar(self.p.cutoff, 1, 2, 0.5, 1.5)] if f == 15 else real(f)
        r = v53.investigate(p, self.c, Scripted([{'action': 'chart', 'ops': [{'op': 'set_timeframe', 'frame': 15}]}]))
        self.assertEqual(r['status'], 'failed_closed'); self.assertEqual(r['error']['code'], 'FUTURE_CANDLE')

    def test_set_timeframe_keeps_the_same_moment(self):
        s = ChartSession(self.p, 5); s.apply({'op': 'pan', 'direction': 'left', 'bars': 20})
        edge = s.view()['rows'][-1]; s.apply({'op': 'set_timeframe', 'frame': 15})
        last15 = s.view()['rows'][-1]
        self.assertLessEqual(last15[0] + 15 * 60000, edge[0] + 5 * 60000)

    def test_zoom_limits_and_bad_args(self):
        s = ChartSession(self.p, 5)
        s.apply({'op': 'zoom', 'to': 'in'}); self.assertEqual(s.width, MIN_WIDTH)
        self.assertIn('note', s.apply({'op': 'zoom', 'to': 'in'}))
        s.apply({'op': 'zoom', 'to': MAX_WIDTH}); self.assertEqual(s.width, MAX_WIDTH)
        for bad in ({'op': 'zoom', 'to': 7}, {'op': 'zoom'}, {'op': 'pan', 'direction': 'up', 'bars': 3}, {'op': 'fly'}, {'op': 'set_timeframe', 'frame': 30}):
            with self.assertRaises(v53.ChartError):
                s.apply(bad)

    def test_repeated_view_is_repaired_once(self):
        same = {'action': 'chart', 'ops': [{'op': 'set_timeframe', 'frame': 5}]}
        r, pol = self.run_case(same)
        self.assertEqual(self.codes(r), ['REPEATED_VIEW']); self.assertEqual(r['status'], 'proposal')
        self.assertEqual(pol.payloads[1]['state']['repair']['error_code'], 'REPEATED_VIEW')
        self.assertEqual(r['metrics']['repeated_views_blocked'], 1)

    def test_second_violation_fails_closed(self):
        same = {'action': 'chart', 'ops': [{'op': 'set_timeframe', 'frame': 5}]}
        r, _ = self.run_case(same, same)
        self.assertEqual(r['status'], 'failed_closed'); self.assertEqual(r['error']['code'], 'REPAIR_EXHAUSTED')

    def test_ops_are_atomic(self):
        bad = {'action': 'chart', 'ops': [{'op': 'inspect_candle', 'frame': 5, 't': self.c['t']}, {'op': 'zoom', 'to': 'sideways'}]}
        r, pol = self.run_case(bad)
        self.assertEqual(self.codes(r), ['INVALID_ZOOM'])
        self.assertEqual(pol.payloads[1]['evidence']['chart']['inspections'], [])  # rolled back before the repair request
        self.assertEqual(pol.payloads[1]['state']['ops_remaining'], v53.OP_BUDGET)

    def test_op_budget(self):
        too_many = {'action': 'chart', 'ops': [{'op': 'volume_profile'}] * (v53.MAX_OPS_PER_CALL + 1)}
        r, _ = self.run_case(too_many)
        self.assertEqual(self.codes(r)[0], 'OP_BUDGET_EXCEEDED')
        case = v53.Case(self.p, self.c, v53.evaluate_v52(self.p, self.c)); case.round = 1; case.ops_used = v53.OP_BUDGET
        self.assertNotIn('chart', case.allowed_actions())
        case.round = v53.MAX_ROUNDS; self.assertEqual(case.allowed_actions(), ['conclude'])

    def test_unknown_candle(self):
        r, _ = self.run_case({'action': 'chart', 'ops': [{'op': 'inspect_candle', 'frame': 5, 't': 12345}]})
        self.assertEqual(self.codes(r), ['UNKNOWN_CANDLE'])

    def test_payload_shows_one_full_view_and_summaries(self):
        r, pol = self.run_case()
        last = pol.payloads[-1]['evidence']['chart']
        self.assertEqual(last['current']['id'], 'view3'); self.assertEqual([v['id'] for v in last['previous_views']], ['view1', 'view2'])
        self.assertNotIn('rows', last['previous_views'][0])

    def test_render_svg(self):
        s = ChartSession(self.p, 5); svg = render_svg(s.view(), 'AAPL')
        self.assertEqual(svg.count('<line'), s.view()['shown'])


class CandleClassTests(unittest.TestCase):
    def test_thresholds_by_timeframe(self):
        prev = bar(0, 100, 101, 99, 100)
        down = bar(1, 100, 100.5, 98.5, 98.8)  # -1.2 %
        self.assertIn('selling', classify(prev, down, 15)[1]); self.assertIn('selling', classify(prev, down, 5)[1])
        self.assertNotIn('selling', classify(prev, down, 60)[1])
        d35 = bar(1, 100, 100, 96, 96.5)
        self.assertIn('selling', classify(prev, d35, 1440)[1]); self.assertNotIn('selling', classify(prev, d35, 10080)[1])
        self.assertIn('buying', classify(prev, bar(1, 100, 112, 100, 111), 10080)[1])

    def test_gap_and_engulf_classes(self):
        prev = bar(0, 100, 101, 99, 100.5)
        gap = bar(1, 103, 103.5, 99.5, 99.8)  # opens above prev high, falls 3.1 % open->close
        cls = classify(prev, gap, 1440)[1]
        self.assertIn('gap_up_selling', cls)
        bear_ideal = classify(bar(0, 100, 101, 99.5, 100.8), bar(1, 100.9, 101.2, 99.2, 99.6), 15)[1]
        self.assertIn('engulf_bear_ideal', bear_ideal)
        bull_body = classify(bar(0, 100.5, 101.5, 99, 100), bar(1, 99.9, 101, 99.5, 100.7), 15)[1]
        self.assertIn('engulf_bull_body', bull_body)
        self.assertEqual(classify(None, prev, 15), (None, []))

    def test_short_session_bar_never_engulfs(self):
        cls = classify(bar(0, 100, 101, 99.5, 100.8), bar(1, 100.9, 101.2, 99.2, 99.6, short=True), 15)[1]
        self.assertFalse([c for c in cls if c.startswith('engulf')])

    def test_label_uses_teacher_terms(self):
        self.assertEqual(T.label_ar(15, -1.2, ['selling']), 'شمعة بيعية على فاصل ربع ساعة، نسبتها −1.20%')
        self.assertEqual(T.label_ar(5, -0.159, ['engulf_bear_ideal']), 'شمعة ابتلاعية سلبية مثالية على فاصل الخمس دقائق، نسبتها −0.16%')
        self.assertIn('على اليومي', T.label_ar(1440, 0.4, []))


class EvidenceArchiveTests(Base):
    def test_record_keeps_cited_sections(self):
        r, _ = self.run_case()
        r = json.loads(json.dumps(r, ensure_ascii=False))
        arch = r['evidence_archive']
        self.assertEqual(arch['initial_sha256'], r['evidence_archive_sha256'])
        self.assertTrue({'zone.contacts', 'obstruction.references'} <= set(arch['sections']))
        items = {it['id'] for sec in arch['sections'].values() if isinstance(sec, dict) for it in sec.get('items', []) if isinstance(it, dict) and 'id' in it}
        cited = {ref for g in r['proposal'].values() for ref in g['evidence']}
        self.assertTrue(cited & items)  # zc*/ob* ids now resolve from the saved record


class MalformedReplyTests(Base):
    def test_malformed_replies_never_crash_the_runner(self):
        bads = [{'action': 'expand', 'section': []}, {'action': 'chart', 'ops': {}}, {'action': 'chart', 'ops': [[]]},
                {'action': 'chart', 'ops': [{'op': 'set_timeframe', 'frame': []}]}, {'action': 'chart', 'ops': [{'op': 'zoom', 'to': []}]},
                {'action': 'chart', 'ops': [{'op': 'pan', 'to_t': []}]}, {'action': 'chart', 'ops': [{'op': 'inspect_candle', 'frame': {}, 't': []}]},
                {'action': []}, [], None, {'action': 'conclude', 'gates': {'zone': []}}]
        for bad in bads:
            r, _ = self.run_case(bad)
            self.assertEqual(r['status'], 'proposal', bad); self.assertTrue(r['diagnostics'], bad)


class TerminologyTests(Base):
    def test_glossary_comes_from_registry(self):
        self.assertEqual(len(T.RULE_TERMS), len(ev.REGISTRY))
        for code, (term, src, rule) in T.CANDLE_CLASSES.items():
            self.assertTrue(term and src)
            if rule:
                self.assertIn(rule, ev.RULE_BY_ID)
        self.assertEqual(T.RULE_TERMS['volume.definition'], 'شمعة الكميات')

    def test_normalization_is_orthographic_only(self):
        self.assertTrue(T.contains_term('أغلق السعر أعلى شمعة كميات واضحة', 'الإغلاق أعلى شمعة كميات') is False)
        self.assertTrue(T.contains_term('حصل الإغلاق أعلى شمعة الكميات', 'الإغلاق أعلى شمعة كميات'))
        self.assertTrue(T.contains_term('عاد إلى القَاعِ السابق', 'القاع السابق'))
        self.assertFalse(T.contains_term('شمعة حجم عالية', 'شمعة الكميات'))

    def test_attached_prefixes_match(self):
        # Phrases from the first paid reply that were wrongly rejected.
        self.assertTrue(T.contains_term('عاد السعر للقمة السابقة ورفض', 'القمة السابقة'))
        self.assertTrue(T.contains_term('والقمة السابقة فوقنا', 'القمة السابقة'))
        self.assertTrue(T.contains_term('السعر تحت قمم سابقة', 'قمم سابقة'))
        self.assertIn('قمم سابقة', T.accepted_terms('zone.prior_high'))
        self.assertIn('قيعان سابقة', T.accepted_terms('zone.prior_low'))
        # Indefinite with an attached preposition (MSFT paid case).
        self.assertTrue(T.contains_term('ولا عندنا تحول لمنطقة مقابلة', 'المنطقة المقابلة'))
        self.assertTrue(T.contains_term('وقمة سابقة فوقنا', 'القمة السابقة'))
        self.assertFalse(T.contains_term('منطقة غير مقابلة', 'المنطقة المقابلة'))
        # A short word is never cut down to a fragment.
        self.assertEqual(T.normalize('بال'), 'بال')

    def test_missing_terms_reported_for_all_gates_at_once(self):
        def two(p):
            a = conclude(p)
            a['gates']['volume']['reason_ar'] = 'الكمية مرتفعة لكن بلا تصنيف.'
            a['gates']['entry']['reason_ar'] = 'ما عندنا شي واضح إلى الآن.'
            return a
        r, _ = self.run_case(two)
        self.assertEqual(self.codes(r), ['MISSING_TEACHER_TERM'])
        msg = r['diagnostics'][0]['message']
        self.assertIn('gate volume', msg); self.assertIn('gate entry', msg)

    def _mutate(self, gate, **kw):
        def reply(p):
            a = conclude(p); a['gates'][gate].update(kw)
            for k, v in kw.items():
                if v is None:
                    del a['gates'][gate][k]
            return a
        return reply

    def test_missing_reason_ar_is_repaired(self):
        r, _ = self.run_case(self._mutate('zone', reason_ar=None))
        self.assertEqual(self.codes(r), ['MISSING_REASON_AR']); self.assertEqual(r['status'], 'proposal')

    def test_missing_teacher_term_names_rule_and_term(self):
        r, pol = self.run_case(self._mutate('volume', reason_ar='الكمية مرتفعة لكن بلا تصنيف من الخبير.'))
        self.assertEqual(self.codes(r), ['MISSING_TEACHER_TERM'])
        self.assertIn('volume.definition -> «شمعة الكميات»', r['diagnostics'][0]['message'])
        self.assertEqual(r['status'], 'proposal')

    def test_english_reason_ar_rejected(self):
        r, _ = self.run_case(self._mutate('entry', reason_ar='Entry not established (الدخول بعد الاكتمال) because the zone is unknown.'))
        self.assertEqual(self.codes(r), ['REASON_AR_NOT_ARABIC'])

    def test_uncited_selling_candle_claim_is_flagged(self):
        r, _ = self.run_case(self._mutate('entry', reason_ar='ظهرت شمعة بيعية لذلك لا يتحقق الدخول بعد الاكتمال.', evidence=['pattern']))
        self.assertEqual(r['status'], 'proposal')
        self.assertIn('CLASS_CLAIM_UNCITED', [w['code'] for w in r['warnings']])

    def test_v52_contract_still_enforced(self):
        def extra(p):
            a = conclude(p); a['decision'] = 'ABSTAIN'; return a
        r, _ = self.run_case(extra)
        self.assertEqual(self.codes(r), ['INVALID_TOP_LEVEL_KEYS'])

    def test_system_prompt_is_complete(self):
        self.assertNotIn('...', v53.SYSTEM.replace('...</', ''))
        for op in ('set_timeframe', 'zoom', 'pan', 'inspect_candle', 'volume_profile', 'render', 'reason_ar'):
            self.assertIn(op, v53.SYSTEM)
        ex = v53.CONCLUDE_EXAMPLE['gates']
        for g in ex.values():
            for rid in g['rules']:
                self.assertTrue(any(T.contains_term(g['reason_ar'], t) for t in T.accepted_terms(rid)), rid)
        for bookish in ('لم يثبت', 'الأدلة المتاحة', 'القواعد المستخدمة'):
            self.assertNotIn(bookish, json.dumps(ex, ensure_ascii=False))


class SpokenVoiceTests(Base):
    def test_spoken_forms_satisfy_the_term_check(self):
        def spoken(p):
            a = conclude(p); g = a['gates']['entry']
            g['rules'] = ['method.entry']; g['reason_ar'] = 'إذن هذا لا يعطينا دخولا مباشرا، فلا دخول إلا باكتمال نموذج داعم للصعود.'
            a['gates']['volume']['reason_ar'] = 'لاحظ بار الإشارة، كميته ليست عالية، فهذا ما هو بار كميات.'
            return a
        r, _ = self.run_case(spoken)
        self.assertEqual(self.codes(r), []); self.assertEqual(r['status'], 'proposal')

    def test_every_spoken_form_maps_to_a_registry_rule(self):
        for rid, forms in T.SPOKEN.items():
            self.assertIn(rid, ev.RULE_BY_ID)
            for term, count, lessons in forms:
                self.assertGreater(count, 0); self.assertTrue(term.strip()); self.assertTrue(lessons)
        self.assertEqual(T.spoken_term('pattern.engulf_bear'), 'شمعة ابتلاعية سلبية')
        self.assertIn('الابتلاعية البيعية', T.accepted_terms('pattern.engulf_bear'))  # registry term still accepted

    def test_payload_lists_spoken_terms(self):
        _, pol = self.run_case()
        self.assertEqual(pol.payloads[0]['rules']['spoken_terms']['volume.definition'], ['بار كميات', 'شمعة كميات'])

    def test_mock_conclusion_is_spoken_not_bookish(self):
        r, _ = self.run_case()
        text = ' '.join(g['reason_ar'] for g in r['proposal'].values())
        for bookish in ('لم يثبت', 'الأدلة المتاحة', 'القواعد المستخدمة', 'محاكاة'):
            self.assertNotIn(bookish, text)
        self.assertIn('لاحظ', text)

    @unittest.skipUnless(os.environ.get('TRADINGLAB_TRANSCRIPTS'), 'private lesson transcripts not available')
    def test_spoken_counts_match_private_transcripts(self):
        n = ' ' + T.normalize(open(os.environ['TRADINGLAB_TRANSCRIPTS'], encoding='utf-8').read()) + ' '
        for rid, forms in T.SPOKEN.items():
            for term, count, _ in forms:
                self.assertEqual(n.count(' ' + T.normalize(term) + ' '), count, (rid, term))


class StyleGuideTests(unittest.TestCase):
    def test_loader_and_prompt(self):
        import tempfile
        self.assertIsNone(v53.load_style_guide(None) if not os.environ.get('TRADINGLAB_STYLE_GUIDE') else None)
        g = {'schema': 'tradinglab-style-guide-v1', 'voice': ['SYNTHETIC voice rule'], 'phrases': ['لاحظ'],
             'examples': [{'lesson': 'L0', 'shows': 'synthetic', 'text': 'نص تجريبي للاختبار فقط'}]}
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(g, f, ensure_ascii=False)
        prompt = v53.system_prompt(v53.load_style_guide(f.name))
        self.assertTrue(prompt.startswith(v53.SYSTEM)); self.assertIn('نص تجريبي للاختبار فقط', prompt); self.assertIn('do not copy', prompt)
        self.assertEqual(v53.system_prompt(None), v53.SYSTEM)
        with open(f.name, 'w') as h:
            json.dump({'schema': 'other'}, h)
        with self.assertRaises(ValueError):
            v53.load_style_guide(f.name)
        os.unlink(f.name)


if __name__ == '__main__':
    unittest.main()
