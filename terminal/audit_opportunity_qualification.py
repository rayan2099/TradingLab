"""Offline qualification benchmark, no API, no order execution."""
import argparse,json,tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from server import Lab
from pattern_recognition import recognize
from opportunity_qualification import evaluate,CONFIG,BULL
def stamp(s):
    d=datetime.fromisoformat(s)
    if d.tzinfo is None:raise ValueError("timezone required")
    return int(d.timestamp()*1000)
def main():
    p=argparse.ArgumentParser();p.add_argument("--manifest",required=True,type=Path);p.add_argument("--start",default="2026-11-30T14:30:00+00:00");p.add_argument("--end",default="2026-11-30T15:45:00+00:00");p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    start,end=stamp(a.start),stamp(a.end)
    if not 0<end-start<=86400000:raise SystemExit("invalid window")
    manifest=json.loads(a.manifest.read_text());counts=Counter();by_rule=Counter();priority_windows=Counter();all_windows=Counter();cases=[];checks=0;raw=0;raw_bull=0
    with tempfile.TemporaryDirectory() as d:
        lab=Lab(manifest,start,Path(d)/"audit.jsonl")
        for t in sorted({t for ts in lab.times.values() for t in ts if start<t<=end}):
            lab.cutoff=t
            for s in lab.feeds:
                frames={f:lab.chart(s,f,80)["bars"] for f in (5,15)}
                alerts=[]
                for f,rows in frames.items():
                    if rows and rows[-1]["end"]==t:
                        checks+=1;alerts.extend(recognize(rows,t,f))
                raw+=len(alerts);by_rule.update(x["rule_id"] for x in alerts)
                raw_bull+=sum(x["rule_id"] in BULL for x in alerts)
                if s=="US:SPY" or not any(x["rule_id"] in BULL for x in alerts):continue
                frames.update({f:lab.chart(s,f,80)["bars"] for f in (60,1440)})
                result=evaluate(s,frames,alerts,t)
                if result is None:continue
                counts[result["status"]]+=1;all_windows[t]+=1
                if result["status"]=="priority_review":priority_windows[t]+=1
                cases.append(result)
    summary=dict(instruments=len(manifest),start=a.start,end=a.end,closed_frame_checks=checks,raw_alerts=raw,raw_bullish_alerts=raw_bull,alerts_by_rule=dict(by_rule),consolidated_candidate_windows=len(cases),status_counts=dict(counts),peak_candidate_windows=max(all_windows.values(),default=0),peak_priority_windows=max(priority_windows.values(),default=0),priority_windows=counts["priority_review"],configuration=CONFIG,absi_cases=[x for x in cases if x["symbol"]=="US:ABSI"],paid_calls=0,methodology_verified=False,recall=None,precision=None)
    a.output.write_text(json.dumps(dict(summary=summary,cases=cases),ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps({k:v for k,v in summary.items() if k!="absi_cases"},ensure_ascii=False,indent=2));print("Full audit:",a.output)
if __name__=="__main__":main()
