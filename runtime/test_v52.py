"""V5.2 regression tests for the five diagnosed V5.1 failures. All model replies are MOCKED.

Each failure has a characterization test (the V5.1 behaviour, kept so the
baseline stays documented) and a V5.2 test. Replies come from the committed
fixture fixtures/v51_traces.json (the model's real recorded V5.1 replies);
market data is the synthetic exam_data fixture, so these tests exercise the
controller contract, not trading semantics.

Full replay against the original saved evidence runs only when
TRADINGLAB_V51_EVIDENCE points at the directory with the original
proposals*.json files.
"""
import copy, json, os, tempfile, unittest
from datetime import date
from pathlib import Path
from unittest import mock

from test_v4 import Fake
from alpaca_v4 import dataset, WeeklyPlatform
from platform_v3 import ScheduledPlatform
from agent import digest
import semantic_v51 as v51
import semantic_v52 as v52
import evidence_v52 as ev
import qualification_v5 as q5
import qualification_v52 as q52
from replay_v51_traces import FIXTURE, Playback, RecordingPlayback, compliant
from run_v52 import InvestigatorV52, verify_chain

TRACES = json.loads(FIXTURE.read_text())['cases']
STEP = 300000


def trace(symbol, i):
    return next(c for c in TRACES if c['symbol'] == symbol and c['case_index'] == i)


def platform(cut=70):
    return WeeklyPlatform(dataset(Fake(), 'AAPL', date(2026, 11, 23), date(2026, 11, 29)), cut)


def first_candidate(p):
    """Return the first engulfing candidate known at the cutoff, built the same way the engine does."""
    from methodology_v12 import engulf
    from adaptive import candle
    bars = p.read_frame(5)
    for a, b in reversed(list(zip(bars, bars[1:]))):
        x = engulf(candle(a), candle(b))
        if x and a['end'] == b['t'] and not b['short_session_bar']:
            return dict(frame=5, t=b['t'], previous_t=a['t'], known_at=b['end'], **x)
    raise AssertionError('synthetic fixture has no engulf')


class Base(unittest.TestCase):
    def setUp(self):
        self.p = platform(); self.c = first_candidate(self.p)

    def v52(self, ask):
        return v52.investigate(self.p, self.c, ask)


class F1RepeatedInspection(Base):
    """V5.1: model repeats inspect 15; the controller raises and the case is lost."""

    def test_v51_characterization(self):
        r = v51.investigate(self.p, self.c, Playback(trace('AAPL', 0)['responses']))
        self.assertEqual(r['status'], 'failed_closed'); self.assertEqual(r['error'], 'ValueError')

    def test_state_lists_inspected_and_allowed_frames(self):
        ask = RecordingPlayback([], then=compliant); r = self.v52(ask)
        self.assertEqual(r['status'], 'proposal')
        s1, s2 = ask.payloads[0]['state'], ask.payloads[1]['state']
        self.assertEqual(s1['inspected_frames'], []); self.assertIn(15, s1['allowed_frames'])
        self.assertEqual(s2['inspected_frames'], [15]); self.assertNotIn(15, s2['allowed_frames'])
        self.assertEqual(s2['history'][0]['action'], {'action': 'inspect', 'frame': 15})
        self.assertIn('added evidence frame_15', s2['history'][0]['result'])

    def test_repeat_is_diagnosed_and_repaired_once(self):
        for sym in ('AAPL', 'MSFT'):
            for i in (0, 1):
                ask = RecordingPlayback(trace(sym, i)['responses'], then=compliant); r = self.v52(ask)
                self.assertEqual(r['status'], 'proposal', (sym, i))
                self.assertEqual(r['diagnostics'][0]['code'], 'REPEATED_INSPECTION')
                self.assertEqual(r['metrics']['repairs'], 1); self.assertEqual(r['metrics']['repeated_inspections_blocked'], 1)
                ins = r['metrics']['inspected_frames']; self.assertEqual(len(ins), len(set(ins)))
                rep = ask.payloads[2]['state']['repair']; self.assertEqual(rep['error_code'], 'REPEATED_INSPECTION')
                self.assertLessEqual(r['metrics']['calls'], 4)

    def test_repeat_without_repair_fails_closed_with_code(self):
        r = self.v52(Playback(trace('AAPL', 0)['responses']))
        self.assertEqual(r['status'], 'failed_closed')
        self.assertEqual([d['code'] for d in r['diagnostics']], ['REPEATED_INSPECTION', 'TRACE_EXHAUSTED'])

    def test_final_round_only_allows_conclude(self):
        ask = RecordingPlayback([{'action': 'inspect', 'frame': 15}, {'action': 'inspect', 'frame': 60}, {'action': 'inspect', 'frame': 1440}], then=compliant)
        r = self.v52(ask)
        self.assertEqual(ask.payloads[2]['state']['allowed_actions'], ['conclude']); self.assertTrue(ask.payloads[2]['state']['must_conclude'])
        self.assertEqual(r['diagnostics'][0]['code'], 'ACTION_NOT_ALLOWED'); self.assertEqual(r['status'], 'proposal')

    def test_inspection_budget(self):
        ask = RecordingPlayback([{'action': 'inspect', 'frame': 15}, {'action': 'inspect', 'frame': 60}], then=compliant)
        r = self.v52(ask); self.assertEqual(r['metrics']['inspected_frames'], [15, 60])
        self.assertEqual(ask.payloads[2]['state']['allowed_frames'], [])


