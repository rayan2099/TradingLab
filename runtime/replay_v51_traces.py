"""Offline replay of the six saved V5.1 cases through V5.1 and V5.2 controllers.

No network, no model, no orders. Everything here is MOCKED: replies either
play back the model's recorded V5.1 replies or come from a scripted
contract-following policy. A mocked pass shows the controller can reach a valid
conclusion when the model obeys the contract; it is not evidence that any real
model will, and not evidence of semantic correctness.

Modes (reported separately):
  v51_playback        original semantic_v51.investigate + recorded replies
  v52_playback        V5.2 controller + recorded replies only; when the
                      recording runs out the mock stops (TRACE_EXHAUSTED)
  v52_playback_repair recorded replies, then the scripted policy answers any
                      repair / further rounds (does the bounded repair rescue it?)
  v52_compliant       scripted policy for every reply

Requires the original proposals*.json (bars needed to rebuild evidence) via
--evidence-dir or TRADINGLAB_V51_EVIDENCE. Token figures for V5.2 are
ESTIMATES from byte sizes calibrated on the 11 real V5.1 usage records.

Usage: python3 replay_v51_traces.py --evidence-dir DIR [--out report.json]
"""
import argparse, copy, json, os
from pathlib import Path
import semantic_v51 as v51
import semantic_v52 as v52
from qualification_v52 import derive_side

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / 'fixtures' / 'v51_traces.json'
V51_SOURCE = 'Alpaca IEX raw 5Min:single_base_feed; completeness limited to declared sessions'


class TraceExhausted(RuntimeError):
    code = 'TRACE_EXHAUSTED'


class SavedCase:
    """Read-only platform reconstructed from one saved V5.1 proposal record."""

    def __init__(self, symbol, record):
        self.symbol = symbol; self.cutoff = record['cutoff']; self.record = record
        self.frames = {int(k.split('_')[1]): v['bars'] for k, v in record['evidence'].items() if k.startswith('frame_')}

    def source(self, f):
        return V51_SOURCE

    def available_frames(self):
        return sorted(self.frames)

    def read_frame(self, f):
        if f not in self.frames:
            raise KeyError(f'frame {f} not saved in V5.1 evidence')
        return copy.deepcopy(self.frames[f])

    def initial_v51(self, p, c):
        return copy.deepcopy(self.record['evidence']['initial'])

    def initial_v52(self, p, c):
        init = copy.deepcopy(self.record['evidence']['initial'])
        side, basis = derive_side(c, init['gates']['pattern_geometry']['candles'])
        if side != init['side']:
            raise ValueError('V5.2 side differs from saved V5 side; saved directional evidence would be invalid')
        init['side'] = side; init['side_basis'] = basis
        return init


def compliant(payload):
    """Scripted contract-following policy (a mock, not a model)."""
    st = payload['state']; rep = st.get('repair')
    if 'inspect' in st['allowed_actions'] and not st['inspected_frames'] and not rep:
        pref = [f for f in (15, 60, 1440, 5, 10080) if f in st['allowed_frames']]
        return {'action': 'inspect', 'frame': pref[0]}
    if 'inspect' in st['allowed_actions'] and rep and rep['error_code'] == 'REPEATED_INSPECTION' and st['allowed_frames']:  # obey: pick an unseen frame
        return {'action': 'inspect', 'frame': st['allowed_frames'][0]}
    ev = payload['evidence']; rules = {r['id'] for r in payload['rules']['items']}

    def pick(*ids):
        return [i for i in ids if i in rules] or [payload['rules']['items'][0]['id']]
    zone = [it['id'] for it in ev['zone.contacts']['items'][:2]] or ['zone.contacts']
    obs = [it['id'] for it in ev['obstruction.references']['items'][:2]] or ['obstruction.references']
    frames = [k for k in ev if k.startswith('frame_')]
    gate = lambda r, e, why: {'state': 'UNKNOWN', 'rules': r, 'evidence': e, 'reason': why}
    return {'action': 'conclude', 'gates': {
        'zone': gate(pick('zone.buyer', 'zone.seller', 'zone.prior_low', 'zone.prior_high'), zone, 'MOCK: zone semantics not established.'),
        'obstruction': gate(pick('zone.prior_high', 'zone.prior_low', 'zone.opposite'), obs + frames[:1], 'MOCK: clearance not established.'),
        'volume': gate(pick('volume.definition'), ['volume'], 'MOCK: no expert volume label; IEX only.'),
        'entry': gate(pick('method.entry'), ['pattern', 'deterministic_gates'], 'MOCK: prerequisites unresolved.')}}


