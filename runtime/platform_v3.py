"""Read-only, explicitly scheduled market-data adapter. No brokerage authority."""
import json, math, hashlib
from pathlib import Path
from agent import Platform, FRAMES
from terminal import STEP
from datetime import datetime, timezone

class ScheduledPlatform(Platform):
    def __init__(self, rows, symbol, sessions, start, source):
        if not isinstance(symbol,str) or not symbol or not isinstance(source,str) or not source: raise ValueError('missing identity')
        # Explicit UTC millisecond session boundaries and week identity, supplied by data owner.
        self.sessions=list(sessions);self.symbol=symbol;self.provider=source
        if not self.sessions:raise ValueError('missing sessions')
        expected=[]; last=0
        for s in self.sessions:
            a,b=s['start'],s['end']
            if type(a)!=int or type(b)!=int or a<last or b<=a or (b-a)%STEP:raise ValueError('invalid session calendar')
            expected.extend(range(a,b,STEP));last=b
        if [b['t'] for b in rows]!=expected:raise ValueError('missing, duplicate or unordered bars')
        for b in rows:
            if any(type(b[k]) not in (int,float) or not math.isfinite(b[k]) for k in 'ohlcv') or not 0<b['l']<=min(b['o'],b['c'])<=max(b['o'],b['c'])<=b['h'] or b['v']<0:raise ValueError('invalid OHLCV')
        payload=json.dumps({'symbol':symbol,'source':source,'sessions':self.sessions,'rows':rows},sort_keys=True,separators=(',',':'),allow_nan=False).encode()
        super().__init__(list(rows),hashlib.sha256(payload).hexdigest(),start)
        self.history_sha=None
    def source(self,f):return self.provider+':single_base_feed; completeness limited to declared sessions'
    def read_frame(self,f):
        if f not in FRAMES:raise ValueError('invalid timeframe')
        # Weekly closure cannot be inferred from an incomplete calendar.
        if f==10080:return []
        out=[]; idx=0
        for s in self.sessions:
            a,b=s['start'],s['end']; width=f*60000 if f!=1440 else b-a
            for t in range(a,b,width):
                end=min(t+width,b);n=(end-t)//STEP;chunk=self._rows[idx:idx+n];idx+=n
                if idx>self.cut:return out
                out.append(dict(t=t,end=end,o=chunk[0]['o'],h=max(x['h'] for x in chunk),l=min(x['l'] for x in chunk),c=chunk[-1]['c'],v=sum(x['v'] for x in chunk),short_session_bar=end-t<width))
        return out
    def bars(self):return self.read_frame(self.frame)
    def state(self):return dict(super().state(),symbol=self.symbol,source=self.source(self.frame))
    @classmethod
    def from_file(cls,path,start):
        d=json.loads(Path(path).read_text());return cls(d['rows'],d['symbol'],d['sessions'],start,d['source'])
