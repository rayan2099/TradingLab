"""V5.3 controller: the agent works the chart and explains in the teacher's terms.

Builds on V5.2 (state block, strict JSON contract, one bounded repair,
structured diagnostics, relevant rules, paged evidence). Two changes:

1. Chart tools replace the fixed "last 40 candles of one frame" inspection.
   The model sends ``{"action": "chart", "ops": [...]}`` with up to
   MAX_OPS_PER_CALL operations from: set_timeframe, zoom, pan, inspect_candle,
   volume_profile, render. Each case has an operation budget (OP_BUDGET).
   Views never pass the cutoff. Returning to a viewport already seen is a
   REPEATED_VIEW error (the V5.1 repeated-inspection failure, generalized).
2. Teacher's terms. Every gate carries ``reason_ar`` in Arabic. For each
   rule it cites, the rule's registry term (Abu Abdullah's wording) must
   appear in reason_ar, or the reply is repaired once and then fails closed.
   Claiming «شمعة بيعية» / «شمعة شرائية» without citing a candle the
   deterministic code classified that way is flagged.

Model claims never authorize orders.
"""
import copy, json, os, time
from urllib.request import Request, build_opener
from alpaca_v4 import NoRedirect
from agent import digest
import evidence_v52 as ev
import semantic_v52 as v52
import terms_v53 as T
from chart_v53 import ChartSession, ChartError, VIEW_OPS, OPS, render_svg, MIN_WIDTH, MAX_WIDTH
from qualification_v52 import evaluate as evaluate_v52
from semantic_v52 import ProtocolError, ModelError, GATES, _excerpt, _meta

PROTOCOL = 'tradinglab-v53'
FRAMES = (5, 15, 60, 1440, 10080)
MAX_ROUNDS = 4
MAX_OPS_PER_CALL = 4
OP_BUDGET = 12
MAX_REPAIRS = 1
GATE_KEYS = ('state', 'rules', 'evidence', 'reason', 'reason_ar')
CANDLE_RULES = ['candle.sell', 'candle.prominent_buy', 'candle.gap_up_sell', 'candle.gap_down_buy']

REPAIRABLE = v52.REPAIRABLE | {'INVALID_CHART_ACTION', 'UNKNOWN_CHART_OP', 'INVALID_CHART_ARGS', 'INVALID_ZOOM', 'INVALID_PAN',
                               'UNKNOWN_CANDLE', 'EMPTY_FRAME', 'REPEATED_VIEW', 'OP_BUDGET_EXCEEDED',
                               'MISSING_REASON_AR', 'REASON_AR_NOT_ARABIC', 'MISSING_TEACHER_TERM'}

_EX_GATE = lambda st, rules, evid, reason, ar: {'state': st, 'rules': rules, 'evidence': evid, 'reason': reason, 'reason_ar': ar}
CONCLUDE_EXAMPLE = {'action': 'conclude', 'gates': {
    'zone': _EX_GATE('UNKNOWN', ['zone.buyer', 'zone.prior_low'], ['zc1', 'frame_1440:1762266600000'],
                     'Price is back at a prior daily low, a buyer zone, but no positivity has formed there yet.',
                     'السعر الآن عاد إلى قاع سابق على اليومي، وهذا من مناطق صناع السوق لصالح الشراء. لكن لاحظ، إلى الآن ما عندنا تحقق إيجابية ولا انتفاء سلبية، فما نقدر نقول إن المشتري دافع عن المنطقة.'),
    'obstruction': _EX_GATE('UNKNOWN', ['zone.prior_high'], ['ob1'],
                            'Nearest opposing high ob1 is 0.3% above the reference and price has not closed above it.',
                            'فوقنا قمة سابقة قريبة جدا، أعلى المرجع بـ 0.3% بس، والسعر ما أغلق أعلاها إلى الآن. هذا عائق قريب.'),
    'volume': _EX_GATE('UNKNOWN', ['volume.definition'], ['vol1'],
                       'The signal candle has the highest volume of the last 20, but IEX is single-venue and there is no expert label.',
                       'بار الإشارة كميته الأعلى بين آخر عشرين بار، لكن هل هو بار كميات عالية جدا؟ هذا يُحكم عليه بالعين، والكميات هنا من منصة وحدة، فما أعتمد عليه.'),
    'entry': _EX_GATE('UNKNOWN', ['method.entry'], ['pattern', 'deterministic_gates'],
                      'Zone, obstruction and volume are unresolved, so there is no completed setup.',
                      'إذن المنطقة ما تأكدت، والقمة السابقة قريبة، والكميات غير محسومة. فلا دخول إلا باكتمال نموذج داعم للصعود، وهذا ما اكتمل.')}}