class Playback:
    def __init__(self, responses, then=None, strip_on_repair=True):
        self.responses = list(responses); self.then = then; self.strip = strip_on_repair; self.payloads = []; self._last = None

    def __call__(self, payload):
        self.payloads.append(payload)
        if self.responses:
            return copy.deepcopy(self.responses.pop(0))
        if self.then is None:
            raise TraceExhausted('recorded V5.1 replies exhausted')
        rep = payload.get('state', {}).get('repair')
        if rep and rep['error_code'] == 'INVALID_TOP_LEVEL_KEYS' and self.strip:
            # the scripted policy obeys the diagnostic: resend the previous conclusion without the extra keys
            prev = self.last
            return {'action': prev['action'], 'gates': prev['gates']}
        return self.then(payload)

    @property
    def last(self):
        return self._last

    def remember(self, ans):
        self._last = ans


class RecordingPlayback(Playback):
    def __call__(self, payload):
        out = super().__call__(payload); self.remember(out); return out


def v51_payload_bytes(symbol, c, record, n_calls):
    """Exact V5.1 system+user content bytes for each original call (rebuilt from code)."""
    out = []; evidence = {'initial': record['evidence']['initial']}
    for i in range(n_calls):
        payload = {'symbol': symbol, 'rules': v51.RULES, 'candidate': c, 'cutoff': record['cutoff'], 'source': V51_SOURCE, 'evidence': evidence, 'final_round': i == 2}
        user = json.dumps(payload, ensure_ascii=False)
        rules_b = len(json.dumps(v51.RULES, ensure_ascii=False).encode())
        out.append({'system': len(v51.SYSTEM.encode()), 'rules': rules_b, 'other': len(user.encode()) - rules_b})
        if 'frame_15' in record['evidence']:
            evidence = dict(evidence, frame_15=record['evidence']['frame_15'])
    return out


def fit(points):
    """Least squares tokens = a*other_bytes + b over the real V5.1 calls."""
    n = len(points); sx = sum(x for x, _ in points); sy = sum(y for _, y in points)
    sxx = sum(x * x for x, _ in points); sxy = sum(x * y for x, y in points)
    a = (n * sxy - sx * sy) / (n * sxx - sx * sx); b = (sy - a * sx) / n
    resid = max(abs(y - (a * x + b)) for x, y in points)
    return a, b, resid


