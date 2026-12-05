"""L008: bounded integrated context/pattern investigation; no trade permissions.
Synthetic development exam; limited course coverage and provisional zone policy.
"""
import argparse,asyncio,json
from collections import Counter
from datetime import datetime,timezone
from dataclasses import asdict
from pathlib import Path
from hashlib import sha256
from tl_l007_integrated import aggregate,primitives,tests_integrated
from tl_l007a import inspect,assess,bars,closed
from tl_l006b1 import recovery,replay
from tl_l004a3 import visible
from tl_l003 import FREE_MODEL,unique_object
from tl_l001 import append
TOOLS=("inspect_ohlc","inspect_structure","inspect_patterns","retrieve_rules")
FRAMES=("5","15")
FAMILIES=("broken_high_buyers","broken_low_sellers","prior_high_sellers","prior_low_buyers")
PATTERNS=("bullish_fakey","bullish_body_engulfing","bearish_body_engulfing")
RULES="""Limited development scope. Prior highs are potential seller areas and prior lows buyer areas. A broken high can become a buyer area and a broken low a seller area. Provisional structural policy: strict one-neighbor confirmed pivot, full pivot candle range. Original zones require later full departure away from range then return; closing break beyond pivot extreme ends the original zone. Broken zones require closing break beyond pivot extreme, later full candle beyond it then return; any later close beyond opposite range boundary invalidates the broken sequence. No revival. Current contact uses latest CLOSED candle of each frame. For this exercise each frame is evaluated separately; no mandatory higher frame. Context is conflict if any buyer and any seller zones qualify across frames, positive if only buyers, negative if only sellers, unresolved if neither. If either frame has fewer than four closed candles, classify its available observations normally; missing broader evidence is NOT positive. Patterns: only latest two closed consecutive candles for body engulfing (opposite colored bodies, second body covers first inclusively); only latest four consecutive candles for bullish Fakey (inside child including equality, third low strictly below mother low, fourth close strictly above mother high). Pattern completion is not entry. Development actions: conflict -> investigate_conflict; positive plus bullish pattern on either frame -> investigate_bullish_setup; negative plus bearish pattern -> investigate_bearish_setup; otherwise monitor. No trading; no probability claims. These action conventions are experimental, not comprehensive course rules."""
PROMPT="""Investigate closed-candle market evidence on 5 and 15 minute frames. Return one JSON object with tool and args, no prose. Tools inspect_ohlc, inspect_structure, inspect_patterns, retrieve_rules each take empty args; collect all four once, order of your choice. Example: {"tool":"inspect_ohlc","args":{}}. Submit with submit_decision and args containing zones (object keyed by "5" and "15", each containing broken_high_buyers, broken_low_sellers, prior_high_sellers, prior_low_buyers as sorted lists of pivot end minutes), patterns (object keyed by "5" and "15", each a sorted list of completed pattern names from bullish_fakey, bullish_body_engulfing, bearish_body_engulfing), context (positive, negative, conflict, unresolved), action (investigate_conflict, investigate_bullish_setup, investigate_bearish_setup, monitor), evidence_ids (four actual IDs). Report all qualifying observations. No trades. Eight requests maximum. Reserve last request for submit_decision.
Environment ready. Begin investigation now. Return one nonempty executable request."""
def frame_data(b,cut,m):
    v=closed(b,cut)
    # Fail closed on gaps: this exam uses one contiguous session from minute five.
    if [q.end for q in v]!=list(range(5,cut+1,5)):raise ValueError("incomplete base series")
    return aggregate(v,cut,m)
def pattern_names(v,cut):
    found=[]
    for r in primitives(v,cut):
        if r["kind"]=="body_relationship":
            if r["second_body_covers_first"] and r["first_bearish"] and r["second_bullish"]:found.append("bullish_body_engulfing")
            if r["second_body_covers_first"] and r["first_bullish"] and r["second_bearish"]:found.append("bearish_body_engulfing")
        elif r["child_inside"] and r["downside_wick_break"] and r["final_close_above"]:found.append("bullish_fakey")
    return sorted(found)
