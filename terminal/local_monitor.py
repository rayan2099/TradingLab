"""Deterministic shadow monitor, not a trading signal or methodology validator.

Only consumes revealed, closed 5-minute bars and previously recorded price levels.
No API calls, orders, approvals, or replay advancement.
"""
from statistics import median

def inspect(symbol,bars,levels,cutoff):
    if any(b["end"]>cutoff for b in bars):
        raise ValueError("future data passed to monitor")
    if len(bars)<2 or bars[-1]["end"]!=cutoff:
        return []
    prev,cur=bars[-2:]
    def event(kind,**fields):
        return dict(symbol=symbol,cutoff=cutoff,kind=kind,**fields)
    found=[]
    if cur["t"]!=prev["end"]:
        found.append(event("session_gap"))
    for level in levels:
        if level["bar_end"]>prev["end"]:
            continue
        p=level["price"]
        if prev["c"]<p<=cur["c"]:
            relation="close_cross_up"
        elif prev["c"]>p>=cur["c"]:
            relation="close_cross_down"
        elif cur["l"]<=p<=cur["h"]:
            relation="range_contact"
        else:
            continue
        found.append(event(relation,price=p,level_kind=level["kind"],frame=level["frame"],evidence_end=level["bar_end"]))
    if cur["h"]<=prev["h"] and cur["l"]>=prev["l"]:
        found.append(event("inside_range"))
    if prev["c"]<prev["o"] and cur["c"]>cur["o"] and cur["o"]<=prev["c"] and cur["c"]>=prev["o"]:
        found.append(event("bullish_body_engulf"))
    if prev["c"]>prev["o"] and cur["c"]<cur["o"] and cur["o"]>=prev["c"] and cur["c"]<=prev["o"]:
        found.append(event("bearish_body_engulf"))
    history=bars[-21:-1]
    if len(history)==20:
        baseline=median(b["v"] for b in history)
        if baseline>0 and cur["v"]>=2*baseline:
            found.append(event("volume_expansion",ratio=round(cur["v"]/baseline,3)))
    return found

def shortlist(symbol_bars,observations,cutoff,limit=3):
    """Experimental scheduling priority, never a trade-quality score.
    All symbols scanned; deterministic ties. No future bars, no model calls.
    """
    if not 1<=limit<=4:raise ValueError("shortlist limit")
    ranked=[];scanned=0
    for symbol,bars in sorted(symbol_bars.items()):
        prior=observations.get(symbol,{})
        if prior.get("cutoff",0)>cutoff:raise ValueError("future observation")
        signals=inspect(symbol,bars,prior.get("levels",[]),cutoff)
        if bars and bars[-1]["end"]==cutoff:scanned+=1
        if symbol=="US:SPY":continue
        weights={"close_cross_up":4,"close_cross_down":2,"range_contact":1,
                 "bullish_body_engulf":3,"bearish_body_engulf":2,"volume_expansion":2,
                 "inside_range":1,"session_gap":0}
        score=sum(weights[k] for k in {x["kind"] for x in signals})
        if score:ranked.append(dict(symbol=symbol,priority=score,signals=signals))
    ranked.sort(key=lambda x:(-x["priority"],x["symbol"]))
    return dict(cutoff=cutoff,scanned=scanned,universe=len(symbol_bars),
                candidates=ranked[:limit],eligible_count=len(ranked),methodology_verified=False)
