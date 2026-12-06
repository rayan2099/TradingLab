"""M001D: offline budget reconciliation and exact rendered-token audit.
Never creates a Tinker client. Never resumes or modifies the prior exam.
"""
import argparse,json,itertools
from pathlib import Path
from hashlib import sha256
from collections import Counter
from datetime import datetime,timezone
import tl_l008 as old
import tl_m001b as revised
import tl_m001c_authorized as paid

def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def readrows(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def main():
    p=argparse.ArgumentParser();p.add_argument("--prior-run",type=Path,required=True);a=p.parse_args()
    root=a.prior_run.expanduser().resolve()
    cases=paid.load(root)
    journal=readrows(root/"budget.jsonl")
    actions=readrows(root/"actions.jsonl");results=readrows(root/"results.jsonl")
    reservations=[r for r in journal if r["event"]=="reserve"]
    returned=[r for r in journal if r["event"]=="returned"]
    require(len(reservations)==len(returned)==len(actions),"unreconciled request; inspect journal")
    reserved=observed=0
    for i,(r,s,t) in enumerate(zip(reservations,returned,actions),1):
        require((r["episode"],r["turn"])==(t["episode"],t["turn"]),"request mismatch")
        n=r["input_tokens"];k=s["output_tokens"]
        require(0<n<=24000 and 0<=k<=8192 and r["max_output"]==8192 and n==s["input_tokens"] and k==len(t["sampled_tokens"]),"token mismatch")
        reserved+=3*n+81920;observed+=3*n+10*k
        require(r["calls"]==i and r["reserved"]==s["reserved"]==reserved and s["observed"]==observed,"ledger mismatch")
    require(reserved<=paid.LIMIT,"budget violation")
    print(json.dumps(dict(financial=dict(calls=len(actions),reserved_usd=reserved/1e7,estimated_usd=observed/1e7,invoice_verified=False),finished=len(results),accepted=sum(r["accepted"] for r in results)),indent=2),flush=True)
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    renderer=get_renderer(model_info.get_recommended_renderer_name(paid.MODEL),get_tokenizer(paid.MODEL))
    def tokens(h):return len(renderer.build_generation_prompt(h).to_ints())
    def dump(x,compact):return json.dumps(x,separators=(",",":")) if compact else json.dumps(x)
    def history(e,h,r,result,compact):
        h.extend([dict(role="assistant",content=json.dumps(r)),dict(role="user",content="Tool result: "+dump(result,compact)+"\nEvidence IDs: "+json.dumps(list(e.ledger))+"\nRemaining requests: "+str(8-e.calls))])
    rows=[]
    # Measure every valid order, not just the order previously chosen.
    for name,b,label in cases:
        for order in itertools.permutations(old.TOOLS[1:]):
            for compact in (False,True):
                e=revised.Env(b,b[-1].end);h=e.initialize()
                if compact:
                    # Preserve the exact bootstrap semantics; only remove JSON whitespace.
                    prefix="Initial controller-retrieved OHLC: "
                    s=h[0]["content"];head,tail=s.split(prefix,1);body,foot=tail.split("\nEvidence IDs: ",1)
                    value=json.loads(body);encoded=dump(value,True)
                    require(json.loads(encoded)==value,"bootstrap loss")
                    h[0]["content"]=head+prefix+encoded+"\nEvidence IDs: "+foot
                sizes=[tokens(h)];components={}
                for tool in order:
                    r=dict(tool=tool,args={});result=e.step(r)
                    encoded=dump(result,compact);require(json.loads(encoded)==result,"evidence loss")
                    before=sizes[-1];history(e,h,r,result,compact);sizes.append(tokens(h));components[tool]=sizes[-1]-before
                rows.append(dict(case=name,order=order,representation="compact_json" if compact else "original",input_tokens=sizes,components=components,peak=max(sizes),exceeds=max(sizes)>24000))
    # Replay exact actual requests and compare token counts with the persisted ledger.
    replay=[]
    for name,b,_ in cases:
        e=revised.Env(b,b[-1].end);h=e.initialize()
        for r,s in zip(reservations,actions):
            if s["episode"]!=name:continue
            n=tokens(h);require(n==r["input_tokens"],("render mismatch",name,s["turn"],n,r["input_tokens"]))
            result=e.step(s["request"]);require(result==s["response"],"environment replay mismatch")
            replay.append(dict(case=name,turn=s["turn"],input_tokens=n,output_tokens=len(s["sampled_tokens"]),status=s["parse_status"]))
            if result.get("final") or "error" in result:break
            history(e,h,s["request"],result,False)
        if name not in {r["episode"] for r in results} and any(s["episode"]==name for s in actions):
            print("Interrupted case next prompt:",name,tokens(h),flush=True)
    require(len(replay)==len(actions),"incomplete replay")
    report=dict(cases=len(cases),permutations=len(rows)//2,exact_replay=len(replay),financial=dict(reserved_usd=reserved/1e7,estimated_usd=observed/1e7,invoice_verified=False),representations={k:dict(max_input=max(r["peak"] for r in rows if r["representation"]==k),oversized_paths=sum(r["exceeds"] for r in rows if r["representation"]==k)) for k in ("original","compact_json")},inference_calls=0)
    out=root.parent/datetime.now(timezone.utc).strftime("TL-M001D-%Y%m%dT%H%M%S%f");out.mkdir()
    (out/"report.json").write_text(json.dumps(report,indent=2))
    (out/"paths.json").write_text(json.dumps(rows,indent=2))
    (out/"replay.json").write_text(json.dumps(replay,indent=2))
    (out/"source_hashes.json").write_text(json.dumps({n:sha256((root/n).read_bytes()).hexdigest() for n in ("protocol.json","budget.jsonl","actions.jsonl","results.jsonl")},indent=2))
    print(json.dumps(report,indent=2));print("Output:",out)
if __name__=="__main__":main()
