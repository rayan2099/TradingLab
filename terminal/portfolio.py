"""Owner-supervised USD paper account. No broker adapter. One position/order at a time.
Uses frozen PTDP permits; separate from the forward research track."""
import math
from datetime import datetime, timezone
from ptdp import AccountState, commission, compute_risk, PTDPError, parse_time

FX=3.75
COSTS={"commission_pct":0.0,"commission_min":0.02,"commission_max":None,"slippage_pct":0.001}
def iso(ms):return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat()
class Portfolio:
    def __init__(self):
        self.cash=1000/FX;self.peak=self.cash;self.positions={};self.closed=[];self.pending=None;self.halted=False;self.marks={};self.history=[];self.fees=0
    def equity(self):
        return self.cash+sum(p["qty"]*self.marks.get(s,p["entry"])*(1-COSTS["slippage_pct"])-commission(p["qty"]*self.marks.get(s,p["entry"])*(1-COSTS["slippage_pct"]),COSTS) for s,p in self.positions.items())
    def state(self):
        e=self.equity();return AccountState(equity=e,peak_equity=self.peak,cash=self.cash,halted=self.halted,open_risk=sum(p["risk"] for p in self.positions.values()))
    def snapshot(self):
        e=self.equity();realized=sum(t["pnl"] for t in self.closed)
        start=1000/FX;exposure=sum(p["qty"]*self.marks.get(s,p["entry"]) for s,p in self.positions.items())
        planned_risk=sum(p["risk"] for p in self.positions.values())
        pending=None
        if self.pending:
            s,permit,report,approved=self.pending
            pending=dict(symbol=s,status="approved_pending_fill",approved_cutoff=approved,
                         entry=report["execution_plan"]["orders"][0]["price"],stop=permit.stop,
                         target=permit.target,quantity=permit.max_qty,report_sha256=permit.report_sha256)
        positions=[]
        for s,p in self.positions.items():
            mark=self.marks.get(s,p["entry"]);net=mark*(1-COSTS["slippage_pct"])*p["qty"]
            net-=commission(net,COSTS)
            positions.append(dict(p,current_price=mark,current_pnl=net-p["cost"],
                                  distance_to_stop=(mark-p["stop"])/mark,
                                  distance_to_target=(p["target"]-mark)/mark))
        return dict(currency="USD",sar_per_usd=FX,starting_capital=start,cash=self.cash,equity=e,
                    peak=self.peak,drawdown=max(0,1-e/self.peak),max_drawdown=max(
                        [max(0,1-x["equity"]/max(y["equity"] for y in self.history[:i+1]))
                         for i,x in enumerate(self.history)] or [0]),
                    total_return=e/start-1,realized=realized,unrealized=e-start-realized,
                    fees=self.fees,exposure=exposure,planned_risk=planned_risk,
                    positions=positions,closed=self.closed,history=self.history,
                    halted=self.halted,pending=bool(pending),pending_order=pending)
    def queue(self,key,permit,report,cutoff):
        if self.halted or self.pending or self.positions:raise ValueError("single-position policy")
        self.pending=(key,permit,report,cutoff)
    def export_state(self):
        return dict(cash=self.cash,peak=self.peak,positions=self.positions,closed=self.closed,pending=None if not self.pending else
            dict(symbol=self.pending[0],report_sha256=self.pending[1].report_sha256,report=self.pending[2],approved_cutoff=self.pending[3]),
            halted=self.halted,marks=self.marks,history=self.history,fees=self.fees)
    @classmethod
    def restore(cls,state,gate):
        p=cls()
        for key in ('cash','peak','positions','closed','halted','marks','history','fees'):setattr(p,key,state[key])
        pending=state.get('pending')
        if pending:p.pending=(pending['symbol'],gate.restore_permit(pending['report_sha256']),pending['report'],pending['approved_cutoff'])
        return p
    def close(self,s,raw,at,reason,gate,log):
        p=self.positions.pop(s);fill=raw*(1-COSTS["slippage_pct"]);fee=commission(fill*p["qty"],COSTS);net=fill*p["qty"]-fee;self.cash+=net;self.fees+=fee
        t=dict(p,exit=fill,exit_at=at,reason=reason,pnl=net-p["cost"],exit_fee=fee);self.closed.append(t)
        gate.record_outcome(p["sha"],dict(t,real_money=False));log("paper_exit",t)
    def step(self,bars,cutoff,gate,log,proposals):
        # Bars are the newly revealed, completed 5m interval; fills use its open, never its close.
        if self.pending:
            s,permit,r,approved=self.pending
            b=bars.get(s)
            if b:
                self.pending=None;at=iso(b["t"]);raw=b["o"];sha=permit.report_sha256
                try:
                    if b["t"]!=approved or not permit.stop<raw<permit.target or self.halted:raise ValueError("next open unavailable or plan invalid")
                    fill=raw*(1+COSTS["slippage_pct"])
                    if fill>=permit.target:raise ValueError("entry beyond target")
                    st=self.state()
                    qty=min(permit.max_qty,max(0,(self.cash-.02)/fill))
                    from ptdp import size_for_risk
                    qty=min(qty,size_for_risk(raw,permit.stop,st.equity,COSTS,.01))
                    fee=commission(qty*fill,COSTS);cost=qty*fill+fee
                    risk=cost-(qty*permit.stop*(1-COSTS["slippage_pct"])-commission(qty*permit.stop*(1-COSTS["slippage_pct"]),COSTS))
                    if qty<=0 or cost>self.cash or risk>st.equity*.01:raise ValueError("actual risk or cash limit")
                    if qty+1e-7<permit.max_qty:raise ValueError("quantity changed; fresh approval required")
                    allowed=permit.redeem(permit.symbol,raw,permit.stop,permit.target,at,st)
                    if abs(allowed-qty)>1e-7:raise ValueError("permit quantity mismatch")
                    self.cash-=cost;self.fees+=fee;self.positions[s]=dict(symbol=s,sha=sha,qty=qty,entry=fill,stop=permit.stop,target=permit.target,cost=cost,risk=risk,entry_at=at,entry_fee=fee,mechanism=r["risk"]["stop"]["mechanism"],exit_pending=False)
                    proposals[sha]["status"]="filled";log("paper_fill",self.positions[s])
                except (ValueError,PTDPError) as e:
                    proposals[sha]["status"]="execution_refused";log("paper_refused",{"sha":sha,"reason":str(e)})
            elif cutoff>approved+300000:
                self.pending=None;proposals[permit.report_sha256]["status"]="execution_refused";log("paper_refused",{"sha":permit.report_sha256,"reason":"missing next bar"})
        for s,p in list(self.positions.items()):
            b=bars.get(s)
            if not b:continue
            at=iso(b["end"])
            if p["exit_pending"]:self.close(s,b["o"],iso(b["t"]),p.get("exit_reason","close_stop_next_open"),gate,log)
            elif p["mechanism"]=="touch" and b["l"]<=p["stop"]:self.close(s,min(b["o"],p["stop"]),at,"stop_first",gate,log)
            elif b["h"]>=p["target"] and not (p["mechanism"]=="close" and b["c"]<p["stop"]):self.close(s,max(b["o"],p["target"]),at,"target",gate,log)
            elif p["mechanism"]=="close" and b["c"]<p["stop"]:p["exit_pending"]=True;log("protective_exit_pending",{"symbol":s})
        self.marks.update({s:b["c"] for s,b in bars.items()})
        self.peak=max(self.peak,self.equity())
        if self.equity()<=self.peak*.95:
            self.halted=True
            if self.pending:
                proposals[self.pending[1].report_sha256]["status"]="execution_refused";self.pending=None
            for s in list(self.positions):
                if s in bars:self.close(s,bars[s]["c"],iso(cutoff),"drawdown_halt",gate,log)
            log("risk_halt",{"equity":self.equity()})
        # Any position without a fresh bar at halt is liquidated at its next available open.
        if self.halted:
            for s in list(self.positions):
                if s in bars:self.close(s,bars[s]["o"],iso(bars[s]["t"]),"drawdown_halt",gate,log)
        self.history.append({"cutoff":cutoff,"equity":self.equity()})
