#!/usr/bin/env python3
"""Root-cause experiments for the B001 methodological failures.

For each failed case, run controlled probes to isolate WHERE the failure is:
  A knowledge    - explain the concept with NO chart
  B perception   - describe visual characteristics with NO rule named
  C application  - apply an explicitly provided rule to the chart
  D retrieval    - retrieve the right rule from a provided rule list
  E investigation- state what part of the chart deserves investigation
Scoring is keyword-based against a per-concept key convention (isolated from the
model's own reading). Never prints the API key.
"""
import base64, json, os, sys, time, urllib.request

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'

CASES = [
    {'case_id': 'B001-001', 'concept': 'gap candle', 'ar': 'الشمعة ذات الفجوة',
     'rule': 'candle.gap_up_sell', 'defn': 'a gap candle is measured from its OPEN to its CLOSE, not from the prior close',
     'keys': ['gap', 'فجوة', 'open']},
    {'case_id': 'B001-002', 'concept': 'volume candle not closed above', 'ar': 'شمعة الكميات',
     'rule': 'volume.below', 'defn': 'if a volume candle is not closed above, positivity is not confirmed',
     'keys': ['close', 'إغلاق', 'above', 'أعلى']},
    {'case_id': 'B001-007', 'concept': 'positivity achieved not entry', 'ar': 'تحقق الإيجابية',
     'rule': 'zone.buyer', 'defn': 'say positivity achieved, not entry; entry needs a completed supporting pattern',
     'keys': ['positivity', 'إيجابية', 'entry', 'دخول']},
    {'case_id': 'B001-011', 'concept': 'engulfing requires engulfing the prior candle', 'ar': 'الابتلاعية',
     'rule': 'pattern.engulf_bull', 'defn': 'an engulfing candle must engulf the PRIOR candle; if the prior closed below and was not engulfed it is not an engulfing',
     'keys': ['engulf', 'ابتلاع', 'prior', 'سبق']},
    {'case_id': 'B001-014', 'concept': 'shooting star exit', 'ar': 'الشهاب',
     'rule': 'pattern.shooting', 'defn': 'exit after a close below the shooting star',
     'keys': ['shooting', 'شهاب', 'exit', 'خروج']},
    {'case_id': 'B001-020', 'concept': 'close above volume candle, negativity cancelled', 'ar': 'الإغلاق أعلى شمعة الكميات',
     'rule': 'volume.above', 'defn': 'a close above the volume candle cancels the negativity',
     'keys': ['close', 'إغلاق', 'volume', 'كميات']},
]

RULE_LIST = ['candle.gap_up_sell','candle.gap_down_buy','volume.above','volume.below','zone.buyer',
             'pattern.engulf_bull','pattern.engulf_bear','pattern.shooting','pattern.doji_bull',
             'zone.prior_low','zone.prior_high','zone.broken_high','zone.broken_low','method.entry']


def ask(messages, max_tokens=400):
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': max_tokens,
                       'response_format': {'type': 'json_object'}, 'messages': messages}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def img_msg(path, text):
    b64 = base64.b64encode(open(path, 'rb').read()).decode()
    return {'role': 'user', 'content': [{'type': 'text', 'text': text},
            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + b64}}]}


def score(text, keys):
    t = (text or '').lower()
    return any(k.lower() in t for k in keys)


def main():
    base = os.path.expanduser('~/Downloads/TradingLab_v03/benchmark_B001/exam/images/')
    report = {'cases': []}
    for c in CASES:
        path = base + c['case_id'] + '.jpg'
        row = {'case_id': c['case_id'], 'concept': c['concept'], 'rule': c['rule']}
        probes = {}
        # A knowledge
        probes['A_knowledge'] = score(ask([{'role': 'user', 'content':
            f'Explain the methodology rule "{c["concept"]}" ({c["ar"]}). Output JSON {{"explanation":"..."}}'}]), c['keys'])
        # B perception (no rule named)
        probes['B_perception'] = score(ask([img_msg(path,
            'Describe ONLY the notable candle/volume/gap/zone features in this chart. Output JSON {"features":"..."}')]), c['keys'])
        # C application (rule provided)
        probes['C_application'] = score(ask([img_msg(path,
            f'Rule: {c["defn"]}. Apply it to this chart. Output JSON {{"determination":"..."}}')]), c['keys'])
        # D retrieval
        probes['D_retrieval'] = score(ask([img_msg(path,
            'From this list ' + json.dumps(RULE_LIST) + ' which rule(s) does this chart illustrate? Output JSON {"rules":[...]}')]), c['keys'])
        # E investigation
        probes['E_investigation'] = score(ask([img_msg(path,
            'What part of this chart deserves investigation and why? Output JSON {{"focus":"..."}}')]), c['keys'])
        row.update(probes)
        report['cases'].append(row)
        time.sleep(0.3)
    for p in ('A_knowledge', 'B_perception', 'C_application', 'D_retrieval', 'E_investigation'):
        n = len(report['cases'])
        report[p + '_rate'] = round(sum(c[p] for c in report['cases']) / n, 3)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
