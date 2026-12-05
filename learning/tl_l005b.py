"""L005B first model-facing methodology development exam.
Frozen L005A fixtures; no training, sealed data, orders or paid fallback.
"""
import argparse, asyncio, json, hashlib, re
from pathlib import Path
from collections import Counter
from copy import deepcopy
from tl_l005a import Environment, fixtures, oracle, tests
from tl_l004a3 import visible
from tl_l003 import FREE_MODEL, unique_object
from tl_l001 import append

TOOLS=("inspect_ohlc","inspect_context","inspect_other_pattern","retrieve_rules")
FIELDS={"status","action","confluence","evidence_ids"}
PROMPT="""Investigate one synthetic closed-candle exercise using Abu Abdullah's selected methodology rules. Never trade.
Return exactly one JSON object with tool and args, no prose.
Available observation tools (empty args): inspect_ohlc, inspect_context, inspect_other_pattern, retrieve_rules.
Example: {"tool":"inspect_ohlc","args":{}}
Choose the order yourself. Collect all four observations before submitting; do not repeat tools.
Context is stipulated for this exercise, not an independently detected zone.
Classify the four-candle Fakey sequence only: status is complete, incomplete, or not_fakey (missing inside child).
Use action investigate_context if context is unknown or conflicting; otherwise monitor an incomplete Fakey, or investigate a complete or non-Fakey sequence (alternatives may exist).
Confluence means ONLY verified additional pattern supplied by inspect_other_pattern alongside a completed Fakey, not every possible overlapping pattern. For the supplied bullish body engulfing, verify a bearish reference body and bullish successor body covering it.
A positive zone alone never authorizes entry. No mandatory higher timeframe. No future bars.
Submit using {"tool":"submit_decision","args":{"status":"incomplete","action":"monitor","confluence":false,"evidence_ids":["E1","E2","E3","E4"]}}
The example is format only, not the answer. Use actual evidence IDs.
At most ten requests including failures. Reserve last request for final. Start now."""
def decode(msg,term):
    if str(getattr(term,"value",term)).lower().split(".")[-1]!="stop_sequence":return None,"termination"
    s=visible(msg)
    if not s or not s.strip():return None,"empty"
    s=s.strip()
    m=re.fullmatch(r"```(?:json)?[ \t]*\n(.*?)\n```",s,re.S)
    if m:s=m.group(1).strip()
    try:r=json.loads(s,object_pairs_hook=unique_object)
    except (ValueError,TypeError):return None,"invalid_json"
    if not isinstance(r,dict) or set(r)!={"tool","args"} or not isinstance(r["tool"],str) or not isinstance(r["args"],dict):return None,"invalid_command"
    t,a=r["tool"],r["args"]
    if t in TOOLS and not a:return r,"parsed"
    if t!="submit_decision" or set(a)!=FIELDS:return None,"invalid_command"
    if a["status"] not in ("complete","incomplete","not_fakey") or a["action"] not in ("investigate","monitor","investigate_context") or type(a["confluence"]) is not bool:return None,"invalid_final"
    if not isinstance(a["evidence_ids"],list) or not all(isinstance(i,str) and re.fullmatch(r"E(?:[1-9]|10)",i) for i in a["evidence_ids"]):return None,"invalid_final"
    return r,"parsed"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def prepare(root):
    report=json.loads((root/"report.json").read_text())
    assert tests()["rejected_mutations"]==72
    for k,v in {"positive_validator_cases":9,"rejected_mutations":72,"budget_test":"passed","inference_calls":0}.items():assert report[k]==v
    assert sha(root/"fixtures.json")==report["fixture_sha256"]=="7038b6335e136f644d21a47a68e94ee12966a2ee7b5b0758badc0c066f59cd75"
    assert sha(root/"labels.json")==report["labels_sha256"]=="2e5524947e065c752f83ee4212438e141caf5d8b3a56d1e1b60b56ed48d04a3a"
    assert sha(Path(__file__).with_name("tl_l005a.py"))==report["code_sha256"]
    cases=json.loads((root/"fixtures.json").read_text())
    labels=json.loads((root/"labels.json").read_text())
    assert cases==[f for f,*_ in fixtures()]
    assert labels==[dict(id=f["id"],**oracle(f)) for f in cases]
    return cases
def regression(cases):
    for f in cases:
        e=Environment(f)
        for t in TOOLS:
            r,status=decode({"content":json.dumps(dict(tool=t,args={}))},"stop_sequence")
            assert status=="parsed"
            e.tool(r["tool"])
        d=dict(oracle(f),evidence_ids=list(e.ledger))
        assert decode({"content":json.dumps(dict(tool="submit_decision",args=d))},"stop_sequence")[1]=="parsed"
        assert e.judge(d)
    for s in ('{"tool":"trade","args":{}}','{"tool":"inspect_ohlc","args":{"future":true}}','{"tool":"inspect_ohlc","tool":"inspect_context","args":{}}','{} {}'):
        assert decode({"content":s},"stop_sequence")[0] is None
    assert decode({"content":'{"tool":"inspect_ohlc","args":{}}'},"malformed")== (None,"termination")
    assert decode({"content":[{"type":"thinking","thinking":"hidden"}]},"stop_sequence")== (None,"empty")
