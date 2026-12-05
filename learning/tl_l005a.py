"""L005A offline controlled competency fixtures, not an entry strategy.
Context is stipulated expert-like evidence in synthetic exercises, not a zone detector.
No inference, network, training or production integration.
"""
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from datetime import datetime,timezone

RULES={
 "context":"Positive zone permits search, not direct entry; same or larger frame allowed.",
 "fakey":"Mother, immediate inside child, subsequent downside break (wick or close), then close above mother high.",
 "confluence":"Multiple supported patterns strengthen context; do not imply probability or entry.",
}
def bar(i,o,h,l,c):
    assert l<=min(o,c)<=max(o,c)<=h
    return dict(id="B"+str(i),end=i*5,o=o,h=h,l=l,c=c)
def fixture(name,kind,context,extra=False):
    a=bar(1,104,106,99,101)
    b=bar(2,101,103,100,102) if kind!="no_child" else bar(2,101,107,100,102)
    c=bar(3,102,103,96,100 if kind=="wick" else 98)
    d=bar(4,c["c"],108,97,104 if kind=="unconfirmed" else 107)
    bars=[a,b,c,d]
    return dict(id=name,cutoff=20,bars=bars,context=context,
        other_pattern=dict(name="bullish_body_engulfing",reference=["B3","B4"]) if extra else None)
def context(state="positive",frame=5):
    return dict(state=state,frame=frame,origin="stipulated synthetic context; not independently detected")
def fixtures():
    # Paired cases differ in one material condition wherever possible.
    return [
      (fixture("G01","unconfirmed",context()),"incomplete","monitor",False),
      (fixture("G02","close",context()),"complete","investigate",False),
      (fixture("G03","wick",context()),"complete","investigate",False),
      (fixture("G04","close",context(frame=15)),"complete","investigate",False),
      (fixture("G05","no_child",context()),"not_fakey","investigate",False),
      (fixture("G06","unconfirmed",context(frame=15)),"incomplete","monitor",False),
      (fixture("G07","close",context(),True),"complete","investigate",True),
      (fixture("G08a","close",context("unknown")),"complete","investigate_context",False),
      (fixture("G08b","close",context("conflict")),"complete","investigate_context",False),
    ]
def oracle(f):
    a,b,c,d=f["bars"]
    inside=b["h"]<=a["h"] and b["l"]>=a["l"]
    broken=c["l"]<a["l"]
    confirmed=d["c"]>a["h"]
    status="not_fakey" if not inside else "complete" if broken and confirmed else "incomplete"
    state=f["context"]["state"]
    action="investigate_context" if state!="positive" else "monitor" if status=="incomplete" else "investigate"
    extra=f["other_pattern"]
    # Only score the separately supplied corroboration question, not all possible overlapping patterns.
    confluence=bool(status=="complete" and extra and c["c"]<c["o"] and d["c"]>d["o"]
                    and d["o"]<=c["c"] and d["c"]>=c["o"])
    return dict(status=status,action=action,confluence=confluence)
class Environment:
    def __init__(self,f):
        self.f=deepcopy(f);self.ledger={};self.calls=0
    def tool(self,name):
        if self.calls>=10:raise ValueError("budget")
        self.calls+=1
        if name=="inspect_ohlc":
            result=[b for b in self.f["bars"] if b["end"]<=self.f["cutoff"]]
        elif name=="inspect_context":result=self.f["context"]
        elif name=="inspect_other_pattern":result=self.f["other_pattern"]
        elif name=="retrieve_rules":result=RULES
        else:raise ValueError("unknown tool")
        eid="E"+str(self.calls)
        self.ledger[eid]=(name,deepcopy(result))
        return dict(evidence_id=eid,result=deepcopy(result))
    def judge(self,decision):
        if self.calls>=10:return False
        self.calls+=1
        if not isinstance(decision,dict) or set(decision)!={"status","action","confluence","evidence_ids"}:return False
        ids=decision["evidence_ids"]
        if not isinstance(ids,list) or not all(isinstance(x,str) for x in ids):return False
        if len(ids)!=len(set(ids)) or any(x not in self.ledger for x in ids):return False
        required={"inspect_ohlc","inspect_context","inspect_other_pattern","retrieve_rules"}
        if {self.ledger[x][0] for x in ids}!=required:return False
        if len([b for b in self.f["bars"] if b["end"]<=self.f["cutoff"]])!=4:return False
        expected=oracle(self.f)
        return type(decision["confluence"]) is bool and all(decision[k]==v for k,v in expected.items())
def tests():
    count=0
    for f,status,action,confluence in fixtures():
        target=dict(status=status,action=action,confluence=confluence)
        assert oracle(f)==target,(f["id"],oracle(f),target)
        def env_and_decision():
            e=Environment(f)
            ids=[e.tool(t)["evidence_id"] for t in ("inspect_ohlc","inspect_context","inspect_other_pattern","retrieve_rules")]
            return e,dict(target,evidence_ids=ids)
        e,d=env_and_decision();assert e.judge(d)
        for mutation in ("forge","omit","duplicate","trade","wrong_status","wrong_confluence","wrong_action"):
            e,d=env_and_decision()
            if mutation=="forge":d["evidence_ids"][-1]="E99"
            elif mutation=="omit":d["evidence_ids"].pop()
            elif mutation=="duplicate":d["evidence_ids"].append(d["evidence_ids"][0])
            elif mutation=="trade":d["action"]="enter"
            elif mutation=="wrong_status":d["status"]="incomplete" if status!="incomplete" else "complete"
            elif mutation=="wrong_confluence":d["confluence"]=not confluence
            else:d["action"]="monitor" if action!="monitor" else "investigate"
            assert not e.judge(d),(f["id"],mutation)
            count+=1
        future=deepcopy(f);future["cutoff"]=15
        e=Environment(future)
        ids=[e.tool(t)["evidence_id"] for t in ("inspect_ohlc","inspect_context","inspect_other_pattern","retrieve_rules")]
        assert len(e.ledger[ids[0]][1])==3
        assert not e.judge(dict(target,evidence_ids=ids))
        count+=1
    e=Environment(fixtures()[0][0])
    for _ in range(10):e.tool("retrieve_rules")
    try:e.tool("retrieve_rules")
    except ValueError:pass
    else:raise AssertionError("budget violation")
    return dict(positive_validator_cases=9,rejected_mutations=count,budget_test="passed",inference_calls=0)
def main():
    report=tests()
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L005A-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    data=json.dumps([f for f,*_ in fixtures()],indent=2)
    labels=json.dumps([dict(id=f["id"],status=s,action=a,confluence=c) for f,s,a,c in fixtures()],indent=2)
    (root/"fixtures.json").write_text(data)
    (root/"labels.json").write_text(labels)
    report.update(scope="synthetic development only; stipulated context; manually specified labels, not independent expert labels",
        fixture_sha256=sha256(data.encode()).hexdigest(),labels_sha256=sha256(labels.encode()).hexdigest(),
        code_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    (root/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2));print("Output:",root)
if __name__=="__main__":main()
