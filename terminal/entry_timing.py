"""Closed-candle timing alerts. Scheduling evidence only; not trading signals.
Conditions are explicitly supplied by the investigator and bound to validated levels.
"""
import math
FRAMES=(5,15,60,1440)
OPS=("close_above","close_below","touch","bullish_body_engulf","close_above_previous_high")
def validate(spec,levels):
    if not isinstance(spec,list) or not 1<=len(spec)<=4:return []
    clean=[]
    for x in spec:
        if not isinstance(x,dict) or x.get("op") not in OPS or type(x.get("frame")) is not int or x["frame"] not in FRAMES:return []
        c=dict(op=x["op"],frame=x["frame"])
        if x["op"] in ("close_above","close_below","touch"):
            p=x.get("price")
            if type(p) not in (float,int) or not math.isfinite(p) or not any(abs(l["price"]-p)<=1e-6 for l in levels):return []
            c["price"]=p
            c["references"]=[dict(frame=l["frame"],bar_end=l["bar_end"],price=l["price"]) for l in levels if abs(l["price"]-p)<=1e-6]
        clean.append(c)
    return clean
def advance(memory,frames,cutoff):
    """At most one sequence stage per distinct completed candle cutoff."""
    m=dict(memory)
    if cutoff<=m["cutoff"] or m.get("state") in ("review_due","expired"):return m
    steps=m.get("timing_steps",[])
    idx=m.get("timing_index",0)
    if idx>=len(steps):return m
    x=steps[idx];bars=frames.get(x["frame"],[])
    if any(b["end"]>cutoff for series in frames.values() for b in series):raise ValueError("future timing evidence")
    if not bars or bars[-1]["end"]!=cutoff or cutoff<=m.get("timing_last",m["cutoff"]):return m
    cur=bars[-1];prev=bars[-2] if len(bars)>1 else None
    op=x["op"];p=x.get("price")
    matched=(op=="close_above" and cur["c"]>p or op=="close_below" and cur["c"]<p or op=="touch" and cur["l"]<=p<=cur["h"] or op=="close_above_previous_high" and prev is not None and cur["c"]>prev["h"] or op=="bullish_body_engulf" and prev is not None and prev["c"]<prev["o"] and cur["c"]>cur["o"] and cur["o"]<=prev["c"] and cur["c"]>=prev["o"])
    if matched:
        evidence=dict(kind="timing_stage",stage=idx+1,condition=x,bar_end=cutoff,ohlc={k:cur[k] for k in "ohlc"})
        m.update(timing_index=idx+1,timing_last=cutoff,timing_evidence=m.get("timing_evidence",[])+[evidence])
        if idx+1==len(steps):m.update(state="review_due",last_event=cutoff,events=m["timing_evidence"],timing_completed=True)
    return m
