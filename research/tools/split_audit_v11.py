#!/usr/bin/env python3
"""Evidence-first holdout reservation and stratified audit; offline, local only."""
import argparse
import collections
import hashlib
import json
import random
import sqlite3
from pathlib import Path
from knowledge_v10 import classify, exclusions, EXPERTS

def read(p): return json.loads(p.read_text(encoding="utf8"))
def write(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding="utf8")
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def corpus(root):
    c=sqlite3.connect((root/"research.sqlite").resolve().as_uri()+"?mode=ro",uri=True)
    c.row_factory=sqlite3.Row
    try:
        rows={r["id"]:dict(r) for r in c.execute("SELECT id,date,expert,text,reply_to,photo,edited FROM messages")}
        imgs={r["path"]:dict(r) for r in c.execute("SELECT path,sha256,status,batch FROM images")}
    finally: c.close()
    edges=collections.defaultdict(set)
    for i,r in rows.items():
        if r["reply_to"] in rows:
            edges[i].add(r["reply_to"]);edges[r["reply_to"]].add(i)
    # Connect identical images, even if posted in different threads.
    first={}
    for i,r in rows.items():
        h=imgs.get(r["photo"],{}).get("sha256")
        if h:
            if h in first:
                j=first[h];edges[i].add(j);edges[j].add(i)
            else: first[h]=i
    def expand(seeds):
        seen=set(seeds);q=collections.deque(seen)
        while q:
            for j in edges[q.popleft()]:
                if j not in seen: seen.add(j);q.append(j)
        return seen
    ids,hashes,paths=exclusions(root)
    ids.update(i for i,r in rows.items() if r["photo"] in paths or
               imgs.get(r["photo"],{}).get("sha256") in hashes)
    return rows,imgs,expand,expand(ids)

def reserve(root,export,count,seed):
    from PIL import Image
    out=root/"benchmark_B003"
    if out.exists(): raise ValueError("B003 already exists; never redraw after inspection")
    rows,imgs,expand,blocked=corpus(root)
    options=collections.defaultdict(list)
    for i,r in rows.items():
        parent=rows.get(r["reply_to"],{})
        image=imgs.get(parent.get("photo"),{})
        if i in blocked or r["expert"] not in EXPERTS or parent.get("expert"):
            continue
        if not image.get("sha256") or image.get("status")!="pending" or image.get("batch"):
            continue
        if classify(r["text"])["tier"]!="high_candidate": continue
        options[r["expert"]].append((i,parent,image))
    rng=random.Random(seed)
    for values in options.values(): rng.shuffle(values)
    selected=[]
    for expert in EXPERTS:
        taken=0
        for i,p,img in options[expert]:
            if i in blocked or p["id"] in blocked: continue
            component=expand([i,p["id"]])
            if component & blocked: continue
            rel=Path(img["path"])
            src=next((x for x in (root/rel,export/rel,export/"photos"/rel.name)
                if x.is_file() and sha(x)==img["sha256"]),None)
            if src is None: continue
            try:
                with Image.open(src) as im: im.verify()
            except Exception: continue
            selected.append((i,p,img,src,component))
            blocked.update(component);taken+=1
            if taken==count//2: break
        if taken!=count//2: raise ValueError("Insufficient candidate components: "+expert)
    rng.shuffle(selected)
    stage=out.with_name(out.name+".staging")
    stage.mkdir(mode=0o700,exist_ok=False)
    (stage/"exam/images").mkdir(parents=True)
    (stage/"restricted").mkdir(mode=0o700)
    exam=[];gold=[];reserved=set()
    for k,(i,p,img,src,component) in enumerate(selected,1):
        cid=f"B003-{k:03d}";file=f"images/{cid}.png"
        dest=stage/"exam"/file
        with Image.open(src) as im: im.convert("RGB").save(dest)
        exam.append({"id":cid,"file":file,"sha256":sha(dest)})
        replies=[r for r in rows.values() if r["reply_to"]==p["id"] and r["expert"] in EXPERTS]
        gold.append({"id":cid,"source":{"message_id":p["id"],"path":img["path"],"sha256":img["sha256"]},
                     "replies":replies,"screening":"pending","gold_status":"pending"})
        reserved.update(component)
    write(stage/"exam/manifest.json",exam)
    write(stage/"restricted/answers.json",gold)
    write(stage/"restricted/reserved_ids.json",sorted(reserved))
    write(stage/"restricted/protocol.json",{"seed":seed,"count":count,"state":"reserved_candidates",
          "screening_required":["chart validity","annotations","future data","near duplicates","same event","course overlap"],
          "gold_required":"independent adjudication before predictions"})
    stage.rename(out)
    print(json.dumps({"reserved_candidates":len(exam),"reserved_component_messages":len(reserved),
                      "exam_manifest_sha256":sha(out/"exam/manifest.json"),"api_cost":0}))

