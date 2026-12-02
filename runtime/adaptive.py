"""Adaptive research policy. Offline, evidence-gated, no order authority."""
import argparse,json,statistics,hashlib,math
from pathlib import Path
from datetime import date,datetime,timedelta,timezone
from http.server import ThreadingHTTPServer
from agent import Agent,Platform,FRAMES,ROOT,digest,handler,pivots,candle,same_session,read_memory
from terminal import load,stamp
from methodology_v12 import engulf,mother_sequence,qualify


def history(path):
    raw=path.read_bytes(); d=json.loads(raw); rows=d['results']; start=date(2026,10,5); end=date(2026,11,20)
    dates=[start+timedelta(days=i) for i in range((end-start).days+1) if (start+timedelta(days=i)).weekday()<5]
    if d.get('symbol')!='US:AAPL' or d.get('next_offset') is not None or d.get('results_count',len(rows))!=len(rows) or d.get('total_count',len(rows))!=len(rows): raise ValueError('invalid daily source')
    out=[]
    for b in rows:
        if type(b['t'])!=int or b['t']%86400000: raise ValueError('daily timestamp')
        day=datetime.fromtimestamp(b['t']/1000,timezone.utc).date()
        if any(type(b[k]) not in (int,float) or not math.isfinite(b[k]) for k in 'ohlcv') or b['v']<0: raise ValueError('invalid daily numbers')
        candle(b);out.append(dict(b,t=stamp(day.isoformat(),9,30),end=stamp(day.isoformat(),16,0),short_session_bar=False))
    if [b['t'] for b in out]!=[stamp(x.isoformat(),9,30) for x in dates]: raise ValueError('daily calendar mismatch')
    return out,hashlib.sha256(raw).hexdigest()

class ContextPlatform(Platform):
    def __init__(self,rows,sha,start,hist=(),history_sha=None):
        super().__init__(rows,sha,start); self.hist=list(hist);self.history_sha=history_sha
        if any(b['end']>self.cutoff for b in self.hist):raise ValueError('future daily history')
    def source(self,f):
        return 'historical_daily_plus_closed_intraday_unreconciled' if self.hist and f in (1440,10080) else 'intraday_aggregates'
    def bars(self):
        if self.frame not in (1440,10080):return super().bars()
        from terminal import group,ET
        daily={b['t']:dict(b) for b in self.hist}
        for b in group(self._rows,self.cut,1440):
            b=dict(b,short_session_bar=False)
            if b['t'] in daily and any(daily[b['t']][k]!=b[k] for k in 'ohlcv'):
                raise ValueError('overlapping daily sources disagree')
            daily[b['t']]=b
        rows=sorted(daily.values(),key=lambda b:b['t'])
        if self.frame==1440:return rows
        weeks={}
        for b in rows:
            d=datetime.fromtimestamp(b['t']/1000,ET).date()
            weeks.setdefault(d-timedelta(days=d.weekday()),[]).append((d,b))
        out=[]
        for monday,items in sorted(weeks.items()):
            if [d for d,b in items]!=[monday+timedelta(days=i) for i in range(5)]:continue
            a=[b for d,b in items]
            out.append(dict(t=a[0]['t'],end=a[-1]['end'],o=a[0]['o'],h=max(b['h'] for b in a),l=min(b['l'] for b in a),c=a[-1]['c'],v=sum(b['v'] for b in a),short_session_bar=False))
        return out
    def read_frame(self,f):
        # Read-only closed-bar query; no viewport mutation.
        old=self.frame;self.frame=f
        try:return self.bars()
        finally:self.frame=old
    def state(self):return dict(super().state(),history_sha256=self.history_sha,frame_source=self.source(self.frame))

