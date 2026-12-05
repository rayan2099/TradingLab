"""TL-L001: synthetic visual/action SFT smoke experiment, never a trading signal.
Default is offline generation. Explicit --run-free required for cloud work.
No private data, no sealed exam records, no paid-model fallback.
"""
import argparse
import json
import random
import hashlib
from pathlib import Path
from datetime import datetime, timezone

MODEL = "thinkingmachines/Inkling-2-Mini:peft:65536:free"
PROMPT = """Assume all displayed candles are closed. The first candle is a reference range.
Return JSON only with integer fields reference_high, reference_low, last_high,
last_close, boolean inside_second, downside_break, close_above_reference,
and fields status, next_action.
Use status complete if second candle is wholly within first, third closes below
first low, and fourth closes above first high; wick_only if fourth high exceeds
first high but close does not; incomplete if it recovers inside the range without
exceeding the high; continuation if fourth closes below third low.
For complete use inspect_context, for continuation use inspect_downside,
otherwise monitor_reference_high. These are synthetic exercise actions, not trades.
Do not execute a trade."""
FIELDS = ("reference_high","reference_low","last_high","last_close",
          "inside_second","downside_break","close_above_reference","status","next_action")

def generate(root):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    rows = []
    seen = set()
    for split, seed, groups in [("train", 27101, 8), ("eval", 91021, 3)]:
        rng = random.Random(seed)
        for group in range(groups):
            # Disjoint reference price bands and original episodes. Never reuse old A-D.
            low = rng.randrange(180, 420) if split == "train" else rng.randrange(45, 145)
            high = low + rng.randrange(8, 15)
            base = [(high-2, high, low, low+2),
                    (low+2, high-2, low+1, low+3),
                    (low+3, high-2, low-3, low-1)]
            variants = [
                ("complete", (low-1, high+3, low-2, high+1), "inspect_context"),
                ("incomplete", (low-1, high-1, low-2, high-3), "monitor_reference_high"),
                ("wick_only", (low-1, high+3, low-2, high-3), "monitor_reference_high"),
                ("continuation", (low-1, low+1, low-6, low-4), "inspect_downside"),
            ]
            rng.shuffle(variants)
            for index,(status,last,action) in enumerate(variants):
                candles = base + [last]
                assert all(l <= min(o,c) <= max(o,c) <= h for o,h,l,c in candles)
                signature = hashlib.sha256(json.dumps(candles).encode()).hexdigest()
                if signature in seen:
                    raise ValueError("duplicate episode variant")
                seen.add(signature)
                case_id = f"{split}_{group:02}_{index}"
                path = root / (case_id + ".png")
                fig, ax = plt.subplots(figsize=(8,5))
                for i,(o,h,l,c) in enumerate(candles,1):
                    color = "#16865c" if c>o else "#c63c3c"
                    ax.vlines(i,l,h,color=color,linewidth=2)
                    ax.add_patch(Rectangle((i-.27,min(o,c)),.54,abs(c-o),color=color))
                ax.set(xlim=(.4,4.6),ylim=(low-8,high+5),xticks=[1,2,3,4],
                       yticks=range(low-7,high+5),xlabel="Candle",ylabel="Price")
                ax.grid(alpha=.15)
                fig.tight_layout()
                fig.savefig(path,dpi=110)
                plt.close(fig)
                target = dict(reference_high=high, reference_low=low,last_high=last[1],
                              last_close=last[3], inside_second=True, downside_break=True,
                              close_above_reference=last[3]>high,status=status,next_action=action)
                rows.append(dict(id=case_id,split=split,group=f"{split}_{group}",
                                 origin="synthetic_math_only",image=path.name,
                                 sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                 candles=candles,target=target))
    (root/"manifest.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")
    return rows

def messages(root,row):
    path=root/row["image"]
    assert hashlib.sha256(path.read_bytes()).hexdigest()==row["sha256"]
    return [{"role":"user","content":[{"type":"text","text":PROMPT},
                                      {"type":"image","image":str(path.resolve())}]}]

def append(root,name,record):
    with (root/name).open("a",encoding="utf-8") as f:
        f.write(json.dumps(record,ensure_ascii=False,default=str)+"\n")

async def run(root, rows):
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
        conv=messages(root,row)+[{"role":"assistant","content":json.dumps(row["target"])}]
        datum=conversation_to_datum(conv,renderer,8192,TrainOnWhat.LAST_ASSISTANT_MESSAGE)
        weights=datum.loss_fn_inputs["weights"].tolist()
        if not any(weights):
            raise RuntimeError("Empty training mask")
        data.append(datum)
    print("Rendered",len(data),"training examples",flush=True)
    service=tinker.ServiceClient()
    async def evaluate(client, stage):
        totals={f:0 for f in FIELDS}
        valid=0
        for row in test:
            prompt=renderer.build_generation_prompt(messages(root,row))
            result=await client.sample(prompt=prompt,num_samples=1,
                sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.0,
                    stop=renderer.get_stop_sequences()))
            msg,termination=renderer.parse_response(result.sequences[0].tokens)
            parsed=None
            try:
                content=msg["content"]
                if isinstance(content,str):
                    parsed=json.loads(content)
                if not isinstance(parsed,dict):
                    parsed=None
            except (KeyError,TypeError,ValueError):
                parsed=None
            # Reject malformed/truncated responses, even if parseable.
            normal=str(getattr(termination,"value",termination)).lower().split(".")[-1]=="stop_sequence"
            if not normal:
                parsed=None
            if parsed is not None:
                valid+=1
                for f in FIELDS:
                    v=parsed.get(f)
                    t=row["target"][f]
                    totals[f]+=int(type(v) is type(t) and v==t)
            append(root,stage+".jsonl",dict(id=row["id"],message=msg,
                  termination=str(termination),parsed=parsed,target=row["target"]))
        report=dict(stage=stage,n=len(test),valid_json=valid,correct=totals,
                    accuracy={f:totals[f]/len(test) for f in FIELDS})
        append(root,"metrics.jsonl",report)
        print(json.dumps(report),flush=True)
    base=await service.create_sampling_client(base_model=MODEL)
    await evaluate(base,"before")
    tc=await service.create_lora_training_client(base_model=MODEL,rank=16)
    # Fixed cap: 8 optimizer updates, 8 examples per update, two epochs.
    rng=random.Random(77)
    for epoch in range(2):
        order=list(data)
        rng.shuffle(order)
        for i in range(0,len(order),8):
            f=await tc.forward_backward(order[i:i+8],"cross_entropy")
            o=await tc.optim_step(tinker.AdamParams(learning_rate=0.0002))
            append(root,"training.jsonl",dict(epoch=epoch,offset=i,
                   forward_metrics=getattr(f,"metrics",{}),optimizer_metrics=getattr(o,"metrics",{})))
            print("Update",epoch*4+i//8+1,"/ 8",flush=True)
    saved=await tc.save_state("tl-l001-final")
    append(root,"checkpoint.jsonl",dict(path=saved.path))
    sampler=await tc.save_weights_and_get_sampling_client()
    await evaluate(sampler,"after")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--run-free",action="store_true")
    args=ap.parse_args()
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L001-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    rows=generate(root)
    print("Output:",root,flush=True)
    print("32 train / 12 held-out; synthetic only",flush=True)
    if args.run_free:
        import asyncio
        asyncio.run(run(root,rows))
    else:
        print("Offline only; no Tinker calls.")
if __name__=="__main__":
    main()
