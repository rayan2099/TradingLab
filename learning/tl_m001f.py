"""M001F: offline-only paired semantic and autonomous examination preparation.
No sampling client, training, or trading. Labels stay outside model prompts.
"""
import argparse,json,itertools
from pathlib import Path
from datetime import datetime,timezone
from hashlib import sha256
from copy import deepcopy
from collections import Counter
import tl_m001e as mem
import tl_m001c_authorized as paid
import tl_m001c as c
import tl_l008 as old

require=mem.require
def digest(p):return sha256(p.read_bytes()).hexdigest()

def plain_prompt(m):
    # Identical task and available evidence, only representation differs.
    h=m.prompt()
    text=h[0]["content"]
    prefix=text.split("\nEvidence is encoded losslessly.",1)[0]
    records=[dict(id=eid,tool=v["tool"],evidence=v["raw"]) for eid,v in m.store.items()]
    pending=[t for t in old.TOOLS if t not in m.env.ledger.values()]
    return [dict(role="user",content=prefix+"\nEvidence uses ordinary JSON. No decisions have been computed for you. Use actual evidence IDs. If pending tools exist, request one; otherwise submit_decision.\n"+mem.compact(dict(evidence=records,pending_tools=pending,evidence_ids=list(m.store),remaining_requests=8-m.env.calls)))]
