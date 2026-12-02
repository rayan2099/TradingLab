"""Offline V5.3 replay on the owner's saved V5 datasets (ALL MOCKED, no network).

Runs the V5.3 Investigator over each dataset.json with scripted policies:
  compliant  - works the chart (inspect, volume, change timeframe, zoom, render) then concludes
  lapse_view - first repeats the starting view (the V5.1 repeated-inspection failure), then complies
  lapse_term - works the chart, then omits the teacher's term «شمعة الكميات» once, then complies
  both       - both lapses in one case: the second must fail closed (one repair per case)
Reports per case: status, diagnostics, timeframes and views, ops, request bytes,
and the Arabic label of the signal candle. Optionally writes the SVG renders and
the full proposals to --renders-dir (owner machine / private folder only).

Usage: python3 replay_v53_datasets.py --v5-dir DIR [--out report.json] [--renders-dir DIR]
"""
import argparse, json, tempfile
from pathlib import Path
from alpaca_v4 import WeeklyPlatform
from run_v52 import verify_chain
from run_v53 import InvestigatorV53, write_case_files
from mock_policy_v53 import Scripted, conclude
import semantic_v53 as v53

SYMBOLS = ('AAPL', 'MSFT', 'NVDA')


def _drop_term(p):
    a = conclude(p); a['gates']['volume']['reason_ar'] = 'الكمية أعلى من الشموع السابقة لكن بلا تصنيف من الخبير.'; return a


SAME_VIEW = {'action': 'chart', 'ops': [{'op': 'pan', 'direction': 'right', 'bars': 5}]}  # already at the latest candle
MODES = {'compliant': [], 'lapse_view': [SAME_VIEW], 'lapse_term': [None, None, _drop_term], 'both': [SAME_VIEW, None, None, _drop_term]}


class Lapse(Scripted):
    """Scripted lapses at fixed points; None means 'use the compliant policy for this call'."""

    def __call__(self, payload):
        self.payloads.append(payload)
        r = self.replies.pop(0) if self.replies else None
        if r is None:
            return self.then(payload)
        return r(payload) if callable(r) else r


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--v5-dir', type=Path, required=True); ap.add_argument('--out', type=Path)
    ap.add_argument('--renders-dir', type=Path)
    a = ap.parse_args()
    report = {'mocked': True, 'network_calls': 0, 'protocol': v53.PROTOCOL, 'limits': {'max_rounds': v53.MAX_ROUNDS, 'op_budget': v53.OP_BUDGET,
              'max_ops_per_call': v53.MAX_OPS_PER_CALL, 'max_repairs': v53.MAX_REPAIRS}, 'symbols': {}, 'totals': {}}
    tot = {m: {'cases': 0, 'valid': 0, 'calls': 0, 'repairs': 0, 'ops': 0, 'request_bytes': 0, 'terminology_failures': 0, 'future_candles': 0}
           for m in MODES}
    for s in SYMBOLS:
        d = json.loads((a.v5_dir / s / 'dataset.json').read_text()); row = {'rows': len(d['rows']), 'sessions': len(d['sessions'])}
        for mode in MODES:
            policies = {}

            def ask(payload):
                key = json.dumps(payload['case']['candidate'], sort_keys=True)
                if key not in policies:
                    policies[key] = Lapse(list(MODES[mode]))
                return policies[key](payload)
            with tempfile.TemporaryDirectory() as t:
                ag = InvestigatorV53(WeeklyPlatform(d, len(d['rows']) - 50), Path(t) / mode, (), 50, ask=ask, case_limit=2)
                while not ag.done:
                    ag.step()
                verify_chain(ag.out)
                if a.renders_dir:
                    dest = a.renders_dir / s / mode; dest.mkdir(parents=True, exist_ok=True); write_case_files(dest, ag.proposals)
            out = []
            for res in ag.proposals:
                m = res['metrics']; cutoff = res['cutoff']
                future = sum(1 for v in res['views'].values() for r in v['rows'] if r[0] >= cutoff)
                insp = res['inspections'][0] if res['inspections'] else None
                out.append({'status': res['status'], 'error': res.get('error'), 'diagnostics': [x['code'] for x in res['diagnostics']],
                            'warnings': [w['code'] for w in res.get('warnings', [])], 'side': res['side'], 'pattern': res['candidate']['pattern'],
                            'calls': m['calls'], 'repairs': m['repairs'], 'ops_used': m['ops_used'], 'op_counts': m['op_counts'],
                            'views': m['views'], 'frames_viewed': m['frames_viewed'], 'request_bytes': m['request_bytes'],
                            'signal_label_ar': insp['label_ar'] if insp else None, 'signal_volume_rank': insp['volume'] if insp else None,
                            'candles_after_cutoff_in_views': future})
                T = tot[mode]; T['cases'] += 1; T['valid'] += res['status'] == 'proposal'; T['calls'] += m['calls']; T['repairs'] += m['repairs']
                T['ops'] += m['ops_used']; T['request_bytes'] += sum(m['request_bytes']); T['future_candles'] += future
                T['terminology_failures'] += sum(x in ('MISSING_TEACHER_TERM', 'MISSING_REASON_AR', 'REASON_AR_NOT_ARABIC') for x in out[-1]['diagnostics'])
            row[mode] = out
        report['symbols'][s] = row
    report['totals'] = tot
    txt = json.dumps(report, ensure_ascii=False, indent=1)
    if a.out:
        a.out.write_text(txt)
    print(txt)


if __name__ == '__main__':
    main()
