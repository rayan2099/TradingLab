"""TL-L003: paired base-model diagnostic. No optimizer, no private data.
Run offline first. Explicit --run-free permits at most 256 sample requests.
Uses fresh synthetic development scenarios, not the sealed Claude examination.
"""
import argparse
import asyncio
import hashlib
import json
import math
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tl_l001 import MODEL, append
from tl_l002 import label, ACTION, LABELS

FREE_MODEL = "thinkingmachines/Inkling-2-Mini:peft:65536:free"
KEYS = ("observations","rule_checks","contradiction_check","classification","next_action")
OBS = ("reference_high","reference_low","second_high","second_low",
       "third_close","third_low","last_high","last_close")
CHECKS = ("inside_second","downside_break","wick_above_reference",
          "close_above_reference","close_below_third_low")
CONDITIONS = ("A","B","C","D")
PROMPT = """Synthetic exercise, not a trading signal. All candles are closed.
Analyze only the final four candles, counting from left to right within those four.
All prices are integers. Use full wick ranges. Return exactly one JSON object with
these five keys IN THIS ORDER:
observations: object with integer reference_high, reference_low (first candle),
second_high, second_low, third_close, third_low, last_high, last_close.
rule_checks: object with boolean inside_second, downside_break, wick_above_reference,
close_above_reference, close_below_third_low.
contradiction_check: object with boolean missing_inside, missing_downside,
missing_close_confirmation. These are evidence against a complete setup, not
a statement of whether your answer is internally consistent.
classification: one of complete, incomplete, wick_only, continuation, no_setup.
next_action: one of inspect_context, monitor_reference_high, inspect_downside,
scan_other_setup.
Definitions:
inside_second = second_high <= reference_high AND second_low >= reference_low.
downside_break = third_close < reference_low.
wick_above_reference = last_high > reference_high.
close_above_reference = last_close > reference_high.
close_below_third_low = last_close < third_low.
missing_inside = NOT inside_second; missing_downside = NOT downside_break;
missing_close_confirmation = NOT close_above_reference.
Classification priority: if NOT inside_second OR NOT downside_break, no_setup;
else if close_above_reference, complete;
else if close_below_third_low, continuation;
else if wick_above_reference, wick_only; otherwise incomplete.
Action: complete -> inspect_context; continuation -> inspect_downside;
no_setup -> scan_other_setup; otherwise monitor_reference_high.
Use available evidence only. Do not invent prices. Return JSON only, no prose.
Never execute a trade."""

def checks(o):
    return dict(inside_second=o["second_high"]<=o["reference_high"] and
                o["second_low"]>=o["reference_low"],
                downside_break=o["third_close"]<o["reference_low"],
                wick_above_reference=o["last_high"]>o["reference_high"],
                close_above_reference=o["last_close"]>o["reference_high"],
                close_below_third_low=o["last_close"]<o["third_low"])

def derive(o):
    c=checks(o)
    s=("no_setup" if not(c["inside_second"] and c["downside_break"]) else
       "complete" if c["close_above_reference"] else
       "continuation" if c["close_below_third_low"] else
       "wick_only" if c["wick_above_reference"] else "incomplete")
    return dict(observations=o,rule_checks=c,
                contradiction_check=dict(missing_inside=not c["inside_second"],
                missing_downside=not c["downside_break"],
                missing_close_confirmation=not c["close_above_reference"]),
                classification=s,next_action=ACTION[s])

def target(candles):
    flat=label(candles)
    result=derive({k:flat[k] for k in OBS})
    assert result["classification"]==flat["status"]
    assert result["next_action"]==flat["next_action"]
    return result

