"""V5.2 bounded investigation controller. Model claims never authorize orders.

Changes from V5.1 (semantic_v51.py), each tied to a diagnosed V5.1 failure:

1. Explicit state and allowed actions. Every request carries the round number,
   rounds remaining, frames already inspected, frames still allowed, the
   history of previous actions and their results, and the exact list of
   actions allowed now. On the final round the only allowed action is
   ``conclude``. (V5.1: the model repeated ``inspect 15`` and the controller
   crashed with ``repeated inspection``.)
2. Complete schema and one bounded repair. The system prompt contains the full
   JSON contract with complete examples (no ``...``). Any contract violation
   in a model reply is answered with ONE repair request carrying the exact
   diagnostic code and message; a second violation fails closed. The contract
   is strict: extra top-level keys are rejected (and repaired), never silently
   accepted. (V5.1: ``decision``/``no_orders`` extra keys -> invalid
   conclusion, no recovery.)
3. Structured diagnostics. Failures record a stable code, the full message,
   stage, round, call index, a bounded excerpt of the offending reply, finish
   reason and usage. (V5.1: only ``type(e).__name__`` was saved.)
4. Relevant rules and evidence only. See evidence_v52.py. (V5.1: full
   47-rule registry plus up to 393 opposing pivots on every call.)
"""
import copy, json, os, time
from urllib.request import Request, build_opener
from alpaca_v4 import NoRedirect
from agent import digest
import evidence_v52 as ev
from qualification_v52 import evaluate as evaluate_v52

PROTOCOL = 'tradinglab-v52'
FRAMES = (5, 15, 60, 1440, 10080)
GATES = ('zone', 'obstruction', 'volume', 'entry')
STATES = ('SUPPORTED', 'REJECTED', 'UNKNOWN')
MAX_ROUNDS = 3
MAX_INSPECTIONS = 2
MAX_REPAIRS = 1
INSPECT_BARS = 40
BROAD_IDS = {'initial', 'deterministic_gates'}

# Codes a repair request may fix (model-output contract violations).
REPAIRABLE = {'NOT_JSON_OBJECT', 'UNKNOWN_ACTION', 'ACTION_NOT_ALLOWED', 'INVALID_INSPECT_KEYS', 'INVALID_FRAME',
              'FRAME_NOT_ALLOWED', 'REPEATED_INSPECTION', 'INSPECTION_BUDGET_EXHAUSTED', 'INVALID_EXPAND',
              'INVALID_TOP_LEVEL_KEYS', 'MISSING_GATES', 'INVALID_GATE_KEYS', 'INVALID_STATE',
              'UNRECOGNIZED_RULE', 'UNRECOGNIZED_EVIDENCE', 'INVALID_RATIONALE'}

CONCLUDE_EXAMPLE = {'action': 'conclude', 'gates': {
    'zone': {'state': 'UNKNOWN', 'rules': ['zone.buyer', 'zone.prior_low'], 'evidence': ['zc1', 'zc2'],
             'reason': 'Two prior lows lie inside the signal range, but no evidence shows positivity achieved or negativity cancelled.'},
    'obstruction': {'state': 'UNKNOWN', 'rules': ['zone.prior_high'], 'evidence': ['ob1', 'frame_15'],
                    'reason': 'Nearest opposing high ob1 is 0.3% above the reference; no closed candle has cleared it.'},
    'volume': {'state': 'UNKNOWN', 'rules': ['volume.definition'], 'evidence': ['volume'],
               'reason': 'Single-venue IEX volume; no expert classification of high/very high is available.'},
    'entry': {'state': 'UNKNOWN', 'rules': ['method.entry'], 'evidence': ['pattern', 'deterministic_gates'],
              'reason': 'Zone, obstruction and volume are unresolved, so no completed setup exists.'}}}

