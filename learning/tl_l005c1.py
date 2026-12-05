"""Matched 2x2 communication development pilot. No paid fallback.
Reuses three known L005A cases; not a fresh competency exam.
"""
import argparse, asyncio, json, re, random
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tl_l005b import PROMPT, TOOLS, decode, prepare, regression, step, sha
from tl_l005a import Environment, oracle
from tl_l004a3 import visible
from tl_l003 import FREE_MODEL
from tl_l001 import append

START="\nEnvironment ready. Begin investigation now. Return one nonempty executable request."
COMPACT=PROMPT.replace("Return exactly one JSON object with tool and args, no prose.","Return exactly one command line, no prose.").replace('Example: {"tool":"inspect_ohlc","args":{}}',"Example: INSPECT_OHLC").replace('Submit using {"tool":"submit_decision","args":{"status":"incomplete","action":"monitor","confluence":false,"evidence_ids":["E1","E2","E3","E4"]}}',"Submit using FINAL incomplete monitor false E1 E2 E3 E4")
CONDITIONS={"A":(PROMPT,False),"B":(PROMPT+START,False),"C":(COMPACT,True),"D":(COMPACT+START,True)}
def parse(msg,term,compact):
    if not compact:return decode(msg,term)
    if str(getattr(term,"value",term)).lower().split(".")[-1]!="stop_sequence":return None,"termination"
    s=visible(msg)
    if not s or not s.strip():return None,"empty"
    s=s.strip()
    for t in TOOLS:
        if s==t.upper():return dict(tool=t,args={}),"parsed"
    m=re.fullmatch(r"FINAL (complete|incomplete|not_fakey) (investigate|monitor|investigate_context) (true|false) (E(?:[1-9]|10)(?: E(?:[1-9]|10)){3})",s)
    if not m:return None,"invalid_command"
    status,action,conf,ids=m.groups()
    return dict(tool="submit_decision",args=dict(status=status,action=action,confluence=conf=="true",evidence_ids=ids.split())),"parsed"
def encode(req,compact):
    if not compact:return json.dumps(req)
    if req["tool"] in TOOLS:return req["tool"].upper()
    d=req["args"]
    return "FINAL "+" ".join([d["status"],d["action"],str(d["confluence"]).lower(),*d["evidence_ids"]])
def offline(cases):
    regression(cases)
    for f in cases:
        for _,compact in CONDITIONS.values():
            e=Environment(f)
            for t in TOOLS:
                req=dict(tool=t,args={})
                assert parse({"content":encode(req,compact)},"stop_sequence",compact)==(req,"parsed")
                step(e,req)
            req=dict(tool="submit_decision",args=dict(oracle(f),evidence_ids=list(e.ledger)))
            assert parse({"content":encode(req,compact)},"stop_sequence",compact)==(req,"parsed")
            assert step(e,req)["accepted"]
    for s in ("TRADE","INSPECT_OHLC now","INSPECT_OHLC\nINSPECT_CONTEXT","FINAL complete investigate true E1 E2 E3 E99"):
        assert parse({"content":s},"stop_sequence",True)[0] is None
    assert parse({"content":"INSPECT_OHLC"},"malformed",True)==(None,"termination")
    assert parse({"content":[{"type":"thinking","thinking":"test"}]},"stop_sequence",True)==(None,"empty")