def reference(b,cut):
    z={};p={}
    for m in FRAMES:
        v=frame_data(b,cut,int(m));z[m]=assess(v,cut);p[m]=pattern_names(v,cut)
    buy=any(z[m][k] for m in FRAMES for k in ("broken_high_buyers","prior_low_buyers"))
    sell=any(z[m][k] for m in FRAMES for k in ("broken_low_sellers","prior_high_sellers"))
    c="conflict" if buy and sell else "positive" if buy else "negative" if sell else "unresolved"
    names=set(p["5"]+p["15"])
    a="investigate_conflict" if c=="conflict" else "investigate_bullish_setup" if c=="positive" and names.intersection(("bullish_fakey","bullish_body_engulfing")) else "investigate_bearish_setup" if c=="negative" and "bearish_body_engulfing" in names else "monitor"
    return dict(zones=z,patterns=p,context=c,action=a)
def fresh():
    # Development cases, not independent expert labels. Reference policy computes labels;
    # explicit anchor assertions below ensure intended coverage.
    paths=[
      [(100,104,97,101),(101,105,90,95),(95,108,94,106),(109,112,109,111),(111,118,100,115),(115,117,106,108),(98,99,96,97),(101,107,99,104)],
      [(135,138,132,136),(136,137,125,129),(129,135,127,133),(138,143,138,141),(141,142,134,136),(134,144,133,143)],
      [(65,68,62,64),(64,75,63,71),(71,73,65,67),(62,62,57,59),(59,67,58,65),(66,67,56,58)],
      [(20,25,18,19),(19,24,19,23),(23,24,18,20),(20,27,19,26)],
      [(50,54,48,49),(49,52,49,51),(51,52,46,49),(49,55,47,55)],
      [(50,54,48,49),(49,52,49,51),(51,52,46,47),(47,55,46,54)],
      [(30+i,33+i,28+i,31+i) for i in range(15)],
      [(100,104,97,101),(101,105,90,95),(95,108,94,106),(109,112,109,111),(111,118,100,115),(115,117,106,108),(98,99,96,97),(101,107,99,104),(104,110,101,108),(108,112,105,110),(110,113,108,111),(111,114,109,112)],
    ]
    return [("J%02d"%(i+1),b,reference(b,b[-1].end)) for i,path in enumerate(paths) for b in [bars(path)]]
def decode(msg,term):
    if str(getattr(term,"value",term)).lower().split(".")[-1]!="stop_sequence":return None,"termination"
    s=visible(msg)
    if not s or not s.strip():return None,"empty"
    try:r=json.loads(s.strip(),object_pairs_hook=unique_object)
    except (ValueError,TypeError):return None,"invalid_json"
    if not isinstance(r,dict) or set(r)!={"tool","args"} or not isinstance(r["tool"],str) or not isinstance(r["args"],dict):return None,"invalid"
    t,a=r["tool"],r["args"]
    if t in TOOLS and not a:return r,"parsed"
    if t=="inspect_rules" and not a:return dict(tool="retrieve_rules",args={}),"alias"
    if t!="submit_decision" or set(a)!={"zones","patterns","context","action","evidence_ids"}:return None,"invalid"
    z,p,ids=a["zones"],a["patterns"],a["evidence_ids"]
    if not isinstance(z,dict) or set(z)!=set(FRAMES) or not isinstance(p,dict) or set(p)!=set(FRAMES):return None,"invalid"
    for m in FRAMES:
        if not isinstance(z[m],dict) or set(z[m])!=set(FAMILIES):return None,"invalid"
        if any(not isinstance(v,list) or any(type(i) is not int for i in v) or v!=sorted(set(v)) for v in z[m].values()):return None,"invalid"
        if not isinstance(p[m],list) or any(not isinstance(i,str) or i not in PATTERNS for i in p[m]) or p[m]!=sorted(set(p[m])):return None,"invalid"
    if a["context"] not in ("positive","negative","conflict","unresolved") or a["action"] not in ("investigate_conflict","investigate_bullish_setup","investigate_bearish_setup","monitor"):return None,"invalid"
    if not isinstance(ids,list) or any(not isinstance(i,str) for i in ids):return None,"invalid"
    return r,"parsed"
