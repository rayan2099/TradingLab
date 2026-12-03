"""Offline historical timing regression. Uses actual manifest data, no API or broker.
ABSI conditions are reconstructed from the earlier observation, not expert labels.
"""
import argparse,json,tempfile
from datetime import datetime,timezone
from pathlib import Path
from server import Lab
from opportunity_memory import plan,update
def stamp(h,m):return int(datetime(2026,11,30,h,m,tzinfo=timezone.utc).timestamp()*1000)
def clock(t):return datetime.fromtimestamp(t/1000,timezone.utc).isoformat()
def main():
    p=argparse.ArgumentParser();p.add_argument("--manifest",required=True,type=Path);a=p.parse_args()
    manifest=json.loads(a.manifest.read_text())
    entries=[x for x in manifest if x["market"]=="US" and x["symbol"]=="ABSI"]
    if len(entries)!=1:raise SystemExit("ABSI dataset missing or duplicated")
    symbol="US:ABSI";start=stamp(14,30)
    with tempfile.TemporaryDirectory() as d:
        lab=Lab(entries,start,Path(d)/"audit.jsonl",event_mode=True)
        refs=[dict(frame=f,price=9.59,bar_end=b["end"],kind="trigger",reason_ar="مرجع الرصد السابق") for f in (60,15,5,1440) for b in lab.chart(symbol,f,500)["bars"] if any(abs(b[k]-9.59)<=1e-6 for k in "ohlc")]
        if not refs:raise SystemExit("Prior level 9.59 not found in revealed candles; no fixture substituted")
        ref=max(refs,key=lambda x:x["bar_end"])
        base=dict(cutoff=start,decision="wait",levels=[ref])
        # Two policies: early review at breakout; full reported sequence as scheduling experiment.
        policies={"breakout_review":[dict(op="close_above",frame=15,price=9.59)],
                  "compound_review":[dict(op="close_above",frame=15,price=9.59),dict(op="touch",frame=5,price=9.59),dict(op="bullish_body_engulf",frame=5)]}
        states={k:plan(symbol,dict(base,timing_steps=v)) for k,v in policies.items()}
        legacy=plan(symbol,base);legacy_first=None
        print("Dataset digest verified; reference:",json.dumps(ref,ensure_ascii=False))
        for t in range(start+300000,stamp(15,30)+1,300000):
            lab.cutoff=t
            frames={f:lab.chart(symbol,f,21)["bars"] for f in (5,15)}
            recent=frames[5]
            if not recent or recent[-1]["end"]!=t:raise SystemExit("Missing 5-minute candle at "+clock(t))
            legacy=update(legacy,recent,t)
            if legacy_first is None and legacy["state"]=="review_due":legacy_first=clock(t)
            print(clock(t),json.dumps({k:recent[-1][k] for k in "ohlc"}))
            for k,old in list(states.items()):
                new=update(old,recent,t,frames);states[k]=new
                if new["timing_index"]!=old["timing_index"]:
                    print("STAGE",k,json.dumps(new["timing_evidence"][-1],ensure_ascii=False))
        result={k:dict(completed=m["timing_completed"],review_at=clock(m["last_event"]) if m["timing_completed"] else None,stages=m["timing_index"],evidence=m["timing_evidence"]) for k,m in states.items()}
        print("=== HISTORICAL TIMING AUDIT ===")
        print(json.dumps(dict(symbol=symbol,manifest_instruments=len(manifest),legacy_crossing_review_at=legacy_first,reported_previous_ai_review_at=clock(stamp(15,30)),policies=result,methodology_verified=False,paid_calls=0),ensure_ascii=False,indent=2))
        if not states["breakout_review"]["timing_completed"] or states["breakout_review"]["last_event"]!=stamp(14,45):raise SystemExit("Reported breakout cutoff not reproduced")
if __name__=="__main__":main()
