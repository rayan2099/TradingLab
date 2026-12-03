"""External reasoning client: only sees revealed API bars. No vendor calls by default.
Run in an isolated environment without private future datasets or owner token.
A supplied executable receives JSON on stdin and returns JSON on stdout; this is
an explicit adapter, not a substitute model. No credentials are transmitted to it by this client.
"""
import argparse,json,os,subprocess,time,urllib.request,sys
def main():
    p=argparse.ArgumentParser();p.add_argument("--url",default="http://127.0.0.1:8777");p.add_argument("--interval",type=float,default=2);p.add_argument("command",nargs=argparse.REMAINDER);a=p.parse_args()
    if a.url!="http://127.0.0.1:8777":raise SystemExit("local endpoint only")
    if not a.command:raise SystemExit("explicit reasoning executable required; no automatic model substitution")
    token=os.environ["TRADINGLAB_TERMINAL_TOKEN"]
    def api(path,body=None):
        q=urllib.request.Request(a.url+path,data=None if body is None else json.dumps(body).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with urllib.request.urlopen(q,timeout=20) as r:return json.load(r)
    last=None
    while True:
        state=api("/api/readiness");cut=state["cutoff"]
        if state["halted"]:return
        if cut==last or state.get("agent_cutoff")==cut:time.sleep(a.interval);continue
        symbols=[x["symbol"] for x in api("/api/stocks") if x["available"]]
        portfolio=api("/api/portfolio")
        observations=[]
        from urllib.parse import quote
        for s in symbols:
            frames=[api("/api/chart?symbol="+quote(s)+"&frame="+str(f)+"&limit=80") for f in (1440,60,15,5)]
            if any(d["cutoff"]!=cut for d in frames):break
            observations.append({"symbol":s,"frames":frames})
        if len(observations)!=len(symbols):continue
        payload={"cutoff":cut,"portfolio":portfolio,"observations":observations,"requirements":"Return JSON {actions:[...]}. Analyze all symbols, record Arabic evidence and decisions using op analysis with symbol, cutoff, note. Optional paper_intent needs paper_user PTDP and toa-v1 assessment; use only revealed data, USD long, one next_open at last 5m close, fixed costs 0.02 min and 0.001 slippage, 5m stop, full exit first target. No invented evidence. Never approve. No probability without calibration."}
        # Child inherits only PATH; explicitly configured executable may manage its own authorized credentials.
        result=subprocess.run(a.command,input=json.dumps(payload),text=True,capture_output=True,timeout=300,env={"PATH":os.environ.get("PATH","/usr/bin:/bin")})
        if result.returncode:raise SystemExit("reasoning executable failed; replay remains paused")
        actions=json.loads(result.stdout)["actions"]
        if not isinstance(actions,list):raise SystemExit("invalid reasoning response")
        covered={x.get("symbol") for x in actions if x.get("op")=="analysis" and isinstance(x.get("note"),str) and x["note"].strip()}
        if covered!=set(symbols):raise SystemExit("all observed symbols require an analysis decision")
        if api("/api/readiness")["cutoff"]!=cut:raise SystemExit("replay changed during reasoning; restart client")
        for action in actions:
            if action.get("op") not in ("analysis","zone","trendline","paper_intent"):raise SystemExit("prohibited reasoning action")
            action["cutoff"]=cut;api("/api/action",action)
        api("/api/action",{"op":"agent_done","cutoff":cut});last=cut
if __name__=="__main__":main()