class F2ExtraTopLevelKeys(Base):
    """V5.1: conclusion with extra keys decision/no_orders rejected with no recovery."""

    def recorded_conclusion(self):
        return copy.deepcopy(trace('NVDA', 1)['responses'][1])

    def test_v51_characterization(self):
        r = v51.investigate(self.p, self.c, Playback(trace('NVDA', 1)['responses']))
        self.assertEqual(r['status'], 'failed_closed'); self.assertEqual(r['error'], 'ValueError')
        self.assertEqual(sorted(self.recorded_conclusion()), ['action', 'decision', 'gates', 'no_orders'])

    def test_strict_contract_names_extra_keys(self):
        with self.assertRaises(v52.ProtocolError) as e:
            v52.validate_conclusion(self.recorded_conclusion(), {'initial'}, set())
        self.assertEqual(e.exception.code, 'INVALID_TOP_LEVEL_KEYS'); self.assertEqual(e.exception.detail['extra'], ['decision', 'no_orders'])

    def test_bounded_repair_recovers(self):
        ask = RecordingPlayback(trace('NVDA', 1)['responses'], then=compliant); r = self.v52(ask)
        self.assertEqual(r['status'], 'proposal'); self.assertEqual(r['diagnostics'][0]['code'], 'INVALID_TOP_LEVEL_KEYS')
        self.assertEqual(ask.payloads[-1]['state']['repair']['your_previous_reply_keys'], ['action', 'decision', 'gates', 'no_orders'])
        self.assertIn('BROAD_CITATION', [w['code'] for w in r['warnings']])  # recorded reply cites only 'initial'

    def test_extra_keys_never_silently_accepted(self):
        bad = self.recorded_conclusion()
        r = self.v52(Playback([bad, bad]))
        self.assertEqual(r['status'], 'failed_closed'); self.assertEqual(r['error']['code'], 'REPAIR_EXHAUSTED')
        self.assertIn('INVALID_TOP_LEVEL_KEYS', r['error']['message']); self.assertEqual(r['metrics']['repairs'], 1)

    def test_schema_examples_complete(self):
        self.assertNotIn('...', v52.SYSTEM)
        ex = json.loads(json.dumps(v52.CONCLUDE_EXAMPLE))
        cit = {'zc1', 'zc2', 'ob1', 'frame_15', 'volume', 'pattern', 'deterministic_gates'}
        gates, _ = v52.validate_conclusion(ex, cit, set(ev.RULE_BY_ID)); self.assertEqual(set(gates), set(v52.GATES))

    def test_unknown_rule_and_evidence_rejected(self):
        ex = copy.deepcopy(v52.CONCLUDE_EXAMPLE); ex['gates']['zone']['rules'] = ['invented.rule']
        with self.assertRaises(v52.ProtocolError) as e:
            v52.validate_conclusion(ex, {'zc1', 'zc2', 'ob1', 'frame_15', 'volume', 'pattern', 'deterministic_gates'}, set())
        self.assertEqual(e.exception.code, 'UNRECOGNIZED_RULE')
        ex = copy.deepcopy(v52.CONCLUDE_EXAMPLE); ex['gates']['zone']['evidence'] = ['zc99']
        with self.assertRaises(v52.ProtocolError) as e:
            v52.validate_conclusion(ex, {'zc1'}, set())
        self.assertEqual(e.exception.code, 'UNRECOGNIZED_EVIDENCE')