class Adaptive(Agent):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.fingerprints={};self.inspected={};self.hypotheses={};self.scan_cache={};self.selected_h=None;self.previous_trend=None;self.metrics={'context_reuses':0,'inspection_reuses':0,'new_hypotheses':0,'structure_changes':0};self.changes=[];self.phase='schedule'
    def schedule(self):
        self.pending=[];self.changes=[]
        for f in FRAMES:
            h=digest(self.p.read_frame(f))
            if self.fingerprints.get(f)!=h:self.pending.append(f);self.fingerprints[f]=h;self.changes.append(f)
            else:self.metrics['context_reuses']+=1
        self.phase='context'
        return self.emit('PLAN','Revisit only timeframes with changed closed evidence; retain earlier investigations.',{'changed_frames':self.changes,'reused_frames':[f for f in FRAMES if f not in self.changes]})
    def context_action(self,f):
        event=super().context_action(f); self.context[str(f)]['source']=self.p.source(f)
        # Parent event already persisted: source detail in separate plan/decision, not mutated.
        return event
    def scan(self):
        for f in (60,15,5):
            if f not in self.changes and f in self.scan_cache:continue
            bars=self.p.read_frame(f)[-36:]; found=[]
            for a,b in zip(bars,bars[1:]):
                if not same_session(a,b) or a['short_session_bar'] or b['short_session_bar']:continue
                e=engulf(candle(a),candle(b))
                if e:found.append(dict(frame=f,previous_t=a['t'],t=b['t'],known_at=b['end'],**e))
            for i,a in enumerate(bars[:-2]):
                seq=[a]
                for b in bars[i+1:i+9]:
                    if not same_session(seq[-1],b) or b['short_session_bar'] or seq[-1]['short_session_bar']:break
                    seq.append(b)
                m=mother_sequence([candle(b) for b in seq]);
                if m['state']=='complete':
                    b=seq[m['index']];found.append(dict(frame=f,previous_t=a['t'],t=b['t'],known_at=b['end'],pattern=m['pattern'],reference=m['reference'],course_rule=m['course_rule'],quality='sequence'))
            if self.extended_scan:
                from reasoning import detect_candle_patterns, detect_false_breaks  # local import avoids the adaptive<->reasoning cycle
                found.extend(detect_candle_patterns(bars, f))
                found.extend(detect_false_breaks(bars, f))
            self.scan_cache[f]=found
        candidates=[c for a in self.scan_cache.values() for c in a]
        for c in candidates:
            k=digest(c)
            if k not in self.hypotheses:self.hypotheses[k]={'candidate':c,'investigated':False,'first_seen':self.p.cut};self.metrics['new_hypotheses']+=1
        # Track observed reference crossings, not a claim of expert qualification.
        for h in self.hypotheses.values():
            c=h['candidate'];later=[b for b in self.p.read_frame(c['frame']) if b['t']>c['t']];h['later_closed_bars']=len(later);h['close_above_reference']=any(b['c']>c['reference'] for b in later);h['close_below_reference']=any(b['c']<c['reference'] for b in later)
        trend=self.context.get('5',{}).get('trend'); changed=self.previous_trend is not None and trend!=self.previous_trend
        if changed:self.metrics['structure_changes']+=1
        self.previous_trend=trend
        # Engineering priority: uninvestigated, aligned with local structure, then recency. Not a trading rule.
        def rank(c):
            h=self.hypotheses[digest(c)];aligned=(trend=='higher_highs_higher_lows' and c['pattern']!='engulf_bear') or (trend=='lower_highs_lower_lows' and c['pattern']=='engulf_bear')
            return (not h['investigated'],aligned,c['known_at'],c['frame'],c['pattern'])
        self.candidates=sorted(candidates,key=rank,reverse=True);self.selected_h=None;self.queue=[]
        if self.candidates:
            c=self.candidates[0];self.selected_h=self.hypotheses[digest(c)]
            if not self.selected_h['investigated']:
                self.queue=[('switch',c),('zoom',c),('pan',c),('inspect_previous',c),('inspect',c),('mark',c)]
        self.phase='investigate'
        return self.emit('SEARCH_PATTERNS','Prioritize uninvestigated hypotheses; reassess reference crossings and structure changes. Ranking is an engineering policy, not expert qualification.',{'candidates':self.candidates,'selected':self.candidates[0] if self.candidates else None,'structure_changed':changed,'trend':trend,'hypotheses':len(self.hypotheses),'selected_previously_investigated':self.selected_h['investigated'] if self.selected_h else None})
    def investigate(self,op,c):
        if op.startswith('inspect'):
            t=c['previous_t'] if op=='inspect_previous' else c['t'];key=(c['frame'],t)
            if key in self.inspected:
                self.metrics['inspection_reuses']+=1;return self.emit('REUSE_INSPECTION','Reuse immutable closed candle evidence rather than repeating inspection.',self.inspected[key])
            e=super().investigate(op,c);self.inspected[key]=e['evidence'];return e
        if op=='mark':
            self.p.mark(c['reference'],c['pattern']+' candidate');self.selected_h['investigated']=True
            return self.emit('DRAW_REFERENCE','Mark pattern-specific candidate reference; not a confirmed entry.',{'reference':c['reference'],'rule_ids':[c['course_rule']]})
        if op=='switch':self.p.switch(c['frame']);return self.emit('SWITCH_TIMEFRAME','Investigate previously unexamined hypothesis.',c)
        return super().investigate(op,c)
    def decide(self):
        c=self.candidates[0] if self.candidates else None;checks={}
        if c:
            bars=self.p.read_frame(c['frame']); prior=[x for x in pivots(bars) if x['known_at']<=c['known_at']];above=sorted({x['price'] for x in prior if x['kind']=='high' and x['price']>c['reference']});below=sorted({x['price'] for x in prior if x['kind']=='low' and x['price']<c['reference']},reverse=True)
            checks={'prior_high_references':above[:3],'prior_low_references':below[:3],'reference_crossings':{k:self.selected_h[k] for k in ('later_closed_bars','close_above_reference','close_below_reference')},'zone_eligibility':None,'obstruction_clearance':None,'expert_volume_classification':None}
        d={'cut':self.p.cut,'candidate':c,'checks':checks,'context':json.loads(json.dumps(self.context)),'context_sources':{str(f):self.p.source(f) for f in FRAMES},'decision':'ABSTAIN','risk_veto':True,'reasons':['market-maker zone not adjudicated','obstructions not cleared','expert volume classification unresolved','daily/intraday feed discrepancy unresolved','no independently validated entry'], 'rule_ids':['zone.buyer','method.entry','method.stop'],'approved_for_trading':False,'hypothetical_orders':0}
        self.decisions.append(d);self.phase='advance';return self.emit('RISK_REVIEW','Challenge hypothesis against available prior pivots and later closed prices; unknown evidence remains unknown.',d)
    def step(self):
        with self.lock:
            if self.done:return None
            if self.phase=='schedule':return self.schedule()
            if self.phase=='advance':
                if self.advanced>=self.budget or not self.p.advance():return self.finish()
                self.advanced+=1;self.phase='schedule';return self.emit('ADVANCE_REPLAY','Advance one closed base candle; retain investigation memory.',{'advanced':self.advanced})
            return super().step()
    def finish(self):
        e=super().finish();p=self.out/'report.json';r=json.loads(p.read_text());r.update(schema='tradinglab-adaptive-v22.1',mode='adaptive_deterministic_policy',metrics=self.metrics,hypotheses=list(self.hypotheses.values()),unique_inspections=len(self.inspected),history_sha256=self.p.history_sha,limitations=['AAPL fixed pilot','separate daily history ends Nov20; closed replay sessions appended, source reconciliation unverified','geometric hypotheses not semantic adjudication','no external platform or orders']);p.write_text(json.dumps(r,ensure_ascii=False,indent=2));return e

