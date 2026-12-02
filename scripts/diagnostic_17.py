#!/usr/bin/env python3
"""Complete 17-case diagnostic with SEMANTIC grading (not keyword-only).

For each of the 17 B001 failures, run probes A-E, then grade each answer against the
reference concept's authoritative definition + measurement convention + expected conclusion
using an independent grader prompt. Reports the deficiency attribution per case.

A knowledge | B perception | C application | D retrieval | E investigation
"""
import base64, json, os, sys, time, urllib.request
from pathlib import Path

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'runtime'))
import learning  # noqa: E402

REF = {l['case_id']: l for l in json.load(open(REPO / 'registries' / 'b001_reference_labels.json'))['labels']}
RULE_LIST = ['candle.gap_up_sell','candle.gap_down_buy','volume.above','volume.below','zone.buyer',
             'zone.seller','zone.prior_low','zone.prior_high','zone.broken_high','zone.broken_low',
             'zone.uptrend','zone.downtrend','pattern.engulf_bull','pattern.engulf_bear',
             'pattern.shooting','pattern.doji_bear','pattern.doji_bull','method.entry',
             'candle.prominent_buy','candle.sell']

SUCCESS = {'B001-010'}


def call(messages, max_tokens=700):
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': max_tokens,
                       'response_format': {'type': 'json_object'}, 'messages': messages}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def img_msg(path, text):
    b64 = base64.b64encode(Path(path).read_bytes()).decode()
    return {'role': 'user', 'content': [{'type': 'text', 'text': text},
            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + b64}}]}


def grade(l, probe, answer):
    """Independent semantic grader: does the answer MEAN the reference concept + measurement
    convention + expected conclusion? (not a keyword check)."""
    prompt = (f'You are an independent methodology grader. Reference concept: {l["concept"]}. '
              f'Expected determination: {l["expected"]}. '
              f'Student answer for the {probe} task: {json.dumps(answer, ensure_ascii=False)[:600]}. '
              'Does the answer correctly express the MEANING, the MEASUREMENT CONVENTION, and the '
              'expected CONCLUSION of the reference? Do NOT accept a correct-sounding keyword alone. '
              'Output JSON {"correct": true|false, "reason": "..."}')
    try:
        g = json.loads(call([{'role': 'user', 'content': prompt}], 200))
        return bool(g.get('correct')), g.get('reason', '')
    except Exception as e:
        return False, 'grader_error:' + type(e).__name__


def probes_for(l, img):
    cid = l['case_id']
    rule = l['rule_ids'][0] if l['rule_ids'] else 'method.entry'
    mod = learning.CONCEPTS.get(rule, {})
    ar = mod.get('ar', l['concept'])
    defn = mod.get('definition', l['expected'])
    meas = json.dumps(mod.get('measurement', {}), ensure_ascii=False)
    return {
        'A_knowledge': {'msg': [{'role': 'user', 'content':
            f'Explain the methodology concept "{l["concept"]}" ({ar}). State exactly what is measured, from where to where. Output JSON {{"explanation":"..."}}'}]},
        'B_perception': {'msg': [img_msg(img, 'Describe ONLY the notable candle/volume/gap/zone features. Output JSON {"features":"..."}')]},
        'C_application': {'msg': [img_msg(img, f'Rule: {defn}. Measurement convention: {meas}. Apply it to this chart. Output JSON {{"determination":"..."}}')]},
        'D_retrieval': {'msg': [img_msg(img, 'From this list ' + json.dumps(RULE_LIST) + ' which rule(s) does the chart illustrate? Output JSON {"rules":[...]}')]},
        'E_investigation': {'msg': [img_msg(img, 'What specific part of this chart deserves investigation and why? Output JSON {"focus":"..."}')]},
    }


def main():
    base = Path.home() / 'Downloads' / 'TradingLab_v03' / 'benchmark_B001' / 'exam' / 'images'
    cases = [REF[c] for c in sorted(REF) if REF[c]['case_id'] not in SUCCESS and REF[c]['evidence_sufficiency'] == 'sufficient']
    report = {'cases': [], 'rates': {}}
    for l in cases:
        img = base / f'{l["case_id"]}.jpg'
        row = {'case_id': l['case_id'], 'concept': l['concept'], 'probes': {}}
        for probe, spec in probes_for(l, img).items():
            try:
                answer = call(spec['msg'])
                ok, reason = grade(l, probe, answer)
                row['probes'][probe] = ok
                row.setdefault('reasons', {})[probe] = reason
            except Exception as e:
                row['probes'][probe] = False
                row.setdefault('reasons', {})[probe] = type(e).__name__ + ':' + str(e)[:100]
            time.sleep(0.2)
        report['cases'].append(row)
        print(f'{l["case_id"]}: ' + ' '.join(f'{p}={int(row["probes"][p])}' for p in ('A_knowledge','B_perception','C_application','D_retrieval','E_investigation')), flush=True)
    for p in ('A_knowledge', 'B_perception', 'C_application', 'D_retrieval', 'E_investigation'):
        n = len(report['cases'])
        report['rates'][p] = round(sum(c['probes'][p] for c in report['cases']) / n, 3) if n else None
    out = REPO / 'registries' / 'b001_diagnostic_17.json'
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report['rates'], indent=2))


if __name__ == '__main__':
    main()