class Env:
    def __init__(self,b,cut):
        self.b=closed(b,cut);self.cut=cut;self.ledger={};self.calls=0
        self.frames={m:frame_data(self.b,cut,int(m)) for m in FRAMES}
    def step(self,r):
        if self.calls>=8:raise ValueError("budget")
        self.calls+=1
        if r is None:return dict(error="invalid response")
        t,a=r["tool"],r["args"]
        if t=="submit_decision":
            ids=a["evidence_ids"]
            g=len(ids)==4 and len(set(ids))==4 and set(ids)==set(self.ledger) and set(self.ledger.values())==set(TOOLS)
            return dict(final=True,grounded=g,accepted=g and {k:v for k,v in a.items() if k!="evidence_ids"}==reference(self.b,self.cut))
        if t not in TOOLS:return dict(error="unauthorized")
        if t in self.ledger.values():return dict(error="duplicate")
        eid="E"+str(self.calls);self.ledger[eid]=t
        if t=="retrieve_rules":result=RULES
        else:
            result={m:dict(closed_ends=[q.end for q in v],observations=[asdict(q) for q in v] if t=="inspect_ohlc" else inspect(v,self.cut) if t=="inspect_structure" else primitives(v,self.cut)) for m,v in self.frames.items()}
        return dict(evidence_id=eid,result=result)
def validate(prior):
    from copy import deepcopy
    print(json.dumps(tests_integrated()),flush=True)
    print(json.dumps(replay(prior)),flush=True)
    cases=fresh();assert cases[0][2]["context"]=="conflict"
    assert "bullish_fakey" not in cases[3][2]["patterns"]["5"]
    assert "bullish_fakey" in cases[4][2]["patterns"]["5"]
    assert "bullish_fakey" not in cases[5][2]["patterns"]["5"]
    assert cases[6][2]["context"]=="unresolved"
    assert len(frame_data(cases[6][1],75,15))==5
    n=causal=0
    for name,b,p in cases:
        cut=b[-1].end
        for q in b:
            assert reference(b,q.end)==reference(closed(b,q.end),q.end)
            causal+=1
        for mutation in ("valid","forge","omit","duplicate","zone","pattern","context","action"):
            e=Env(b,cut)
            for t in TOOLS:e.step(dict(tool=t,args={}))
            a=dict(deepcopy(p),evidence_ids=list(e.ledger))
            if mutation=="forge":a["evidence_ids"][-1]="E99"
            elif mutation=="omit":a["evidence_ids"].pop()
            elif mutation=="duplicate":a["evidence_ids"][-1]=a["evidence_ids"][0]
            elif mutation=="zone":a["zones"]["5"][FAMILIES[0]].append(999)
            elif mutation=="pattern":a["patterns"]["5"]=[] if a["patterns"]["5"] else ["bullish_fakey"]
            elif mutation=="context":a["context"]="negative" if a["context"]!="negative" else "positive"
            elif mutation=="action":a["action"]="monitor" if a["action"]!="monitor" else "investigate_conflict"
            r,s=decode(dict(content=json.dumps(dict(tool="submit_decision",args=a))),"stop_sequence")
            assert s=="parsed" and e.step(r)["accepted"]==(mutation=="valid"),(name,mutation)
            n+=mutation!="valid"
    assert decode(dict(content='{"tool":"trade","args":{}}'),"stop_sequence")[0] is None
    assert decode(dict(content='{"tool":"inspect_rules","args":{}}'),"stop_sequence")[1]=="alias"
    try:frame_data(cases[0][1][1:],40,15)
    except ValueError:pass
    else:raise AssertionError("gap accepted")
    print(json.dumps(dict(cases=len(cases),contexts=dict(Counter(p["context"] for _,_,p in cases)),rejected_mutations=n,causal_prefix_checks=causal,inference_calls=0)),flush=True)
