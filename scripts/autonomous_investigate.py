#!/usr/bin/env python3
"""Autonomous market investigation demo (historical replay).

TradingLab controls the whole loop WITHOUT manually-prepared chart images:
  select instrument -> open chart (rendered from Alpaca OHLCV) -> select timeframe ->
  observe structure -> identify a feature -> retrieve teacher knowledge -> cross-timeframe ->
  deterministic verification -> methodological significance -> evidence-based conclusion.

The chart is rendered by TradingLab itself (Lightweight-Charts-style candlesticks via Pillow),
then read by deepseek-flash native vision, cross-checked deterministically, and reasoned over
with the retrieval + investigation engines. Real-money stays disabled.

Run with the bundled Python (has Pillow):  python3 scripts/autonomous_investigate.py
"""
import base64, json, os, sys, urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'runtime'))
import learning, retrieval, investigation  # noqa: E402

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'


# ---- 1. render a candlestick + volume chart from OHLCV (deterministic) ----
def render_png(bars, path, title):
    from PIL import Image, ImageDraw
    W, H, VH, pad = 900, 440, 110, 40
    hi = max(b['h'] for b in bars); lo = min(b['l'] for b in bars)
    vmax = max(b['v'] for b in bars) or 1
    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)
    n = len(bars); step = (W - 2 * pad) / n; bw = max(1.0, step * 0.6)
    def y(p):
        return pad + (hi - p) / ((hi - lo) or 1) * (H - VH - 2 * pad)
    d.text((pad, 12), title, fill='black')
    for k, b in enumerate(bars):
        cx = pad + step * k + step / 2
        col = (26, 127, 55) if b['c'] >= b['o'] else (207, 34, 46)
        d.line([cx, y(b['h']), cx, y(b['l'])], fill=col, width=1)
        top, bot = y(max(b['o'], b['c'])), y(min(b['o'], b['c']))
        d.rectangle([cx - bw / 2, top, cx + bw / 2, max(top + 1, bot)], fill=col)
        vh = b['v'] / vmax * (VH - 10)
        d.rectangle([cx - bw / 2, H - pad / 2 - vh, cx + bw / 2, H - pad / 2], fill=col)
    img.save(path)


# ---- deterministic verification on the same bars ----
def deterministic_facts(bars):
    prev = None
    facts = {'gaps': [], 'engulfing': [], 'volume_rank': None, 'trend': None}
    hi = max(b['h'] for b in bars); lo = min(b['l'] for b in bars)
    facts['trend'] = 'up' if bars[-1]['c'] > bars[0]['o'] else 'down'
    for i, b in enumerate(bars):
        if i == 0:
            prev = b; continue
        if b['o'] > prev['h']:
            facts['gaps'].append({'i': i, 'kind': 'gap_up', 'open_to_close_pct': round((b['c'] - b['o']) / b['o'] * 100, 2)})
        if b['o'] < prev['l']:
            facts['gaps'].append({'i': i, 'kind': 'gap_down', 'open_to_close_pct': round((b['c'] - b['o']) / b['o'] * 100, 2)})
        if (b['c'] > b['o'] and prev['c'] < prev['o'] and b['o'] <= prev['c'] and b['c'] >= prev['o']):
            facts['engulfing'].append({'i': i, 'kind': 'bull'})
        prev = b
    vols = sorted(range(len(bars)), key=lambda i: bars[i]['v'], reverse=True)
    facts['volume_rank'] = vols[:3]
    return facts


# ---- 2. vision observation ----
def observe(path, prompt):
    b64 = base64.b64encode(Path(path).read_bytes()).decode()
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 600,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': [
                           {'type': 'text', 'text': prompt},
                           {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + b64}},
                       ]}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def main():
    symbol = os.environ.get('SYMBOL', 'AAPL')
    rows = json.load(open(DATA / symbol / 'dataset.json'))['rows']
    window = rows[-60:]  # last 60 bars
    title = f'{symbol} · 5m · last {len(window)} bars'

    outdir = Path('/tmp/tradinglab_investigate'); outdir.mkdir(exist_ok=True)
    png = outdir / f'{symbol}_5m.png'
    render_png(window, png, title)

    facts = deterministic_facts(window)

    prompt = (learning.investigation_prompt() +
              '\nReturn exactly one JSON object: {"timeframe":"...","trend":"up|down|sideways",'
              '"features":["gap","volume candle","engulfing","zone","wick","doji","broken level"],'
              '"observation":"one Arabic or English sentence","decision":"observation|no_entry|exit|abstain"}')
    obs_raw = observe(png, prompt)
    try:
        obs = json.loads(obs_raw)
    except json.JSONDecodeError:
        obs = {'raw': obs_raw[:300]}

    feats = obs.get('features', []) if isinstance(obs, dict) else []
    ranked = retrieval.retrieve(obs.get('observation', ''), features=feats,
                                context={'side': 'buy' if facts['trend'] == 'up' else 'sell'})
    conclusion = investigation.run(feats, obs.get('observation', ''), None)

    report = {
        'instrument': symbol, 'timeframe': '5m', 'bars': len(window),
        'deterministic_facts': facts,
        'vision_observation': obs,
        'retrieval_top': [{'concept': c, 'score': s} for c, s, _ in ranked[:3]],
        'investigation_conclusion': [{'concept': c['concept'], 'score': c['score'],
                                      'evidence': c['evidence']} for c in conclusion['conclusion'][:3]],
        'chart': str(png),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    (outdir / f'{symbol}_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
