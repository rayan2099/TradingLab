#!/usr/bin/env python3
"""Full 100-case corpus inventory: OCR the header of every benchmark image, classify market
(Saudi vs US) and extract date hints. Does NOT read any teacher reference answer (B002/B003
answers stay frozen) - identity only, to compute reconstruction feasibility per provider.
"""
import json, os, re, subprocess, tempfile
from pathlib import Path

TESS = '/opt/homebrew/bin/tesseract'
BENCH = Path.home() / 'Downloads' / 'TradingLab_v03'
SAUDI = ['TADAWUL', 'TASI', 'PEGX', 'MEDICAL', 'CABLE', 'SAUDI', 'ALDAWAA', 'SARCO', 'TADAW']
US = ['NASDAQ', 'NYSE', 'APPLE', 'TradingView', 'AMEX', 'INC', 'CORP', 'LTD', 'ETF']


def ocr(path):
    try:
        from PIL import Image, ImageOps
        img = Image.open(path).convert('L')
        w, h = img.size
        top = img.crop((0, 0, w, int(h * 0.22)))
        top = top.resize((w * 3, int(h * 0.22) * 3), Image.LANCZOS)
        top = ImageOps.autocontrast(top)
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
            top.save(f.name); p = f.name
        out = subprocess.run([TESS, p, '-', '-l', 'ara+eng', '--psm', '6'], capture_output=True, text=True).stdout
        os.unlink(p)
        return out
    except Exception:
        return subprocess.run([TESS, str(path), '-', '-l', 'ara+eng', '--psm', '6'], capture_output=True, text=True).stdout


def classify(text):
    t = text.upper()
    if any(m in t for m in SAUDI) or re.search(r'[\u0600-\u06ff]', text):
        return 'Saudi'
    if any(m in t for m in US):
        return 'US'
    return 'unknown'


def main():
    inv = {}
    for batch in ('benchmark_B001', 'benchmark_B002', 'benchmark_B003'):
        imgdir = BENCH / batch / 'exam' / 'images'
        for f in sorted(list(imgdir.glob('*.jpg')) + list(imgdir.glob('*.png'))):
            text = ocr(f)
            mkt = classify(text)
            yr = re.search(r'\b(202[0-6])\b', text)
            inv[f'{batch.split("_")[1]}/{f.stem}'] = {
                'market': mkt,
                'year': yr.group(1) if yr else None,
                'head': ' '.join(text.splitlines()[:2])[:70],
            }
    Path('registries/corpus_inventory.json').write_text(json.dumps(inv, ensure_ascii=False, indent=2) + '\n')
    from collections import Counter
    by_market = Counter(v['market'] for v in inv.values())
    by_year = Counter(v['year'] for v in inv.values())
    print('total:', len(inv), '| market:', dict(by_market), '| year:', dict(by_year))
    print()
    for k, v in inv.items():
        print(f'{k}: {v["market"]:8s} yr={v["year"]}  {v["head"]}')


if __name__ == '__main__':
    main()
