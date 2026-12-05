"""B.4 final simplified-rule historical development exam.
Offline preparation by default; fresh dates relative to B.2, not certified blind.
One recovery total per episode, same frozen decoder/controller and token budget.
"""
import argparse
import asyncio
import json
import hashlib
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from copy import deepcopy
from tl_l004b2_run import validate,sha
from tl_l004b2 import select,frames
from tl_l004b import read_csv,verify
from tl_l004b3 import recovery,audit,tests,LIMIT
from tl_l004a4 import PROMPT,START,decode,describe,next_history
from tl_l004a2 import Controller
from tl_l004a_final import signature
from tl_l003 import FREE_MODEL
from tl_l001 import append

def prepare(prior):
    old=validate(prior)
    tests(old[0]);audit(prior,old)
    oldmap=json.loads((prior/"source_mapping.json").read_text())
    excluded={s["date"] for s in oldmap}
    sessions=read_csv(prior/"full_session.csv")
    remaining={k:v for k,v in sessions.items() if k[0] not in excluded}
    cases,mapping,counts=select(remaining)
    if not cases:raise RuntimeError("Insufficient unused dates; no inference.")
    verify(cases)
    assert len({s["date"] for s in mapping})==12
    assert not excluded.intersection(s["date"] for s in mapping)
    assert len({signature(e) for e in cases})==12
    assert not {signature(e) for e in old}.intersection(signature(e) for e in cases)
    for e,s in zip(cases,mapping):
        for alias,symbol in s["symbols"].items():
            assert e["market"][alias]==frames(remaining[s["date"],symbol],s["actual_cutoff_minute"])
        e["id"]="b4_"+e["id"]
        s["id"]=e["id"]
    names=("tl_l004b4.py","tl_l004b3.py","tl_l004b2_run.py","tl_l004b2.py","tl_l004b.py","tl_l004a.py","tl_l004a2.py","tl_l004a3.py","tl_l004a4.py","tl_l004a_final.py","tl_l003.py","tl_l001.py")
    protocol=dict(scope="historical development only; new dates relative to B.2; provenance unverified",
        model=FREE_MODEL,prompt=PROMPT+START,max_requests=120,max_requests_per_episode=10,
        max_tokens=4096,temperature=0,max_total_recoveries_per_episode=1,
        recoverable_statuses=["empty","termination"],required_correct_grounded=12,
        required_candidate=8,required_no_candidate=4,allowed_false_candidates=0,
        prior=str(prior),prior_report_sha256=sha(prior/"report.json"),
        prior_actions_sha256=sha(prior/"actions.jsonl"),
        prior_preparation_sha256=sha(prior/"protocol.json"),
        excluded_dates=sorted(excluded),selection=counts,
        code_sha256={n:sha(Path(__file__).parent/n) for n in names})
    return cases,mapping,protocol

