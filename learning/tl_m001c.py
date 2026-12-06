"""M001C: balanced synthetic screening; offline preparation and mock runner only.
Labels are experimental policy outputs, not expert truth. No Tinker imports/calls.
"""
import json,random
from pathlib import Path
from datetime import datetime,timezone
from hashlib import sha256
from dataclasses import asdict
from collections import Counter
from copy import deepcopy
import tl_l008 as old
import tl_m001b as revised

def require(ok,message):
    if not ok:raise RuntimeError(message)

def make_path(rng,n):
    # Random walk with gaps and variable candle ranges, integer tick prices.
    out=[];c=rng.randrange(100,500)
    for _ in range(n):
        o=c+rng.randrange(-6,7)
        c=o+rng.randrange(-12,13)
        lo=min(o,c)-rng.randrange(0,6)
        hi=max(o,c)+rng.randrange(0,6)
        if lo<=0:return None
        out.append((o,hi,lo,c))
    return out

def lift(path,rng):
    # Split 15m candles into 3 valid 5m candles, vary internal trajectory.
    out=[]
    for o,h,l,c in path:
        x=rng.randint(l,h);y=rng.randint(l,h)
        a=[(o,max(o,x),min(o,x),x),(x,max(x,y),min(x,y),y),(y,max(y,c),min(y,c),c)]
        i,j=rng.randrange(3),rng.randrange(3)
        q=a[i];a[i]=(q[0],h,q[2],q[3])
        q=a[j];a[j]=(q[0],q[1],l,q[3])
        out.extend(a)
    return out

def features(b,p):
    z=p["zones"];pat=p["patterns"]
    f={"zone:"+m+":"+k for m in old.FRAMES for k in old.FAMILIES if z[m][k]}
    f|={"pattern:"+m+":"+k for m in old.FRAMES for k in pat[m]}
    for m in old.FRAMES:
        v=old.frame_data(b,b[-1].end,int(m))
        if not v:continue
        for q in old.inspect(v,b[-1].end):
            overlap=v[-1].l<=q["high"] and v[-1].h>=q["low"]
            if q["invalidated_at"] is not None and q["return_end"] is not None:
                f.add("invalidated")
            if not overlap and (q["return_end"] is not None or q["prior_return_end"] is not None):
                f.add("out_of_contact")
            if overlap and (v[-1].l==q["high"] or v[-1].h==q["low"]):
                f.add("boundary_contact")
    return f

REQUIRED={"zone:"+m+":"+k for m in old.FRAMES for k in old.FAMILIES}
REQUIRED|={"pattern:"+m+":"+k for m in old.FRAMES for k in old.PATTERNS}
REQUIRED|={"invalidated","out_of_contact","boundary_contact"}
CONTEXTS=("positive","negative","conflict","unresolved")

def build():
    rng=random.Random(20261206001)
    pools={c:{} for c in CONTEXTS}
    old_shapes={tuple((q.o,q.h,q.l,q.c) for q in b) for _,b,_ in old.fresh()+revised.fixtures()}
    for i in range(40000):
        path=make_path(rng,rng.randint(5,13))
        if path is None:continue
        if i%2:path=lift(path,rng)
        if tuple(path) in old_shapes:continue
        b=old.bars(path);p=old.reference(b,b[-1].end);f=features(b,p)
        # Keep up to three different paths per feature signature.
        key=tuple(sorted(f));bucket=pools[p["context"]].setdefault(key,[])
        if len(bucket)<3:bucket.append((b,p,f))
    pool={c:[v for bucket in pools[c].values() for v in bucket] for c in CONTEXTS}
    require(all(len(pool[c])>=3 for c in CONTEXTS),"insufficient candidates")
    # Deterministic bounded search using coverage, not model results.
    best=None;best_score=-1
    for trial in range(400):
        remaining=set(REQUIRED);chosen=[];counts=Counter()
        for _ in range(12):
            eligible=[v for c in CONTEXTS if counts[c]<3 for v in pool[c] if all(v is not x for x in chosen)]
            # Random tie break across equally useful cases.
            scores=[len(v[2]&remaining) for v in eligible];mx=max(scores)
            options=[v for v,s in zip(eligible,scores) if s==mx]
            v=rng.choice(options);chosen.append(v);counts[v[1]["context"]]+=1;remaining-=v[2]
        score=len(REQUIRED)-len(remaining)
        if score>best_score:best=chosen;best_score=score
        if not remaining:break
    require(best_score==len(REQUIRED),"coverage missing: "+str(sorted(REQUIRED-set().union(*(v[2] for v in best)))))
    rng.shuffle(best)
    return [("M%02d"%(i+1),b,p,f) for i,(b,p,f) in enumerate(best)]

