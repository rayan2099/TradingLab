"""M001E offline lossless evidence encoding and bounded working-memory audit.
No sampling client, no training, no trade execution.
"""
import argparse,json,itertools
from pathlib import Path
from datetime import datetime,timezone
from hashlib import sha256
from copy import deepcopy
import tl_m001d as diagnostic
import tl_m001c_authorized as paid
import tl_m001b as revised
import tl_l008 as old

require=diagnostic.require
def compact(x):return json.dumps(x,separators=(",",":"),ensure_ascii=False)
def digest(x):return sha256(compact(x).encode()).hexdigest()

# Reversible column encoding of homogeneous observation records.
# No observations, prices, pivots or comparison fields are removed.
def pack(x):
    if isinstance(x,list):
        if x and all(isinstance(v,dict) and list(v)==list(x[0]) for v in x):
            keys=list(x[0])
            return {"$columns":keys,"$rows":[[pack(v[k]) for k in keys] for v in x]}
        return [pack(v) for v in x]
    if isinstance(x,dict):
        require(not ({"$columns","$rows"} & set(x)),"reserved encoding key")
        return {k:pack(v) for k,v in x.items()}
    return x
def unpack(x):
    if isinstance(x,list):return [unpack(v) for v in x]
    if isinstance(x,dict):
        if set(x)=={"$columns","$rows"}:
            keys=x["$columns"]
            require(len(keys)==len(set(keys)) and all(len(r)==len(keys) for r in x["$rows"]),"invalid table")
            return [dict(zip(keys,map(unpack,r))) for r in x["$rows"]]
        return {k:unpack(v) for k,v in x.items()}
    return x

class Memory:
    def __init__(self,b,cut):
        self.env=revised.Env(b,cut)
        self.store={}
        initial=self.env.initialize()[0]["content"]
        raw=initial.split("Initial controller-retrieved OHLC: ",1)[1].split("\nEvidence IDs: ",1)[0]
        self.add("inspect_ohlc",json.loads(raw))
    def add(self,tool,result):
        eid=result["evidence_id"]
        require(eid not in self.store and self.env.ledger[eid]==tool,"duplicate or forged evidence")
        self.store[eid]={"tool":tool,"raw":deepcopy(result),"sha256":digest(result)}
    def step(self,r):
        result=self.env.step(r)
        if "evidence_id" in result:self.add(r["tool"],result)
        return result
    def prompt(self):
        records=[]
        for eid,v in self.store.items():
            require(digest(v["raw"])==v["sha256"],"evidence modified")
            data=pack(v["raw"])
            require(unpack(data)==v["raw"],"lossy representation")
            records.append(dict(id=eid,tool=v["tool"],evidence=data))
        pending=[t for t in old.TOOLS if t not in self.env.ledger.values()]
        return [dict(role="user",content=revised.PROMPT.split("Read the initial OHLC evidence below.",1)[0]+
            "\nEvidence is encoded losslessly. An object with $columns and $rows represents a list of records: each row is paired positionally with the column names, including nested tables. Other objects and lists retain ordinary JSON semantics. No decisions have been computed for you. Use actual evidence IDs. If pending tools exist, request one; otherwise submit_decision.\n"+
            compact(dict(evidence=records,pending_tools=pending,evidence_ids=list(self.store),remaining_requests=8-self.env.calls)))]
def main():
    p=argparse.ArgumentParser();p.add_argument("--prior-run",type=Path,required=True);a=p.parse_args()
    root=a.prior_run.expanduser().resolve()
    cases=paid.load(root)
    actions=diagnostic.readrows(root/"actions.jsonl")
    reservations=[r for r in diagnostic.readrows(root/"budget.jsonl") if r["event"]=="reserve"]
    require(len(actions)==len(reservations)==29,"unexpected source journal")
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    renderer=get_renderer(model_info.get_recommended_renderer_name(paid.MODEL),get_tokenizer(paid.MODEL))
    def tokens(h):return len(renderer.build_generation_prompt(h).to_ints())
    paths=[];replays=[];archives=[];causal=0;duplicates=0
    for name,b,label in cases:
        cut=b[-1].end
        for order in itertools.permutations(old.TOOLS[1:]):
            m=Memory(b,cut);sizes=[tokens(m.prompt())]
            for tool in order:
                m.step(dict(tool=tool,args={}));sizes.append(tokens(m.prompt()))
            answer=dict(deepcopy(label),evidence_ids=list(m.store))
            require(m.step(dict(tool="submit_decision",args=answer))["accepted"],"validator regression")
            paths.append(dict(case=name,order=order,input_tokens=sizes,peak=max(sizes)))
            archives.append(dict(case=name,order=order,evidence=m.store))
        # Compare every closed-candle prefix with the truncated source.
        for q in b:
            left=Memory(b,q.end);right=Memory(old.closed(b,q.end),q.end)
            for tool in old.TOOLS[1:]:
                r=dict(tool=tool,args={});left.step(r);right.step(r)
            require(left.prompt()==right.prompt() and left.store==right.store,"future leakage")
            causal+=1
        m=Memory(b,cut)
        for tool in old.TOOLS:
            if tool!="inspect_ohlc":m.step(dict(tool=tool,args={}))
            before=deepcopy(m.store)
            require(m.step(dict(tool=tool,args={}))=={"error":"duplicate"} and m.store==before,"duplicate evidence")
            duplicates+=1
        m=Memory(b,cut);e=revised.Env(b,cut);h=e.initialize()
        for r,s in zip(reservations,actions):
            if s["episode"]!=name:continue
            require((r["episode"],r["turn"])==(name,s["turn"]),"journal mismatch")
            n=tokens(h);require(n==r["input_tokens"],"historical render mismatch")
            new=tokens(m.prompt())
            result=e.step(s["request"])
            require(result==s["response"]==m.step(s["request"]),"historical action mismatch")
            replays.append(dict(case=name,turn=s["turn"],original=n,bounded=new))
            if result.get("final") or "error" in result:break
            h.extend([dict(role="assistant",content=json.dumps(s["request"])),dict(role="user",content="Tool result: "+json.dumps(result)+"\nEvidence IDs: "+json.dumps(list(e.ledger))+"\nRemaining requests: "+str(8-e.calls))])
    require(len(paths)==72 and len(replays)==29,"coverage mismatch")
    peak=max(r["peak"] for r in paths)
    oversized=sum(r["peak"]>paid.MAX_INPUT for r in paths)
    report=dict(paths=len(paths),exact_historical_replay=len(replays),max_input=peak,oversized_paths=oversized,causal_checks=causal,duplicate_checks=duplicates,lossless_encoding=True,offline_gate=oversized==0 and all(r["bounded"]<=paid.MAX_INPUT for r in replays),inference_calls=0,spend_usd=0)
    out=root.parent/datetime.now(timezone.utc).strftime("TL-M001E-%Y%m%dT%H%M%S%f");out.mkdir()
    for n,v in (("report",report),("paths",paths),("replay",replays),("evidence",archives)):
        (out/(n+".json")).write_text(json.dumps(v,indent=2))
    print(json.dumps(report,indent=2));print("Output:",out)
    require(report["offline_gate"],"token envelope remains unresolved")
if __name__=="__main__":main()
