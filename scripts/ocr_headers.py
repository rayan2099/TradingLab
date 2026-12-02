#!/usr/bin/env python3
"""OCR the benchmark screenshot headers (symbol / timeframe / OHLC) with tesseract.

This is the IDENTITY stage of the perception pipeline: recover what chart we are looking at, so the
exact OHLCV can be retrieved from an authorized data source (never digitized from pixels). Outputs
per-case raw OCR + a best-effort parsed header. Free (system tesseract binary).
"""
import json, os, re, subprocess, tempfile
from pathlib import Path

TESS = '/opt/homebrew/bin/tesseract'
BENCH = Path.home() / 'Downloads' / 'TradingLab_v03'


def ocr(path):
    """OCR the header region with crop + upscale + autocontrast + sharpen (mobile screenshots)."""
    try:
        from PIL import Image, ImageOps, ImageFilter
        img = Image.open(path).convert('L')
        w, h = img.size
        top = img.crop((0, 0, w, int(h * 0.22)))
        top = top.resize((w * 3, int(h * 0.22) * 3), Image.LANCZOS)
        top = ImageOps.autocontrast(top).filter(ImageFilter.SHARPEN)
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
            top.save(f.name); p = f.name
        out = subprocess.run([TESS, p, '-', '--psm', '6'], capture_output=True, text=True).stdout
        os.unlink(p)
        return out
    except Exception:
        return subprocess.run([TESS, str(path), '-', '--psm', '6'], capture_output=True, text=True).stdout


def parse_header(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    # OHLC header line: contains O/H/L/C markers and a +/- percent, or a Saudi header with prices
    ohlc = None
    tf = None
    symbol = None
    for l in lines:
        m = re.search(r'([OCHL])\s*([0-9]+\.[0-9]+)', l)
        if m and ('O' in l and 'H' in l and 'L' in l and 'C' in l) or ('H' in l and 'L' in l):
            ohlc = l[:120]
        mt = re.search(r'\b(1D|1d|5m|15m|30m|60m|1h|1w|4h|D|W|M|[0-9]{1,2})\b', l)
        if mt and len(l) < 60:
            tf = mt.group(1)
    if lines:
        symbol = lines[0][:60]
    return {'symbol_candidate': symbol, 'timeframe_candidate': tf, 'ohlc_line': ohlc}


def main():
    out = {}
    imgdir = BENCH / 'benchmark_B001' / 'exam' / 'images'
    for f in sorted(imgdir.glob('*.jpg')):
        text = ocr(f)
        out[f.stem] = {'parsed': parse_header(text), 'first_lines': text.splitlines()[:3]}
        print(f'=== {f.stem} ===')
        print(' | '.join(text.splitlines()[:2])[:150])
    Path('registries/b001_ocr_headers.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n')
    n = len(out)
    with_ohlc = sum(1 for v in out.values() if v['parsed']['ohlc_line'])
    with_tf = sum(1 for v in out.values() if v['parsed']['timeframe_candidate'])
    print(f'\n{n} images; OHLC header found: {with_ohlc}; timeframe found: {with_tf}')


if __name__ == '__main__':
    main()