SYSTEM = f'''You are a research investigator for one trading-pattern case. You are not a broker and you never place or recommend orders.
The rules supplied are a normalized, unvalidated interpretation of Abu Abdullah's Arabic course; cite them by id. Use only the supplied closed-candle evidence. Do not invent volume thresholds; IEX volume is single-venue, not consolidated. Look for contrary evidence. Never assume a direction the evidence does not establish.

You work the chart yourself. evidence.chart.current is the view you are looking at: one timeframe, its last closed candles, each with close-to-close change % and the candle classes the deterministic code found (legend in evidence.chart.legend_ar). Nothing after the cutoff exists.

Reply with exactly ONE JSON object and nothing else. state.allowed_actions lists the only actions you may use now.

Action "chart" - up to state.max_ops_this_call operations, applied in order. Exactly the keys "action" and "ops":
{json.dumps({'action': 'chart', 'ops': [{'op': 'set_timeframe', 'frame': 1440}, {'op': 'zoom', 'to': 'out'}, {'op': 'volume_profile'}]})}
Operations (exact keys):
- {{"op":"set_timeframe","frame":F}} with F in state.available_frames (5, 15, 60, 1440 daily, 10080 weekly); keeps the same moment in view
- {{"op":"zoom","to":"in"}} halves the number of candles, "out" doubles it, or an integer {MIN_WIDTH}..{MAX_WIDTH}
- {{"op":"pan","direction":"left","bars":N}} or "right" (stops at the last closed candle), or {{"op":"pan","to_t":T}} to put candle T at the right edge
- {{"op":"inspect_candle","frame":F,"t":T}} one candle's OHLCV, change %, classes with sources, Arabic label and volume rank
- {{"op":"volume_profile"}} volume ranks in the current view (description only, never a high-volume label)
- {{"op":"render"}} archive an image of the current view
The view after your operations becomes the new evidence.chart.current. A viewport (timeframe, width, right edge) you have already seen is an error.

Action "expand" - next page of a truncated list in state.expandable: {json.dumps({'action': 'expand', 'section': 'obstruction.references'})}

Action "conclude" - exactly the keys "action" and "gates". "gates" has exactly zone, obstruction, volume, entry; each gate has exactly state, rules, evidence, reason, reason_ar:
- state: "SUPPORTED", "REJECTED" or "UNKNOWN" (your hypothesis only; it authorizes nothing)
- rules: non-empty list of rule ids from rules.items
- evidence: non-empty list of citable ids: section ids, zc*/ob* items, view ids (view1, view2, and so on), candle ids frame_<F>:<t> from any view you saw, vol* profiles
- reason: English, at most 3000 characters
- reason_ar: the same explanation in Arabic, said the way Abu Abdullah explains over a live chart in his lessons, not formal written Arabic. Point at what you mean (هذه الشمعة، هنا، عند هذه القمة، لاحظ). Say what price did (صعد السعر وعاد لها، أغلق أعلاها، كسر قاعها), then who is behind it (مشتري قوي، بائع قوي، مشتري متعلق), then plainly what is still missing and what that means (لا يعطينا دخولا مباشرا، فلا دخول إلا باكتمال نموذج داعم للصعود). Short sentences, his connectors (إذن، الآن، لاحظ). No bookish phrasing such as «لم يثبت تحقق» or «الأدلة المتاحة». At most 3000 characters.
  For EVERY rule id you cite, reason_ar must contain that rule's term word for word: either its "term" in rules.items or one of the spoken forms he uses, listed in rules.spoken_terms (for example pattern.engulf_bear -> «شمعة ابتلاعية سلبية», volume.definition -> «بار كميات» or «شمعة كميات», method.entry -> «نموذج داعم للصعود»). Call a candle «شمعة بيعية» or «شمعة شرائية» only if you cite a candle whose classes say so. Timeframes as he says them: {json.dumps(T.TIMEFRAME_SPOKEN, ensure_ascii=False)}.
Complete example:
{json.dumps(CONCLUDE_EXAMPLE, ensure_ascii=False)}

If state.repair is present, your previous reply violated this contract; it gives the exact error. Reply again with a corrected object. You get one repair only.
When state.must_conclude is true you must conclude; UNKNOWN with a specific reason is a valid conclusion.'''


