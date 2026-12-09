"""Interactive research agent: deterministic investigative policy, no execution authority."""
import argparse, json, hashlib, sqlite3, statistics, threading
from pathlib import Path
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from terminal import load, group, ET, STEP
from methodology_v12 import Candle, engulf, mother_sequence, qualify

HERE=Path(__file__).resolve().parent
ROOT=Path.home()/'TradingLab_Data'
FRAMES=(10080,1440,60,15,5)
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).hexdigest()
def same_session(a,b): return datetime.fromtimestamp(a['t']/1000,ET).date()==datetime.fromtimestamp(b['t']/1000,ET).date() and a['end']==b['t']
def candle(b): return Candle(b['o'],b['h'],b['l'],b['c'],session='regular')
def pivots(bars):
    out=[]
    for a,b,c in zip(bars,bars[1:],bars[2:]):
        if b['h']>max(a['h'],c['h']): out.append({'kind':'high','price':b['h'],'t':b['t'],'known_at':c['end']})
        if b['l']<min(a['l'],c['l']): out.append({'kind':'low','price':b['l'],'t':b['t'],'known_at':c['end']})
    return out

def read_memory(path):
    if not path.exists(): return []
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
        return [json.loads(x[0]) for x in db.execute('SELECT correction FROM cases WHERE correction IS NOT NULL ORDER BY id')]

