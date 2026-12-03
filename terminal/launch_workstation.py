"""Launch a private local paper workstation; model execution is explicitly opt-in."""
import argparse, os, json, subprocess, sys, time, urllib.request, webbrowser, secrets, socket
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--manifest",type=Path,default=Path.home()/"TradingLab_Data/terminal/manifest.json")
    p.add_argument("--cutoff",type=int,default=1796135400000)
    p.add_argument("--execute-model",action="store_true")
    p.add_argument("--max-calls",type=int,default=3)
    p.add_argument("--model",default="gpt-6.2-astra")
    p.add_argument("--max-estimated-usd",type=float)
    p.add_argument("--no-browser",action="store_true")
    p.add_argument("--port",type=int,default=8777)
    p.add_argument("--event-mode",action="store_true",help="experimental shortlist-based replay; not validated methodology")
    p.add_argument("--journal",type=Path,help="resume an existing workstation journal and checkpoint")
    a=p.parse_args()
    if not 1024<=a.port<=65535:p.error("port must be 1024–65535")
    base_url="http://127.0.0.1:"+str(a.port)
    if not a.manifest.is_file():p.error("manifest missing")
    if not 1<=a.max_calls<=20:p.error("max calls must be 1–20")
    if a.execute_model and not os.environ.get("OPENAI_API_KEY"):p.error("export OPENAI_API_KEY before launching")
    if a.execute_model and (a.max_estimated_usd is None or a.max_estimated_usd<=0):p.error("--max-estimated-usd is required for paid model execution")
    with socket.socket() as probe:
        try:probe.bind(("127.0.0.1",a.port))
        except OSError:p.error(f"port {a.port} unavailable; use --port for a separate session or stop the existing TradingLab server. A new session resets the paper portfolio.")
    base=Path.home()/"TradingLab_Data/terminal"
    base.mkdir(parents=True,exist_ok=True)
    journal=a.journal.expanduser().resolve() if a.journal else base/("workstation_"+time.strftime("%Y%m%d_%H%M%S")+"_"+secrets.token_hex(4)+".jsonl")
    if a.journal and not journal.is_file():p.error("--journal must name an existing journal to resume")
    journal.parent.mkdir(parents=True,exist_ok=True)
    token=secrets.token_urlsafe(32)
    env=dict(os.environ,TRADINGLAB_TERMINAL_TOKEN=token)
    server_env={k:v for k,v in env.items() if k in ("PATH","HOME","LANG","LC_ALL","TRADINGLAB_TERMINAL_TOKEN","TMPDIR")}
    server=subprocess.Popen([sys.executable,str(ROOT/"terminal/server.py"),"--manifest",str(a.manifest.resolve()),"--cutoff",str(a.cutoff),"--journal",str(journal),"--port",str(a.port)]+(["--event-mode"] if a.event_mode else []),env=server_env,cwd=ROOT)
    agent=None
    try:
        ready=False
        for _ in range(100):
            if server.poll() is not None:raise SystemExit("server failed; check manifest or occupied port")
            try:
                req=urllib.request.Request(base_url+"/api/readiness",headers={"Authorization":"Bearer "+token})
                with urllib.request.urlopen(req,timeout=1) as resp:
                    data=json.load(resp)
                if data["cutoff"]==a.cutoff and data["live_execution"] is False:ready=True;break
            except (OSError,ValueError):pass
            time.sleep(.1)
        if not ready:raise SystemExit("server readiness timeout")
        print("PAPER ONLY | mode:", "experimental event screening" if a.event_mode else "full scan", "| journal:",journal,flush=True)
        if not a.no_browser:webbrowser.open(base_url+"/workstation")
        if a.execute_model:
            agent_env=dict(server_env,OPENAI_API_KEY=os.environ["OPENAI_API_KEY"])
            agent=subprocess.Popen([sys.executable,str(ROOT/"terminal/openai_pilot.py"),"--execute-model","--model",a.model,"--max-calls",str(a.max_calls),"--max-output-tokens","5000","--port",str(a.port),"--max-estimated-usd",str(a.max_estimated_usd),"--budget-state",str(journal.with_suffix('.budget.json'))],env=agent_env,cwd=ROOT)
        else:print("No paid model calls. Agent disabled; manual observation only.",flush=True)
        while server.poll() is None:
            if agent is not None and agent.poll() is not None:
                print("Agent stopped. Workstation remains available for inspection.",flush=True);agent=None
            time.sleep(.5)
    except KeyboardInterrupt:pass
    finally:
        for child in (agent,server):
            if child is not None and child.poll() is None:
                child.terminate()
                try:child.wait(timeout=5)
                except subprocess.TimeoutExpired:child.kill();child.wait()
if __name__=="__main__":main()