def main():
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=ROOT/'market_data/AAPL_5m_20261123_20261125.json');p.add_argument('--daily',type=Path,default=ROOT/'market_data/AAPL_daily_20261005_20261120.json');p.add_argument('--memory',type=Path,default=ROOT/'learning/active_v21_8_6.sqlite');p.add_argument('--out',type=Path,required=True);p.add_argument('--start',type=int,default=78);p.add_argument('--advances',type=int,default=12);p.add_argument('--port',type=int,default=8769);p.add_argument('--headless',action='store_true');a=p.parse_args();rows,sha=load(a.data);hist,hsha=history(a.daily) if a.daily.exists() else ([],None);agent=Adaptive(ContextPlatform(rows,sha,a.start,hist,hsha),a.out,read_memory(a.memory),a.advances)
    if a.headless:
        while not agent.done:agent.step()
        r=json.loads((a.out/'report.json').read_text());print(json.dumps({k:r[k] for k in ('action_count','replay_advances','metrics','unique_inspections','history_sha256','methodology_credit','approved_for_trading')}));return
    print(f'Open http://127.0.0.1:{a.port} — adaptive research only. Report: {a.out}',flush=True);ThreadingHTTPServer(('127.0.0.1',a.port),handler(agent)).serve_forever()
if __name__=='__main__':main()
