"""L005D: fresh synthetic boundary cases, frozen condition B, no training.
Only the selected L005 competencies, not a whole-course exam.
"""
import argparse, asyncio, json, random
from collections import Counter
from copy import deepcopy
from pathlib import Path
from datetime import datetime,timezone
from tl_l005a import bar, context, Environment, oracle, fixtures
from tl_l005b import decode, step, sha, prepare, regression, TOOLS
from tl_l005c1 import CONDITIONS
from tl_l003 import FREE_MODEL
from tl_l001 import append

PROMPT=CONDITIONS["B"][0]
def fresh():
    # Explicit price paths and manually assigned labels, independent of oracle evaluation.
    rows=[
      ("01",[(50,54,48,49),(49,52,49,51),(51,52,46,47),(47,55,46,53)],"positive",5,False,"incomplete","monitor",False),
      ("02",[(80,86,77,78),(78,85,77,81),(81,83,74,76),(76,89,75,88)],"positive",5,False,"complete","investigate",False),
      ("03",[(30,34,28,29),(29,34,29,32),(32,33,27,30),(30,36,29,35)],"positive",5,False,"complete","investigate",False),
      ("04",[(120,128,115,117),(117,123,116,120),(120,122,112,114),(114,132,113,130)],"positive",15,False,"complete","investigate",False),
      ("05",[(40,46,38,39),(39,44,37,43),(43,44,36,37),(37,48,36,47)],"positive",5,False,"not_fakey","investigate",False),
      ("06",[(70,76,68,69),(69,74,69,73),(73,74,66,67),(67,78,66,76)],"positive",15,False,"incomplete","monitor",False),
      ("07",[(90,95,87,89),(89,93,88,92),(92,93,85,86),(86,97,85,96)],"positive",5,True,"complete","investigate",True),
      ("08",[(150,155,145,147),(147,153,146,151),(151,152,143,144),(144,158,143,157)],"unknown",5,False,"complete","investigate_context",False),
      ("09",[(60,65,57,59),(59,63,58,62),(62,63,55,58),(58,67,57,66)],"conflict",15,False,"complete","investigate_context",False),
      ("10",[(20,25,18,19),(19,24,19,23),(23,24,18,20),(20,27,19,26)],"positive",5,False,"incomplete","monitor",False),
      ("11",[(200,208,195,198),(198,206,196,204),(204,206,193,194),(196,212,195,210)],"positive",15,True,"complete","investigate",False),
      ("12",[(10,15,8,9),(9,16,9,12),(12,13,7,7),(7,17,6,16)],"positive",5,False,"not_fakey","investigate",False),
    ]
    cases=[];labels=[]
    for i,prices,state,frame,extra,s,a,c in rows:
        f=dict(id="D"+i,cutoff=20,bars=[bar(j,*v) for j,v in enumerate(prices,1)],context=context(state,frame),other_pattern=dict(name="bullish_body_engulfing",reference=["B3","B4"]) if extra else None)
        cases.append(f);labels.append(dict(id=f["id"],status=s,action=a,confluence=c))
    order=list(range(len(cases)));random.Random(50052).shuffle(order)
    return [cases[i] for i in order],[labels[i] for i in order]
def validate(cases,labels):
    assert len(cases)==len(labels)==12
    def shape(f):
        low=f["bars"][0]["l"];span=f["bars"][0]["h"]-low
        from fractions import Fraction
        return tuple(Fraction(b[k]-low,span) for b in f["bars"] for k in ("o","h","l","c"))
    old={shape(f) for f,*_ in fixtures()}
    assert len({shape(f) for f in cases})==12 and not old.intersection(shape(f) for f in cases)
    regression(cases)
    rejects=0
    for f,label in zip(cases,labels):
        assert label["id"]==f["id"]
        target={k:v for k,v in label.items() if k!="id"}
        assert oracle(f)==target,(f["id"],oracle(f),target)
        for mutation in ("forge","omit","duplicate","trade","status","action","confluence","future"):
            e=Environment(f)
            if mutation=="future":e.f["cutoff"]=15
            ids=[e.tool(t)["evidence_id"] for t in TOOLS]
            d=dict(target,evidence_ids=ids)
            if mutation=="forge":d["evidence_ids"][-1]="E99"
            elif mutation=="omit":d["evidence_ids"].pop()
            elif mutation=="duplicate":d["evidence_ids"].append(ids[0])
            elif mutation=="trade":d["action"]="enter"
            elif mutation=="status":d["status"]="incomplete" if d["status"]!="incomplete" else "complete"
            elif mutation=="action":d["action"]="monitor" if d["action"]!="monitor" else "investigate"
            elif mutation=="confluence":d["confluence"]=not d["confluence"]
            assert not e.judge(d),(f["id"],mutation)
            rejects+=1
    assert rejects==96
    print("Offline checks: 12 new normalized price shapes; 12 correct labels; 96 rejected mutations.",flush=True)