def unique_object(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError("duplicate JSON key")
        out[k]=v
    return out

def parse(msg,term):
    content=msg.get("content")
    if isinstance(content,list):
        content="".join(b.get("text","") for b in content
            if isinstance(b,dict) and b.get("type")=="text")
    if not isinstance(content,str): return None,"no_text"
    if str(getattr(term,"value",term)).lower().split(".")[-1]!="stop_sequence":
        return None,"termination"
    try:
        p=json.loads(content,object_pairs_hook=unique_object)
    except (ValueError,TypeError): return None,"invalid_json"
    if not isinstance(p,dict): return None,"not_object"
    return p,"parsed"

def typed_equal(a,b):
    if type(a) is not type(b): return False
    if isinstance(b,dict):
        return set(a)==set(b) and all(typed_equal(a[k],v) for k,v in b.items())
    return a==b

def score(p,t):
    p=p if isinstance(p,dict) else {}
    order=list(p)==list(KEYS)
    schema=order
    for k in KEYS:
        expected=t[k]; actual=p.get(k)
        if isinstance(expected,dict):
            schema=schema and isinstance(actual,dict) and set(actual)==set(expected) and all(
                type(actual.get(j)) is type(v) for j,v in expected.items())
        else:
            schema=schema and type(actual) is type(expected)
    schema=bool(schema and p.get("classification") in LABELS and
                p.get("next_action") in ACTION.values())
    consistency=False; plausible=False
    if schema:
        o=p["observations"]
        plausible=(o["reference_high"]>=o["reference_low"] and
            o["second_high"]>=o["second_low"] and o["third_close"]>=o["third_low"] and
            o["last_high"]>=o["last_close"])
        consistency=plausible and typed_equal(p,derive(o))
    # Content metrics remain separate from the strict protocol acceptance.
    result={k:typed_equal(p.get(k),t[k]) for k in KEYS}
    for k in ("observations","rule_checks","contradiction_check"):
        v=p.get(k); v=v if isinstance(v,dict) else {}
        result[k+"_fields"]=sum(typed_equal(v.get(j),a) for j,a in t[k].items())
    result.update(ordered=order,strict_schema=schema,consistent=consistency,
                  plausible=plausible,strict_exact=bool(schema and typed_equal(p,t)))
    return result

def self_test():
    c=[(104,106,99,101),(101,103,100,102),(102,103,96,98),(98,108,97,107)]
    t=target(c)
    assert t["classification"]=="complete"
    assert score(t,t)["strict_exact"] and score(t,t)["consistent"]
    reverse=dict(reversed(list(t.items())))
    assert not score(reverse,t)["strict_schema"] and score(reverse,t)["classification"]
    broken=dict(t,classification="wick_only")
    assert not score(broken,t)["consistent"]
    assert not score(dict(t,rule_checks=dict(t["rule_checks"],inside_second=1)),t)["strict_schema"]
    assert parse({"content":json.dumps(t)},"stop_sequence")[0]==t
    assert parse({"content":[{"type":"thinking","thinking":"ignored"},
        {"type":"text","text":json.dumps(t)}]},"stop_sequence")[0]==t
    assert parse({"content":json.dumps(t)},"malformed")[0] is None
    assert parse({"content":'{"a":1,"a":2}'},"stop_sequence")[0] is None
    assert target(c[:-1]+[(98,108,97,106)])["classification"]=="wick_only"
    assert target(c[:-1]+[(98,106,97,105)])["classification"]=="incomplete"
    assert target(c[:-1]+[(98,100,94,95)])["classification"]=="continuation"
    assert target([c[0],(101,107,100,102),*c[2:]])["classification"]=="no_setup"
    assert target([*c[:2],(102,103,96,99),c[3]])["classification"]=="no_setup"
    print("Ordered parser, duplicate-key, typed scoring and boundary tests passed.",flush=True)

def generate(root):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    rng=random.Random(630031)
    # Independently generated episodes rather than four siblings per family.
    statuses=list(LABELS)*12+list(LABELS[:4])
    rng.shuffle(statuses)
    rows=[]; seen=set()
    for i,s in enumerate(statuses):
        lo=rng.randrange(200,480)
        hi=lo+rng.randrange(9,24)
        o1=rng.randrange(lo+1,hi); c1=rng.randrange(lo+1,hi)
        if o1==c1: c1=hi
        l2=lo+rng.randrange(0,3); h2=hi-rng.randrange(0,3)
        o2=rng.randrange(l2+1,h2); c2=rng.randrange(l2+1,h2)
        if c2==o2: c2=h2
        c3=lo-rng.randrange(1,5); l3=c3-rng.randrange(1,5)
        c=[(o1,hi,lo,c1),(o2,h2,l2,c2),(c2,max(c2,h2),l3,c3)]
        top=hi+rng.randrange(1,7); recovery=rng.randrange(lo+1,hi)
        if s=="complete": last=(c3,top,c3-1,rng.randrange(hi+1,top+1))
        elif s=="incomplete": last=(c3,rng.randrange(recovery,hi+1),c3-1,recovery)
        elif s=="wick_only": last=(c3,top,c3-1,hi if i%2==0 else recovery)
        elif s=="continuation": last=(c3,lo+1,l3-3,l3-1)
        else:
            # Some false setups resemble valid confirmations; others resemble
            # incomplete recoveries. Do not equate a green last candle with setup.
            if i%2==0: c[1]=(o2,hi+1,l2,c2)
            else: c[2]=(c2,max(c2,h2),l3,lo)
            opened=c[2][3]
            close=rng.choice([hi+1,recovery,l3-1])
            last=(opened,max(top,opened,close),min(opened,close)-1,close)
        c.append(last)
        prefix=[]; p=o1
        for _ in range(rng.choice([0,2,4,8,12])):
            q=p+rng.choice([-3,-2,1,2,3])
            prefix.append((p,max(p,q)+2,min(p,q)-2,q)); p=q
        candles=prefix+c
        assert all(l<=min(o,cl)<=max(o,cl)<=h for o,h,l,cl in candles)
        t=target(candles); assert t["classification"]==s
        signature=hashlib.sha256(json.dumps(candles).encode()).hexdigest()
        assert signature not in seen; seen.add(signature)
        name=f"case_{i:03}.png"; path=root/name
        with plt.style.context(rng.choice(["default","dark_background"])):
            fig,ax=plt.subplots(figsize=rng.choice([(8,5),(9,4.5),(7,5.5)]))
            width=rng.choice([.4,.55,.7])
            for j,(o,h,l,cl) in enumerate(candles,1):
                color="#26a69a" if cl>o else "#ef5350"
                ax.vlines(j,l,h,color=color,linewidth=1.7)
                ax.add_patch(Rectangle((j-width/2,min(o,cl)),width,abs(cl-o),color=color))
            low=min(x[2] for x in candles); high=max(x[1] for x in candles)
            ax.set(xlim=(.4,len(candles)+.6),ylim=(low-2,high+2),
                   xticks=range(1,len(candles)+1),xlabel="Closed candles",ylabel="Price")
            ax.set_yticks(range(low-1,high+2,1 if high-low<28 else 2))
            if rng.randrange(2): ax.yaxis.tick_right(); ax.yaxis.set_label_position("right")
            ax.grid(alpha=.18); fig.tight_layout(); fig.savefig(path,dpi=110); plt.close(fig)
        rows.append(dict(id=f"case_{i:03}",origin="fresh_synthetic_development",
            image=name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            candles=candles,target=t))
    assert len(rows)==64
    (root/"manifest.json").write_text(json.dumps(rows,indent=2))
    (root/"protocol.json").write_text(json.dumps(dict(model=FREE_MODEL,seed=630031,
        prompt=PROMPT,conditions=CONDITIONS,max_tokens=4096,temperature=0,
        max_samples=256,weight_updates=0),indent=2))
    print("64 fresh cases:",dict(Counter(r["target"]["classification"] for r in rows)),flush=True)
    return rows

def messages(root,row,condition):
    text=PROMPT
    if condition in ("B","C","D"):
        text+="\nOHLC table (chronological, columns open,high,low,close):\n"+json.dumps(row["candles"])
    if condition=="D":
        # Provide only primitive measurements/comparisons; no classification,
        # missing-condition summary, action, or expected answer.
        t=row["target"]
        text+="\nIndependently computed measurements and primitive comparisons:\n"+json.dumps(
            dict(measurements=t["observations"],comparisons=t["rule_checks"]))
    content=[{"type":"text","text":text}]
    if condition in ("A","C","D"):
        path=root/row["image"]
        if hashlib.sha256(path.read_bytes()).hexdigest()!=row["sha256"]:
            raise RuntimeError("Image integrity failure")
        content.append({"type":"image","image":str(path.resolve())})
    return [{"role":"user","content":content}]

def records(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []

def report(root,rows):
    raw=records(root/"responses.jsonl")
    lookup={(r["id"],r["condition"]):r for r in raw}
    if len(lookup)!=len(raw): raise RuntimeError("Duplicate response")
    results={}
    for cond in CONDITIONS:
        group=[r for r in raw if r["condition"]==cond]
        totals=Counter(); confusion=Counter()
        for r in group:
            totals.update(r["score"])
            p=r["parsed"] or {}
            pred=p.get("classification","invalid")
            if not isinstance(pred,str): pred="invalid_type"
            confusion[(r["target"]["classification"],pred)]+=1
        n=len(group)
        results[cond]=dict(n=n,totals=dict(totals),
            rates={k:v/n for k,v in totals.items() if not k.endswith("_fields")} if n else {},
            field_rates={k:totals[k+"_fields"]/(n*size) for k,size in
                [("observations",8),("rule_checks",5),("contradiction_check",3)]} if n else {},
            confusion={a+" -> "+b:v for (a,b),v in confusion.items()},
            failures=dict(Counter(r["parse_status"] for r in group)))
    paired={}
    for metric in ("classification","next_action","strict_exact","consistent","strict_schema"):
        pairs=[(lookup[(r["id"],"C")]["score"][metric],
                lookup[(r["id"],"D")]["score"][metric]) for r in rows
                if (r["id"],"C") in lookup and (r["id"],"D") in lookup]
        gains=sum(not c and d for c,d in pairs); losses=sum(c and not d for c,d in pairs)
        n=len(pairs); discordant=gains+losses
        p=min(1.,2*sum(math.comb(discordant,k) for k in range(min(gains,losses)+1))/2**discordant)
        paired[metric]=dict(n=n,D_minus_C=(gains-losses)/n if n else None,
                           gains=gains,losses=losses,mcnemar_exact_p=p if n else None)
    out=dict(complete=len(raw)==256,conditions=results,paired_C_D=paired,
             scope="synthetic development; explicit rules; D delegates primitive comparisons")
    (root/"report.json").write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2),flush=True)

