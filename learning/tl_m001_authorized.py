"""Authorized single-model pilot. No training, no other model, no resume.
Local conservative token envelope, not a provider-enforced billing limit.
"""
import argparse,asyncio,json,time,os
from pathlib import Path
from hashlib import sha256
import tl_m001 as frozen
import tl_l008 as old
MODEL="thinkingmachines/Inkling-2-Small"
# Units are tenths of a micro-dollar; undiscounted rates.
# $1.00 internal ceiling leaves $0.50 of authorized headroom.
LIMIT=10_000_000
class Budget:
    def __init__(self,root):self.root=root;self.reserved=0;self.observed=0;self.calls=0
    def reserve(self,n,k,episode,turn):
        if type(n) is not int or not 0<n<=24000 or k!=8192:raise RuntimeError("Input/output envelope exceeded")
        cost=3*n+10*k
        if self.calls>=64 or self.reserved+cost>LIMIT:raise RuntimeError("Budget exhausted; no further requests")
        self.reserved+=cost;self.calls+=1
        self.write(dict(event="reserve",episode=episode,turn=turn,input_tokens=n,max_output=k,reserved=self.reserved,calls=self.calls))
    def record(self,n,k):
        self.observed+=3*n+10*k
        self.write(dict(event="returned",input_tokens=n,output_tokens=k,observed=self.observed,reserved=self.reserved))
    def write(self,row):
        with (self.root/"budget.jsonl").open("a") as f:
            f.write(json.dumps(row)+"\n");f.flush();os.fsync(f.fileno())
def test():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        b=Budget(Path(d))
        for i in range(64):b.reserve(24000,8192,"test",i)
        assert b.reserved==9850880 and b.calls==64
        for n,k in ((1,8192),(24001,8192),(1,8193)):
            try:b.reserve(n,k,"test",0)
            except RuntimeError:pass
            else:raise AssertionError("budget bypass")
        assert b.calls==64
        b=Budget(Path(d));b.reserved=LIMIT-1
        try:b.reserve(1,8192,"test",0)
        except RuntimeError:pass
        else:raise AssertionError("spend bypass")
    print("Offline budget tests passed; worst case $0.985088 before taxes/retries.")
