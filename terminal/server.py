"""TradingLab multi-instrument replay shell. No broker or order transmission."""
import argparse, bisect, hashlib, json, os, sys, threading, time, math
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from secrets import compare_digest, token_urlsafe
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"runtime"))
from platform_v3 import ScheduledPlatform
from chart_v53 import volume_rank
from datetime import datetime, timezone
from ptdp import AccountState, Gate, ReportStore, parse_time, render_ar, PTDPError
from portfolio import Portfolio, COSTS, iso
from local_monitor import inspect as inspect_market, shortlist
from opportunity_memory import plan as memory_plan, update as memory_update, prioritize
from entry_timing import validate as validate_timing
MAX_ACTION=65536  # a full PTDP report fits; other actions stay small

UNIVERSE={"US": "AAPL MSFT NVDA TSLA AMZN META GOOGL AMD JPM XOM".split(),
          "SA": "2222 1120 1180 2010 7010 1211 2082 1150 2280 4190".split()}
FRAMES=(5,15,60,1440)
WEIGHTS={"zone":25,"golden_rule":20,"pattern":20,"confluence":15,"volume_liquidity":5,"risk_reward":10,"opposing_evidence":5}
def validate_dataset(d,entry):
    if d["symbol"] not in (entry["symbol"],entry["market"]+":"+entry["symbol"]):raise ValueError("symbol mismatch")
    source=d.get("source","");sip="Alpaca historical SIP 5Min" in source
    stamps=[x["t"] for x in d["rows"]]
    if stamps!=sorted(set(stamps)):raise ValueError("candles are duplicated or unordered")
    for row in d["rows"]:
        if any(type(row.get(k)) not in (int,float) or not math.isfinite(row[k]) for k in "ohlcv"):raise ValueError("invalid OHLCV")
        if not 0<row["l"]<=min(row["o"],row["c"])<=max(row["o"],row["c"])<=row["h"] or row["v"]<0:raise ValueError("invalid OHLCV geometry")
    if sip:
        for session in d["sessions"]:
            actual=[t for t in stamps if session["start"]<=t<session["end"]]
            if actual!=list(range(session["start"],session["end"],300000)):raise ValueError("incomplete Alpaca SIP session")
    return {"feed":"sip" if sip else "unspecified","timeframe":"5Min" if sip else None,"sessions":len(d["sessions"]),"bars":len(stamps)}
def assess(a):
    """Research rubric, not a probability; missing evidence never earns a score."""
    if not isinstance(a,dict) or a.get("version")!="toa-v1" or set(a["components"])!=set(WEIGHTS):
        raise ValueError("invalid assessment")
    components={}
    for key,weight in WEIGHTS.items():
        c=a["components"][key]; score=c["score"]
        if type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=100:
            raise ValueError("invalid score")
        for field in ("reason_ar","evidence_ref","methodology_ref"):
            if not isinstance(c.get(field),str) or not c[field].strip():raise ValueError("missing evidence")
        components[key]={k:c[k] for k in ("score","reason_ar","evidence_ref","methodology_ref")}
    return {"version":"toa-v1","score":sum(WEIGHTS[k]*c["score"]/100 for k,c in components.items()),"components":components,"probability":None,"probability_status":"unvalidated"}
