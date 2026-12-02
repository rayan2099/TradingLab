"""Bounded cloud-directed closed-bar research and shadow paper execution."""
import argparse, json, os, math, datetime, urllib.request, urllib.error
from pathlib import Path
from agent import Agent, ROOT, FRAMES, digest, pivots
from adaptive import ContextPlatform, history
from terminal import load
from reasoning import discover, BULL, volume_evidence

MAX_CALLS=100
MAX_ADVANCES=50
MAX_BYTES=24000
MAX_OUTPUT=2048
RECOVERY_OUTPUT=8192
class IncompleteResponse(ValueError): pass
RESERVE_LIMIT=.24
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
class Cloud:
    def __init__(self):
        self.key=os.environ.get('DEEPSEEK_API_KEY'); self.calls=0; self.reserve=0.; self.usage=[]; self.estimated=0.; self.recoveries=0; self.attempt_log=[]
        if not self.key: raise ValueError('DEEPSEEK_API_KEY missing')
        self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def __call__(self,payload):
        try:return self.request(payload,MAX_OUTPUT)
        except IncompleteResponse:
            # One bounded retry, same evidence, no market mutation.
            self.recoveries+=1
            return self.request(payload,RECOVERY_OUTPUT)
    def request(self,payload,limit):
        body=json.dumps(dict(model='deepseek-flash',thinking={'type':'enabled'},reasoning_effort='low',max_tokens=limit,response_format={'type':'json_object'},stream=False,messages=[dict(role='user',content=json.dumps(payload,ensure_ascii=False))]),ensure_ascii=False).encode()
        reserve=((len(body)+1000)*.3+limit*1.2)/1e6
        if len(body)>MAX_BYTES or self.calls>=MAX_CALLS or self.reserve+reserve>RESERVE_LIMIT: raise ValueError('request or planning budget exhausted')
        self.calls+=1;self.reserve+=reserve
        req=urllib.request.Request('https://api.deepseek.com/chat/completions',data=body,headers={'Authorization':'Bearer '+self.key,'Content-Type':'application/json'})
        with self.op.open(req,timeout=180) as r: raw=r.read(2_000_001)
        if len(raw)>2_000_000:raise ValueError('response too large')
        result=json.loads(raw);u=result['usage'];self.usage.append(u);self.estimated+=(u['prompt_tokens']*.3+u['completion_tokens']*1.2)/1e6
        if self.estimated>RESERVE_LIMIT:raise ValueError('estimated cost limit reached')
        ch=result['choices'][0]
        self.attempt_log.append(dict(attempt=self.calls,finish_reason=ch['finish_reason'],output_limit=limit,usage=u))
        if ch['finish_reason']=='length':raise IncompleteResponse('output token limit')
        if ch['finish_reason']!='stop':raise ValueError('incomplete response: '+str(ch['finish_reason']))
        return json.loads(ch['message']['content'])

