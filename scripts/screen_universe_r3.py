#!/usr/bin/env python3
"""Round 3 universe: US speculative stocks, chosen ONLY from information dated before 2026-07-01.

Rule (frozen in docs/practice/ROUND3_PROTOCOL.md before this ran):
  candidates  active, tradable US equities on NYSE / NASDAQ / AMEX / ARCA / BATS, alphabetic symbols,
              names without fund/ETF/trust/warrant/unit/right/preferred/note words, not one of the 22
              round 1-2 stocks. (Today's asset list: names delisted since July are missing, a disclosed
              survivorship bias.)
  window      daily SIP bars 2026-04-01 .. 2026-06-30
  filters     >= 55 daily bars; median close >= $5; median daily dollar volume (close x volume) >= $20M
  score       median absolute close-to-close daily change ("speculative": moves where 1 %/15m and
              3 %/day keep the teacher's meaning)
  pick        the top 150 by score
Prints counts only. Writes the symbol list and metrics to --out (private, never committed).

Usage: set -a; source ~/.tradinglab_secrets.env; set +a; python3 scripts/screen_universe_r3.py --out FILE
"""
import argparse, json, os, re, statistics, time, urllib.parse, urllib.request

ASSETS = 'https://paper-api.alpaca.markets/v2/assets'
BARS = 'https://data.alpaca.markets/v2/stocks/bars'
EXCH = {'NYSE', 'NASDAQ', 'AMEX', 'ARCA', 'BATS'}
BAD = re.compile(r'\b(ETF|ETN|FUND|TRUST|WARRANT|WARRANTS|UNIT|UNITS|RIGHT|RIGHTS|PREFERRED|PFD|NOTES?|DEPOSITARY SHARES? REPRESENTING|PROSHARES|ISHARES|DIREXION|LEVERAGED|INVERSE|2X|3X)\b', re.I)
OLD22 = {'AAPL', 'MSFT', 'NVDA', 'AMZN', 'META', 'GOOGL', 'TSLA', 'AMD', 'JPM', 'XOM', 'AVGO', 'COST', 'NFLX',
         'ADBE', 'CRM', 'INTC', 'DIS', 'KO', 'PEP', 'WMT', 'JNJ', 'PG'}
START, END = '2026-04-01', '2026-06-30T23:59:59Z'
N_PICK, MIN_BARS, MIN_PX, MIN_DV = 150, 55, 5.0, 20e6


def get(url, params, hdr):
    for attempt in range(5):
        try:
            req = urllib.request.Request(url + '?' + urllib.parse.urlencode(params), headers=hdr)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(5 * (attempt + 1)); continue
            raise
    raise RuntimeError('rate limited')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', required=True); a = ap.parse_args()
    hdr = {'APCA-API-KEY-ID': os.environ['ALPACA_API_KEY'], 'APCA-API-SECRET-KEY': os.environ['ALPACA_SECRET_KEY']}
    assets = get(ASSETS, {'status': 'active', 'asset_class': 'us_equity'}, hdr)
    cands = sorted(x['symbol'] for x in assets
                   if x.get('tradable') and x.get('exchange') in EXCH and x['symbol'].isalpha()
                   and not BAD.search(x.get('name') or '') and x['symbol'] not in OLD22)
    print('assets', len(assets), 'candidates', len(cands))
    bars = {}
    for i in range(0, len(cands), 100):
        chunk = cands[i:i + 100]
        params = {'symbols': ','.join(chunk), 'timeframe': '1Day', 'start': START, 'end': END, 'feed': 'sip',
                  'adjustment': 'split', 'limit': 10000}
        while True:
            d = get(BARS, params, hdr)
            for s, bs in (d.get('bars') or {}).items():
                bars.setdefault(s, []).extend(bs)
            if not d.get('next_page_token'):
                break
            params['page_token'] = d['next_page_token']
        params.pop('page_token', None)
        time.sleep(0.35)
    rows = []
    for s, bs in bars.items():
        bs = sorted(bs, key=lambda b: b['t'])
        if len(bs) < MIN_BARS:
            continue
        px = statistics.median(b['c'] for b in bs)
        dv = statistics.median(b['c'] * b['v'] for b in bs)
        if px < MIN_PX or dv < MIN_DV:
            continue
        ch = [abs(b['c'] / a['c'] - 1) for a, b in zip(bs, bs[1:])]
        rows.append({'symbol': s, 'median_abs_change': round(statistics.median(ch), 5), 'median_close': round(px, 2),
                     'median_dollar_volume': round(dv)})
    rows.sort(key=lambda r: -r['median_abs_change'])
    pick = rows[:N_PICK]
    out = {'rule': __doc__, 'window': [START, END], 'n_assets': len(assets), 'n_candidates': len(cands),
           'n_with_bars': len(bars), 'n_passing_filters': len(rows), 'picked': pick}
    json.dump(out, open(a.out, 'w'), indent=1)
    print('with bars', len(bars), 'passing filters', len(rows), 'picked', len(pick),
          'score range', pick[-1]['median_abs_change'] if pick else None, '..', pick[0]['median_abs_change'] if pick else None)


if __name__ == '__main__':
    main()
