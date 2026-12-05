"""L006A: causal market primitives, not an entry or certified zone detector.
Strict one-neighbor pivots and pivot-candle range are development conventions.
Integer tick inputs avoid float boundary ambiguity.
"""
from dataclasses import dataclass
import json
from copy import deepcopy

@dataclass(frozen=True)
class Bar:
    end:int
    o:int
    h:int
    l:int
    c:int

def closed(bars,cutoff):
    assert type(cutoff) is int
    visible=[b for b in bars if b.end<=cutoff]
    assert all(type(x) is int for b in visible for x in (b.end,b.o,b.h,b.l,b.c))
    assert all(b.end>0 and 0<b.l<=min(b.o,b.c)<=max(b.o,b.c)<=b.h for b in visible)
    assert all(a.end<b.end for a,b in zip(visible,visible[1:]))
    return visible

def relation(value,level):
    return "above" if value>level else "below" if value<level else "equal"

def observations(bars,cutoff):
    b=closed(bars,cutoff)
    pivots=[];events=[]
    for i in range(1,len(b)-1):
        p=b[i]
        for side,matched in (("high",p.h>max(b[i-1].h,b[i+1].h)),("low",p.l<min(b[i-1].l,b[i+1].l))):
            if not matched:continue
            pivots.append(dict(side=side,end=p.end,confirmed_at=b[i+1].end,low=p.l,high=p.h))
        if p.h<=max(b[i-1].h,b[i+1].h):continue
        breakout=None;departure=None;returned=None
        for q in b[i+2:]:
            row=dict(pivot_end=p.end,end=q.end,high_vs_level=relation(q.h,p.h),close_vs_level=relation(q.c,p.h),
                     overlaps_range=q.l<=p.h and q.h>=p.l,close_vs_lower=relation(q.c,p.l))
            events.append(row)
            if breakout is None:
                if q.c>p.h:breakout=q
            elif departure is None:
                if q.c<p.l:break
                # Operational definition only: a later candle entirely above the range.
                if q.l>p.h:departure=q
            elif returned is None:
                if q.c<p.l:break
                if row["overlaps_range"]:returned=q
            else:break
        # Raw observations; no buyer/seller verdict or trade instruction.
        events.append(dict(pivot_end=p.end,sequence=dict(breakout_end=breakout.end if breakout else None,
                    departure_end=departure.end if departure else None,return_end=returned.end if returned else None)))
    return dict(pivots=pivots,events=events)

def cases():
    base=[(8,10,7,9),(9,12,8,10),(10,11,9,10)]
    # Each expected tuple: breakout, later departure, return. All times are relative minutes.
    tails=[
      ("wick_only",[(10,13,9,11),(11,12,10,12),(12,12,10,11)],(None,None,None)),
      ("equal_close",[(10,13,9,12),(12,12,10,11),(11,12,10,11)],(None,None,None)),
      ("close_only",[(10,14,10,13)],(20,None,None)),
      ("no_departure",[(10,14,10,13),(13,15,12,14),(14,14,11,12)],(20,None,None)),
      ("depart_no_return",[(10,14,10,13),(13,16,13,15),(15,17,14,16)],(20,25,None)),
      ("return_touch",[(10,14,10,13),(13,16,13,15),(15,16,12,13)],(20,25,30)),
      ("return_overlap",[(10,14,10,13),(13,16,13,15),(15,16,10,11)],(20,25,30)),
      ("below_range",[(10,14,10,13),(13,16,13,15),(15,16,6,7)],(20,25,None)),
    ]
    return [(n,[Bar((i+1)*5,*v) for i,v in enumerate(base+t)],expected) for n,t,expected in tails]

def tests():
    n=0
    for name,b,expected in cases():
        result=observations(b,b[-1].end)
        seq=next(e["sequence"] for e in result["events"] if e["pivot_end"]==10 and "sequence" in e)
        assert tuple(seq.values())==expected,(name,seq,expected)
        for q in b:
            cut=q.end
            assert observations(b,cut)==observations([x for x in b if x.end<=cut],cut)
            assert all(p["confirmed_at"]<=cut for p in observations(b,cut)["pivots"])
            n+=1
    assert not observations(cases()[0][1],10)["pivots"]
    assert relation(18,18)=="equal"
    assert relation(17,18)=="below" and relation(19,18)=="above"
    # Reject noninteger prices and duplicate times.
    for bad in ([Bar(5,10,11,9,10),Bar(5,10,11,9,10)],[Bar(5,10,11.5,9,10)]):
        try:observations(bad,5)
        except AssertionError:pass
        else:raise AssertionError("invalid data accepted")
    return dict(sequence_cases=8,causal_prefix_checks=n,invalid_input_checks=2,comparison_checks=3,inference_calls=0,scope="synthetic primitives; operational pivot/departure/range conventions, not certified methodology")
if __name__=="__main__":
    print(json.dumps(tests(),indent=2))
