"""L006B controlled investigation of broken-high buyer-zone candidates.
No trading, no paid fallback. Provisional conventions, not expert labels.
"""
import argparse, asyncio, json
from dataclasses import asdict
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from tl_l006a import Bar, closed, observations, tests
from tl_l004a3 import visible
from tl_l003 import FREE_MODEL, unique_object
from tl_l001 import append
RULES="""Course: a prior seller high becomes a potential buyer area after a closing breakout, subsequent rise and return. On return investigate bullish patterns; never enter solely on zone.
Development conventions: confirmed strict one-neighbor high; range is pivot candle high/low; departure is later candle entirely above range; a subsequent close below range invalidates this sequence, including after retest. Do not revive invalidated sequences in this exercise. A candidate is actionable for investigation only when latest candle overlaps range and closes at or above lower boundary. These conventions are not certified course rules."""
PROMPT="""Investigate the current market context for broken-high buyer areas only. No trade execution. Return exactly one JSON object with tool and args. Tools inspect_ohlc, inspect_structure, retrieve_rules each take empty args. Example: {"tool":"inspect_ohlc","args":{}}. Retrieve all three once, in your chosen order. Submit with tool submit_decision and args containing status (candidate or no_candidate), pivot_ends (sorted list of every qualifying pivot end, empty if none), action (investigate_bullish_patterns or monitor), evidence_ids (three actual IDs). Do not infer other zone types from this narrow exercise. Maximum eight requests; reserve last for submission.
Environment ready. Begin investigation now. Return one nonempty executable request."""
TOOLS=("inspect_ohlc","inspect_structure","retrieve_rules")
def fixtures():
    # Price paths and manual labels; varied prices and sequence lengths.
    paths=[
      ("Z01",[(28,30,26,29),(29,34,28,31),(31,32,29,30),(30,36,29,35),(35,39,35,38),(38,39,34,35)],[10]),
      ("Z02",[(48,50,46,49),(49,55,47,51),(51,53,49,50),(50,57,49,54),(54,55,50,52)],[]),
      ("Z03",[(68,70,66,69),(69,75,67,71),(71,73,69,70),(70,77,69,75)],[]),
      ("Z04",[(88,90,86,89),(89,96,87,91),(91,93,89,90),(90,99,89,98),(98,101,97,100)],[]),
      ("Z05",[(108,110,106,109),(109,115,107,111),(111,113,109,110),(110,118,109,117),(117,121,116,120),(120,121,105,106)],[]),
      ("Z06",[(128,130,126,129),(129,136,127,131),(131,134,129,130),(130,139,129,138),(138,142,137,141),(141,142,133,135),(135,136,125,126),(126,135,125,132)],[]),
      ("Z07",[(148,150,146,149),(149,155,147,151),(151,153,149,150),(150,158,149,157),(157,161,156,160),(160,161,152,154),(154,159,153,158)], [10]),
      ("Z08",[(168,170,166,169),(169,176,167,171),(171,174,169,170),(170,179,169,178),(178,182,177,181),(181,182,173,175),(175,185,177,184)],[]),
    ]
    # Z08 last candle opens within prior range but its low is above pivot high;
    # use a valid gap-up open instead.
    paths[-1][1][-1]=(178,185,177,184)
    return [(name,[Bar((i+1)*5,*v) for i,v in enumerate(p)],label) for name,p,label in paths]
def structure(b,cut):
    v=closed(b,cut);s=observations(v,cut)
    # Include subsequent observations even after L006A stops its first-return sequence.
    s["post_break_comparisons"]=[]
    for p in s["pivots"]:
        if p["side"]!="high":continue
        for q in v:
            if q.end<=p["confirmed_at"]:continue
            s["post_break_comparisons"].append(dict(pivot_end=p["end"],end=q.end,
                close_below_range=q.c<p["low"],overlap=q.l<=p["high"] and q.h>=p["low"]))
    return s
def target(b,cut):
    v=closed(b,cut);s=structure(v,cut);out=[]
    if not v:return out
    for e in s["events"]:
        if "sequence" not in e:continue
        seq=e["sequence"];p=e["pivot_end"]
        if not all(seq.values()):continue
        after=[r for r in s["post_break_comparisons"] if r["pivot_end"]==p and r["end"]>seq["breakout_end"]]
        if after and after[-1]["overlap"] and not any(r["close_below_range"] for r in after):out.append(p)
    return sorted(out)
class Env:
    def __init__(self,b,cut):self.b=closed(b,cut);self.cut=cut;self.ledger={};self.calls=0
    def step(self,r):
        if self.calls>=8:raise ValueError("budget")
        self.calls+=1
        if r is None:return {"error":"invalid response"}
        t,a=r["tool"],r["args"]
        if t=="submit_decision":
            ids=a["evidence_ids"];p=target(self.b,self.cut)
            grounded=len(ids)==3 and len(set(ids))==3 and set(ids)==set(self.ledger)
            accepted=grounded and set(self.ledger.values())==set(TOOLS) and a["pivot_ends"]==p and a["status"]==("candidate" if p else "no_candidate") and a["action"]==("investigate_bullish_patterns" if p else "monitor")
            return dict(final=True,accepted=accepted,grounded=grounded)
        if t in self.ledger.values():return {"error":"duplicate"}
        eid="E"+str(self.calls);self.ledger[eid]=t
        result=[asdict(x) for x in self.b] if t=="inspect_ohlc" else structure(self.b,self.cut) if t=="inspect_structure" else RULES
        return dict(evidence_id=eid,result=result)