async def run(root,cases):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=FREE_MODEL)
    jobs=[(c,f) for c in CONDITIONS for f in cases]
    random.Random(50051).shuffle(jobs)
    rows=[]
    for c,f in jobs:
        prompt,compact=CONDITIONS[c];e=Environment(f)
        h=[dict(role="user",content=prompt)]
        counts=Counter();accepted=False;first=None;used=False;duplicate=0
        for turn in range(10):
            append(root,"attempts.jsonl",dict(condition=c,episode=f["id"],turn=turn))
            res=await client.sample(prompt=renderer.build_generation_prompt(h),num_samples=1,
                sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,stop=renderer.get_stop_sequences()))
            tokens=list(res.sequences[0].tokens);msg,term=renderer.parse_response(tokens)
            req,status=parse(msg,term,compact);counts[status]+=1
            if turn==0:first=status
            before=deepcopy(e.ledger);result=step(e,req);assert e.calls==turn+1
            retry=False
            if req is None:
                assert before==e.ledger
                retry=status in ("empty","termination") and not used and e.calls<10
                used=used or retry
            duplicate+=int(result.get("error","").startswith("already"))
            append(root,"actions.jsonl",dict(condition=c,episode=f["id"],turn=turn,message=msg,termination=str(term),sampled_tokens=tokens,request=req,parse_status=status,response=result,retry=retry))
            if result.get("final"):accepted=result["accepted"];break
            if req is None:
                if not retry:break
                h[-1]=dict(role="user",content=h[-1]["content"]+"\nRejected response. No tool executed. Return one concise complete "+("command line" if compact else "JSON command")+". Remaining requests: "+str(10-e.calls))
            else:
                h.extend([dict(role="assistant",content=encode(req,compact)),dict(role="user",content="Tool result: "+json.dumps(result)+"\nEvidence IDs: "+json.dumps(list(e.ledger))+"\nRemaining requests: "+str(10-e.calls))])
            if e.calls==9:h[-1]["content"]+="; "+("FINAL" if compact else "submit_decision")+" now."
        row=dict(condition=c,episode=f["id"],calls=e.calls,first=first,counts=dict(counts),accepted=accepted,duplicate=duplicate,recovery_used=used)
        rows.append(row);append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    report={}
    for c in CONDITIONS:
        group=[r for r in rows if r["condition"]==c]
        n=sum(r["calls"] for r in group);parsed=sum(r["counts"].get("parsed",0) for r in group)
        d=dict(episodes=len(group),calls=n,parsed=parsed,first_turn_success=sum(r["first"]=="parsed" for r in group),accepted=sum(r["accepted"] for r in group),duplicates=sum(r["duplicate"] for r in group))
        d["strict_pilot_pass"]=d["episodes"]==3 and d["accepted"]==3 and d["first_turn_success"]==3 and n==parsed and d["duplicates"]==0
        report[c]=d
    output=dict(scope="matched reused development cases; identical startup within each condition; not independent certification",conditions=report,total_calls=sum(r["calls"] for r in rows))
    assert output["total_calls"]<=120
    (root/"report.json").write_text(json.dumps(output,indent=2));print(json.dumps(output,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--prior-run",required=True,type=Path);p.add_argument("--run-dir",type=Path);p.add_argument("--run-free",action="store_true");a=p.parse_args()
    prior=a.prior_run.expanduser().resolve()
    cases=[f for f in prepare(prior) if f["id"] in ("G03","G06","G07")]
    assert len(cases)==3
    offline(cases)
    protocol=dict(model=FREE_MODEL,conditions={c:dict(prompt=v[0],compact=v[1]) for c,v in CONDITIONS.items()},cases=[f["id"] for f in cases],seed=50051,max_calls=120,max_per_episode=10,max_tokens=4096,temperature=0,max_recovery=1,code_sha256={n:sha(Path(__file__).with_name(n)) for n in ("tl_l005c1.py","tl_l005b.py","tl_l005a.py","tl_l004a3.py","tl_l003.py","tl_l001.py")},fixtures_sha256=sha(prior/"fixtures.json"))
    base=prior.parent
    if a.run_dir:
        root=a.run_dir.expanduser().resolve()
        assert root.parent==base and root.name.startswith("TL-L005C1-")
        assert json.loads((root/"protocol.json").read_text())==protocol
    else:
        if a.run_free:p.error("Prepare offline first")
        root=base/datetime.now(timezone.utc).strftime("TL-L005C1-%Y%m%dT%H%M%S%f")
        root.mkdir(exist_ok=False);(root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    print("Offline regression passed. Output:",root,flush=True)
    if not a.run_free:return
    for n in ("started.lock","attempts.jsonl","actions.jsonl","results.jsonl","report.json"):assert not (root/n).exists(),"Already started"
    with (root/"started.lock").open("x") as f:f.write("Single pilot.\n")
    asyncio.run(run(root,cases))
if __name__=="__main__":main()
