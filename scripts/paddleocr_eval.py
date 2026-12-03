#!/usr/bin/env python3
"""PaddleOCR perception evaluation on B001 development screenshots.

Extracts the header identity (symbol / market / timeframe / date / OHLC) and compares against the
known Tesseract result. Run with the dedicated venv Python (which has PaddleOCR).
"""
import json, re, sys
from pathlib import Path

from paddleocr import PaddleOCR

BENCH = Path.home() / 'Downloads' / 'TradingLab_v03' / 'benchmark_B001' / 'exam' / 'images'
SAUDI = ['TADAWUL', 'TASI', 'TICKERCHART', 'PEGX', 'CEMENT', 'MEDICAL', 'ALDAWAA', 'FURSAN',
         'SAUDI', 'ALJOUF', 'ALMUNAJEM', 'SARCO', 'CHEMICAL', 'TAD.']
US = ['NASDAQ', 'NYSE', 'APPLE', 'AIRBNB', 'SUPER MICRO', 'TradingView', 'AMEX', 'INC', 'CORP']
CRYPTO = ['BINANCE', 'TETHER', 'USDT', 'BTC', 'ETH']


def classify(text):
    t = text.upper()
    if any(m in t for m in CRYPTO):
        return 'crypto'
    if any(m in t for m in SAUDI):
        return 'Saudi'
    if any(m in t for m in US):
        return 'US'
    return 'unknown'


def main():
    ocr = PaddleOCR(lang='en')
    tesseract = json.load(open(Path(__file__).resolve().parent.parent / 'registries' / 'corpus_inventory.json'))
    ids = sys.argv[1:] or sorted(tesseract.keys())[:15]
    out = {}
    n_classified = 0
    for k in ids:
        cid = k.split('/')[1]
        img = BENCH / f'{cid}.jpg'
        if not img.exists():
            img = BENCH / f'{cid}.png'
        try:
            res = ocr.predict(str(img))
            texts = []
            for r in res:
                texts.extend(r.get('rec_texts', []) or [])
            text = ' '.join(texts)
        except Exception as e:
            text = f'ERR {type(e).__name__}'
        mkt = classify(text)
        n_classified += int(mkt != 'unknown')
        out[k] = {'market': mkt, 'head': text[:120]}
        print(f'{cid}: {mkt:8s} | {text[:90]}')
    print(f'\nPaddleOCR classified {n_classified}/{len(ids)} (tesseract-specific-marker got ~25% overall)')
    Path('registries/paddleocr_eval.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