async def examine(root,cases):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=FREE_MODEL)
    rows=[];counts=Counter()
    for ep in cases:
        env=Controller(ep);h=[dict(role="user",content=PROMPT+START)]
        final=None;used=False;invalid=0;recovered=False;first=None;pending=False;fatal=False
        for turn in range(LIMIT):
            append(root,"attempts.jsonl",dict(episode=ep["id"],turn=turn))
            res=await client.sample(prompt=renderer.build_generation_prompt(h),num_samples=1,
                sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,stop=renderer.get_stop_sequences()))
            tokens=list(res.sequences[0].tokens)
            msg,term=renderer.parse_response(tokens)
            req,status=decode(msg,term,set(ep["market"]))
            if turn==0:first=status
            counts[status]+=1
            if pending:
                recovered=req is not None
                pending=False
            before=deepcopy(env.evidence) if req is None else None
            response=env.step(req)
            retry=False
            if req is None:
                invalid+=1
                assert env.evidence==before
                retry=recovery(h,env,status,used)
                if retry:used=True;pending=True
                else:fatal=True
            append(root,"actions.jsonl",dict(episode=ep["id"],turn=turn,message=msg,
                sampled_tokens=tokens,termination=str(term),parse_status=status,request=req,
                response=response,recovery_requested=retry,**describe(msg)))
            if response.get("final"):final=response;break
            if req is None:
                if not retry:break
                continue
            next_history(h,req,status,response,env)
        row=dict(episode=ep["id"],expected=ep["expected"],calls=env.calls,
            first_status=first,invalid=invalid,recovery_used=used,recovery_response_parsed=recovered,
            fatal=fatal,duplicates=env.duplicates,
            **(final or dict(correct=False,grounded=False,accepted=False)))
        rows.append(row);append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    report=dict(episodes=len(rows),calls=sum(r["calls"] for r in rows),statuses=dict(counts),
        correct_grounded=sum(r["correct"] and r["grounded"] and r["accepted"] for r in rows),
        candidate_correct=sum(bool(r["expected"]) and r["correct"] and r["grounded"] and r["accepted"] for r in rows),
        no_candidate_correct=sum(not r["expected"] and r["correct"] and r["grounded"] and r["accepted"] for r in rows),
        false_candidates=sum(r.get("verdict")=="candidate" and not r["correct"] for r in rows),
        first_turn_success=sum(r["first_status"]=="parsed" for r in rows),
        duplicates=sum(r["duplicates"] for r in rows),invalid=sum(r["invalid"] for r in rows),
        recovery_attempts=sum(r["recovery_used"] for r in rows),
        recovery_responses_parsed=sum(r["recovery_response_parsed"] for r in rows),
        recovery_episodes_correct=sum(r["recovery_used"] and r["correct"] and r["grounded"] and r["accepted"] for r in rows),
        scope="historical development transfer only; not blind certification or course mastery",
        reason_verification="not scored",provenance_verified=False)
    gate=(report["episodes"]==12 and report["correct_grounded"]==12 and report["candidate_correct"]==8 and report["no_candidate_correct"]==4 and report["false_candidates"]==0 and report["calls"]<=120 and all(r["calls"]<=10 and not r["fatal"] and r["invalid"]<=1 for r in rows))
    report["strict_pass"]=gate and report["invalid"]==0
    report["recovery_pass"]=gate
    report["live_recovery_exercised"]=report["recovery_attempts"]>0
    report["pass_gate"]=gate
    (root/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--prior-run",required=True,type=Path)
    p.add_argument("--run-dir",type=Path)
    p.add_argument("--run-free",action="store_true")
    a=p.parse_args()
    if a.run_free and not a.run_dir:p.error("Offline preparation required first")
    prior=a.prior_run.expanduser().resolve()
    base=(Path.home()/"TradingLab-Training/experiments").resolve()
    assert prior.parent==base and prior.name=="TL-L004B2-20261205T172226597291"
    cases,mapping,protocol=prepare(prior)
    fixture=json.dumps(cases,indent=2);source=json.dumps(mapping,indent=2)
    protocol["fixture_sha256"]=hashlib.sha256(fixture.encode()).hexdigest()
    protocol["mapping_sha256"]=hashlib.sha256(source.encode()).hexdigest()
    if a.run_dir:
        root=a.run_dir.expanduser().resolve()
        assert root.parent==base and root.name.startswith("TL-L004B4-")
        assert (root/"fixtures.json").read_text()==fixture
        assert (root/"source_mapping.json").read_text()==source
        assert json.loads((root/"protocol.json").read_text())==protocol
    else:
        root=base/datetime.now(timezone.utc).strftime("TL-L004B4-%Y%m%dT%H%M%S%f")
        root.mkdir(exist_ok=False)
        (root/"fixtures.json").write_text(fixture)
        (root/"source_mapping.json").write_text(source)
        (root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    print(json.dumps(protocol["selection"],indent=2))
    print("12 fresh dates relative to B.2; 8 positive, 4 negative. Output:",root,flush=True)
    if not a.run_free:print("OFFLINE ONLY; no inference.");return
    for n in ("started.lock","actions.jsonl","attempts.jsonl","results.jsonl","report.json"):
        assert not (root/n).exists(),"Already started; never rerun"
    with (root/"started.lock").open("x") as f:f.write("Single run.\n")
    asyncio.run(examine(root,cases))
if __name__=="__main__":main()