def load_style_guide(path=None):
    """Optional PRIVATE style guide (his own words from the lesson transcripts). Never committed: the repository is public.
    Path from TRADINGLAB_STYLE_GUIDE. Returns None when unset."""
    path = path or os.environ.get('TRADINGLAB_STYLE_GUIDE')
    if not path:
        return None
    g = json.loads(open(path, encoding='utf-8').read())
    if g.get('schema') != 'tradinglab-style-guide-v1' or not isinstance(g.get('examples'), list):
        raise ValueError('not a tradinglab-style-guide-v1 file')
    return g


def system_prompt(style=None):
    """SYSTEM plus, when a style guide is given, his voice rules and short passages from his lessons."""
    if not style:
        return SYSTEM
    ex = '\n'.join(f'- ({e["lesson"]}, {e["shows"]}) {e["text"]}' for e in style['examples'])
    return (SYSTEM + '\n\nHow Abu Abdullah talks (from his lesson transcripts). Match this voice in reason_ar; do not copy these passages, '
            'and do not use any of their facts as evidence for this case:\n' + '\n'.join('- ' + v for v in style.get('voice', []))
            + '\nHis phrases: ' + '، '.join(style.get('phrases', [])) + '\nPassages:\n' + ex)


def validate_conclusion(answer, citable, supplied_rules, candle_classes):
    """V5.2 contract plus reason_ar and the teacher's terms. Returns (gates, warnings) or raises ProtocolError."""
    if isinstance(answer, dict) and isinstance(answer.get('gates'), dict) and set(answer['gates']) == set(GATES):
        for name in GATES:
            item = answer['gates'][name]
            if isinstance(item, dict) and set(item) != set(GATE_KEYS):
                missing = sorted(set(GATE_KEYS) - set(item)); extra = sorted(set(item) - set(GATE_KEYS))
                code = 'MISSING_REASON_AR' if missing == ['reason_ar'] and not extra else 'INVALID_GATE_KEYS'
                raise ProtocolError(code, f'gate {name} must have exactly {list(GATE_KEYS)}; missing {missing}, extra {extra}', gate=name)
        stripped = {'action': answer.get('action'), 'gates': {k: {f: v for f, v in g.items() if f != 'reason_ar'} for k, g in answer['gates'].items()}}
        stripped.update({k: v for k, v in answer.items() if k not in ('action', 'gates')})  # keep extras so V5.2 rejects them
    else:
        stripped = answer
    _, warnings = v52.validate_conclusion(stripped, citable, supplied_rules)
    g = answer['gates']
    for name in GATES:
        ar = g[name]['reason_ar']
        if not isinstance(ar, str) or not ar.strip() or len(ar) > 3000:
            raise ProtocolError('MISSING_REASON_AR', f'gate {name} reason_ar must be a non-empty Arabic string of at most 3000 characters', gate=name)
        if T.arabic_ratio(ar) < 0.6:
            raise ProtocolError('REASON_AR_NOT_ARABIC', f'gate {name} reason_ar must be written in Arabic (Latin letters only for tickers and ids)', gate=name)
    # every missing term in every gate, in one error, so the single repair can fix them all
    missing = {name: [r for r in g[name]['rules'] if not any(T.contains_term(g[name]['reason_ar'], t) for t in T.accepted_terms(r))] for name in GATES}
    missing = {k: v for k, v in missing.items() if v}
    if missing:
        parts = [f'gate {name}: ' + '; '.join(f'{r} -> ' + ' or '.join(f'«{t}»' for t in T.accepted_terms(r)) for r in rs) for name, rs in missing.items()]
        raise ProtocolError('MISSING_TEACHER_TERM', 'reason_ar must use the teacher\'s term for each cited rule (or remove the rule from that gate). Missing: '
                            + ' | '.join(parts), missing=missing)
    for name in GATES:
        ar = g[name]['reason_ar']
        cited_classes = set()
        for ref in g[name]['evidence']:
            cited_classes |= set(candle_classes.get(ref, ()))
        for code in ('selling', 'buying'):
            if T.contains_term(ar, T.CANDLE_CLASSES[code][0]) and code not in cited_classes:
                warnings.append({'code': 'CLASS_CLAIM_UNCITED', 'gate': name, 'term': T.CANDLE_CLASSES[code][0],
                                 'detail': 'term used but no cited candle carries this class'})
    return g, warnings


