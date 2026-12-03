"""Explicit, bounded OpenAI workstation research client. No real money.
Never grants owner approval. Only sends revealed market data and repository rule summaries.
"""
import argparse,json,os,time,urllib.request,urllib.error
from pathlib import Path
from urllib.parse import quote
from request_builder import build_request
from api_budget import Budget,BudgetError
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--execute-model",action="store_true")
    p.add_argument("--model",default="gpt-6.2-astra")
    p.add_argument("--effort",choices=["low","medium","high"],default="medium")
    p.add_argument("--max-output-tokens",type=int,default=10000)
    p.add_argument("--max-calls",type=int,required=True)
    p.add_argument("--port",type=int,default=8777)
    p.add_argument("--max-request-bytes",type=int,default=200000)
    p.add_argument("--max-total-bytes",type=int,default=1000000)
    p.add_argument("--max-estimated-usd",type=float,required=True)
    p.add_argument("--budget-state",type=Path,required=True)
    a=p.parse_args()
    if not a.execute_model or not 1<=a.max_calls<=20 or not 1000<=a.max_output_tokens<=25000: p.error("explicit paid-call opt-in and 1–20 call ceiling required")
    token=os.environ["TRADINGLAB_TERMINAL_TOKEN"]; key=os.environ.get("OPENAI_API_KEY")
    def api(path,body=None):
        req=urllib.request.Request("http://127.0.0.1:"+str(a.port)+path,data=None if body is None else json.dumps(body,allow_nan=False).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
    rules=json.loads((ROOT/"runtime/COURSE_RULE_REGISTRY_V08.json").read_text())["rules"]
    schema=json.loads((ROOT/"runtime/ptdp_schema.json").read_text())
    system="""You are an UNQUALIFIED research trader using Abu Abdullah's registered methodology. Return JSON only, {actions:[...]}. Opportunity memory contains scheduling events only, not proof of a valid entry. Reassess every crossing, expiry and invalidation independently. Prior observations are historical hypotheses, not confirmed facts. Reassess them against the new closed bars; explicitly identify which prior conditions were met, invalidated, or remain missing. Read all supplied charts; identify location, golden rule, entry pattern, opposing evidence; never invent. For every symbol return op analysis, symbol, decision (wait/reject/candidate), note (Arabic factual observations with bar timestamps), next_condition_ar (specific missing confirmation), and optional levels array of objects {frame:5|15|60|1440,price:number,kind:support|resistance|trigger|invalidation,reason_ar:string,bar_end:integer UTC milliseconds}. Each level must correspond exactly to an OHLC price of a supplied closed bar on that frame, and bar_end must match its end. For each wait or candidate, provide optional timing_steps (1–4 ordered objects {op,frame,price?}). Supported op: close_above, close_below, touch (price must match an OHLC value in levels, may be referenced on a different timeframe), bullish_body_engulf, close_above_previous_high. frame must be 5,15,60,1440. Sequence starts AFTER the current cutoff; stages match only on distinct closed candle cutoffs. Encode the earliest meaningful FUTURE review event, not necessarily every condition for entry. If a valid confirmation already occurred at the latest cutoff, evaluate entry NOW; do not add an arbitrary future retest. If an intermediate condition requires interpretation or invalidation must be checked, schedule review there rather than asserting a complete model. Use only mechanically expressible conditions, and do not misrepresent a scheduling heuristic as a teacher-stated requirement. Do not universally require breakout plus retest plus another pattern: distinguish a broken-high zone from the specific intraday entry model and cite the applicable rule. If all conditions are already satisfied but entry is uneconomic, say so and identify a genuinely new setup to monitor. If no grounded timing condition exists, omit timing_steps. Fractional shares ARE supported; never reject for inability to buy a whole share. No readiness percentage for incomplete setups; state missing conditions instead. Never approve. Only propose if a completed pattern is grounded in actual closed bars, one USD long next_open order at latest 5m close, one position, fractional quantity allowed, fixed cost model, 5m stop, full first-target exit. A proposal action has op paper_intent, symbol, ptdp_report conforming exactly to provided schema, opportunity_assessment {version:toa-v1,components:{zone,golden_rule,pattern,confluence,volume_liquidity,risk_reward,opposing_evidence}} each with score 0..100, reason_ar, evidence_ref, methodology_ref. Score is quality, not probability. Use exact registry terms and source IDs; no synthetic examples. Use timestamps with timezone, data cutoff equal to supplied clock, and the precise approval question هل تعتمد تنفيذ الصفقة وفق الخطة الموضحة أعلاه؟. If unsure, wait. Do not force opportunities. SPY is a market reference only, not a trade candidate. Use the true latest bar close as the planned price, no position when cash is insufficient. The data may be previously examined; this is operational testing, not independent evidence."""
    budget=Budget(a.budget_state,a.model,a.max_calls,a.max_request_bytes,a.max_total_bytes,a.max_estimated_usd)
    calls=budget.state['attempted'];last=None
    def report(status,code=None):
        current=api("/api/readiness")["cutoff"]
        snap=budget.snapshot()
        api("/api/action",dict(op="agent_status",status=status,model=a.model,code=code,cutoff=current,calls_used=snap['attempted'],calls_limit=a.max_calls,
            budget={k:snap[k] for k in ('completed','input_tokens','output_tokens','reasoning_tokens','cached_tokens','cache_write_tokens','request_bytes','estimated_usd','remaining_estimated_usd','cache_hit_rate','stop_reason')}))
    def fail(code):
        report("failed",code);raise SystemExit("Pilot stopped: "+code)
    if not key:fail("missing_key")
    report("connected")
    while True:
        state=api("/api/readiness");cut=state["cutoff"]
        if state["halted"] or state.get("replay_complete"):break
        if any(p["status"]=="pending" for p in api("/api/proposals").values()):report("waiting");time.sleep(2);continue
        if cut==last or state.get("agent_cutoff")==cut:report("waiting");time.sleep(2);continue
        screen=api("/api/screening") if state.get("event_mode") else None
        if screen is not None:
            if screen["cutoff"]!=cut:continue
            if not screen["requires_model"]:
                api("/api/action",dict(op="local_done",cutoff=cut));last=cut
                report("ready")
                continue
            syms=screen["required_symbols"]
        else:
            syms=[x["symbol"] for x in api("/api/stocks") if x["available"]]
        if calls>=a.max_calls:break
        if len(syms)>5:fail("unsupported_universe")
        report("investigating")
        obs=[]
        for s in syms:
            frames=[api("/api/chart?symbol="+quote(s)+"&frame="+str(f)+"&limit=45") for f in (1440,60,15,5)]
            if any(x["cutoff"]!=cut for x in frames):break
            obs.append(dict(symbol=s,frames=frames))
        if len(obs)!=len(syms):continue
        port=api("/api/portfolio")
        prior=api("/api/observations")
        context={s:prior[s] for s in syms if s in prior and prior[s].get("cutoff",cut)<=cut}
        memories=api("/api/opportunity-memory") if state.get("event_mode") else {}
        # Preserve all OHLCV and evidence fields while eliminating redundant JSON whitespace.
        payload={"opportunity_memory":{s:memories[s] for s in syms if s in memories},"prior_observations":context,"screening":screen,"cutoff":cut,"portfolio":{k:port[k] for k in ("cash","equity","positions","pending","halted")},"costs":{"commission_pct":0.0,"commission_min":0.02,"commission_max":None,"slippage_pct":0.001},"observations":obs}
        reqbody,prefix_hash=build_request(a.model,a.effort,a.max_output_tokens,system,rules,schema,payload)
        try:budget.preflight(len(reqbody),a.max_output_tokens,','.join(syms))
        except BudgetError:
            report("budget_exhausted","request_budget");return
        calls=budget.state['attempted'];report("investigating")
        req=urllib.request.Request("https://api.openai.com/v1/responses",data=reqbody,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,timeout=180) as resp: raw=json.load(resp)
        except urllib.error.HTTPError as e:fail("authentication" if e.code in (401,403) else "rate_limit" if e.code==429 else "provider_error")
        except (OSError,TimeoutError):fail("network")
        except ValueError:fail("invalid_response")
        if raw.get("status")!="completed":fail("invalid_response")
        budget.complete(raw.get('usage') or {},','.join(syms));calls=budget.state['attempted']
        output="".join(c["text"] for item in raw.get("output",[]) if item.get("type")=="message" for c in item.get("content",[]) if c.get("type")=="output_text")
        if not output:fail("invalid_response")
        try:actions=json.loads(output)["actions"]
        except (ValueError,KeyError,TypeError):fail("invalid_response")
        if not isinstance(actions,list) or any(not isinstance(x,dict) or x.get("op") not in ("analysis","paper_intent") or x.get("symbol") not in syms for x in actions):fail("invalid_response")
        if {x["symbol"] for x in actions if x["op"]=="analysis" and isinstance(x.get("note"),str) and x["note"].strip()}!=set(syms):fail("invalid_response")
        if sum(x["op"]=="paper_intent" for x in actions)>1:fail("invalid_response")
        if api("/api/readiness")["cutoff"]!=cut:fail("stale_scan")
        for x in actions:
            x["cutoff"]=cut
            if x["op"]=="analysis":x["agent"]={"provider":"openai","model":a.model,"response_id":raw.get("id")}
            if x["op"]=="paper_intent":
                trade_report=x.get("ptdp_report")
                if not isinstance(trade_report,dict) or x["symbol"]=="US:SPY":fail("invalid_response")
                trade_report["agent"]={"name":"openai-research","model":a.model,"version":"workstation-pilot-v1"}
            result=api("/api/action",x)
            if x["op"]=="paper_intent":print("PTDP accepted:",result.get("accepted"),"errors:",result.get("ptdp",{}).get("errors"),flush=True)
        completion=api("/api/action",{"op":"agent_done","cutoff":cut})
        last=cut if completion.get("finalized",True) else None
        report("ready" if last==cut else "waiting")
        print("Completed model scan",calls,"/",a.max_calls,"cutoff",cut,"request bytes",len(reqbody),"stable prefix",prefix_hash[:12],"budget",budget.snapshot(),flush=True)
    report("budget_exhausted","call_budget") if calls>=a.max_calls else report("disconnected")
    print("Pilot call limit reached or session halted. No further model calls.",flush=True)
if __name__=="__main__":main()
