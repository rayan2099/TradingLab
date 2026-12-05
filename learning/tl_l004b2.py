"""B.2 offline development preparation. No inference or external calls.
Preserve A.4's relative 55-minute window and native 15m alignment.
Actual cutoffs advance by 15m, from 10:25 to 15:55 New York.
"""
import csv
import json
import random
import hashlib
from collections import defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
from tl_l004b import read_csv,verify,NY
from tl_l004a import qualifies
from tl_l004a4 import offline_tests

def normalize(root,dest):
    files=sorted(root.glob("*/5m.json"))
    assert len(files)==22
    count=0
    with dest.open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["symbol","end","o","h","l","c","v"])
        w.writeheader()
        for path in files:
            d=json.loads(path.read_text())
            assert d["timeframe"]=="5Min" and d["feed"]=="sip"
            assert d["symbol"]==path.parent.name
            seen=set()
            for b in d["bars"]:
                t=datetime.fromisoformat(b["t"].replace("Z","+00:00"))
                assert t.tzinfo is not None
                local=t.astimezone(NY)
                if not "2026-01-01"<=local.date().isoformat()<="2026-10-31":continue
                if local.weekday()>=5 or not 570<=local.hour*60+local.minute<960:continue
                assert local.minute%5==0 and local.second==0 and local.microsecond==0
                assert t not in seen
                seen.add(t)
                w.writerow(dict(symbol=d["symbol"],end=(t+timedelta(minutes=5)).astimezone(timezone.utc).isoformat(),**{k:b[k] for k in ("o","h","l","c","v")}))
                count+=1
    return count

def frames(bars,cutoff):
    offset=cutoff-55
    ends=range(offset+5,cutoff+1,5)
    if not all(k in bars for k in ends):return None
    five=[dict(bars[k],end=k-offset) for k in ends]
    agg=[]
    for i in range(0,9,3):
        c=five[i:i+3]
        agg.append(dict(end=c[-1]["end"],o=c[0]["o"],h=max(x["h"] for x in c),l=min(x["l"] for x in c),c=c[-1]["c"],v=sum(x["v"] for x in c)))
    return {5:five,15:agg}

def select(sessions):
    rng=random.Random(640059)
    days=defaultdict(dict)
    for (day,symbol),bars in sorted(sessions.items()):days[day][symbol]=bars
    pos=defaultdict(list);neg=defaultdict(list)
    windows=0;eligible=0;multi=0
    for day,market in sorted(days.items()):
        for cutoff in range(55,391,15):
            items=[]
            for s,b in sorted(market.items()):
                f=frames(b,cutoff)
                if f is not None:items.append((s,f))
            windows+=len(items)
            rng.shuffle(items)
            for i in range(0,len(items)-2,3):
                group=items[i:i+3]
                m={f"SIM_{chr(65+j)}":f for j,(_,f) in enumerate(group)}
                expected=[s for s,f in m.items() if qualifies(f)]
                if len(expected)>1:multi+=1;continue
                eligible+=1
                ep=dict(id=f"roll_{eligible:06}",cutoff=55,market=m,expected=expected)
                src=dict(id=ep["id"],date=day,actual_cutoff_minute=cutoff,window_start_minute=cutoff-55,symbols={s:group[j][0] for j,s in enumerate(m)})
                (pos if expected else neg)[day].append((ep,src))
    counts=dict(instrument_windows=windows,eligible_groups=eligible,multi_candidate_excluded=multi,candidate_groups=sum(map(len,pos.values())),negative_groups=sum(map(len,neg.values())),positive_dates=len(pos),negative_dates=len(neg))
    # Prioritize positive dates without negative cases, reserving negative dates.
    only=sorted(set(pos)-set(neg));shared=sorted(set(pos)&set(neg))
    rng.shuffle(only);rng.shuffle(shared)
    pd=(only+shared)[:8]
    nd=sorted(set(neg)-set(pd))
    if len(pd)<8 or len(nd)<4:return [],[],counts
    chosen=[rng.choice(pos[d]) for d in pd]+[rng.choice(neg[d]) for d in rng.sample(nd,4)]
    rng.shuffle(chosen)
    return [e for e,s in chosen],[s for e,s in chosen],counts

def main():
    offline_tests()
    root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L004B2-%Y%m%dT%H%M%S%f")
    root.mkdir(parents=True,exist_ok=False)
    source=Path.home()/"TradingLab_Data/alpaca_sip"
    dest=root/"full_session.csv"
    count=normalize(source,dest)
    sessions=read_csv(dest)
    cases,mapping,counts=select(sessions)
    print(json.dumps(dict(candles=count,sessions=len(sessions),**counts),indent=2))
    if not cases:raise SystemExit("Insufficient distinct dates; no inference.")
    verify(cases)
    assert len({s["date"] for s in mapping})==12
    for e,s in zip(cases,mapping):
        assert e["id"]==s["id"]
        cutoff=s["actual_cutoff_minute"]
        assert cutoff%15==10
        for alias,symbol in s["symbols"].items():
            assert e["market"][alias]==frames(sessions[s["date"],symbol],cutoff)
    (root/"fixtures.json").write_text(json.dumps(cases,indent=2))
    (root/"source_mapping.json").write_text(json.dumps(mapping,indent=2))
    protocol=dict(scope="development only; independence and source timestamp convention unverified",seed=640059,selection=counts,source=str(source),timestamp_assumption="original t is bar start; add five minutes",input_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),source_sha256={str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(source.glob("*/5m.json"))},code_sha256={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in ("tl_l004b2.py","tl_l004b.py","tl_l004a.py","tl_l004a2.py","tl_l004a3.py","tl_l004a4.py","tl_l004a_final.py","tl_l003.py","tl_l001.py")})
    (root/"protocol.json").write_text(json.dumps(protocol,indent=2))
    print("12 distinct-date scenarios validated; 8 positive, 4 negative.")
    print("Output:",root)
    print("OFFLINE ONLY. No inference. Provenance gate remains unresolved.")
if __name__=="__main__":main()
