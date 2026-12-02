#!/usr/bin/env python3
"""Offline v0.6 pilot reconciliation. No API calls or budget mutations."""
import argparse, hashlib, json, pathlib, re, sqlite3
from collections import Counter
ROOT=pathlib.Path.cwd()
EXPERTS={"Abu Abdullah","Mod"}
def read(p): return json.loads(p.read_text(encoding="utf8"))
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj):
    t=p.with_suffix(p.suffix+".tmp")
    t.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf8")
    t.replace(p)
def interval(s):
    if not isinstance(s,str): return None
    s=s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩","0123456789")).strip().casefold()
    if s in {"d","1d","daily","يومي","يوم","يومية","day"}:return "1d"
    if s in {"w","1w","weekly","أسبوع","اسبوع","أسبوعي","اسبوعي","week"}:return "1w"
    if s in {"h","1h","hourly","ساعة","ساعه","ساعة واحدة"}:return "60m"
    m=re.fullmatch(r"(\d+)\s*(?:m|min|minutes?|د|دقيقة|دقائق|دقيقه)",s)
    if m and int(m[1]) in (1,2,3,5,10,15,20,30,45,60,90,120,180,240):return m[1]+"m"
    return None
def ticker(s):
    if not isinstance(s,str):return None
    s=s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩","0123456789")).strip()
    return s if re.fullmatch(r"[1-9][0-9]{3}",s) else None
def normalize(v):
    n=dict(v)
    n["ticker_normalized"]=ticker(v.get("ticker"))
    n["interval_normalized"]=interval(v.get("interval"))
    n["name_normalized"]=" ".join(v["name"].split()) if isinstance(v.get("name"),str) and v["name"].strip() else None
    flags=[]
    if v.get("ticker") and not n["ticker_normalized"]:flags.append("unrecognized_ticker")
    if v.get("interval") and not n["interval_normalized"]:flags.append("unrecognized_interval")
    if v.get("kind")!="chart":
        for k in ("ticker_normalized","interval_normalized","name_normalized"):
            if n[k] is not None:flags.append("nonchart_metadata:"+k)
            n[k]=None
    return n,flags
def records(path,expected):
    seen={}; errors=[]; duplicates=set(); usage=[]
    for i,line in enumerate(path.read_text(encoding="utf8").splitlines(),1):
        cid=None
        try:
            x=json.loads(line);cid=x["custom_id"]
            if cid not in expected:raise ValueError("unexpected request ID")
            if cid in seen:duplicates.add(cid);raise ValueError("duplicate request ID")
            seen[cid]=None
            r=x["response"];b=r["body"]
            usage.append(b.get("usage",{}))
            if r["status_code"]!=200 or b.get("status")!="completed":raise ValueError("incomplete API response")
            if b.get("model")!="gpt-5-mini-2025-08-07":raise ValueError("unexpected model")
            payload=json.loads("".join(c["text"] for o in b["output"] for c in o.get("content",[]) if c.get("type")=="output_text"))
            if not isinstance(payload,dict):raise ValueError("invalid payload")
            seen[cid]=payload
        except (ValueError,KeyError,TypeError,AttributeError) as e:errors.append({"line":i,"id":cid,"reason":str(e)})
    for cid in duplicates:seen[cid]=None
    for cid in expected-seen.keys():errors.append({"id":cid,"reason":"missing response"})
    return seen,errors,usage
def validate_visual(v):
    if not isinstance(v,dict):return False
    fields={"kind","name","ticker","interval","header_transcription","observations","uncertainties"}
    if set(v)!=fields or v["kind"] not in {"chart","schematic","market_scanner","order_screenshot","other","unreadable"}:return False
    return all(v[k] is None or isinstance(v[k],str) for k in ("name","ticker","interval","header_transcription")) and all(isinstance(v[k],list) and all(isinstance(x,str) for x in v[k]) for k in ("observations","uncertainties"))
