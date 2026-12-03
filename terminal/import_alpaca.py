"""Convert existing Alpaca SIP 5m files into strict, closed-session terminal datasets.
No network calls. Reject incomplete sessions; never fill missing bars.
"""
import argparse,json,hashlib,math
from pathlib import Path
from datetime import datetime,date,time,timedelta,timezone
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/New_York")
STEP=300000
def ms(t):return int(t.timestamp()*1000)
def convert(raw,start,end,early):
    if raw.get("feed")!="sip" or raw.get("timeframe")!="5Min":raise ValueError("not SIP 5Min")
    days={};seen=set()
    for b in raw["bars"]:
        t=datetime.fromisoformat(b["t"].replace("Z","+00:00")).astimezone(ET);d=t.date()
        if not start<=d<=end or t.weekday()>4:continue
        close=time(13) if d in early else time(16)
        if not time(9,30)<=t.time()<close:continue
        stamp=ms(t)
        if stamp in seen:raise ValueError("duplicate bar")
        seen.add(stamp)
        row={k:b[k] for k in "ohlcv"};row["t"]=stamp
        if any(type(row[k]) not in (int,float) or not math.isfinite(row[k]) for k in "ohlcv") or not 0<row["l"]<=min(row["o"],row["c"])<=max(row["o"],row["c"])<=row["h"] or row["v"]<0:raise ValueError("invalid OHLCV")
        days.setdefault(d,[]).append(row)
    rows=[];sessions=[];skipped=[]
    for d in sorted(days):
        a=ms(datetime.combine(d,time(9,30),ET));z=ms(datetime.combine(d,time(13) if d in early else time(16),ET))
        day=sorted(days[d],key=lambda b:b["t"])
        if [b["t"] for b in day]!=list(range(a,z,STEP)):skipped.append(str(d));continue
        rows.extend(day);sessions.append(dict(start=a,end=z))
    return rows,sessions,skipped
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",required=True);p.add_argument("--out",required=True);p.add_argument("--start",required=True,type=date.fromisoformat);p.add_argument("--end",required=True,type=date.fromisoformat);p.add_argument("--replay-date",required=True,type=date.fromisoformat);p.add_argument("--symbols",nargs="+");p.add_argument("--early-close",nargs="*",default=["2026-11-27","2026-12-24"]);a=p.parse_args()
    source=Path(a.source);out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    early={date.fromisoformat(d) for d in a.early_close};cut=ms(datetime.combine(a.replay_date,time(9,30),ET))
    symbols=a.symbols or sorted(x.name for x in source.iterdir() if x.is_dir())
    manifest=[];audit={}
    for s in symbols:
        if not s.isalnum():audit[s]="unsupported symbol";continue
        try:
            raw=json.loads((source/s/"5m.json").read_text())
            if raw.get("symbol")!=s:raise ValueError("symbol mismatch")
            rows,sessions,skipped=convert(raw,a.start,a.end,early)
            if not any(x["start"]==cut for x in sessions):raise ValueError("replay session incomplete")
            if not any(x["end"]<=cut for x in sessions):raise ValueError("no prior complete session")
            # Only admit symbols with the same complete sessions as the reference calendar.
            audit[s]={"sessions":len(sessions),"skipped_incomplete":skipped}
            data=dict(symbol=s,source="Alpaca historical SIP 5Min; regular sessions only; input adjustment per acquisition",rows=rows,sessions=sessions)
            path=out/(s+".json");path.write_text(json.dumps(data,allow_nan=False))
            manifest.append(dict(market="US",symbol=s,path=str(path.resolve()),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        except (OSError,ValueError,KeyError,TypeError) as e:audit[s]=str(e)
    if not manifest:raise SystemExit("no eligible datasets")
    # Union clocks may have gaps; only retain common session coverage, use SPY if available.
    reference=next((x for x in manifest if x["symbol"]=="SPY"),None)
    if reference:
        schedule=json.loads(Path(reference["path"]).read_text())["sessions"]
        manifest=[x for x in manifest if json.loads(Path(x["path"]).read_text())["sessions"]==schedule]
    else:
        raise SystemExit("SPY reference required; include SPY in source and symbol selection")
    if len(manifest)<2:raise SystemExit("no stock matches SPY session coverage")
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2));(out/"cutoff.txt").write_text(str(cut));(out/"audit.json").write_text(json.dumps(audit,indent=2))
    print("Eligible datasets:",len(manifest),"Replay cutoff:",cut,"Manifest:",out/"manifest.json")
if __name__=="__main__":main()