class EvidenceArchive(Base):
    """A saved record must resolve its own citations without re-running the case (review on PR #6)."""

    def test_cited_ids_resolve_from_the_record(self):
        r = json.loads(json.dumps(self.v52(RecordingPlayback([{'action': 'inspect', 'frame': 15}], then=compliant))))
        self.assertEqual(r['status'], 'proposal')
        arch = r['evidence_archive']; secs = arch['sections']
        self.assertEqual(arch['initial_sha256'], r['evidence_archive_sha256']); self.assertIn('frame_15', secs)
        ids = set(secs)
        for k, sec in secs.items():
            ids.update(f'{k}:{b["t"]}' for b in sec.get('bars', []) if isinstance(b, dict) and 't' in b)
            ids.update(it['id'] for it in sec.get('items', []) if isinstance(it, dict) and 'id' in it)
        for name, g in r['proposal'].items():
            for ref in g['evidence']:
                self.assertIn(ref, ids, (name, ref))

    def test_failed_case_keeps_archive(self):
        r = self.v52(Playback(trace('AAPL', 0)['responses']))
        self.assertEqual(r['status'], 'failed_closed'); self.assertIn('frame_15', r['evidence_archive']['sections'])


class F3ErrorsKeepMessages(Base):
    """V5.1 saved only type(e).__name__; the message was lost."""

    def test_v51_characterization(self):
        r = v51.investigate(self.p, self.c, Playback(trace('AAPL', 0)['responses']))
        self.assertEqual(r['error'], 'ValueError'); self.assertNotIn('repeated', json.dumps(r['error']))

    def test_structured_diagnostics(self):
        r = self.v52(Playback(trace('AAPL', 0)['responses']))
        d = r['diagnostics'][0]
        for k in ('code', 'message', 'stage', 'round', 'call', 'response_excerpt'):
            self.assertIn(k, d)
        self.assertIn('already inspected', d['message']); self.assertEqual(d['round'], 2); self.assertEqual(d['call'], 2)
        self.assertIn('"frame": 15', d['response_excerpt'])
        self.assertEqual(r['error']['code'], 'TRACE_EXHAUSTED')

    def test_transport_error_message_kept_no_repair(self):
        def boom(_):
            raise v52.ModelError('MODEL_INCOMPLETE', "finish_reason='length'")
        r = self.v52(boom)
        self.assertEqual(r['error'], {'code': 'MODEL_INCOMPLETE', 'message': "ModelError: finish_reason='length'"})
        self.assertEqual(r['metrics']['calls'], 1); self.assertEqual(r['metrics']['repairs'], 0)

    def test_excerpt_bounded(self):
        r = self.v52(Playback([{'action': 'shout', 'x': 'y' * 5000}] * 2))
        self.assertLess(len(r['diagnostics'][0]['response_excerpt']), 700)

    def test_client_enforces_ceilings_before_network(self):
        with mock.patch.dict(os.environ, {'DEEPSEEK_API_KEY': 'placeholder-not-a-key'}), mock.patch.object(v52, 'build_opener', side_effect=AssertionError('network')):
            c = v52.DeepSeekV52(max_calls=0)
            with self.assertRaises(v52.ModelError) as e:
                c({'x': 1})
            self.assertEqual(e.exception.code, 'CALL_BUDGET_EXHAUSTED')
            c = v52.DeepSeekV52(max_calls=5, max_request_bytes=100)
            with self.assertRaises(v52.ModelError) as e:
                c({'x': 1})
            self.assertEqual(e.exception.code, 'REQUEST_TOO_LARGE'); self.assertEqual(c.calls, 0)


def custom_platform(tail):
    """One synthetic regular session: flat bars, then the given (o,h,l,c) tail."""
    start = 1795444200000; rows = []
    for i in range(78 - len(tail)):
        rows.append(dict(t=start + i * STEP, o=100.0, h=100.5, l=99.5, c=100.2 if i % 2 else 99.8, v=1000.0))
    for j, (o, h, l, c) in enumerate(tail):
        rows.append(dict(t=start + (78 - len(tail) + j) * STEP, o=o, h=h, l=l, c=c, v=2000.0))
    return ScheduledPlatform(rows, 'SYN:SIDE', [{'start': start, 'end': start + 78 * STEP}], 78, 'synthetic'), rows