def step(e,req):
    if req is None:
        e.calls+=1
        return {"error":"invalid response; no tool executed"}
    t=req["tool"]
    if t=="submit_decision":return {"final":True,"accepted":e.judge(req["args"])}
    if any(name==t for name,_ in e.ledger.values()):
        e.calls+=1
        return {"error":"already retrieved; use existing evidence"}
    return e.tool(t)
async def examine(root,cases):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=FREE_MODEL)
    rows=[];counts=Counter()
    for f in cases:
        e=Environment(f);h=[dict(role="user",content=PROMPT)]
        used=False;invalid=0;duplicate=0;final=None;accepted=False;fatal=False
        for turn in range(10):
            append(root,"attempts.jsonl",dict(episode=f["id"],turn=turn))
            res=await client.sample(prompt=renderer.build_generation_prompt(h),num_samples=1,
                sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,stop=renderer.get_stop_sequences()))
            tokens=list(res.sequences[0].tokens);msg,term=renderer.parse_response(tokens)
            req,status=decode(msg,term);counts[status]+=1
            before=deepcopy(e.ledger)
            result=step(e,req);assert e.calls==turn+1
            retry=False
            if req is None:
                invalid+=1;assert e.ledger==before
                retry=status in ("empty","termination") and not used and e.calls<10
                used=used or retry;fatal=not retry
            if result.get("error","").startswith("already"):duplicate+=1
            append(root,"actions.jsonl",dict(episode=f["id"],turn=turn,message=msg,
                termination=str(term),sampled_tokens=tokens,request=req,parse_status=status,response=result,retry=retry))
            if result.get("final"):
                final=req["args"];accepted=result["accepted"];break
            if req is None:
                if not retry:break
                h[-1]=dict(role="user",content=h[-1]["content"]+"\nRejected response. No tool executed. Return one concise complete JSON command. Remaining requests: "+str(10-e.calls))
            else:
                h.extend([dict(role="assistant",content=json.dumps(req)),dict(role="user",content="Tool result: "+json.dumps(result)+"\nEvidence IDs: "+json.dumps(list(e.ledger))+"\nRemaining requests: "+str(10-e.calls))])
            if e.calls==9:h[-1]["content"]+="; submit_decision now."
        target=oracle(f);d=final or {}
        ids=d.get("evidence_ids",[])
        grounded=len(ids)==len(set(ids)) and all(i in e.ledger for i in ids) and {e.ledger[i][0] for i in ids}==set(TOOLS)
        row=dict(episode=f["id"],expected=target,decision=final,accepted=accepted,grounded=grounded,calls=e.calls,invalid=invalid,duplicate=duplicate,recovery_used=used,fatal=fatal,
            status_correct=d.get("status")==target["status"],action_correct=d.get("action")==target["action"],confluence_correct=type(d.get("confluence")) is bool and d["confluence"]==target["confluence"])
        rows.append(row);append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    report=dict(episodes=len(rows),calls=sum(r["calls"] for r in rows),statuses=dict(counts),scope="controlled synthetic development; stipulated context; not independent expert labels",
        **{k:sum(r[k] for r in rows) for k in ("accepted","grounded","status_correct","action_correct","confluence_correct","invalid","duplicate","recovery_used")})
    gate=report["accepted"]==9 and report["grounded"]==9 and report["calls"]<=90 and report["duplicate"]==0 and all(not r["fatal"] and r["invalid"]<=1 for r in rows)
    report.update(strict_pass=gate and report["invalid"]==0,recovery_pass=gate,pass_gate=gate)
    (root/"model_report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--run-dir",required=True,type=Path);p.add_argument("--run-free",action="store_true");a=p.parse_args()
    root=a.run_dir.expanduser().resolve()
    assert root.parent==(Path.home()/"TradingLab-Training/experiments").resolve() and root.name=="TL-L005A-20261205T182050714718"
    cases=prepare(root);regression(cases)
    protocol=dict(model=FREE_MODEL,prompt=PROMPT,episodes=9,max_calls=90,max_per_episode=10,max_tokens=4096,temperature=0,max_recovery=1,required_accepted=9,required_grounded=9,allowed_duplicates=0,fixture_sha256=sha(root/"fixtures.json"),labels_sha256=sha(root/"labels.json"),code_sha256={n:sha(Path(__file__).with_name(n)) for n in ("tl_l005a.py","tl_l005b.py","tl_l004a3.py","tl_l003.py","tl_l001.py")})
    path=root/"model_protocol.json"
    if path.exists():assert json.loads(path.read_text())==protocol
    else:
        if a.run_free:raise RuntimeError("Run offline preparation first")
        path.write_text(json.dumps(protocol,indent=2))
    print("Offline protocol and regression checks passed; 9 cases; max 90 requests.",flush=True)
    if not a.run_free:return
    for n in ("model_started.lock","actions.jsonl","attempts.jsonl","results.jsonl","model_report.json"):assert not (root/n).exists(),"Already started"
    with (root/"model_started.lock").open("x") as f:f.write("Single development exam.\n")
    asyncio.run(examine(root,cases))
if __name__=="__main__":main()
