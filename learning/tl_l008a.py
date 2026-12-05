"""Matched 2x2 diagnostic of L008 completion. No training or trade.
Compact condition is lossless JSON serialization plus a tabular pivot representation.
No labels passed to model. Same tasks, decoder, validator, history policy.
"""
import argparse,asyncio,json
from pathlib import Path
from datetime import datetime,timezone
from hashlib import sha256
from collections import Counter
from dataclasses import asdict
import tl_l008 as old
CONDITIONS=(("A",False,4096),("B",False,8192),("C",True,4096),("D",True,8192))
def pack(records):
    if not records:return dict(columns=[],rows=[])
    keys=list(records[0])
    assert all(set(x)==set(keys) for x in records)
    return dict(columns=keys,rows=[[x[k] for k in keys] for x in records])
def unpack(t):
    return [dict(zip(t["columns"],r)) for r in t["rows"]]
def compact(result,tool):
    if "evidence_id" not in result or tool=="retrieve_rules":return result
    out={}
    for m,f in result["result"].items():
        obs=f["observations"]
        if tool=="inspect_structure":
            obs=[dict(x,comparisons=pack(x["comparisons"])) for x in obs]
        out[m]=dict(closed_ends=f["closed_ends"],observations=pack(obs) if tool!="inspect_patterns" else obs)
    return dict(evidence_id=result["evidence_id"],result=out)
def expand(result,tool):
    if "evidence_id" not in result or tool=="retrieve_rules":return result
    out={}
    for m,f in result["result"].items():
        obs=unpack(f["observations"]) if tool!="inspect_patterns" else f["observations"]
        if tool=="inspect_structure":obs=[dict(x,comparisons=unpack(x["comparisons"])) for x in obs]
        out[m]=dict(closed_ends=f["closed_ends"],observations=obs)
    return dict(evidence_id=result["evidence_id"],result=out)
NOTE="\nSome tool observations use a table object: columns lists field names, rows lists records in matching column order. Nested comparisons use the same format. Empty rows mean no observations. These are lossless observations, not classifications."
def verify(prior):
    p=json.loads((prior/"protocol.json").read_text())
    assert p["model"]==old.FREE_MODEL and p["prompt"]==old.PROMPT and p["rules"]==old.RULES
    assert p["fixtures"]==[dict(id=n,bars=[asdict(x) for x in b],label=y) for n,b,y in old.fresh()]
    for n,h in p["code_sha256"].items():assert sha256(Path(__file__).with_name(n).read_bytes()).hexdigest()==h,n
    report=json.loads((prior/"report.json").read_text())
    assert report["episodes"]==8 and report["accepted"]==4
    actions=[json.loads(x) for x in (prior/"actions.jsonl").read_text().splitlines()]
    assert len(actions)==report["calls"]==44
    counts=Counter();sizes=Counter()
    for n,b,y in old.fresh():
        e=old.Env(b,b[-1].end)
        for t in old.TOOLS:
            res=e.step(dict(tool=t,args={}))
            packed=compact(res,t)
            assert expand(packed,t)==res,(n,t)
            sizes["original"]+=len(json.dumps(res))
            sizes["compact"]+=len(json.dumps(packed,separators=(",",":")))
            counts[t]+=1
    print(json.dumps(dict(lossless_checks=sum(counts.values()),serialized_characters=dict(sizes),historical_calls=len(actions),inference_calls=0),indent=2),flush=True)
    return {n:sha256((prior/n).read_bytes()).hexdigest() for n in ("protocol.json","report.json","actions.jsonl")}
