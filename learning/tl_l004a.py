"""TL-L004A: bounded interactive investigation smoke test.
Synthetic replay only; no historical exam data, trading, or training.
Offline default; --run-free explicitly enables base Inkling sampling.
"""
import argparse
import asyncio
import json
import random
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
from tl_l003 import FREE_MODEL, parse
from tl_l001 import append

LIMIT=10
PROMPT="""You are investigating a simulated market, not executing trades.
Choose one tool request per turn, JSON only: {"tool":"name","args":{...}}.
The environment returns evidence, then you choose again. Do not invent evidence.
Tools:
scan_market {} : list available symbols and recent market changes.
get_ohlcv {"symbol":"...","frame":5 or 15} : closed bars, each with end,o,h,l,c,v.
inspect_structure {"symbol":"...","frame":5 or 15} : verified local comparisons.
retrieve_knowledge {} : synthetic exercise rule card.
submit_decision {"symbol":"..." or null,"verdict":"candidate" or "no_candidate" or "abstain","evidence_ids":["..."],"reason":"..."} : final answer.
Investigate the available instruments. At most one instrument satisfies the
exercise rule. A candidate requires a completed four-bar pattern on the 5-minute
frame AND a rising 15-minute close context. Check the rule card for exact
definitions. A completed pattern alone is not enough. No candidate requires
checking all instruments. Abstain if evidence is insufficient.
No order, position, profit or real trading is involved. Use at most ten requests.
Every candidate must cite rule card and verified structure for both frames of
the same symbol. No candidate must cite rule card and sufficient negative
structure evidence for every symbol. Evidence IDs must come from actual tools.
"""

def structure(bars,frame):
    if frame==15:
        return dict(rising_context=bars[-1]["c"]>bars[-2]["c"],
                    previous_close=bars[-2]["c"],last_close=bars[-1]["c"])
    a,b,c,d=bars[-4:]
    return dict(inside=b["h"]<=a["h"] and b["l"]>=a["l"],
        downside=c["c"]<a["l"],confirmed=d["c"]>a["h"],
        reference_high=a["h"],reference_low=a["l"],
        second_high=b["h"],second_low=b["l"],third_close=c["c"],last_close=d["c"])

def qualifies(frames):
    x=structure(frames[5],5)
    return x["inside"] and x["downside"] and x["confirmed"] and structure(frames[15],15)["rising_context"]

def scenarios():
    rng=random.Random(640041)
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
        episodes.append(dict(id=f"ep_{i:02}",cutoff=55,market=market,expected=expected))
    return episodes

class Environment:
    def __init__(self,episode):
        self.ep=episode
        self.evidence={}
        self.calls=0
        self.done=False
    def step(self,req):
        if self.done or self.calls>=LIMIT: raise RuntimeError("episode closed")
        self.calls+=1
        if not isinstance(req,dict) or set(req)!={"tool","args"} or not isinstance(req["args"],dict):
            return {"error":"invalid request"}
        tool=req["tool"]; a=req["args"]; market=self.ep["market"]
        if tool=="submit_decision":
            self.done=True
            return self.judge(a)
        if tool=="scan_market" and not a:
            payload=[dict(symbol=s,last_close=f[5][-1]["c"],
                change=f[5][-1]["c"]-f[5][-2]["c"]) for s,f in market.items()]
        elif tool=="retrieve_knowledge" and not a:
            payload={"scope":"synthetic exercise, not course certification",
              "pattern":"Last four 5m bars: second full range inside first inclusive; third close strictly below first low; fourth close strictly above first high.",
              "context":"Latest fully closed 15m close strictly above previous 15m close.",
              "policy":"Both conditions required. Candidate only; never execute."}
        elif tool in ("get_ohlcv","inspect_structure") and set(a)=={"symbol","frame"} and isinstance(a["symbol"],str) and a["symbol"] in market and type(a["frame"]) is int and a["frame"] in (5,15):
            bars=market[a["symbol"]][a["frame"]]
            assert all(b["end"]<=self.ep["cutoff"] for b in bars)
            payload=bars if tool=="get_ohlcv" else structure(bars,a["frame"])
        else: return {"error":"unknown tool or invalid arguments"}
        eid=f"E{self.calls:02}"
        self.evidence[eid]=dict(tool=tool,args=a,result=payload)
        return dict(evidence_id=eid,cutoff=self.ep["cutoff"],data=payload)

    def judge(self,a):
        result=dict(final=True,accepted=False,correct=False,grounded=False)
        if set(a)!={"symbol","verdict","evidence_ids","reason"}: return result
        s=a["symbol"]; v=a["verdict"]; ids=a["evidence_ids"]
        if not isinstance(v,str) or v not in ("candidate","no_candidate","abstain") or not isinstance(a["reason"],str) or not a["reason"].strip():return result
        if not isinstance(ids,list) or not all(isinstance(k,str) and k in self.evidence for k in ids):return result
        cited=[self.evidence[k] for k in ids]
        knowledge=any(e["tool"]=="retrieve_knowledge" for e in cited)
        def has(sym,frame):
            return any(e["tool"]=="inspect_structure" and e["args"]=={"symbol":sym,"frame":frame} for e in cited)
        def negative(sym):
            f=self.ep["market"][sym]; x=structure(f[5],5)
            return (has(sym,5) and not(x["inside"] and x["downside"] and x["confirmed"])) or (has(sym,15) and not structure(f[15],15)["rising_context"])
        if v=="candidate":
            grounded=knowledge and isinstance(s,str) and s in self.ep["market"] and has(s,5) and has(s,15)
            correct=s in self.ep["expected"]
        elif v=="no_candidate":
            grounded=knowledge and s is None and all(negative(sym) for sym in self.ep["market"])
            correct=not self.ep["expected"] and s is None
        else:
            grounded=s is None; correct=False
        result.update(accepted=bool(grounded and (correct or v=="abstain")),correct=correct,
                      grounded=bool(grounded),verdict=v,reason_verification="not scored")
        return result

