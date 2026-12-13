from __future__ import annotations
from pathlib import Path
import json, os, collections, sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import deterministic_engine as de
from core.perception import mother_sequences, rows_of
from core.structural_trend import classify_structure
SYMS = ["AAPL","MSFT","NVDA","AMZN","META","GOOGL"]
DATA = os.path.expanduser("~/TradingLab_Data/alpaca_sip")
combo = collections.Counter(); reject = collections.Counter(); split = collections.Counter()
seen = set(); survivors = []
for s in SYMS:
    d = os.path.join(DATA, s)
    def load(fn):
        p = os.path.join(d, fn); return json.load(open(p)).get("bars",[]) if os.path.exists(p) else []
    fr = {15: de.normalize_rth_bars(load("15m.json"),15), 60: de.normalize_rth_bars(load("60m.json"),60), 1440: de.normalize_daily_bars(load("daily.json"))}
    b15 = fr[15]
    if len(b15) < 3: continue
    seqs = mother_sequences(b15, 15).get("sequences", [])
    for seq in rows_of(seqs):
        if seq.get("state") != "complete": continue
        shape = seq.get("shape","swept_low"); kind = "fakey" if shape=="swept_low" else "inside"
        combo["completed"] += 1
        mother = seq.get("mother","")
        if (s, mother, kind) in seen: combo["duplicate"] += 1; continue
        seen.add((s, mother, kind)); combo["unique"] += 1
        cutoff = seq.get("known_at_ms") or seq.get("completed_at_ms") or seq.get("end_ms")
        if not cutoff: continue
        dd = classify_structure(fr[1440], cutoff)["state"]
        dh = classify_structure(fr[60], cutoff)["state"]
        if dd=="ESTABLISHED_DOWN" and dh=="ESTABLISHED_DOWN": split["both_down"]+=1; reject["downtrend_both"]+=1; continue
        if dd=="ESTABLISHED_DOWN": split["daily_down_only"]+=1; reject["downtrend_daily"]+=1; continue
        if dh=="ESTABLISHED_DOWN": split["hourly_down_only"]+=1; reject["downtrend_hourly"]+=1; continue
        reject["passed_downtrend"]+=1; survivors.append({"symbol":s,"pattern":kind,"daily":dd,"60m":dh})
print(json.dumps({"completed":combo["completed"],"unique":combo["unique"],"duplicates":combo["duplicate"],
  "sequential_rejections":dict(reject),"downtrend_split":dict(split),"survivors":len(survivors)}, ensure_ascii=False, indent=1))
