"""TL-L004A.2: controller-assisted synthetic investigation, no training.
Fresh seed, same 12 episodes / 3 instruments / 10 model samples per episode.
Original A.1 retained. Offline default; free model only with --run-free.
"""
import argparse
import asyncio
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import random
from tl_l004a import Environment, structure, qualifies, LIMIT
from tl_l003 import FREE_MODEL, unique_object
from tl_l001 import append

def scenarios():
    rng=random.Random(640042)
    episodes=[]
    for i in range(12):
        symbols=rng.sample(["SIM_A","SIM_B","SIM_C","SIM_D","SIM_E","SIM_F"],3)
        winner=rng.choice(symbols) if i%3!=0 else None
        market={}
        for j,s in enumerate(symbols):
            low=rng.randint(100,350); hi=low+12
            kind="valid" if s==winner else rng.choice(["wick","no_inside","down_context","no_break"])
            # 12 contiguous closed five-minute candles, aggregate same bars to 15m.
            # Prefix controls last two 15m closes; final four control local structure.
            core=[(hi-2,hi,low,low+2),(low+2,hi-2,low+1,low+3),
                  (low+3,hi-2,low-3,low-1),(low-1,hi+3,low-2,hi+1)]
            if kind=="wick": core[-1]=(low-1,hi+3,low-2,hi-1)
            if kind=="no_inside": core[1]=(low+2,hi+1,low+1,low+3)
            if kind=="no_break": core[2]=(low+3,hi-2,low-3,low)
            # penultimate 15m close is bar 9 (core[0]); cannot make down
            # context while completing above mother high with that alignment.
            # Place final four at bars 9..12 and use first two 15m closes
            # for the context instead? No: use a separate earlier closed
            # context window with cutoff at minute 55, final 5m at 55.
            # Eleven bars: last full 15m ends at 45, includes mother+child.
            prefix=[]
            p=low+4
            for k in range(7):
                q=p+rng.choice([-2,-1,1,2])
                if k==5: q=hi+4 if kind=="down_context" else low-2
                prefix.append((p,max(p,q)+1,min(p,q)-1,q));p=q
            candles=prefix+core
            bars=[dict(end=(k+1)*5,o=o,h=h,l=l,c=c,v=1000+rng.randrange(1000))
                  for k,(o,h,l,c) in enumerate(candles)]
            agg=[]
            for k in range(0,9,3):
                chunk=bars[k:k+3]
                agg.append(dict(end=chunk[-1]["end"],o=chunk[0]["o"],
                    h=max(b["h"] for b in chunk),l=min(b["l"] for b in chunk),
                    c=chunk[-1]["c"],v=sum(b["v"] for b in chunk)))
            market[s]={5:bars,15:agg}
        expected=[s for s,f in market.items() if qualifies(f)]
        assert expected==([winner] if winner else []),(i,expected,winner)
        episodes.append(dict(id=f"a2_{i:02}",cutoff=55,market=market,expected=expected))
    return episodes

PROMPT="""Investigate the simulated market. Never trade.
Return exactly one compact command, with no Markdown or explanation:
SCAN
RULES
STRUCTURE <symbol> <5 or 15>
OHLC <symbol> <5 or 15>
FINAL {"symbol":"..." or null,"verdict":"candidate" or "no_candidate" or "abstain","evidence_ids":["E01"],"reason":"brief evidence-based explanation"}
The exercise requires all three last-four-bar 5m pattern conditions AND rising
15m context. At most one symbol qualifies. Retrieve RULES for exact definitions.
For a candidate cite RULES and either OHLC or STRUCTURE on both frames for that
symbol. For no_candidate cite RULES and at least one disqualifying frame for
every symbol. A negative mandatory condition eliminates a symbol: do not spend
requests on its other frame. Do not repeat a previously retrieved observation.
The controller shows retrieved evidence IDs, not the market verdict.
Choose your own investigation order. Reserve the last request for FINAL.
Use abstain if evidence remains insufficient. No real trading.
"""

