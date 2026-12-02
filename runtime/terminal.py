"""Local, read-only market replay. Only closed bars are sent to the client."""
import argparse, json, hashlib, math, threading
from pathlib import Path
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
ET=ZoneInfo('America/New_York')
# Explicit pilot calendar only. Do not extrapolate to holidays or other markets.
DAYS=('2026-11-23','2026-11-24','2026-11-25')
STEP=300000

def stamp(d,h,m):
    return int(datetime.fromisoformat(f'{d}T{h:02}:{m:02}').replace(tzinfo=ET).timestamp()*1000)

def load(path):
    raw=Path(path).read_bytes(); doc=json.loads(raw); rows=doc['results']
    if doc.get('symbol')!='US:AAPL' or doc.get('next_offset') is not None: raise ValueError('Unexpected symbol or incomplete page')
    if not isinstance(rows,list) or not rows: raise ValueError('No bars')
    expected=[t for d in DAYS for t in range(stamp(d,9,30),stamp(d,16,0),STEP)]
    if [b['t'] for b in rows]!=expected: raise ValueError('Missing, duplicate, unordered, or out-of-session candles')
    if doc.get('results_count',len(rows))!=len(rows) or doc.get('total_count',len(rows))!=len(rows): raise ValueError('Count mismatch')
    for b in rows:
        if any(type(b[k]) not in (int,float) or not math.isfinite(b[k]) for k in 'ohlcv'): raise ValueError('Invalid numeric field')
        if not 0<b['l']<=min(b['o'],b['c'])<=max(b['o'],b['c'])<=b['h'] or b['v']<0: raise ValueError('Invalid OHLCV')
    return rows,hashlib.sha256(raw).hexdigest()

def group(rows,cut,frame):
    if frame not in (5,15,60,1440,10080): raise ValueError('Unsupported frame')
    if not 0<=cut<=len(rows): raise ValueError('Invalid cutoff')
    if frame==10080: return [] # pilot does not cover a complete week
    out=[]
    for d in DAYS:
        start,end=stamp(d,9,30),stamp(d,16,0)
        width=frame*60000
        for t in range(start,end,width):
            stop=min(t+width,end); n=(stop-t)//STEP
            s=[b for b in rows[:cut] if t<=b['t']<stop]
            if len(s)!=n: continue
            out.append(dict(t=t,end=stop,o=s[0]['o'],h=max(b['h'] for b in s),l=min(b['l'] for b in s),c=s[-1]['c'],v=sum(b['v'] for b in s),short_session_bar=stop-t<width))
    return out

class Replay:
    def __init__(self,rows,digest): self.rows=rows; self.digest=digest; self.cut= min(78,len(rows)); self.lock=threading.Lock()
    def state(self,frame):
        with self.lock:
            return {'symbol':'US:AAPL','source':'TickerLayer local export','sha256':self.digest,'cut':self.cut,'total':len(self.rows),'cutoff':self.rows[self.cut-1]['t']+STEP if self.cut else None,'frame':frame,'bars':group(self.rows,self.cut,frame),'approved_for_trading':False,'quality':'provider_reported_not_exchange_verified','warning':'Daily candles are derived from 5m data; provider daily closes previously disagreed. Weekly unavailable: incomplete week.'}
    def advance(self,n):
        if type(n)!=int or n not in (-1,1): raise ValueError('Only one base candle per step')
        with self.lock: self.cut=max(0,min(len(self.rows),self.cut+n))
    def reset(self):
        with self.lock: self.cut=0

def handler(replay):
    class H(BaseHTTPRequestHandler):
        def send(self,body,mime,status=200):
            self.send_response(status); self.send_header('Content-Type',mime); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            p=urlparse(self.path)
            try:
                if p.path=='/': return self.send(Path(__file__).with_name('index.html').read_bytes(),'text/html; charset=utf-8')
                if p.path=='/state': return self.send(json.dumps(replay.state(int(parse_qs(p.query).get('frame',['5'])[0]))).encode(),'application/json')
                self.send(b'Not found','text/plain',404)
            except ValueError: self.send(b'Invalid request','text/plain',400)
        def do_POST(self):
            # Local-only UI; reject cross-origin browser requests.
            if self.headers.get('Origin') not in (None, 'http://'+self.headers.get('Host','')): return self.send(b'Forbidden','text/plain',403)
            try:
                if self.path=='/reset': replay.reset()
                elif self.path in ('/step/1','/step/-1'): replay.advance(int(self.path.split('/')[-1]))
                else: return self.send(b'Not found','text/plain',404)
                self.send(b'{}','application/json')
            except ValueError: self.send(b'Invalid request','text/plain',400)
    return H

def main():
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=Path.home()/'TradingLab_Data/market_data/AAPL_5m_20261123_20261125.json');p.add_argument('--port',type=int,default=8767);p.add_argument('--validate-only',action='store_true');a=p.parse_args()
    rows,digest=load(a.data); print(json.dumps({'status':'structural_validation_passed','count':len(rows),'sha256':digest,'sessions':len(DAYS),'approved_for_trading':False}),flush=True)
    if not a.validate_only:
        print(f'Open http://127.0.0.1:{a.port} (Ctrl+C to stop)',flush=True); ThreadingHTTPServer(('127.0.0.1',a.port),handler(Replay(rows,digest))).serve_forever()
if __name__=='__main__': main()