async def run(root,model,budget):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert model==MODEL
    renderer=get_renderer(model_info.get_recommended_renderer_name(model),get_tokenizer(model))
    client=await tinker.ServiceClient().create_sampling_client(base_model=model)
    rows=[]
    for i,(name,b,p) in enumerate(old.fresh()):
        # Rotate condition order by case; no adaptive tuning.
        for condition,compressed,limit in ((model,False,8192),):
            e=old.Env(b,b[-1].end)
            h=[dict(role="user",content=old.PROMPT)]
            used=False;accepted=False;grounded=False;final=None;invalid=duplicate=aliases=cap=total=0;first=False;seconds=0
            for turn in range(8):
                prompt=renderer.build_generation_prompt(h)
                count=len(prompt.to_ints())
                budget.reserve(count,limit,name,turn)
                old.append(root,"attempts.jsonl",dict(condition=condition,episode=name,turn=turn,input_tokens=count))
                started=time.monotonic()
                res=await client.sample(prompt=prompt,num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=limit,temperature=0.,stop=renderer.get_stop_sequences()))
                elapsed=time.monotonic()-started;seconds+=elapsed
                tokens=list(res.sequences[0].tokens)
                if len(tokens)>limit:raise RuntimeError('Provider exceeded output limit')
                budget.record(count,len(tokens))
                msg,term=renderer.parse_response(tokens);r,status=old.decode(msg,term)
                total+=len(tokens);cap+=len(tokens)>=limit;aliases+=status=="alias"
                if turn==0:first=status in ("parsed","alias")
                result=e.step(r);retry=r is None and old.recovery(status,used,e.calls)
                invalid+=r is None;duplicate+=result.get("error")=="duplicate"
                sent=result
                old.append(root,"actions.jsonl",dict(condition=condition,episode=name,turn=turn,message=msg,termination=str(term),latency_seconds=elapsed,sampled_tokens=tokens,original_visible=old.visible(msg),request=r,parse_status=status,response=result,sent_response=sent,retry=retry))
                if result.get("final"):accepted=result["accepted"];grounded=result["grounded"];final=r["args"];break
                if r is None:
                    if not retry:break
                    used=True;h[-1]["content"]+="\nRejected response; no observation retrieved. Return one concise complete JSON command using inspect_ohlc, inspect_structure, inspect_patterns, retrieve_rules or submit_decision."
                else:
                    rendered=json.dumps(sent,separators=(",",":")) if compressed else json.dumps(sent)
                    h.extend([dict(role="assistant",content=json.dumps(r)),dict(role="user",content="Tool result: "+rendered+"\nEvidence IDs: "+json.dumps(list(e.ledger)))])
                h[-1]["content"]+="\nRemaining requests: "+str(8-e.calls)+("; submit_decision now." if e.calls==7 else "")
            row=dict(condition=condition,episode=name,context=p["context"],expected=p,decision=final,accepted=accepted,grounded=grounded,first=first,invalid=invalid,duplicate=duplicate,aliases=aliases,recovery=used,calls=e.calls,cap_hits=cap,sampled_tokens=total,latency_seconds=seconds,rejected=final is not None and not accepted)
            rows.append(row);old.append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    report={}
    for c in (model,):
        rr=[r for r in rows if r["condition"]==c]
        s={k:sum(r[k] for r in rr) for k in ("accepted","grounded","first","invalid","duplicate","aliases","recovery","calls","cap_hits","sampled_tokens","latency_seconds","rejected")}
        s["active_accepted"]=sum(r["accepted"] for r in rr if r["context"]!="unresolved")
        s["strict_pass"]=s["accepted"]==s["grounded"]==s["first"]==8 and s["invalid"]==s["duplicate"]==s["rejected"]==0
        s["recovery_pass"]=s["accepted"]==s["grounded"]==8 and s["duplicate"]==s["rejected"]==0 and all(r["invalid"]<=1 for r in rr)
        report[c]=s
    report['budget']=dict(reserved_usd=budget.reserved/1e7,observed_token_cost_usd=budget.observed/1e7,requests=budget.calls,provider_invoice_verified=False)
    (root/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--run-dir",required=True,type=Path)
    p.add_argument("--execute-authorized",action="store_true")
    a=p.parse_args();test()
    root=a.run_dir.expanduser().resolve()
    assert root.parent==Path.home()/"TradingLab-Training"/"experiments" and root.name.startswith("TL-M001-")
    protocol=json.loads((root/"protocol.json").read_text())
    assert MODEL in protocol["models"] and protocol["prompt"]==old.PROMPT and protocol["rules"]==old.RULES
    for n,h in protocol["code_sha256"].items():assert sha256(Path(__file__).with_name(n).read_bytes()).hexdigest()==h,n
    if not a.execute_authorized:return
    if os.environ.get("PYTHONOPTIMIZE"):raise RuntimeError("Optimization forbidden")
    if not os.environ.get("TINKER_API_KEY"):raise RuntimeError("Missing API key")
    # Global authorization lock, persists across directories and failed runs.
    lock=root.parent/"TL-M001-INKLING-SMALL-AUTHORIZATION.lock"
    for n in ("budget.jsonl","attempts.jsonl","actions.jsonl","results.jsonl","report.json"):
        if (root/n).exists():raise RuntimeError("Existing run; no retry")
    with lock.open("x") as f:
        f.write(str(root)+"\n");f.flush();os.fsync(f.fileno())
    (root/"execution_protocol.json").write_text(json.dumps(dict(model=MODEL,authorized_usd=1.5,internal_ceiling_usd=1.0,max_input=24000,max_output=8192,max_calls=64,code_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),indent=2))
    asyncio.run(run(root,MODEL,Budget(root)))
if __name__=="__main__":main()