def run_episode(b,responder):
    """Shared control loop, dependency injected; offline mock only in CLI."""
    e=revised.Env(b,b[-1].end);h=e.initialize()
    first=False;invalid=duplicate=aliases=0;final=None;result={}
    for turn in range(7):
        msg,term=responder(h)
        r,status=old.decode(msg,term)
        if turn==0:first=status=="parsed"
        aliases+=status=="alias";invalid+=r is None
        result=e.step(r);duplicate+=result.get("error")=="duplicate"
        if result.get("final"):final=r["args"];break
        if r is None or "error" in result:break
        h.extend([dict(role="assistant",content=json.dumps(r)),dict(role="user",content="Tool result: "+json.dumps(result)+"\nEvidence IDs: "+json.dumps(list(e.ledger))+"\nRemaining requests: "+str(8-e.calls))])
    return dict(accepted=bool(result.get("accepted")),grounded=bool(result.get("grounded")),first=first,invalid=invalid,duplicate=duplicate,aliases=aliases,calls=e.calls-1,decision=final)

def mock(b,p,mutation):
    # Test plumbing only: mock is explicitly supplied reference answers.
    reqs=[dict(tool=t,args={}) for t in old.TOOLS[1:]]
    a=dict(deepcopy(p),evidence_ids=["E1","E2","E3","E4"])
    if mutation=="forge":a["evidence_ids"][-1]="E99"
    if mutation=="omit":a["evidence_ids"].pop()
    if mutation=="duplicate_id":a["evidence_ids"][-1]="E1"
    if mutation=="zone":a["zones"]["5"][old.FAMILIES[0]].append(999)
    if mutation=="pattern":a["patterns"]["5"]=[] if a["patterns"]["5"] else ["bullish_fakey"]
    if mutation=="context":a["context"]="negative" if a["context"]!="negative" else "positive"
    if mutation=="action":a["action"]="monitor" if a["action"]!="monitor" else "investigate_conflict"
    reqs.append(dict(tool="submit_decision",args=a))
    if mutation=="early":reqs=reqs[-1:]
    if mutation=="duplicate_tool":reqs.insert(0,dict(tool="inspect_ohlc",args={}))
    it=iter(reqs)
    def respond(h):
        if mutation=="empty":return dict(content=""),"stop_sequence"
        if mutation=="truncated":return dict(content='{"tool":'),"malformed"
        return dict(content=json.dumps(next(it))),"stop_sequence"
    return run_episode(b,respond)

def main():
    require(__debug__,"Python optimization forbidden")
    regression=revised.verify();cases=build()
    contexts=Counter(p["context"] for _,_,p,_ in cases)
    require(contexts==Counter({c:3 for c in CONTEXTS}),"imbalance")
    coverage=Counter(x for _,_,_,f in cases for x in f)
    require(REQUIRED<=set(coverage),"missing coverage")
    rejects=causal=0
    for name,b,p,f in cases:
        for q in b:
            require(old.reference(b,q.end)==old.reference(old.closed(b,q.end),q.end),"future leakage")
            causal+=1
        for m in ("valid","forge","omit","duplicate_id","zone","pattern","context","action","early","duplicate_tool","empty","truncated"):
            r=mock(b,p,m)
            require(r["accepted"]==(m=="valid"),(name,m))
            if m=="valid":require(r["first"] and r["grounded"] and r["calls"]==4,(name,m))
            rejects+=m!="valid"
    report=dict(cases=12,contexts=dict(contexts),coverage=dict(sorted(coverage.items())),mock_valid=12,rejected_mutations=rejects,causal_checks=causal,prior_regression=regression,inference_calls=0)
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-M001C-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    protocol=dict(model="thinkingmachines/Inkling-2-Small",prompt=revised.PROMPT,rules=revised.RULES,scope="balanced policy-generated synthetic screening; selected by reference coverage; not independent historical qualification",fixtures=[dict(id=n,bars=[asdict(q) for q in b],label=p,features=sorted(f)) for n,b,p,f in cases],max_model_calls=84,paid_execution=False,code_sha256={p.name:sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.glob("tl_*.py")})
    (root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    (root/"offline_report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2));print("Output:",root)
if __name__=="__main__":main()
