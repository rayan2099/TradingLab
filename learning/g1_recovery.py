"""Offline-only strict recovery helper for TL-L004B-G1.
Pass the original tl_l004a3.decode and a controller-state validator.
No model clients, network operations, or file writes.
"""
import json
import re

END = '<|end_message|><|content_model_end_sampling|>'
MODEL = '<|message_model|>'
THINK = '<|content_thinking|>'
CLOSE = '<|end_message|>'
FINAL = re.compile(r'<\|message_model\|>\s*(\{.*?\})\s*<\|end_message\|><\|content_model_end_sampling\|>$', re.S)
TAG = re.compile(r'<\|[^<>\r\n]+\|>')

def unique_object(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError('duplicate JSON key')
        out[k] = v
    return out

def reject_constant(value):
    raise ValueError('nonfinite JSON constant: ' + value)

def recover(raw_text, termination, sampled_tokens, symbols, decode, validate, *, parse_status='termination'):
    """Return (request or None, diagnostic). validate must be read-only or use a copied controller."""
    if parse_status != 'termination' or termination != 'malformed':
        return None, 'rejected_termination'
    if not isinstance(sampled_tokens, (list, tuple)) or not sampled_tokens or any(type(t) is not int or t < 0 for t in sampled_tokens):
        return None, 'rejected_token_record'
    if len(sampled_tokens) >= 4096:
        return None, 'rejected_output_ceiling'
    if not isinstance(raw_text, str) or not raw_text.endswith(END):
        return None, 'rejected_envelope'
    matches = list(FINAL.finditer(raw_text))
    if len(matches) != 1:
        return None, 'rejected_final_message'
    match = matches[0]
    # Accept only complete thinking blocks before the final message. Literal
    # comparison operators inside thinking are ordinary text, not tag prefixes.
    prefix = raw_text[:match.start()]
    while prefix.strip():
        prefix = prefix.lstrip()
        if prefix.startswith(MODEL):
            prefix = prefix[len(MODEL):]
        if not prefix.startswith(THINK):
            return None, 'rejected_ambiguous_prefix'
        body, sep, prefix = prefix[len(THINK):].partition(CLOSE)
        if not sep or TAG.search(body):
            return None, 'rejected_ambiguous_thinking'
    payload = match.group(1)
    if TAG.search(payload):
        return None, 'rejected_embedded_tag'
    try:
        obj, end = json.JSONDecoder(object_pairs_hook=unique_object, parse_constant=reject_constant).raw_decode(payload)
        if not isinstance(obj, dict) or payload[end:].strip():
            return None, 'rejected_invalid_json'
    except (ValueError, TypeError, RecursionError):
        return None, 'rejected_invalid_json'
    request, status = decode({'content': payload}, 'stop_sequence', set(symbols))
    if request is None or status != 'parsed':
        return None, 'rejected_original_schema:' + str(status)
    if validate(request) is not True:
        return None, 'rejected_controller'
    return request, 'recovered'

RECOVERABLE = {('hist_4008',4), ('hist_6875',4), ('hist_4011',4)}
TRUNCATED = {('hist_3047',6), ('hist_0210',4)}

def gate_summary(rows):
    """Rows use zero-based turn indices matching RECOVERABLE and TRUNCATED."""
    keys = [(r['episode'], r['turn']) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError('duplicate episode/turn')
    preserved = recovered = truncated = false = parsed = 0
    old_parsed = 0
    recovered_keys = set()
    truncated_keys = set()
    for k, r in zip(keys, rows):
        old = r['parse_status'] == 'parsed'
        old_parsed += old
        accepted = r['replayed_request'] is not None
        if old:
            preserved += accepted and r['replayed_request'] == r['request'] and r['replay_status'] == 'parsed'
        else:
            good = accepted and k in RECOVERABLE and r['replay_status'] == 'recovered' and r['strict_validated'] is True and r['termination'] == 'malformed' and len(r['sampled_tokens']) < 4096
            if good:
                recovered += 1
                recovered_keys.add(k)
            elif accepted:
                false += 1
            if k in TRUNCATED and not accepted and len(r['sampled_tokens']) == 4096 and r['replay_status'] == 'rejected_output_ceiling':
                truncated += 1
                truncated_keys.add(k)
        parsed += accepted
    report = dict(total_turns=len(rows), original_parsed=old_parsed, preserved=preserved, recoverable_renderer_failures=recovered, truncated_responses_rejected=truncated, new_false_acceptances=false, total_valid_parsed=parsed)
    report['pass_gate'] = (len(rows)==73 and old_parsed==preserved==68 and recovered_keys==RECOVERABLE and truncated_keys==TRUNCATED and false==0 and parsed==71)
    return report