class Case:
    """Investigation state for one candidate: V5.2 evidence plus a chart session."""

    def __init__(self, p, c, initial):
        self.p = p; self.c = c; self.initial = initial; self.side = initial.get('side')
        self.rule_ids = ev.relevant_rule_ids(c, self.side)
        self.rule_ids += [r for r in CANDLE_RULES if r not in self.rule_ids]
        self.rules = ev.compact_rules(self.rule_ids)
        self.rules['spoken_terms'] = {r: [t for t, _, _ in T.SPOKEN[r]] for r in self.rule_ids if r in T.SPOKEN}
        self.sections, self.catalogue = ev.build(initial, c)
        self.pages = {k: 1 for k in self.catalogue}
        self.chart = ChartSession(p, c['frame']); self.available = self.chart.available
        self.views = {}; self.current = None; self.inspections = []; self.profiles = []; self.renders = {}
        self.candle_classes = {}; self.ops_used = 0; self.history = []; self.round = 0
        self._register_view()

    def _register_view(self):
        v = self.chart.view(); vid = f'view{len(self.views) + 1}'; v['id'] = vid
        self.views[vid] = v; self.current = vid; self.chart.view_keys.add(self.chart.key())
        for row in v['rows']:
            self.candle_classes[f'frame_{v["frame"]}:{row[0]}'] = row[7]
        return vid

    def citable(self):
        ids = ev.item_ids(self.sections) | {'initial'} | set(self.views) | set(self.candle_classes)
        ids |= {x['id'] for x in self.inspections} | {x['id'] for x in self.profiles}
        return ids

    def expandable(self):
        return {k: self.sections[k]['omitted'] for k in self.catalogue if self.sections[k]['omitted'] > 0}

    def ops_left(self):
        return OP_BUDGET - self.ops_used

    def must_conclude(self):
        return self.round >= MAX_ROUNDS

    def allowed_actions(self):
        if self.must_conclude():
            return ['conclude']
        return (['chart'] if self.ops_left() > 0 else []) + (['expand'] if self.expandable() else []) + ['conclude']

    def payload(self, repair=None):
        cur = self.views[self.current]
        summary = [{'id': k, 'frame': v['frame'], 'width': v['width'], 'shown': v['shown'],
                    'first_t': v['rows'][0][0] if v['rows'] else None, 'last_t': v['rows'][-1][0] if v['rows'] else None}
                   for k, v in self.views.items() if k != self.current]
        state = {'round': self.round, 'max_rounds': MAX_ROUNDS, 'must_conclude': self.must_conclude(), 'allowed_actions': self.allowed_actions(),
                 'ops_remaining': self.ops_left(), 'max_ops_this_call': min(MAX_OPS_PER_CALL, self.ops_left()) if 'chart' in self.allowed_actions() else 0,
                 'available_frames': list(self.available), 'current_view': self.current, 'views_seen': len(self.views),
                 'expandable': self.expandable() if not self.must_conclude() else {}, 'history': self.history,
                 'citable_evidence': sorted(k for k in self.citable() if ':' not in k) + ['frame_<F>:<t> for any candle in a view you saw'],
                 'reason_ar_required': 'each gate needs reason_ar using the teacher term of every cited rule', 'repair': repair}
        chart = {'current': cur, 'previous_views': summary, 'legend_ar': T.class_terms(), 'timeframes_ar': T.TIMEFRAME_AR,
                 'volume_note_ar': T.VOLUME_NOTE_AR, 'inspections': self.inspections, 'volume_profiles': self.profiles}
        return {'protocol': PROTOCOL, 'case': {'symbol': self.p.symbol, 'cutoff': self.p.cutoff, 'candidate': self.c,
                                                'side': self.side, 'side_basis': self.initial.get('side_basis')},
                'state': state, 'rules': copy.deepcopy(self.rules), 'evidence': copy.deepcopy(dict(self.sections, chart=chart))}

    def apply(self, ans):
        if not isinstance(ans, dict):
            raise ProtocolError('NOT_JSON_OBJECT', 'reply must be a JSON object')
        action = ans.get('action')
        if action not in ('chart', 'expand', 'conclude'):
            raise ProtocolError('UNKNOWN_ACTION', f'action {action!r} is not one of chart, expand, conclude')
        if action not in self.allowed_actions():
            raise ProtocolError('ACTION_NOT_ALLOWED', f'action {action!r} not allowed now; allowed_actions={self.allowed_actions()}')
        if action == 'expand':
            if set(ans) != {'action', 'section'} or not isinstance(ans['section'], str) or ans['section'] not in self.expandable():
                raise ProtocolError('INVALID_EXPAND', f'expand must be {{"action":"expand","section":<one of {sorted(self.expandable())}>}}; got {_excerpt(ans, 200)}')
            k = ans['section']; self.pages[k] += 1; n = self.pages[k] * ev.PAGE
            self.sections[k]['items'] = self.catalogue[k][:n]; self.sections[k]['omitted'] = max(0, len(self.catalogue[k]) - n)
            return f'{k} now lists {min(n, len(self.catalogue[k]))} of {len(self.catalogue[k])} items'
        ops = ans.get('ops')
        if set(ans) != {'action', 'ops'} or not isinstance(ops, list) or not ops:
            raise ProtocolError('INVALID_CHART_ACTION', f'chart must be {{"action":"chart","ops":[...]}} with 1..{MAX_OPS_PER_CALL} ops; got {_excerpt(ans, 200)}')
        limit = min(MAX_OPS_PER_CALL, self.ops_left())
        if len(ops) > limit:
            raise ProtocolError('OP_BUDGET_EXCEEDED', f'{len(ops)} ops sent; at most {limit} allowed now (ops_remaining={self.ops_left()})')
        snap = self.chart.snapshot(); n_insp = len(self.inspections); n_prof = len(self.profiles); renders = dict(self.renders)
        results = []; moved = False
        try:
            for op in ops:
                r = self.chart.apply(op)
                name = op['op']
                if name in VIEW_OPS:
                    moved = True
                elif name == 'inspect_candle':
                    self.inspections.append(r); self.candle_classes[r['id']] = r['classes']; r = {'inspected': r['id'], 'label_ar': r['label_ar']}
                elif name == 'volume_profile':
                    r = dict(r, id=f'vol{len(self.profiles) + 1}'); self.profiles.append(r)
                    for row in r['top']:
                        self.candle_classes.setdefault(row['id'], [])
                    r = {'volume_profile': r['id']}
                elif name == 'render':
                    rid = f'render{len(self.renders) + 1}'; self.renders[rid] = render_svg(self.chart.view(), self.p.symbol); r = {'render': rid}
                results.append(dict({'op': name}, **(r or {})))
            if moved:
                if self.chart.key() in self.chart.view_keys:
                    f, w, t = self.chart.key()
                    raise ChartError('REPEATED_VIEW', f'viewport (frame {f}, width {w}, right edge {t}) was already shown; '
                                     f'views seen: {[k for k in self.views]}. Choose a different timeframe, zoom or pan, or conclude')
        except ChartError as e:
            self.chart.restore(snap); del self.inspections[n_insp:]; del self.profiles[n_prof:]; self.renders = renders
            raise ProtocolError(e.code, e.message) from None
        self.ops_used += len(ops)
        if moved:
            vid = self._register_view(); results.append({'view': vid, 'frame': self.views[vid]['frame'], 'shown': self.views[vid]['shown']})
        return results