async def run(root):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert old.FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(old.FREE_MODEL),get_tokenizer(old.FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=old.FREE_MODEL)
    rows=[]
    for i,(name,b,p) in enumerate(old.fresh()):
        # Rotate condition order by case; no adaptive tuning.
        for condition,compressed,limit in CONDITIONS[i%4:]+CONDITIONS[:i%4]:
            e=old.Env(b,b[-1].end)
            h=[dict(role="user",content=old.PROMPT+(NOTE if compressed else ""))]
            used=False;accepted=False;grounded=False;final=None;invalid=duplicate=aliases=cap=total=0;first=False
            for turn in range(8):
                old.append(root,"attempts.jsonl",dict(condition=condition,episode=name,turn=turn))
                res=await client.sample(prompt=renderer.build_generation_prompt(h),num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=limit,temperature=0.,stop=renderer.get_stop_sequences()))
                tokens=list(res.sequences[0].tokens);msg,term=renderer.parse_response(tokens);r,status=old.decode(msg,term)
                total+=len(tokens);cap+=len(tokens)>=limit;aliases+=status=="alias"
                if turn==0:first=status in ("parsed","alias")
                result=e.step(r);retry=r is None and old.recovery(status,used,e.calls)
                invalid+=r is None;duplicate+=result.get("error")=="duplicate"
                sent=compact(result,r["tool"]) if compressed and r else result
                old.append(root,"actions.jsonl",dict(condition=condition,episode=name,turn=turn,message=msg,termination=str(term),sampled_tokens=tokens,original_visible=old.visible(msg),request=r,parse_status=status,response=result,sent_response=sent,retry=retry))
                if result.get("final"):accepted=result["accepted"];grounded=result["grounded"];final=r["args"];break
                if r is None:
                    if not retry:break
                    used=True;h[-1]["content"]+="\nRejected response; no observation retrieved. Return one concise complete JSON command using inspect_ohlc, inspect_structure, inspect_patterns, retrieve_rules or submit_decision."
                else:
                    rendered=json.dumps(sent,separators=(",",":")) if compressed else json.dumps(sent)
                    h.extend([dict(role="assistant",content=json.dumps(r)),dict(role="user",content="Tool result: "+rendered+"\nEvidence IDs: "+json.dumps(list(e.ledger)))])
                h[-1]["content"]+="\nRemaining requests: "+str(8-e.calls)+("; submit_decision now." if e.calls==7 else "")
            row=dict(condition=condition,episode=name,context=p["context"],expected=p,decision=final,accepted=accepted,grounded=grounded,first=first,invalid=invalid,duplicate=duplicate,aliases=aliases,recovery=used,calls=e.calls,cap_hits=cap,sampled_tokens=total,rejected=final is not None and not accepted)
            rows.append(row);old.append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    report={}
    for c,_,_ in CONDITIONS:
        rr=[r for r in rows if r["condition"]==c]
        s={k:sum(r[k] for r in rr) for k in ("accepted","grounded","first","invalid","duplicate","aliases","recovery","calls","cap_hits","sampled_tokens","rejected")}
        s["active_accepted"]=sum(r["accepted"] for r in rr if r["context"]!="unresolved")
        s["strict_pass"]=s["accepted"]==s["grounded"]==s["first"]==8 and s["invalid"]==s["duplicate"]==s["rejected"]==0
        s["recovery_pass"]=s["accepted"]==s["grounded"]==8 and s["duplicate"]==s["rejected"]==0 and all(r["invalid"]<=1 for r in rr)
        report[c]=s
    (root/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--prior-run",required=True,type=Path);p.add_argument("--run-dir",type=Path);p.add_argument("--run-free",action="store_true");a=p.parse_args()
    prior=a.prior_run.expanduser().resolve();hashes=verify(prior)
    protocol=dict(prior=str(prior),prior_hashes=hashes,model=old.FREE_MODEL,conditions=[list(c) for c in CONDITIONS],note=NOTE,max_calls=256,max_sampled_tokens=1572864,temperature=0,scope="matched reused development cases; not independent qualification",code_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    if a.run_dir:
        root=a.run_dir.expanduser().resolve()
        assert root.parent==prior.parent and root.name.startswith("TL-L008A-")
        assert json.loads((root/"protocol.json").read_text())==protocol
    else:
        if a.run_free:p.error("Prepare offline first")
        root=prior.parent/datetime.now(timezone.utc).strftime("TL-L008A-%Y%m%dT%H%M%S%f")
        root.mkdir(exist_ok=False);(root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    print("Output:",root,flush=True)
    if not a.run_free:return
    for n in ("started.lock","attempts.jsonl","actions.jsonl","results.jsonl","report.json"):assert not (root/n).exists()
    with (root/"started.lock").open("x") as lock:lock.write("Single diagnostic.\n")
    asyncio.run(run(root))
if __name__=="__main__":main()
