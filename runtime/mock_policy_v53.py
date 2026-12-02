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


def _gate(rules, evidence, en, ar):
    return {'state': 'UNKNOWN', 'rules': rules, 'evidence': evidence, 'reason': 'MOCK: ' + en, 'reason_ar': ar}


def conclude(p):
    """Concludes UNKNOWN on every gate, written in his spoken voice from this case's own numbers (a template, not a model)."""
    ev = p['evidence']; rules = {r['id'] for r in p['rules']['items']}; ch = ev['chart']; side = p['case']['side']
    ref = p['case']['candidate']['reference']

    def pick(*ids):
        return [i for i in ids if i in rules][:2] or [p['rules']['items'][0]['id']]
    zc = ev['zone.contacts']['items']; ob = ev['obstruction.references']['items']
    zone_ids = [it['id'] for it in zc[:2]] or ['zone.contacts']
    ob_ids = [it['id'] for it in ob[:2]] or ['obstruction.references']
    insp = ch['inspections'][0] if ch['inspections'] else None
    vol = [v['id'] for v in ch['volume_profiles']][:1] or ['volume']
    sig = [insp['id']] if insp else []
    this = f'الآن هذه {insp["label_ar"]}. ' if insp else ''
    views = [ch['current']['id']]
    if side == 'sell':
        z_rules = pick('zone.seller', 'zone.prior_high'); o_rules = pick('zone.prior_low')
        z_ar = (f'{this}السعر هنا عند قمة سابقة، عندنا {ev['zone.contacts']['total_levels']} من القمم داخل مدى شمعة الإشارة، وهذه من مناطق صناع السوق لصالح البيع. '
                'لكن لاحظ، إلى الآن ما عندنا تحقق سلبية ولا انتفاء إيجابية يؤكد أن البائع موجود هنا.')
        level = 'قاع سابق'; where = 'تحت السعر'; beyond = 'أدناه'; model = 'نموذج داعم للهبوط'; act = 'قرارا'
    elif side == 'buy':
        z_rules = pick('zone.buyer', 'zone.prior_low'); o_rules = pick('zone.prior_high')
        z_ar = (f'{this}السعر هنا عند قاع سابق، عندنا {ev['zone.contacts']['total_levels']} من القيعان داخل مدى شمعة الإشارة، وهذه من مناطق صناع السوق لصالح الشراء. '
                'لكن لاحظ، إلى الآن ما عندنا تحقق إيجابية ولا انتفاء سلبية يؤكد أن المشتري دافع عن المنطقة.')
        level = 'قمة سابقة'; where = 'فوق السعر'; beyond = 'أعلاها'; model = 'نموذج داعم للصعود'; act = 'دخولا'
    else:
        z_rules = pick('zone.buyer', 'zone.seller'); o_rules = pick('zone.opposite')
        z_ar = (f'{this}هنا الاتجاه غير واضح، فما نقدر نحدد هل هذه من مناطق صناع السوق لصالح الشراء أو من مناطق صناع السوق لصالح البيع.')
        level = None; model = 'نموذج داعم للصعود'; act = 'دخولا'
    if level and ob:
        pct = abs(ob[0]['price'] - ref) / ref * 100
        o_ar = (f'{where} {level} قريب عند {ob[0]["price"]}، يبعد عن المرجع {pct:.2f}% فقط، والسعر ما أغلق {beyond} إلى الآن. '
                'هذا عائق قريب، ولازم نحسب حسابه.')
    else:
        o_ar = f'ما نقدر نحدد العائق قبل ما يتضح الاتجاه، فهذه {T.RULE_TERMS[o_rules[0]]} غير محددة إلى الآن.'
    if insp and insp['volume'].get('rank') == 1:
        v_ar = ('بار الإشارة كميته الأعلى بين آخر عشرين بار. لكن هل هو بار كميات عالية جدا؟ هذا يُحكم عليه بالعين، '
                'والكميات هنا من منصة وحدة، فما أعتمد عليه وحده.')
    elif insp and insp['volume'].get('rank'):
        v_ar = (f'لاحظ بار الإشارة، كميته ترتيبها {insp["volume"]["rank"]} من {insp["volume"]["of"]} مقارنة بآخر عشرين بار، '
                'يعني ليست عالية. فهذا ليس بار كميات، والكميات هنا من منصة وحدة.')
    else:
        v_ar = 'ما فحصنا كمية بار الإشارة، فما نقدر نقول عنها بار كميات.'
    e_ar = (f'إذن الشكل مكتمل، لكن المنطقة ما تأكدت، والعائق قريب، والكميات ما تدعم. '
            f'فهذا لا يعطينا {act} مباشرا، ولا {"دخول" if act == "دخولا" else "قرار"} إلا باكتمال {model}، وهذا ما اكتمل.')
    return {'action': 'conclude', 'gates': {
        'zone': _gate(z_rules, zone_ids + views, 'zone semantics not established.', z_ar),
        'obstruction': _gate(o_rules, ob_ids, 'clearance not established.', o_ar),
        'volume': _gate(pick('volume.definition'), vol + sig, 'no expert volume label; IEX only.', v_ar),
        'entry': _gate(pick('method.entry'), ['pattern', 'deterministic_gates'] + sig, 'prerequisites unresolved.', e_ar)}}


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
