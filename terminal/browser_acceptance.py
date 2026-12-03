"""Dependency-free headless Chrome acceptance using synthetic bars only."""
import base64,hashlib,json,os,socket,struct,subprocess,tempfile,threading,time,urllib.request
from datetime import datetime,timezone
from pathlib import Path
from http.server import ThreadingHTTPServer
from server import Lab,WEIGHTS,handler
from portfolio import COSTS,iso
ROOT=Path(__file__).resolve().parents[1];CHROME=Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
class CDP:
    def __init__(self,url):
        from urllib.parse import urlsplit
        u=urlsplit(url);self.s=socket.create_connection((u.hostname,u.port));self.i=0;k=base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f'GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {k}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode());r=b''
        while b'\r\n\r\n' not in r:r+=self.s.recv(4096)
        if b' 101 ' not in r.split(b'\r\n',1)[0]:raise RuntimeError('websocket failed')
    def exact(self,n):
        b=b''
        while len(b)<n:b+=self.s.recv(n-len(b))
        return b
    def send(self,o):
        d=json.dumps(o).encode();m=os.urandom(4);n=len(d);h=bytes([129,128|n]) if n<126 else bytes([129,254])+struct.pack('!H',n)
        self.s.sendall(h+m+bytes(x^m[j%4] for j,x in enumerate(d)))
    def recv(self):
        a,b=self.exact(2);n=b&127
        if n==126:n=struct.unpack('!H',self.exact(2))[0]
        elif n==127:n=struct.unpack('!Q',self.exact(8))[0]
        return json.loads(self.exact(n))
    def call(self,method,params=None):
        self.i+=1;ident=self.i;self.send({'id':ident,'method':method,'params':params or {}})
        while True:
            m=self.recv()
            if m.get('id')==ident:
                if 'error' in m:raise RuntimeError(m['error'])
                return m.get('result',{})
    def js(self,x):return self.call('Runtime.evaluate',{'expression':x,'returnByValue':True,'awaitPromise':True})['result'].get('value')
    def wait(self,x):
        for _ in range(100):
            if self.js(x):return
            time.sleep(.1)
        raise AssertionError('timeout: '+x)
def proposal(lab,ident):
    r=json.loads((ROOT/'runtime/fixtures/ptdp_synthetic_long.json').read_text());r['report_id']=ident
    r['header'].update(symbol='AAPL',asset_name='SYNTHETIC TEST OPPORTUNITY',currency='USD',market='US',data_source='synthetic browser fixture',analysis_time=iso(lab.cutoff),data_cutoff=iso(lab.cutoff))
    r['execution_plan'].update(capital=1000/3.75,orders=[dict(price=88.85,qty=2,type='next_open',validity_ar='الافتتاح التالي')]);r['risk']['costs']=COSTS.copy();r['risk']['claimed']={};r['risk']['stop']['confirm_timeframe']='5m';r['decision']['valid_until']=iso(lab.cutoff+300000)
    score=dict(version='toa-v1',components={k:dict(score=70,reason_ar='اختبار مصطنع',evidence_ref='fixture',methodology_ref='fixture') for k in WEIGHTS})
    return dict(op='paper_intent',symbol='US:AAPL',ptdp_report=r,opportunity_assessment=score)
def port():
    s=socket.socket();s.bind(('127.0.0.1',0));p=s.getsockname()[1];s.close();return p
def main():
    if not CHROME.exists():raise SystemExit('Google Chrome required')
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);start=int(datetime(2026,12,3,8,10,tzinfo=timezone.utc).timestamp()*1000);rows=[dict(t=start+i*300000,o=88.85,h=89,l=88.5,c=88.85,v=10000) for i in range(9)];rows[2]['h']=90
        data=root/'data.json';data.write_text(json.dumps(dict(symbol='AAPL',source='SYNTHETIC TEST DATA',sessions=[dict(start=start,end=start+2700000)],rows=rows)));manifest=[dict(market='US',symbol='AAPL',path=str(data),sha256=hashlib.sha256(data.read_bytes()).hexdigest())]
        lab=Lab(manifest,start+300000,root/'journal.jsonl');token='synthetic-owner';web,debug=port(),port();server=ThreadingHTTPServer(('127.0.0.1',web),handler(lab,token,token));threading.Thread(target=server.serve_forever,daemon=True).start()
        chrome=subprocess.Popen([str(CHROME),'--headless=new','--disable-gpu','--remote-debugging-port='+str(debug),'--user-data-dir='+str(root/'chrome'),f'http://127.0.0.1:{web}/workstation'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            c=None
            for _ in range(80):
                try:c=CDP(json.load(urllib.request.urlopen(f'http://127.0.0.1:{debug}/json/list'))[0]['webSocketDebuggerUrl']);break
                except OSError:time.sleep(.1)
            c.wait("document.readyState==='complete'");c.js("token.value='synthetic-owner';connect.click()");c.wait("document.querySelectorAll('#watch button').length===1")
            lab.action(proposal(lab,'browser-approve'));c.js("refresh.click()");c.wait("!review.hidden");assert 'SYNTHETIC TEST OPPORTUNITY' in c.js("reportbody.innerText")
            c.js("approve.click()");c.wait("reviewstatus.innerText.includes('approved_pending_fill')");c.js("next.click()");c.wait("reviewstatus.innerText==='filled'");assert lab.portfolio.positions
            c.js("next.click()");c.wait("reviewstatus.innerText==='filled' && !portfolio.innerText.includes(' → ')");assert lab.portfolio.closed
            for action,status in [('reject','rejected'),('wait','deferred')]:
                assert lab.action(proposal(lab,'browser-'+action))['accepted'];c.js("refresh.click()");c.wait("reviewstatus.innerText==='pending'");c.js(action+".click()");c.wait(f"reviewstatus.innerText==='{status}'")
            c.js("language.value='ar';language.dispatchEvent(new Event('change'))");c.wait("document.documentElement.dir==='rtl'")
            out=ROOT/'docs/screenshots';out.mkdir(parents=True,exist_ok=True);png=c.call('Page.captureScreenshot',{'format':'png'})['data'];(out/'workstation-synthetic-acceptance-ar.png').write_bytes(base64.b64decode(png))
            print('BROWSER ACCEPTANCE PASSED: inspect approve fill exit reject defer RTL')
        finally:server.shutdown();chrome.terminate();chrome.wait()
if __name__=='__main__':main()
