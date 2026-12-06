"""TL-M001I: free-only projected-evidence screening; offline preflight mandatory."""
import argparse,asyncio,itertools,json,os
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from copy import deepcopy
import tl_m001h as h
import tl_m001c_authorized as prior
import tl_l008 as old
import tl_m001f as f

MODEL="thinkingmachines/Inkling-2-Mini:peft:65536:free"
MAX_CALLS=48
MAX_INPUT=24000
MAX_OUTPUT=8192
require=h.require
def free_only(model):
    require(model==MODEL,"paid or unknown model forbidden")
def check_envelope(n,k,calls):
    require(type(n) is int and 0<n<=MAX_INPUT and k==MAX_OUTPUT and n+k<=65536 and 0<=calls<MAX_CALLS,"request envelope")
def blocked(fn):
    try:fn()
    except RuntimeError:return
    raise RuntimeError("guard bypass")
def tests():
    free_only(MODEL)
    for model in ("thinkingmachines/Inkling-2-Mini","thinkingmachines/Inkling-2-Mini:peft:262144",prior.MODEL,""):
        blocked(lambda:free_only(model))
    for n,k,c in ((0,8192,0),(24001,8192,0),(True,8192,0),(1,8193,0),(1,8192,48)):
        blocked(lambda:check_envelope(n,k,c))
    check_envelope(24000,8192,47)

def prepare(source,projection):
    tests()
    cases=prior.load(source)
    require(projection.parent==source.parent and projection.name.startswith("TL-M001H-"),"projection path")
    p=h.read(projection/"protocol.json");r=h.read(projection/"report.json")
    require(p["code_sha256"]==f.digest(Path(h.__file__)) and p["paid_execution"] is False,"projection code drift")
    for n,d in p["source_hashes"].items():require(f.digest(Path(n))==d,"source changed")
    require(str(source/"protocol.json") in p["source_hashes"],"source mismatch")
    require(r["offline_gate"] and r["paths"]==72 and r["causal_checks"]==336 and r["mutation_rejections"]==132 and r["historical_response_replay"]==66 and r["inference_calls"]==0,"projection gate")
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    renderer=get_renderer(model_info.get_recommended_renderer_name(MODEL),get_tokenizer(MODEL))
    paths=[]
    for name,b,label in cases:
        for order in itertools.permutations(old.TOOLS[1:]):
            m=h.Projection(b,b[-1].end);sizes=[]
            for i,t in enumerate((*order,"submit_decision")):
                prompt=m.prompt();n=len(renderer.build_generation_prompt(prompt).to_ints());check_envelope(n,MAX_OUTPUT,i);sizes.append(n)
                req=dict(tool=t,args=dict(deepcopy(label),evidence_ids=list(m.store)) if t=="submit_decision" else {})
                req,status=old.decode(dict(content=json.dumps(req)),"stop_sequence")
                require(status=="parsed","decoder")
                response=m.step(req)
                require(response.get("accepted") is True if t=="submit_decision" else "evidence_id" in response,"mock failed")
            paths.append(dict(case=name,order=list(order),input_tokens=sizes))
    require(len(paths)==72 and len(cases)*4==MAX_CALLS,"coverage")
    peak=max(max(x["input_tokens"]) for x in paths)
    protocol=dict(model=MODEL,pricing_reference="https://tinker-docs.thinkingmachines.ai/changelog/",pricing_checked="2026-12-06",additional_spend_authorized=0,max_calls=MAX_CALLS,max_input=MAX_INPUT,max_output=MAX_OUTPUT,temperature=0,peak=peak,paths=paths,source=str(source),projection=str(projection),source_hashes={str(p):f.digest(p) for p in (source/"protocol.json",projection/"protocol.json",projection/"report.json",projection/"paths.json")},code_hashes={p.name:f.digest(p) for p in Path(__file__).parent.glob("tl_*.py")},scope="synthetic reused development fixtures; no paid fallback, training or trades")
    return cases,renderer,protocol