class Lab:
    def __init__(self, manifest, cutoff, journal, event_mode=False, discovery_mode=False):
        self.lock=threading.RLock(); self.feeds={}; self.times={};self.feed_metadata={}; self.cutoff=cutoff
        self.event_mode=event_mode; self.discovery_mode=bool(discovery_mode); self.screen=None; self.screen_done=False; self.deep_count=0; self.memories={}; self.last_deep=None; self.recent_events=[]
        self._active_agent_token=None
        self.journal=Path(journal);self.state_path=self.journal.with_suffix(self.journal.suffix+".state.json"); self.seq=0; self.prev=None; self.halted=False;self.ready=False
        self.manifest_fingerprint=hashlib.sha256(json.dumps([{k:x[k] for k in ('market','symbol','sha256')} for x in manifest],sort_keys=True,separators=(',',':')).encode()).hexdigest()
        self.portfolio=Portfolio(); self.observations={}; self.agent_cutoff=None; self.covered=set(); self.agent_status='disconnected'; self.agent_lifecycle=None; self.agent_seen=None; self.proposals={}; self.gate=Gate(ReportStore(self.journal.parent/(self.journal.stem+"_ptdp")))
        for entry in manifest:
            key=entry["market"]+":"+entry["symbol"]
            if entry["market"] not in UNIVERSE or not entry["symbol"].isalnum() or key in self.feeds:
                raise ValueError("invalid or duplicate instrument")
            raw=Path(entry["path"]).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=entry["sha256"]: raise ValueError("dataset digest mismatch")
            d=json.loads(raw)
            self.feed_metadata[key]=validate_dataset(d,entry)
            if entry["market"]=="SA" and d.get("market")!="SA": raise ValueError("Saudi dataset market not verified")
            p=ScheduledPlatform(d["rows"],key,d["sessions"],1,d["source"])
            self.feeds[key]=p; self.times[key]=[x["t"]+300000 for x in d["rows"]]
        if not self.feeds or type(cutoff)!=int: raise ValueError("dataset and integer UTC ms cutoff required")
        if self.journal.exists():
            self._restore();self.ready=True;self.log("session_recovered",{"cutoff":self.cutoff,"portfolio":self.portfolio.snapshot()})
        else:
            if self.state_path.exists():raise ValueError("state checkpoint exists without journal")
            self.ready=True;self.log("start",{"cutoff":cutoff,"portfolio":self.portfolio.snapshot(),"event_mode":self.event_mode})
    def _journal_entries(self):
        entries=[];prev=None
        for line in self.journal.read_text(encoding="utf8").splitlines():
            e=json.loads(line);body={k:v for k,v in e.items() if k!='sha256'}
            digest=hashlib.sha256(json.dumps(body,sort_keys=True,allow_nan=False).encode()).hexdigest()
            if e.get('seq')!=len(entries)+1 or e.get('prev')!=prev or e.get('sha256')!=digest:raise ValueError("session journal integrity check failed")
            entries.append(e);prev=e['sha256']
        if not entries:raise ValueError("empty recovery journal")
        return entries
    def _restore(self):
        if not self.state_path.exists():raise ValueError("recovery checkpoint missing")
        entries=self._journal_entries();state=json.loads(self.state_path.read_text())
        if state.get('version')!=1 or state.get('manifest_fingerprint')!=self.manifest_fingerprint:raise ValueError("checkpoint dataset mismatch")
        if state.get('seq')!=len(entries) or state.get('prev')!=entries[-1]['sha256']:raise ValueError("checkpoint and journal are not synchronized")
        if not self.gate.store.verify_chain():raise ValueError("PTDP journal integrity check failed")
        if state['event_mode']!=self.event_mode:raise ValueError("checkpoint mode mismatch")
        if bool(state.get('discovery_mode', False))!=self.discovery_mode:raise ValueError("checkpoint discovery_mode mismatch")
        self.seq=state['seq'];self.prev=state['prev'];self.cutoff=state['cutoff'];self.halted=state['halted']
        self.screen=state['screen'];self.screen_done=state['screen_done'];self.deep_count=state['deep_count'];self.memories=state['memories'];self.last_deep=state['last_deep'];self.recent_events=state.get('recent_events',[])
        self.observations=state['observations'];self.agent_cutoff=state['agent_cutoff'];self.covered=set(state['covered']);self.proposals=state['proposals']
        self.agent_status=state['agent_status'];self.agent_lifecycle=state['agent_lifecycle'];self.agent_seen=None
        if self.agent_lifecycle:
            self.agent_lifecycle=dict(self.agent_lifecycle,status='disconnected',code='interrupted',cutoff=self.cutoff)
        self.portfolio=Portfolio.restore(state['portfolio'],self.gate)
    def _checkpoint(self):
        state=dict(version=1,manifest_fingerprint=self.manifest_fingerprint,seq=self.seq,prev=self.prev,event_mode=self.event_mode,discovery_mode=self.discovery_mode,
            cutoff=self.cutoff,halted=self.halted,screen=self.screen,screen_done=self.screen_done,deep_count=self.deep_count,memories=self.memories,last_deep=self.last_deep,recent_events=self.recent_events,
            observations=self.observations,agent_cutoff=self.agent_cutoff,covered=sorted(self.covered),agent_status=self.agent_status,
            agent_lifecycle=self.agent_lifecycle,proposals=self.proposals,portfolio=self.portfolio.export_state())
        tmp=self.state_path.with_suffix(self.state_path.suffix+'.tmp')
        with tmp.open('w',encoding='utf8') as f:json.dump(state,f,ensure_ascii=False,allow_nan=False);f.flush();os.fsync(f.fileno())
        os.replace(tmp,self.state_path)
    def log(self, action, details):
        e=dict(seq=self.seq+1,prev=self.prev,cutoff=self.cutoff,action=action,details=details)
        e["sha256"]=hashlib.sha256(json.dumps(e,sort_keys=True,allow_nan=False).encode()).hexdigest()
        with self.journal.open("a",encoding="utf8") as f:
            f.write(json.dumps(e,allow_nan=False)+"\n"); f.flush(); os.fsync(f.fileno())
        self.seq+=1;self.prev=e["sha256"]
        if self.ready:self._checkpoint()
    def catalog(self):
        out=[]
        for s in sorted(set(self.feeds)|{m+":"+x for m,ss in UNIVERSE.items() for x in ss}):
            item={"symbol":s,"available":s in self.feeds}
            if s in self.feeds:
                chart=self.chart(s,5,1);bar=chart["bars"][-1] if chart["bars"] else None
                item.update(provider=chart["source"],last_price=bar["c"] if bar else None,
                            last_bar_end=bar["end"] if bar else None)
            out.append(item)
        return out
    def chart(self,symbol,frame=5,limit=120):
        if type(frame)!=int or frame not in FRAMES or type(limit)!=int or not 1<=limit<=500:
            raise ValueError("invalid frame or limit")
        p=self.feeds[symbol]; p.cut=bisect.bisect_right(self.times[symbol],self.cutoff)
        bars=p.read_frame(frame)[-limit:]
        if any(x["end"]>self.cutoff for x in bars): raise RuntimeError("future data")
        return dict(symbol=symbol,frame=frame,cutoff=self.cutoff,bars=bars,source=p.provider,
                    volume_rank=volume_rank(bars,len(bars)-1) if bars else None)
    def bind_agent_token(self, initial_token):
        with self.lock:
            self._active_agent_token=initial_token
            return self._active_agent_token
    def active_agent_token(self):
        with self.lock:
            return self._active_agent_token
    def revoke_agent_token(self, reason="timeout_or_terminated"):
        with self.lock:
            self._active_agent_token=None
            self.agent_status="disconnected"
            self.log("agent_token_revoked",{"reason":str(reason)})
    def rotate_agent_token(self):
        with self.lock:
            self._active_agent_token=token_urlsafe(24)
            self.log("agent_token_rotated",{"cutoff":self.cutoff})
            return self._active_agent_token
    def local_events(self):
        """Objective closed-bar market events across all instruments (no trade recommendations)."""
        events=[]
        for sym in sorted(self.feeds):
            prior=self.observations.get(sym,{})
            bars5=self.chart(sym,5,21)["bars"]
            events.extend(inspect_market(sym,bars5,prior.get("levels",[]),self.cutoff))
            bars15=self.chart(sym,15,21)["bars"]
            if len(bars15)>=2 and bars15[-1]["end"]==self.cutoff:
                for ev in inspect_market(sym,bars15,[],self.cutoff):
                    events.append(dict(ev,frame=15))
        return dict(cutoff=self.cutoff,methodology_verified=False,advisory_only=True,events=events)
    def screening(self):
        if not self.event_mode:raise ValueError("event mode is disabled")
        if self.screen is None or self.screen["cutoff"]!=self.cutoff:
            self.screen=shortlist({s:self.chart(s,5,21)["bars"] for s in self.feeds},self.observations,self.cutoff)
            self.screen["raw_candidates"]=self.screen["candidates"]
            self.screen["candidates"]=prioritize(self.screen,self.memories,self.observations,self.cutoff,self.last_deep)
            self.screen["tracked_count"]=len(self.memories)
            self.screen["review_due_count"]=sum(m["state"] in ("review_due","expired") for m in self.memories.values())
            # Initial investigation establishes context, even at the market open.
            if not self.deep_count:
                pool=[s for s in sorted(self.feeds) if s!="US:SPY" and self.chart(s,5,1)["bars"]]
                if not self.screen["candidates"]:self.screen["candidates"]=[dict(symbol=s,priority=0,signals=[]) for s in pool[:3]]
            # Periodic exploration reduces starvation from the heuristic ranking.
            if self.deep_count and self.cutoff%3600000==0 and len(self.screen["candidates"])<3:
                pool=sorted(s for s in self.feeds if s!="US:SPY" and self.chart(s,5,1)["bars"])
                if pool:
                    chosen=min(pool,key=lambda s:(self.observations.get(s,{}).get("cutoff",-1),s))
                    if chosen not in [c["symbol"] for c in self.screen["candidates"]]:
                        self.screen["candidates"]=self.screen["candidates"]+[dict(symbol=chosen,priority=0,signals=[],exploration=True)]
            self.screen["required_symbols"]=[c["symbol"] for c in self.screen["candidates"]]
            if self.screen["required_symbols"] and "US:SPY" in self.feeds:self.screen["required_symbols"].append("US:SPY")
            self.screen["requires_model"]=bool(self.screen["required_symbols"])
            self.log("screening",self.screen)
        return self.screen
    def action(self, a):
        op=a["op"]
        if op=="agent_status":
            status=a.get("status");model=a.get("model");code=a.get("code")
            allowed={"connected","investigating","waiting","ready","budget_exhausted","failed","disconnected"}
            codes={None,"missing_key","authentication","rate_limit","provider_error","network","invalid_response","request_budget","call_budget","stale_scan","unsupported_universe","local_error","interrupted"}
            if status not in allowed or code not in codes or not isinstance(model,str) or not 1<=len(model)<=100:raise ValueError("invalid lifecycle state")
            if not all(c.isalnum() or c in "-._:" for c in model):raise ValueError("invalid model identifier")
            if a.get("cutoff")!=self.cutoff:raise ValueError("stale agent state")
            used=a.get("calls_used",0);limit=a.get("calls_limit",0)
            if type(used)!=int or type(limit)!=int or not 0<=used<=limit<=20:raise ValueError("invalid call budget")
            budget=a.get("budget")
            if budget is not None:
                keys={'completed','input_tokens','output_tokens','reasoning_tokens','cached_tokens','cache_write_tokens','request_bytes','estimated_usd','remaining_estimated_usd','cache_hit_rate','stop_reason'}
                if set(budget)!=keys or any(type(budget[k]) not in (int,float) for k in keys-{'stop_reason'}) or budget['stop_reason'] is not None and not isinstance(budget['stop_reason'],str):raise ValueError("invalid API budget telemetry")
            info=dict(status=status,model=model,code=code,calls_used=used,calls_limit=limit,cutoff=self.cutoff,budget=budget)
            self.agent_seen=time.monotonic()
            changed=info!=self.agent_lifecycle
            self.agent_lifecycle=info
            if changed:self.log("agent_status",info)
            return {"recorded":True}
        if op=="local_done":
            if not self.event_mode or a.get("cutoff")!=self.cutoff or self.screening()["requires_model"]:raise ValueError("model investigation required or stale")
            if self.agent_cutoff==self.cutoff:raise ValueError("decision already finalized")
            self.agent_cutoff=self.cutoff;self.screen_done=True
            self.log("local_done",{"cutoff":self.cutoff,"screened":self.screen["scanned"],"universe":len(self.feeds),"methodology_verified":False})
            return {"recorded":True}
        if op=="agent_done":
            required=set(self.screening()["required_symbols"]) if self.event_mode else set(self.feeds)
            if self.discovery_mode and self.event_mode:
                if a.get("cutoff")!=self.cutoff or not self.covered or not required.issubset(self.covered):raise ValueError("stale or incomplete agent observation")
            elif a.get("cutoff")!=self.cutoff or self.covered!=required or not required:raise ValueError("stale or incomplete agent observation")
            if self.event_mode:
                self.deep_count+=1;self.last_deep=self.cutoff
                # Never release automatic replay while completed timing alerts remain uninvestigated.
                due=sorted((m for m in self.memories.values() if m.get("timing_completed") and m["state"]=="review_due"),key=lambda m:(m["last_event"],m["symbol"]))
                if due:
                    chosen=[dict(symbol=m["symbol"],priority=200,signals=m["events"],reason="timing_backlog") for m in due[:3]]
                    self.screen=dict(self.screen,candidates=chosen,required_symbols=[x["symbol"] for x in chosen]+(["US:SPY"] if "US:SPY" in self.feeds else []),requires_model=True,review_due_count=len(due))
                    self.covered.clear();self.screen_done=False
                    self.log("timing_batch_pending",{"cutoff":self.cutoff,"remaining":len(due),"next_symbols":self.screen["required_symbols"]})
                    return {"recorded":True,"finalized":False,"remaining_timing_reviews":len(due)}
                self.screen_done=True
            extra_discoveries=sorted(self.covered-required)
            self.agent_cutoff=self.cutoff;self.agent_status="ready";self.log(op,{"cutoff":self.cutoff,"independent_discoveries":extra_discoveries});return {"recorded":True,"finalized":True,"independent_discoveries":extra_discoveries}
        if op=="auto_advance":
            if self.agent_cutoff!=self.cutoff:raise ValueError("waiting for agent decision")
            if self.event_mode and any(m.get("timing_completed") and m["state"]=="review_due" for m in self.memories.values()):raise ValueError("pending timing review")
            return self.action({"op":"advance"})
        if op=="advance":
            if any(p["status"]=="pending" for p in self.proposals.values()):raise ValueError("review pending proposal before advancing")
            if self.halted or (self.portfolio.halted and not self.portfolio.positions): raise ValueError("session halted")
            nxt=[ts[i] for ts in self.times.values() if (i:=bisect.bisect_right(ts,self.cutoff))<len(ts)]
            if not nxt:
                if self.portfolio.pending:
                    sha=self.portfolio.pending[1].report_sha256;self.proposals[sha]["status"]="execution_refused";self.portfolio.pending=None
                return {"advanced":False,"cutoff":self.cutoff}
            if self.event_mode:
                for m in self.memories.values():
                    if m.get("timing_completed") and m["state"]=="review_due" and not m.get("missed_logged"):
                        m["missed_logged"]=True
                        self.log("timing_window_missed",{"symbol":m["symbol"],"trigger_cutoff":m["last_event"],"departed_cutoff":self.cutoff,"reason":"not_investigated_before_advance","methodology_verified":False})
            self.cutoff=min(nxt)
            self.covered.clear();self.screen=None;self.screen_done=False
            bars={}
            for sym,ts in self.times.items():
                i=bisect.bisect_left(ts,self.cutoff)
                if i<len(ts) and ts[i]==self.cutoff:
                    b=self.chart(sym,5,1)["bars"]
                    if b:bars[sym]=b[-1]
            for sym in bars:
                prior=self.observations.get(sym,{})
                if sym in self.memories:
                    old=self.memories[sym];recent=self.chart(sym,5,21)["bars"]
                    frames={5:recent}
                    steps=old.get("timing_steps",[]);idx=old.get("timing_index",0)
                    if idx<len(steps):
                        frame=steps[idx]["frame"]
                        if frame!=5:frames[frame]=self.chart(sym,frame,2)["bars"]
                    new=memory_update(old,recent,self.cutoff,frames)
                    self.memories[sym]=new
                    if old["state"]!=new["state"] or old.get("timing_index",0)!=new.get("timing_index",0):self.log("opportunity_memory",new)
                signals=inspect_market(sym,self.chart(sym,5,21)["bars"],prior.get("levels",[]),self.cutoff)
                if signals:self.recent_events=(self.recent_events+signals)[-200:];self.log("local_monitor",{"symbol":sym,"signals":signals,"mode":"shadow_only","methodology_verified":False})
            self.portfolio.step(bars,self.cutoff,self.gate,self.log,self.proposals)
            self.log(op,{"portfolio":self.portfolio.snapshot()})
            return {"advanced":True,"cutoff":self.cutoff}
        if op=="owner_decision":
            p=self.proposals[a["sha256"]]; choice=a["choice"]
            if p["status"]!="pending" or choice not in ("approve","reject","wait"):raise ValueError("invalid decision")
            if choice=="approve" and (not p["assessment"] or self.halted or p["cutoff"]!=self.cutoff):raise ValueError("stale or halted proposal")
            if choice=="approve":
                if self.portfolio.halted or self.portfolio.pending or self.portfolio.positions:raise ValueError("portfolio unavailable")
                if parse_time(p["report"]["decision"]["valid_until"])<parse_time(iso(self.cutoff)):raise ValueError("expired")
                permit=self.gate.approve(a["sha256"],by="owner",at=iso(self.cutoff))
                self.portfolio.queue(p["symbol"],permit,p["report"],self.cutoff)
            p["status"]={"approve":"approved_pending_fill","reject":"rejected","wait":"deferred"}[choice]
            self.log(op,{"sha256":a["sha256"],"choice":choice,"executed":False});return {"status":p["status"],"executed":False}
        if op=="halt":
            self.halted=True;self.portfolio.halted=True
            if self.portfolio.pending:
                sha=self.portfolio.pending[1].report_sha256;self.proposals[sha]["status"]="execution_refused";self.portfolio.pending=None
            for p in self.proposals.values():
                if p["status"]=="pending":p["status"]="rejected"
            for sym in list(self.portfolio.positions):
                self.portfolio.close(sym,self.portfolio.marks[sym],iso(self.cutoff),"owner_halt",self.gate,self.log)
            self.log(op,{"portfolio":self.portfolio.snapshot()});return {"halted":True}
        if op in ("analysis","zone","trendline","paper_intent"):
            if self.halted:raise ValueError("session halted")
            if a.get("symbol") not in self.feeds:raise ValueError("unknown instrument")
            if self.event_mode and not self.discovery_mode and a["symbol"] not in self.screening()["required_symbols"]:raise ValueError("instrument not selected for deep investigation")
            if len(json.dumps(a))>(MAX_ACTION if op=="paper_intent" else 8192):raise ValueError("action too large")
            if op=="paper_intent":
                if a["symbol"]=="US:SPY":raise ValueError("SPY is reference only")
                if self.agent_cutoff==self.cutoff:raise ValueError("decision already finalized")
                return self.paper_intent(a)
            if a.get("cutoff")!=self.cutoff:raise ValueError("stale observation")
            if op=="analysis":
                if not isinstance(a.get("note"),str) or not a["note"].strip():raise ValueError("analysis note required")
                # Preserve the observation, but only chart levels that match a revealed OHLC value.
                obs=dict(a); valid=[]; rejected=0
                supplied=a.get("levels",[])
                if not isinstance(supplied,list):supplied=[];rejected+=1
                for level in supplied[:24]:
                    try:
                        if not isinstance(level,dict):raise ValueError()
                        frame=level["frame"]; price=level["price"]; end=level["bar_end"]
                        if type(frame)!=int or frame not in FRAMES or type(end)!=int or end>self.cutoff:raise ValueError()
                        if type(price) not in (float,int) or not math.isfinite(price) or price<=0:raise ValueError()
                        if level["kind"] not in ("support","resistance","trigger","invalidation"):raise ValueError()
                        reason=level["reason_ar"]
                        if not isinstance(reason,str) or not reason.strip():raise ValueError()
                        rows=self.chart(a["symbol"],frame,500)["bars"]
                        if not any(x["end"]==end and any(abs(x[k]-price)<=1e-6 for k in "ohlc") for x in rows):raise ValueError()
                        valid.append(dict(frame=frame,price=price,bar_end=end,kind=level["kind"],reason_ar=reason[:500]))
                    except (KeyError,TypeError,ValueError):rejected+=1
                obs["levels"]=valid;obs["rejected_levels"]=rejected
                obs["timing_steps"]=validate_timing(obs.get("timing_steps"),valid)
                obs["timing_status"]="registered" if obs["timing_steps"] else "unregistered"
                allowed_decisions=("wait","reject","candidate","abstain") if self.discovery_mode else ("wait","reject","candidate")
                if obs.get("decision") not in allowed_decisions:obs["decision"]="unclassified"
                self.observations[a["symbol"]]=obs;a=obs
                if self.event_mode and a["symbol"]!="US:SPY":
                    m=memory_plan(a["symbol"],obs,self.memories.get(a["symbol"]));self.memories[a["symbol"]]=m;self.log("opportunity_memory",m)
                self.covered.add(a["symbol"])
            self.log(op,a);return {"recorded":True,"executed":False,"methodology_verified":False}
        raise ValueError("unknown or prohibited operation")
    def paper_intent(self, a):
        """PTDP v1.0: a trade intent is accepted only with a valid pre-trade report whose data
        cutoff is not after the replay cutoff. The report is frozen either way. Nothing executes."""
        rep=a.get("ptdp_report"); now=datetime.fromtimestamp(self.cutoff/1000,tz=timezone.utc).isoformat()
        if not isinstance(rep,dict):
            res=dict(ok=False,status="missing",errors=["PTDP v1.0: paper_intent needs ptdp_report"],sha256=None)
        else:
            cap=(rep.get("execution_plan") or {}).get("capital") or 0.0
            extra=[]
            try:
                if parse_time(rep["header"]["data_cutoff"])>parse_time(now):extra.append("safeguard: report data_cutoff is after the replay cutoff (future data)")
                if rep["header"]["symbol"] not in (a["symbol"],a["symbol"].split(":")[-1]):extra.append("header.symbol does not match the intent")
            except (KeyError,TypeError,ValueError,AttributeError):pass
            if rep.get("mode")!="paper_user":return {"recorded":False,"executed":False,"accepted":False,"methodology_verified":False,"ptdp":{"errors":["paper_user only"]}}
            if rep.get("decision",{}).get("status")=="complete_awaiting_approval":
                try:
                    if not a["symbol"].startswith("US:") or rep["header"]["currency"]!="USD" or rep["header"]["side"]!="long":raise ValueError()
                    if parse_time(rep["header"]["data_cutoff"])!=parse_time(now):raise ValueError()
                    if len(rep["execution_plan"]["orders"])!=1 or rep["execution_plan"]["orders"][0]["type"]!="next_open":raise ValueError()
                    if rep["risk"]["costs"]!=COSTS or rep["targets"]["first"]["exit_fraction"]!=1 or rep["risk"]["stop"]["confirm_timeframe"] not in ("5m","5"):raise ValueError()
                    last=self.chart(a["symbol"],5,1)["bars"][-1]
                    if last["end"]!=self.cutoff or abs(last["c"]-rep["execution_plan"]["orders"][0]["price"])>1e-6:raise ValueError()
                    if self.portfolio.positions or self.portfolio.pending or self.portfolio.halted or any(p["status"]=="pending" for p in self.proposals.values()):raise ValueError()
                    assessment=assess(a["opportunity_assessment"])
                    rep=dict(rep,opportunity_assessment=assessment)
                except (KeyError,ValueError,TypeError,IndexError):extra.append("unsupported or stale paper plan; requires current USD long, one next_open, 5m stop, fixed costs, assessment and empty account")
            rv=self.gate.submit(rep,self.portfolio.state(),now=now)
            res=dict(ok=rv.ok and not extra,status=rv.status,errors=rv.errors+extra,warnings=rv.warnings,sha256=rv.sha256)
        assessment=None
        if res["ok"] and a.get("opportunity_assessment") is not None:
            try: assessment=assess(a["opportunity_assessment"])
            except (ValueError,TypeError,KeyError):
                res["ok"]=False; res["errors"].append("invalid opportunity assessment")
        if res["ok"] and rep.get("mode")=="paper_user" and res["status"]=="complete_awaiting_approval":
            if res["sha256"] in self.proposals:raise ValueError("duplicate proposal")
            self.proposals[res["sha256"]]=dict(report=self.gate.store.report(res["sha256"]),report_ar=render_ar(self.gate.store.report(res["sha256"])),symbol=a["symbol"],status="pending",cutoff=self.cutoff,assessment=assessment)
        details={k:v for k,v in a.items() if k!="ptdp_report"}
        self.log("paper_intent" if res["ok"] else "paper_intent_rejected",dict(details,ptdp=dict(res)))
        return {"recorded":True,"executed":False,"accepted":res["ok"],"ptdp":res,
                "methodology_verified":False,"approval_required":res["ok"] and res["status"]=="complete_awaiting_approval"}
    def readiness(self):
        providers=sorted({p.provider for p in self.feeds.values()})
        remaining=any(bisect.bisect_right(ts,self.cutoff)<len(ts) for ts in self.times.values())
        configured=os.environ.get("TRADINGLAB_AGENT_MODEL","").strip()
        lifecycle=dict(self.agent_lifecycle or {"status":"disconnected","model":None,"code":None})
        age=None if self.agent_seen is None else round(time.monotonic()-self.agent_seen,1)
        if age is not None and age>210 and lifecycle["status"] not in ("failed","budget_exhausted","disconnected"):
            lifecycle["status"]="disconnected";lifecycle["code"]="network"
        model=lifecycle.get("model") or configured
        lifecycle["heartbeat_age_seconds"]=age
        lifecycle["awaiting_approval"]=any(p["status"]=="pending" for p in self.proposals.values())
        return dict(mode="replay",data_mode="historical",providers=providers,
                    model=model or None,model_configured=bool(model),agent_lifecycle=lifecycle,replay_complete=not remaining,
                    live_execution=False,live_feed_connected=False,pre_trade_protocol="PTDP v1.0 enforced on paper_intent",
                    observed_count=len(self.covered),universe_count=len(self.feeds),event_mode=self.event_mode,discovery_mode=self.discovery_mode,screening=self.screen,screen_done=self.screen_done,tracked_count=len(self.memories),broker_connected=False,halted=self.halted or (self.portfolio.halted and not self.portfolio.positions),cutoff=self.cutoff,agent_status=self.agent_status,agent_cutoff=self.agent_cutoff,paper_execution=True,
                    blockers=["authorized live feed","independent validation","execution risk review","owner authorization"])
