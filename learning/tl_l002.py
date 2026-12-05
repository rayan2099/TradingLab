"""TL-L002: controlled evidence-supervised synthetic experiment.
Offline default; no course or rehearsal data. Free model only.
"""
import argparse
import asyncio
import hashlib
import json
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tl_l001 import MODEL, append

PROMPT = """All candles are closed. Analyze only the final four candles, numbered
1 through 4 for this task regardless of preceding context. Use full wick ranges.
Return one JSON object with these fields in order:
reference_high, reference_low, second_high, second_low, third_close, third_low,
last_high, last_close (integer prices), inside_second, downside_break,
wick_above_reference, close_above_reference (booleans), status, next_action.
inside_second means second high <= first high and second low >= first low.
downside_break means third close < first low.
wick_above_reference means last high > first high.
close_above_reference means last close > first high.
If either inside_second or downside_break is false, status=no_setup.
Otherwise if last close > first high, status=complete.
Otherwise if last close < third low, status=continuation.
Otherwise if last high > first high, status=wick_only.
Otherwise status=incomplete.
For complete select inspect_context; continuation select inspect_downside;
no_setup select scan_other_setup; otherwise select monitor_reference_high.
These are synthetic classification rules and investigation actions, not trades.
Return concise JSON, no prose. Never execute a trade."""
LABELS = ("complete","incomplete","wick_only","continuation","no_setup")
ACTION = dict(complete="inspect_context", continuation="inspect_downside",
              no_setup="scan_other_setup", incomplete="monitor_reference_high",
              wick_only="monitor_reference_high")

def label(candles):
    a,b,c,d = candles[-4:]
    inside = b[1]<=a[1] and b[2]>=a[2]
    down = c[3]<a[2]
    wick = d[1]>a[1]
    close = d[3]>a[1]
    status = ("no_setup" if not (inside and down) else
              "complete" if close else "continuation" if d[3]<c[2] else
              "wick_only" if wick else "incomplete")
    return dict(reference_high=a[1],reference_low=a[2],second_high=b[1],
                second_low=b[2],third_close=c[3],third_low=c[2],last_high=d[1],
                last_close=d[3],inside_second=inside,downside_break=down,
                wick_above_reference=wick,close_above_reference=close,
                status=status,next_action=ACTION[status])

def parse(msg, termination):
    if str(getattr(termination,"value",termination)).lower().split(".")[-1]!="stop_sequence":
        return None
    content=msg.get("content")
    if isinstance(content,list):
        content="".join(b.get("text","") for b in content
                        if isinstance(b,dict) and b.get("type")=="text")
    if not isinstance(content,str):
        return None
    try:
        value=json.loads(content)
    except (TypeError,ValueError):
        return None
    return value if isinstance(value,dict) else None

def self_test():
    example={"status":"wick_only"}
    s=json.dumps(example)
    assert parse({"content":s},"stop_sequence")==example
    assert parse({"content":[{"type":"thinking","thinking":"ignore"},
                             {"type":"text","text":s}]},"stop_sequence")==example
    assert parse({"content":s},"malformed") is None
    assert parse({"content":[{"type":"thinking","thinking":s}]},"stop_sequence") is None
    assert parse({"content":"not JSON"},"stop_sequence") is None
    assert parse({"content":"[]"},"stop_sequence") is None
    base=[(104,106,99,101),(101,103,100,102),(102,103,96,98)]
    for status,last in [("complete",(98,108,97,107)),
                        ("incomplete",(98,105,97,104)),
                        ("wick_only",(98,108,97,104)),
                        ("continuation",(98,100,94,95))]:
        assert label(base+[last])["status"]==status
    assert label([base[0],(101,107,100,102),base[2],(98,108,97,107)])["status"]=="no_setup"
    assert label([*base[:2],(102,103,96,99),(99,108,97,107)])["status"]=="no_setup"
    assert label(base+[(98,108,97,106)])["status"]=="wick_only"
    print("Parser and boundary self-tests passed.",flush=True)

