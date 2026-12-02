import argparse,json
from pathlib import Path
from adaptive import Adaptive
from agent import digest
from platform_v3 import ScheduledPlatform
from qualification_v3 import investigate

class ResearchV3(Adaptive):
    def decide(self):
        c=self.candidates[0] if self.candidates else None
        evidence=investigate(self.p,c)
        self.emit('QUALIFICATION_EVIDENCE','Collect explicit rule-linked evidence; do not infer expert clearance.',evidence)
        decision={'cut':self.p.cut,'candidate':c,'qualification_evidence':evidence,'context':json.loads(json.dumps(self.context)),'decision':'ABSTAIN','risk_veto':True,'reasons':['expert semantic qualification unresolved','weekly context requires expert review','provider data not independently reconciled','no independently validated entry'],'rule_ids':['zone.buyer','method.entry','method.stop','volume.definition'],'approved_for_trading':False,'hypothetical_orders':0}
        self.decisions.append(decision);self.phase='advance'
        return self.emit('RISK_REVIEW','Keep unvalidated evidence distinct from entry authorization.',decision)

def main():
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,required=True);p.add_argument('--start',type=int,default=28);p.add_argument('--advances',type=int,default=50);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    plat=ScheduledPlatform.from_file(a.data,a.start);agent=ResearchV3(plat,a.out,(),a.advances)
    while not agent.done:agent.step()
    prev=None;count=0
    for line in (a.out/'events.jsonl').read_text().splitlines():
        e=json.loads(line);h=e.pop('sha256');count+=1
        assert e['seq']==count and e['prev_sha256']==prev and digest(e)==h;prev=h
    r=json.loads((a.out/'report.json').read_text());assert r['event_chain_head']==prev
    r.update(schema='tradinglab-v3-research',symbol=plat.symbol,integrity_check='passed',qualification_events=sum(e['action']=='QUALIFICATION_EVIDENCE' for e in agent.events),limitations=['file-based provider adapter; no external browser or live API connection','weekly unavailable without complete calendar','expert semantic labels remain unresolved','no trading authorization'])
    (a.out/'report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps({k:r[k] for k in ('schema','symbol','action_count','replay_advances','qualification_events','integrity_check','approved_for_trading')}))
if __name__=='__main__':main()
