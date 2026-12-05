"""L007A: causal seller-side observations, with existing buyer-side parity.
No AI calls. Strict pivot, close, departure, invalidation conventions are provisional.
"""
import json
from tl_l006a import Bar,closed,relation
from tl_l006b import target as buyer_target
from tl_l006b import fixtures as buyer_fixtures
from tl_l006c import fresh as multi_fixtures

def inspect(bars,cutoff):
    b=closed(bars,cutoff)
    out=[]
    for i in range(1,len(b)-1):
        p=b[i]
        for side in ("high","low"):
            high=side=="high"
            if high and p.h<=max(b[i-1].h,b[i+1].h):continue
            if not high and p.l>=min(b[i-1].l,b[i+1].l):continue
            edge=p.h if high else p.l
            opposite=p.l if high else p.h
            br=dep=ret=invalid=None
            prior_departure=prior_return=prior_break=None
            comparisons=[]
            for q in b[i+2:]:
                overlap=q.l<=p.h and q.h>=p.l
                crosses=q.c>edge if high else q.c<edge
                departed=q.l>edge if high else q.h<edge
                adverse=q.c<opposite if high else q.c>opposite
                away=q.h<p.l if high else q.l>p.h
                comparisons.append(dict(end=q.end,close_vs_edge=relation(q.c,edge),
                    extreme_vs_edge=relation(q.h if high else q.l,edge),
                    overlaps_range=overlap,close_beyond_opposite=adverse,
                    fully_beyond_edge=departed))
                # Unbroken prior high (seller area) or prior low (buyer area).
                if prior_break is None:
                    if crosses:prior_break=q.end
                    elif prior_departure is None and away:prior_departure=q.end
                    elif prior_departure is not None and overlap and prior_return is None:prior_return=q.end
                # Broken high (buyer) or broken low (seller).
                if br is None:
                    if crosses:br=q.end
                elif invalid is None:
                    if adverse:invalid=q.end
                    elif dep is None and departed:dep=q.end
                    elif dep is not None and ret is None and overlap:ret=q.end
            out.append(dict(side=side,pivot_end=p.end,confirmed_at=b[i+1].end,
                low=p.l,high=p.h,break_end=br,departure_end=dep,return_end=ret,
                invalidated_at=invalid,prior_departure_end=prior_departure,
                prior_return_end=prior_return,prior_broken_at=prior_break,
                comparisons=comparisons))
    return out

def assess(bars,cutoff):
    """Reference policy for development validation, not an executable signal."""
    b=closed(bars,cutoff)
    result=dict(broken_high_buyers=[],broken_low_sellers=[],prior_high_sellers=[],prior_low_buyers=[])
    if not b:return result
    q=b[-1]
    for p in inspect(b,cutoff):
        if not(q.l<=p["high"] and q.h>=p["low"]):continue
        high=p["side"]=="high"
        if p["return_end"] is not None and p["invalidated_at"] is None:
            result["broken_high_buyers" if high else "broken_low_sellers"].append(p["pivot_end"])
        if p["prior_return_end"] is not None and p["prior_broken_at"] is None:
            result["prior_high_sellers" if high else "prior_low_buyers"].append(p["pivot_end"])
    return result

def bars(path):return [Bar((i+1)*5,*v) for i,v in enumerate(path)]
def fixtures():
    # Independent hand-specified seller-side sequences; low pivot at minute 10, range 90..105.
    prefix=[(105,108,98,102),(102,105,90,98),(98,104,95,101)]
    tails=[
      ("S01",[(101,102,87,88),(88,89,82,84),(84,94,83,92)],[10],[]),
      ("S02",[(101,103,87,91)],[],[]),
      ("S03",[(101,103,87,90)],[],[]),
      ("S04",[(101,102,87,88),(88,89,82,84)],[],[]),
      ("S05",[(101,102,87,88),(88,89,82,84),(84,90,83,89)],[10],[]),
      ("S06",[(101,102,87,88),(88,89,82,84),(84,108,83,106)],[],[]),
      ("S07",[(101,102,87,88),(88,89,82,84),(84,94,83,92),(92,109,91,107),(107,108,99,101)],[],[]),
    ]
    out=[(n,bars(prefix+t),s,h) for n,t,s,h in tails]
    # Prior high pivot 10, full departure below range then return without closing above.
    p=[(65,68,62,64),(64,75,63,71),(71,73,65,67),(62,62,57,59)]
    out.extend([
      ("S08",bars(p+[(59,67,58,65)]),[],[10]),
      ("S09",bars(p+[(59,77,58,76)]),[],[]),
      ("S10",bars(p+[(59,75,58,75)]),[],[10]),
      ("S11",bars(p+[(59,62,56,58)]),[],[]),
    ])
    return out

def tests():
    causal=0
    for name,b,s,h in fixtures():
        got=assess(b,b[-1].end)
        assert got["broken_low_sellers"]==s,(name,got,s)
        assert got["prior_high_sellers"]==h,(name,got,h)
        for q in b:
            cut=q.end
            assert inspect(b,cut)==inspect(closed(b,cut),cut)
            assert all(p["confirmed_at"]<=cut for p in inspect(b,cut))
            causal+=1
    parity=0
    for _,b,expected in buyer_fixtures()+multi_fixtures():
        for q in b:
            assert assess(b,q.end)["broken_high_buyers"]==buyer_target(b,q.end)
            parity+=1
        assert assess(b,b[-1].end)["broken_high_buyers"]==expected
    # Exact low touch is not a closing breakdown; inspect evidence rather than infer direction.
    for name,b,_,_ in fixtures():
        if name=="S03":
            p=next(x for x in inspect(b,b[-1].end) if x["pivot_end"]==10 and x["side"]=="low")
            assert p["break_end"] is None and p["comparisons"][-1]["close_vs_edge"]=="equal"
    return dict(seller_cases=len(fixtures()),causal_prefix_checks=causal,buyer_parity_checks=parity,inference_calls=0,
        scope="synthetic development; strict one-neighbor pivots, full candle ranges, full departure and permanent invalidation are provisional")
if __name__=="__main__":print(json.dumps(tests(),indent=2))
