import argparse,json
from pathlib import Path
from agent import digest
from alpaca_v4 import WeeklyPlatform
from run_v5 import ResearchV5
from semantic_v51 import DeepSeek,investigate

class Investigator(ResearchV5):
    def __init__(self,*args,ask,case_limit=2,**kwargs):
        super().__init__(*args,**kwargs);self.ask=ask;self.case_limit=case_limit;self.proposals=[];self.seen=set()
    def decide(self):
        c=self.candidates[0] if self.candidates else None
        if c and digest(c) not in self.seen and len(self.proposals)<self.case_limit:
            self.seen.add(digest(c)); result=investigate(self.p,c,self.ask)
            result['case_id']=digest({'symbol':self.p.symbol,'candidate':c,'cutoff':self.p.cutoff,'dataset':self.p.sha}) if hasattr(self.p,'sha') else digest({'symbol':self.p.symbol,'candidate':c,'cutoff':self.p.cutoff})
            self.proposals.append(result);self.emit('MODEL_INVESTIGATION','Unvalidated model proposal; never order authority.',result)
        return super().decide()

def main():
    p=argparse.ArgumentParser();p.add_argument('--v5-dir',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--symbols',nargs='+',default=['AAPL','MSFT','NVDA']);p.add_argument('--cases-per-symbol',type=int,choices=[1,2],default=2);p.add_argument('--execute-model',action='store_true');a=p.parse_args()
    if not a.execute_model:p.error('explicit --execute-model required; paid API calls')
    if len(set(a.symbols))!=len(a.symbols) or len(a.symbols)>3:p.error('1–3 distinct symbols required')
    for s in a.symbols:
        if s not in ('AAPL','MSFT','NVDA'):p.error('pilot symbols only')
        if not (a.v5_dir/s/'dataset.json').is_file():p.error('missing V5 dataset for '+s)
    ask=DeepSeek(limit=3*len(a.symbols)*a.cases_per_symbol);a.out.mkdir(parents=True,exist_ok=False);summary=[]
    for s in a.symbols:
        d=json.loads((a.v5_dir/s/'dataset.json').read_text());
        if d['symbol']!=s:raise ValueError('dataset symbol mismatch')
        platform=WeeklyPlatform(d,len(d['rows'])-50);agent=Investigator(platform,a.out/s,(),50,ask=ask,case_limit=a.cases_per_symbol)
        while not agent.done:agent.step()
        (a.out/s/'proposals.json').write_text(json.dumps(agent.proposals,ensure_ascii=False,indent=2))
        prev=None
        for i,line in enumerate((agent.out/'events.jsonl').read_text().splitlines(),1):
            e=json.loads(line);h=e.pop('sha256')
            if e['seq']!=i or e['prev_sha256']!=prev or digest(e)!=h:raise ValueError('event integrity failure')
            prev=h
        if json.loads((agent.out/'report.json').read_text())['event_chain_head']!=prev:raise ValueError('report integrity failure')
        summary.append({'integrity_check':'passed','symbol':s,'cases':len(agent.proposals),'valid_proposals':sum(x['status']=='proposal' for x in agent.proposals),'replay_advances':agent.advanced,'approved_for_trading':False})
    result={'symbols':summary,'calls':ask.calls,'usage':ask.usage,'semantic_accuracy':None,'independent_labels':0,'paper_orders':0,'approved_for_trading':False}
    (a.out/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