def claim(c,sources,ids):
    if not isinstance(c,dict) or set(c)!={"message_id","quote","interpretation","status"}:return {"raw":c,"state":"invalid_schema"}
    mid=c["message_id"]
    if type(mid)!=int:return {"raw":c,"state":"invalid_id"}
    src=sources.get(mid,{})
    q=c["quote"]
    if src.get("expert") not in EXPERTS or not isinstance(q,str) or not q.strip() or q not in (src.get("text") or ""):return {"raw":c,"state":"invalid_source_quote"}
    if not isinstance(c["interpretation"],str) or not c["interpretation"].strip() or c["status"] not in ("conditional","confirmed","rejected","unclear"):return {"raw":c,"state":"invalid_schema"}
    relation="photo" if mid in ids else "direct_reply" if src.get("reply_to") in ids else "indirect"
    return dict(c,expert=src["expert"],relation=relation,edited=src.get("edited"),state="pending_semantic_review" if relation!="indirect" else "pending_link_review")
def reconcile(root,visual,paired,out):
    root=pathlib.Path(root);out=pathlib.Path(out)
    if out.exists():raise ValueError("Output exists; preserve prior reconciliation")
    manifest=root/"batches"/"B00002"/"manifest.json"
    cases=read(manifest)
    ids=[m["photo_message_ids"][0] for m in cases]
    if len(ids)!=20 or len(set(ids))!=20:raise ValueError("Expected exact 20-case pilot")
    vis,ve,vu=records(visual,{"img-"+str(i) for i in ids})
    txt,te,tu=records(paired,{"case-"+str(i) for i in ids})
    result=[]
    db=sqlite3.connect((root/"research.sqlite").resolve().as_uri()+"?mode=ro",uri=True)
    db.row_factory=sqlite3.Row
    with db:
        for m in cases:
            i=m["photo_message_ids"][0];pid=set(m["photo_message_ids"])
            entry=db.execute("SELECT sha256 FROM images WHERE path=?",(m["path"],)).fetchone()
            if not entry:raise ValueError("Image not indexed")
            img=(root/"batches"/"B00002"/m["local_file"]).resolve()
            if img.parent!=(root/"batches"/"B00002").resolve() or digest(img)!=entry[0]:raise ValueError("Original image integrity mismatch")
            sources={}
            for s in m["thread"]:
                row=db.execute("SELECT id,expert,text,reply_to,edited FROM messages WHERE id=?",(s["id"],)).fetchone()
                if not row or any(row[k]!=s.get(k) for k in ("expert","text","reply_to","edited")):raise ValueError("Source mismatch")
                sources[s["id"]]=dict(row)
            v=vis.get("img-"+str(i));t=txt.get("case-"+str(i));flags=[]
            if validate_visual(v):norm,flags=normalize(v)
            else:norm=None;flags.append("visual_missing_or_invalid")
            claims=[]
            if isinstance(t,dict) and set(t)=={"claims","uncertainties"} and isinstance(t["claims"],list) and isinstance(t["uncertainties"],list) and all(isinstance(z,str) for z in t["uncertainties"]):
                claims=[claim(c,sources,pid) for c in t["claims"]]
            else:flags.append("text_missing_or_invalid")
            if any(c["state"].startswith("invalid") for c in claims):flags.append("invalid_claim")
            if any(c["state"]=="pending_link_review" for c in claims):flags.append("indirect_claim")
            result.append({"photo_id":i,"path":m["path"],"sha256":entry[0],"visual":norm,"text_raw":t,"claims":claims,"flags":flags,"approval":"pending","reviewer":None})
    db.close()
    counts=Counter(c["state"] for r in result for c in r["claims"])
    report={"schema":"tradinglab-v06-offline-pilot","source_hashes":{"visual":digest(visual),"text":digest(paired),"manifest":digest(manifest)},"cases":result,"response_errors":{"visual":ve,"text":te},"usage":{"visual":vu,"text":tu},"summary":{"cases":len(result),"claim_states":dict(counts),"flagged_cases":sum(bool(r["flags"]) for r in result),"approved":0,"note":"Exact quotes are not proof of semantic correctness. No paid calls or accepted knowledge."}}
    write(out,report);print(json.dumps(report["summary"],ensure_ascii=False,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=pathlib.Path,default=ROOT)
    p.add_argument("--visual",type=pathlib.Path,required=True);p.add_argument("--paired",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True)
    a=p.parse_args();reconcile(a.root,a.visual,a.paired,a.out)
