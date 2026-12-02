"""Reproduce the one-session provider-data adaptive engineering examination."""
import argparse,json,hashlib
from pathlib import Path
from terminal import stamp,STEP
from adaptive import history,ContextPlatform,Adaptive
from agent import digest

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    base=Path(__file__).resolve().parent/'exam_data'
    ip=base/'AAPL_5m_single_session.json'
    raw=ip.read_bytes();doc=json.loads(raw);rows=doc['results']
    expected=list(range(stamp('2026-11-23',9,30),stamp('2026-11-23',16,0),STEP))
    if doc['symbol']!='US:AAPL' or [b['t'] for b in rows]!=expected or len(rows)!=doc['results_count']:raise ValueError('sample validation failed')
    if any(not 0<b['l']<=min(b['o'],b['c'])<=max(b['o'],b['c'])<=b['h'] or b['v']<0 for b in rows):raise ValueError('invalid OHLCV')
    hist,hsha=history(base/'AAPL_daily.json')
    p=ContextPlatform(rows,hashlib.sha256(raw).hexdigest(),28,hist,hsha)
    a=Adaptive(p,args.out,(),50)
    while not a.done:
        for frame in (10080,1440,60,15,5):
            assert all(b['end']<=p.cutoff for b in p.read_frame(frame))
        a.step()
    events=[json.loads(line) for line in (args.out/'events.jsonl').read_text().splitlines()]
    prev=None
    for i,e in enumerate(events,1):
        h=e.pop('sha256')
        assert e['seq']==i and e['prev_sha256']==prev and digest(e)==h
        prev=h
    report=json.loads((args.out/'report.json').read_text())
    assert report['event_chain_head']==prev and report['replay_advances']==50
    assert report['approved_for_trading'] is False and report['methodology_credit']==0
    report['integrity_check']='passed'
    report['dataset_scope']='TickerLayer provider-reported AAPL 2026-11-23 regular session, 78 bars; first 28 warmup; daily history 2026-10-05 through 2026-11-20. Transcribed from connector output; not original provider export.'
    report['execution_mode']='deterministic adaptive policy, not cloud model or external browser'
    (args.out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k not in ('hypotheses','decisions','events')},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