def audit(root,out,seed,n):
    if not (root/"benchmark_B003/restricted/reserved_ids.json").is_file():
        raise ValueError("Reserve B003 before auditing learning material")
    rows,imgs,expand,blocked=corpus(root)
    blocked.update(read(root/"benchmark_B003/restricted/reserved_ids.json"))
    blocked=expand(blocked)
    buckets=collections.defaultdict(list)
    for i,r in rows.items():
        if i not in blocked and r["expert"] in EXPERTS:
            buckets[(r["expert"],classify(r["text"])["tier"])].append(i)
    rng=random.Random(seed);sample=[];summary=[]
    for (expert,tier),ids in sorted(buckets.items()):
        take=min(n,len(ids))
        summary.append({"expert":expert,"tier":tier,"population":len(ids),"sample":take})
        for i in rng.sample(sorted(ids),take):
            r=rows[i]
            sample.append({"id":i,"expert":expert,"tier":tier,"text":r["text"],
                           "photo_present":bool(r["photo"]),"parent":rows.get(r["reply_to"]),
                           "label":None,"reviewer":None})
    out.mkdir(mode=0o700,exist_ok=False)
    write(out/"audit_sample.json",sample)
    write(out/"audit_design.json",{"seed":seed,"strata":summary,"labels":["substantive","not_substantive","uncertain"]})
    print(json.dumps({"audit_cases":len(sample),"strata":summary,"api_cost":0},indent=2))

def audit_score(design,sample):
    groups=collections.defaultdict(list);seen=set()
    for x in sample:
        if x["id"] in seen or x["label"] not in ("substantive","not_substantive","uncertain") or not x.get("reviewer"):
            raise ValueError("Duplicate or unreviewed audit row")
        seen.add(x["id"]);groups[(x["expert"],x["tier"])].append(x)
    totals=collections.Counter();detail=[]
    expected={(s["expert"],s["tier"]) for s in design["strata"]}
    if set(groups)!=expected: raise ValueError("Strata mismatch")
    for s in design["strata"]:
        g=groups[(s["expert"],s["tier"])]
        if len(g)!=s["sample"] or not g: raise ValueError("Sample size mismatch")
        w=s["population"]/len(g)
        predicted=s["tier"] in ("high_candidate","review_candidate")
        counts=collections.Counter(x["label"] for x in g)
        for label,k in counts.items():
            key="uncertain" if label=="uncertain" else ("tp" if predicted else "fn") if label=="substantive" else ("fp" if predicted else "tn")
            totals[key]+=w*k
        detail.append({**s,"labels":dict(counts)})
    tp,fp,fn=totals["tp"],totals["fp"],totals["fn"]
    return {"estimated_counts":dict(totals),"precision_known":tp/(tp+fp) if tp+fp else None,
            "recall_known":tp/(tp+fn) if tp+fn else None,"strata":detail,
            "note":"Stratified point estimates; uncertain excluded, not confidence intervals."}

def main():
    a=argparse.ArgumentParser();s=a.add_subparsers(dest="action",required=True)
    p=s.add_parser("reserve");p.add_argument("--root",type=Path,default=Path.cwd());p.add_argument("--export",type=Path,required=True);p.add_argument("--count",type=int,default=60);p.add_argument("--seed",type=int,default=20261129)
    p=s.add_parser("audit");p.add_argument("--root",type=Path,default=Path.cwd());p.add_argument("--out",type=Path,required=True);p.add_argument("--per-stratum",type=int,default=15);p.add_argument("--seed",type=int,default=20261130)
    p=s.add_parser("audit-score");p.add_argument("design",type=Path);p.add_argument("sample",type=Path)
    x=a.parse_args()
    if x.action=="reserve":
        if x.count<2 or x.count%2: a.error("positive even count required")
        reserve(x.root.resolve(),x.export.resolve(),x.count,x.seed)
    elif x.action=="audit":
        if x.per_stratum<1: a.error("positive sample size required")
        audit(x.root.resolve(),x.out.resolve(),x.seed,x.per_stratum)
    else: print(json.dumps(audit_score(read(x.design),read(x.sample)),indent=2))
if __name__=="__main__":main()
