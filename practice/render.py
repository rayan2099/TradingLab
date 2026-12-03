"""Candlestick + volume renderer (PIL). Draws only the bars it is given, so a chart rendered from
a cut array cannot show future candles. Labels are English to avoid Arabic glyph shaping issues;
the Arabic reading is written in the journal next to each chart."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

FONT = '/System/Library/Fonts/Supplemental/Arial.ttf'


def _font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


ZONE_COLORS = {'buy': (46, 160, 67, 50), 'sell': (218, 54, 51, 45)}


def render(bars, path, title, zones=(), lines=(), marks=(), width=1100, height=640, label_fmt=None):
    """bars: list of dicts with o,h,l,c,v and a label key ('et' datetime or 'd' date).
    zones: [{'lo','hi','side','label'}]; lines: [{'y','color','label'}]; marks: [{'idx','text'}]."""
    img = Image.new('RGBA', (width, height), (255, 255, 255, 255))
    over = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    od = ImageDraw.Draw(over)
    f, fs = _font(13), _font(11)
    L, R, T = 60, 90, 34
    price_h = int((height - T - 40) * 0.74)
    vol_top = T + price_h + 12
    vol_h = height - vol_top - 28
    n = max(1, len(bars))
    cw = (width - L - R) / n
    pmin = min(b['l'] for b in bars); pmax = max(b['h'] for b in bars)
    for ln in lines:
        pmin = min(pmin, ln['y']); pmax = max(pmax, ln['y'])
    pad = (pmax - pmin) * 0.06 or 1
    pmin -= pad; pmax += pad
    # zones are clipped to the visible price range (they never rescale the chart)
    zones = [dict(z, lo=max(z['lo'], pmin), hi=min(z['hi'], pmax)) for z in zones
             if z['hi'] > pmin and z['lo'] < pmax]

    def y(p):
        return T + (pmax - p) / (pmax - pmin) * price_h

    d.text((L, 8), title, fill=(20, 20, 20), font=_font(15))
    # grid + price axis
    for k in range(6):
        p = pmin + (pmax - pmin) * k / 5
        yy = y(p)
        d.line([(L, yy), (width - R, yy)], fill=(232, 232, 232))
        d.text((width - R + 4, yy - 7), f'{p:.2f}', fill=(90, 90, 90), font=fs)
    for z in zones:
        col = ZONE_COLORS.get(z.get('side', 'buy'))
        y1, y2 = y(z['hi']), y(z['lo'])
        od.rectangle([L, y1, width - R, y2], fill=col)
        d.text((L + 4, y1 + 1), z.get('label', ''), fill=(60, 60, 60), font=fs)
    img = Image.alpha_composite(img, over)
    d = ImageDraw.Draw(img)
    vmax = max(b['v'] for b in bars) or 1
    for k, b in enumerate(bars):
        x0 = L + k * cw; xm = x0 + cw / 2
        up = b['c'] >= b['o']
        col = (38, 166, 91) if up else (225, 60, 60)
        d.line([(xm, y(b['h'])), (xm, y(b['l']))], fill=col, width=1)
        top, bot = y(max(b['o'], b['c'])), y(min(b['o'], b['c']))
        if bot - top < 1:
            bot = top + 1
        d.rectangle([x0 + cw * 0.18, top, x0 + cw * 0.82, bot], fill=col if not up else (255, 255, 255), outline=col)
        vh = b['v'] / vmax * vol_h
        d.rectangle([x0 + cw * 0.18, vol_top + vol_h - vh, x0 + cw * 0.82, vol_top + vol_h], fill=(150, 160, 175))
    for ln in lines:
        yy = y(ln['y'])
        d.line([(L, yy), (width - R, yy)], fill=ln.get('color', (30, 30, 200)), width=2)
        d.text((width - R + 4, yy - 7), f"{ln.get('label', '')} {ln['y']:.2f}", fill=ln.get('color', (30, 30, 200)), font=fs)
    for m in marks:
        k = m['idx'] % n
        xm = L + k * cw + cw / 2
        d.polygon([(xm, y(bars[k]['l']) + 6), (xm - 5, y(bars[k]['l']) + 16), (xm + 5, y(bars[k]['l']) + 16)], fill=(30, 30, 200))
        d.text((xm - 10, y(bars[k]['l']) + 18), m.get('text', ''), fill=(30, 30, 200), font=fs)
    # time labels
    step = max(1, n // 8)
    for k in range(0, n, step):
        b = bars[k]
        lab = label_fmt(b) if label_fmt else (b['et'].strftime('%m-%d %H:%M') if 'et' in b else str(b['d']))
        d.text((L + k * cw, height - 22), lab, fill=(90, 90, 90), font=fs)
    d.text((L, vol_top - 2), 'volume', fill=(120, 120, 120), font=fs)
    img.convert('RGB').save(path)
    return path
