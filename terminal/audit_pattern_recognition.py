"""Offline shadow benchmark on a real manifest. No network, model or orders.
Counts structural alerts, not validated opportunities or trading performance.
"""
import argparse,json,tempfile
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from server import Lab
from pattern_recognition import recognize
def stamp(value):return int(datetime.fromisoformat(value).timestamp()*1000)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--manifest",required=True,type=Path)
    p.add_argument("--start",default="2026-11-30T14:30:00+00:00")
    p.add_argument("--end",default="2026-11-30T15:45:00+00:00")
    a=p.parse_args();start,end=stamp(a.start),stamp(a.end)
    if end<=start or end-start>86400000:raise SystemExit("invalid benchmark window")
    manifest=json.loads(a.manifest.read_text())
    counts=Counter();frame_counts=Counter();symbols=set();windows=Counter();examples=[];absi=[];scanned=0
    with tempfile.TemporaryDirectory() as d:
        lab=Lab(manifest,start,Path(d)/"audit.jsonl")
        for t in sorted({t for ts in lab.times.values() for t in ts if start<t<=end}):
            lab.cutoff=t
            for s in lab.feeds:
                for f in (5,15):
                    rows=lab.chart(s,f,22)["bars"]
                    if not rows or rows[-1]["end"]!=t:continue
                    scanned+=1
                    alerts=recognize(rows,t,f)
                    if alerts and s!="US:SPY":symbols.add(s);windows[t]+=1
                    for alert in alerts:
                        counts[alert["rule_id"]]+=1;frame_counts[str(f)]+=1
                        event=dict(symbol=s,**alert)
                        if len(examples)<10:examples.append(event)
                        if s=="US:ABSI" and alert["rule_id"]=="pattern.engulf_bull":absi.append(event)
    print("=== STRUCTURAL RECOGNITION AUDIT ===")
    print(json.dumps(dict(instruments=len(manifest),start=a.start,end=a.end,closed_frame_checks=scanned,alerts_by_rule=dict(counts),alerts_by_frame=dict(frame_counts),unique_trade_symbols_with_alerts=len(symbols),max_simultaneous_symbol_frame_alerts=max(windows.values(),default=0),absi_bullish_engulf_candidates=absi,examples=examples,paid_calls=0,methodology_verified=False,recall=None),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
