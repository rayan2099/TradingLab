"""M001F single-use authorized examination; offline preflight by default."""
import argparse,asyncio,json,os,tempfile
from pathlib import Path
from hashlib import sha256
from collections import Counter
import tl_m001f as f
import tl_m001e as mem
import tl_m001c_authorized as paid
import tl_l008 as old
from tl_l006a import Bar

LIMIT=8_000_000
MAX_CALLS=68
require=mem.require
def digest(p):return sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
class Budget:
    def __init__(self,root):
        self.root=root;self.reserved=0;self.observed=0;self.calls=0;self.pending=None
    def write(self,row):
        with (self.root/"budget.jsonl").open("a") as h:
            h.write(json.dumps(row)+"\n");h.flush();os.fsync(h.fileno())
    def reserve(self,n,k,episode,turn):
        require(self.pending is None,"unreconciled call")
        require(type(n) is int and 0<n<=24000 and k==8192,"token envelope")
        cost=3*n+10*k
        require(self.calls<MAX_CALLS and self.reserved+cost<=LIMIT,"spending ceiling")
        self.write(dict(event="reserve",episode=episode,turn=turn,input_tokens=n,max_output=k,reserved=self.reserved+cost,calls=self.calls+1))
        self.calls+=1;self.reserved+=cost;self.pending=n
    def record(self,n,k):
        require(self.pending==n and type(k) is int and 0<=k<=8192,"response envelope")
        self.observed+=3*n+10*k
        self.write(dict(event="returned",input_tokens=n,output_tokens=k,observed=self.observed,reserved=self.reserved))
        self.pending=None

def blocked(fn):
    try:fn()
    except RuntimeError:return
    raise RuntimeError("safeguard bypass")
def test():
    with tempfile.TemporaryDirectory() as d:
        b=Budget(Path(d))
        for n,k in ((0,8192),(24001,8192),(True,8192),(1,8193)):
            blocked(lambda:b.reserve(n,k,"test",0))
        b.reserve(100,8192,"test",0)
        blocked(lambda:b.reserve(100,8192,"test",1))
        blocked(lambda:b.record(101,1));blocked(lambda:b.record(100,8193))
        b.record(100,200)
        require(b.reserved==82220 and b.observed==2300,"accounting")
        blocked(lambda:b.record(100,200))
        b.calls=MAX_CALLS;blocked(lambda:b.reserve(1,8192,"test",0))
        b.calls=1;b.reserved=LIMIT-1;blocked(lambda:b.reserve(1,8192,"test",0))
    print("Offline spending safeguards passed.",flush=True)

def prepare(root):
    require(root.parent==Path.home()/"TradingLab-Training"/"experiments" and root.name.startswith("TL-M001F-"),"run path")
    p=read(root/"protocol.json");r=read(root/"report.json")
    require(p["model"]==paid.MODEL and p["paid_execution"] is False and p["max_input"]==24000 and p["max_output"]==8192 and p["temperature"]==0 and p["autonomous_max_calls_per_case"]==4,"protocol")
    require(r["offline_gate"] and r["inference_calls"]==0 and r["autonomous_paths"]==72 and r["mutation_rejections"]==132,"offline gate")
    for n,h in p["code_hashes"].items():
        require(Path(n).name==n and digest(Path(__file__).with_name(n))==h,"code changed: "+n)
    for n,h in p["source_hashes"].items():require(digest(Path(n))==h,"source changed")
    sources=[Path(n) for n in p["source_hashes"] if Path(n).name=="protocol.json"]
    require(len(sources)==1,"source protocol")
    cases=paid.load(sources[0].parent)
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    renderer=get_renderer(model_info.get_recommended_renderer_name(paid.MODEL),get_tokenizer(paid.MODEL))
    def tokens(h):return len(renderer.build_generation_prompt(h).to_ints())
    import itertools
    rows=[];keys=[];paths=[]
    for name,b,label in cases:
        for order in itertools.permutations(old.TOOLS[1:]):
            m=mem.Memory(b,b[-1].end);sizes=[tokens(m.prompt())]
            for t in order:m.step(dict(tool=t,args={}));sizes.append(tokens(m.prompt()))
            paths.append(dict(case=name,order=list(order),peak=max(sizes)))
        m=mem.Memory(b,b[-1].end)
        for t in old.TOOLS[1:]:m.step(dict(tool=t,args={}))
        pair=[(k,h,tokens(h)) for k,h in (("packed",m.prompt()),("plain",f.plain_prompt(m)))]
        eligible=all(n<=24000 for _,_,n in pair)
        for k,h,n in pair:rows.append(dict(case=name,representation=k,input_tokens=n,paired_eligible=eligible,messages=h))
        keys.append(dict(case=name,expected=dict(label,evidence_ids=list(m.store)),context=label["context"],paired_eligible=eligible))
    require(rows==read(root/"prompts.json") and keys==read(root/"answer_key.json") and paths==read(root/"paths.json"),"frozen artifact mismatch")
    peak=max(x["peak"] for x in paths);require(0<peak<=24000,"peak")
    eligible=[x for x in rows if x["paired_eligible"]]
    calls=48+len(eligible);cost=48*(3*peak+81920)+sum(3*x["input_tokens"]+81920 for x in eligible)
    require(calls==p["max_calls"] and calls<=MAX_CALLS and cost<=LIMIT and abs(cost/1e7-p["calculated_reservation_usd"])<1e-10,"budget mismatch")
    frozen=dict(model=paid.MODEL,authorized_usd=1,internal_ceiling_usd=.8,calculated_max_usd=cost/1e7,max_calls=calls,max_input=24000,max_output=8192,runner_sha256=digest(Path(__file__)),artifact_hashes={n:digest(root/n) for n in ("protocol.json","report.json","prompts.json","answer_key.json","paths.json")})
    return frozen,renderer,cases,eligible,peak

