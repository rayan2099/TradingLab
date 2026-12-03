"""Shadow opportunity qualification, not a trade gate or validated course classifier.
All numeric thresholds are declared engineering proxies. No future candles.
"""
from statistics import median
BULL={"pattern.engulf_bull","pattern.false_break","pattern.failed_bear","pattern.inside","pattern.fakey"}
BEAR={"pattern.engulf_bear","pattern.false_breakout"}
CONFIG=dict(pivot_wing=2,zone_tolerance_fraction=0.005,volume_ratio=2.0,volume_window=20,priority_rr=1.0,slippage=0.001,commission_min=0.02,cash=1000/3.75,risk_fraction=0.01)
def context(frames,cutoff,config=None):
    cfg=dict(CONFIG,**(config or {}));zones=[];volumes=[];trends=[]
    w=cfg["pivot_wing"]
    for frame,rows in sorted(frames.items()):
        if any(b["end"]>cutoff for b in rows):raise ValueError("future context")
        if any(a["end"]>=b["end"] for a,b in zip(rows,rows[1:])):raise ValueError("unordered context")
        pivots={"low":[],"high":[]}
        for i in range(w,len(rows)-w):
            b=rows[i];neighbors=rows[i-w:i]+rows[i+1:i+w+1]
            for side,k,rule in (("low","l","zone.prior_low"),("high","h","zone.prior_high")):
                if not all(b[k]<x[k] if side=="low" else b[k]>x[k] for x in neighbors):continue
                z=dict(rule_id=rule,frame=frame,price=b[k],reference_end=b["end"],known_at=rows[i+w]["end"],kind="confirmed_pivot_proxy",side=side)
                pivots[side].append(z);zones.append(z)
                later=rows[i+w+1:]
                if side=="high":
                    cross=next((j for j,x in enumerate(later) if x["c"]>b["h"]),None)
                    if cross is not None and any(x["l"]>b["h"] for x in later[cross+1:]):
                        zones.append(dict(z,rule_id="zone.broken_high",kind="broken_high_proxy",side="low",known_at=next(x["end"] for x in later[cross+1:] if x["l"]>b["h"])))
        if all(len(pivots[k])>=2 for k in pivots):
            up=all(pivots[k][-1]["price"]>pivots[k][-2]["price"] for k in pivots)
            down=all(pivots[k][-1]["price"]<pivots[k][-2]["price"] for k in pivots)
            trends.append(dict(frame=frame,trend="up" if up else "down" if down else "mixed",evidence=[z for k in pivots for z in pivots[k][-2:]]))
        n=cfg["volume_window"]
        for i in range(n,len(rows)):
            b=rows[i];base=median(x["v"] for x in rows[i-n:i])
            if base>0 and b["v"]>=cfg["volume_ratio"]*base:
                volumes.append(dict(frame=frame,reference_end=b["end"],low=b["l"],high=b["h"],ratio=b["v"]/base,kind="relative_volume_proxy"))
    return dict(zones=zones,volume_references=volumes,trends=trends)
def evaluate(symbol,frames,alerts,cutoff,config=None):
    cfg=dict(CONFIG,**(config or {}));ctx=context(frames,cutoff,cfg)
    if any(a["cutoff"]!=cutoff or any(t>cutoff for t in a["evidence_ends"]) for a in alerts):raise ValueError("stale or future pattern evidence")
    bull=[a for a in alerts if a["rule_id"] in BULL];bear=[a for a in alerts if a["rule_id"] in BEAR]
    rows=frames.get(5,[])
    if not rows or rows[-1]["end"]!=cutoff or not bull or symbol=="US:SPY":return None
    entry=rows[-1]["c"];tol=entry*cfg["zone_tolerance_fraction"]
    # Each alternative retains its own stop; never select a stop simply to improve R.
    alternatives=[]
    for a in bull:
        relevant=[b for b in frames[a["frame"]] if a["evidence_ends"][0]<=b["end"]<=cutoff]
        if not relevant:continue
        stop=min(b["l"] for b in relevant)
        contact=[z for z in ctx["zones"] if z["side"]=="low" and z["known_at"]<cutoff and z["frame"]>=a["frame"] and any(b["end"]>z["known_at"] and b["l"]-tol<=z["price"]<=b["h"]+tol for b in relevant)]
        volumes=[v for v in ctx["volume_references"] if v["reference_end"]<cutoff and v["frame"]>=a["frame"]]
        volume_support=[v for v in volumes if any(b["end"]>v["reference_end"] and b["l"]-tol<=v["low"]<=b["h"]+tol for b in relevant)]
        # Use nearby historical reference prices, not future highs or optimized targets.
        targets=[dict(z) for z in ctx["zones"] if z["side"]=="high" and z["price"]>entry and z["known_at"]<cutoff]
        targets.extend(dict(frame=v["frame"],price=v["high"],reference_end=v["reference_end"],kind="volume_high_proxy") for v in volumes if v["high"]>entry)
        target=min(targets,key=lambda x:(x["price"],-x["frame"],x["reference_end"])) if targets else None
        slip=cfg["slippage"];fee=cfg["commission_min"];risk_per=entry*(1+slip)-stop*(1-slip)
        qty=max(0,min((cfg["cash"]-fee)/(entry*(1+slip)),(cfg["cash"]*cfg["risk_fraction"]-2*fee)/risk_per)) if risk_per>0 and stop<entry else 0
        risk=qty*risk_per+2*fee if qty else None
        net_reward=qty*(target["price"]*(1-slip)-entry*(1+slip))-2*fee if qty and target else None
        rr=net_reward/risk if net_reward is not None and risk else None
        alternatives.append(dict(pattern=a,stop_proxy=stop,target_proxy=target,quantity_proxy=qty,net_rr_proxy=rr,location_evidence=contact,volume_location_evidence=volume_support,location_supported=bool(contact or volume_support)))
    if not alternatives:return None
    # Priority categories only; all excluded items remain auditable.
    supported=[a for a in alternatives if a["location_supported"]]
    economic=[a for a in supported if a["net_rr_proxy"] is not None and a["net_rr_proxy"]>=cfg["priority_rr"]]
    status="priority_review" if economic and not bear else "conflicting_evidence" if economic else "economics_unresolved_or_weak" if supported else "location_unresolved"
    return dict(symbol=symbol,cutoff=cutoff,status=status,alternatives=alternatives,opposing_patterns=bear,trend_context=ctx["trends"],distinct_bullish_rules=sorted({a["rule_id"] for a in bull}),golden_rule_status="unverified",methodology_verified=False,trade_signal=False)
