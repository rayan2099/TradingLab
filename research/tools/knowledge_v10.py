#!/usr/bin/env python3
"""Offline, evidence-first Telegram triage. No network or automatic rule approval."""
import argparse
import collections
import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

EXPERTS = ("Abu Abdullah", "Mod")
TERMS = {
    "candles": ["شمع", "ابتلاع", "بالعه", "دوجي", "شهاب", "بين بار"],
    "volume": ["كميات", "بار كمي", "حجم التداول", "سيوله"],
    "gaps": ["فجوه", "فجوات", "قاب"],
    "zones": ["منطق", "دعم", "مقاوم", "مشترين", "بائعين", "فيبو", "قمه", "قاع", "تبادل ادوار"],
    "positivity": ["ايجابي", "سلبي", "انتفاء"],
    "bullish_patterns": ["انسايد", "ان سيد", "فيكي", "كسر وهمي", "داعم للصعود", "دايفرجنس ايجابي", "ابتلاعيه شرائيه"],
    "bearish_patterns": ["اختراق وهمي", "داعم للهبوط", "دايفرجنس سلبي", "شهاب ساقط", "ابتلاعيه بيعيه"],
    "confirmation": ["اغلاق", "اغلق", "تاكيد", "يكتمل", "يتحقق", "شرط"],
    "invalidation": ["فشل", "يلغي", "ينتفي", "انتفاء", "ابطال", "لم يغلق"],
    "exceptions": ["استثناء", "لكن", "الا اذا", "على الرغم", "بشرط", "لا يشترط"],
    "timeframes": ["فاصل", "فريم", "لحظي", "يومي", "اسبوعي", "شهري"],
    "risk": ["وقف", "مخاطر", "خساره", "راس المال"],
    "management": ["دخول", "خروج", "صفقه", "هدف", "جني", "تجزئه"],
    "corrections": ["غير صحيح", "غير دقيق", "الصحيح", "بالاصح", "التحديد", "لا نقول"],
}
CUES = ["لان", "لابد", "يجب", "اذا", "حتى", "ولكن", "لكن", "بشرط",
        "لا يكفي", "نحتاج", "الصحيح", "التحديد", "لا نقول", "بسبب",
        "نبحث", "لم يغلق", "اغلاق", "اغلق", "يكتمل", "انتفاء"]
SOCIAL = ["ما شاء الله", "ماشاء الله", "الله يبارك", "كفو", "بيض الله", "معوض خير", "وعليكم السلام"]
TRANS = str.maketrans({"أ":"ا","إ":"ا","آ":"ا","ٱ":"ا","ى":"ي","ة":"ه","ؤ":"و","ئ":"ي","ـ":""})
def normalize(value):
    return " ".join("".join(c for c in unicodedata.normalize("NFKC",value or "").translate(TRANS)
        if not unicodedata.combining(c)).lower().split())
def classify(value):
    s = normalize(value)
    hits = {k:[t for t in terms if t in s] for k,terms in TERMS.items()}
    hits = {k:v for k,v in hits.items() if v}
    cues = [t for t in CUES if t in s]
    words = re.findall(r"[\w]+",s)
    question = ("؟" in s or "?" in s or s.startswith(("ليش ","لماذا ","هل ")))
    if not words:
        tier = "empty"
    elif hits and cues and len(words)>=5 and not question:
        tier = "high_candidate"
    elif hits:
        tier = "review_candidate"
    elif any(t in s for t in SOCIAL):
        tier = "likely_social"
    else:
        tier = "unclassified"
    return {"tier":tier,"topics":sorted(hits),"matches":hits,"cues":cues,"question":question}

def read(p):
    return json.loads(p.read_text(encoding="utf8"))
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def exclusions(root):
    ids, hashes, paths = set(),set(),set()
    for directory, relative in [("benchmark_B001","restricted_answers/answers.json"),
                                ("benchmark_B002","restricted/answers.json"),
                                ("benchmark_B003","restricted/answers.json")]:
        f = root/directory/relative
        if not f.exists():
            if (root/directory).exists() or directory!="benchmark_B003":
                raise ValueError("Missing split manifest: "+str(f))
            continue
        for x in read(f):
            source=x.get("source",{})
            ids.add(x.get("source_message_id",source.get("message_id")))
            ids.update(r["id"] for r in x.get("expert_replies",x.get("replies",[])))
            if source.get("sha256"): hashes.add(source["sha256"])
            if source.get("path"): paths.add(source["path"])
        if directory=="benchmark_B001":
            for x in read(root/directory/"exam/charts.json"):
                hashes.add(x["sha256"]);paths.add(x["image_path"])
    ids.discard(None)
    return ids,hashes,paths