def parse(msg,term):
    if str(getattr(term,"value",term)).lower().split(".")[-1]!="stop_sequence":return None,"termination"
    s=visible(msg)
    if not s or not s.strip():return None,"empty"
    try:r=json.loads(s.strip(),object_pairs_hook=unique_object)
    except (ValueError,TypeError):return None,"invalid_json"
    if not isinstance(r,dict) or set(r)!={"tool","args"} or not isinstance(r["tool"],str) or not isinstance(r["args"],dict):return None,"invalid"
    t,a=r["tool"],r["args"]
    if t in TOOLS and not a:return r,"parsed"
    if t!="submit_decision" or set(a)!={"status","pivot_ends","action","evidence_ids"}:return None,"invalid"
    if a["status"] not in ("candidate","no_candidate") or a["action"] not in ("investigate_bullish_patterns","monitor"):return None,"invalid"
    p,ids=a["pivot_ends"],a["evidence_ids"]
    if not isinstance(p,list) or any(type(x) is not int for x in p) or p!=sorted(set(p)):return None,"invalid"
    if not isinstance(ids,list) or any(not isinstance(x,str) for x in ids):return None,"invalid"
    return r,"parsed"
def offline():
    tests();n=0
    for name,b,p in fixtures():
        cut=b[-1].end;assert target(b,cut)==p,(name,target(b,cut),p)
        for q in b:
            assert structure(b,q.end)==structure(closed(b,q.end),q.end)
        for mutation in ("none","forge","omit","duplicate","wrong_pivot","wrong_status","wrong_action"):
            e=Env(b,cut)
            for t in TOOLS:e.step(dict(tool=t,args={}))
            a=dict(status="candidate" if p else "no_candidate",pivot_ends=p[:],action="investigate_bullish_patterns" if p else "monitor",evidence_ids=list(e.ledger))
            if mutation=="forge":a["evidence_ids"][-1]="E99"
            elif mutation=="omit":a["evidence_ids"].pop()
            elif mutation=="duplicate":a["evidence_ids"][-1]=a["evidence_ids"][0]
            elif mutation=="wrong_pivot":a["pivot_ends"]=[999]
            elif mutation=="wrong_status":a["status"]="no_candidate" if p else "candidate"
            elif mutation=="wrong_action":a["action"]="monitor" if p else "investigate_bullish_patterns"
            r=dict(tool="submit_decision",args=a)
            assert parse({"content":json.dumps(r)},"stop_sequence")[1]=="parsed"
            assert e.step(r)["accepted"]==(mutation=="none")
            n+=mutation!="none"
    assert parse({"content":'{"tool":"trade","args":{}}'},"stop_sequence")[0] is None
    print(json.dumps(dict(cases=8,rejected_mutations=n,inference_calls=0)),flush=True)
async def run(root):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=FREE_MODEL)
    rows=[];counts=Counter()
    for name,b,p in fixtures():
        e=Env(b,b[-1].end);h=[dict(role="user",content=PROMPT)];used=False;accepted=False;duplicate=0;invalid=0;first=False
        for turn in range(8):
            append(root,"attempts.jsonl",dict(episode=name,turn=turn))
            res=await client.sample(prompt=renderer.build_generation_prompt(h),num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,stop=renderer.get_stop_sequences()))
            tokens=list(res.sequences[0].tokens);msg,term=renderer.parse_response(tokens);r,status=parse(msg,term)
            counts[status]+=1
            if turn==0:first=status=="parsed"
            result=e.step(r);retry=r is None and status in ("empty","termination") and not used and e.calls<8
            invalid+=r is None;duplicate+=result.get("error")=="duplicate"
            append(root,"actions.jsonl",dict(episode=name,turn=turn,message=msg,termination=str(term),sampled_tokens=tokens,request=r,parse_status=status,response=result,retry=retry))
            if result.get("final"):accepted=result["accepted"];break
            if r is None:
                if not retry:break
                used=True;h[-1]["content"]+="\nRejected response; no observation retrieved. Return one concise complete JSON command."
            else:h.extend([dict(role="assistant",content=json.dumps(r)),dict(role="user",content="Tool result: "+json.dumps(result)+"\nEvidence IDs: "+json.dumps(list(e.ledger)))])
            h[-1]["content"]+="\nRemaining requests: "+str(8-e.calls)+("; submit_decision now." if e.calls==7 else "")
        row=dict(episode=name,expected=p,accepted=accepted,calls=e.calls,first=first,invalid=invalid,duplicate=duplicate,recovery=used)
        rows.append(row);append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
    report=dict(episodes=8,statuses=dict(counts),**{k:sum(r[k] for r in rows) for k in ("accepted","calls","first","invalid","duplicate","recovery")})
    report["strict_pass"]=report["accepted"]==8 and report["first"]==8 and report["invalid"]==report["duplicate"]==0 and report["calls"]<=64
    (root/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--run-free",action="store_true");a=p.parse_args();offline()
    if not a.run_free:return
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L006B-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    (root/"protocol.json").write_text(json.dumps(dict(prompt=PROMPT,rules=RULES,model=FREE_MODEL,max_calls=64,fixtures=[dict(id=n,bars=[asdict(x) for x in b],label=y) for n,b,y in fixtures()]),indent=2))
    print("Output:",root,flush=True);asyncio.run(run(root))
if __name__=="__main__":main()
