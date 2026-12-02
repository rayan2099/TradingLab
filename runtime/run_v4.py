import argparse,json,re
from datetime import date,timedelta,datetime
from pathlib import Path
from terminal import ET,STEP
from agent import digest
from alpaca_v4 import Alpaca,dataset,WeeklyPlatform
from run_v3 import ResearchV3

class ResearchV4(ResearchV3):
    def decide(self):
        e=super().decide()
        # Preserve parent event as emitted; V3 reason text is conservative, not a data quality assertion.
        return e

def run(client,symbol,start,end,out):
    d=dataset(client,symbol,start,end);out.mkdir();(out/'dataset.json').write_text(json.dumps(d,allow_nan=False))
    # Hold back the final 50 bars, including early-close sessions.
    warm=len(d['rows'])-50
    if warm<28:raise ValueError('insufficient warmup history')
    p=WeeklyPlatform(d,warm);a=ResearchV4(p,out/'research',(),50)
    while not a.done:a.step()
    prev=None
    for n,e in enumerate(a.events,1):
        e=dict(e);h=e.pop('sha256');assert e['seq']==n and e['prev_sha256']==prev and digest(e)==h;prev=h
    report=json.loads((a.out/'report.json').read_text());assert report['event_chain_head']==prev
    report.update(schema='tradinglab-v4-alpaca-research',symbol=symbol,feed='iex',integrity_check='passed',limitations=['IEX only, not consolidated volume','strict complete 5-minute intervals required; gaps are rejected','deterministic investigation, expert semantic qualification unresolved','historical replay, no orders or live execution'],weekly_bars_at_end=len(p.read_frame(10080)))
    (a.out/'report.json').write_text(json.dumps(report,indent=2));return {k:report[k] for k in ('symbol','action_count','replay_advances','integrity_check','approved_for_trading','weekly_bars_at_end')}

def main():
    p=argparse.ArgumentParser();p.add_argument('--symbols',nargs='+',default=['AAPL','MSFT','NVDA']);p.add_argument('--out',type=Path,required=True);p.add_argument('--end',type=date.fromisoformat,default=datetime.now(ET).date()-timedelta(days=datetime.now(ET).date().weekday()+1));a=p.parse_args();start=a.end-timedelta(days=27);a.out.mkdir(parents=True,exist_ok=False);client=Alpaca();results=[]
    for s in dict.fromkeys(a.symbols):
        if not re.fullmatch(r'[A-Z][A-Z0-9.\-]{0,9}',s):raise SystemExit('Invalid symbol')
        try:results.append(run(client,s,start,a.end,a.out/s))
        except Exception as e:results.append({'symbol':s,'error':type(e).__name__,'detail':str(e) if isinstance(e,(ValueError,RuntimeError)) else 'request or processing failed'})
        print(json.dumps(results[-1]),flush=True)
    (a.out/'summary.json').write_text(json.dumps(results,indent=2));raise SystemExit(1 if any('error' in r for r in results) else 0)
if __name__=='__main__':main()