async def run(root,cases,labels):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=FREE_MODEL)
    rows=[];counts=Counter()
    for f,label in zip(cases,labels):
        e=Environment(f);h=[dict(role="user",content=PROMPT)]
        first=None;used=False;invalid=0;duplicate=0;final=None;accepted=False;fatal=False
        for turn in range(10):
            append(root,"attempts.jsonl",dict(episode=f["id"],turn=turn))
            res=await client.sample(prompt=renderer.build_generation_prompt(h),num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,stop=renderer.get_stop_sequences()))
            tokens=list(res.sequences[0].tokens);msg,term=renderer.parse_response(tokens)
            req,status=decode(msg,term);counts[status]+=1
            if turn==0:first=status
            before=deepcopy(e.ledger);result=step(e,req);assert e.calls==turn+1
            retry=False
            if req is None:
                invalid+=1;assert before==e.ledger
                retry=status in ("empty","termination") and not used and e.calls<10
                used=used or retry;fatal=not retry
            duplicate+=int(result.get("error","").startswith("already"))
            append(root,"actions.jsonl",dict(episode=f["id"],turn=turn,message=msg,termination=str(term),sampled_tokens=tokens,request=req,parse_status=status,response=result,retry=retry))
            if result.get("final"):final=req["args"];accepted=result["accepted"];break
            if req is None:
                if not retry:break
                h[-1]=dict(role="user",content=h[-1]["content"]+"\nRejected response. No tool executed. Return one concise complete JSON command. Remaining requests: "+str(10-e.calls))
            else:
                h.extend([dict(role="assistant",content=json.dumps(req)),dict(role="user",content="Tool result: "+json.dumps(result)+"\nEvidence IDs: "+json.dumps(list(e.ledger))+"\nRemaining requests: "+str(10-e.calls))])
            if e.calls==9:h[-1]["content"]+="; submit_decision now."
        d=final or {};ids=d.get("evidence_ids",[])
        grounded=len(ids)==len(set(ids)) and all(i in e.ledger for i in ids) and {e.ledger[i][0] for i in ids}==set(TOOLS)
        row=dict(episode=f["id"],expected=label,decision=final,accepted=accepted,grounded=grounded,calls=e.calls,first=first,invalid=invalid,duplicate=duplicate,recovery_used=used,fatal=fatal,**{k+"_correct":d.get(k)==label[k] for k in ("status","action","confluence")})
        rows.append(row);append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    report=dict(episodes=len(rows),calls=sum(r["calls"] for r in rows),statuses=dict(counts),first_turn_success=sum(r["first"]=="parsed" for r in rows),scope="fresh synthetic price paths, same rule family; stipulated context; not independent expert certification",
        **{k:sum(r[k] for r in rows) for k in ("accepted","grounded","status_correct","action_correct","confluence_correct","invalid","duplicate","recovery_used")})
    gate=report["accepted"]==12 and report["grounded"]==12 and report["calls"]<=120 and report["duplicate"]==0 and all(not r["fatal"] and r["invalid"]<=1 for r in rows)
    report.update(strict_pass=gate and report["invalid"]==0,recovery_pass=gate,pass_gate=gate and report["invalid"]==0)
    (root/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--prior-run",required=True,type=Path);p.add_argument("--pilot-run",required=True,type=Path);p.add_argument("--run-dir",type=Path);p.add_argument("--run-free",action="store_true");a=p.parse_args()
    prior=a.prior_run.expanduser().resolve();pilot=a.pilot_run.expanduser().resolve()
    prepare(prior)
    assert pilot.parent==prior.parent and pilot.name=="TL-L005C1-20261205T183610297209"
    b=json.loads((pilot/"report.json").read_text())["conditions"]["B"]
    assert b["strict_pilot_pass"] and b["accepted"]==3 and b["calls"]==b["parsed"]==15 and b["first_turn_success"]==3
    cases,labels=fresh();validate(cases,labels)
    fixture=json.dumps(cases,indent=2);gold=json.dumps(labels,indent=2)
    protocol=dict(model=FREE_MODEL,prompt=PROMPT,seed=50052,episodes=12,max_calls=120,max_per_episode=10,max_tokens=4096,temperature=0,max_recovery=1,strict_required=True,pilot_report_sha256=sha(pilot/"report.json"),code_sha256={n:sha(Path(__file__).with_name(n)) for n in ("tl_l005d.py","tl_l005c1.py","tl_l005b.py","tl_l005a.py","tl_l004a3.py","tl_l003.py","tl_l001.py")})
    if a.run_dir:
        root=a.run_dir.expanduser().resolve()
        assert root.parent==prior.parent and root.name.startswith("TL-L005D-")
        assert json.loads((root/"protocol.json").read_text())==protocol
        assert (root/"fixtures.json").read_text()==fixture and (root/"labels.json").read_text()==gold
    else:
        if a.run_free:p.error("Prepare offline first")
        root=prior.parent/datetime.now(timezone.utc).strftime("TL-L005D-%Y%m%dT%H%M%S%f")
        root.mkdir(exist_ok=False)
        (root/"protocol.json").write_text(json.dumps(protocol,indent=2))
        (root/"fixtures.json").write_text(fixture);(root/"labels.json").write_text(gold)
    print("Output:",root,flush=True)
    if not a.run_free:print("OFFLINE ONLY; no inference.");return
    for n in ("started.lock","attempts.jsonl","actions.jsonl","results.jsonl","report.json"):assert not (root/n).exists(),"Already started"
    with (root/"started.lock").open("x") as f:f.write("Single exam.\n")
    asyncio.run(run(root,cases,labels))
if __name__=="__main__":main()
