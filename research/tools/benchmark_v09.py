#!/usr/bin/env python3
"""Offline B002 candidate preparation. Private files remain on the local machine.
Candidates are NOT certified blind: manually screen annotation, near-duplicate,
same-event and future-information leakage and adjudicate expert replies first.
"""
import argparse
import hashlib
import json
import random
import shutil
import sqlite3
from pathlib import Path

def read(path):
    return json.loads(path.read_text(encoding="utf8"))

def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")

def prepare(root, export, count, seed):
    prior = root / "benchmark_B001"
    excluded = {c["sha256"] for c in read(prior / "exam/charts.json")}
    excluded_ids = {c["source_message_id"] for c in read(prior / "restricted_answers/answers.json")}
    out = root / "benchmark_B002"
    if out.exists():
        raise ValueError("B002 already exists; preserve the original split")
    conn = sqlite3.connect((root / "research.sqlite").resolve().as_uri()+"?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT DISTINCT s.id AS message_id, s.date, i.path, i.sha256, e.expert
        FROM messages e JOIN messages s ON e.reply_to=s.id
        JOIN images i ON i.path=s.photo
        WHERE e.expert IN ('Abu Abdullah','Mod')
        AND COALESCE(s.expert,'')=''
        AND TRIM(COALESCE(e.text,''))!=''
        AND i.status='pending' AND COALESCE(i.batch,'')=''
        AND TRIM(COALESCE(i.sha256,''))!=''
        AND NOT EXISTS (
          SELECT 1 FROM images old WHERE old.sha256=i.sha256
          AND (COALESCE(old.status,'')!='pending' OR COALESCE(old.batch,'')!='')
        )
        AND NOT EXISTS (
          SELECT 1 FROM reviews r JOIN images old ON old.path=r.path
          WHERE old.sha256=i.sha256
        )
        ORDER BY s.date,s.id,e.expert
    """).fetchall()
    rng = random.Random(seed)
    chosen = []
    used = set(excluded)
    used_ids = set(excluded_ids)
    # Alternate experts and months; all dates and answers remain restricted.
    buckets = {}
    for r in rows:
        if r["sha256"] not in excluded and r["message_id"] not in excluded_ids:
            buckets.setdefault((r["expert"],r["date"][:7]),[]).append(r)
    for bucket in buckets.values():
        rng.shuffle(bucket)
    for expert in ("Abu Abdullah","Mod"):
        months = sorted(k for k in buckets if k[0]==expert)
        rng.shuffle(months)
        selected = 0
        while selected < count//2:
            progress = False
            for key in months:
                bucket = buckets[key]
                while bucket:
                    r = bucket.pop()
                    if r["sha256"] in used or r["message_id"] in used_ids:
                        continue
                    path = Path(r["path"])
                    source = next((p for p in [root/path,export/path,export/"photos"/path.name]
                        if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==r["sha256"]),None)
                    if source is None:
                        continue
                    from PIL import Image
                    try:
                        with Image.open(source) as im:
                            im.verify()
                    except Exception:
                        continue
                    chosen.append((dict(r),source))
                    used.add(r["sha256"])
                    used_ids.add(r["message_id"])
                    selected += 1
                    progress = True
                    break
                if selected == count//2:
                    break
            if not progress:
                raise ValueError("Insufficient verified candidates for "+expert)
    rng.shuffle(chosen)
    stage = out.with_name(out.name+".staging")
    stage.mkdir(exist_ok=False)
    try:
        (stage/"exam/images").mkdir(parents=True)
        (stage/"restricted").mkdir(mode=0o700)
        exam, answers = [], []
        for i,(r,source) in enumerate(chosen,1):
            cid = f"B002-{i:03d}"
            # Re-encode to remove metadata; retain original and exam hashes.
            from PIL import Image
            name = cid+".png"
            dest = stage/"exam/images"/name
            with Image.open(source) as im:
                im.convert("RGB").save(dest,format="PNG")
            digest = hashlib.sha256(dest.read_bytes()).hexdigest()
            exam.append({"id":cid,"file":"images/"+name,"sha256":digest})
            replies = conn.execute("""
                SELECT id,date,expert,text,edited FROM messages
                WHERE reply_to=? AND expert IN ('Abu Abdullah','Mod')
                AND TRIM(COALESCE(text,''))!='' ORDER BY date,id
            """,(r["message_id"],)).fetchall()
            answers.append({"id":cid,"source":r,"replies":[dict(x) for x in replies],
                            "screening":"pending","gold_status":"pending"})
        write(stage/"exam/manifest.json",exam)
        write(stage/"restricted/answers.json",answers)
        write(stage/"restricted/protocol.json",{"seed":seed,"count":count,
            "excluded_B001_hashes":len(excluded),"status":"candidate_only",
            "required":["annotation_screen","near_duplicate_screen","future_information_screen",
                        "course_example_overlap_screen","independent_gold_adjudication"]})
        stage.rename(out)
    except Exception:
        shutil.rmtree(stage)
        raise
    finally:
        conn.close()
    print(json.dumps({"candidates":len(exam),"status":"candidate_only",
                      "path":str(out),"api_cost":0},indent=2))

DIMENSIONS = {"candles":15,"zones":20,"patterns":20,"conditions":15,"entry":20,"explanation":10}

def score(gold, grades):
    # Grades are supplied by an independent reviewer after frozen predictions.
    # Unknown is excluded only by predeclared gold, never by the model or grader.
    g = {x["id"]:x for x in gold}
    p = {x["id"]:x for x in grades}
    if not g or len(g)!=len(gold) or len(p)!=len(grades) or set(g)!=set(p):
        raise ValueError("Missing, duplicate or unexpected case IDs")
    totals = {d:{"correct":0,"wrong":0,"abstain":0,"unknown":0} for d in DIMENSIONS}
    false_entries = 0
    for cid, case in g.items():
        if case.get("screening")!="clean" or case.get("gold_status")!="adjudicated":
            raise ValueError("Unscreened/unadjudicated case "+cid)
        if set(case["gradable"])!=set(DIMENSIONS) or set(p[cid]["grades"])!=set(DIMENSIONS):
            raise ValueError("Invalid dimension set")
        for d in DIMENSIONS:
            known = case["gradable"][d]
            grade = p[cid]["grades"][d]
            if type(known) is not bool:
                raise ValueError("Invalid gold gradability")
            if not known:
                if grade!="unknown": raise ValueError("Unknown gold must stay unknown")
            elif grade not in ("correct","wrong","abstain"):
                raise ValueError("Known gold cannot be excluded")
            totals[d][grade]+=1
        expected = case["entry_expected"]
        predicted = p[cid]["entry_predicted"]
        if expected not in ("eligible","not_eligible","unknown") or predicted not in ("eligible","not_eligible","abstain"):
            raise ValueError("Invalid entry label")
        if case["gradable"]["entry"] != (expected!="unknown"):
            raise ValueError("Entry gradability mismatch")
        if expected=="not_eligible" and predicted=="eligible":
            false_entries+=1
        if expected!="unknown":
            expected_grade = ("abstain" if predicted=="abstain" else
                              "correct" if predicted==expected else "wrong")
            if p[cid]["grades"]["entry"]!=expected_grade:
                raise ValueError("Entry grade mismatch")
    rates = {}
    for d,t in totals.items():
        n=t["correct"]+t["wrong"]+t["abstain"]
        rates[d]=t["correct"]/n if n else None
    weighted = sum(rates[d]*w for d,w in DIMENSIONS.items())/100 if all(v is not None for v in rates.values()) else None
    return {"cases":len(g),"dimensions":totals,"accuracy":rates,"weighted_accuracy":weighted,
            "false_positive_entries":false_entries,"note":"Reviewer-graded diagnostic; not profitability evidence."}

def main():
    a=argparse.ArgumentParser()
    s=a.add_subparsers(dest="action",required=True)
    p=s.add_parser("prepare")
    p.add_argument("--root",type=Path,default=Path.cwd())
    p.add_argument("--export",type=Path,required=True)
    p.add_argument("--count",type=int,default=20)
    p.add_argument("--seed",type=int,default=20261129)
    q=s.add_parser("score")
    q.add_argument("gold",type=Path)
    q.add_argument("grades",type=Path)
    x=a.parse_args()
    if x.action=="prepare":
        if x.count<2 or x.count%2: a.error("count must be positive and even")
        prepare(x.root.resolve(),x.export.resolve(),x.count,x.seed)
    else:
        print(json.dumps(score(read(x.gold),read(x.grades)),indent=2))
if __name__=="__main__":
    main()
