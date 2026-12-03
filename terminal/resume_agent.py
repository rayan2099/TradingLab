"""Resume a bounded paid model batch against an existing paper session.

Does not create a server, reset the replay clock, or authorize trades.
"""
import argparse, getpass, json, os, subprocess, sys, urllib.request
from pathlib import Path
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--execute-model",action="store_true",required=True)
    p.add_argument("--max-calls",type=int,required=True)
    p.add_argument("--model",default="gpt-6.2-astra")
    p.add_argument("--max-estimated-usd",type=float,required=True)
    p.add_argument("--budget-state",type=Path,required=True)
    a=p.parse_args()
    if not 1<=a.max_calls<=20:p.error("max calls must be 1–20")
    token=getpass.getpass("Existing agent Session token (not Owner token): ").strip()
    if not token:p.error("session token required")
    def read(path):
        req=urllib.request.Request("http://127.0.0.1:8777"+path,headers={"Authorization":"Bearer "+token})
        with urllib.request.urlopen(req,timeout=5) as res:return json.load(res)
    try:
        state=read("/api/readiness")
        try:
            role=read("/api/identity")["role"]
        except urllib.error.HTTPError as e:
            if e.code!=404:raise
            # Older running server: require read-only authentication probe.
            # A future batch should use the role endpoint.
            role=None
        if role not in (None,"agent"):p.error("use the agent Session token, not the Owner token")
    except (OSError,ValueError,KeyError):p.error("cannot authenticate to existing workstation")
    if state.get("mode")!="replay" or state.get("live_execution") is not False or state.get("halted") or state.get("replay_complete"):p.error("session is not an active paper replay")
    status=(state.get("agent_lifecycle") or {}).get("status")
    if status not in ("budget_exhausted","failed","disconnected"):p.error("another agent may still be running; stop it before resuming")
    key=os.environ.get("OPENAI_API_KEY") or getpass.getpass("OpenAI API key: ").strip()
    if not key:p.error("API key required")
    env={k:v for k,v in os.environ.items() if k in ("PATH","HOME","LANG","LC_ALL","TMPDIR")}
    env.update(TRADINGLAB_TERMINAL_TOKEN=token,OPENAI_API_KEY=key)
    print("Resuming existing replay at UTC milliseconds",state["cutoff"],"| authorized calls:",a.max_calls,flush=True)
    if role is None:print("Older server: role endpoint unavailable; use only the agent Session token.",flush=True)
    subprocess.run([sys.executable,str(Path(__file__).with_name("openai_pilot.py")),"--execute-model","--model",a.model,"--max-calls",str(a.max_calls),"--max-output-tokens","5000","--max-estimated-usd",str(a.max_estimated_usd),"--budget-state",str(a.budget_state)],env=env,check=True)
if __name__=="__main__":main()