async def run(root,rows):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    if MODEL!=FREE_MODEL: raise RuntimeError("Free model restriction violated")
    protocol=json.loads((root/"protocol.json").read_text())
    if protocol["model"]!=FREE_MODEL or protocol["prompt"]!=PROMPT:
        raise RuntimeError("Protocol mismatch")
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    attempts=records(root/"attempts.jsonl")
    started={(r["id"],r["condition"]) for r in attempts}
    if len(started)!=len(attempts) or len(started)>256: raise RuntimeError("Invalid attempt ledger")
    finished={(r["id"],r["condition"]) for r in records(root/"responses.jsonl")}
    if started-finished:
        print("Unresolved prior attempts will not be repeated:",sorted(started-finished),flush=True)
    schedule=[(r,cond) for r in rows for cond in CONDITIONS]
    random.Random(630032).shuffle(schedule)
    service=tinker.ServiceClient()
    client=await service.create_sampling_client(base_model=FREE_MODEL)
    for row,cond in schedule:
        key=(row["id"],cond)
        if key in started: continue
        prompt=renderer.build_generation_prompt(messages(root,row,cond))
        append(root,"attempts.jsonl",dict(id=row["id"],condition=cond))
        started.add(key)
        result=await client.sample(prompt=prompt,num_samples=1,
            sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.0,
                    stop=renderer.get_stop_sequences()))
        msg,term=renderer.parse_response(result.sequences[0].tokens)
        pred,status=parse(msg,term)
        append(root,"responses.jsonl",dict(id=row["id"],condition=cond,message=msg,
            termination=str(term),parsed=pred,parse_status=status,target=row["target"],
            score=score(pred,row["target"])))
        print("Attempt",len(started),"/256",cond,row["id"],status,flush=True)
    report(root,rows)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--self-test",action="store_true")
    ap.add_argument("--run-free",action="store_true")
    ap.add_argument("--run-dir",type=Path)
    ap.add_argument("--report-only",action="store_true")
    args=ap.parse_args()
    self_test()
    if args.self_test: return
    if args.run_dir:
        root=args.run_dir.expanduser().resolve()
        rows=json.loads((root/"manifest.json").read_text())
        assert len(rows)==64 and len({r["id"] for r in rows})==64
        for r in rows:
            assert r["origin"]=="fresh_synthetic_development"
            assert typed_equal(r["target"],target(r["candles"]))
            assert hashlib.sha256((root/r["image"]).read_bytes()).hexdigest()==r["sha256"]
    else:
        if args.report_only: ap.error("--report-only requires --run-dir")
        root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L003-%Y%m%dT%H%M%S%f")
        root.mkdir(parents=True,exist_ok=False)
        rows=generate(root)
    print("Output:",root,flush=True)
    if args.report_only: report(root,rows)
    elif args.run_free: asyncio.run(run(root,rows))
    else: print("Offline only; no Tinker calls.",flush=True)
if __name__=="__main__":
    main()