def handler(lab,token,owner_token=None,token_getter=None):
    class H(BaseHTTPRequestHandler):
        def send(self,obj,status=200,html=False):
            body=obj.encode() if html else json.dumps(obj,allow_nan=False).encode()
            self.send_response(status);self.send_header("Content-Type","text/html; charset=utf-8" if html else "application/json")
            self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*args):pass
        def authorized(self):
            cur=token_getter() if token_getter is not None else token
            agent_ok=bool(cur) and compare_digest(self.headers.get("Authorization",""),"Bearer "+cur)
            return agent_ok or self.owner_authorized()
        def owner_authorized(self):
            return bool(owner_token) and compare_digest(self.headers.get("Authorization",""),"Bearer "+owner_token)
        def do_GET(self):
            p=urlsplit(self.path)
            if p.path=="/":return self.send(Path(__file__).with_name("index.html").read_text(),html=True)
            if p.path=="/workstation":return self.send(Path(__file__).with_name("workstation.html").read_text(),html=True)
            if not self.authorized():return self.send({"error":"unauthorized"},401)
            try:
                with lab.lock:
                    q=parse_qs(p.query)
                    if p.path=="/api/screening":return self.send(lab.screening())
                    if p.path=="/api/events":return self.send(lab.local_events())
                    if p.path=="/api/identity":return self.send({"role":"owner" if self.owner_authorized() else "agent"})
                    if p.path=="/api/opportunity-memory":return self.send(lab.memories)
                    if p.path=="/api/observations":return self.send(lab.observations)
                    if p.path=="/api/portfolio":return self.send(lab.portfolio.snapshot())
                    if p.path=="/api/proposals":return self.send(lab.proposals)
                    if p.path=="/api/activity":return self.send([json.loads(line) for line in lab.journal.read_text().splitlines()][-100:])
                    if p.path=="/api/stocks":return self.send(lab.catalog())
                    if p.path=="/api/readiness":return self.send(lab.readiness())
                    if p.path=="/api/chart":return self.send(lab.chart(q["symbol"][0],int(q.get("frame",[5])[0]),int(q.get("limit",[120])[0])))
                    return self.send({"error":"not found"},404)
            except (KeyError,ValueError,TypeError):return self.send({"error":"invalid request"},400)
        def do_POST(self):
            if not self.authorized():return self.send({"error":"unauthorized"},401)
            if self.path!="/api/action":return self.send({"error":"not found"},404)
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=MAX_ACTION:raise ValueError()
                a=json.loads(self.rfile.read(n))
                if not isinstance(a,dict):raise ValueError()
                if a.get("op") in ("owner_decision","advance","auto_advance","halt","revoke_agent_token","rotate_agent_token") and not self.owner_authorized():return self.send({"error":"owner token required"},403)
                if a.get("op")=="revoke_agent_token" and hasattr(lab,"revoke_agent_token"):
                    lab.revoke_agent_token(a.get("reason","timeout_or_terminated"))
                    return self.send({"revoked":True})
                if a.get("op")=="rotate_agent_token" and hasattr(lab,"rotate_agent_token"):
                    new_tok=lab.rotate_agent_token()
                    return self.send({"rotated":True,"agent_token":new_tok})
                with lab.lock:return self.send(lab.action(a))
            except (KeyError,ValueError,TypeError,PTDPError) as e:return self.send({"error":str(e)},400)
    return H
def main():
    p=argparse.ArgumentParser();p.add_argument("--manifest",required=True);p.add_argument("--cutoff",required=True,type=int);p.add_argument("--journal",required=True);p.add_argument("--port",type=int,default=8777);p.add_argument("--event-mode",action="store_true");p.add_argument("--discovery-mode",action="store_true");a=p.parse_args()
    lab=Lab(json.loads(Path(a.manifest).read_text()),a.cutoff,a.journal,event_mode=a.event_mode,discovery_mode=a.discovery_mode)
    token=os.environ.get("TRADINGLAB_TERMINAL_TOKEN") or token_urlsafe(24)
    lab.bind_agent_token(token)
    owner_token=token_urlsafe(32)
    server=ThreadingHTTPServer(("127.0.0.1",a.port),handler(lab,token,owner_token,token_getter=lab.active_agent_token))
    print("Owner token (do not share with agent): "+owner_token,flush=True)
    print("Local workstation: http://127.0.0.1:"+str(a.port)+"/workstation  |  Session token: "+token,flush=True)
    server.serve_forever()
if __name__=="__main__":main()
