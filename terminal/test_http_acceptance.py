"""HTTP-level workstation acceptance, entirely synthetic. No provider calls."""
import json, threading, unittest, urllib.request, urllib.error
from http.server import ThreadingHTTPServer
from server import handler
import test_owner_paper as fixtures

class HTTPAcceptance(unittest.TestCase):
    def setUp(self):
        fixture=fixtures.OwnerPaperTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.lab=fixture.lab
        self.proposal=fixture.proposal
        self.server=ThreadingHTTPServer(("127.0.0.1",0),handler(self.lab,"test-agent","test-owner"))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.base="http://127.0.0.1:"+str(self.server.server_port)
    def stop_server(self):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=3)
    def request(self,path,body=None,role="owner",expected=200):
        headers={"Authorization":"Bearer test-"+role,"Content-Type":"application/json"}
        req=urllib.request.Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
        try:
            with urllib.request.urlopen(req,timeout=5) as res:
                self.assertEqual(res.status,expected)
                return json.load(res)
        except urllib.error.HTTPError as res:
            self.assertEqual(res.code,expected)
            return json.load(res)
    def action(self,op,role="owner",expected=200,**kw):
        return self.request("/api/action",dict(op=op,**kw),role,expected)
    def submit(self):
        cut=self.request("/api/readiness",role="agent")["cutoff"]
        self.action("agent_status",role="agent",status="investigating",model="synthetic-test",cutoff=cut,calls_used=0,calls_limit=0)
        self.action("analysis",role="agent",symbol="US:AAPL",cutoff=cut,note="اختبار مصطنع فقط",decision="candidate")
        result=self.request("/api/action",self.proposal(),role="agent")
        self.assertTrue(result["accepted"],result["ptdp"]["errors"])
        self.action("agent_done",role="agent",cutoff=cut)
        return result["ptdp"]["sha256"]
    def test_http_approval_fill_exit(self):
        sha=self.submit()
        self.assertEqual(self.request("/api/proposals")[sha]["status"],"pending")
        self.assertEqual(self.request("/api/portfolio")["positions"],[])
        self.action("owner_decision",role="agent",expected=403,sha256=sha,choice="approve")
        self.action("advance",expected=400)
        self.action("owner_decision",sha256=sha,choice="approve")
        self.action("owner_decision",expected=400,sha256=sha,choice="approve")
        self.assertTrue(self.request("/api/portfolio")["pending"])
        self.action("advance",role="agent",expected=403)
        self.action("auto_advance")
        p=self.request("/api/portfolio")
        self.assertEqual(len(p["positions"]),1)
        self.assertLessEqual(p["planned_risk"],p["starting_capital"]*.01)
        self.assertGreaterEqual(p["cash"],0)
        cut=self.request("/api/readiness")["cutoff"]
        for frame in (5,15,60,1440):
            chart=self.request("/api/chart?symbol=US%3AAAPL&frame="+str(frame),role="agent")
            self.assertTrue(all(bar["end"]<=cut for bar in chart["bars"]))
        self.action("auto_advance",expected=400)
        self.action("analysis",role="agent",symbol="US:AAPL",cutoff=cut,note="اختبار متابعة",decision="wait")
        self.action("agent_done",role="agent",cutoff=cut)
        self.action("auto_advance")
        p=self.request("/api/portfolio")
        self.assertEqual(p["positions"],[])
        self.assertEqual(len(p["closed"]),1)
        self.assertGreater(p["realized"],0)
        self.assertAlmostEqual(p["equity"],p["starting_capital"]+p["realized"],places=8)
        self.assertAlmostEqual(p["cash"],p["equity"],places=8)
        events=self.request("/api/activity")
        self.assertEqual(sum(e["action"]=="paper_fill" for e in events),1)
        self.assertEqual(sum(e["action"]=="paper_exit" for e in events),1)
        self.assertTrue(self.lab.gate.store.verify_chain())
    def test_http_deferral(self):
        sha=self.submit()
        self.action("owner_decision",sha256=sha,choice="wait")
        self.action("auto_advance")
        self.assertEqual(self.request("/api/proposals")[sha]["status"],"deferred")
        self.assertEqual(self.request("/api/portfolio")["positions"],[])
        self.assertFalse(self.request("/api/portfolio")["pending"])
    def test_http_authentication_and_stale_state(self):
        self.request("/api/portfolio",role="wrong",expected=401)
        cut=self.request("/api/readiness")["cutoff"]
        self.action("analysis",role="agent",expected=400,symbol="US:AAPL",cutoff=cut+300000,note="future")
        self.action("auto_advance",expected=400)
        self.action("halt",role="agent",expected=403)
if __name__=="__main__":unittest.main()