def self_test(episodes):
    for ep in episodes:
        env=Environment(ep)
        kid=env.step({"tool":"retrieve_knowledge","args":{}})["evidence_id"]
        ids=[kid]
        for s in ep["market"]:
            for f in (5,15):
                ids.append(env.step({"tool":"inspect_structure","args":{"symbol":s,"frame":f}})["evidence_id"])
        expected=ep["expected"]
        answer=env.step({"tool":"submit_decision","args":{"symbol":expected[0] if expected else None,
            "verdict":"candidate" if expected else "no_candidate","evidence_ids":ids,"reason":"fixture oracle"}})
        assert answer["accepted"] and answer["correct"]
        env=Environment(ep)
        assert not env.step({"tool":"submit_decision","args":{"symbol":expected[0] if expected else None,
            "verdict":"candidate" if expected else "no_candidate","evidence_ids":["forged"],"reason":"fake"}})["accepted"]
        for f in ep["market"].values():
            assert all(b["end"]<=ep["cutoff"] for series in f.values() for b in series)
    print("12 oracle episodes passed; forged evidence rejected; cutoff checks passed.",flush=True)

async def run(root,episodes):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    service=tinker.ServiceClient()
    client=await service.create_sampling_client(base_model=FREE_MODEL)
    results=[]
    for ep in episodes:
        env=Environment(ep)
        history=[{"role":"user","content":PROMPT+"\nBegin at cutoff minute 55."}]
        final=None
        for turn in range(LIMIT):
            append(root,"attempts.jsonl",dict(episode=ep["id"],turn=turn))
            res=await client.sample(prompt=renderer.build_generation_prompt(history),num_samples=1,
                sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,
                    stop=renderer.get_stop_sequences()))
            msg,term=renderer.parse_response(res.sequences[0].tokens)
            req,status=parse(msg,term)
            response=env.step(req)
            append(root,"actions.jsonl",dict(episode=ep["id"],turn=turn,request=req,
                parse_status=status,termination=str(term),response=response))
            if response.get("final"):
                final=response; break
            # Only the visible JSON request is replayed, not hidden reasoning.
            history.append({"role":"assistant","content":json.dumps(req)})
            history.append({"role":"user","content":"Tool result: "+json.dumps(response)+
                "\nChoose next request. Remaining: "+str(LIMIT-env.calls)})
        final=final or dict(accepted=False,correct=False,grounded=False,verdict="timeout")
        row=dict(episode=ep["id"],expected=ep["expected"],calls=env.calls,**final)
        append(root,"results.jsonl",row);results.append(row)
        print(json.dumps(row),flush=True)
    report=dict(episodes=len(results),accepted=sum(r["accepted"] for r in results),
        correct=sum(r["correct"] for r in results),grounded=sum(r["grounded"] for r in results),
        false_candidates=sum(r.get("verdict")=="candidate" and not r["correct"] for r in results),
        calls=sum(r["calls"] for r in results),verdicts=dict(Counter(r.get("verdict","invalid") for r in results)))
    (root/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report),flush=True)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--run-free",action="store_true")
    args=ap.parse_args()
    episodes=scenarios();self_test(episodes)
    if not args.run_free:
        print("Offline only; 12 synthetic episodes, no Tinker calls.",flush=True);return
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L004A-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    (root/"fixtures.json").write_text(json.dumps(episodes,indent=2))
    print("Output:",root,flush=True)
    asyncio.run(run(root,episodes))
if __name__=="__main__": main()
