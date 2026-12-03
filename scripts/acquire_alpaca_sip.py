#!/usr/bin/env python3
"""Acquire consolidated (SIP) historical US equities from Alpaca — free for end >= 15 min old.

Verified against docs.alpaca.markets market-data-faq: historical `feed=sip` works without a
subscription when `end` is >=15 minutes old. Fetches daily + weekly + intraday (5m/15m/60m) for a
20-symbol universe over ~12 months, with corporate-action adjustment and pagination.

Usage: source the credentials (ALPACA_API_KEY / ALPACA_SECRET_KEY), then
       python3 scripts/acquire_alpaca_sip.py [--out DIR] [--months 12]
"""
import argparse, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

BASE = 'https://data.alpaca.markets/v2/stocks'
UNIVERSE = ['AAPL', 'MSFT', 'NVDA', 'AMZN', 'META', 'GOOGL', 'TSLA', 'AMD', 'JPM', 'XOM',
            'AVGO', 'COST', 'NFLX', 'ADBE', 'CRM', 'INTC', 'DIS', 'KO', 'PEP', 'WMT', 'JNJ', 'PG']
TIMEFRAMES = {'daily': '1Day', 'weekly': '1Week', '5m': '5Min', '15m': '15Min', '60m': '1Hour'}


def fetch_bars(symbol, timeframe, start, end, key, secret, adjustment='split'):
    """Page through Alpaca historical bars (SIP feed)."""
    out = []
    url = f'{BASE}/{symbol}/bars'
    params = {'feed': 'sip', 'timeframe': timeframe, 'start': start, 'end': end,
              'adjustment': adjustment, 'limit': 10000}
    headers = {'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret}
    while True:
        q = urllib.parse.urlencode(params)
        req = urllib.request.Request(f'{url}?{q}', headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            return out, {'error': e.code, 'detail': e.read().decode()[:200]}
        out.extend(d.get('bars', []))
        token = d.get('next_page_token')
        if not token:
            break
        params['page_token'] = token
        time.sleep(0.2)
    return out, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(Path.home() / 'TradingLab_Data' / 'alpaca_sip'))
    ap.add_argument('--months', type=int, default=12)
    ap.add_argument('--symbols-file', help='JSON list of symbols, or a screen output with "picked"')
    ap.add_argument('--extra', default='', help='comma-separated extra symbols (e.g. SPY)')
    ap.add_argument('--start', help='YYYY-MM-DD; overrides --months'); ap.add_argument('--end', help='ISO time')
    ap.add_argument('--intraday-start', help='YYYY-MM-DD; 5m/15m/60m start (default: --start)')
    ap.add_argument('--timeframes', default=','.join(TIMEFRAMES), help='subset of ' + ','.join(TIMEFRAMES))
    a = ap.parse_args()
    global UNIVERSE
    if a.symbols_file:
        raw = json.load(open(a.symbols_file))
        UNIVERSE = [x['symbol'] if isinstance(x, dict) else x for x in (raw['picked'] if isinstance(raw, dict) else raw)]
    UNIVERSE = UNIVERSE + [x for x in a.extra.split(',') if x]
    key = os.environ.get('ALPACA_API_KEY'); secret = os.environ.get('ALPACA_SECRET_KEY')
    if not (key and secret):
        print(json.dumps({'error': 'ALPACA_API_KEY/ALPACA_SECRET_KEY not set'}))
        return 2
    outdir = Path(a.out); outdir.mkdir(parents=True, exist_ok=True)
    import datetime as dt
    end = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=20)).strftime('%Y-%m-%dT%H:%M:%SZ')
    start = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30 * a.months)).strftime('%Y-%m-%d')
    if a.start:
        start = a.start
    if a.end:
        end = a.end
    report = {'universe': len(UNIVERSE), 'start': start, 'end': end, 'symbols': {}}
    for sym in UNIVERSE:
        entry = {'timeframes': {}}
        for name, tf in TIMEFRAMES.items():
            if name not in a.timeframes.split(','):
                continue
            st = a.intraday_start if (a.intraday_start and name in ('5m', '15m', '60m')) else start
            bars, err = fetch_bars(sym, tf, st, end, key, secret)
            if err:
                entry['timeframes'][name] = {'bars': 0, 'error': err}
                print(f'{sym} {name}: ERROR {err}', flush=True)
                continue
            p = outdir / sym / f'{name}.json'
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({'symbol': sym, 'timeframe': tf, 'feed': 'sip',
                                     'bars': bars}, allow_nan=False))
            entry['timeframes'][name] = {'bars': len(bars)}
            print(f'{sym} {name}: {len(bars)} bars', flush=True)
            time.sleep(0.3)
        report['symbols'][sym] = entry
    (outdir / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
