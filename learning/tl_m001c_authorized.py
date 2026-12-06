"""M001C single-use paid screening. Local token ceiling, not invoice guarantee."""
import argparse, asyncio, json, os, tempfile, time
from pathlib import Path
from hashlib import sha256
from collections import Counter
import tl_m001c as c
import tl_m001b as revised
import tl_l008 as old
from tl_l006a import Bar
from tl_m001_authorized import Budget as PreviousBudget
MODEL="thinkingmachines/Inkling-2-Small"
MAX_CALLS=84
MAX_INPUT=24000
MAX_OUTPUT=8192
LIMIT=14_000_000
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def digest(p):return sha256(p.read_bytes()).hexdigest()
class Budget(PreviousBudget):
    def reserve(self,n,k,episode,turn):
        require(type(n) is int and 0<n<=MAX_INPUT and k==MAX_OUTPUT,"token envelope exceeded")
        cost=3*n+10*k
        require(self.calls<MAX_CALLS and self.reserved+cost<=LIMIT,"budget exhausted")
        self.write(dict(event="reserve",episode=episode,turn=turn,input_tokens=n,max_output=k,reserved=self.reserved+cost,calls=self.calls+1))
        self.reserved+=cost;self.calls+=1
    def record(self,n,k):
        require(type(k) is int and 0<=k<=MAX_OUTPUT,"output limit exceeded")
        super().record(n,k)

def blocked(fn):
    try:fn()
    except RuntimeError:return
    raise RuntimeError("budget bypass")

def test():
    with tempfile.TemporaryDirectory() as d:
        b=Budget(Path(d))
        for i in range(MAX_CALLS):b.reserve(MAX_INPUT,MAX_OUTPUT,"test",i)
        require(b.reserved==12929280 and b.calls==84,"worst-case arithmetic")
        blocked(lambda:b.reserve(1,MAX_OUTPUT,"test",84))
        b=Budget(Path(d))
        for n,k in ((24001,8192),(0,8192),(True,8192),(1,8193)):
            blocked(lambda:b.reserve(n,k,"test",0))
        require(b.calls==0 and b.reserved==0,"invalid reservations changed budget")
        b.reserved=LIMIT-1
        blocked(lambda:b.reserve(1,8192,"test",0))
        blocked(lambda:b.record(1,8193))
        b=Budget(Path(d));b.reserve(100,8192,"test",0);b.record(100,200)
        require(b.observed==2300 and b.reserved==82220,"reservation accounting")
    print("Budget tests passed. Maximum calculated token cost: $1.292928.",flush=True)

def load(root):
    require(root.parent==Path.home()/"TradingLab-Training"/"experiments" and root.name.startswith("TL-M001C-"),"invalid run directory")
    protocol=json.loads((root/"protocol.json").read_text())
    report=json.loads((root/"offline_report.json").read_text())
    require(protocol["model"]==MODEL and protocol["prompt"]==revised.PROMPT and protocol["rules"]==revised.RULES and protocol["paid_execution"] is False and protocol["max_model_calls"]==84,"protocol mismatch")
    for n,h in protocol["code_sha256"].items():
        require(Path(n).name==n and digest(Path(__file__).with_name(n))==h,"changed code: "+n)
    require(report["mock_valid"]==12 and report["rejected_mutations"]==132 and report["inference_calls"]==0,"offline gate failed")
    cases=[]
    for f in protocol["fixtures"]:
        b=[Bar(**q) for q in f["bars"]];p=old.reference(b,b[-1].end)
        require(p==f["label"] and sorted(c.features(b,p))==f["features"],"fixture mismatch")
        cases.append((f["id"],b,p))
    require(len(cases)==12 and len({n for n,_,_ in cases})==12 and len({tuple((q.o,q.h,q.l,q.c) for q in b) for _,b,_ in cases})==12,"duplicate cases")
    require(Counter(p["context"] for _,_,p in cases)==Counter({k:3 for k in c.CONTEXTS}),"imbalance")
    require(c.REQUIRED<=set().union(*(c.features(b,p) for _,b,p in cases)),"coverage")
    # Retest the frozen cases using exactly the offline control loop.
    for n,b,p in cases:
        for m in ("valid","forge","omit","duplicate_id","zone","pattern","context","action","early","duplicate_tool","empty","truncated"):
            r=c.mock(b,p,m)
            require(r["accepted"]==(m=="valid"),(n,m))
            if m=="valid":require(r["first"] and r["grounded"] and r["calls"]==4,(n,m))
    return cases

