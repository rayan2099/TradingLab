"""Claude agent adapter: plan -> PTDP gate -> owner decision -> simulated fill/exit. Synthetic bars only."""
import hashlib, json, os, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import claude_pilot as C
from server import Lab


def dataset(dirname, start):
    rows, p = [], 100.0
    for i in range(78 * 3):
        o = p; c = o + (0.05 if i % 3 else -0.04)
        rows.append(dict(t=start + i * 300000, o=round(o, 2), h=round(max(o, c) + .05, 2), l=round(min(o, c) - .05, 2), c=round(c, 2), v=1000 + i))
        p = c
    sess = [dict(start=start + d * 86400000, end=start + d * 86400000 + 78 * 300000) for d in range(3)]
    for d, s in enumerate(sess):  # place each session's bars on its own day
        for k in range(78):
            rows[d * 78 + k]['t'] = s['start'] + k * 300000
    f = Path(dirname) / 'AAPL.json'
    f.write_text(json.dumps(dict(symbol='AAPL', source='synthetic test only', sessions=sess, rows=rows)))
    return [dict(market='US', symbol='AAPL', path=str(f), sha256=hashlib.sha256(f.read_bytes()).hexdigest())]


class ClaudePilotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        start = int(datetime(2026, 11, 24, 14, 30, tzinfo=timezone.utc).timestamp() * 1000)
        m = dataset(self.tmp.name, start)
        self.lab = Lab(m, start + 2 * 86400000 + 30 * 300000, Path(self.tmp.name) / 'j.jsonl')
        self.sym = 'US:AAPL'

    def obs(self):
        return [dict(symbol=self.sym, frames=[self.lab.chart(self.sym, f, C.BARS[f]) for f in C.FRAMES])]

    def result(self, **over):
        frames = self.obs()[0]['frames']; b5 = frames[3]['bars']; last = b5[-1]
        lo = min(b['l'] for b in b5[-3:])
        p = dict(symbol=self.sym,
                 zone=dict(lo=lo - .3, hi=lo + .3, rule_id='zone.prior_low', type_ar='منطقة قاع سابق', timeframe='يومي', formed=str(frames[0]['bars'][0]['end'])),
                 trigger=dict(rule_id='pattern.engulf_bull', tf=5, bar_end=last['end'], level=last['c'], candle_ends=[b5[-2]['end'], last['end']],
                              volume_ar='بار كميات عادي', detail_ar='شمعة ابتلاعية على الخمس دقائق'),
                 stop=round(lo - .05, 2), target=round(last['c'] + 3 * (last['c'] - lo + .05), 2), trend_ar='المسار صاعد',
                 why_here_ar='لاحظ، السعر عاد لقاع سابق', target_rationale_ar='الهدف تحت القمة السابقة', seller_zone=None,
                 opposing=[dict(factor_ar='الكميات عادية', why_not_blocking_ar='النموذج مكتمل بإغلاق')],
                 assessment={k: dict(score=60, reason_ar='تقييم اختباري', evidence_ref='5m') for k in C.WEIGHTS})
        p.update(over)
        return dict(symbols=[dict(symbol=self.sym, decision='candidate', note_ar='لاحظ هذه الشمعة', next_condition_ar='لا شيء',
                                  levels=[dict(frame=5, price=last['c'], bar_end=last['end'], kind='trigger', reason_ar='إغلاق')])],
                    proposal=p, position=None)

    def submit(self, res):
        acts, notes = C.to_actions(res, self.obs(), self.lab.portfolio.snapshot(), self.lab.cutoff, 'claude-opus')
        out = []
        for a in acts:
            if a['op'] == 'analysis_note':
                continue
            a['cutoff'] = self.lab.cutoff; out.append((a['op'], self.lab.action(a)))
        return out, notes

    def test_plan_passes_gate_then_owner_approval_fills_next_open(self):
        out, notes = self.submit(self.result())
        intent = dict(out)['paper_intent']
        self.assertTrue(intent['accepted'], intent['ptdp']['errors'])
        sha = intent['ptdp']['sha256']
        rep = self.lab.proposals[sha]['report']
        self.assertEqual(rep['agent']['name'], 'claude-research-trader')
        self.assertIn('شمعة ابتلاعية', self.lab.proposals[sha]['report_ar'])
        self.lab.action(dict(op='agent_done', cutoff=self.lab.cutoff))
        with self.assertRaises(ValueError):  # replay cannot advance past a pending proposal
            self.lab.action(dict(op='auto_advance'))
        self.lab.action(dict(op='owner_decision', sha256=sha, choice='approve'))
        self.lab.action(dict(op='advance'))
        self.assertIn(self.sym, self.lab.portfolio.positions)
        risk = self.lab.portfolio.positions[self.sym]['risk']
        self.assertLessEqual(risk, self.lab.portfolio.state().equity * .0101)

    def test_agent_exit_closes_at_next_open(self):
        out, _ = self.submit(self.result())
        sha = dict(out)['paper_intent']['ptdp']['sha256']
        self.lab.action(dict(op='agent_done', cutoff=self.lab.cutoff))
        self.lab.action(dict(op='owner_decision', sha256=sha, choice='approve'))
        self.lab.action(dict(op='advance'))
        res = self.result(); res['proposal'] = None
        res['position'] = dict(symbol=self.sym, action='exit_next_open', reason_ar='شمعة بيعية، البائع قوي')
        acts, _ = C.to_actions(res, self.obs(), self.lab.portfolio.snapshot(), self.lab.cutoff, 'claude-opus')
        self.assertIn('agent_exit', [a['op'] for a in acts])
        for a in acts:
            a['cutoff'] = self.lab.cutoff; self.lab.action(a)
        self.lab.action(dict(op='advance'))
        self.assertFalse(self.lab.portfolio.positions)
        self.assertEqual(self.lab.portfolio.closed[-1]['reason'], 'agent_exit_next_open')

    def test_future_or_unseen_bar_is_refused_before_the_gate(self):
        res = self.result()
        res['proposal']['trigger']['bar_end'] = self.lab.cutoff + 300000
        out, notes = self.submit(res)
        self.assertNotIn('paper_intent', dict(out))
        self.assertTrue(any('revealed' in n for n in notes))

    def test_wide_stop_and_target_in_seller_zone_refused(self):
        res = self.result(stop=50.0)
        self.assertNotIn('paper_intent', dict(self.submit(res)[0]))
        r2 = self.result(); r2['proposal']['seller_zone'] = dict(lo=r2['proposal']['target'] - .1, hi=r2['proposal']['target'] + 1, type_ar='قمة سابقة')
        self.assertNotIn('paper_intent', dict(self.submit(r2)[0]))

    def test_no_new_proposal_while_holding(self):
        snap = dict(self.lab.portfolio.snapshot(), positions=[dict(symbol=self.sym)])
        acts, notes = C.to_actions(self.result(), self.obs(), snap, self.lab.cutoff, 'claude-opus')
        self.assertNotIn('paper_intent', [a['op'] for a in acts])

    def test_agent_cannot_exit_what_it_does_not_hold_or_approve(self):
        with self.assertRaises(ValueError):
            self.lab.action(dict(op='agent_exit', symbol=self.sym, cutoff=self.lab.cutoff, reason_ar='خروج'))

    def test_cli_is_sandboxed_and_strips_api_key(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen['cmd'] = cmd; seen['env'] = kw['env']; seen['cwd'] = kw['cwd']
            self.assertEqual(os.listdir(kw['cwd']), [])
            return mock.Mock(stdout=json.dumps(dict(subtype='success', is_error=False, structured_output={'symbols': [], 'proposal': None, 'position': None})), stderr='')
        with mock.patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'sk-test'}), \
             mock.patch('shutil.which', return_value='/usr/bin/claude'), mock.patch('subprocess.run', fake_run):
            C.call_claude('sys', '{}', {'type': 'object'}, 'opus', 10, False, None)
        self.assertNotIn('ANTHROPIC_API_KEY', seen['env'])
        cmd = seen['cmd']
        self.assertEqual(cmd[cmd.index('--tools') + 1], '')
        self.assertIn('--strict-mcp-config', cmd)
        self.assertIn('--no-session-persistence', cmd)

    def test_user_message_contains_no_bar_after_cutoff(self):
        msg = json.loads(C.user_message(self.lab.cutoff, self.obs(), self.lab.portfolio.snapshot(), {}))
        ends = [r[0] for fr in msg['symbols'][self.sym].values() for r in fr]
        self.assertTrue(ends and max(ends) <= self.lab.cutoff)

    def test_schema_and_prompt_build(self):
        s = C.output_schema([self.sym])
        self.assertIn('proposal', s['properties'])
        self.assertIn('pattern.engulf_bull', C.TRIGGER_RULES)
        self.assertIn('مناطق صناع السوق', C.system_prompt())


if __name__ == '__main__':
    unittest.main()