def decode(msg,term):
    content=msg.get("content")
    if isinstance(content,list):
        content="".join(b["text"] for b in content if isinstance(b,dict)
            and b.get("type")=="text" and isinstance(b.get("text"),str))
    if str(getattr(term,"value",term)).lower().split(".")[-1]!="stop_sequence":
        return None,"termination"
    if not isinstance(content,str): return None,"no_text"
    s=content.strip()
    # Only unwrap a complete, single fenced command. Never salvage truncated
    # output or choose one command from multiple ambiguous commands.
    m=re.fullmatch(r"```(?:json|text)?[ \t]*\n(.*?)\n```",s,re.S)
    if m: s=m.group(1).strip()
    if s in ("SCAN","RULES"):
        return dict(tool={"SCAN":"scan_market","RULES":"retrieve_knowledge"}[s],args={}),"parsed"
    m=re.fullmatch(r"(STRUCTURE|OHLC) (SIM_[A-F]) (5|15)",s)
    if m:
        return dict(tool="inspect_structure" if m[1]=="STRUCTURE" else "get_ohlcv",
                    args=dict(symbol=m[2],frame=int(m[3]))),"parsed"
    if s.startswith("FINAL "):
        try: a=json.loads(s[6:],object_pairs_hook=unique_object)
        except (ValueError,TypeError): return None,"invalid_final_json"
        if isinstance(a,dict):return dict(tool="submit_decision",args=a),"parsed"
    return None,"invalid_command"

class Controller(Environment):
    def __init__(self,episode):
        super().__init__(episode)
        self.duplicates=0

    def ledger(self):
        return [dict(evidence_id=k,tool=v["tool"],args=v["args"])
                for k,v in self.evidence.items()]

    def step(self,req):
        if self.done or self.calls>=LIMIT: raise RuntimeError("episode closed")
        if isinstance(req,dict) and req.get("tool")!="submit_decision":
            for eid,e in self.evidence.items():
                if req.get("tool")==e["tool"] and req.get("args")==e["args"]:
                    self.calls+=1;self.duplicates+=1
                    return dict(error="already retrieved",evidence_id=eid,
                                data=e["result"],cutoff=self.ep["cutoff"])
        # A malformed or duplicate command still consumes one model request.
        return super().step(req)

    def judge(self,a):
        result=dict(final=True,accepted=False,correct=False,grounded=False)
        if set(a)!={"symbol","verdict","evidence_ids","reason"}:return result
        s=a["symbol"];v=a["verdict"];ids=a["evidence_ids"]
        if not isinstance(v,str) or v not in ("candidate","no_candidate","abstain"):return result
        result["verdict"]=v
        if not isinstance(a["reason"],str) or not a["reason"].strip():return result
        if not isinstance(ids,list) or not all(isinstance(k,str) and k in self.evidence for k in ids):return result
        cited=[self.evidence[k] for k in ids]
        knowledge=any(e["tool"]=="retrieve_knowledge" for e in cited)
        def facts(sym,frame):
            for e in cited:
                if e["args"]!={"symbol":sym,"frame":frame}:continue
                if e["tool"]=="inspect_structure":return e["result"]
                if e["tool"]=="get_ohlcv":
                    bars=e["result"]
                    if any(b["end"]>self.ep["cutoff"] for b in bars):continue
                    if len(bars)<(4 if frame==5 else 2):continue
                    return structure(bars,frame)
            return None
        def positive5(x):
            return x["inside"] and x["downside"] and x["confirmed"]
        def negative(sym):
            x=facts(sym,5);y=facts(sym,15)
            return (x is not None and not positive5(x)) or (y is not None and not y["rising_context"])
        if v=="candidate":
            x=facts(s,5) if isinstance(s,str) else None
            y=facts(s,15) if isinstance(s,str) else None
            grounded=bool(knowledge and x is not None and y is not None and positive5(x) and y["rising_context"])
            correct=isinstance(s,str) and s in self.ep["expected"]
        elif v=="no_candidate":
            grounded=knowledge and s is None and all(negative(sym) for sym in self.ep["market"])
            correct=not self.ep["expected"] and s is None
        else:
            grounded=s is None;correct=False
        result.update(accepted=bool(grounded and (correct or v=="abstain")),
            correct=bool(correct),grounded=bool(grounded),reason_verification="not scored")
        return result

