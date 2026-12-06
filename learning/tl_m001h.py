"""TL-M001H: offline evidence projection and historical response replay.
No inference, training, trades or service client. Original evidence remains immutable.
"""
import argparse,itertools,json
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from copy import deepcopy
import tl_m001e as mem
import tl_m001b as revised
import tl_m001c_authorized as paid
import tl_l008 as old
import tl_m001f as f

require=mem.require
def read(p):return json.loads(p.read_text())
def rows(p):return [json.loads(s) for s in p.read_text().splitlines() if s.strip()]
def project(tool,raw):
    if tool=="retrieve_rules":return deepcopy(raw)
    require(tool in old.TOOLS,"unknown tool")
    out={}
    for frame,v in raw["result"].items():
        obs=v["observations"]
        if tool=="inspect_ohlc":
            obs=deepcopy(obs[-1:])
        elif tool=="inspect_structure":
            obs=[{k:deepcopy(x) for k,x in p.items() if k!="comparisons"} for p in obs]
        else:obs=deepcopy(obs)
        out[frame]=dict(closed_count=len(v["closed_ends"]),latest_closed_end=v["closed_ends"][-1] if v["closed_ends"] else None,observations=obs)
    return dict(evidence_id=raw["evidence_id"],result=out)

PREFIX=revised.PROMPT.split("Read the initial OHLC evidence below.",1)[0].replace("Eight requests maximum. Reserve last request for submit_decision.","Exactly four model requests maximum, including the final submission. Initial OHLC was retrieved by the controller.")
require("Eight requests maximum" not in PREFIX,"contradictory budget")
class Projection(mem.Memory):
    def prompt(self):
        records=[]
        for eid,v in self.store.items():
            require(mem.digest(v["raw"])==v["sha256"],"modified raw evidence")
            records.append(dict(id=eid,tool=v["tool"],evidence=project(v["tool"],v["raw"])))
        pending=[t for t in old.TOOLS if t not in self.env.ledger.values()]
        return [dict(role="user",content=PREFIX+
            "\nThe controller preserves full raw evidence separately. OHLC shows the latest closed candle per frame; structural observations list every confirmed pivot, all break/departure/return/invalidation timestamps, without redundant historical comparisons. Pattern primitives are unchanged. Null event times mean the event has not occurred in the observed history. Use the timestamps and latest candle to apply the retrieved rules yourself; no zone, pattern, context or action labels are supplied. Do not reconstruct historical candle comparisons. Return one concise JSON command. If pending tools exist, select one; otherwise immediately submit_decision. No additional calls are available in this screening protocol.\n"+
            mem.compact(dict(evidence=records,pending_tools=pending,evidence_ids=list(self.store),remaining_model_requests=5-self.env.calls)))]
    def archived(self,eid):
        v=self.store[eid]
        require(mem.digest(v["raw"])==v["sha256"],"modified evidence")
        return deepcopy(v["raw"])

