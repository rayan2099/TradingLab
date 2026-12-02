"""V5.2 deterministic evidence with explicit trade-direction derivation.

Fixes the V5 default ``side = 'sell' if engulf_bear else 'buy'``: a pattern
whose direction is not established by its own completed candles now yields
``side=None`` (UNKNOWN) and no directional zone/obstruction evidence is
collected for it. Gate states stay fail-closed (pattern geometry only;
zone/obstruction/volume/entry UNKNOWN) exactly as in V5.
"""
from agent import pivots, digest
from adaptive import candle, same_session
from methodology_v12 import engulf, mother_sequence, close_above_sell, close_below_buy, broken_buy
from qualification_v3 import investigate
from terms_v53 import THRESHOLD

FRAMES = (5, 15, 60, 1440, 10080)

# Candle-class-derived patterns whose direction is fixed by definition (CVR L166/L112/L173).
_CANDLE_PATTERN_SIDE = {
    'above_sell': ('buy', 'above_sell: a later close above the selling candle cancels its negativity'),
    'below_buy': ('sell', 'below_buy: a later close below the buying candle cancels its positivity'),
    'broken_buy': ('buy', 'broken_buy: a buying candle broken below its low then closed back above its high'),
    'false_break': ('buy', 'false_break: a prior low broken then recovered above the breakout candle'),
    'false_breakout': ('sell', 'false_breakout: a prior top broken then closed below the breakout candle'),
}


def derive_side(c, seq):
    """Return (side, basis). side is 'buy', 'sell' or None (UNKNOWN).

    Only the candidate's own completed candles are used; no default direction.
    """
    pattern = c.get('pattern') if isinstance(c, dict) else None
    if pattern == 'engulf_bull':
        return 'buy', 'engulf_bull: bullish engulfing completed'
    if pattern == 'engulf_bear':
        return 'sell', 'engulf_bear: bearish engulfing completed'
    if pattern in ('inside', 'fakey'):
        if not seq or len(seq) < 2:
            return None, f'{pattern}: mother/confirmation candles unavailable'
        mother, confirm = seq[0], seq[-1]
        if confirm['c'] > mother['h']:
            return 'buy', f'{pattern}: confirmation close {confirm["c"]} above mother high {mother["h"]}'
        if confirm['c'] < mother['l']:
            return 'sell', f'{pattern}: confirmation close {confirm["c"]} below mother low {mother["l"]}'
        return None, f'{pattern}: confirmation close inside mother range; direction not established'
    if pattern in _CANDLE_PATTERN_SIDE:
        return _CANDLE_PATTERN_SIDE[pattern]
    return None, f'{pattern!r}: no direction rule implemented; UNKNOWN'


def evaluate(p, c):
    if not c:
        return {'status': 'no_candidate', 'gates': {}, 'decision': 'ABSTAIN'}
    if c['known_at'] > p.cutoff:
        raise ValueError('future candidate')
    bars = p.read_frame(c['frame']); seq = [b for b in bars if c['previous_t'] <= b['t'] <= c['t']]
    if not seq or seq[0]['t'] != c['previous_t'] or seq[-1]['t'] != c['t'] or seq[-1]['end'] != c['known_at']:
        raise ValueError('missing candidate evidence')
    contiguous = all(a['end'] == b['t'] and same_session(a, b) for a, b in zip(seq, seq[1:])) and not any(b['short_session_bar'] for b in seq)
    match = False
    if contiguous:
        if c['pattern'] in ('engulf_bull', 'engulf_bear') and len(seq) == 2:
            x = engulf(*map(candle, seq)); match = bool(x and x['pattern'] == c['pattern'] and x['reference'] == c['reference'])
        elif c['pattern'] in ('inside', 'fakey'):
            x = mother_sequence(list(map(candle, seq))); match = x.get('state') == 'complete' and x.get('pattern') == c['pattern'] and x.get('index') == len(seq) - 1 and x.get('reference') == c['reference']
        elif c['pattern'] in ('above_sell', 'below_buy', 'broken_buy'):
            thr = THRESHOLD.get(c['frame'])
            if thr is not None:
                prior = [b for b in bars if b['t'] < c['previous_t']]
                prev = prior[-1] if prior else None
                seq2 = ([prev] if prev is not None else []) + seq
                prim = {'above_sell': close_above_sell, 'below_buy': close_below_buy, 'broken_buy': broken_buy}[c['pattern']]
                r = prim(seq2, thr)
                match = r.get('state') == 'complete' and r.get('reference') == c['reference'] and r.get('index') == len(seq2) - 1
        elif c['pattern'] in ('false_break', 'false_breakout') and 'prior_level' in c and len(seq) >= 2:
            breakout = seq[0]; pl = c['prior_level']
            if c['pattern'] == 'false_break':
                match = breakout['l'] < pl and seq[-1]['c'] > breakout['h'] and c['reference'] == breakout['h']
            else:
                match = breakout['h'] > pl and seq[-1]['c'] < breakout['l'] and c['reference'] == breakout['l']
    side, basis = derive_side(c, seq)
    contacts = []; obstacles = []
    signal = seq[-1]; ref = c['reference']
    if side is not None:
        for f in FRAMES:
            history = [b for b in p.read_frame(f) if b['end'] <= signal['t']]
            for pivot in pivots(history):
                price = pivot['price']; kind = pivot['kind']; ev = dict(pivot, frame=f)
                if signal['l'] <= price <= signal['h'] and kind == ('low' if side == 'buy' else 'high'):
                    contacts.append(dict(ev, rule_id='zone.prior_low' if side == 'buy' else 'zone.prior_high'))
                if (side == 'buy' and kind == 'high' and price > ref) or (side == 'sell' and kind == 'low' and price < ref):
                    obstacles.append(ev)
    evidence = investigate(p, c)
    zone_rules = ['zone.buyer'] if side == 'buy' else ['zone.seller'] if side == 'sell' else ['zone.buyer', 'zone.seller']
    gates = {
        'pattern_geometry': {'state': 'SUPPORTED' if match else 'REJECTED', 'rule_ids': [c['course_rule']], 'candles': seq},
        'zone': {'state': 'UNKNOWN', 'rule_ids': zone_rules, 'contacts': contacts,
                 **({} if side else {'reason': 'trade direction UNKNOWN; directional zone evidence not collected'})},
        'obstruction': {'state': 'UNKNOWN', 'references': obstacles,
                        'reason': 'pivot references alone do not establish clearance' if side else 'trade direction UNKNOWN; obstruction side undefined'},
        'volume': {'state': 'UNKNOWN', 'rule_ids': ['volume.definition'], 'observations': evidence['volume'], 'reason': 'no expert-calibrated visual labels; IEX only'},
        'entry': {'state': 'UNKNOWN', 'rule_ids': ['method.entry'], 'reason': 'zone and semantic confirmation not established'},
    }
    return {'status': 'investigated', 'candidate_id': digest(c), 'side': side, 'side_basis': basis, 'gates': gates,
            'decision': 'ABSTAIN', 'approved_for_trading': False, 'hypothetical_orders': 0}