async def execute(root,cases,renderer,protocol):
    import tinker
    free_only(protocol["model"])
    # No training clients or checkpoint creation. No alternate model selection.
    client=await tinker.ServiceClient().create_sampling_client(base_model=MODEL)
    calls=0;counts=Counter();results=[];outputs=[]
    def append(name,row):
        with (root/name).open("a") as fp:
            fp.write(json.dumps(row,ensure_ascii=False)+"\n");fp.flush();os.fsync(fp.fileno())
    for name,b,label in cases:
        m=h.Projection(b,b[-1].end);accepted=grounded=False;req=None;result={};status=None
        for turn in range(4):
            prompt=renderer.build_generation_prompt(m.prompt());n=len(prompt.to_ints())
            check_envelope(n,MAX_OUTPUT,calls);require(n<=protocol["peak"],"preflight drift");free_only(protocol["model"])
            append("attempts.jsonl",dict(case=name,turn=turn,model=MODEL,input_tokens=n,max_output=MAX_OUTPUT));calls+=1
            res=await client.sample(prompt=prompt,num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=MAX_OUTPUT,temperature=0.,stop=renderer.get_stop_sequences()))
            require(len(res.sequences)==1,"sample count");tok=list(res.sequences[0].tokens);require(len(tok)<=MAX_OUTPUT,"output overflow")
            outputs.append(len(tok));msg,term=renderer.parse_response(tok);req,status=old.decode(msg,term)
            counts[status]+=1
            if len(tok)==MAX_OUTPUT:counts["output_ceiling"]+=1
            append("actions.jsonl",dict(case=name,turn=turn,input_tokens=n,sampled_tokens=tok,termination=str(term),parse_status=status,request=req,visible=old.visible(msg)))
            if status!="parsed":break
            result=m.step(req)
            if result.get("final") or "error" in result:
                accepted=bool(result.get("accepted"));grounded=bool(result.get("grounded"));break
        decision=req["args"] if req is not None and req["tool"]=="submit_decision" and status=="parsed" else None
        scores={k:decision is not None and decision.get(k)==label[k] for k in ("zones","patterns","context","action")}
        row=dict(case=name,accepted=accepted,grounded=grounded,calls=turn+1,status=status,field_correct=scores,decision=decision,expected=label)
        results.append(row);append("results.jsonl",row);print(json.dumps(row),flush=True)
    report=dict(model=MODEL,cases=len(results),accepted=sum(x["accepted"] for x in results),grounded=sum(x["grounded"] for x in results),field_correct={k:sum(x["field_correct"][k] for x in results) for k in ("zones","patterns","context","action")},calls=calls,parse_statuses=dict(counts),mean_output_tokens=sum(outputs)/len(outputs),max_output_tokens=max(outputs),strict_pass=all(x["accepted"] and x["grounded"] for x in results) and counts["parsed"]==calls and calls==MAX_CALLS,estimated_inference_usd=0,invoice_verified=False)
    (root/"execution_report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--prior-run",type=Path,required=True);p.add_argument("--projection-run",type=Path,required=True);p.add_argument("--run-dir",type=Path);p.add_argument("--run-free",action="store_true");a=p.parse_args()
    source=a.prior_run.expanduser().resolve();projection=a.projection_run.expanduser().resolve()
    cases,renderer,protocol=prepare(source,projection)
    if a.run_dir:
        root=a.run_dir.expanduser().resolve()
        require(root.parent==source.parent and root.name.startswith("TL-M001I-"),"run path")
        require(h.read(root/"protocol.json")==protocol,"preflight drift")
    else:
        require(not a.run_free,"offline preflight required")
        root=source.parent/datetime.now(timezone.utc).strftime("TL-M001I-%Y%m%dT%H%M%S%f");root.mkdir()
        (root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    print(json.dumps(dict(offline_gate=True,model=MODEL,paths=72,peak_input=protocol["peak"],max_calls=MAX_CALLS,spend_usd=0,inference_calls=0),indent=2));print("Output:",root,flush=True)
    if not a.run_free:return
    require(bool(os.environ.get("TINKER_API_KEY")),"missing API key")
    for n in ("attempts.jsonl","actions.jsonl","results.jsonl","execution_report.json"):require(not (root/n).exists(),"existing execution")
    with (root/"started.lock").open("x") as fp:fp.write(MODEL+"\n");fp.flush();os.fsync(fp.fileno())
    asyncio.run(execute(root,cases,renderer,protocol))
if __name__=="__main__":main()
