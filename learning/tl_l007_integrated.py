"""Integrated structural and pattern observations. Offline development only."""
import json
from tl_l007a import inspect, assess, bars, tests, closed

def aggregate(b,cutoff,minutes):
    if minutes not in (5,15):raise ValueError("unsupported frame")
    v=closed(b,cutoff)
    from tl_l006a import Bar
    out=[]
    for end in range(minutes,cutoff+1,minutes):
        group=[q for q in v if end-minutes<q.end<=end]
        if [q.end for q in group]!=list(range(end-minutes+5,end+1,5)):continue
        out.append(Bar(end,group[0].o,max(q.h for q in group),min(q.l for q in group),group[-1].c))
    return out

def primitives(b,cutoff):
    v=closed(b,cutoff);out=[]
    if len(v)>=2:
        a,d=v[-2:]
        out.append(dict(kind="body_relationship",ends=[a.end,d.end],
            first_bearish=a.c<a.o,first_bullish=a.c>a.o,second_bullish=d.c>d.o,second_bearish=d.c<d.o,
            second_body_covers_first=min(d.o,d.c)<=min(a.o,a.c) and max(d.o,d.c)>=max(a.o,a.c)))
    if len(v)>=4:
        a,c,d,e=v[-4:]
        out.append(dict(kind="four_candle_relationship",ends=[x.end for x in (a,c,d,e)],
            child_inside=c.h<=a.h and c.l>=a.l,downside_wick_break=d.l<a.l,downside_close_break=d.c<a.l,
            upside_wick_break=d.h>a.h,upside_close_break=d.c>a.h,
            final_close_above=e.c>a.h,final_close_below=e.c<a.l))
    return out

def snapshot(b,cutoff):
    return {str(m):dict(structure=inspect(v,cutoff),patterns=primitives(v,cutoff),closed_ends=[q.end for q in v])
            for m in (5,15) for v in [aggregate(b,cutoff,m)]}

def context(z):
    buy=bool(z["broken_high_buyers"] or z["prior_low_buyers"])
    sell=bool(z["broken_low_sellers"] or z["prior_high_sellers"])
    return "conflict" if buy and sell else "positive" if buy else "negative" if sell else "unresolved"

def tests_integrated():
    old=tests()
    conflict=bars([(100,104,97,101),(101,105,90,95),(95,108,94,106),(109,112,109,111),
        (111,118,100,115),(115,117,106,108),(98,99,96,97),(101,107,99,104)])
    z=assess(conflict,40)
    assert z==dict(broken_high_buyers=[],broken_low_sellers=[],prior_high_sellers=[25],prior_low_buyers=[10]),z
    assert context(z)=="conflict"
    assert context(assess(conflict,35))=="positive"
    # Aggregate the same underlying series, never invent independent higher-frame prices.
    assert [q.end for q in aggregate(conflict,40,15)]==[15,30]
    q=aggregate(conflict,40,15)[0]
    assert (q.o,q.h,q.l,q.c)==(100,108,90,106)
    assert len(aggregate(conflict,40,5))==8
    assert not aggregate(conflict[:1]+conflict[2:],15,15)
    for cut in range(0,41):
        assert snapshot(conflict,cut)==snapshot(closed(conflict,cut),cut)
    # Numerical relationship tests: strict break, strict confirming close.
    p=bars([(20,25,18,19),(19,24,19,23),(23,24,18,20),(20,27,19,26)])
    r=primitives(p,20)[-1]
    assert r["child_inside"] and not r["downside_wick_break"] and r["final_close_above"]
    p=bars([(50,54,48,49),(49,52,49,51),(51,52,46,49),(49,55,47,55)])
    r=primitives(p,20)[-1]
    assert r["child_inside"] and r["downside_wick_break"] and not r["downside_close_break"] and r["final_close_above"]
    p=bars([(50,54,48,49),(49,52,49,51),(51,52,46,47),(47,55,46,54)])
    assert not primitives(p,20)[-1]["final_close_above"]
    p=bars([(50,54,46,47),(47,55,46,53)])
    r=primitives(p,10)[0]
    assert r["first_bearish"] and r["second_bullish"] and r["second_body_covers_first"]
    return dict(prior_regression=old,conflict_cases=1,context_transition_checks=1,aggregation_checks=4,causal_snapshot_checks=41,pattern_checks=4,inference_calls=0)
if __name__=="__main__":print(json.dumps(tests_integrated(),indent=2))