def run(root, out):
    if out.exists(): raise ValueError("Output exists; use a new directory")
    excluded, hashes, paths = exclusions(root)
    db=root/"research.sqlite"
    con=sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)
    con.row_factory=sqlite3.Row
    try:
        rows={r["id"]:dict(r) for r in con.execute(
            "SELECT id,date,expert,text,reply_to,photo,edited FROM messages")}
        children=collections.defaultdict(list)
        for r in rows.values():
            if r["reply_to"] in rows: children[r["reply_to"]].append(r["id"])
        image_index={r["path"]:dict(r) for r in con.execute("SELECT path,sha256,status,batch FROM images")}
        paths.update(p for p,r in image_index.items() if r["sha256"] in hashes)
        excluded.update(i for i,r in rows.items() if r["photo"] in paths)
        # Block whole connected reply components touching a reserved example.
        queue=collections.deque(excluded)
        while queue:
            i=queue.popleft()
            r=rows.get(i)
            if not r: continue
            for j in children[i]+([r["reply_to"]] if r["reply_to"] in rows else []):
                if j not in excluded: excluded.add(j);queue.append(j)
        totals=collections.Counter()
        topics={k:collections.Counter() for k in TERMS}
        by_expert=collections.Counter()
        candidates=[]
        stage=out.with_name(out.name+".staging")
        stage.mkdir(mode=0o700,parents=False,exist_ok=False)
        with (stage/"classification.jsonl").open("w",encoding="utf8") as f:
            for i,r in sorted(rows.items()):
                if r["expert"] not in EXPERTS: continue
                by_expert[r["expert"]]+=1
                if i in excluded:
                    result={"id":i,"expert":r["expert"],"tier":"reserved_split"}
                else:
                    result={"id":i,"expert":r["expert"],**classify(r["text"])}
                    for k in result["topics"]: topics[k][result["tier"]]+=1
                    if result["tier"] in ("high_candidate","review_candidate"):
                        # Bounded connected context, not an inferred same-chart link.
                        seen={i}; pending=collections.deque([(i,0)])
                        while pending and len(seen)<80:
                            j,depth=pending.popleft()
                            if depth>=4: continue
                            parent=rows[j]["reply_to"]
                            for nxt in sorted(children[j]+([parent] if parent in rows else [])):
                                if nxt not in seen and nxt not in excluded and len(seen)<80:
                                    seen.add(nxt);pending.append((nxt,depth+1))
                        context=[rows[j] for j in sorted(seen)]
                        direct=rows.get(r["reply_to"],{})
                        result["direct_chart"]=bool(direct.get("photo") and direct["photo"] in image_index)
                        candidates.append({**result,"text":r["text"],"date":r["date"],
                          "edited":r["edited"],"reply_context":context,
                          "context_limit":80,"context_depth":4,
                          "chart_links":[{"message_id":x["id"],"image":image_index[x["photo"]],
                            "relationship":"direct_parent" if x["id"]==r["reply_to"] else "thread_candidate"}
                            for x in context if x["photo"] in image_index],
                          "approval":"pending_semantic_review"})
                totals[result["tier"]]+=1
                f.write(json.dumps(result,ensure_ascii=False)+"\n")
        candidates.sort(key=lambda x:(x["tier"]!="high_candidate",not x["direct_chart"],-len(x["cues"]),x["id"]))
        with (stage/"candidate_evidence.jsonl").open("w",encoding="utf8") as f:
            for c in candidates: f.write(json.dumps(c,ensure_ascii=False)+"\n")
        report={"schema":"tradinglab-coverage-v10","expert_messages":sum(by_expert.values()),
                "by_expert":dict(by_expert),"tiers":dict(totals),
                "topics":{k:dict(v) for k,v in topics.items()},
                "candidate_count":len(candidates),"direct_chart_candidates":sum(c["direct_chart"] for c in candidates),
                "approved_rules":0,"mastery":None,"api_cost":0,
                "note":"Lexical triage only; topic counts overlap; no semantic approval or independent accuracy."}
        (stage/"coverage.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        stage.rename(out)
        print(json.dumps(report,ensure_ascii=False,indent=2))
    finally: con.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path.cwd())
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.root.resolve(),a.out.resolve())
if __name__=="__main__": main()
