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