class F4AmbiguousDirection(unittest.TestCase):
    """V5 assigned side='buy' to every pattern except engulf_bear."""

    def bear_inside(self):
        # mother, inside, bearish confirmation closing below the mother low
        p, rows = custom_platform([(100, 102, 98, 101), (100.5, 101.5, 98.5, 100), (99.5, 100, 96, 97)])
        c = dict(frame=5, pattern='inside', previous_t=rows[-3]['t'], t=rows[-1]['t'], known_at=rows[-1]['t'] + STEP, reference=102, course_rule='pattern.inside', quality='synthetic')
        return p, c

    def test_v5_characterization_defaults_to_buy(self):
        p, c = self.bear_inside(); self.assertEqual(q5.evaluate(p, c)['side'], 'buy')
        c2 = dict(c, pattern='false_break', course_rule='pattern.false_break'); self.assertEqual(q5.evaluate(p, c2)['side'], 'buy')

    def test_v52_derives_or_returns_unknown(self):
        p, c = self.bear_inside(); r = q52.evaluate(p, c)
        self.assertEqual(r['side'], 'sell'); self.assertIn('below mother low', r['side_basis'])
        r = q52.evaluate(p, dict(c, pattern='false_break', course_rule='pattern.false_break'))
        self.assertIsNone(r['side']); self.assertEqual(r['gates']['zone']['contacts'], []); self.assertEqual(r['gates']['obstruction']['references'], [])
        self.assertEqual(r['gates']['zone']['rule_ids'], ['zone.buyer', 'zone.seller']); self.assertEqual(r['decision'], 'ABSTAIN')

    def test_derive_side_cases(self):
        m = dict(o=100, h=102, l=98, c=101)
        self.assertEqual(q52.derive_side({'pattern': 'engulf_bull'}, [])[0], 'buy')
        self.assertEqual(q52.derive_side({'pattern': 'engulf_bear'}, [])[0], 'sell')
        self.assertEqual(q52.derive_side({'pattern': 'fakey'}, [m, dict(m, c=103)])[0], 'buy')
        self.assertIsNone(q52.derive_side({'pattern': 'fakey'}, [m, dict(m, c=100)])[0])
        self.assertIsNone(q52.derive_side({'pattern': 'inside'}, [m])[0])
        self.assertIsNone(q52.derive_side({'pattern': 'pin'}, [m, m])[0])

    def test_unknown_side_reaches_model_as_unknown(self):
        p, c = self.bear_inside(); c = dict(c, pattern='false_break', course_rule='pattern.false_break')
        ask = RecordingPlayback([], then=compliant); r = v52.investigate(p, c, ask)
        self.assertIsNone(ask.payloads[0]['case']['side']); self.assertEqual(r['status'], 'proposal'); self.assertFalse(r['approved_for_trading'])

    def test_engulf_sides_unchanged(self):
        for t in TRACES:
            exp = 'sell' if t['candidate']['pattern'] == 'engulf_bear' else 'buy'
            self.assertEqual(t['v5_side'], exp); self.assertEqual(q52.derive_side(t['candidate'], [])[0], exp)


class F5OversizedPayload(Base):
    """V5.1 sent the full 47-rule registry and every opposing pivot on every call."""

    def heavy_initial(self, n=400):
        init = q52.evaluate(self.p, self.c); refs = []
        for i in range(n):
            refs.append({'kind': 'high' if init['side'] == 'buy' else 'low', 'price': round(self.c['reference'] + (1 if init['side'] == 'buy' else -1) * (0.01 + i * 0.01), 2), 't': 1795000000000 + i * STEP, 'known_at': 1795000000000 + (i + 2) * STEP, 'frame': (5, 15, 60)[i % 3]})
        init['gates']['obstruction']['references'] = refs
        return init

    def test_v51_characterization_sends_everything(self):
        init = self.heavy_initial(); pl = []
        orig = v51.evaluate
        try:
            v51.evaluate = lambda p, c: init
            v51.investigate(self.p, self.c, lambda x: pl.append(x) or {'action': 'inspect', 'frame': 15})
        finally:
            v51.evaluate = orig
        self.assertEqual(len(pl[0]['rules']), 47); self.assertEqual(len(pl[0]['evidence']['initial']['gates']['obstruction']['references']), 400)

    def test_v52_sends_relevant_rules_and_pages_evidence(self):
        init = self.heavy_initial(); ask = RecordingPlayback([{'action': 'expand', 'section': 'obstruction.references'}], then=compliant)
        r = v52.investigate(self.p, self.c, ask, initial_fn=lambda p, c: init)
        first = ask.payloads[0]
        self.assertLessEqual(len(first['rules']['items']), 20); self.assertIn(self.c['course_rule'], [x['id'] for x in first['rules']['items']])
        ob = first['evidence']['obstruction.references']
        self.assertEqual(ob['total_raw_pivots'], 400); self.assertEqual(len(ob['items']), ev.PAGE); self.assertEqual(ob['omitted'], ob['total_levels'] - ev.PAGE)
        dists = [abs(x['price'] - self.c['reference']) for x in ob['items']]; self.assertEqual(dists, sorted(dists))
        self.assertEqual(len(ask.payloads[1]['evidence']['obstruction.references']['items']), 2 * ev.PAGE)
        self.assertEqual(r['evidence_archive_sha256'], digest(init)); self.assertEqual(r['status'], 'proposal')

    def test_malformed_expand_section_is_repaired_not_crashed(self):
        init = self.heavy_initial()
        for bad in ([], {}, 3, None):
            ask = RecordingPlayback([{'action': 'expand', 'section': bad}], then=compliant)
            r = v52.investigate(self.p, self.c, ask, initial_fn=lambda p, c: init)
            self.assertEqual(r['diagnostics'][0]['code'], 'INVALID_EXPAND', bad); self.assertEqual(r['status'], 'proposal', bad)

    def test_v52_request_much_smaller_than_v51(self):
        init = self.heavy_initial(); old = []
        old_payload = {'symbol': self.p.symbol, 'rules': v51.RULES, 'candidate': self.c, 'cutoff': self.p.cutoff, 'source': self.p.source(5), 'evidence': {'initial': init}, 'final_round': False}
        old_bytes = len(v51.SYSTEM.encode()) + len(json.dumps(old_payload, ensure_ascii=False).encode())
        ask = RecordingPlayback([], then=compliant); r = v52.investigate(self.p, self.c, ask, initial_fn=lambda p, c: init)
        self.assertLess(r['metrics']['request_bytes'][0], 0.4 * old_bytes)

    def test_rules_keep_provenance(self):
        rules = ev.compact_rules(ev.relevant_rule_ids({'course_rule': 'pattern.engulf_bull'}, 'buy'))
        self.assertIn('source_document', rules['shared']); self.assertTrue(all(x['source_lines'] for x in rules['items']))
        self.assertEqual(rules['shared']['expert'], 'Abu Abdullah')


