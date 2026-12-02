"""Full-fidelity offline replay on the owner's saved V5 datasets (ALL MOCKED, no network).

1. Re-runs the original V5.1 Investigator on each dataset.json, with the model
   replaced by playback of its recorded replies, and checks that the
   regenerated proposals equal the saved proposals.json (status, error, trace,
   evidence) and that the event hash chain verifies.
2. Runs the V5.2 Investigator on the same replay with all five timeframes:
   (a) recorded replies, then the scripted contract-following policy on repair;
   (b) the scripted policy only.

Usage: python3 replay_v5_datasets.py --v5-dir DIR --v51-dir DIR [--out report.json]
"""
import argparse, json, tempfile
from pathlib import Path
from alpaca_v4 import WeeklyPlatform
from run_v51 import Investigator
from run_v52 import InvestigatorV52, verify_chain
from replay_v51_traces import FIXTURE, Playback, RecordingPlayback, compliant, fit, v51_payload_bytes
import semantic_v52 as v52

SYMBOLS = ('AAPL', 'MSFT', 'NVDA')


def strip(x):
    return {k: x.get(k) for k in ('status', 'error', 'trace', 'evidence', 'cutoff', 'candidate')}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--v5-dir', type=Path, required=True); ap.add_argument('--v51-dir', type=Path, required=True); ap.add_argument('--out', type=Path)
    a = ap.parse_args(); fx = json.loads(FIXTURE.read_text())['cases']
    # token calibration on the 11 real calls (same as replay_v51_traces)
    calib = []
    for s in SYMBOLS:
        saved = json.loads((a.v51_dir / s / 'proposals.json').read_text())
        for fc in [c for c in fx if c['symbol'] == s]:
            rec = saved[fc['case_index']]
            for b, u in zip(v51_payload_bytes(s, fc['candidate'], rec, len(fc['responses'])), fc['usage']):
                calib.append((b, u['prompt_tokens']))
    ka, kb, resid = fit([(x['other'], y) for x, y in calib]); const = calib[0][0]['system'] + calib[0][0]['rules']

    def est(payloads):
        tot = 0
        for pl in payloads:
            rb = len(json.dumps(pl['rules'], ensure_ascii=False).encode()); s = len(v52.SYSTEM.encode())
            tot += round(kb * (s + rb) / const + ka * (len(json.dumps(pl, ensure_ascii=False).encode()) - rb))
        return tot

    report = {'mocked': True, 'network_calls': 0, 'symbols': {}, 'totals': {}}
    tot = {m: {'cases': 0, 'valid': 0, 'calls': 0, 'est_input_tokens': 0, 'repairs': 0, 'repeated_inspections_executed': 0} for m in ('v52_playback_repair', 'v52_compliant')}
    for s in SYMBOLS:
        d = json.loads((a.v5_dir / s / 'dataset.json').read_text()); saved = json.loads((a.v51_dir / s / 'proposals.json').read_text())
        replies = [r for c in sorted([c for c in fx if c['symbol'] == s], key=lambda c: c['case_index']) for r in c['responses']]
        row = {'rows': len(d['rows']), 'sessions': len(d['sessions']), 'calendar': [d['calendar_start'], d['calendar_end']]}
        with tempfile.TemporaryDirectory() as t:
            ag = Investigator(WeeklyPlatform(d, len(d['rows']) - 50), Path(t) / 'v51', (), 50, ask=Playback(replies), case_limit=2)
            while not ag.done:
                ag.step()
            verify_chain(ag.out)
            regen = json.loads(json.dumps(ag.proposals))
            row['v51_regenerated_equals_saved'] = [strip(x) == strip(y) for x, y in zip(regen, saved)]
            row['v51_status'] = [x['status'] for x in regen]
        for mode in ('v52_playback_repair', 'v52_compliant'):
            # each case gets its own recorded replies; a fresh policy object per case keeps payloads separable
            cases = sorted([c for c in fx if c['symbol'] == s], key=lambda c: c['case_index'])
            asks = [RecordingPlayback(c['responses'] if mode == 'v52_playback_repair' else [], then=compliant) for c in cases]
            it = iter(asks); by_case = {}

            def ask(payload):
                key = json.dumps(payload['case']['candidate'], sort_keys=True)
                if key not in by_case:
                    by_case[key] = next(it)
                return by_case[key](payload)
            with tempfile.TemporaryDirectory() as t:
                ag = InvestigatorV52(WeeklyPlatform(d, len(d['rows']) - 50), Path(t) / mode, (), 50, ask=ask, case_limit=2)
                while not ag.done:
                    ag.step()
                verify_chain(ag.out)
            out = []
            for res, pb in zip(ag.proposals, asks):
                ins = res['metrics']['inspected_frames']
                out.append({'status': res['status'], 'error': res.get('error'), 'diagnostics': [x['code'] for x in res['diagnostics']], 'calls': res['metrics']['calls'],
                            'repairs': res['metrics']['repairs'], 'inspected_frames': ins, 'warnings': [w['code'] for w in res.get('warnings', [])],
                            'request_bytes': res['metrics']['request_bytes'], 'est_input_tokens': est(pb.payloads), 'side': res['side'],
                            'candidate_matches_v51': res['candidate'] == fx[[i for i, c in enumerate(fx) if c['symbol'] == s][len(out)]]['candidate']})
                T = tot[mode]; T['cases'] += 1; T['valid'] += res['status'] == 'proposal'; T['calls'] += res['metrics']['calls']; T['repairs'] += res['metrics']['repairs']
                T['est_input_tokens'] += out[-1]['est_input_tokens']; T['repeated_inspections_executed'] += len(ins) - len(set(ins))
            row[mode] = out
        report['symbols'][s] = row
    report['totals'] = tot
    report['calibration'] = {'a_tokens_per_byte': round(ka, 5), 'b': round(kb, 1), 'max_abs_residual': round(resid, 1), 'v51_actual_prompt_tokens': sum(y for _, y in calib)}
    txt = json.dumps(report, ensure_ascii=False, indent=1)
    if a.out:
        a.out.write_text(txt)
    print(txt)


if __name__ == '__main__':
    main()
