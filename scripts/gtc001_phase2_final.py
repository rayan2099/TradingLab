from __future__ import annotations
from pathlib import Path
import json, os, collections, sys
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import deterministic_engine as de
from core.perception import mother_sequences, rows_of
from core.structural_trend import classify_structure
ET = ZoneInfo("America/New_York")
SYMS = ["AAPL","MSFT","NVDA","AMZN","META","GOOGL"]
DATA = os.path.expanduser("~/TradingLab_Data/alpaca_sip")
def cutoff_ms(candle_id):
    # candle id like "15m:2026-11-30T12:45" (ET) -> end ms
    iso = candle_id.split(":",1)[1]
    dt = datetime.strptime(iso, "%Y-%m-%dT%H:%M").replace(tzinfo=ET)
    return int(dt.timestamp()*1000) + 15*60_000
combo=collections.Counter(); reject=collections.Counter(); split=collections.Counter(); survivors=[]
seen=set()
for s in SYMS:
    d=os.path.join(DATA,s)
    def load(fn):
        p=os.path.join(d,fn); return json.load(open(p)).get("bars",[]) if os.path.exists(p) else []
    fr={15:de.normalize_rth_bars(load("15m.json"),15),60:de.normalize_rth_bars(load("60m.json"),60),1440:de.normalize_daily_bars(load("daily.json"))}
    if len(fr[15])<3: continue
    for seq in rows_of(mother_sequences(fr[15],15).get("sequences",[])):
        if seq.get("state")!="complete": continue
        combo["completed"]+=1
        kind="fakey" if seq.get("shape")=="swept_low" else "inside"
        key=(s, seq.get("mother"), kind)
        if key in seen: combo["duplicate"]+=1; continue
        seen.add(key); combo["unique"]+=1
        cid=seq.get("confirm_candle")
        if not cid: continue
        cut=cutoff_ms(cid)
        dd=classify_structure(fr[1440],cut)["state"]; dh=classify_structure(fr[60],cut)["state"]
        if dd=="ESTABLISHED_DOWN" and dh=="ESTABLISHED_DOWN": split["both_down"]+=1; reject["downtrend_both"]+=1; continue
        if dd=="ESTABLISHED_DOWN": split["daily_down_only"]+=1; reject["downtrend_daily"]+=1; continue
        if dh=="ESTABLISHED_DOWN": split["hourly_down_only"]+=1; reject["downtrend_hourly"]+=1; continue
        reject["passed_downtrend"]+=1; survivors.append({"symbol":s,"pattern":kind,"daily":dd,"60m":dh})
print(json.dumps({"completed":combo["completed"],"unique":combo["unique"],"duplicates":combo["duplicate"],
 "sequential_rejections":dict(reject),"downtrend_split":dict(split),"survivors":len(survivors),
 "survivor_details":survivors[:10]}, ensure_ascii=False, indent=1))
