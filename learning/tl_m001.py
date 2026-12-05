"""Matched model selection pilot. No paid execution enabled.
Offline preparation validates historical baseline and freezes candidate protocol.
"""
import argparse,asyncio,json,time
from pathlib import Path
from datetime import datetime,timezone
from hashlib import sha256
import tl_l008 as old
import tl_l008a as diagnostic
MODELS=("thinkingmachines/Inkling-2-Small","openai/gpt-oss-120b","Qwen/Qwen3.6-35B-A3B","moonshotai/Kimi-K2.6","deepseek-ai/DeepSeek-V4.1-Flash:peft:262144")
async def run(root,model):
    raise RuntimeError('Paid inference disabled pending explicit authorization and verified pricing')
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert model in MODELS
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
                old.append(root,"attempts.jsonl",dict(condition=condition,episode=name,turn=turn))
                started=time.monotonic()
                res=await client.sample(prompt=renderer.build_generation_prompt(h),num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=limit,temperature=0.,stop=renderer.get_stop_sequences()))
                elapsed=time.monotonic()-started;seconds+=elapsed
                tokens=list(res.sequences[0].tokens);msg,term=renderer.parse_response(tokens);r,status=old.decode(msg,term)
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
    (root/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--prior-run",required=True,type=Path)
    p.add_argument("--diagnostic-run",required=True,type=Path)
    a=p.parse_args()
    prior=a.prior_run.expanduser().resolve()
    diag=a.diagnostic_run.expanduser().resolve()
    assert diag.parent==prior.parent and diag.name.startswith("TL-L008A-")
    hashes=diagnostic.verify(prior)
    report=json.loads((diag/"report.json").read_text())
    assert set(report)==set("ABCD")
    assert all(not r["strict_pass"] for r in report.values())
    assert report["B"]["accepted"]==6
    protocol=dict(models=list(MODELS),prior_hashes=hashes,
      diagnostic_sha256=sha256((diag/"report.json").read_bytes()).hexdigest(),
      baseline=report["B"],prompt=old.PROMPT,rules=old.RULES,
      max_calls_per_model=64,max_sampled_tokens_per_model=524288,
      max_tokens=8192,temperature=0,scope="reused development cases; model screening only",
      strict_gate="8/8 accepted grounded; 8/8 first request; zero invalid duplicate rejected",
      billing="disabled; no inference CLI; requires separately reviewed authorization and cost envelope",
      code_sha256={n:sha256(Path(__file__).with_name(n).read_bytes()).hexdigest() for n in ("tl_m001.py","tl_l008a.py","tl_l008.py")})
    root=prior.parent/datetime.now(timezone.utc).strftime("TL-M001-%Y%m%dT%H%M%S%f")
    root.mkdir(exist_ok=False)
    (root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    print(json.dumps(dict(output=str(root),candidates=list(MODELS),baseline_accepted=6,scenarios_per_model=8,max_calls_per_model=64,inference_calls=0,paid_execution_enabled=False),indent=2))
if __name__=="__main__":main()
