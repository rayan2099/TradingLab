#!/usr/bin/env python3
"""End-to-end reconstruction fixture: render -> OCR header -> align (date+OHLC) -> deterministic
facts -> deepseek-v4-pro interpretation. Proves the whole perception/reconstruction loop on
self-controlled Alpaca data (no paid subscription). Run with the bundled Python (has Pillow).

The render header carries what a real chart header carries: symbol, timeframe, last OHLC, and the
last-bar timestamp — so the OCR + alignment + interpretation stages are exercised against ground truth.
"""
import base64, json, os, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
import align, zones  # noqa: E402

TESS = '/opt/homebrew/bin/tesseract'
ENDPOINT = 'https://api.deepseek.com/chat/completions'
DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756' / 'AAPL' / 'dataset.json'
RULE_LIST = ['zone.uptrend','zone.downtrend','zone.prior_low','zone.prior_high','zone.broken_high',
             'zone.broken_low','zone.buyer','zone.seller','volume.above','volume.below',
             'candle.gap_up_sell','candle.gap_down_buy','candle.prominent_buy','candle.sell',
             'pattern.engulf_bull','pattern.engulf_bear','method.entry']


def render(rows, path):
    from PIL import Image, ImageDraw
    W, H, VH, pad = 900, 440, 110, 40
    hi = max(b['h'] for b in rows); lo = min(b['l'] for b in rows)
    vmax = max(b['v'] for b in rows) or 1
    img = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(img)
    last = rows[-1]
    d.text((pad, 8), f'AAPL  5m  O{last["o"]:.2f} H{last["h"]:.2f} L{last["l"]:.2f} C{last["c"]:.2f}  t{last["t"]}', fill='black')
    n = len(rows); step = (W - 2 * pad) / n; bw = max(1.0, step * 0.6)
    def y(p):
        return pad + (hi - p) / ((hi - lo) or 1) * (H - VH - 2 * pad)
    for k, b in enumerate(rows):
        cx = pad + step * k + step / 2
        col = (26, 127, 55) if b['c'] >= b['o'] else (207, 34, 46)
        d.line([cx, y(b['h']), cx, y(b['l'])], fill=col, width=1)
        top, bot = y(max(b['o'], b['c'])), y(min(b['o'], b['c']))
        d.rectangle([cx - bw / 2, top, cx + bw / 2, max(top + 1, bot)], fill=col)
    img.save(path)


def ocr_header(path):
    from PIL import Image, ImageOps
    img = Image.open(path).convert('L')
    w, h = img.size
    top = img.crop((0, 0, w, 60))
    top = top.resize((w * 3, 180), Image.LANCZOS)
    top = ImageOps.autocontrast(top)
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
        top.save(f.name); p = f.name
    out = subprocess.run([TESS, p, '-', '--psm', '7'], capture_output=True, text=True).stdout
    os.unlink(p)
    return out


def parse_header(text):
    import re
    m = re.search(r'([0-9]+\.[0-9]+)\s*H\s*([0-9.]+)\s*L\s*([0-9.]+)\s*C\s*([0-9.]+)\s*t\s*([0-9]+)', text)
    if not m:
        return None
    return {'o': float(m.group(1)), 'h': float(m.group(2)), 'l': float(m.group(3)),
            'c': float(m.group(4)), 't': int(m.group(5))}


def interpret(facts, ohlc):
    prompt = (f'Deterministic chart facts for AAPL (reconstructed window): '
              f'trend={facts["trend"]}, swing_highs={facts["swing_highs"]}, swing_lows={facts["swing_lows"]}, '
              f'broken_highs={len(facts["breaks"]["broken_highs"])}, broken_lows={len(facts["breaks"]["broken_lows"])}, '
              f'last OHLC={ohlc}. Apply Abu Abdullah\'s methodology: structure, any zone, decision '
              f'(observation|no_entry|exit|abstain), rule ids from {json.dumps(RULE_LIST)}. '
              f'Return JSON {{"structure":"...","zone":"...","decision":"...","rules":[...]}}.')
    body = json.dumps({'model': 'deepseek-v4-pro', 'thinking': {'type': 'disabled'}, 'max_tokens': 400,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = subprocess.Popen  # placeholder
    import urllib.request
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def main():
    rows = json.load(open(DATA))['rows']
    window = rows[-60:]
    png = Path('/tmp/reconstruct_fixture.png')
    render(window, png)
    text = ocr_header(png)
    header = parse_header(text)
    print('OCR header text:', text.strip())
    if not header:
        print('PARSE FAILED'); return
    print('parsed header:', header)
    r = align.align_by_date(rows, header['t'], header['o'], header['h'], header['l'], header['c'])
    print('alignment:', r['status'], 'bar_index', r.get('bar_index'), 'matched_by', r.get('matched_by'))
    if r['status'] != 'ALIGNED':
        print('ALIGN FAILED'); return
    f = r['facts']
    interp = interpret(f, header)
    print('interpretation:', interp)
    json.dump({'header': header, 'alignment': {k: v for k, v in r.items() if k != 'window'},
               'interpretation': json.loads(interp)}, open('/tmp/reconstruct_fixture_result.json', 'w'), indent=2)


if __name__ == '__main__':
    main()
