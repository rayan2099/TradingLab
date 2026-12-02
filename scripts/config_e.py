#!/usr/bin/env python3
"""Config E: deterministic observation supply -> interpretation, on self-labeled OHLCV data.

Detects candle/pattern features deterministically from Alpaca OHLCV (the "correct rule" is the
detected feature), then asks the model to map the deterministic FACT to the rule + decision. This
measures whether supplying computed facts (not prose) fixes the direction/variant discrimination,
without needing teacher labels (the label IS the deterministic feature).

Run with the bundled key; model deepseek-v4-pro.
"""
import json, os, sys, time, urllib.request
from pathlib import Path

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-v4-pro'
DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756' / 'AAPL' / 'dataset.json'


def detect(rows):
    """Deterministic feature detection -> list of (rule, fact_text)."""
    events = []
    prev = None
    for i, b in enumerate(rows):
        if i == 0:
            prev = b; continue
        pct = (b['c'] - b['o']) / b['o'] * 100
        # gap up selling: opens above prior high, then falls
        if b['o'] > prev['h'] and pct < 0:
            events.append(('candle.gap_up_sell', f'open {b["o"]:.2f} > prior high {prev["h"]:.2f}; open->close {pct:+.2f}% (falls)'))
        # gap down buying: opens below prior low, then rises
        elif b['o'] < prev['l'] and pct > 0:
            events.append(('candle.gap_down_buy', f'open {b["o"]:.2f} < prior low {prev["l"]:.2f}; open->close {pct:+.2f}% (rises)'))
        # bullish engulfing
        if b['c'] > b['o'] and prev['c'] < prev['o'] and b['o'] <= prev['c'] and b['c'] >= prev['o']:
            events.append(('pattern.engulf_bull', f'green candle body engulfs the prior red body (open {b["o"]:.2f} <= prior close {prev["c"]:.2f}, close {b["c"]:.2f} >= prior open {prev["o"]:.2f})'))
        # bearish engulfing
        if b['c'] < b['o'] and prev['c'] > prev['o'] and b['o'] >= prev['c'] and b['c'] <= prev['o']:
            events.append(('pattern.engulf_bear', f'red candle body engulfs the prior green body'))
        prev = b
    return events


def call(prompt):
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 250,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)['choices'][0]['message']['content']


def main():
    rows = json.load(open(DATA))['rows']
    events = detect(rows)
    n = min(len(events), 30)
    events = events[:n]
    correct = opposite = other = 0
    for truth, fact in events:
        prompt = (f'Deterministic chart fact: {fact}. From the rule list '
                  '[candle.gap_up_sell, candle.gap_down_buy, pattern.engulf_bull, pattern.engulf_bear] '
                  'which rule does this fact describe, and what decision (observation|no_entry|exit|abstain)? '
                  'Return JSON {"rule":"...","decision":"..."}.')
        try:
            r = json.loads(call(prompt))
            rule = r.get('rule', '').strip()
        except Exception:
            rule = ''
        if rule == truth:
            correct += 1
        elif rule in ('candle.gap_up_sell', 'candle.gap_down_buy') and truth in ('candle.gap_up_sell', 'candle.gap_down_buy') and rule != truth:
            opposite += 1
        else:
            other += 1
        time.sleep(0.12)
    out = {'n': n, 'correct': correct, 'opposite_direction': opposite, 'other': other,
           'rule_recall': round(correct / n, 3)}
    print(json.dumps(out, indent=2))
    Path(REPO_OUT()).write_text(json.dumps(out, indent=2) + '\n')


def REPO_OUT():
    return str(Path(__file__).resolve().parent.parent / 'registries' / 'config_e_result.json')


if __name__ == '__main__':
    main()