SYSTEM = f'''You are a research investigator for one trading-pattern case. You are not a broker and you never place or recommend orders.
The rules supplied are a normalized, unvalidated interpretation of an Arabic course; cite them by id. Use only the supplied closed-candle evidence. Do not invent volume thresholds; IEX volume is single-venue, not consolidated. Look for contrary evidence. Never assume a direction the evidence does not establish.

Reply with exactly ONE JSON object and nothing else. The request field state.allowed_actions lists the only actions you may use now.

Action "inspect" - request the last {INSPECT_BARS} closed candles of one timeframe listed in state.allowed_frames. Exactly these keys:
{json.dumps({'action': 'inspect', 'frame': 60})}
A frame listed in state.inspected_frames is already in evidence; requesting it again is an error.

Action "expand" - request the next page of a truncated evidence list listed in state.expandable. Exactly these keys:
{json.dumps({'action': 'expand', 'section': 'obstruction.references'})}

Action "conclude" - exactly the two keys "action" and "gates". No other top-level keys (no "decision", no "no_orders", no comments). "gates" has exactly the four keys zone, obstruction, volume, entry; each gate has exactly the keys state, rules, evidence, reason:
- state: one of "SUPPORTED", "REJECTED", "UNKNOWN" (your hypothesis only; it authorizes nothing)
- rules: non-empty list of rule ids from rules.items (fields in rules.shared apply to every rule)
- evidence: non-empty list of ids from state.citable_evidence (prefer specific item ids such as zc1, ob2, frame_15:<t> over whole sections)
- reason: non-empty string, at most 3000 characters, stating what the evidence shows and what is missing
Complete example:
{json.dumps(CONCLUDE_EXAMPLE, ensure_ascii=False)}

If state.repair is present, your previous reply violated this contract; it gives the exact error. Reply again with a corrected object. You get one repair only.
When state.must_conclude is true you must conclude; UNKNOWN with a specific reason is a valid conclusion.'''


class ProtocolError(ValueError):
    def __init__(self, code, message, **detail):
        super().__init__(f'{code}: {message}'); self.code = code; self.message = message; self.detail = detail


def _excerpt(obj, limit=600):
    try:
        s = json.dumps(obj, ensure_ascii=False)
    except (TypeError, ValueError):
        s = repr(obj)
    return s if len(s) <= limit else s[:limit] + f'...<{len(s) - limit} more chars>'


def validate_conclusion(answer, citable, supplied_rules):
    """Strict V5.2 conclusion contract. Returns (gates, warnings) or raises ProtocolError."""
    if not isinstance(answer, dict):
        raise ProtocolError('NOT_JSON_OBJECT', 'reply must be a JSON object')
    keys = set(answer)
    if keys != {'action', 'gates'}:
        extra = sorted(keys - {'action', 'gates'}); missing = sorted({'action', 'gates'} - keys)
        raise ProtocolError('INVALID_TOP_LEVEL_KEYS', f'conclude must have exactly keys ["action","gates"]; remove {extra}' + (f'; add {missing}' if missing else ''), extra=extra, missing=missing)
    g = answer['gates']
    if not isinstance(g, dict) or set(g) != set(GATES):
        got = sorted(g) if isinstance(g, dict) else type(g).__name__
        raise ProtocolError('MISSING_GATES', f'gates must have exactly {list(GATES)}; got {got}')
    warnings = []
    for name in GATES:
        item = g[name]
        if not isinstance(item, dict) or set(item) != {'state', 'rules', 'evidence', 'reason'}:
            got = sorted(item) if isinstance(item, dict) else type(item).__name__
            raise ProtocolError('INVALID_GATE_KEYS', f'gate {name} must have exactly ["state","rules","evidence","reason"]; got {got}', gate=name)
        if item['state'] not in STATES:
            raise ProtocolError('INVALID_STATE', f'gate {name} state {item["state"]!r} not in {list(STATES)}', gate=name)
        rules = item['rules']
        if not isinstance(rules, list) or not rules or any(not isinstance(x, str) for x in rules):
            raise ProtocolError('UNRECOGNIZED_RULE', f'gate {name} rules must be a non-empty list of rule id strings', gate=name)
        unknown = [x for x in rules if x not in ev.RULE_BY_ID]
        if unknown:
            raise ProtocolError('UNRECOGNIZED_RULE', f'gate {name} cites rule ids not in the registry: {unknown}', gate=name, refs=unknown)
        not_supplied = [x for x in rules if x not in supplied_rules]
        if not_supplied:
            warnings.append({'code': 'RULE_NOT_SUPPLIED', 'gate': name, 'refs': not_supplied})
        refs = item['evidence']
        if not isinstance(refs, list) or not refs or any(not isinstance(x, str) for x in refs):
            raise ProtocolError('UNRECOGNIZED_EVIDENCE', f'gate {name} evidence must be a non-empty list of evidence id strings', gate=name)
        bad = [x for x in refs if x not in citable]
        if bad:
            raise ProtocolError('UNRECOGNIZED_EVIDENCE', f'gate {name} cites evidence ids not supplied: {bad[:10]}', gate=name, refs=bad)
        if all(x in BROAD_IDS for x in refs):
            warnings.append({'code': 'BROAD_CITATION', 'gate': name, 'refs': refs})
        if not isinstance(item['reason'], str) or not item['reason'].strip() or len(item['reason']) > 3000:
            raise ProtocolError('INVALID_RATIONALE', f'gate {name} reason must be a non-empty string of at most 3000 characters', gate=name)
    if g['entry']['state'] == 'SUPPORTED' and any(g[k]['state'] != 'SUPPORTED' for k in ('zone', 'obstruction', 'volume')):
        warnings.append({'code': 'ENTRY_WITHOUT_PREREQUISITES', 'gate': 'entry'})
    return g, warnings


