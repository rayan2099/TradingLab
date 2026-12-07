"""PTDP v1.0 for the practice simulator: turn an engine signal into a pre-trade report.

The report is built and frozen on the CLOSE of the signal bar, before the simulator reads
the next bar (PTDP §3: "record and freeze the complete report before revealing the next
candle"). The fill on the next bar's open must then redeem the permit, which revalidates
price, expiry and risk; nothing in the simulator opens a position any other way.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'runtime'))

from ptdp import AccountState, Gate, PTDPError, ReportStore  # noqa: E402
from ptdp_builder import build_long_report  # noqa: E402

PROTOCOL = 'practice-round3'

# engine zone kind -> registry rule whose term describes it
ZONE_RULE = {'prior_low': 'zone.prior_low', 'volume_candle': 'volume.definition', 'buying_candle': 'candle.prominent_buy',
             'broken_high': 'zone.broken_high', 'broken_selling': 'pattern.above_sell',
             'close_above_volume': 'volume.above', 'fib': 'zone.fib',
             'prior_high': 'zone.prior_high', 'selling_candle': 'candle.sell', 'broken_low': 'zone.broken_low'}
# engine pattern -> registry rule
PAT_RULE = {'engulf': 'pattern.engulf_bull', 'false_break': 'pattern.false_break', 'above_selling': 'pattern.above_sell',
            'above_volume': 'volume.above', 'inside': 'pattern.inside', 'fakey': 'pattern.fakey',
            'failed_bear_engulf': 'pattern.failed_bear', 'pin': 'pattern.pin', 'broken_buying': 'pattern.broken_buy'}
TF_AR = {'60m': 'ساعة', 'daily': 'يومي', 'weekly': 'أسبوعي'}
V1_PROTOCOL = 'runtime-walkforward-hypothesis'

# simulate.COSTS in the report's terms (same numbers)
COSTS = {
    'zero_commission': {'commission_pct': 0.0, 'slippage_pct': 0.0002},
    'pct_0.5_min0.5_max3': {'commission_pct': 0.005, 'commission_min': 0.5, 'commission_max': 3.0, 'slippage_pct': 0.0002},
    'min_1.99': {'commission_fixed': 1.99, 'slippage_pct': 0.0002},
}


def new_gate(out_dir=None):
    return Gate(ReportStore(out_dir))


def volume_ar(bars, n, lookback=20):
    prior = bars[max(0, n - lookback):n]
    if not prior:
        return 'ما عندنا بارات قبلها نقارن الكمية فيها'
    below = sum(1 for x in prior if x['v'] < bars[n]['v'])
    return (f'كمية شمعة الدخول أعلى من {below} من آخر {len(prior)} بار على فاصل ربع ساعة. '
            'هذا ترتيب للكمية فقط، هل هو بار كميات عالية جدا أو لا يُحكم عليه بالعين، وما عايرناه هنا')


def _pattern(mkt, n, pt, view_lo):
    j = view_lo + pt['start']
    return {'rule_id': PAT_RULE[pt['pattern']], 'tf': 15, 'at': mkt.m15[n]['end'].isoformat(),
            'level': pt['line'], 'pattern_low': pt['stop_ref'],
            'candles': [mkt.m15[k]['end'].isoformat() for k in range(j, n + 1)][-6:],
            'detail_ar': None, 'volume_ar': volume_ar(mkt.m15, n)}


def report_for_signal(mkt, ctx, ev, p, version, cost_name, equity, risk_pct=0.01, cash=None):
    n = ev['n']
    b = mkt.m15[n]
    view_lo = max(0, n - 300)
    entry, stop, target = ev['entry_ref'], ev['stop'], ev['target']
    z = sorted(ev['zones'], key=lambda z: z['hi'])[-1]
    zone = {'lo': z['lo'], 'hi': z['hi'], 'rule_id': ZONE_RULE.get(z['kind']), 'type_ar': z['ar'],
            'timeframe': TF_AR.get(z['tf'], z['tf']), 'formed': z.get('formed', '')}
    zone['timeframe_spoken'] = 'على الأسبوعي' if z['tf'] == 'weekly' else 'على اليومي'
    above = sorted((s for s in ctx['sell'] if s['lo'] > entry), key=lambda s: s['lo'])
    seller = ({'lo': above[0]['lo'], 'hi': above[0]['hi'], 'type_ar': above[0]['ar'],
               'rule_id': ZONE_RULE.get(above[0]['kind']), 'timeframe': TF_AR.get(above[0]['tf'], above[0]['tf'])}
              if above else None)
    trig = _pattern(mkt, n, ev['pattern'], view_lo)
    extra = [_pattern(mkt, n, q, view_lo) for q in ev['patterns']
             if q is not ev['pattern'] and q['pattern'] in PAT_RULE and PAT_RULE[q['pattern']] != trig['rule_id']]
    t = b['end'].isoformat()
    trend = {'up': 'مسار صاعد على اليومي', 'down': 'مسار هابط على اليومي'}.get(ctx.get('trend'), 'ما فيه مسار واضح على اليومي')
    opposing = []
    if ctx.get('trend') == 'down':
        opposing.append({'factor_ar': 'اليومي مسار هابط', 'kind': 'timeframe_conflict', 'blocking': False,
                         'why_not_blocking_ar': 'النموذج داخل منطقة مشتري، والمحرك ما يمنع هذا في نسخة ' + version})
    return build_long_report(
        report_id=f'practice-{version}-{mkt.symbol}-{t}', mode='historical_experiment', protocol=PROTOCOL,
        symbol=mkt.symbol, asset_name=mkt.symbol, market='US', currency='USD', price=entry,
        analysis_time=t, data_cutoff=t, timezone='America/New_York', data_source='Alpaca SIP historical bars (private, not committed)',
        zone=zone, seller_zone=seller, trend_ar=trend, trigger=trig, extra_patterns=extra,
        stop=stop, target=target, equity=equity, costs=COSTS[cost_name], max_risk_pct=risk_pct, cash=cash,
        stop_mechanism='close' if p.get('stop_on_close') else 'touch', order_type='next_open',
        valid_minutes=30, extra_opposing=opposing,
        target_rationale_ar=f'الهدف {p["target_r"]:g} ضعف المخاطرة من مجموعة الممارسة',
        chart_refs=[{'timeframe': '1d', 'to': t, 'ref': 'daily bars before the session'},
                    {'timeframe': '15m', 'to': t, 'ref': 'closed 15m bars'}],
        engineering_notes=[{'term': 'معاملات المحرك ' + version, 'source': 'practice/engine.py PARAMS, practice/simulate.py VERSIONS',
                            'relation_ar': 'أرقام النظام لرسم المناطق والنماذج، مو كلها من الدروس'}])


def account_state(equity, peak, cash, halted=False):
    return AccountState(equity=equity, peak_equity=peak, cash=cash, halted=bool(halted))


def report_for_v1_observation(obs, decision, ltf_bars, equity, cash, costs, *,
                              protocol=V1_PROTOCOL, risk_pct=0.01,
                              data_source='Alpaca SIP historical bars (offline)'):
    """Build a PTDP v1.0 report from a canonical V1Observation and DecisionResult."""
    seq = obs.pattern['sequence_bars']
    cutoff_iso = seq[-1]['end_iso']
    bz = obs.buyer_zone
    zone = {
        'lo': bz['lo'],
        'hi': bz['hi'],
        'rule_id': bz.get('rule_id', 'zone.broken_high'),
        'type_ar': bz['type_ar'],
        'timeframe': TF_AR.get(bz['timeframe'], bz['timeframe']),
        'timeframe_spoken': bz.get('timeframe_spoken', 'على الفاصل الأكبر'),
        'formed': bz.get('formed', ''),
    }
    sz = obs.seller_zone
    seller = ({
        'lo': sz['lo'],
        'hi': sz['hi'],
        'type_ar': sz['type_ar'],
        'rule_id': sz.get('rule_id', 'zone.prior_high'),
        'timeframe': TF_AR.get(sz['timeframe'], sz['timeframe']),
    } if sz else None)
    trig = {
        'rule_id': 'pattern.fakey',
        'tf': obs.ltf_frame,
        'at': cutoff_iso,
        'level': obs.pattern['mother_high'],
        'pattern_low': obs.pattern['observed_low'],
        'candles': [b['end_iso'] for b in seq[-6:]],
        'detail_ar': None,
        'volume_ar': volume_ar(ltf_bars, len(ltf_bars) - 1),
    }
    d_trend = obs.htf_trends.get('daily')
    h1_trend = obs.htf_trends.get('60m')
    if d_trend == 'up' or h1_trend == 'up':
        trend_ar = 'مسار صاعد على الفاصل الأكبر'
    else:
        trend_ar = 'اتجاه متذبذب بدون سلبية على الفاصل الأكبر'
    return build_long_report(
        report_id=f'v1-fakey-{obs.symbol}-{cutoff_iso}',
        mode='historical_experiment',
        protocol=protocol,
        symbol=obs.symbol,
        asset_name=obs.symbol,
        market='US',
        currency='USD',
        price=decision.entry,
        analysis_time=cutoff_iso,
        data_cutoff=cutoff_iso,
        timezone='America/New_York',
        data_source=data_source,
        zone=zone,
        seller_zone=seller,
        trend_ar=trend_ar,
        trigger=trig,
        stop=decision.stop,
        target=decision.target,
        equity=equity,
        costs=costs,
        max_risk_pct=risk_pct,
        cash=cash,
        stop_mechanism='touch',
        stop_tf=obs.ltf_frame,
        order_type='next_open',
        valid_minutes=30,
        extra_opposing=list(obs.opposing_evidence),
        target_rationale_ar='الهدف ضعف المخاطرة، إضافة هندسية للنظام الأولي',
        chart_refs=[
            {'timeframe': '1d', 'to': cutoff_iso, 'ref': 'closed daily bars'},
            {'timeframe': '60m', 'to': cutoff_iso, 'ref': 'closed 60m bars'},
            {'timeframe': f'{obs.ltf_frame}m', 'to': cutoff_iso, 'ref': f'closed {obs.ltf_frame}m RTH bars'},
        ],
        engineering_notes=[
            {'term': f'مزود القرار: {decision.decision_source}',
             'source': 'core/deterministic_engine.py',
             'relation_ar': 'تحكم حتمي للاختبار دون ذكاء اصطناعي مدفوع'},
            {'term': 'هدف ضعف المخاطرة وحد وقف ثلاثة بالمئة',
             'source': 'core/deterministic_engine.py',
             'relation_ar': 'سياسة هندسية لنطاق المرحلة الأولى'},
        ],
    )
