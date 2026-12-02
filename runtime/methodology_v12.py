"""Research-only OHLC prototype. Not a trading system or approved methodology."""
from dataclasses import dataclass
import math, json, argparse

@dataclass(frozen=True)
class Candle:
    o: float
    h: float
    l: float
    c: float
    closed: bool = True
    session: str = 'unknown'
    def __post_init__(self):
        if not all(math.isfinite(x) and x>0 for x in (self.o,self.h,self.l,self.c)) or not self.l<=min(self.o,self.c)<=max(self.o,self.c)<=self.h:
            raise ValueError('Invalid OHLC')
        if type(self.closed) is not bool or self.session not in ('regular','auction','unknown'): raise ValueError('Invalid candle metadata')
    @property
    def usable(self): return self.closed and self.session=='regular'

def engulf(prev, cur):
    if not(prev.usable and cur.usable): return None
    body=min(cur.o,cur.c)<=min(prev.o,prev.c) and max(cur.o,cur.c)>=max(prev.o,prev.c)
    full=cur.l<=prev.l and cur.h>=prev.h
    # Opposite colors and strict extension are conservative research assumptions.
    if not (body or full): return None
    if prev.c<prev.o and cur.c>cur.o: side='bull'
    elif prev.c>prev.o and cur.c<cur.o: side='bear'
    else: return None
    return {'pattern':'engulf_'+side,'quality':'full_range' if full else 'body','reference':cur.c,'course_rule':'pattern.engulf_'+side}

def mother_sequence(bars):
    """Evaluate an explicitly selected mother at index 0; no automatic zone discovery."""
    if len(bars)<2 or not bars[0].usable: return {'state':'unknown'}
    m=bars[0]; inside=0; broken=False; low=m.l
    for i,b in enumerate(bars[1:],1):
        if not b.usable: return {'state':'unknown','index':i}
        low=min(low,b.l)
        if inside==0:
            if b.l>=m.l and b.h<=m.h and (b.l>m.l or b.h<m.h): inside+=1;continue
            return {'state':'invalid','reason':'no_immediate_inside_candle'}
        if b.l<m.l: broken=True
        if b.c>m.h:
            return {'state':'complete','pattern':'fakey' if broken else 'inside','index':i,'inside_count':inside,'reference':m.h,'observed_low':low,'course_rule':'pattern.fakey' if broken else 'pattern.inside'}
        if not broken and b.l>=m.l and b.h<=m.h: inside+=1
    return {'state':'pending','pattern':'fakey' if broken else 'inside','inside_count':inside}

def false_break(bars, prior_low, break_reference=None):
    # Caller must verify historical low, select first breaking candle, and resolve gaps.
    if not bars or not math.isfinite(prior_low) or prior_low<=0: return {'state':'unknown'}
    b=bars[0]
    if not b.usable: return {'state':'unknown'}
    if b.l>=prior_low: return {'state':'invalid'}
    if break_reference is None: return {'state':'unknown','reason':'reference_not_adjudicated'}
    if not math.isfinite(break_reference) or break_reference<=0: raise ValueError('Invalid reference')
    for i,c in enumerate(bars[1:],1):
        if not c.usable:return {'state':'unknown','index':i}
        if c.c>break_reference:return {'state':'complete','pattern':'false_break','index':i,'course_rule':'pattern.false_break','reference':break_reference}
    return {'state':'pending'}

# --- candle-class-derived patterns -------------------------------------------------
# These operate on closed bar dicts (o,h,l,c) in time order. The close-to-close
# threshold for a "buying" / "selling" candle is the teacher's per-timeframe value
# from terms_v53.THRESHOLD (sourced to docs/CANDLES_VOLUME_RULES.md L38/L44/L173/L192):
# 1% on 5m/15m, 3% on 1h/daily, 10% on weekly. The caller supplies it; nothing here
# invents a threshold. All are source_interpretation, not empirically validated.
# Session filtering (auction / short_session_bar candles "count for nothing") is the
# caller's responsibility, matching how discover() already filters before engulf.

def _close_change(prev, cur):
    """Close-to-close percent change, or None when the previous close is unavailable."""
    if prev is None or not prev.get('c'):
        return None
    return (cur['c'] - prev['c']) / prev['c'] * 100.0

def close_above_sell(bars, threshold):
    """CVR L166 — a selling candle (close-to-close <= -threshold) then a later close above its HIGH."""
    for i in range(1, len(bars)):
        chg = _close_change(bars[i - 1], bars[i])
        if chg is not None and chg <= -threshold:
            sell = bars[i]
            for j in range(i + 1, len(bars)):
                if bars[j]['c'] > sell['h']:
                    return {'state': 'complete', 'pattern': 'above_sell', 'reference': sell['h'],
                            'course_rule': 'pattern.above_sell', 'index': j, 'sell_index': i}
    return {'state': 'pending', 'pattern': 'above_sell'}