class Case:
    """Mutable investigation state for one candidate."""

    def __init__(self, p, c, initial):
        self.p = p; self.c = c; self.initial = initial; self.side = initial.get('side')
        self.rule_ids = ev.relevant_rule_ids(c, self.side)
        self.rules = ev.compact_rules(self.rule_ids)
        self.sections, self.catalogue = ev.build(initial, c)
        self.pages = {k: 1 for k in self.catalogue}
        # legacy alias: 'initial' remains citable (flagged as broad) so V5.1-style replies can be compared
        self.inspected = []; self.history = []; self.round = 0
        avail = getattr(p, 'available_frames', None)
        self.available = tuple(avail()) if callable(avail) else FRAMES

    def citable(self):
        return ev.item_ids(self.sections) | {'initial'}

    def expandable(self):
        return {k: self.sections[k]['omitted'] for k in self.catalogue if self.sections[k]['omitted'] > 0}

    def allowed_frames(self):
        return [f for f in self.available if f not in self.inspected] if len(self.inspected) < MAX_INSPECTIONS else []

    def must_conclude(self):
        return self.round >= MAX_ROUNDS

    def allowed_actions(self):
        if self.must_conclude():
            return ['conclude']
        acts = []
        if self.allowed_frames():
            acts.append('inspect')
        if self.expandable():
            acts.append('expand')
        return acts + ['conclude']

    def payload(self, repair=None):
        state = {'round': self.round, 'max_rounds': MAX_ROUNDS, 'rounds_remaining_after_this': MAX_ROUNDS - self.round,
                 'must_conclude': self.must_conclude(), 'allowed_actions': self.allowed_actions(),
                 'inspected_frames': list(self.inspected), 'allowed_frames': self.allowed_frames() if 'inspect' in self.allowed_actions() else [],
                 'inspections_remaining': MAX_INSPECTIONS - len(self.inspected), 'expandable': self.expandable() if not self.must_conclude() else {},
                 'history': self.history, 'citable_evidence': sorted(k for k in self.citable() if ':' not in k)
                 + ['frame_<N>:<t> for any bar row in an inspected frame', 'item ids (zc*, ob*) inside sections'],
                 'repair': repair}
        return {'protocol': PROTOCOL, 'case': {'symbol': self.p.symbol, 'cutoff': self.p.cutoff, 'candidate': self.c,
                                                'side': self.side, 'side_basis': self.initial.get('side_basis'), 'source': self.p.source(self.c['frame'])},
                'state': state, 'rules': copy.deepcopy(self.rules), 'evidence': copy.deepcopy(self.sections)}  # snapshot: later expands never alter a sent request

    def apply(self, ans):
        """Apply a non-conclude action. Returns a short result string for history."""
        if not isinstance(ans, dict):
            raise ProtocolError('NOT_JSON_OBJECT', 'reply must be a JSON object')
        action = ans.get('action')
        if action not in ('inspect', 'expand', 'conclude'):
            raise ProtocolError('UNKNOWN_ACTION', f'action {action!r} is not one of inspect, expand, conclude')
        if action == 'inspect' and isinstance(ans.get('frame'), int) and ans['frame'] in self.inspected:
            raise ProtocolError('REPEATED_INSPECTION', f'frame {ans["frame"]} was already inspected (evidence id frame_{ans["frame"]}); '
                                f'allowed_actions now {self.allowed_actions()}, allowed_frames {self.allowed_frames()}',
                                frame=ans['frame'], allowed_frames=self.allowed_frames(), allowed_actions=self.allowed_actions())
        if action not in self.allowed_actions():
            raise ProtocolError('ACTION_NOT_ALLOWED', f'action {action!r} not allowed now; allowed_actions={self.allowed_actions()}')
        if action == 'inspect':
            if set(ans) != {'action', 'frame'}:
                raise ProtocolError('INVALID_INSPECT_KEYS', f'inspect must have exactly keys ["action","frame"]; got {sorted(ans)}')
            f = ans['frame']
            if type(f) is not int or f not in FRAMES:
                raise ProtocolError('INVALID_FRAME', f'frame {f!r} is not one of {list(FRAMES)}')
            if f in self.inspected:
                raise ProtocolError('REPEATED_INSPECTION', f'frame {f} was already inspected (evidence id frame_{f}); choose one of allowed_frames {self.allowed_frames()} or conclude',
                                    frame=f, allowed_frames=self.allowed_frames())
            if f not in self.allowed_frames():
                raise ProtocolError('FRAME_NOT_ALLOWED', f'frame {f} not in allowed_frames {self.allowed_frames()}', frame=f)
            bars = self.p.read_frame(f)[-INSPECT_BARS:]
            if any(b['end'] > self.p.cutoff for b in bars):
                raise RuntimeError('FUTURE_CANDLE')  # platform defect, never repairable
            self.sections[f'frame_{f}'] = ev.frame_section(f, bars, self.p.source(f)); self.inspected.append(f)
            return f'added evidence frame_{f} ({len(bars)} closed bars, last end {bars[-1]["end"] if bars else None})'
        # expand
        if set(ans) != {'action', 'section'} or not isinstance(ans['section'], str) or ans['section'] not in self.expandable():
            raise ProtocolError('INVALID_EXPAND', f'expand must be {{"action":"expand","section":<one of {sorted(self.expandable())}>}}; got {_excerpt(ans, 200)}')
        k = ans['section']; self.pages[k] += 1; n = self.pages[k] * ev.PAGE
        self.sections[k]['items'] = self.catalogue[k][:n]; self.sections[k]['omitted'] = max(0, len(self.catalogue[k]) - n)
        return f'{k} now lists {min(n, len(self.catalogue[k]))} of {len(self.catalogue[k])} items'