def investigate(p, c, ask, initial_fn=evaluate_v52, system=None):
    """Run one bounded case. ``ask(payload) -> dict`` is the model (or a mock)."""
    if not c:
        return {'status': 'no_candidate', 'approved_for_trading': False}
    initial = initial_fn(p, c); case = Case(p, c, initial)
    trace = []; diagnostics = []; repairs = 0; calls = 0; repeats = 0
    result = {'protocol': PROTOCOL, 'candidate': c, 'cutoff': p.cutoff, 'side': case.side, 'side_basis': initial.get('side_basis'),
              'rule_ids_supplied': case.rule_ids, 'evidence_archive_sha256': digest(initial), 'approved_for_trading': False}

    def finish(**kw):
        return dict(result, diagnostics=diagnostics, trace=trace, metrics=_metrics(case, calls, repairs, repeats, trace),
                    evidence_ids=sorted(case.sections), views=case.views, inspections=case.inspections, volume_profiles=case.profiles,
                    renders=case.renders, evidence_archive={'initial_sha256': digest(initial), 'sections': copy.deepcopy(case.sections),
                                                            'catalogue': copy.deepcopy(case.catalogue)}, **kw)

    def fail(code, message, stage, **detail):
        diagnostics.append(dict(code=code, message=message, stage=stage, round=case.round, call=calls, **detail))
        return finish(status='failed_closed', error={'code': code, 'message': message})

    case.round = 1; repair = None
    while True:
        payload = case.payload(repair)
        try:
            calls += 1; ans = ask(payload)
        except ProtocolError as e:
            ans = None; err = e
        except Exception as e:  # transport / budget / incomplete: never repaired
            return fail(getattr(e, 'code', None) or 'MODEL_CALL_FAILED', f'{type(e).__name__}: {e}', 'model_call', meta=_meta(ask))
        else:
            err = None
        trace.append({'round': case.round, 'call': calls, 'request_bytes': len(json.dumps(payload, ensure_ascii=False).encode()) + len((system or SYSTEM).encode()),
                      'repair': repair is not None, 'response': ans, 'meta': _meta(ask)})
        try:
            if err:
                raise err
            if isinstance(ans, dict) and ans.get('action') == 'conclude' and 'conclude' in case.allowed_actions():
                gates, warnings = validate_conclusion(ans, case.citable(), set(case.rule_ids), case.candle_classes)
                case.history.append({'round': case.round, 'action': 'conclude', 'result': 'accepted'})
                return finish(status='proposal', proposal=gates, warnings=warnings, reference_validation='passed',
                              terminology_validation='passed', semantic_validation='pending_independent_review')
            res = case.apply(ans)
        except ProtocolError as e:
            repeats += e.code == 'REPEATED_VIEW'
            diagnostics.append({'code': e.code, 'message': e.message, 'stage': 'validate', 'round': case.round, 'call': calls,
                                'response_excerpt': _excerpt(ans), 'meta': _meta(ask), **({'detail': e.detail} if e.detail else {})})
            if e.code in REPAIRABLE and repairs < MAX_REPAIRS:
                repairs += 1
                repair = {'error_code': e.code, 'error': e.message, 'your_previous_reply_keys': sorted(ans) if isinstance(ans, dict) else None,
                          'repairs_remaining_after_this': MAX_REPAIRS - repairs}
                continue
            return fail('REPAIR_EXHAUSTED' if repairs else e.code, f'{e.code}: {e.message}', 'validate')
        except RuntimeError as e:
            return fail(str(e), 'platform returned a candle ending after the cutoff', 'chart')
        case.history.append({'round': case.round, 'action': ans if ans.get('action') != 'chart' else {'action': 'chart', 'ops': ans['ops']}, 'result': res})
        repair = None; case.round += 1


