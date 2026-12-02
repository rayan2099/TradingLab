import argparse,json
from pathlib import Path
from datetime import date,datetime,timedelta
from terminal import ET
from agent import digest
from alpaca_v4 import Alpaca,dataset,WeeklyPlatform
from run_v3 import ResearchV3
from qualification_v5 import evaluate
from collections import Counter

class ResearchV5(ResearchV3):
    def decide(self):
        c=self.candidates[0] if self.candidates else None
        e=evaluate(self.p,c)
        self.emit('SEMANTIC_REVIEW','Recheck geometry and preserve unresolved expert gates.',e)
        d={'cut':self.p.cut,'candidate':c,'review':e,'decision':'ABSTAIN','risk_veto':True,'approved_for_trading':False,'hypothetical_orders':0}
        self.decisions.append(d);self.phase='advance';return self.emit('RISK_REVIEW','No authorization without validated expert conditions.',d)

def run_data(d,out):
    out.mkdir(parents=True,exist_ok=False);(out/'dataset.json').write_text(json.dumps(d,allow_nan=False));p=WeeklyPlatform(d,len(d['rows'])-50);a=ResearchV5(p,out/'research',(),50)
    while not a.done:a.step()
    prev=None;counts=Counter()
    for i,line in enumerate((a.out/'events.jsonl').read_text().splitlines(),1):
        e=json.loads(line);h=e.pop('sha256')
        if e['seq']!=i or e['prev_sha256']!=prev or digest(e)!=h:raise ValueError('event integrity failure')
        prev=h
        if e['action']=='SEMANTIC_REVIEW':
            for k,v in e['evidence']['gates'].items():counts[k+':'+v['state']]+=1
    r=json.loads((a.out/'report.json').read_text())
    if r['event_chain_head']!=prev:raise ValueError('report integrity failure')
    s={'symbol':d['symbol'],'schema':'tradinglab-v5','action_count':r['action_count'],'replay_advances':r['replay_advances'],'gates':dict(counts),'integrity_check':'passed','approved_for_trading':False,'paper_orders':0,'source':d['source']};r.update(s,limitations=['geometric support is not expert semantic validation','no calibrated volume labels or complete obstruction rules','no order execution']);(a.out/'report.json').write_text(json.dumps(r,indent=2));return s

def main():
    p=argparse.ArgumentParser();p.add_argument('--symbols',nargs='+',default=['AAPL','MSFT','NVDA']);p.add_argument('--data',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--end',type=date.fromisoformat,default=datetime.now(ET).date()-timedelta(days=datetime.now(ET).date().weekday()+1));a=p.parse_args()
    if a.data:results=[run_data(json.loads(a.data.read_text()),a.out/'offline')]
    else:
        a.out.mkdir(parents=True,exist_ok=False);client=Alpaca();results=[]
        for s in dict.fromkeys(a.symbols):
            try:results.append(run_data(dataset(client,s,a.end-timedelta(days=27),a.end),a.out/s))
            except Exception as e:results.append({'symbol':s,'error':type(e).__name__})
    (a.out/'summary.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2));raise SystemExit(int(any('error' in r for r in results)))
if __name__=='__main__':main()