def _archive(case):
    """Every section the model could cite (initial evidence, full catalogues, inspected frames), so a saved
    record resolves ids like ob1 or frame_15:<t> without re-running the case."""
    return {'initial_sha256': digest(case.initial), 'sections': copy.deepcopy(case.sections),
            'catalogue': copy.deepcopy(case.catalogue)}


def _meta(ask):
    m = getattr(ask, 'last_meta', None)
    return dict(m) if isinstance(m, dict) else None


def investigate(p, c, ask, initial_fn=evaluate_v52):
    """Run one bounded case. ``ask(payload) -> dict`` is the model (or a mock)."""
    if not c:
        return {'status': 'no_candidate', 'approved_for_trading': False}
    initial = initial_fn(p, c); case = Case(p, c, initial)
    trace = []; diagnostics = []; repairs = 0; calls = 0; blocked_repeats = 0
    result = {'protocol': PROTOCOL, 'candidate': c, 'cutoff': p.cutoff, 'side': case.side, 'side_basis': initial.get('side_basis'),
              'rule_ids_supplied': case.rule_ids, 'evidence_archive_sha256': digest(initial), 'approved_for_trading': False}

    def fail(code, message, stage, **detail):
        diagnostics.append(dict(code=code, message=message, stage=stage, round=case.round, call=calls, **detail))
        return dict(result, status='failed_closed', error={'code': code, 'message': message}, diagnostics=diagnostics, trace=trace,
                    metrics=_metrics(case, calls, repairs, blocked_repeats, trace), evidence_ids=sorted(case.sections),
                    evidence_archive=_archive(case))

    case.round = 1; repair = None
    while True:
        payload = case.payload(repair)
        try:
            calls += 1; ans = ask(payload)
        except ProtocolError as e:  # e.g. transport-level non-JSON reported by the client
            ans = None; err = e
        except Exception as e:  # transport / budget / incomplete: never repaired
            code = getattr(e, 'code', None) or 'MODEL_CALL_FAILED'
            return fail(code, f'{type(e).__name__}: {e}', 'model_call', meta=_meta(ask))
        else:
            err = None
        trace.append({'round': case.round, 'call': calls, 'request_bytes': len(json.dumps(payload, ensure_ascii=False).encode()) + len(SYSTEM.encode()),
                      'repair': repair is not None, 'response': ans, 'meta': _meta(ask)})
        try:
            if err:
                raise err
            if isinstance(ans, dict) and ans.get('action') == 'conclude' and 'conclude' in case.allowed_actions():
                gates, warnings = validate_conclusion(ans, case.citable(), set(case.rule_ids))
                case.history.append({'round': case.round, 'action': 'conclude', 'result': 'accepted'})
                return dict(result, status='proposal', proposal=gates, warnings=warnings, diagnostics=diagnostics, trace=trace,
                            metrics=_metrics(case, calls, repairs, blocked_repeats, trace), evidence_ids=sorted(case.sections),
                            evidence_archive=_archive(case), reference_validation='passed', semantic_validation='pending_independent_review')
            res = case.apply(ans)
        except ProtocolError as e:
            if e.code == 'REPEATED_INSPECTION':
                blocked_repeats += 1
            diagnostics.append({'code': e.code, 'message': e.message, 'stage': 'validate', 'round': case.round, 'call': calls,
                                'response_excerpt': _excerpt(ans), 'meta': _meta(ask), **({'detail': e.detail} if e.detail else {})})
            if e.code in REPAIRABLE and repairs < MAX_REPAIRS:
                repairs += 1
                repair = {'error_code': e.code, 'error': e.message, 'your_previous_reply_keys': sorted(ans) if isinstance(ans, dict) else None,
                          'repairs_remaining_after_this': MAX_REPAIRS - repairs}
                continue  # same round, one repair
            return fail('REPAIR_EXHAUSTED' if repairs else e.code, f'{e.code}: {e.message}', 'validate')
        except RuntimeError as e:
            return fail(str(e), 'platform returned a bar ending after the cutoff', 'inspect')
        case.history.append({'round': case.round, 'action': {k: ans[k] for k in ans}, 'result': res})
        repair = None; case.round += 1
        if case.round > MAX_ROUNDS:  # unreachable: final round only allows conclude
            return fail('NO_CONCLUSION', 'round budget exhausted without conclusion', 'control')


