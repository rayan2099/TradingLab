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