async def run(root):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=FREE_MODEL)
    rows=[];counts=Counter()
    for name,b,p in fresh():
        e=Env(b,b[-1].end);h=[dict(role="user",content=PROMPT)];used=False;accepted=False;duplicate=0;invalid=0;first=False;final=None;grounded=False;aliases=0
        for turn in range(8):
            append(root,"attempts.jsonl",dict(episode=name,turn=turn))
            res=await client.sample(prompt=renderer.build_generation_prompt(h),num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,stop=renderer.get_stop_sequences()))
            tokens=list(res.sequences[0].tokens);msg,term=renderer.parse_response(tokens);r,status=decode(msg,term)
            counts[status]+=1;aliases+=status=="alias"
            if turn==0:first=status in ("parsed","alias")
            result=e.step(r);retry=r is None and recovery(status,used,e.calls)
            invalid+=r is None;duplicate+=result.get("error")=="duplicate"
            append(root,"actions.jsonl",dict(episode=name,turn=turn,message=msg,termination=str(term),sampled_tokens=tokens,original_visible=visible(msg),request=r,parse_status=status,response=result,retry=retry))
            if result.get("final"):accepted=result["accepted"];grounded=result["grounded"];final=r["args"];break
            if r is None:
                if not retry:break
                used=True;h[-1]["content"]+="\nRejected response; no observation retrieved. Return one concise complete JSON command using inspect_ohlc, inspect_structure, inspect_patterns, retrieve_rules or submit_decision."
            else:h.extend([dict(role="assistant",content=json.dumps(r)),dict(role="user",content="Tool result: "+json.dumps(result)+"\nEvidence IDs: "+json.dumps(list(e.ledger)))])
            h[-1]["content"]+="\nRemaining requests: "+str(8-e.calls)+("; submit_decision now." if e.calls==7 else "")
        row=dict(episode=name,expected=p,decision=final,grounded=grounded,aliases=aliases,accepted=accepted,calls=e.calls,first=first,invalid=invalid,duplicate=duplicate,recovery=used)
        rows.append(row);append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    report=dict(episodes=len(rows),statuses=dict(counts),**{k:sum(r[k] for r in rows) for k in ("accepted","calls","first","invalid","duplicate","recovery","grounded","aliases")})
    report["false_pivots"]=sum(r["decision"] is not None and not r["accepted"] for r in rows)
    report["rejected_submissions"]=report.pop("false_pivots")
    report["recovery_pass"]=report["accepted"]==len(fresh()) and report["grounded"]==len(fresh()) and report["duplicate"]==report["rejected_submissions"]==0 and all(r["invalid"]<=1 for r in rows)
    report["strict_pass"]=report["recovery_pass"] and report["first"]==len(fresh()) and report["invalid"]==0
    report["raw_canonical_pass"]=report["strict_pass"] and report["aliases"]==0
    (root/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument("--prior-run",required=True,type=Path);p.add_argument("--run-dir",type=Path);p.add_argument("--run-free",action="store_true");a=p.parse_args()
    prior=a.prior_run.expanduser().resolve();validate(prior)
    protocol=dict(model=FREE_MODEL,prompt=PROMPT,rules=RULES,max_calls=8*len(fresh()),max_tokens=4096,temperature=0,max_recovery=1,scope="synthetic development; policy-generated reference labels; partial methodology",fixtures=[dict(id=n,bars=[asdict(x) for x in b],label=y) for n,b,y in fresh()],code_sha256={n:sha256(Path(__file__).with_name(n).read_bytes()).hexdigest() for n in ("tl_l008.py","tl_l007_integrated.py","tl_l007a.py","tl_l006a.py","tl_l006b.py","tl_l006b1.py","tl_l006c.py","tl_l003.py","tl_l004a3.py","tl_l001.py")})
    if a.run_dir:
        root=a.run_dir.expanduser().resolve()
        assert root.parent==prior.parent and root.name.startswith("TL-L008-")
        assert json.loads((root/"protocol.json").read_text())==protocol
    else:
        if a.run_free:p.error("Prepare offline first")
        root=prior.parent/datetime.now(timezone.utc).strftime("TL-L008-%Y%m%dT%H%M%S%f")
        root.mkdir(exist_ok=False);(root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    print("Output:",root,flush=True)
    if not a.run_free:return
    for n in ("started.lock","attempts.jsonl","actions.jsonl","results.jsonl","report.json"):assert not (root/n).exists()
    with (root/"started.lock").open("x") as lock:lock.write("Single exam.\n")
    asyncio.run(run(root))
if __name__=="__main__":main()
