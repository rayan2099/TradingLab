"""A.4 diagnostic: no training, no trading, no paid fallback.
Offline audit first; optional 3-episode development pilot, max 30 samples.
"""
import argparse
import asyncio
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tl_l004a3 import PROMPT, decode, visible, tests, replay
from tl_l004a2 import Controller, scenarios, self_test
from tl_l003 import FREE_MODEL
from tl_l001 import append

START = "\nEnvironment ready. Cutoff minute 55. Begin investigation now. Return one nonempty JSON tool request."
RECOVERY = "No executable request was received. No tool ran and no evidence was created. Return exactly one complete JSON object with tool and args."

def describe(msg):
    c=msg.get("content") if isinstance(msg,dict) else None
    return dict(content_type=type(c).__name__,block_types=[b.get("type","unknown") for b in c if isinstance(b,dict)] if isinstance(c,list) else [],
                visible_chars=len(visible(msg) or ""))

def audit(path):
    rows=[json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    assert len(rows)==17 and len({(r["episode"],r["turn"]) for r in rows})==17
    failures=[]
    for r in rows:
        req,status=decode(r["message"],r["termination"])
        assert status==r["parse_status"]
        if status!="parsed":
            failures.append(dict(episode=r["episode"],turn=r["turn"],status=status,
                termination=r["termination"],**describe(r["message"])))
    assert len(failures)==3 and all(r["turn"]==0 and r["status"]=="empty" for r in failures)
    print(json.dumps(dict(audit=failures,token_history_available=False),indent=2))
    return failures

def next_history(history,req,status,response,env):
    if status=="empty":
        # Do not replay an empty assistant message or invent a tool action.
        # Extend the last user message with an explicit recovery instruction.
        assert history[-1]["role"]=="user"
        history[-1]=dict(role="user",content=history[-1]["content"]+"\n"+RECOVERY+
                         "\nRemaining requests: "+str(10-env.calls))
    else:
        history.extend([dict(role="assistant",content=json.dumps(req) if req is not None else "Invalid request."),
            dict(role="user",content="Tool result: "+json.dumps(response)+
                 "\nEvidence ledger: "+json.dumps(env.ledger())+
                 "\nRemaining requests: "+str(10-env.calls)+
                 ("; submit_decision now." if env.calls==9 else ""))])

def offline_tests():
    tests(); self_test(scenarios())
    ep=scenarios()[0];env=Controller(ep)
    h=[dict(role="user",content=PROMPT+START)]
    req,status=decode({"content":[{"type":"thinking","thinking":"internal"}]},"stop_sequence")
    assert req is None and status=="empty"
    response=env.step(req);next_history(h,req,status,response,env)
    assert env.calls==1 and not env.evidence and len(h)==1 and RECOVERY in h[0]["content"]
    req,status=decode({"content":'{"tool":"scan_market","args":{}}'},"stop_sequence")
    response=env.step(req);next_history(h,req,status,response,env)
    assert env.calls==2 and len(env.evidence)==1 and len(h)==3
    assert h[1]["content"]==json.dumps(req)
    print("Initialization and recovery tests passed; no invented evidence; requests charged to budget.")

async def pilot(root):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=FREE_MODEL)
    rows=[];counts=Counter()
    for ep in scenarios()[:3]:
        env=Controller(ep);h=[dict(role="user",content=PROMPT+START)]
        final=None;empties=0;invalid=0;first=None
        for turn in range(10):
            append(root,"attempts.jsonl",dict(episode=ep["id"],turn=turn))
            result=await client.sample(prompt=renderer.build_generation_prompt(h),num_samples=1,
                sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,stop=renderer.get_stop_sequences()))
            tokens=list(result.sequences[0].tokens)
            msg,term=renderer.parse_response(tokens)
            req,status=decode(msg,term,set(ep["market"]))
            if turn==0:first=status
            counts[status]+=1
            empties+=status=="empty";invalid+=req is None and status!="empty"
            response=env.step(req)
            append(root,"actions.jsonl",dict(episode=ep["id"],turn=turn,message=msg,
                sampled_tokens=tokens,termination=str(term),parse_status=status,request=req,
                response=response,**describe(msg)))
            if response.get("final"):final=response;break
            # At most one empty recovery per episode; other invalid output stops.
            if empties>1 or invalid:break
            next_history(h,req,status,response,env)
        row=dict(episode=ep["id"],calls=env.calls,first_status=first,empty=empties,other_invalid=invalid,
            **(final or dict(correct=False,grounded=False,accepted=False)))
        rows.append(row);append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
        if not(row["correct"] and row["grounded"]):break
    report=dict(episodes=len(rows),calls=sum(r["calls"] for r in rows),statuses=dict(counts),
        first_turn_success=sum(r["first_status"]=="parsed" for r in rows),
        correct_grounded=sum(r["correct"] and r["grounded"] for r in rows),
        empty=sum(r["empty"] for r in rows),other_invalid=sum(r["other_invalid"] for r in rows))
    report["strict_pass"]=len(rows)==3 and report["correct_grounded"]==3 and report["empty"]==0 and report["other_invalid"]==0
    report["recovery_pass"]=len(rows)==3 and report["correct_grounded"]==3 and report["other_invalid"]==0 and all(r["empty"]<=1 for r in rows)
    (root/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

def main():
    p=argparse.ArgumentParser();p.add_argument("--audit",type=Path,required=True)
    p.add_argument("--replay",type=Path,required=True);p.add_argument("--pilot-free",action="store_true")
    a=p.parse_args();offline_tests();replay(a.replay);audit(a.audit)
    if not a.pilot_free:print("Offline only; no Tinker calls.");return
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L004A4-pilot-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    (root/"protocol.json").write_text(json.dumps(dict(model=FREE_MODEL,prompt=PROMPT+START,max_requests=30,max_empty_recoveries_per_episode=1,seed=640042),indent=2))
    print("Output:",root,flush=True);asyncio.run(pilot(root))
if __name__=="__main__":main()