def self_test(episodes):
    assert len(episodes)==12 and sum(bool(e["expected"]) for e in episodes)==8
    for ep in episodes:
        for mode in ("get_ohlcv","inspect_structure"):
            env=Controller(ep)
            ids=[env.step(dict(tool="retrieve_knowledge",args={}))["evidence_id"]]
            for s in ep["market"]:
                for frame in (5,15):
                    ids.append(env.step(dict(tool=mode,args=dict(symbol=s,frame=frame)))["evidence_id"])
            expected=ep["expected"]
            a=dict(symbol=expected[0] if expected else None,verdict="candidate" if expected else "no_candidate",evidence_ids=ids,reason="oracle")
            assert env.judge(a)["accepted"] and env.judge(a)["correct"]
            assert not env.judge(dict(a,evidence_ids=["forged"]))["accepted"]
            assert not env.judge(dict(a,evidence_ids=ids[:1]))["accepted"]
            wrong=next(s for s in ep["market"] if s not in expected)
            assert not env.judge(dict(a,symbol=wrong,verdict="candidate"))["accepted"]
            old=len(env.evidence)
            dup=env.step(dict(tool="retrieve_knowledge",args={}))
            assert dup["error"]=="already retrieved" and len(env.evidence)==old and env.calls==8
            assert env.step(dict(tool="submit_decision",args=a))["accepted"]
    assert decode({"content":"SCAN"},"stop_sequence")[0]["tool"]=="scan_market"
    assert decode({"content":"STRUCTURE SIM_A 5"},"stop_sequence")[0]["args"]["frame"]==5
    assert decode({"content":"SCAN\nRULES"},"stop_sequence")[0] is None
    assert decode({"content":"SCAN"},"malformed")[0] is None
    assert decode({"content":"FINAL {\"symbol\":null,\"symbol\":null}"},"stop_sequence")[0] is None
    assert decode({"content":[{"type":"text","text":"RULES"}]},"stop_sequence")[0]["tool"]=="retrieve_knowledge"
    print("12 fresh episodes; raw and structured evidence oracles passed; duplicates and forged evidence rejected; parser tests passed.",flush=True)

async def run(root,episodes):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    service=tinker.ServiceClient()
    client=await service.create_sampling_client(base_model=FREE_MODEL)
    results=[];parse_counts=Counter()
    for ep in episodes:
        env=Controller(ep)
        history=[{"role":"user","content":PROMPT+"\nBegin at cutoff minute 55."}]
        final=None;invalid=0
        for turn in range(LIMIT):
            append(root,"attempts.jsonl",dict(episode=ep["id"],turn=turn))
            res=await client.sample(prompt=renderer.build_generation_prompt(history),num_samples=1,
                sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,stop=renderer.get_stop_sequences()))
            msg,term=renderer.parse_response(res.sequences[0].tokens)
            req,status=decode(msg,term)
            parse_counts[status]+=1
            invalid+=int(req is None)
            response=env.step(req)
            append(root,"actions.jsonl",dict(episode=ep["id"],turn=turn,
                request=req,parse_status=status,termination=str(term),message=msg,
                sampled_tokens=res.sequences[0].tokens,response=response))
            print(ep["id"],turn+1,status,req["tool"] if req else "invalid",flush=True)
            if response.get("final"):
                final=response;break
            history.append({"role":"assistant","content":json.dumps(req)})
            remaining=LIMIT-env.calls
            history.append({"role":"user","content":"Tool result: "+json.dumps(response)+
                "\nEvidence ledger: "+json.dumps(env.ledger())+
                "\nRemaining model requests: "+str(remaining)+
                ("; FINAL is the only useful remaining command." if remaining==1 else
                 "; avoid duplicate queries and skip frames of already disqualified symbols.")})
        final=final or dict(accepted=False,correct=False,grounded=False,verdict="budget_exhausted")
        row=dict(episode=ep["id"],expected=ep["expected"],calls=env.calls,
            invalid=invalid,duplicates=env.duplicates,**final)
        append(root,"results.jsonl",row);results.append(row)
        print(json.dumps(row),flush=True)
    n=len(results)
    correct_grounded=sum(r["correct"] and r["grounded"] for r in results)
    false_candidates=sum(r.get("verdict")=="candidate" and not r["correct"] for r in results)
    report=dict(episodes=n,correct=sum(r["correct"] for r in results),
        accepted=sum(r["accepted"] for r in results),correct_grounded=correct_grounded,
        false_candidates=false_candidates,calls=sum(r["calls"] for r in results),
        invalid=sum(r["invalid"] for r in results),duplicates=sum(r["duplicates"] for r in results),
        parse_status=dict(parse_counts),verdicts=dict(Counter(r.get("verdict","invalid") for r in results)),
        candidate_correct=sum(bool(r["expected"]) and r["correct"] and r["grounded"] for r in results),
        no_candidate_correct=sum(not r["expected"] and r["correct"] and r["grounded"] for r in results),
        pass_gate=bool(n==12 and correct_grounded==12 and false_candidates==0),
        scope="synthetic development, fresh seed, bundled interface intervention")
    (root/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2),flush=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--run-free",action="store_true")
    args=ap.parse_args()
    episodes=scenarios();self_test(episodes)
    if not args.run_free:
        print("Offline only; no Tinker calls.",flush=True);return
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L004A2-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    (root/"fixtures.json").write_text(json.dumps(episodes,indent=2))
    (root/"protocol.json").write_text(json.dumps(dict(model=FREE_MODEL,prompt=PROMPT,seed=640042,max_requests=120,max_tokens=4096,temperature=0),indent=2))
    print("Output:",root,flush=True)
    asyncio.run(run(root,episodes))
if __name__=="__main__":main()