async def run(root,renderer,cases,eligible,peak):
    import tinker
    budget=Budget(root)
    client=await tinker.ServiceClient().create_sampling_client(base_model=paid.MODEL)
    rows=[]
    async def sample(h,case,arm,turn,ceiling):
        prompt=renderer.build_generation_prompt(h);n=len(prompt.to_ints())
        require(n<=ceiling,"preflight envelope drift")
        budget.reserve(n,8192,case+":"+arm,turn)
        res=await client.sample(prompt=prompt,num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=8192,temperature=0.,stop=renderer.get_stop_sequences()))
        require(len(res.sequences)==1,"sample count")
        tok=list(res.sequences[0].tokens);budget.record(n,len(tok))
        msg,term=renderer.parse_response(tok);req,status=old.decode(msg,term)
        old.append(root,"actions.jsonl",dict(case=case,arm=arm,turn=turn,input_tokens=n,sampled_tokens=tok,termination=str(term),request=req,parse_status=status,visible=old.visible(msg)))
        return req,status
    def save(row):
        rows.append(row);old.append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    # Counterbalance representation order; no response-dependent selection.
    for i,(name,b,label) in enumerate(cases):
        pair=[x for x in eligible if x["case"]==name]
        if i%2:pair.reverse()
        for x in pair:
            req,status=await sample(x["messages"],name,x["representation"],0,x["input_tokens"])
            m=mem.Memory(b,b[-1].end)
            for t in old.TOOLS[1:]:m.step(dict(tool=t,args={}))
            result=m.step(req) if req is not None and req["tool"]=="submit_decision" else {}
            save(dict(case=name,arm=x["representation"],accepted=bool(result.get("accepted")) and status=="parsed",grounded=bool(result.get("grounded")),status=status,decision=req,expected=label))
    for name,b,label in cases:
        m=mem.Memory(b,b[-1].end);result={};req=None;status="";invalid=duplicates=aliases=0
        for turn in range(4):
            req,status=await sample(m.prompt(),name,"autonomous",turn,peak)
            invalid+=req is None;aliases+=status=="alias"
            result=m.step(req)
            duplicates+=result.get("error")=="duplicate"
            if result.get("final") or "error" in result or status!="parsed":break
        save(dict(case=name,arm="autonomous",accepted=bool(result.get("accepted")) and invalid==duplicates==aliases==0,grounded=bool(result.get("grounded")),invalid=invalid,duplicate=duplicates,aliases=aliases,decision=req,expected=label,calls=turn+1))
    summary={}
    for arm in ("packed","plain","autonomous"):
        rr=[x for x in rows if x["arm"]==arm]
        summary[arm]=dict(cases=len(rr),accepted=sum(x["accepted"] for x in rr),grounded=sum(x["grounded"] for x in rr))
    summary["strict_pass"]=all(x["accepted"] and x["grounded"] for x in rows) and len(rows)==12+len(eligible)
    summary["budget"]=dict(reserved_usd=budget.reserved/1e7,estimated_usd=budget.observed/1e7,calls=budget.calls,invoice_verified=False)
    (root/"execution_report.json").write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--run-dir",type=Path,required=True);p.add_argument("--execute-authorized",action="store_true");a=p.parse_args()
    require(__debug__,"optimization forbidden");test()
    root=a.run_dir.expanduser().resolve();frozen,renderer,cases,eligible,peak=prepare(root)
    pre=root/"authorized_preflight.json"
    if not a.execute_authorized:
        if pre.exists():require(read(pre)==frozen,"preflight mismatch")
        else:
            with pre.open("x") as h:json.dump(frozen,h,indent=2)
        print(json.dumps(frozen,indent=2));print("OFFLINE PREFLIGHT PASSED; zero inference calls.",flush=True);return
    require(pre.exists() and read(pre)==frozen,"offline preflight required")
    require(bool(os.environ.get("TINKER_API_KEY")),"missing key")
    for n in ("budget.jsonl","actions.jsonl","results.jsonl","execution_report.json"):require(not (root/n).exists(),"existing execution")
    with (root.parent/"TL-M001F-INKLING-SMALL-AUTHORIZATION.lock").open("x") as h:
        h.write(str(root)+"\n");h.flush();os.fsync(h.fileno())
    asyncio.run(run(root,renderer,cases,eligible,peak))
if __name__=="__main__":main()
