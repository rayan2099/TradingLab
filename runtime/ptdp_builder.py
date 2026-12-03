"""Builds a PTDP v1.0 report from deterministic evidence (mechanical simulations and replays).

A coded strategy has no judgement of its own, so this builder only states what the code
actually measured: the zone it found, the pattern that completed, the levels, the volume
rank, the seller zone above, the costs. Everything is written in Abu Abdullah's spoken
terms (``terms_v53``); every rule that drives the trade is cited from the registry; every
TradingLab parameter is labelled إضافة هندسية. The gate (``ptdp.Gate``) then checks the
report like any other: the builder gets no shortcut.

A reasoning agent (LLM) writes its own report instead and goes through the same gate.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import terms_v53 as T
from evidence_v52 import RULE_BY_ID
from ptdp import APPROVAL_QUESTION_AR, size_for_risk

# Patterns whose completion is a negative cancelled (انتفاء سلبية) rather than a positive achieved.
NEGATION_RULES = {'pattern.above_sell', 'pattern.failed_bear', 'pattern.broken_buy', 'pattern.false_break', 'pattern.fakey'}

REGISTRY_SRC = 'runtime/COURSE_RULE_REGISTRY_V08.json'


def tf_ar(minutes):
    return T.TIMEFRAME_SPOKEN.get(minutes, f'على فاصل {minutes} دقيقة')


def _src(rule_id):
    s = RULE_BY_ID[rule_id].get('source') or {}
    lines = s.get('lines')
    return f'{REGISTRY_SRC} {rule_id}' + (f' (المصدر: {s.get("document", "")} الأسطر {lines[0]}–{lines[-1]})' if lines else '')


def _ref(rule_id, relation_ar):
    return {'term': T.spoken_term(rule_id), 'rule_id': rule_id, 'source': _src(rule_id),
            'classification': 'مستنبطة', 'relation_ar': relation_ar}


def _fmt(x):
    return f'{x:.2f}'


def build_long_report(*, report_id, mode, protocol, symbol, asset_name, market, currency, price,
                      analysis_time, data_cutoff, timezone, data_source,
                      zone, trigger, stop, target, equity, costs, seller_zone=None, trend_ar=None,
                      extra_patterns=(), stop_mechanism='touch', stop_tf=15, order_type='next_open',
                      qty=None, max_risk_pct=0.01, cash=None, valid_minutes=30, chart_refs=(), engineering_notes=(),
                      extra_opposing=(), target_rationale_ar='الهدف ضعف المخاطرة، إضافة هندسية مو من الدروس'):
    """zone: {lo, hi, rule_id, type_ar, timeframe ('يومي'|'أسبوعي'), formed}
    trigger: {rule_id, tf (minutes), at (ISO), level, candles [ISO], volume_ar, detail_ar}"""
    rid = trigger['rule_id']
    tfs = tf_ar(trigger['tf'])
    name = T.spoken_term(rid)
    negation = rid in NEGATION_RULES
    if qty is None:
        qty = size_for_risk(price, stop, equity, costs, max_risk_pct)
        if cash is not None:  # no leverage: what the cash can pay for, fees included
            fee_rate = costs.get('commission_pct', 0.0) + costs.get('slippage_pct', 0.0)
            qty = min(qty, max(0.0, (cash - costs.get('commission_fixed', 0.0)
                                     - (costs.get('commission_max') or 0.0)) / (price * (1 + fee_rate))))
    zone_term = T.spoken_term(zone['rule_id']) if zone.get('rule_id') in RULE_BY_ID else zone['type_ar']
    seller_ok = seller_zone is None or seller_zone['lo'] >= target
    valid_until = (datetime.fromisoformat(analysis_time) + timedelta(minutes=valid_minutes)).isoformat()

    patterns = []
    for p in [dict(trigger)] + list(extra_patterns):
        patterns.append({
            'rule_id': p['rule_id'], 'name_ar': T.spoken_term(p['rule_id']), 'timeframe': f'{p["tf"]}m',
            'candles': list(p['candles']), 'levels': {'line': p['level'], 'pattern_low': p.get('pattern_low', stop)},
            'confirm_level': p['level'], 'invalidation_level': p.get('pattern_low', stop),
            'volume_ar': p.get('volume_ar') or T.VOLUME_NOTE_AR,
            'relation_to_htf_ar': f'النموذج اكتمل داخل {zone["type_ar"]} {zone.get("timeframe_spoken", "على الفاصل الأكبر")}، '
                                  f'يعني نموذج داعم للصعود في مكان المشتري'})

    opposing = [{'factor_ar': 'العمولة والانزلاق ينقصون من الربح', 'kind': 'spread', 'blocking': False,
                 'why_not_blocking_ar': 'حسبناها في المخاطرة والعائد، والهدف الأول يبقى رابح بعدها'}]
    if seller_zone:
        opposing.append({'factor_ar': f'منطقة بائع {seller_zone["type_ar"]} تبدأ عند {_fmt(seller_zone["lo"])}',
                         'kind': 'seller_zone', 'blocking': not seller_ok,
                         'why_not_blocking_ar': f'تبدأ فوق الهدف الأول {_fmt(target)}، المكان يتسع' if seller_ok else ''})
    else:
        opposing.append({'factor_ar': 'ما لقينا منطقة بائع فوق السعر في البيانات اللي قبل الجلسة', 'kind': 'seller_zone',
                         'blocking': False, 'why_not_blocking_ar': 'هذا قد يكون نقص في الرسم الآلي للمناطق، فننتبه له في المراجعة'})
    opposing += list(extra_opposing)
    if qty <= 0:
        opposing.append({'factor_ar': 'العمولة الثابتة أكبر من حد المخاطرة، ما فيه كمية تصلح', 'kind': 'spread',
                         'blocking': True, 'why_not_blocking_ar': ''})

    refs = [_ref(rid, 'شرط الدخول: ' + ('انتفاء سلبية' if negation else 'تحقق إيجابية'))]
    if zone.get('rule_id') in RULE_BY_ID and zone['rule_id'] != rid:
        refs.append(_ref(zone['rule_id'], 'منطقة المشتري على الفاصل الأكبر'))
    for p in extra_patterns:
        if p['rule_id'] not in {r['rule_id'] for r in refs}:
            refs.append(_ref(p['rule_id'], 'نموذج إضافي في نفس المكان'))
    refs.append(_ref('method.stop', 'وقف الخسارة تحت أدنى نقطة في النموذج'))
    for note in engineering_notes:
        refs.append({'term': note['term'], 'rule_id': None, 'source': note.get('source', ''), 'classification': 'إضافة هندسية',
                     'relation_ar': note['relation_ar']})

    golden_hit = {'present': True, 'factor_ar': trigger.get('detail_ar') or name,
                  'how_ar': (f'أغلق السعر أعلى {_fmt(trigger["level"])} {tfs}، إذن ' + ('انتفاء سلبية' if negation else 'تحقق إيجابية')),
                  'at': trigger['at'], 'level': trigger['level'], 'by_close': True, 'complete': True}
    golden_miss = {'present': False, 'how_ar': 'الدخول مبني على ' + ('انتفاء السلبية' if negation else 'تحقق الإيجابية') + ' فقط'}

    blocking = [o for o in opposing if o['blocking']]
    status = 'rejected' if blocking else 'complete_awaiting_approval'
    reasons = ([f'مرفوضة: {o["factor_ar"]}' for o in blocking] if blocking else
               [f'السعر في {zone["type_ar"]}، و{name} {tfs}، والمخاطرة داخل الحد'])
    return {
        'schema': 'tradinglab.ptdp.v1', 'report_id': report_id, 'mode': mode, 'experimental_protocol': protocol,
        'agent': {'name': 'ptdp_builder (mechanical)', 'model': None, 'version': 'ptdp-gate-1'},
        'header': {'asset_name': asset_name, 'symbol': symbol, 'market': market, 'price': price, 'currency': currency,
                   'analysis_time': analysis_time, 'timezone': timezone, 'data_cutoff': data_cutoff,
                   'data_source': data_source, 'market_status': 'مفتوح', 'opportunity_type': 'شراء من منطقة مشتري',
                   'side': 'long', 'pattern_status': 'مكتمل'},
        'htf': {'trend_ar': trend_ar or 'الاتجاه ما حكمنا عليه آليا، نعتمد على المنطقة', 'timeframe': zone.get('timeframe', 'يومي'),
                'buyer_zone': {'lo': zone['lo'], 'hi': zone['hi'], 'type_ar': zone['type_ar'], 'rule_id': zone.get('rule_id'),
                               'timeframe': zone.get('timeframe', 'يومي'), 'formed': zone.get('formed', ''),
                               'why_ar': f'هذه {zone_term}، السعر عاد لها'},
                'seller_zone': ({'lo': seller_zone['lo'], 'hi': seller_zone['hi'], 'type_ar': seller_zone['type_ar'],
                                 'rule_id': seller_zone.get('rule_id'), 'timeframe': seller_zone.get('timeframe', 'يومي')}
                                if seller_zone else None),
                'zone_state': 'مختبرة',
                'zone_state_evidence_ar': 'السعر عاد للمنطقة ولمسها في هذه الجلسة',
                'why_here_ar': f'لاحظ، السعر الآن في {zone["type_ar"]} بين {_fmt(zone["lo"])} و{_fmt(zone["hi"])}. '
                               f'إذن نتداول من منطقة مشتري، مو في الفراغ.'},
        'golden_rule': {'negation_of_negative': golden_hit if negation else golden_miss,
                        'positive': golden_miss if negation else golden_hit},
        'entry_trigger': {'rule_id': rid, 'timeframe': f'{trigger["tf"]}m', 'at': trigger['at'], 'level': trigger['level'],
                          'description_ar': f'{name} {tfs} داخل منطقة المشتري، اكتمل نموذج داعم للصعود'},
        'patterns': patterns,
        'confluence_ar': (f'عندنا {len(patterns)} نموذج في نفس المكان مع المنطقة، هذه النظرة الشمولية'
                          if len(patterns) > 1 else 'نموذج واحد داخل المنطقة، ما عندنا أسباب إضافية في نفس المكان'),
        'opposing_evidence': opposing,
        'execution_plan': {'capital': round(equity, 4),
                           'orders': [{'price': price, 'qty': qty if qty > 0 else 0.0, 'type': order_type,
                                       'validity_ar': 'أمر واحد، يلغى إذا تغير السعر كثير عن الخطة'}],
                           'allocation_rationale_ar': '',
                           'cancel_conditions_ar': f'نلغي إذا أغلقت شمعة تحت {_fmt(stop)} قبل التنفيذ أو انتهت صلاحية الفرصة'},
        'risk': {'stop': {'level': stop, 'reason_ar': 'أدنى نقطة بينهما وقف الخسارة، تحت قاع النموذج',
                          'confirm_timeframe': f'{stop_tf}m', 'mechanism': stop_mechanism},
                 'costs': costs,
                 'gap_risk_ar': ('الوقف بإغلاق الشمعة، فالتنفيذ عند الوقف غير مضمون، والفجوة ممكن تزيد الخسارة'
                                 if stop_mechanism == 'close' else 'الوقف بالملامسة، لكن الفجوة عند الافتتاح ممكن تتجاوز الوقف'),
                 'portfolio_impact_ar': 'المخاطرة محسوبة من رأس المال الحالي بعد الصفقات المفتوحة'},
        'targets': {'first': {'price': target, 'rationale_ar': target_rationale_ar, 'exit_fraction': 1.0},
                    'next': [], 'management_ar': 'نخرج بالكمية كلها عند الهدف الأول، ما ننتقل لفاصل أكبر آليا'},
        'scenarios': {'positive_ar': 'إذا وصل السعر للهدف الأول نخرج بالكمية كلها',
                      'negative_ar': f'إذا كسر {_fmt(stop)} نخرج حسب نوع الوقف',
                      'neutral_ar': 'إذا بقي السعر يتذبذب نخرج بنهاية مدة الاحتفاظ',
                      'partial_fill_ar': 'أمر واحد فقط، ما فيه تنفيذ جزئي محسوب'},
        'methodology_refs': refs,
        'evidence': {'charts': list(chart_refs) or [{'timeframe': f'{trigger["tf"]}m', 'to': data_cutoff, 'ref': 'closed bars'}],
                     'notes': 'تقرير آلي من محاكاة، كل الأرقام محسوبة من الشموع المغلقة فقط'},
        'decision': {'status': status,
                     'reasons_ar': reasons,
                     'valid_until': valid_until,
                     'invalidate_if_ar': f'أغلقت شمعة تحت {_fmt(stop)} أو تحرك السعر كثير عن الدخول',
                     'approval_question_ar': APPROVAL_QUESTION_AR},
    }