def run(evidence_dir):
    fx = json.loads(FIXTURE.read_text()); files = {}; cases = []; calib = []
    for fc in fx['cases']:
        if fc['source_file'] not in files:
            files[fc['source_file']] = json.loads((evidence_dir / fc['source_file']).read_text())
        rec = files[fc['source_file']][fc['case_index']]; cases.append((fc, rec))
        for b, u in zip(v51_payload_bytes(fc['symbol'], fc['candidate'], rec, len(fc['responses'])), fc['usage']):
            calib.append((b, u['prompt_tokens']))
    a, b, resid = fit([(x['other'], y) for x, y in calib])
    const_v51 = calib[0][0]['system'] + calib[0][0]['rules']

    def est_tokens(trace_payload_bytes_split):
        # V5.1 constant part (system+rules) scaled by byte ratio; variable part via fitted slope
        s, r, o = trace_payload_bytes_split
        return round(b * (s + r) / const_v51 + a * o)

    report = {'mocked': True, 'network_calls': 0, 'calibration': {'model': 'prompt_tokens = a*non_rule_bytes + b', 'a_tokens_per_byte': round(a, 5),
              'b_tokens_system_plus_rules': round(b, 1), 'max_abs_residual_tokens': round(resid, 1), 'points': len(calib),
              'v51_actual_prompt_tokens': sum(y for _, y in calib)}, 'cases': []}
    totals = {m: {'cases': 0, 'valid': 0, 'calls': 0, 'est_input_tokens': 0, 'repeated_inspections_executed': 0, 'diagnosed_failures': 0, 'failures': 0} for m in ('v51_playback', 'v52_playback', 'v52_playback_repair', 'v52_compliant')}
    for fc, rec in cases:
        p = SavedCase(fc['symbol'], rec); c = fc['candidate']; row = {'symbol': fc['symbol'], 'case_index': fc['case_index'], 'recorded_status': fc['recorded_status']}
        # V5.1 original controller, recorded replies
        orig_init = v51.evaluate
        try:
            v51.evaluate = p.initial_v51
            pb = Playback(fc['responses']); r51 = v51.investigate(p, c, pb)
        finally:
            v51.evaluate = orig_init
        r51_calls = len(pb.payloads)
        row['v51_playback'] = {'status': r51['status'], 'error': r51.get('error'), 'calls': r51_calls,
                               'matches_recording': r51['status'] == fc['recorded_status'] and r51.get('error') == fc['recorded_error']}
        t = totals['v51_playback']; t['cases'] += 1; t['valid'] += r51['status'] == 'proposal'; t['calls'] += r51_calls
        t['est_input_tokens'] += sum(u['prompt_tokens'] for u in fc['usage'][:r51_calls]); t['failures'] += r51['status'] != 'proposal'
        t['repeated_inspections_executed'] += 0  # V5.1 rejects by crashing; counted as failure
        for mode, ask in (('v52_playback', Playback(fc['responses'])), ('v52_playback_repair', RecordingPlayback(fc['responses'], then=compliant)), ('v52_compliant', RecordingPlayback([], then=compliant))):
            r = v52.investigate(p, c, ask, initial_fn=p.initial_v52)
            split = []
            for pl in ask.payloads:
                s = len(v52.SYSTEM.encode()); rb = len(json.dumps(pl['rules'], ensure_ascii=False).encode())
                split.append((s, rb, len(json.dumps(pl, ensure_ascii=False).encode()) - rb))
            est = sum(est_tokens(x) for x in split)
            inspected = r['metrics']['inspected_frames']
            row[mode] = {'status': r['status'], 'error': r.get('error'), 'diagnostic_codes': [d['code'] for d in r['diagnostics']],
                         'calls': r['metrics']['calls'], 'repairs': r['metrics']['repairs'], 'inspected_frames': inspected,
                         'repeated_inspections_blocked': r['metrics']['repeated_inspections_blocked'], 'warnings': [w['code'] for w in r.get('warnings', [])],
                         'request_bytes': r['metrics']['request_bytes'], 'est_input_tokens': est, 'rules_supplied': r['metrics']['rules_supplied']}
            t = totals[mode]; t['cases'] += 1; t['valid'] += r['status'] == 'proposal'; t['calls'] += r['metrics']['calls']; t['est_input_tokens'] += est
            t['repeated_inspections_executed'] += len(inspected) - len(set(inspected))
            t['failures'] += r['status'] != 'proposal'; t['diagnosed_failures'] += r['status'] != 'proposal' and bool(r['diagnostics'])
        report['cases'].append(row)
    totals['v51_playback']['note'] = 'actual recorded prompt tokens of the calls the V5.1 controller made'
    report['totals'] = totals
    report['token_target'] = {'v51_actual': report['calibration']['v51_actual_prompt_tokens'], 'target_max': 85331}
    return report


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--evidence-dir', type=Path, default=os.environ.get('TRADINGLAB_V51_EVIDENCE')); ap.add_argument('--out', type=Path)
    a = ap.parse_args()
    if not a.evidence_dir:
        ap.error('--evidence-dir or TRADINGLAB_V51_EVIDENCE required (original proposals*.json are not in the repository)')
    r = run(Path(a.evidence_dir)); s = json.dumps(r, ensure_ascii=False, indent=1)
    if a.out:
        a.out.write_text(s)
    print(json.dumps({'calibration': r['calibration'], 'totals': r['totals']}, indent=1))


if __name__ == '__main__':
    main()