PROMPT='''Act as a trainee of Abu Abdullah in a historical simulation, not as an authorized trader. Arabic explanations. Investigate independently; no future data. Daily context combines closed replay sessions with separate historical daily data; source reconciliation remains unverified. Weekly context includes only complete weeks. Treat supplied rules as provisional course interpretations, not proven profitable. Do not invent evidence. Start with top-down context. Choose one action per response. JSON exactly {"action":"...","args":{},"reason":"...","rule_ids":[],"evidence_ids":[]}. Actions: view {frame:10080|1440|60|15|5,window:3..36}; inspect {t: candle timestamp on current frame}; scan {} searches closed candles on current frame, only geometry; draw {price:number}; recall {id:string} retrieves previous observation; advance {n:1..3} exposes next closed bars, max 50 total; propose {candidate_id:string,stop:number,target:number} requests one experimental long shadow position, not authorization; close {} requests next-open shadow exit; finish {} ends examination. Evidence IDs must refer to previous tool observations. A proposal must cite a freshly scanned bullish candidate and views of all five frames, and explain النظرة الشمولية, منطقة صناع السوق, الموانع, الكميات, النموذج اللحظي, invalidation. If not qualified abstain by advance or finish. Stop and target are proposed research parameters, not proven expert rules. At most one simulated position, fractional shares, 1% maximum planned account risk, no leverage. Evaluate results honestly. No forced trades. No broker. Never request secrets. Prioritize investigation over output verbosity. Distinguish latest available closed candle on each frame from an inspected historical candle. Candidate known_at is its confirmation time, not the current replay time. Never describe a historical candidate as fresh. If no qualified current setup, advance rather than repeat stale scans. Refresh views whenever their closed-bar evidence changes; reuse unchanged evidence. A higher-frame bar is not stale simply because its next interval has not closed. Limit explanation to 2 concise sentences.'''
class Practical(Agent):
    def __init__(self,p,out,model):
        super().__init__(p,out,(),MAX_ADVANCES);self.model=model;self.obs={};self.candidates_by_id={};self.frames_seen=set();self.view_ids={};self.scan_ids={};self.pos=None;self.pending_order=None;self.trades=[];self.requests=[];self.start=p.cut;self.cash=1000/3.75;self.initial_cash=self.cash;self.failure=None;self.last=None;self.advances=0;self.finished=False;self.scan_cache={};self.inspection_cache={};self.view_fingerprints={};self.rules={k:{x:v[x] for x in ('term','condition','qualification') if x in v} for k,v in self.rules.items()}
    def observe(self,action,reason,data):
        eid='E'+str(len(self.obs)+1); self.obs[eid]=data;self.last=eid;self.emit(action,reason,dict(id=eid,data=data));return eid
    def payload(self):
        # Bound context; earlier evidence remains available by explicit recall.
        recent=list(self.obs)[-3:];payload=dict(instructions=PROMPT,rules=self.rules,cut=self.p.cut,cutoff=self.p.cutoff,frame=self.p.frame,frames_seen=sorted(self.frames_seen),remaining_advances=MAX_ADVANCES-self.advances,remaining_calls=MAX_CALLS-getattr(self.model,'calls',len(self.requests)),latest_closed={str(f): (b[-1] if (b:=self.p.read_frame(f)) else None) for f in FRAMES},position=self.pos,pending_order=self.pending_order,closed_trades=self.trades,known_evidence_ids=list(self.obs),recent={k:self.obs[k] for k in recent},last_actions=self.requests[-3:])
        while len(json.dumps(payload,ensure_ascii=False).encode())>18000 and len(payload['recent'])>1:
            del payload['recent'][next(iter(payload['recent']))]
        return payload
    def validate(self,r):
        if not isinstance(r,dict) or set(r)!={'action','args','reason','rule_ids','evidence_ids'}:raise ValueError('response schema')
        if not isinstance(r['reason'],str) or not 0<len(r['reason'])<=2000 or not isinstance(r['args'],dict):raise ValueError('reason or args')
        for k,allowed in [('rule_ids',self.rules),('evidence_ids',self.obs)]:
            if not isinstance(r[k],list) or len(r[k])>20 or any(not isinstance(x,str) or x not in allowed for x in r[k]):raise ValueError('unknown reference')
        if r['action'] not in ('view','inspect','scan','draw','recall','advance','propose','close','finish'):raise ValueError('unknown action')
    @staticmethod
    def price(v):
        if type(v) not in (float,int) or not math.isfinite(v) or v<=0:raise ValueError('invalid price')
        return float(v)
    def exit(self,price,why):
        p=self.pos;proceeds=p['qty']*price*.999;self.cash+=proceeds;self.trades.append(dict(p,exit_price=price,exit_cut=self.p.cut,exit_reason=why,net_usd=proceeds-p['cost']));self.pos=None
    def next_bar(self):
        if self.advances>=MAX_ADVANCES or not self.p.advance():raise ValueError('replay budget exhausted')
        self.advances+=1;b=self.p.read_frame(5)[-1];order=self.pending_order;self.pending_order=None
        if order and order['kind']=='close' and self.pos:self.exit(b['o'],'agent_next_open')
        if order and order['kind']=='open' and not self.pos:
            entry=b['o'];stop=order['stop'];target=order['target'];risk=entry-stop+.001*(entry+stop)
            # Independent engineering risk guard, not a universal course threshold.
            if stop<entry<target and (entry-stop)/entry<=.03 and risk>0:
                qty=min(self.cash/(entry*1.001),self.cash*.01/risk);cost=qty*entry*1.001;self.cash-=cost;self.pos=dict(entry=entry,stop=stop,target=target,qty=qty,cost=cost,entry_cut=self.p.cut,candidate_id=order['candidate_id'])
            else:self.observe('SHADOW_REJECT','Next open violates experimental risk envelope.',dict(order=order,open=entry))
        if self.pos:
            p=self.pos
            if b['o']<=p['stop']:self.exit(b['o'],'gap_stop')
            elif b['l']<=p['stop']:self.exit(p['stop'],'stop_first_if_ambiguous')
            elif b['h']>=p['target']:self.exit(p['target'],'target')
        return b
    def act(self,r):
        a=r['action'];x=r['args'];reason=r['reason'];p=self.p
        expected={'view':{'frame','window'},'inspect':{'t'},'scan':set(),'draw':{'price'},'recall':{'id'},'advance':{'n'},'propose':{'candidate_id','stop','target'},'close':set(),'finish':set()}
        if set(x)!=expected[a]:raise ValueError('invalid action arguments')
        if a=='view':
            f=x['frame'];w=x['window'];
            if type(f)!=int or f not in FRAMES or type(w)!=int or not 3<=w<=36:raise ValueError('invalid viewport')
            p.switch(f);p.zoom(w);self.frames_seen.add(f);bars=p.bars();data=dict(frame=f,source=p.source(f),bars=p.state()['bars'],pivots=pivots(bars)[-6:])
        elif a=='inspect':
            if type(x['t'])!=int:raise ValueError('invalid timestamp')
            p.pan(x['t']);b=p.inspect(x['t']);latest=p.bars()[-1];key=(p.frame,b['t'],digest(b));reused=key in self.inspection_cache
            if not reused:self.inspection_cache[key]=volume_evidence([z for z in p.bars() if z['end']<=b['end']],b)
            data=dict(frame=p.frame,candle=b,latest_available_closed=latest,is_latest_available=b['t']==latest['t'],age_seconds=(p.cutoff-b['end'])/1000,volume=self.inspection_cache[key],inspection_reused=reused)
        elif a=='scan':
            if p.frame not in (5,15,60):raise ValueError('scan intraday only')
            bars=p.bars();key=(p.frame,digest(bars));reused=key in self.scan_cache
            if not reused:self.scan_cache[key]=discover(p.frame,bars)
            cs=self.scan_cache[key];data=[]
            for c in sorted(cs,key=lambda c:c['known_at'],reverse=True)[:6]:
                cid=digest(c)[:16];self.candidates_by_id[cid]=(c,p.cut);data.append(dict(id=cid,**c,age_seconds=(p.cutoff-c['known_at'])/1000,current_at_cutoff=c['known_at']==p.cutoff,scan_reused=reused))
        elif a=='draw':p.mark(self.price(x['price']),'Model research reference');data=dict(price=x['price'],frame=p.frame)
        elif a=='recall':data=self.obs[x['id']]
        elif a=='advance':
            n=x['n'];
            if type(n)!=int or not 1<=n<=3 or self.advances+n>MAX_ADVANCES or p.cut+n>p.total:raise ValueError('advance budget')
            data=dict(bars=[self.next_bar() for _ in range(n)],position=self.pos,trades=self.trades)
        elif a=='propose':
            cid=x['candidate_id'];c,cut=self.candidates_by_id[cid];stop=self.price(x['stop']);target=self.price(x['target']);last=p.read_frame(5)[-1]['c'];seq={b['t']:b for b in p.read_frame(c['frame'])};minimum=min(seq[t]['l'] for t in c['sequence_t']);
            if self.pos or self.pending_order or any(t['candidate_id']==cid for t in self.trades) or cut!=p.cut or c['pattern'] not in BULL or set(FRAMES)!=self.frames_seen or not r['rule_ids'] or not (set(self.view_ids.values())|{self.scan_ids.get(cid)}) <= set(r['evidence_ids']) or self.advances>=MAX_ADVANCES or any(self.view_fingerprints.get(f)!=digest(p.read_frame(f)) for f in FRAMES):raise ValueError('shadow proposal gate')
            # Require a current completed candidate; no retroactive entry after stale formation.
            if c['known_at']!=p.cutoff or not stop<=minimum or not stop<last<target or (last-stop)/last>.03:raise ValueError('shadow geometry/risk gate')
            self.pending_order=dict(kind='open',candidate_id=cid,stop=stop,target=target);data=dict(shadow_only=True,order=self.pending_order,methodology_validated=False)
        elif a=='close':
            if not self.pos or self.pending_order:raise ValueError('no open shadow position')
            self.pending_order={'kind':'close'};data=self.pending_order
        else:self.finished=True;data={'finished':True}
        eid=self.observe(a.upper(),reason,data)
        if a=='view':self.view_ids[f]=eid;self.view_fingerprints[f]=digest(p.read_frame(f))
        if a=='scan':
            for c in data:self.scan_ids[c['id']]=eid
    def run(self):
        self.observe('START','Unassisted closed-bar replay; shadow fills only.',dict(start=self.start,source_warning='Historical feed not reconciled; completed daily replay bars appended; no live authority.',initial_cash_usd=self.cash))
        try:
            for i in range(MAX_CALLS):
                if getattr(self.model,'calls',0)>=MAX_CALLS:break
                payload=self.payload();r=self.model(payload);self.requests.append(r);self.emit('MODEL_REQUEST','Model response, not expert approval.',dict(input_sha256=digest(payload),reply=r));self.validate(r)
                try:self.act(r)
                except (ValueError,KeyError,TypeError) as e:self.observe('ACTION_REJECT',str(e),dict(action=r['action']))
                print(f'{i+1}/{MAX_CALLS} {r["action"]} cut={self.p.cut}',flush=True)
                self.save()
                if self.finished:break
        except Exception as e:self.failure=dict(type=type(e).__name__,detail=str(e)[:300] if not isinstance(e,urllib.error.HTTPError) else 'HTTP '+str(e.code))
        finally:
            # No retroactive exit: mark open positions, cancel unfilled requests at end.
            self.save(final=True)
    def save(self,final=False):
        mark=self.p.read_frame(5)[-1]['c'];equity=self.cash+(self.pos['qty']*mark*.999 if self.pos else 0)
        report=dict(schema='tradinglab-practical-1',start_cut=self.start,end_cut=self.p.cut,advances=self.advances,frames_seen=sorted(self.frames_seen),requests=len(self.requests),actions=len(self.obs),failure=self.failure,model_finished=self.finished,final=final,initial_cash_usd=self.initial_cash,equity_usd=equity,shadow_pnl_usd=equity-self.initial_cash,closed_trades=self.trades,open_position=self.pos,pending_order_cancelled_if_final=self.pending_order,estimated_cost_usd=getattr(self.model,'estimated',None),planning_reserve_usd=getattr(self.model,'reserve',None),api_attempts=getattr(self.model,'calls',None),usage=getattr(self.model,'usage',[]),recoveries=getattr(self.model,'recoveries',0),api_attempt_log=getattr(self.model,'attempt_log',[]),methodology_credit=0,approved_for_trading=False,limitations=['fixed AAPL pilot, not a blind holdout','source discrepancy unresolved','fractional shares and 10 bps each side assumed; stop gap and stop-first policy','open positions marked, not closed','shadow performance not validated','manual semantic review required'])
        tmp=self.out/'report.tmp';tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2));tmp.replace(self.out/'report.json');return report

def main():
    a=argparse.ArgumentParser();a.add_argument('--data',type=Path,default=ROOT/'market_data/AAPL_5m_20261123_20261125.json');a.add_argument('--daily',type=Path,default=ROOT/'market_data/AAPL_daily_20261005_20261120.json');a.add_argument('--out',type=Path,required=True);args=a.parse_args();rows,sha=load(args.data);hist,hsha=history(args.daily);p=ContextPlatform(rows,sha,156,hist,hsha);runner=Practical(p,args.out,Cloud());runner.run();print(json.dumps(runner.save(final=True),ensure_ascii=False,indent=2));print(args.out)
if __name__=='__main__':main()