class Integration(Base):
    def test_full_replay_with_v52_investigator(self):
        with tempfile.TemporaryDirectory() as t:
            a = InvestigatorV52(self.p, Path(t) / 'run', (), 50, ask=RecordingPlayback([], then=compliant), case_limit=2)
            while not a.done:
                a.step()
            self.assertEqual(len(a.proposals), 2); self.assertEqual(a.advanced, 50)
            self.assertTrue(all(x['status'] == 'proposal' and not x['approved_for_trading'] for x in a.proposals))
            verify_chain(a.out)
            self.assertTrue(all(d['decision'] == 'ABSTAIN' and d['hypothetical_orders'] == 0 for d in a.decisions))

    def test_no_future_bars_sent(self):
        ask = RecordingPlayback([], then=compliant); self.v52(ask)
        for pl in ask.payloads:
            for k, s in pl['evidence'].items():
                if k.startswith('frame_'):
                    self.assertTrue(all(row[1] <= pl['case']['cutoff'] for row in s['bars']['rows']))

    def test_future_candle_from_platform_fails_closed(self):
        real = self.p.read_frame
        self.p.read_frame = lambda f: real(f) + [dict(real(f)[-1], end=self.p.cutoff + STEP)] if f == 60 else real(f)
        r = self.v52(Playback([{'action': 'inspect', 'frame': 60}]))
        self.assertEqual(r['error']['code'], 'FUTURE_CANDLE')


@unittest.skipUnless(os.environ.get('TRADINGLAB_V51_EVIDENCE'), 'original V5.1 proposals*.json not available (set TRADINGLAB_V51_EVIDENCE)')
class SavedTraceReplay(unittest.TestCase):
    """MOCKED replay of the six real saved cases; needs the private evidence files."""

    @classmethod
    def setUpClass(cls):
        from replay_v51_traces import run
        cls.r = run(Path(os.environ['TRADINGLAB_V51_EVIDENCE']))

    def test_v51_reproduced_exactly(self):
        self.assertTrue(all(c['v51_playback']['matches_recording'] for c in self.r['cases']))
        t = self.r['totals']['v51_playback']; self.assertEqual((t['cases'], t['valid'], t['calls'], t['est_input_tokens']), (6, 1, 11, 213327))

    def test_v52_failures_all_diagnosed(self):
        t = self.r['totals']['v52_playback']; self.assertEqual(t['failures'], t['diagnosed_failures'])

    def test_v52_repair_and_compliant(self):
        for m in ('v52_playback_repair', 'v52_compliant'):
            t = self.r['totals'][m]; self.assertEqual(t['valid'], 6, m); self.assertEqual(t['repeated_inspections_executed'], 0)
        self.assertLessEqual(self.r['totals']['v52_compliant']['est_input_tokens'], 85331)


if __name__ == '__main__':
    unittest.main()