def decode(r):
    return old.decode(dict(content=json.dumps(r)),"stop_sequence")[0]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--prior-run",type=Path,required=True)
    p.add_argument("--memory-run",type=Path,required=True)
    a=p.parse_args()
    root=a.prior_run.expanduser().resolve();mr=a.memory_run.expanduser().resolve()
    require(mr.parent==root.parent and mr.name.startswith("TL-M001E-"),"invalid memory run")
    report=json.loads((mr/"report.json").read_text())
    require(report["offline_gate"] and report["paths"]==72 and report["exact_historical_replay"]==29 and report["inference_calls"]==0,"M001E gate")
    cases=paid.load(root)
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    renderer=get_renderer(model_info.get_recommended_renderer_name(paid.MODEL),get_tokenizer(paid.MODEL))
    def tokens(h):return len(renderer.build_generation_prompt(h).to_ints())
    rows=[];keys=[];paths=[];rejects=Counter()
    for name,b,label in cases:
        cut=b[-1].end
        # Exhaustive paths through the autonomous controller, including strict decoder.
        for order in itertools.permutations(old.TOOLS[1:]):
            m=mem.Memory(b,cut);sizes=[tokens(m.prompt())]
            for t in order:
                req=decode(dict(tool=t,args={}));require(req is not None,"decoder")
                m.step(req);sizes.append(tokens(m.prompt()))
            final=dict(deepcopy(label),evidence_ids=list(m.store))
            require(m.step(decode(dict(tool="submit_decision",args=final)))["accepted"],"valid mock rejected")
            paths.append(dict(case=name,order=order,peak=max(sizes)))
        # Paired one-shot comprehension with identical evidence and same tool order.
        m=mem.Memory(b,cut)
        for t in old.TOOLS[1:]:m.step(dict(tool=t,args={}))
        expected=dict(deepcopy(label),evidence_ids=list(m.store))
        pair=[]
        for representation,h in (("packed",m.prompt()),("plain",plain_prompt(m))):
            n=tokens(h);pair.append((representation,n,h))
        # Do not silently truncate or change fixtures to make a control fit.
        eligible=all(n<=paid.MAX_INPUT for _,n,_ in pair)
        for representation,n,h in pair:
            rows.append(dict(case=name,representation=representation,input_tokens=n,paired_eligible=eligible,messages=h))
        keys.append(dict(case=name,expected=expected,context=label["context"],paired_eligible=eligible))
        # Mutations are exercised on the actual memory controller.
        for mutation in ("forge","omit","duplicate_id","zone","pattern","context","action","early","duplicate_tool","empty","truncated"):
            m=mem.Memory(b,cut)
            if mutation=="duplicate_tool":
                require(m.step(dict(tool="inspect_ohlc",args={}))=={"error":"duplicate"},"duplicate bypass")
            elif mutation in ("empty","truncated"):
                msg="" if mutation=="empty" else '{"tool":'
                req,_=old.decode(dict(content=msg),"stop_sequence" if mutation=="empty" else "malformed")
                require(req is None and "error" in m.step(req),"invalid response bypass")
            else:
                if mutation!="early":
                    for t in old.TOOLS[1:]:m.step(dict(tool=t,args={}))
                x=deepcopy(expected)
                if mutation=="forge":x["evidence_ids"][-1]="E99"
                if mutation=="omit":x["evidence_ids"].pop()
                if mutation=="duplicate_id":x["evidence_ids"][-1]="E1"
                if mutation=="zone":x["zones"]["5"][old.FAMILIES[0]].append(999)
                if mutation=="pattern":x["patterns"]["5"]=[] if x["patterns"]["5"] else ["bullish_fakey"]
                if mutation=="context":x["context"]="negative" if label["context"]!="negative" else "positive"
                if mutation=="action":x["action"]="monitor" if label["action"]!="monitor" else "investigate_conflict"
                req=decode(dict(tool="submit_decision",args=x))
                require(req is not None and not m.step(req)["accepted"],("mutation accepted",name,mutation))
            rejects[mutation]+=1
    require(len(paths)==72 and len(rows)==24 and sum(rejects.values())==132,"coverage")
    peak=max(r["peak"] for r in paths)
    require(peak<=paid.MAX_INPUT,"autonomous token envelope")
    paired=[r for r in rows if r["paired_eligible"]]
    require(len(paired)>0,"no paired controls fit")
    # Four requests per successful autonomous case; strict stop on errors.
    # Reserve up to four calls per case plus both eligible one-shot arms.
    calls=4*len(cases)+len(paired)
    reserved=4*len(cases)*(3*peak+10*paid.MAX_OUTPUT)+sum(3*r["input_tokens"]+10*paid.MAX_OUTPUT for r in paired)
    protocol=dict(model=paid.MODEL,scope="reused synthetic development fixtures; no independent expert labels",max_input=paid.MAX_INPUT,max_output=paid.MAX_OUTPUT,temperature=0,autonomous_max_calls_per_case=4,paired_cases=[k["case"] for k in keys if k["paired_eligible"]],excluded_control_cases=[k["case"] for k in keys if not k["paired_eligible"]],max_calls=calls,calculated_reservation_usd=reserved/1e7,paid_execution=False,acceptance=dict(packed_and_plain_each_correct="all eligible cases; exact decision match",autonomous_correct=12,grounded=12,invalid=0,duplicate=0,aliases=0),source_hashes={str(p):digest(p) for p in (root/"protocol.json",mr/"report.json",mr/"paths.json",mr/"replay.json")},code_hashes={p.name:digest(p) for p in Path(__file__).parent.glob("tl_*.py")})
    out=root.parent/datetime.now(timezone.utc).strftime("TL-M001F-%Y%m%dT%H%M%S%f");out.mkdir()
    for n,v in (("protocol",protocol),("prompts",rows),("answer_key",keys),("paths",paths)):
        (out/(n+".json")).write_text(json.dumps(v,indent=2))
    result=dict(cases=12,paired_cases=len(paired)//2,paired_contexts=dict(Counter(k["context"] for k in keys if k["paired_eligible"])),excluded_controls=protocol["excluded_control_cases"],autonomous_paths=72,mutation_rejections=sum(rejects.values()),max_autonomous_input=peak,max_calls_if_later_authorized=calls,calculated_reservation_usd=reserved/1e7,offline_gate=True,inference_calls=0,spend_usd=0)
    (out/"report.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2));print("Output:",out)
if __name__=="__main__":main()
