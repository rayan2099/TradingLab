"""Frozen A.4 evaluation on 12 fresh synthetic cases. Offline by default.
One run per generated directory; no retraining, no paid fallback.
"""
import argparse
import asyncio
import hashlib
import json
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tl_l004a4 import PROMPT, START, decode, describe, next_history, offline_tests
from tl_l004a3 import replay
from tl_l004a2 import Controller, scenarios as previous_scenarios, self_test
from tl_l004a import scenarios as original_scenarios, qualifies
from tl_l003 import FREE_MODEL
from tl_l001 import append

def fresh_scenarios():
    rng=random.Random(640057)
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
        episodes.append(dict(id=f"final_{i:02}",cutoff=55,market=market,expected=expected))
    return episodes


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def signature(ep):
    # Exclude symbol names, IDs and random volume: detect duplicate price paths.
    return digest(sorted(digest([[(b["o"],b["h"],b["l"],b["c"]) for b in f[k]]
                                 for k in (5,15)]) for f in ep["market"].values()))

def validate(episodes):
    assert len(episodes)==12
    assert sum(bool(e["expected"]) for e in episodes)==8
    prior={signature(e) for e in previous_scenarios()+original_scenarios()}
    sigs={signature(e) for e in episodes}
    assert len(sigs)==12 and not prior.intersection(sigs)
    for e in episodes:
        assert e["cutoff"]==55 and len(e["market"])==3
        for frames in e["market"].values():
            for frame,bars in frames.items():
                assert all(b["end"]<=e["cutoff"] and b["end"]%frame==0 for b in bars)
                assert all(b["l"]<=min(b["o"],b["c"])<=max(b["o"],b["c"])<=b["h"] for b in bars)
            for i,b in enumerate(frames[15]):
                c=frames[5][i*3:i*3+3]
                assert b==dict(end=c[-1]["end"],o=c[0]["o"],h=max(x["h"] for x in c),
                    l=min(x["l"] for x in c),c=c[-1]["c"],v=sum(x["v"] for x in c))
        assert e["expected"]==[s for s,f in e["market"].items() if qualifies(f)]
    self_test(episodes)
    print("Fresh-case uniqueness, aggregation, cutoff and oracle checks passed.",flush=True)

async def examine(root,episodes):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=FREE_MODEL)
    rows=[];counts=Counter()
    for ep in episodes:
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
        row=dict(episode=ep["id"],expected=ep["expected"],calls=env.calls,first_status=first,empty=empties,other_invalid=invalid,duplicates=env.duplicates,
            **(final or dict(correct=False,grounded=False,accepted=False)))
        rows.append(row);append(root,"results.jsonl",row);print(json.dumps(row),flush=True)
        # Continue all episodes; never replace a failed case.
    report=dict(episodes=len(rows),calls=sum(r["calls"] for r in rows),statuses=dict(counts),
        first_turn_success=sum(r["first_status"]=="parsed" for r in rows),
        correct_grounded=sum(r["correct"] and r["grounded"] for r in rows),
        empty=sum(r["empty"] for r in rows),other_invalid=sum(r["other_invalid"] for r in rows))
    report["strict_pass"]=len(rows)==12 and report["correct_grounded"]==12 and report["empty"]==0 and report["other_invalid"]==0
    report["recovery_pass"]=len(rows)==12 and report["correct_grounded"]==12 and report["other_invalid"]==0 and all(r["empty"]<=1 for r in rows)
    report.update(false_candidates=sum(r.get("verdict")=="candidate" and not r["correct"] for r in rows),
        candidate_correct=sum(bool(r["expected"]) and r["correct"] and r["grounded"] for r in rows),
        no_candidate_correct=sum(not r["expected"] and r["correct"] and r["grounded"] for r in rows),
        duplicates=sum(r["duplicates"] for r in rows),
        pass_gate=report["recovery_pass"],scope="fresh seed, same synthetic generator; not real-market certification")
    (root/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--replay",type=Path,required=True)
    p.add_argument("--run-free",action="store_true")
    p.add_argument("--run-dir",type=Path)
    a=p.parse_args()
    offline_tests();replay(a.replay)
    episodes=fresh_scenarios();validate(episodes)
    # JSON uses string keys for frame numbers; compare stored serialized fixtures
    # against deterministic generation, then use native integer-key fixtures.
    manifest=json.dumps(episodes,indent=2)
    protocol=dict(model=FREE_MODEL,prompt=PROMPT+START,seed=640057,
        max_requests=120,max_requests_per_episode=10,max_tokens=4096,temperature=0,
        max_empty_recoveries_per_episode=1,fixture_sha256=hashlib.sha256(manifest.encode()).hexdigest(),
        frozen_sources={name:hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
            for name in ("tl_l004a.py","tl_l004a2.py","tl_l004a3.py","tl_l004a4.py","tl_l003.py","tl_l001.py","tl_l004a_final.py")})
    if a.run_dir:
        root=a.run_dir.expanduser().resolve()
        assert (root/"fixtures.json").read_text()==manifest,"Fixture mismatch"
        assert json.loads((root/"protocol.json").read_text())==protocol,"Protocol mismatch"
    else:
        if a.run_free:p.error("--run-free requires an offline-validated --run-dir")
        root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L004A-final-%Y%m%dT%H%M%S%f")
        root.mkdir(parents=True,exist_ok=False)
        (root/"fixtures.json").write_text(manifest)
        (root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    print("Output:",root,flush=True)
    if not a.run_free:
        print("Offline only; 12 unseen synthetic episodes; no Tinker calls.",flush=True);return
    # Exclusive marker prevents accidental repeat, including interrupted runs.
    with (root/"started.lock").open("x") as f:f.write("Single examination; do not rerun.\n")
    asyncio.run(examine(root,episodes))

if __name__=="__main__":main()
