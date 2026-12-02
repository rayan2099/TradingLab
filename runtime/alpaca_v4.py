"""Read-only Alpaca historical research transport. Never submits orders."""
import os,json,re,math
from datetime import datetime,date,timedelta,timezone
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.parse import urlencode
from urllib.error import HTTPError
from terminal import STEP,ET
from platform_v3 import ScheduledPlatform

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def millis(t):
    d=datetime.fromisoformat(t.replace('Z','+00:00'))
    if d.tzinfo is None:raise ValueError('timestamp lacks timezone')
    return int(d.timestamp()*1000)

def iso(t):return datetime.fromtimestamp(t/1000,timezone.utc).isoformat()

class Alpaca:
    def __init__(self):
        self.headers={'APCA-API-KEY-ID':os.environ.get('ALPACA_API_KEY',''),'APCA-API-SECRET-KEY':os.environ.get('ALPACA_SECRET_KEY','')}
        if not all(self.headers.values()):raise ValueError('Alpaca credentials not configured')
    def get(self,path,params):
        hosts={'calendar':'https://paper-api.alpaca.markets/v2/calendar','bars':'https://data.alpaca.markets/v2/stocks/bars'}
        req=Request(hosts[path]+'?'+urlencode(params),headers=self.headers,method='GET')
        try:
            with build_opener(NoRedirect()).open(req,timeout=30) as r:return json.load(r)
        except HTTPError as e:raise RuntimeError(f'Alpaca {path}: HTTP {e.code}') from None
    def calendar(self,start,end):
        raw=self.get('calendar',{'start':str(start),'end':str(end)})
        out=[]
        for s in raw:
            d=date.fromisoformat(s['date'])
            if not start<=d<=end:raise ValueError('calendar date outside request')
            a,b=[int(datetime.fromisoformat(s['date']+'T'+s[k]).replace(tzinfo=ET).timestamp()*1000) for k in ('open','close')]
            out.append({'start':a,'end':b,'date':str(d)})
        if not out or any(s['end']<=s['start'] or (s['end']-s['start'])%STEP for s in out) or any(a['end']>b['start'] for a,b in zip(out,out[1:])):raise ValueError('invalid calendar')
        return out
    def bars(self,symbol,sessions):
        if not re.fullmatch(r'[A-Z][A-Z0-9.\-]{0,9}',symbol):raise ValueError('invalid symbol')
        p={'symbols':symbol,'start':iso(sessions[0]['start']),'end':iso(sessions[-1]['end']),'timeframe':'5Min','feed':'iex','adjustment':'raw','limit':10000,'sort':'asc'}
        rows=[];seen=set()
        for _ in range(100):
            r=self.get('bars',p)
            if set(r['bars'])-{symbol}:raise ValueError('unexpected symbol')
            for b in r['bars'].get(symbol,[]):
                t=millis(b['t'])
                if any(s['start']<=t and t+STEP<=s['end'] for s in sessions):rows.append(dict(t=t,**{k:b[k] for k in 'ohlcv'}))
            token=r.get('next_page_token')
            if not token:return rows
            if token in seen:raise ValueError('repeated page token')
            seen.add(token);p['page_token']=token
        raise ValueError('pagination limit exceeded')

def dataset(client,symbol,start,end):
    # Require whole, completed exchange weeks for weekly aggregation.
    if start.weekday()!=0 or end.weekday()!=6 or end>=datetime.now(ET).date():raise ValueError('choose completed Monday–Sunday range')
    sessions=client.calendar(start,end);rows=client.bars(symbol,sessions)
    d={'symbol':symbol,'source':'Alpaca IEX raw 5Min','sessions':sessions,'rows':rows,'calendar_start':str(start),'calendar_end':str(end)}
    WeeklyPlatform(d,1) # reject gaps, duplicate bars and invalid OHLCV; never fabricate
    return d

class WeeklyPlatform(ScheduledPlatform):
    def __init__(self,d,start):
        self.calendar_start=date.fromisoformat(d['calendar_start']);self.calendar_end=date.fromisoformat(d['calendar_end'])
        if self.calendar_start.weekday()!=0 or self.calendar_end.weekday()!=6:raise ValueError('incomplete calendar range')
        super().__init__(d['rows'],d['symbol'],d['sessions'],start,d['source'])
    def read_frame(self,f):
        if f!=10080:return super().read_frame(f)
        daily=super().read_frame(1440);byweek={}
        for s in self.sessions:
            d=datetime.fromtimestamp(s['start']/1000,ET).date();w=d-timedelta(days=d.weekday());byweek.setdefault(w,[]).append(s)
        lookup={b['t']:b for b in daily};out=[]
        for w,sessions in sorted(byweek.items()):
            if w<self.calendar_start or w+timedelta(days=6)>self.calendar_end or any(s['start'] not in lookup for s in sessions):continue
            b=[lookup[s['start']] for s in sessions];out.append(dict(t=b[0]['t'],end=b[-1]['end'],o=b[0]['o'],h=max(x['h'] for x in b),l=min(x['l'] for x in b),c=b[-1]['c'],v=sum(x['v'] for x in b),short_session_bar=False))
        return out
