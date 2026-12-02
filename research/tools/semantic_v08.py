#!/usr/bin/env python3
"""Offline source registry validation and semantic benchmark rubric.

This evaluates structured answers against authored reference assertions, not
market data, model profitability, or general technical-analysis definitions.
"""
import argparse
import json
from pathlib import Path

REGISTRY=Path(__file__).resolve().parents[1]/"COURSE_RULE_REGISTRY_V08.json"
CASES=Path(__file__).resolve().parents[1]/"SEMANTIC_TEST_CASES_V08.json"
def read(p):return json.loads(Path(p).read_text(encoding="utf8"))
def validate_registry(doc):
    if doc["schema"]!="tradinglab-expert-rules-v08":raise ValueError("Invalid registry schema")
    ids=set()
    for r in doc["rules"]:
        if set(r)!={"id","term","kind","condition","qualification","expert","source","status","empirically_validated"}:raise ValueError("Unexpected fields")
        if r["id"] in ids:raise ValueError("Duplicate rule ID")
        ids.add(r["id"])
        if r["expert"]!="Abu Abdullah" or r["status"]!="source_interpretation" or r["empirically_validated"] is not False:raise ValueError("Invalid provenance")
        if not all(isinstance(r[k],str) and r[k].strip() for k in ("id","term","kind","condition","qualification")):raise ValueError("Missing rule text")
        s=r["source"];a,b=s["lines"]
        if not s["document"] or type(a)!=int or type(b)!=int or not 1<=a<=b<=82:raise ValueError("Invalid transcript locator")
    if not ids:raise ValueError("Empty registry")
    return ids
def validate_cases(cases,rule_ids):
    ids=set()
    for c in cases:
        if set(c)!={"id","scenario","assertions","rule_ids"} or c["id"] in ids:raise ValueError("Invalid or duplicate case")
        ids.add(c["id"])
        if not c["rule_ids"] or not set(c["rule_ids"])<=rule_ids:raise ValueError("Unknown rule")
        if not c["assertions"] or not all(type(v)==bool for v in c["assertions"].values()):raise ValueError("Invalid assertions")
    return ids
def score(cases,predictions):
    truth={c["id"]:c["assertions"] for c in cases}
    if len(truth)!=len(cases) or len({p["id"] for p in predictions})!=len(predictions):raise ValueError("Duplicate IDs")
    if {p["id"] for p in predictions}!=set(truth):raise ValueError("Incomplete benchmark")
    correct=wrong=abstain=0;details=[]
    for p in predictions:
        expected=truth[p["id"]];actual=p["assertions"]
        if set(actual)!=set(expected):raise ValueError("Assertion keys differ")
        failures=[]
        for k,v in expected.items():
            a=actual[k]
            if a is None:abstain+=1;failures.append(k)
            elif type(a)!=bool:raise ValueError("Expected boolean or null")
            elif a==v:correct+=1
            else:wrong+=1;failures.append(k)
        details.append({"id":p["id"],"failures":failures})
    total=correct+wrong+abstain
    return {"correct":correct,"wrong":wrong,"abstained":abstain,"total":total,"accuracy":correct/total if total else None,"case_details":details,"note":"Authored synthetic semantic checks only; not independent chart or profitability evidence."}
def main():
    a=argparse.ArgumentParser();a.add_argument("--predictions");args=a.parse_args()
    ids=validate_registry(read(REGISTRY));cases=read(CASES)
    validate_cases(cases,ids)
    print(json.dumps(score(cases,read(args.predictions)) if args.predictions else {"rules":len(ids),"semantic_cases":len(cases),"status":"validated_structure_only"},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
