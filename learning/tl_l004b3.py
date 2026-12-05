"""B.3: bounded communication recovery. Offline regression only by default.
No changes to the A.4 decoder, controller, qualification rules or original logs.
"""
import argparse
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tl_l004a4 import decode,describe,next_history,offline_tests,PROMPT,START
from tl_l004a2 import Controller
from tl_l004b2_run import validate

LIMIT=10
RECOVERABLE={"empty","termination"}

def recovery(history,env,status,used):
    """Called only AFTER env.step(None) charges the failed request."""
    if status not in RECOVERABLE or used or env.calls>=LIMIT:
        return False
    assert history[-1]["role"]=="user"
    history[-1]=dict(role="user",content=history[-1]["content"]+
        "\nThe preceding response was rejected. No tool executed; no evidence was added. "
        "Return exactly one complete JSON object with tool and args. "
        "Use the existing evidence only. Keep the response concise. "
        "\nRemaining requests: "+str(LIMIT-env.calls)+
        ("; submit_decision now, abstain if insufficient evidence." if env.calls==LIMIT-1 else ""))
    return True

def audit(root,cases):
    rows=[json.loads(l) for l in (root/"actions.jsonl").read_text().splitlines() if l.strip()]
    assert len(rows)==81 and len({(r["episode"],r["turn"]) for r in rows})==81
    by_id={e["id"]:e for e in cases}
    envs={}; histories={};counts=Counter();failures=[]
    for row in rows:
        eid=row["episode"];ep=by_id[eid]
        if eid not in envs:
            envs[eid]=Controller(ep)
            histories[eid]=[dict(role="user",content=PROMPT+START)]
        env=envs[eid];h=histories[eid]
        assert row["turn"]==env.calls
        req,status=decode(row["message"],row["termination"],set(ep["market"]))
        assert status==row["parse_status"] and req==row["request"]
        before=deepcopy(env.evidence)
        response=env.step(req)
        assert json.loads(json.dumps(response))==row["response"]
        counts[status]+=1
        if status=="termination":
            assert req is None and env.evidence==before
            assert recovery(h,env,status,False)
            assert not recovery(h,env,status,True)
            assert env.evidence==before and len(h)%2==1
            failures.append(dict(episode=eid,turn=row["turn"],tokens=len(row["sampled_tokens"]),**describe(row["message"])))
        elif not response.get("final"):
            next_history(h,req,status,response,env)
    assert len(envs)==12 and counts=={"parsed":79,"termination":2}
    assert {f["episode"] for f in failures}=={"roll_003718","roll_032246"}
    return dict(replayed=len(rows),unchanged_valid_requests=79,rejected_malformed=2,
        recovery_paths_verified=2,failures=failures,live_recovery_verified=False)

def tests(ep):
    env=Controller(ep);h=[dict(role="user",content=PROMPT+START)]
    r=env.step(dict(tool="retrieve_knowledge",args={}))
    next_history(h,dict(tool="retrieve_knowledge",args={}),"parsed",r,env)
    old=deepcopy(env.evidence)
    for message in ({"content":'{"tool":"scan_market","args":{}}'},{"content":"incomplete"}):
        assert decode(message,"malformed",set(ep["market"]))==(None,"termination")
    env.step(None)
    assert recovery(h,env,"termination",False)
    assert env.evidence==old and env.calls==2
    assert not recovery(h,env,"termination",True)
    assert not recovery(h,env,"empty",True)
    assert not recovery(h,env,"invalid_command",False)
    assert not recovery(h,env,"unknown_tool_or_args",False)
    assert env.evidence==old
    req,status=decode({"content":'{"tool":"scan_market","args":{}}'},"stop_sequence",set(ep["market"]))
    r=env.step(req);next_history(h,req,status,r,env)
    assert env.calls==3 and len(env.evidence)==2
    # Charge failed responses against budget, including the final slot.
    e=Controller(ep);history=[dict(role="user",content=PROMPT+START)]
    for _ in range(9):e.step(None)
    assert recovery(history,e,"termination",False)
    assert "submit_decision now" in history[-1]["content"]
    e.step(None)
    assert not recovery(history,e,"termination",False)
    assert e.calls==10 and not e.evidence
    print("Recovery regression checks passed: evidence preserved, no malformed execution, shared one-retry limit, final-slot protection.")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--prior-run",required=True,type=Path)
    a=ap.parse_args()
    root=a.prior_run.expanduser().resolve()
    cases=validate(root)
    tests(cases[0])
    report=audit(root,cases)
    print(json.dumps(report,indent=2))
    print("OFFLINE ONLY. Original B.2 failure stands. No inference or training.")
if __name__=="__main__":main()