def generate(root):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    rows=[]
    seen=set()
    # 64 train families x4, 16 new evaluation families x4.
    # Include no-setup in half the families by replacing one rotating class.
    for split,seed,count in [("train",72231,64),("eval",88031,16)]:
        rng=random.Random(seed)
        for g in range(count):
            lo=rng.randrange(500,1100) if split=="train" else rng.randrange(150,175)
            hi=lo+rng.randrange(10,28)
            o1=lo+rng.randrange(2,hi-lo-1)
            c1=lo+rng.randrange(2,hi-lo-1)
            if o1==c1: c1+=1
            l2=lo+rng.randrange(0,4)
            h2=hi-rng.randrange(0,4)
            o2=rng.randrange(l2+1,h2)
            c2=rng.randrange(l2+1,h2)
            if o2==c2: c2=l2 if o2!=l2 else h2
            c3=lo-rng.randrange(1,5)
            l3=c3-rng.randrange(1,5)
            base=[(o1,hi,lo,c1),(o2,h2,l2,c2),
                  (c2,max(c2,h2),l3,c3)]
            rec=rng.randrange(lo+1,hi)
            breakhigh=hi+rng.randrange(1,7)
            finalclose=rng.randrange(hi+1,breakhigh+1)
            bottom=min(c3,l3+1)
            variants=[
                ("complete",(c3,breakhigh,bottom,finalclose)),
                ("incomplete",(c3,rng.randrange(rec,hi+1),bottom,rec)),
                ("wick_only",(c3,breakhigh,bottom,hi if g%3==0 else rec)),
                ("continuation",(c3,max(c3,lo+1),l3-3,l3-1))]
            if g%2==0:
                variants[(g//2)%4]=("no_setup",(c3,breakhigh,bottom,finalclose))
            rng.shuffle(variants)
            # Shared family prefix, style, and price scale across contrast cases.
            prefix=[]
            p=o1
            for _ in range(rng.choice([0,2,4,8])):
                q=p+rng.choice([-3,-2,1,2,3])
                prefix.append((p,max(p,q)+2,min(p,q)-2,q))
                p=q
            dark=bool(rng.randrange(2))
            figsize=rng.choice([(8,5),(9,4.5),(7,5.5)])
            width=rng.choice([.40,.55,.70])
            right=bool(rng.randrange(2))
            for idx,(expected,last) in enumerate(variants):
                core=list(base)+[last]
                if expected=="no_setup":
                    if g%4==0:
                        core[1]=(o2,hi+1,l2,c2)
                    else:
                        core[2]=(c2,max(c2,h2),l3,lo)
                candles=prefix+core
                assert all(l<=min(o,c)<=max(o,c)<=h for o,h,l,c in candles)
                target=label(candles)
                assert target["status"]==expected,(expected,target)
                sig=hashlib.sha256(json.dumps(candles).encode()).hexdigest()
                if sig in seen: raise RuntimeError("Duplicate candle sequence")
                seen.add(sig)
                case=f"{split}_{g:03}_{idx}"
                path=root/(case+".png")
                with plt.style.context("dark_background" if dark else "default"):
                    fig,ax=plt.subplots(figsize=figsize)
                    for i,(o,h,l,c) in enumerate(candles,1):
                        color="#26a69a" if c>o else "#ef5350"
                        ax.vlines(i,l,h,color=color,linewidth=1.7)
                        ax.add_patch(Rectangle((i-width/2,min(o,c)),width,abs(c-o),color=color))
                    low=min(c[2] for c in candles)
                    high=max(c[1] for c in candles)
                    ax.set(xlim=(.4,len(candles)+.6),ylim=(low-2,high+2),
                           xticks=range(1,len(candles)+1),xlabel="Closed candles",ylabel="Price")
                    ax.set_yticks(range(low-1,high+2,1 if high-low<28 else 2))
                    if right: ax.yaxis.tick_right(); ax.yaxis.set_label_position("right")
                    ax.grid(alpha=.18)
                    fig.tight_layout()
                    fig.savefig(path,dpi=110)
                    plt.close(fig)
                rows.append(dict(id=case,split=split,group=f"{split}_{g}",
                    origin="synthetic_math_only",image=path.name,
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    candles=candles,target=target))
    assert len(rows)==320 and len([r for r in rows if r["split"]=="train"])==256
    (root/"manifest.json").write_text(json.dumps(rows,indent=2))
    for split in ("train","eval"):
        print(split,dict(Counter(r["target"]["status"] for r in rows if r["split"]==split)),flush=True)
    return rows

def messages(root,row):
    path=root/row["image"]
    assert hashlib.sha256(path.read_bytes()).hexdigest()==row["sha256"]
    return [{"role":"user","content":[{"type":"text","text":PROMPT},
            {"type":"image","image":str(path.resolve())}]}]

async def run(root,rows):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer, TrainOnWhat
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    from tinker_cookbook.supervised.data import conversation_to_datum
    renderer=get_renderer(model_info.get_recommended_renderer_name(MODEL),get_tokenizer(MODEL))
    train=[r for r in rows if r["split"]=="train"]
    test=[r for r in rows if r["split"]=="eval"]
    assert not ({r["group"] for r in train}&{r["group"] for r in test})
    data=[]
    for row in train:
        datum=conversation_to_datum(messages(root,row)+[
            {"role":"assistant","content":json.dumps(row["target"])}],
            renderer,8192,TrainOnWhat.LAST_ASSISTANT_MESSAGE)
        assert any(datum.loss_fn_inputs["weights"].tolist())
        data.append(datum)
    service=tinker.ServiceClient()
    async def evaluate(client,stage):
        correct=Counter(); confusion=Counter(); valid=0; exact=0
        contradictions=0; full_schema=0
        for i,row in enumerate(test,1):
            result=await client.sample(prompt=renderer.build_generation_prompt(messages(root,row)),
                num_samples=1,sampling_params=tinker.SamplingParams(max_tokens=4096,
                temperature=0.0,stop=renderer.get_stop_sequences()))
            msg,term=renderer.parse_response(result.sequences[0].tokens)
            pred=parse(msg,term)
            target=row["target"]
            if pred is not None:
                valid+=1
                schema=set(pred)==set(target) and all(type(pred[k]) is type(v) for k,v in target.items())
                full_schema+=int(schema)
                exact+=int(schema and pred==target)
                for k,v in target.items():
                    correct[k]+=int(type(pred.get(k)) is type(v) and pred.get(k)==v)
                if schema:
                    h,l=pred["reference_high"],pred["reference_low"]
                    inside=pred["second_high"]<=h and pred["second_low"]>=l
                    down=pred["third_close"]<l
                    wick=pred["last_high"]>h
                    close=pred["last_close"]>h
                    status=("no_setup" if not(inside and down) else "complete" if close
                            else "continuation" if pred["last_close"]<pred["third_low"]
                            else "wick_only" if wick else "incomplete")
                    contradictions+=int(any([inside!=pred["inside_second"],down!=pred["downside_break"],
                        wick!=pred["wick_above_reference"],close!=pred["close_above_reference"],
                        status!=pred["status"],ACTION[status]!=pred["next_action"]]))
            predicted=pred.get("status","missing") if pred else "invalid"
            if not isinstance(predicted,str): predicted="invalid_type"
            confusion[(target["status"],predicted)]+=1
            append(root,stage+".jsonl",dict(id=row["id"],message=msg,termination=str(term),
                 parsed=pred,target=target))
            print(stage,i,"/",len(test),flush=True)
        n=len(test)
        per_class={s:sum(v for (a,b),v in confusion.items() if a==b==s)/
                     sum(v for (a,b),v in confusion.items() if a==s) for s in LABELS}
        report=dict(stage=stage,n=n,valid_json=valid,full_schema=full_schema,exact=exact,
                    contradictions=contradictions,correct=dict(correct),
                    accuracy={k:correct[k]/n for k in test[0]["target"]},
                    per_class_recall=per_class,
                    confusion={a+" -> "+b:v for (a,b),v in confusion.items()})
        append(root,"metrics.jsonl",report)
        print(json.dumps(report),flush=True)
        return report
    before=await evaluate(await service.create_sampling_client(base_model=MODEL),"before")
    tc=await service.create_lora_training_client(base_model=MODEL,rank=16)
    rng=random.Random(91)
    order=list(data); rng.shuffle(order)
    # One epoch, 16 updates, lower LR; do not reuse V0.1.
    for i in range(0,len(order),16):
        f=await tc.forward_backward(order[i:i+16],"cross_entropy")
        o=await tc.optim_step(tinker.AdamParams(learning_rate=0.00005))
        append(root,"training.jsonl",dict(step=i//16+1,forward_metrics=getattr(f,"metrics",{}),
                                         optimizer_metrics=getattr(o,"metrics",{})))
        print("Update",i//16+1,"/16",flush=True)
    saved=await tc.save_state("tl-l002-final")
    append(root,"checkpoint.jsonl",dict(path=saved.path))
    after=await evaluate(await tc.save_weights_and_get_sampling_client(),"after")
    checks=dict(full_schema=after["full_schema"]==64,
        pattern=after["accuracy"]["status"]>=.95,
        action=after["accuracy"]["next_action"]>=.95,
        wick=after["per_class_recall"]["wick_only"]>=.95,
        overall=sum(after["accuracy"].values())/len(after["accuracy"])>=.95,
        no_class_regression=all(after["per_class_recall"][s]>=before["per_class_recall"][s] for s in LABELS),
        no_contradictions=after["contradictions"]==0)
    append(root,"gate.jsonl",dict(checks=checks,passed=all(checks.values()),
                                 scope="synthetic development only"))
    print("GATE",json.dumps(checks),flush=True)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--run-free",action="store_true")
    ap.add_argument("--self-test",action="store_true")
    args=ap.parse_args()
    self_test()
    if args.self_test: return
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L002-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    print("Output:",root,flush=True)
    rows=generate(root)
    print("256 train / 64 held-out; synthetic only",flush=True)
    if args.run_free: asyncio.run(run(root,rows))
    else: print("Offline only; no Tinker calls.")
if __name__=="__main__":
    main()
