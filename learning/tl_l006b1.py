"""L006B.1 offline replay and exact observation alias. No inference."""
import argparse,json
from pathlib import Path
from collections import Counter
from hashlib import sha256
from tl_l006b import parse,Env,fixtures,offline,TOOLS
from tl_l004a3 import visible
from tl_l003 import unique_object
ALIASES={"inspect_rules":"retrieve_rules"}
def decode(msg,term):
    req,status=parse(msg,term)
    if status=="parsed":return req,status
    if status!="invalid":return None,status
    try:raw=json.loads(visible(msg).strip(),object_pairs_hook=unique_object)
    except (ValueError,TypeError,AttributeError):return None,status
    if not isinstance(raw,dict) or set(raw)!={"tool","args"} or not isinstance(raw["tool"],str) or raw["tool"] not in ALIASES or raw["args"]!={}:return None,status
    canonical=dict(tool=ALIASES[raw["tool"]],args={})
    validated,st=parse({"content":json.dumps(canonical)},term)
    assert st=="parsed"
    return validated,"alias"
def recovery(status,used,calls):
    return status in ("invalid","invalid_json","empty","termination") and not used and calls<8
def tests():
    offline()
    good={"tool":"inspect_rules","args":{}}
    assert decode({"content":json.dumps(good)},"stop_sequence")==({"tool":"retrieve_rules","args":{}},"alias")
    bad=[dict(tool="inspect_rule",args={}),dict(tool="inspect_rules",args={"x":1}),dict(tool="inspect_rules",args=[]),dict(tool="trade",args={}),dict(good,extra=1)]
    for x in bad:assert decode({"content":json.dumps(x)},"stop_sequence")[0] is None
    assert decode({"content":'{"tool":"inspect_rules","tool":"trade","args":{}}'},"stop_sequence")[0] is None
    assert decode({"content":json.dumps(good)},"malformed")[0] is None
    for st in ("invalid","invalid_json","empty","termination"):
        assert recovery(st,False,3) and not recovery(st,True,3) and not recovery(st,False,8)
    assert not recovery("parsed",False,3) and not recovery("alias",False,3)
    _,b,_=fixtures()[0];e=Env(b,b[-1].end)
    r,_=decode({"content":json.dumps(good)},"stop_sequence")
    assert e.step(r)["evidence_id"]=="E1"
    assert e.step(dict(tool="retrieve_rules",args={}))=={"error":"duplicate"} and len(e.ledger)==1
    old=dict(e.ledger);assert e.step(None)=={"error":"invalid response"} and e.ledger==old
def replay(root):
    report=json.loads((root/"report.json").read_text())
    assert report["episodes"]==8 and report["accepted"]==6 and report["calls"]==30 and report["invalid"]==2 and not report["strict_pass"]
    protocol=json.loads((root/"protocol.json").read_text())
    from dataclasses import asdict
    from tl_l006b import PROMPT,RULES,FREE_MODEL
    assert protocol==dict(prompt=PROMPT,rules=RULES,model=FREE_MODEL,max_calls=64,fixtures=[dict(id=n,bars=[asdict(x) for x in b],label=y) for n,b,y in fixtures()])
    source=root/"actions.jsonl";raw=source.read_bytes()
    rows=[json.loads(x) for x in raw.splitlines()]
    assert len(rows)==30
    envs={n:Env(b,b[-1].end) for n,b,_ in fixtures()}
    counts=Counter();aliases=[];completed=[];seen=set()
    for row in rows:
        n=row["episode"];e=envs[n];assert n not in seen and row["turn"]==e.calls
        req,status=decode(row["message"],row["termination"])
        result=e.step(req);counts[status]+=1
        if status=="alias":
            assert row["request"] is None and row["parse_status"]=="invalid"
            assert result.get("evidence_id")=="E3" and e.ledger["E3"]=="retrieve_rules"
            aliases.append(dict(episode=n,turn=row["turn"],original=visible(row["message"]),canonical=req))
            seen.add(n)
        else:
            assert req==row["request"] and status==row["parse_status"] and result==row["response"],(n,row["turn"])
            if result.get("final"):
                assert result["accepted"];completed.append(n);seen.add(n)
    assert counts=={"parsed":28,"alias":2} and {x["episode"] for x in aliases}=={"Z06","Z07"} and len(completed)==6
    assert source.read_bytes()==raw
    return dict(replayed=30,unchanged=28,alias_resolved=2,completed_preserved=6,still_unfinished=2,original_gate="failed",inference_calls=0,source_sha256=sha256(raw).hexdigest(),aliases=aliases)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--prior-run",required=True,type=Path);a=p.parse_args()
    tests()
    print(json.dumps(replay(a.prior_run.expanduser()),indent=2),flush=True)