def main():
    p=argparse.ArgumentParser();p.add_argument("--prior-run",required=True,type=Path);p.add_argument("--exam-run",required=True,type=Path);a=p.parse_args()
    root=a.prior_run.expanduser().resolve();exam=a.exam_run.expanduser().resolve()
    require(exam.parent==root.parent and exam.name.startswith("TL-M001F-"),"source path")
    cases=paid.load(root)
    protocol=read(exam/"protocol.json");pre=read(exam/"authorized_preflight.json")
    for n,h in pre["artifact_hashes"].items():
        require(Path(n).name==n and f.digest(exam/n)==h,"artifact mismatch")
    require(protocol["model"]==paid.MODEL and protocol["max_output"]==8192,"source model")
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    renderer=get_renderer(model_info.get_recommended_renderer_name(paid.MODEL),get_tokenizer(paid.MODEL))
    def tokens(h):return len(renderer.build_generation_prompt(h).to_ints())
    paths=[];archive=[];causal=duplicates=rejects=0
    for name,b,label in cases:
        for order in itertools.permutations(old.TOOLS[1:]):
            m=Projection(b,b[-1].end);baseline=mem.Memory(b,b[-1].end);sizes=[];original=[]
            for t in (*order,"submit_decision"):
                sizes.append(tokens(m.prompt()));original.append(tokens(baseline.prompt()))
                require(m.store==baseline.store,"raw evidence mismatch")
                require(5-m.env.calls==len([x for x in old.TOOLS if x not in m.env.ledger.values()])+1,"request accounting")
                for eid,v in m.store.items():require(m.archived(eid)==v["raw"],"archive retrieval")
                req=dict(tool=t,args=dict(deepcopy(label),evidence_ids=list(m.store)) if t=="submit_decision" else {})
                r,s=old.decode(dict(content=json.dumps(req)),"stop_sequence")
                require(s=="parsed" and m.step(r)==baseline.step(r),"controller mismatch")
            require(m.env.calls==5,"wrong request count")
            paths.append(dict(case=name,order=list(order),projected=sizes,packed=original))
            archive.append(dict(case=name,order=list(order),evidence=m.store))
        for q in b:
            m=Projection(b,q.end);n=Projection(old.closed(b,q.end),q.end)
            for t in old.TOOLS[1:]:m.step(dict(tool=t,args={}));n.step(dict(tool=t,args={}))
            require(m.prompt()==n.prompt() and m.store==n.store,"future leakage")
            causal+=1
        m=Projection(b,b[-1].end)
        for t in old.TOOLS:
            if t!="inspect_ohlc":m.step(dict(tool=t,args={}))
            before=deepcopy(m.store)
            require(m.step(dict(tool=t,args={}))=={"error":"duplicate"} and m.store==before,"duplicate")
            duplicates+=1
        for mutation in ("forge","omit","duplicate_id","zone","pattern","context","action","early","duplicate_tool","empty","truncated"):
            m=Projection(b,b[-1].end)
            if mutation=="duplicate_tool":
                require(m.step(dict(tool="inspect_ohlc",args={}))=={"error":"duplicate"},"duplicate")
            elif mutation in ("empty","truncated"):
                r,_=old.decode(dict(content="" if mutation=="empty" else '{"tool":'),"stop_sequence" if mutation=="empty" else "malformed")
                require(r is None and "error" in m.step(r),"malformed accepted")
            else:
                if mutation!="early":
                    for t in old.TOOLS[1:]:m.step(dict(tool=t,args={}))
                x=dict(deepcopy(label),evidence_ids=["E1","E2","E3","E4"])
                if mutation=="forge":x["evidence_ids"][-1]="E99"
                if mutation=="omit":x["evidence_ids"].pop()
                if mutation=="duplicate_id":x["evidence_ids"][-1]="E1"
                if mutation=="zone":x["zones"]["5"][old.FAMILIES[0]].append(999)
                if mutation=="pattern":x["patterns"]["5"]=[] if x["patterns"]["5"] else ["bullish_fakey"]
                if mutation=="context":x["context"]="negative" if label["context"]!="negative" else "positive"
                if mutation=="action":x["action"]="monitor" if label["action"]!="monitor" else "investigate_conflict"
                r,s=old.decode(dict(content=json.dumps(dict(tool="submit_decision",args=x))),"stop_sequence")
                require(s=="parsed" and not m.step(r)["accepted"],"mutation accepted")
            rejects+=1
    actions=rows(exam/"actions.jsonl");replay=[];counts=Counter()
    for r in actions:
        tok=r["sampled_tokens"];msg,term=renderer.parse_response(tok);req,status=old.decode(msg,term)
        require(str(term)==r["termination"] and status==r["parse_status"] and req==r["request"],"historical response replay mismatch")
        category="parsed" if status=="parsed" else "output_ceiling" if len(tok)>=8192 else "other_failure"
        counts[category]+=1
        replay.append(dict(case=r["case"],arm=r["arm"],turn=r["turn"],output_tokens=len(tok),termination=str(term),status=status,category=category,visible_chars=len(old.visible(msg) or "")))
    peak=max(max(x["projected"]) for x in paths);oldpeak=max(max(x["packed"]) for x in paths)
    require(len(paths)==72 and causal==336 and duplicates==48 and rejects==132 and len(actions)==66,"coverage mismatch")
    require(peak<oldpeak and peak<=paid.MAX_INPUT,"projection not reduced")
    out=root.parent/datetime.now(timezone.utc).strftime("TL-M001H-%Y%m%dT%H%M%S%f");out.mkdir()
    report=dict(offline_gate=True,paths=len(paths),causal_checks=causal,duplicate_checks=duplicates,mutation_rejections=rejects,raw_evidence_preserved=True,max_projected_input=peak,max_packed_input=oldpeak,mean_projected_input=sum(sum(x["projected"]) for x in paths)/288,mean_packed_input=sum(sum(x["packed"]) for x in paths)/288,historical_response_replay=len(replay),response_categories=dict(counts),other_failures=[x for x in replay if x["category"]=="other_failure"],inference_calls=0,spend_usd=0,scope="synthetic policy labels; model comprehension not tested; archive retrieval is controller-only")
    for n,v in (("report",report),("paths",paths),("archive",archive),("replay",replay),("protocol",dict(prompt=PREFIX,model=paid.MODEL,source_hashes={str(p):f.digest(p) for p in (root/"protocol.json",exam/"protocol.json",exam/"actions.jsonl",exam/"authorized_preflight.json")},code_sha256=f.digest(Path(__file__)),paid_execution=False))):
        (out/(n+".json")).write_text(json.dumps(v,indent=2))
    print(json.dumps(report,indent=2));print("Output:",out)
if __name__=="__main__":main()