def close_below_buy(bars, threshold):
    """CVR L112/L245 — a buying candle (close-to-close >= +threshold) then a later close below its LOW
    (the "positivity cancelled" exit, negative)."""
    for i in range(1, len(bars)):
        chg = _close_change(bars[i - 1], bars[i])
        if chg is not None and chg >= threshold:
            buy = bars[i]
            for j in range(i + 1, len(bars)):
                if bars[j]['c'] < buy['l']:
                    return {'state': 'complete', 'pattern': 'below_buy', 'reference': buy['l'],
                            'course_rule': 'pattern.below_buy', 'index': j, 'buy_index': i}
    return {'state': 'pending', 'pattern': 'below_buy'}

def broken_buy(bars, threshold):
    """CVR L173/L192 — a buying candle (>= +threshold) broken below its LOW (wick or body),
    then a later close above its HIGH."""
    for i in range(1, len(bars)):
        chg = _close_change(bars[i - 1], bars[i])
        if chg is not None and chg >= threshold:
            buy = bars[i]
            broken = None
            for j in range(i + 1, len(bars)):
                if broken is None and bars[j]['l'] < buy['l']:
                    broken = j
                if broken is not None and bars[j]['c'] > buy['h']:
                    return {'state': 'complete', 'pattern': 'broken_buy', 'reference': buy['h'],
                            'course_rule': 'pattern.broken_buy', 'index': j, 'buy_index': i, 'break_index': broken}
    return {'state': 'pending', 'pattern': 'broken_buy'}

def false_breakout(bars, prior_high):
    """CVR L240 — a prior top broken (h > prior_high, even by wick), then a close below the
    breakout candle's LOW. Bearish mirror of false_break."""
    if not bars or not math.isfinite(prior_high) or prior_high <= 0:
        return {'state': 'unknown', 'pattern': 'false_breakout'}
    breakout = None
    for i, b in enumerate(bars):
        if b['h'] > prior_high:
            breakout = i
            break
    if breakout is None:
        return {'state': 'pending', 'pattern': 'false_breakout'}
    line = bars[breakout]['l']
    for j in range(breakout + 1, len(bars)):
        if bars[j]['c'] < line:
            return {'state': 'complete', 'pattern': 'false_breakout', 'reference': line,
                    'course_rule': 'pattern.false_breakout', 'index': j, 'break_index': breakout}
    return {'state': 'pending', 'pattern': 'false_breakout'}

def qualify(positive=None, negativity_removed=None, historical_buyer_zone=None, pattern_complete=None, intraday=None, conditions_checked=None, blocker=None):
    values=(positive,negativity_removed,historical_buyer_zone,pattern_complete,intraday,conditions_checked,blocker)
    if any(x is not None and type(x) is not bool for x in values):raise ValueError('Tri-state inputs required')
    zone=True if True in values[:3] else False if all(x is False for x in values[:3]) else None
    if blocker is True: state='blocked'
    elif zone is True and pattern_complete is True and intraday is True and conditions_checked is True and blocker is False:state='research_setup'
    elif zone is True:state='await_confirmation'
    elif zone is False:state='no_eligible_zone'
    else:state='insufficient_evidence'
    return {'state':state,'zone_eligible':zone,'pattern_complete':pattern_complete,'course_rules':['zone.buyer','zone.opposite','method.entry'],'live_trade_authorized':False}

def selftest():
    def b(o,h,l,c,**kw):return Candle(o,h,l,c,session=kw.pop('session','regular'),**kw)
    m=b(10,12,9,11); i=b(10,11,9.5,10.5); k=b(10,11,8,9); confirm=b(10,13,9.5,12.5)
    checks=[mother_sequence([m,i,confirm])['pattern']=='inside',mother_sequence([m,i,i,k,k,confirm])['pattern']=='fakey',mother_sequence([m,k,confirm])['state']=='invalid',mother_sequence([m,i,k])['state']=='pending',mother_sequence([m,i,b(10,13,9.5,12.5,session='auction')])['state']=='unknown',mother_sequence([m,i,b(10,13,9.5,12.5,closed=False)])['state']=='unknown',false_break([k,confirm],9,11)['state']=='complete',false_break([k,confirm],9)['state']=='unknown',false_break([k],9,11)['state']=='pending',engulf(b(11,12,9,10),b(9.5,13,9,12))['pattern']=='engulf_bull',engulf(b(10,12,9,11),b(11.5,12,8,9))['pattern']=='engulf_bear',qualify(True,False,False,True,True,True,False)['state']=='research_setup',qualify(False,True,False,True,True,True,False)['state']=='research_setup',qualify(True,None,None,False,True,True,False)['state']=='await_confirmation',qualify(True,None,None,True,True,True,None)['state']=='await_confirmation',qualify(True,None,None,True,True,True,True)['state']=='blocked',qualify(False,False,False,True,True,True,False)['state']=='no_eligible_zone',qualify(None,None,None,True,True,True,False)['state']=='insufficient_evidence']
    failures=[i+1 for i,x in enumerate(checks) if not x];print(json.dumps({'synthetic_checks':len(checks),'failures':failures,'blind_accuracy':None,'approved_new_rules':0}));return bool(failures)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--selftest',action='store_true');a=p.parse_args();raise SystemExit(selftest() if a.selftest else p.error('Use --selftest; import functions for research'))
