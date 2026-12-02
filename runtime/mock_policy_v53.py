"""Scripted V5.3 policies (MOCKS, not models) used by tests and the offline replay.

``compliant`` works the chart the way the owner asked (inspect the signal
candle, read volume, change timeframe, zoom out, look at the daily, render)
and then concludes UNKNOWN on every gate, writing reason_ar with the teacher's
term for each cited rule. It proves the controller and the contract, not
trading skill.
"""
import terms_v53 as T


def _ops_round1(p):
    c = p['case']['candidate']; st = p['state']
    ops = [{'op': 'inspect_candle', 'frame': c['frame'], 't': c['t']}, {'op': 'volume_profile'}]
    higher = [f for f in (60, 15, 1440) if f in st['available_frames'] and f != p['evidence']['chart']['current']['frame']]
    if higher:
        ops.append({'op': 'set_timeframe', 'frame': higher[0]})
    ops.append({'op': 'zoom', 'to': 'out'})
    return ops[:st['max_ops_this_call']]


def _ops_round2(p):
    st = p['state']; cur = p['evidence']['chart']['current']['frame']
    f = 1440 if cur != 1440 and 1440 in st['available_frames'] else next(x for x in st['available_frames'] if x != cur)
    return [{'op': 'set_timeframe', 'frame': f}, {'op': 'render'}][:st['max_ops_this_call']]


def _gate(rules, evidence, en, ar_lead):
    terms = '، '.join(f'«{T.RULE_TERMS[r]}»' for r in rules)
    return {'state': 'UNKNOWN', 'rules': rules, 'evidence': evidence, 'reason': 'MOCK: ' + en,
            'reason_ar': f'محاكاة: {ar_lead} القواعد المستخدمة: {terms}. الأدلة المتاحة لا تحسم الحالة.'}


def conclude(p):
    ev = p['evidence']; rules = {r['id'] for r in p['rules']['items']}; ch = ev['chart']

    def pick(*ids):
        return [i for i in ids if i in rules][:2] or [p['rules']['items'][0]['id']]
    zone = [it['id'] for it in ev['zone.contacts']['items'][:2]] or ['zone.contacts']
    obs = [it['id'] for it in ev['obstruction.references']['items'][:2]] or ['obstruction.references']
    insp = ch['inspections'][0] if ch['inspections'] else None
    vol = [v['id'] for v in ch['volume_profiles']][:1] or ['volume']
    sig = [insp['id']] if insp else []
    lead = f'شمعة الإشارة: {insp["label_ar"]}.' if insp else ''
    views = [ch['current']['id']]
    return {'action': 'conclude', 'gates': {
        'zone': _gate(pick('zone.buyer', 'zone.seller', 'zone.prior_low', 'zone.prior_high'), zone + views, 'zone semantics not established.',
                      'لم يثبت تحقق الإيجابية أو انتفاء السلبية في المنطقة.'),
        'obstruction': _gate(pick('zone.prior_high', 'zone.prior_low', 'zone.opposite'), obs, 'clearance not established.',
                             'لم يُغلق السعر بعد أعلى المعيق الأقرب.'),
        'volume': _gate(pick('volume.definition'), vol + sig, 'no expert volume label; IEX only.',
                        lead + ' ترتيب الكمية وصف فقط، وكميات IEX من منصة واحدة.'),
        'entry': _gate(pick('method.entry'), ['pattern', 'deterministic_gates'] + sig, 'prerequisites unresolved.',
                       lead + ' الشروط السابقة غير محسومة.')}}


def compliant(p):
    st = p['state']; rep = st.get('repair')
    if rep and rep['error_code'] == 'REPEATED_VIEW' and 'chart' in st['allowed_actions']:
        return {'action': 'chart', 'ops': [{'op': 'pan', 'direction': 'left', 'bars': 10}]}
    done = sum(1 for h in st['history'] if isinstance(h.get('action'), dict) and h['action'].get('action') == 'chart')
    if 'chart' in st['allowed_actions'] and not st['must_conclude']:
        if done == 0:
            return {'action': 'chart', 'ops': _ops_round1(p)}
        if done == 1:
            return {'action': 'chart', 'ops': _ops_round2(p)}
    return conclude(p)


class Scripted:
    """Return the given replies in order, then fall back to ``then`` (default: compliant). Records payloads."""

    def __init__(self, replies=(), then=compliant):
        self.replies = list(replies); self.then = then; self.payloads = []

    def __call__(self, payload):
        self.payloads.append(payload)
        if self.replies:
            r = self.replies.pop(0)
            return r(payload) if callable(r) else r
        return self.then(payload)