def _metrics(case, calls, repairs, blocked, trace):
    return {'calls': calls, 'repairs': repairs, 'rounds_used': case.round, 'inspected_frames': list(case.inspected),
            'repeated_inspections_blocked': blocked, 'request_bytes': [t['request_bytes'] for t in trace],
            'rules_supplied': len(case.rule_ids), 'rules_in_registry': len(ev.REGISTRY)}


class ModelError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message); self.code = code


class DeepSeekV52:
    """Paid model client with hard ceilings enforced BEFORE any network call.

    Never constructed by tests. Logs usage and finish reasons, never the key.
    """
    URL = 'https://api.deepseek.com/chat/completions'

    def __init__(self, max_calls, max_request_bytes=60000, max_total_request_bytes=400000, model='deepseek-flash', max_tokens=1600, timeout=60):
        self.key = os.environ.get('DEEPSEEK_API_KEY')
        if not self.key:
            raise ValueError('DEEPSEEK_API_KEY missing')
        self.max_calls = max_calls; self.max_request_bytes = max_request_bytes; self.max_total = max_total_request_bytes
        self.model = model; self.max_tokens = max_tokens; self.timeout = timeout
        self.calls = 0; self.sent_bytes = 0; self.usage = []; self.last_meta = None

    def __call__(self, payload):
        self.last_meta = None
        body = json.dumps({'model': self.model, 'thinking': {'type': 'disabled'}, 'max_tokens': self.max_tokens,
                           'response_format': {'type': 'json_object'},
                           'messages': [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]},
                          ensure_ascii=False).encode()
        if self.calls >= self.max_calls:
            raise ModelError('CALL_BUDGET_EXHAUSTED', f'{self.calls}/{self.max_calls} calls used')
        if len(body) > self.max_request_bytes:
            raise ModelError('REQUEST_TOO_LARGE', f'{len(body)} bytes > {self.max_request_bytes}')
        if self.sent_bytes + len(body) > self.max_total:
            raise ModelError('BYTE_BUDGET_EXHAUSTED', f'{self.sent_bytes + len(body)} bytes > {self.max_total}')
        self.calls += 1; self.sent_bytes += len(body); t0 = time.monotonic()
        req = Request(self.URL, data=body, headers={'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json'}, method='POST')
        try:
            with build_opener(NoRedirect()).open(req, timeout=self.timeout) as r:
                response = json.load(r)
        except Exception as e:  # message only; headers (with key) are never logged
            raise ModelError('TRANSPORT', f'{type(e).__name__}: {str(e)[:300]}') from None
        c = response['choices'][0]; usage = response.get('usage', {}); self.usage.append(usage)
        self.last_meta = {'finish_reason': c.get('finish_reason'), 'usage': usage, 'request_bytes': len(body),
                          'latency_s': round(time.monotonic() - t0, 3), 'model': response.get('model')}
        if c.get('finish_reason') != 'stop':
            raise ModelError('MODEL_INCOMPLETE', f'finish_reason={c.get("finish_reason")!r}')
        content = c['message'].get('content') or ''
        try:
            out = json.loads(content)
        except ValueError:
            raise ProtocolError('NOT_JSON_OBJECT', f'reply is not valid JSON: {content[:200]!r}') from None
        return out
