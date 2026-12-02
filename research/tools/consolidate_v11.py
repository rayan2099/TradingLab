#!/usr/bin/env python3
"""Local review queue and atomic rule validation. Never auto-approves semantics."""
import argparse
import collections
import json
from pathlib import Path
from knowledge_v10 import normalize

def read(p): return json.loads(p.read_text(encoding="utf8"))
def write(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding="utf8")
def records(p):
    with p.open(encoding="utf8") as f:
        for line in f:
            if line.strip(): yield json.loads(line)
def queue(root,run,out,limit):
    reserved=set(read(root/"benchmark_B003/restricted/reserved_ids.json"))
    rows=[]
    for c in records(run/"candidate_evidence.jsonl"):
        if c["id"] in reserved or any(x["id"] in reserved for x in c["reply_context"]): continue
        if c["tier"]=="high_candidate": rows.append(c)
    priority={"confirmation","exceptions","invalidation","positivity"}
    rows.sort(key=lambda c:(not bool(priority&set(c["topics"])),not c["direct_chart"],-len(c["cues"]),c["id"]))
    selected=rows[:limit]
    out.mkdir(mode=0o700,exist_ok=False)
    write(out/"evidence.json",selected)
    write(out/"review_template.json",[{"message_id":c["id"],"disposition":"pending","reviewer":None,"rules":[]} for c in selected])
    print(json.dumps({"queued":len(selected),"remaining_high_priority":len(rows)-len(selected),"approved":0,"api_cost":0}))
def consolidate(evidence,reviews,registry):
    by_id={x["id"]:x for x in evidence}
    course={x["id"] for x in registry["rules"]}
    if len(by_id)!=len(evidence) or len({x["message_id"] for x in reviews})!=len(reviews) or set(by_id)!={x["message_id"] for x in reviews}:
        raise ValueError("Evidence/review mismatch")
    rules=[];counts=collections.Counter();groups=collections.defaultdict(list)
    fields={"term","condition","conclusion","qualification","scope","quote","course_rule_ids","relationship"}
    for rev in reviews:
        mid=rev["message_id"];src=by_id[mid];state=rev["disposition"]
        if state not in ("pending","non_substantive","uncertain","candidate_rules"):
            raise ValueError("Invalid disposition")
        counts[state]+=1
        if state!="pending" and not str(rev.get("reviewer") or "").strip(): raise ValueError("Reviewer required")
        if state!="candidate_rules":
            if rev["rules"]: raise ValueError("Unexpected rules")
            continue
        if not rev["rules"]: raise ValueError("Missing rules")
        for i,r in enumerate(rev["rules"],1):
            if set(r)!=fields: raise ValueError("Rule schema mismatch")
            for k in fields-{"course_rule_ids"}:
                if not isinstance(r[k],str) or not r[k].strip(): raise ValueError("Missing "+k)
            if r["quote"] not in (src["text"] or ""): raise ValueError("Quote not in original expert text")
            if not isinstance(r["course_rule_ids"],list) or not set(r["course_rule_ids"])<=course:
                raise ValueError("Unknown course rule")
            if r["relationship"] not in ("supports","qualifies","possible_conflict","new_candidate","unresolved"):
                raise ValueError("Invalid relationship")
            if r["relationship"] in ("supports","qualifies","possible_conflict") and not r["course_rule_ids"]:
                raise ValueError("Course link required")
            rid=f"tg-{mid}-{i}"
            rules.append({**r,"id":rid,"source_message_id":mid,"expert":src["expert"],
                          "source_date":src["date"],"reviewer":rev["reviewer"],
                          "status":"pending_independent_approval","empirically_validated":False})
            key=tuple(normalize(r[k]) for k in ("term","condition","conclusion","qualification","scope"))
            groups[key].append(rid)
    return {"dispositions":dict(counts),"candidate_rules":rules,
            "exact_normalized_duplicate_groups":[v for v in groups.values() if len(v)>1],
            "possible_conflicts":[r["id"] for r in rules if r["relationship"]=="possible_conflict"],
            "approved_rules":0,"note":"Quote validation and reviewer labels do not prove semantic correctness."}
def main():
    a=argparse.ArgumentParser();s=a.add_subparsers(dest="action",required=True)
    p=s.add_parser("queue");p.add_argument("--root",type=Path,default=Path.cwd());p.add_argument("--run",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--limit",type=int,default=100)
    p=s.add_parser("consolidate");p.add_argument("--evidence",type=Path,required=True);p.add_argument("--reviews",type=Path,required=True);p.add_argument("--registry",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    x=a.parse_args()
    if x.action=="queue":
        if x.limit<1: a.error("Positive limit required")
        queue(x.root,x.run,x.out,x.limit)
    else:
        if x.out.exists(): raise ValueError("Output already exists")
        result=consolidate(read(x.evidence),read(x.reviews),read(x.registry))
        write(x.out,result)
        print(json.dumps({"candidate_rules":len(result["candidate_rules"]),"approved_rules":0,"possible_conflicts":len(result["possible_conflicts"])},indent=2))
if __name__=="__main__":main()
