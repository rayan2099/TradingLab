"""TL-L004B.1: historical transfer of the frozen A.4 investigation task.
Input: independently sourced, regular-session 5-minute OHLCV CSV, UTC bar END
timestamps, columns symbol,end,o,h,l,c,v. No downloads, trades or training.
The synthetic rising-close rule is NOT an Abu Abdullah entry rule.
"""
import argparse
import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from tl_l004a import qualifies
from tl_l004a2 import Controller
from tl_l004a4 import offline_tests
from tl_l004a_final import examine
import asyncio

NY=ZoneInfo("America/New_York")
def read_csv(path):
    sessions=defaultdict(dict)
    with path.open(newline="") as f:
        reader=csv.DictReader(f)
        if not {"symbol","end","o","h","l","c","v"}.issubset(reader.fieldnames or []):
            raise ValueError("CSV must contain symbol,end,o,h,l,c,v")
        for r in reader:
            t=datetime.fromisoformat(r["end"].replace("Z","+00:00"))
            if t.tzinfo is None:raise ValueError("Timezone required")
            local=t.astimezone(NY)
            minute=local.hour*60+local.minute-570
            if local.weekday()>=5 or minute<5 or minute>390 or minute%5 or local.second or local.microsecond:continue
            b={k:float(r[k]) for k in ("o","h","l","c","v")}
            if not all(math.isfinite(x) for x in b.values()) or not 0<b["l"]<=min(b["o"],b["c"])<=max(b["o"],b["c"])<=b["h"] or b["v"]<0:
                raise ValueError("Invalid OHLCV")
            key=(local.date().isoformat(),r["symbol"].strip().upper())
            if not key[1]:raise ValueError("Empty symbol")
            if minute in sessions[key]:raise ValueError("Duplicate bar")
            sessions[key][minute]=dict(end=minute,**b)
    return sessions

def make_cases(sessions):
    # Keep precisely the frozen 55-minute window and same task; no future bars.
    by_day=defaultdict(list)
    for (day,sym),bars in sorted(sessions.items()):
        if not all(k in bars for k in range(5,56,5)):continue
        five=[bars[k] for k in range(5,56,5)]
        fifteen=[]
        for i in range(0,9,3):
            c=five[i:i+3]
            fifteen.append(dict(end=c[-1]["end"],o=c[0]["o"],h=max(x["h"] for x in c),
                l=min(x["l"] for x in c),c=c[-1]["c"],v=sum(x["v"] for x in c)))
        by_day[day].append((sym,{5:five,15:fifteen}))
    rng=random.Random(640058)
    cases=[]; sources=[]
    for day,items in sorted(by_day.items()):
        rng.shuffle(items)
        for i in range(0,len(items)-2,3):
            group=items[i:i+3]
            market={f"SIM_{chr(65+j)}":frames for j,(_,frames) in enumerate(group)}
            expected=[s for s,f in market.items() if qualifies(f)]
            # The existing prompt explicitly assumes at most one qualifying symbol.
            if len(expected)>1:continue
            cases.append(dict(id=f"hist_{len(cases):04}",cutoff=55,market=market,expected=expected))
            sources.append(dict(id=cases[-1]["id"],date=day,
                symbols={s:group[j][0] for j,s in enumerate(market)}))
    # Predefined balanced transfer examination, no model outputs used for selection.
    pos=[i for i,e in enumerate(cases) if e["expected"]]
    neg=[i for i,e in enumerate(cases) if not e["expected"]]
    counts=dict(eligible=len(cases),candidate=len(pos),no_candidate=len(neg))
    if len(pos)<8 or len(neg)<4:return [],[],counts
    chosen=rng.sample(pos,8)+rng.sample(neg,4);rng.shuffle(chosen)
    return [cases[i] for i in chosen],[sources[i] for i in chosen],counts

def verify(cases):
    assert len(cases)==12 and sum(bool(e["expected"]) for e in cases)==8
    for e in cases:
        env=Controller(e)
        ids=[env.step(dict(tool="retrieve_knowledge",args={}))["evidence_id"]]
        for s,f in e["market"].items():
            assert [b["end"] for b in f[5]]==list(range(5,56,5))
            assert [b["end"] for b in f[15]]==[15,30,45]
            for frame in (5,15):
                ids.append(env.step(dict(tool="get_ohlcv",args=dict(symbol=s,frame=frame)))["evidence_id"])
        a=dict(symbol=e["expected"][0] if e["expected"] else None,
            verdict="candidate" if e["expected"] else "no_candidate",evidence_ids=ids,reason="oracle")
        assert env.judge(a)["accepted"]
        assert not env.judge(dict(a,evidence_ids=["forged"]))["accepted"]
    print("Historical cutoff and evidence oracle checks passed.")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--csv",type=Path,required=True)
    p.add_argument("--source",required=True,help="Provider, date range, provenance and bar-end convention")
    p.add_argument("--independent-data",action="store_true",help="Confirm data is not from Claude sealed examination")
    p.add_argument("--run-dir",type=Path)
    p.add_argument("--run-free",action="store_true")
    a=p.parse_args()
    if not a.independent_data:p.error("Independent data provenance confirmation required")
    if a.run_free and not a.run_dir:p.error("Offline validation required first")
    offline_tests()
    cases,sources,counts=make_cases(read_csv(a.csv))
    print(json.dumps(counts,indent=2))
    if not cases:raise SystemExit("Insufficient natural positives/negatives; no inference. Acquire independent data; never fabricate bars.")
    verify(cases)
    protocol=dict(scope="historical transfer of synthetic rule; not course mastery",source=a.source,
        input_sha256=hashlib.sha256(a.csv.read_bytes()).hexdigest(),
        max_requests=120,seed=640058,selection=counts,
        code_sha256={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest()
            for n in ("tl_l004a.py","tl_l004a2.py","tl_l004a3.py","tl_l004a4.py","tl_l004a_final.py","tl_l004b.py","tl_l003.py","tl_l001.py")})
    manifest=json.dumps(cases,indent=2)
    provenance=json.dumps(sources,indent=2)
    if a.run_dir:
        root=a.run_dir
        assert (root/"fixtures.json").read_text()==manifest
        assert (root/"source_mapping.json").read_text()==provenance
        assert json.loads((root/"protocol.json").read_text())==protocol
    else:
        root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L004B-%Y%m%dT%H%M%S%f")
        root.mkdir(parents=True,exist_ok=False)
        (root/"fixtures.json").write_text(manifest)
        (root/"source_mapping.json").write_text(provenance)
        (root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    print("Output:",root,flush=True)
    if not a.run_free:print("Offline only; no inference.");return
    with (root/"started.lock").open("x") as f:f.write("Single run only.\n")
    asyncio.run(examine(root,cases))
    # Frozen examiner reports synthetic scope by default; explicitly label transfer.
    report=json.loads((root/"report.json").read_text())
    report["scope"]=protocol["scope"]
    (root/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