def _metrics(case, calls, repairs, repeats, trace):
    ops = [op['op'] for h in case.history if isinstance(h.get('action'), dict) and h['action'].get('action') == 'chart' for op in h['action']['ops']]
    return {'calls': calls, 'repairs': repairs, 'rounds_used': case.round, 'ops_used': case.ops_used, 'op_counts': {o: ops.count(o) for o in OPS if o in ops},
            'views': [(v['frame'], v['width'], v['shown']) for v in case.views.values()], 'frames_viewed': sorted({v['frame'] for v in case.views.values()}),
            'repeated_views_blocked': repeats, 'request_bytes': [t['request_bytes'] for t in trace],
            'rules_supplied': len(case.rule_ids), 'rules_in_registry': len(ev.REGISTRY)}


class DeepSeekV53(v52.DeepSeekV52):
    """Same ceilings as V5.2 (checked before any network call); V5.3 system prompt. Never constructed by tests."""

    def __init__(self, *args, system=SYSTEM, **kwargs):
        super().__init__(*args, **kwargs); self.system = system

    def __call__(self, payload):
        self.last_meta = None
        body = json.dumps({'model': self.model, 'thinking': {'type': 'disabled'}, 'max_tokens': self.max_tokens,
                           'response_format': {'type': 'json_object'},
                           'messages': [{'role': 'system', 'content': self.system}, {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]},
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
        except Exception as e:
            raise ModelError('TRANSPORT', f'{type(e).__name__}: {str(e)[:300]}') from None
        c = response['choices'][0]; usage = response.get('usage', {}); self.usage.append(usage)
        self.last_meta = {'finish_reason': c.get('finish_reason'), 'usage': usage, 'request_bytes': len(body),
                          'latency_s': round(time.monotonic() - t0, 3), 'model': response.get('model')}
        if c.get('finish_reason') != 'stop':
            raise ModelError('MODEL_INCOMPLETE', f'finish_reason={c.get("finish_reason")!r}')
        content = c['message'].get('content') or ''
        try:
            return json.loads(content)
        except ValueError:
            raise ProtocolError('NOT_JSON_OBJECT', f'reply is not valid JSON: {content[:200]!r}') from None
