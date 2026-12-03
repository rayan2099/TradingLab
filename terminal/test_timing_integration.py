"""Integration checks for simultaneous timing alerts (synthetic, zero API)."""
import unittest,json,tempfile,hashlib
from pathlib import Path
from datetime import datetime,timezone
from server import Lab
from opportunity_memory import plan,STEP
class TimingIntegration(unittest.TestCase):
    def test_same_cutoff_backlog_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);start=int(datetime(2026,12,3,14,30,tzinfo=timezone.utc).timestamp()*1000)
            manifest=[]
            for sym in ("AAA","BBB","CCC","DDD","EEE","SPY"):
                rows=[dict(t=start+i*STEP,o=c,h=c+.1,l=c-.1,c=c,v=1000) for i,c in enumerate((10.,11.,12.,13.))]
                path=root/(sym+".json");path.write_text(json.dumps(dict(symbol=sym,source="synthetic test only",sessions=[dict(start=start,end=start+4*STEP)],rows=rows)))
                manifest.append(dict(market="US",symbol=sym,path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            journal=root/"session.jsonl";lab=Lab(manifest,start+STEP,journal,event_mode=True)
            # Seed independent previously observed hypotheses, not synthetic trade reports.
            for sym in ("AAA","BBB","CCC","DDD","EEE"):
                s="US:"+sym;lab.memories[s]=plan(s,dict(cutoff=lab.cutoff,decision="wait",levels=[dict(frame=5,price=10.,bar_end=lab.cutoff,kind="trigger")],timing_steps=[dict(frame=5,op="close_above",price=10.)]))
            lab.action(dict(op="advance"));cut=lab.cutoff
            self.assertEqual(sum(m["timing_completed"] for m in lab.memories.values()),5)
            screen=lab.screening();self.assertEqual(len(screen["required_symbols"]),4)
            first=set(screen["required_symbols"])
            for s in first:
                lab.action(dict(op="analysis",symbol=s,cutoff=cut,note="synthetic review",decision="wait"))
            res=lab.action(dict(op="agent_done",cutoff=cut))
            self.assertFalse(res["finalized"]);self.assertEqual(res["remaining_timing_reviews"],2)
            with self.assertRaises(ValueError):lab.action(dict(op="auto_advance"))
            recovered=Lab(manifest,0,journal,event_mode=True);self.assertEqual(recovered.cutoff,cut)
            second=set(recovered.screening()["required_symbols"])
            self.assertEqual(first&second,{"US:SPY"});self.assertEqual(len(second),3)
            for s in second:recovered.action(dict(op="analysis",symbol=s,cutoff=cut,note="synthetic review",decision="wait"))
            self.assertTrue(recovered.action(dict(op="agent_done",cutoff=cut))["finalized"])
            self.assertTrue(recovered.action(dict(op="auto_advance"))["advanced"])
            self.assertFalse(recovered.portfolio.positions)
            self.assertFalse(any(e["action"]=="timing_window_missed" for e in recovered._journal_entries()))
if __name__=="__main__":unittest.main()