class Platform:
    """Closed-bar interface; no future candles returned, no live broker connection."""
    def __init__(self,rows,sha,start):
        if type(start)!=int or not 1<=start<=len(rows): raise ValueError('invalid starting cutoff')
        self._rows=rows; self.sha=sha; self.cut=start; self.total=len(rows); self.frame=5; self.window=60; self.end=None; self.selected=None; self.marks=[]
    @property
    def cutoff(self): return self._rows[self.cut-1]['t']+STEP
    def bars(self): return group(self._rows,self.cut,self.frame)
    def switch(self,frame):
        if frame not in FRAMES: raise ValueError('invalid timeframe')
        self.frame=frame; self.end=None; self.selected=None; self.marks=[]
    def zoom(self,window):
        if type(window)!=int or not 3<=window<=234: raise ValueError('invalid zoom')
        self.window=window
    def pan(self,t):
        bars=self.bars(); ids=[i for i,b in enumerate(bars) if b['t']==t]
        if not ids: raise ValueError('target not available at cutoff')
        self.end=min(len(bars),ids[0]+max(1,self.window//2)+1)
    def inspect(self,t):
        rows=[b for b in self.bars() if b['t']==t]
        if len(rows)!=1: raise ValueError('candle unavailable')
        self.selected=t; return rows[0]
    def mark(self,price,label):
        if not isinstance(price,(float,int)) or not 0<price<float('inf'): raise ValueError('invalid mark')
        self.marks.append({'price':price,'label':label})
    def advance(self):
        if self.cut==self.total: return False
        self.cut+=1; self.end=None; self.selected=None; self.marks=[]; return True
    def state(self):
        a=self.bars(); end=len(a) if self.end is None else self.end; view=a[max(0,end-self.window):end]
        return {'symbol':'US:AAPL','dataset_sha256':self.sha,'cut':self.cut,'cutoff':self.cutoff,'total':self.total,'frame':self.frame,'bars':view,'available_bars':len(a),'selected':self.selected,'marks':self.marks,'window':self.window,'approved_for_trading':False}

class Agent:
    def __init__(self,platform,out,memory=(),max_advances=12,extended_scan=False,knowledge=None,perception=True,legacy_perception_ack=None):
        if not perception and not (legacy_perception_ack and str(legacy_perception_ack).strip()): raise ValueError("perception=False needs legacy_perception_ack='<why>'; the developed agent reads the perception observations by default")
        if type(max_advances)!=int or not 0<=max_advances<=234: raise ValueError('invalid advance budget')
        self.p=platform;self.out=Path(out);self.out.mkdir(parents=True,exist_ok=False);self.memory=list(memory);self.budget=max_advances;self.advanced=0;self.phase='context';self.pending=list(FRAMES);self.events=[];self.context={};self.candidates=[];self.queue=[];self.decisions=[];self.done=False;self.lock=threading.RLock();self.extended_scan=bool(extended_scan);self.knowledge=knowledge;self.perception=bool(perception)
        self.rules={r['id']:r for r in json.loads((HERE/'COURSE_RULE_REGISTRY_V08.json').read_text())['rules']}
        self.emit('RECALL_KNOWLEDGE','Review prior correction proposals; never treat them as validated rules.',{'corrections':self.memory,'registry_sha256':digest(self.rules)})
    def emit(self,action,reason,evidence):
        event={'seq':len(self.events)+1,'action':action,'reason':reason,'cut':self.p.cut,'cutoff':self.p.cutoff,'frame':self.p.frame,'evidence':evidence,'prev_sha256':self.events[-1]['sha256'] if self.events else None}
        event=json.loads(json.dumps(event,ensure_ascii=False,allow_nan=False));event['sha256']=digest(event);self.events.append(event)
        with (self.out/'events.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(event,ensure_ascii=False)+'\n');f.flush()
        return event
    def context_action(self,frame):
        self.p.switch(frame);self.p.zoom(60);bars=self.p.bars();ps=pivots(bars)
        highs=[x['price'] for x in ps if x['kind']=='high'];lows=[x['price'] for x in ps if x['kind']=='low']
        trend='insufficient_pivots'
        if len(highs)>=2 and len(lows)>=2:
            trend='higher_highs_higher_lows' if highs[-1]>highs[-2] and lows[-1]>lows[-2] else 'lower_highs_lower_lows' if highs[-1]<highs[-2] and lows[-1]<lows[-2] else 'mixed'
        info={'frame':frame,'bars':len(bars),'trend':trend,'pivots':ps,'buyer_zone':None,'obstructions_cleared':None,'source':self.p.source(frame) if hasattr(self.p,'source') else 'closed intraday aggregates','rule_ids':['zone.prior_low','zone.prior_high']}
        self.context[str(frame)]=info
        return self.emit('SWITCH_TIMEFRAME','النظرة الشمولية: inspect closed bars and confirmed historical pivots; pivots are not market-maker zones.',info)
    def scan(self):
        # Search every available intraday timeframe, not a preselected opportunity.
        candidates=[]
        for frame in (60,15,5):
            self.p.switch(frame);bars=self.p.bars(); recent=bars[-36:]
            for a,b in zip(recent,recent[1:]):
                if not same_session(a,b) or a['short_session_bar'] or b['short_session_bar']:continue
                e=engulf(candle(a),candle(b))
                if e: candidates.append({'frame':frame,'previous_t':a['t'],'t':b['t'],'known_at':b['end'],**e})
            if self.extended_scan:
                from reasoning import detect_candle_patterns, detect_false_breaks  # local import avoids the agent<->reasoning cycle
                candidates.extend(detect_candle_patterns(recent, frame))
                candidates.extend(detect_false_breaks(recent, frame))
        candidates.sort(key=lambda x:(x['known_at'],x['frame']),reverse=True);self.candidates=candidates
        self.queue=[]
        if candidates:
            c=candidates[0];self.queue=[('switch',c),('zoom',c),('pan',c),('inspect_previous',c),('inspect',c),('mark',c)]
        self.phase='investigate'
        event=self.emit('SEARCH_PATTERNS','Search recent closed candles across 60m, 15m and 5m; inspect the latest candidate first, not a known profitable setup.',{'candidates':candidates,'selected':candidates[0] if candidates else None,'scope':'engulf only; other patterns not implemented in this policy'})
        self.recall_knowledge(candidates[0] if candidates else None)
        self.recall_perception(candidates[0] if candidates else None)
        return event
    def recall_knowledge(self,c):
        """TL-ISSUE-001: search the whole methodology library for the selected candidate and fetch the top passage with its
        neighbours. Context only: it never changes the decision. No-op without a library (events then identical to before)."""
        lib=self.knowledge
        if lib is None or c is None:return
        cids=[c['course_rule']] if c.get('course_rule') else []
        q=f"{c.get('pattern','')} candle pattern confirmation close completed"
        hits=lib.search(q,k=6,concept_ids=cids,authorities=None)
        view=lambda u:{'unit_id':u['id'],'authority':u['authority'],'kind':u['kind'],'source':u['source'],'heading':u['heading'],'text':u['text']}
        self.emit('KNOWLEDGE_SEARCH','Search the methodology library (all authorities, labelled) for passages on the selected candidate; results are context, not rules.',{'query':q,'concept_ids':cids,'hits':[dict(view(lib.units[i]),score=sc) for i,sc in hits]})
        # second search in Arabic over Abu Abdullah's own words (lessons, his group messages): the library's bilingual expansions supply the terms
        forms=[f for cid in cids for f in lib.expansions.get(cid,[]) if isinstance(f,str) and any('\u0600'<=ch<='\u06ff' for ch in f)][:3]
        qa=' '.join(forms) or q
        orig=lib.search(qa,k=6,authorities=('AA_ORIGINAL',),per_group_cap=3)
        self.emit('KNOWLEDGE_SEARCH','Search Abu Abdullah\'s own words (lessons and his messages) in Arabic for the same candidate; verbatim text, context only.',{'query':qa,'authorities':['AA_ORIGINAL'],'hits':[dict(view(lib.units[i]),score=sc) for i,sc in orig]})
        top=orig[0][0] if orig else next((i for i,_ in hits if lib.units[i]['authority'] in ('AA_ORIGINAL','AA_DERIVED')),None)
        if top:
            ctx=lib.fetch(top,before=1,after=1)
            self.emit('KNOWLEDGE_FETCH','Fetch the top Abu Abdullah passage with its neighbouring text to read its conditions and exceptions.',{'unit_id':top,'context':[view(u) for u in ctx]})
    def market_view(self):
        """TL-ISSUE-002: the closed candles at the current cutoff on every timeframe, as the on-demand market tools see them."""
        import sys;sys.path.insert(0,str(HERE.parent))
        from core.market_tools import MarketView
        rows=getattr(self.p,'_rows',None)
        if rows is None:return None
        return MarketView({f:group(rows,self.p.cut,f) for f in (5,15,60,1440)},'US:AAPL',self.p.cutoff)
    def market(self,op,**params):
        """Ask for more of the market (closed candles only). Logged as MARKET_REQUEST with the exact answer; never changes a decision."""
        with self.lock:
            v=self.market_view()
            if v is None:raise ValueError('platform has no candle store')
            res=v.execute([dict(params,op=op)])[0]['results'][0]
            self.emit('MARKET_REQUEST','On-demand market information requested by the agent; closed candles at the cutoff only.',res);return res
    def recall_perception(self,c):
        """TL-ISSUE-002: read EVERY computed observation (observations.v1 plus the D-116 structure) and make the on-demand market requests
        that the selected candidate calls for. Context only: it never changes the decision. Off under --frozen (events then identical to before)."""
        if not self.perception:return
        v=self.market_view()
        if v is None:return
        import sys;sys.path.insert(0,str(HERE.parent))
        from core.market_tools import section_manifest,digest
        secs=v.sections();desc=v.execute([{'op':'describe'}])[0]['results'][0]
        self.emit('PERCEPTION_OBSERVE','Read all computed perception observations (facts, candidates, operational structure) for every timeframe the data supports; none are verdicts.',{'schema':'tradinglab.observations.v1','full_observation_sha256':digest({'symbol':v.symbol,'cutoff_ms':v.cutoff,'sections':secs}),'section_manifest':section_manifest(secs),'data_gaps':desc['data_gaps'],'partial_current_week':desc['partial_current_week'],'sections':secs})
        if c is None:return
        f=c['frame'];ref=c.get('reference')
        reqs=[{'op':'gaps','frame':f,'n':10},{'op':'volume','frame':f,'n':10},{'op':'nearby','frame':f},{'op':'structure','frame':f},{'op':'weekly','n':8}]
        if isinstance(ref,(int,float)) and ref>0:reqs.append({'op':'breaks','frame':f,'level':ref})
        for r in reqs:self.market(r['op'],**{k:x for k,x in r.items() if k!='op'})
    def investigate(self,op,c):
        if op=='switch':self.p.switch(c['frame']);return self.emit('SWITCH_TIMEFRAME','Investigate the most recent candidate on its own timeframe.',c)
        if op=='zoom':self.p.zoom(12);return self.emit('ZOOM','Narrow the viewport to inspect the candle pair.',{'window':12})
        if op=='pan':self.p.pan(c['t']);return self.emit('PAN','Center the relevant historical candle.',{'t':c['t']})
        if op.startswith('inspect'):
            b=self.p.inspect(c['previous_t'] if op=='inspect_previous' else c['t']);bars=self.p.bars();prior=[x['v'] for x in bars if x['end']<=b['t']][-20:];median=statistics.median(prior) if prior else None
            return self.emit('INSPECT_CANDLE','Read exact provider OHLCV and compare volume to preceding bars; numerical comparison is not expert volume classification.',{'candle':b,'preceding_volume_count':len(prior),'preceding_volume_median':median,'volume_ratio':b['v']/median if median else None,'high_volume':None,'rule_ids':['volume.definition']})
        if op=='mark':self.p.mark(c['reference'],'Engulf close — candidate');return self.emit('DRAW_REFERENCE','Mark the engulfing candle close, not its wick extreme.',{'reference':c['reference'],'rule_ids':[c['course_rule']],'expert_message_id':211})
        raise ValueError('unknown action')
    def decide(self):
        c=self.candidates[0] if self.candidates else None; blockers=['weekly history unavailable','market-maker zone not adjudicated','obstructions not cleared','provider daily/intraday disagreement unresolved','expert volume classification not established']
        q=qualify(pattern_complete=True if c and c['pattern']=='engulf_bull' else None,intraday=True)
        decision={'cut':self.p.cut,'candidate':c,'qualification':q,'decision':'ABSTAIN','risk_veto':True,'reasons':blockers,'hypothetical_orders':0,'rule_ids':['zone.buyer','method.entry','method.stop','method.stop5'],'news_trap':'unresolved: no independent news or high-volume classification','approved_for_trading':False}
        self.decisions.append(decision);self.phase='advance';return self.emit('RISK_REVIEW','Analysis is not trade authorization. Missing evidence triggers abstention.',decision)
    def step(self):
        with self.lock:
            if self.done:return None
            if self.phase=='context':
                if self.pending:return self.context_action(self.pending.pop(0))
                self.phase='scan'
            if self.phase=='scan':return self.scan()
            if self.phase=='investigate':
                if self.queue:return self.investigate(*self.queue.pop(0))
                return self.decide()
            if self.phase=='advance':
                if self.advanced>=self.budget or not self.p.advance():return self.finish()
                self.advanced+=1;self.phase='context';self.pending=list(FRAMES);self.context={}
                return self.emit('ADVANCE_REPLAY','Observe the next closed five-minute candle only; re-evaluate rather than look ahead.',{'advanced':self.advanced})
            raise ValueError('unknown phase')
    def finish(self):
        event=self.emit('AUDIT','Preserve the action trace and decisions; no empirical methodology credit.',{'decisions':len(self.decisions),'replay_advances':self.advanced});self.done=True
        report={'schema':'tradinglab-interactive-v22','dataset_sha256':self.p.sha,'action_count':len(self.events),'event_chain_head':event['sha256'],'decisions':self.decisions,'replay_advances':self.advanced,'memory_proposals_read':len(self.memory),'mode':'deterministic_platform_api_policy','approved_for_trading':False,'methodology_credit':0,'paper_orders':0,'limitations':['AAPL only; fixed three-session dataset','weekly data unavailable','no autonomous semantic adjudication','no external platform control','no broker or paper order execution']}
        (self.out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');return event
    def state(self):
        with self.lock:return dict(self.p.state(),done=self.done,phase=self.phase,events=self.events[-12:],actions=len(self.events),decisions=len(self.decisions),last_decision=self.decisions[-1] if self.decisions else None)

def load_knowledge(path):
    """Default-on: the live agent uses the library whenever it exists. `--frozen` disables it. A missing library is reported, not hidden."""
    import os
    if path is None:
        path=Path(os.environ.get('TRADINGLAB_KNOWLEDGE_DIR') or Path.home()/'TradingLab_Data'/'knowledge_library')
        if not (path/'units.jsonl').exists():
            print('KNOWLEDGE LIBRARY NOT FOUND at',path,'- running without it (build with scripts/build_knowledge_library.py)');return None
    import sys;sys.path.insert(0,str(HERE.parent))
    from core.knowledge_library import load_library
    return load_library(path)

def handler(agent):
    class H(BaseHTTPRequestHandler):
        def send(self,body,mime='application/json',status=200):
            self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.path=='/':return self.send((HERE/'index.html').read_bytes(),'text/html; charset=utf-8')
            if self.path=='/state':return self.send(json.dumps(agent.state(),ensure_ascii=False).encode())
            return self.send(b'{}',status=404)
        def do_POST(self):
            if self.headers.get('Origin') not in (None,'http://'+self.headers.get('Host','')):return self.send(b'{}',status=403)
            if self.path=='/agent/market':
                try:
                    body=json.loads(self.rfile.read(min(int(self.headers.get('Content-Length',0)),4096)) or b'{}');op=str(body.pop('op',''))
                    return self.send(json.dumps(agent.market(op,**body),ensure_ascii=False).encode())
                except Exception as e:return self.send(json.dumps({'error':str(e)}).encode(),status=400)
            if self.path!='/agent/step':return self.send(b'{}',status=404)
            try:agent.step();self.send(json.dumps(agent.state(),ensure_ascii=False).encode())
            except Exception as e:self.send(json.dumps({'error':str(e)}).encode(),status=400)
    return H

def main():
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=ROOT/'market_data/AAPL_5m_20261123_20261125.json');p.add_argument('--memory',type=Path,default=ROOT/'learning/active_v21_8_6.sqlite');p.add_argument('--out',type=Path,required=True);p.add_argument('--start',type=int,default=78);p.add_argument('--advances',type=int,default=12);p.add_argument('--port',type=int,default=8768);p.add_argument('--knowledge',type=Path,default=None,help='knowledge library directory; default: $TRADINGLAB_KNOWLEDGE_DIR or ~/TradingLab_Data/knowledge_library when it exists');p.add_argument('--frozen',action='store_true',help='run without the knowledge library and without the perception observations (frozen baseline for comparison and verification)');p.add_argument('--headless',action='store_true');a=p.parse_args();rows,sha=load(a.data);agent=Agent(Platform(rows,sha,a.start),a.out,read_memory(a.memory),a.advances,knowledge=None if a.frozen else load_knowledge(a.knowledge),perception=not a.frozen,legacy_perception_ack='--frozen baseline requested on the command line' if a.frozen else None)
    if a.headless:
        while not agent.done:agent.step()
        print((a.out/'report.json').read_text());return
    print(f'Open http://127.0.0.1:{a.port} — agent research only. Report: {a.out}',flush=True);ThreadingHTTPServer(('127.0.0.1',a.port),handler(agent)).serve_forever()
if __name__=='__main__':main()