async def run(root,cases):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    renderer=get_renderer(model_info.get_recommended_renderer_name(MODEL),get_tokenizer(MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=MODEL)
    budget=Budget(root);rows=[]
    for name,b,p in cases:
        e=revised.Env(b,b[-1].end);h=e.initialize()
        first=False;invalid=duplicate=aliases=cap=total=0;seconds=0;final=None;result={}
        for turn in range(7):
            prompt=renderer.build_generation_prompt(h);n=len(prompt.to_ints())
            budget.reserve(n,MAX_OUTPUT,name,turn)
            started=time.monotonic()
            res=await client.sample(prompt=prompt,num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=MAX_OUTPUT,temperature=0.,stop=renderer.get_stop_sequences()))
            elapsed=time.monotonic()-started;seconds+=elapsed
            require(len(res.sequences)==1,"unexpected sample count")
            tokens=list(res.sequences[0].tokens);budget.record(n,len(tokens))
            total+=len(tokens);cap+=len(tokens)>=MAX_OUTPUT
            msg,term=renderer.parse_response(tokens);r,status=old.decode(msg,term)
            if turn==0:first=status=="parsed"
            aliases+=status=="alias";invalid+=r is None
            result=e.step(r);duplicate+=result.get("error")=="duplicate"
            old.append(root,"actions.jsonl",dict(episode=name,turn=turn,termination=str(term),sampled_tokens=tokens,original_visible=old.visible(msg),request=r,parse_status=status,response=result,latency_seconds=elapsed))
            if result.get("final"):final=r["args"];break
            if r is None or "error" in result:break
            h.extend([dict(role="assistant",content=json.dumps(r)),dict(role="user",content="Tool result: "+json.dumps(result)+"\nEvidence IDs: "+json.dumps(list(e.ledger))+"\nRemaining requests: "+str(8-e.calls))])
        row=dict(episode=name,context=p["context"],expected=p,decision=final,accepted=bool(result.get("accepted")),grounded=bool(result.get("grounded")),first=first,invalid=invalid,duplicate=duplicate,aliases=aliases,calls=e.calls-1,cap_hits=cap,sampled_tokens=total,latency_seconds=seconds,rejected=final is not None and not result.get("accepted"))
        rows.append(row);old.append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    report={k:sum(r[k] for r in rows) for k in ("accepted","grounded","first","invalid","duplicate","aliases","calls","cap_hits","sampled_tokens","latency_seconds","rejected")}
    report["strict_pass"]=report["accepted"]==report["grounded"]==report["first"]==12 and all(report[k]==0 for k in ("invalid","duplicate","aliases","rejected"))
    report["budget"]=dict(reserved_usd=budget.reserved/1e7,observed_token_cost_usd=budget.observed/1e7,requests=budget.calls,provider_invoice_verified=False)
    (root/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--run-dir",type=Path,required=True);p.add_argument("--execute-authorized",action="store_true");a=p.parse_args()
    require(__debug__,"optimization forbidden")
    test();root=a.run_dir.expanduser().resolve();cases=load(root)
    frozen=dict(protocol_sha256=digest(root/"protocol.json"),offline_report_sha256=digest(root/"offline_report.json"),runner_sha256=digest(Path(__file__)),model=MODEL,authorized_usd=2,internal_ceiling_usd=1.4,max_calls=84,max_input=24000,max_output=8192,pricing_input_per_million=.3,pricing_output_per_million=1,temperature=0,scope="single examination, no training, no fallback, no application retry")
    preflight=root/"authorized_preflight.json"
    if not a.execute_authorized:
        if preflight.exists():require(json.loads(preflight.read_text())==frozen,"preflight mismatch")
        else:
            with preflight.open("x") as f:json.dump(frozen,f,indent=2)
        print("Frozen cases and 144 mock paths verified. No inference requests.",flush=True)
        return
    require(json.loads(preflight.read_text())==frozen,"preflight mismatch")
    require(bool(os.environ.get("TINKER_API_KEY")),"missing Tinker key")
    for n in ("budget.jsonl","actions.jsonl","results.jsonl","report.json"):
        require(not (root/n).exists(),"existing execution")
    with (root.parent/"TL-M001C-INKLING-SMALL-AUTHORIZATION.lock").open("x") as f:
        f.write(str(root)+"\n");f.flush();os.fsync(f.fileno())
    asyncio.run(run(root,cases))
if __name__=="__main__":main()
