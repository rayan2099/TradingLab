"""M001B offline protocol: deterministic initial OHLC retrieval, explicit contact
eligibility. No model sampling. Preserve L008 reference and strict decoder.
Fresh development shapes include active 15-minute zones. Not expert labels.
"""
import json
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
from collections import Counter
from hashlib import sha256
from copy import deepcopy
import tl_l008 as old

RULES=old.RULES.replace("Current contact uses latest CLOSED candle of each frame.","A zone is eligible for the submitted zones lists ONLY when the latest CLOSED candle of its own frame overlaps the full pivot range (latest low <= pivot high AND latest high >= pivot low). Previously established zones outside current contact remain structural observations, NOT submitted zones and NOT inputs to context. Apply all original departure, return and invalidation conditions as well. This is a provisional experimental eligibility policy, not a universal trading rule.")
PROMPT=old.PROMPT.replace("collect all four once, order of your choice.","OHLC has already been retrieved by the controller. Collect each of inspect_structure, inspect_patterns, retrieve_rules once in your chosen order. Do not request inspect_ohlc again.").replace("Environment ready. Begin investigation now. Return one nonempty executable request.","Read the initial OHLC evidence below. Return exactly one executable JSON request for a remaining tool. Final zones contain only qualifying currently contacted zones, not all established zones.")
class Env(old.Env):
    def initialize(self):
        if self.calls or self.ledger:raise ValueError("already initialized")
        result=self.step(dict(tool="inspect_ohlc",args={}))
        assert self.ledger=={"E1":"inspect_ohlc"}
        return [dict(role="user",content=PROMPT+"\nInitial controller-retrieved OHLC: "+json.dumps(result)+"\nEvidence IDs: "+json.dumps(list(self.ledger)))]
    def step(self,r):
        result=super().step(r)
        if r and r["tool"]=="retrieve_rules" and "evidence_id" in result:result["result"]=RULES
        return result

def expand15(path):
    # Three valid 5m candles per 15m OHLC, preserving endpoints exactly.
    return [q for o,h,l,c in path for q in ((o,h,l,o),(o,max(o,c),min(o,c),c),(c,c,c,c))]
def fixtures():
    # Novel paths, not price translations of the previous eight cases.
    paths=[
      [(80,84,77,81),(81,88,73,76),(76,85,75,84),(89,93,89,91),(91,96,86,94),(94,95,82,83),(83,92,81,90)],
      [(210,214,205,212),(212,224,208,220),(220,222,211,213),(203,205,199,201),(201,219,200,217),(217,220,207,209),(209,213,202,204)],
      [(45,50,41,43),(43,48,42,46),(46,49,40,44),(44,53,43,52),(52,56,51,55)],
      [(95,101,91,98),(98,100,94,95),(95,99,91,97),(97,104,95,103)],
      [(120+i,124+i,118+i,122+i) for i in range(12)],
      expand15([(80,84,77,81),(81,88,73,76),(76,85,75,84),(89,93,89,91),(91,96,86,94),(94,95,82,83),(83,92,81,90)]),
      expand15([(210,214,205,212),(212,224,208,220),(220,222,211,213),(203,205,199,201),(201,219,200,217),(217,220,207,209),(209,213,202,204)]),
      expand15([(45,50,41,43),(43,48,42,46),(46,49,40,44),(44,53,43,52)]),
    ]
    return [("K%02d"%(i+1),b,old.reference(b,b[-1].end)) for i,p in enumerate(paths) for b in [old.bars(p)]]

def verify():
    assert RULES!=old.RULES
    cases=fixtures()
    contexts=Counter(p["context"] for _,_,p in cases)
    higher=sum(any(p["zones"]["15"].values()) for _,_,p in cases)
    higher_patterns=sum(bool(p["patterns"]["15"]) for _,_,p in cases)
    assert higher>=2 and higher_patterns>=1
    assert len({tuple((q.o,q.h,q.l,q.c) for q in b) for _,b,_ in cases})==8
    rejects=causal=0
    # Preserve old reference behavior, including the exact J08 negative anchor.
    assert old.fresh()[-1][2]["context"]=="negative"
    for name,b,p in old.fresh()+cases:
        for q in b:
            assert old.reference(b,q.end)==old.reference(old.closed(b,q.end),q.end)
            causal+=1
        for mutation in ("valid","forged","missing","duplicate_id","zone","pattern","context","action"):
            e=Env(b,b[-1].end);h=e.initialize()
            assert len(h)==1 and "E1" in h[0]["content"]
            for t in old.TOOLS[1:]:e.step(dict(tool=t,args={}))
            a=dict(deepcopy(p),evidence_ids=list(e.ledger))
            if mutation=="forged":a["evidence_ids"][-1]="E99"
            if mutation=="missing":a["evidence_ids"].pop()
            if mutation=="duplicate_id":a["evidence_ids"][-1]=a["evidence_ids"][0]
            if mutation=="zone":a["zones"]["5"][old.FAMILIES[0]].append(999)
            if mutation=="pattern":a["patterns"]["5"]=[] if a["patterns"]["5"] else ["bullish_fakey"]
            if mutation=="context":a["context"]="positive" if p["context"]!="positive" else "negative"
            if mutation=="action":a["action"]="monitor" if p["action"]!="monitor" else "investigate_conflict"
            r,s=old.decode(dict(content=json.dumps(dict(tool="submit_decision",args=a))),"stop_sequence")
            assert s=="parsed" and e.step(r)["accepted"]==(mutation=="valid"),(name,mutation)
            rejects+=mutation!="valid"
        e=Env(b,b[-1].end);e.initialize()
        assert e.step(dict(tool="inspect_ohlc",args={}))=={"error":"duplicate"}
        try:e.initialize()
        except ValueError:pass
        else:raise AssertionError("duplicate bootstrap")
        assert old.decode(dict(content=""),"stop_sequence")[0] is None
    return dict(fresh_cases=8,contexts=dict(contexts),active_15m_cases=higher,pattern_15m_cases=higher_patterns,regression_cases=8,rejected_mutations=rejects,causal_checks=causal,inference_calls=0)
def main():
    report=verify()
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-M001B-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    protocol=dict(model="thinkingmachines/Inkling-2-Small",prompt=PROMPT,rules=RULES,scope="offline only; development fixtures with related 5m/15m shapes; policy-generated labels",fixtures=[dict(id=n,bars=[asdict(q) for q in b],label=p) for n,b,p in fixtures()],code_sha256={p.name:sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.glob("tl_*.py")},paid_execution=False)
    (root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    (root/"offline_report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2));print("Output:",root)
if __name__=="__main__":main()
