"""Claude as the workstation's reasoning agent. Paper only; never approves; no real money.

How it works
------------
For each closed 5-minute bar of the owner's replay this client:
  1. reads ONLY what the server has revealed (closed bars up to the replay cutoff,
     the paper portfolio, prior observations),
  2. asks Claude, through the Claude Code CLI in headless mode (``claude -p``) with
     every tool disabled, no MCP servers, no settings and an empty working directory,
     to read the four timeframes the way Abu Abdullah does,
  3. turns Claude's structured answer into workstation actions:
       * one ``analysis`` per symbol (Arabic note, decision, chart levels),
       * at most one ``paper_intent`` whose PTDP v1.0 report is built by
         ``runtime/ptdp_builder.py`` from Claude's plan and then checked by the same
         ``ptdp.Gate`` as any other report (no shortcut),
       * at most one ``agent_exit`` for an open paper position (risk reducing only),
  4. marks the bar finished (``agent_done``) so the owner's Play button can advance.

The model cannot read files, run commands, browse, or see future bars: it only gets
the JSON on stdin. It cannot approve: approval needs the owner token, which this
process never receives.

Cost: the CLI runs under whatever Claude login the machine has. With a Claude
subscription login there is no per-call bill; with ANTHROPIC_API_KEY the calls are
billed. By default this client REMOVES ANTHROPIC_API_KEY from the child environment
so a subscription login is used; ``--allow-api-key`` keeps it (paid, owner approval
needed). ``--max-calls`` and ``--max-usd`` always cap the run.
"""
from __future__ import annotations

import argparse, json, os, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
sys.path.insert(0, str(ROOT / 'terminal'))

import terms_v53 as T  # noqa: E402
from evidence_v52 import RULE_BY_ID  # noqa: E402
from ptdp_builder import build_long_report  # noqa: E402
from portfolio import COSTS, FX, iso  # noqa: E402

AGENT_VERSION = 'claude-pilot-1'
FRAMES = (1440, 60, 15, 5)
BARS = {1440: 60, 60: 50, 15: 48, 5: 60}
WEIGHTS = ('zone', 'golden_rule', 'pattern', 'confluence', 'volume_liquidity', 'risk_reward', 'opposing_evidence')
ZONE_RULES = sorted(r for r in RULE_BY_ID if r.startswith('zone.'))
TRIGGER_RULES = sorted(r for r in RULE_BY_ID if r.startswith(('pattern.', 'volume.', 'candle.')))
MAX_ASSET_PRICE_FRACTION = 0.98  # no leverage: the order must fit the paper cash


# ---------------------------------------------------------------- prompt
def _style_guide():
    """Private voice guide (never committed; the repository is public)."""
    p = os.environ.get('TRADINGLAB_STYLE_GUIDE')
    if p and Path(p).is_file():
        try:
            g = json.loads(Path(p).read_text(encoding='utf8'))
            return {'voice': g.get('voice', []), 'phrases': g.get('phrases', []), 'examples': g.get('examples', [])[:12]}
        except (OSError, ValueError):
            return None
    return None


def system_prompt():
    rules = json.loads((ROOT / 'runtime/COURSE_RULE_REGISTRY_V08.json').read_text(encoding='utf8'))['rules']
    compact_rules = [{k: r.get(k) for k in ('id', 'term', 'kind', 'condition', 'qualification')} for r in rules]
    cvr = (ROOT / 'docs/CANDLES_VOLUME_RULES.md').read_text(encoding='utf8')
    spoken = {rid: [t for t, _, _ in forms] for rid, forms in T.SPOKEN.items()}
    style = _style_guide()
    parts = [
        "You are the TradingLab research trader working a PAPER replay for the owner. No real money exists here.",
        "You trade Abu Abdullah's method only: find a market-maker zone (مناطق صناع السوق) on the higher timeframe "
        "(daily, and the 60m for context), wait for price to come back into it, and only then look for a completed intraday "
        "pattern (نموذج داعم للصعود) on the 15m or 5m inside that zone. The golden rule: an entry needs تحقق إيجابية "
        "or انتفاء سلبية, confirmed by a CLOSE. No pattern inside a zone = no trade. Volume and the candle "
        "definitions are in the rules document below. Change % is close-to-close.",
        "What you see: for each symbol, closed bars only, as rows [bar_end_utc_ms, open, high, low, close, volume] for the "
        "daily (1440), 60m, 15m and 5m frames, oldest first. The last 5m row is the bar that just closed; the replay clock "
        "(cutoff) equals its bar_end. Nothing after the cutoff exists for you. Never guess what comes next.",
        "Paper account rules (TradingLab engineering, not the teacher's): long only, USD, one position at a time, "
        "entry = market at the NEXT 5m open (the plan uses the last 5m close as the planned price), stop below the pattern "
        "low (أدنى نقطة بينهما وقف الخسارة), stop distance at most 3% of the entry (teacher's limit), the account risks at most "
        "1% of equity per trade (the software sizes the quantity), costs = 0.1% slippage per side + $0.02 minimum fee, "
        "one target, full exit at the target. The target must be below any seller zone (منطقة بائع) you can see. "
        "Net reward/risk after costs should be at least 1.5. A 5% drawdown halts the session.",
        "Be selective. Most bars deserve 'wait'. Propose a trade only when location, the golden rule and a completed "
        "pattern are all present on closed bars, and say plainly what is missing otherwise (next_condition_ar).",
        "If the portfolio holds a position, review it on every bar: hold, or exit at the next open if the method says the "
        "seller took control (e.g. شمعة بيعية, ابتلاعية سلبية, a close below a volume candle) before the stop is reached. "
        "Stops and targets are executed by the software; you never move a stop further away.",
        "Write every Arabic field the way Abu Abdullah talks over a live chart: spoken, short sentences, point at the bar "
        "(هذه الشمعة، هنا، لاحظ), say what price did and who is behind it (مشتري قوي، بائع قوي), use his exact terms from the "
        "registry and the spoken forms below. Do not write bookish report Arabic. Numbers and times stay as digits.",
        "Every level you draw must equal the open, high, low or close of a bar you were shown (give that bar's bar_end); "
        "otherwise the workstation discards it. Every pattern bar you cite must be a shown bar. Do not invent evidence.",
        "Scores in the assessment are 0-100 research ratings of the evidence, not probabilities. You have no calibrated "
        "success probability; never state one.",
        "Course rule registry (cite these ids; the Arabic term must be used when you name a rule):\n"
        + json.dumps(compact_rules, ensure_ascii=False, separators=(',', ':')),
        "Spoken forms he actually uses (from the lesson transcripts):\n" + json.dumps(spoken, ensure_ascii=False, separators=(',', ':')),
        "Candles & volume rules document (the course, with sources):\n" + cvr,
    ]
    if style:
        parts.append("Voice guide (private):\n" + json.dumps(style, ensure_ascii=False, separators=(',', ':')))
    return '\n\n'.join(parts)


def output_schema(symbols):
    level = {'type': 'object', 'additionalProperties': False,
             'required': ['frame', 'price', 'bar_end', 'kind', 'reason_ar'],
             'properties': {'frame': {'type': 'integer', 'enum': list(FRAMES)}, 'price': {'type': 'number'},
                            'bar_end': {'type': 'integer'}, 'kind': {'type': 'string', 'enum': ['support', 'resistance', 'trigger', 'invalidation']},
                            'reason_ar': {'type': 'string'}}}
    comp = {'type': 'object', 'additionalProperties': False, 'required': ['score', 'reason_ar', 'evidence_ref'],
            'properties': {'score': {'type': 'number', 'minimum': 0, 'maximum': 100}, 'reason_ar': {'type': 'string'},
                           'evidence_ref': {'type': 'string'}}}
    zone = {'type': 'object', 'additionalProperties': False, 'required': ['lo', 'hi', 'rule_id', 'type_ar', 'timeframe', 'formed'],
            'properties': {'lo': {'type': 'number'}, 'hi': {'type': 'number'}, 'rule_id': {'type': 'string', 'enum': ZONE_RULES},
                           'type_ar': {'type': 'string'}, 'timeframe': {'type': 'string', 'enum': ['يومي', 'ساعة']},
                           'formed': {'type': 'string', 'description': 'bar_end ms of the bar that formed the zone, as text'}}}
    proposal = {
        'type': 'object', 'additionalProperties': False,
        'required': ['symbol', 'zone', 'trigger', 'stop', 'target', 'trend_ar', 'why_here_ar', 'target_rationale_ar',
                     'seller_zone', 'opposing', 'assessment'],
        'properties': {
            'symbol': {'type': 'string', 'enum': symbols},
            'zone': zone,
            'trigger': {'type': 'object', 'additionalProperties': False,
                        'required': ['rule_id', 'tf', 'bar_end', 'level', 'candle_ends', 'volume_ar', 'detail_ar'],
                        'properties': {'rule_id': {'type': 'string', 'enum': TRIGGER_RULES}, 'tf': {'type': 'integer', 'enum': [5, 15]},
                                       'bar_end': {'type': 'integer'}, 'level': {'type': 'number'},
                                       'candle_ends': {'type': 'array', 'items': {'type': 'integer'}, 'minItems': 1, 'maxItems': 6},
                                       'volume_ar': {'type': 'string'}, 'detail_ar': {'type': 'string'}}},
            'stop': {'type': 'number'}, 'target': {'type': 'number'},
            'trend_ar': {'type': 'string'}, 'why_here_ar': {'type': 'string'}, 'target_rationale_ar': {'type': 'string'},
            'seller_zone': {'anyOf': [{'type': 'null'}, {'type': 'object', 'additionalProperties': False, 'required': ['lo', 'hi', 'type_ar'],
                                                          'properties': {'lo': {'type': 'number'}, 'hi': {'type': 'number'}, 'type_ar': {'type': 'string'}}}]},
            'opposing': {'type': 'array', 'maxItems': 6, 'items': {'type': 'object', 'additionalProperties': False,
                                                                     'required': ['factor_ar', 'why_not_blocking_ar'],
                                                                     'properties': {'factor_ar': {'type': 'string'}, 'why_not_blocking_ar': {'type': 'string'}}}},
            'assessment': {'type': 'object', 'additionalProperties': False, 'required': list(WEIGHTS), 'properties': {k: comp for k in WEIGHTS}},
        }}
    return {
        'type': 'object', 'additionalProperties': False, 'required': ['symbols', 'proposal', 'position'],
        'properties': {
            'symbols': {'type': 'array', 'items': {
                'type': 'object', 'additionalProperties': False,
                'required': ['symbol', 'decision', 'note_ar', 'next_condition_ar', 'levels'],
                'properties': {'symbol': {'type': 'string', 'enum': symbols},
                               'decision': {'type': 'string', 'enum': ['wait', 'reject', 'candidate']},
                               'note_ar': {'type': 'string'}, 'next_condition_ar': {'type': 'string'},
                               'levels': {'type': 'array', 'maxItems': 8, 'items': level}}}},
            'proposal': {'anyOf': [{'type': 'null'}, proposal]},
            'position': {'anyOf': [{'type': 'null'}, {'type': 'object', 'additionalProperties': False,
                                                       'required': ['symbol', 'action', 'reason_ar'],
                                                       'properties': {'symbol': {'type': 'string'}, 'action': {'type': 'string', 'enum': ['hold', 'exit_next_open']},
                                                                      'reason_ar': {'type': 'string'}}}]},
        }}


def compact_frame(chart):
    return [[b['end'], b['o'], b['h'], b['l'], b['c'], b['v']] for b in chart['bars']]


def user_message(cut, observations, portfolio, prior):
    return json.dumps({
        'cutoff_utc_ms': cut, 'cutoff_iso': iso(cut),
        'portfolio_usd': {k: portfolio.get(k) for k in ('cash', 'equity', 'drawdown', 'halted', 'pending')}
                         | {'positions': [{k: p.get(k) for k in ('symbol', 'qty', 'entry', 'stop', 'target', 'entry_at', 'current_price', 'current_pnl')}
                                          for p in portfolio.get('positions', [])]},
        'prior_observations': {s: {k: o.get(k) for k in ('cutoff', 'decision', 'note', 'next_condition_ar')} for s, o in prior.items()},
        'symbols': {o['symbol']: {str(c['frame']): compact_frame(c) for c in o['frames']} for o in observations},
    }, ensure_ascii=False, separators=(',', ':'))


# ---------------------------------------------------------------- model call
class ModelError(RuntimeError):
    def __init__(self, code, detail=''):
        super().__init__(f'{code}: {detail}'); self.code = code


def call_claude(system, user, schema, model, timeout, allow_api_key, max_usd_call):
    exe = shutil.which('claude')
    if not exe:
        raise ModelError('missing_key', 'Claude Code CLI not found on PATH')
    env = {k: v for k, v in os.environ.items() if k in ('PATH', 'HOME', 'USER', 'LOGNAME', 'LANG', 'LC_ALL', 'TMPDIR', 'SHELL',
                                                        'CLAUDE_CONFIG_DIR', 'XDG_CONFIG_HOME')}
    if allow_api_key and os.environ.get('ANTHROPIC_API_KEY'):
        env['ANTHROPIC_API_KEY'] = os.environ['ANTHROPIC_API_KEY']
    with tempfile.TemporaryDirectory(prefix='tl_agent_') as empty:  # no files for the model to see
        cmd = [exe, '-p', '--output-format', 'json', '--tools', '', '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}',
               '--setting-sources', '', '--no-session-persistence', '--model', model,
               '--system-prompt', system, '--json-schema', json.dumps(schema)]
        if max_usd_call:
            cmd += ['--max-budget-usd', str(max_usd_call)]
        try:
            r = subprocess.run(cmd, input=user, text=True, capture_output=True, timeout=timeout, cwd=empty, env=env)
        except subprocess.TimeoutExpired:
            raise ModelError('network', 'timeout')
    try:
        out = json.loads(r.stdout)
    except ValueError:
        err = (r.stderr or r.stdout or '')[-400:]
        raise ModelError('authentication' if 'login' in err.lower() or 'auth' in err.lower() else 'provider_error', err)
    if out.get('is_error') or out.get('subtype') != 'success':
        raise ModelError('rate_limit' if 'limit' in str(out.get('result', '')).lower() else 'provider_error', str(out.get('result', ''))[:400])
    result = out.get('structured_output')
    if not isinstance(result, dict):
        try:
            result = json.loads(out.get('result') or '')
        except ValueError:
            raise ModelError('invalid_response', 'no structured output')
    return result, out


# ---------------------------------------------------------------- translation into workstation actions
def _bar_index(frames):
    """{(frame, bar_end): bar} for every revealed bar sent to the model."""
    return {(c['frame'], b['end']): b for c in frames for b in c['bars']}


def _plan_errors(p, frames, last, cut):
    errs = []
    idx = _bar_index(frames)
    price = last['c']
    if not p['stop'] < price < p['target']:
        errs.append('stop < entry < target is required')
    elif (price - p['stop']) / price > 0.03:
        errs.append('stop wider than 3% of the entry')
    elif (p['target'] - price) < 1.5 * (price - p['stop']):
        errs.append('reward/risk below 1.5 before costs')
    tr = p['trigger']
    if tr['bar_end'] > cut or (tr['tf'], tr['bar_end']) not in idx:
        errs.append('trigger bar was not a revealed bar')
    for e in tr['candle_ends']:
        if e > cut or (tr['tf'], e) not in idx:
            errs.append('pattern candle was not a revealed bar')
    z = p['zone']
    if not 0 < z['lo'] <= z['hi']:
        errs.append('zone bounds')
    sz = p.get('seller_zone')
    if sz and sz['lo'] < p['target']:
        errs.append('target is inside or above the seller zone')
    return errs


def build_intent(p, sym, frames, portfolio, cut, model):
    """Claude's plan -> PTDP v1.0 report via the shared builder -> paper_intent action."""
    last = [c for c in frames if c['frame'] == 5][0]['bars'][-1]
    errs = _plan_errors(p, frames, last, cut)
    if errs:
        return None, errs
    tr = p['trigger']
    end_iso = lambda ms: iso(ms)  # noqa: E731
    zone = dict(p['zone'], timeframe_spoken='على اليومي' if p['zone']['timeframe'] == 'يومي' else 'على فاصل الساعة')
    try:
        zone['formed'] = end_iso(int(zone['formed']))
    except (TypeError, ValueError):
        pass
    trigger = {'rule_id': tr['rule_id'], 'tf': tr['tf'], 'at': end_iso(tr['bar_end']), 'level': tr['level'],
               'candles': [end_iso(e) for e in tr['candle_ends']], 'volume_ar': tr['volume_ar'], 'detail_ar': tr['detail_ar'],
               'pattern_low': p['stop']}
    seller = dict(p['seller_zone'], rule_id='zone.seller', timeframe='يومي') if p.get('seller_zone') else None
    equity, cash = portfolio['equity'], portfolio['cash']
    opposing = [{'factor_ar': o['factor_ar'], 'kind': 'other', 'blocking': False, 'why_not_blocking_ar': o['why_not_blocking_ar']}
                for o in p.get('opposing', []) if o.get('factor_ar', '').strip()]
    rep = build_long_report(
        report_id=f'ws-{sym.split(":")[-1]}-{cut}', mode='paper_user', protocol=None, symbol=sym.split(':')[-1],
        asset_name=sym.split(':')[-1], market='US', currency='USD', price=last['c'], analysis_time=iso(cut), data_cutoff=iso(cut),
        timezone='America/New_York', data_source='Alpaca historical bars via TradingLab replay (closed bars only)',
        zone=zone, trigger=trigger, stop=p['stop'], target=p['target'], equity=equity, costs=dict(COSTS),
        seller_zone=seller, trend_ar=p['trend_ar'], stop_mechanism='touch', stop_tf=5, order_type='next_open',
        max_risk_pct=0.01, cash=cash * MAX_ASSET_PRICE_FRACTION, valid_minutes=10,
        chart_refs=[{'timeframe': f'{f}m' if f < 1440 else '1D', 'to': iso(cut), 'ref': f'workstation chart {sym} {f}'} for f in FRAMES],
        extra_opposing=opposing, target_rationale_ar=p['target_rationale_ar'])
    rep['agent'] = {'name': 'claude-research-trader', 'model': model, 'version': AGENT_VERSION}
    rep['htf']['why_here_ar'] = p['why_here_ar']
    rep['risk']['claimed'] = {}
    rep['evidence']['notes'] = 'تحليل Claude على الشموع المغلقة فقط، والتقرير مبني بالقالب المشترك ثم فحصته البوابة'
    qty = rep['execution_plan']['orders'][0]['qty']
    if qty <= 0:
        return None, ['no quantity fits 1% risk and the paper cash']
    assessment = {'version': 'toa-v1', 'components': {
        k: {'score': float(v['score']), 'reason_ar': v['reason_ar'], 'evidence_ref': v['evidence_ref'] or f'{sym} closed bars to {iso(cut)}',
            'methodology_ref': {'zone': p['zone']['rule_id'], 'golden_rule': 'zone.buyer', 'pattern': tr['rule_id'],
                                'confluence': 'method.confluence', 'volume_liquidity': 'volume.definition',
                                'risk_reward': 'method.stop', 'opposing_evidence': 'method.confluence'}[k]}
        for k, v in p['assessment'].items()}}
    return {'op': 'paper_intent', 'symbol': sym, 'ptdp_report': rep, 'opportunity_assessment': assessment}, []


def to_actions(result, observations, portfolio, cut, model):
    frames_by_sym = {o['symbol']: o['frames'] for o in observations}
    syms = set(frames_by_sym)
    actions, notes = [], []
    seen = set()
    for s in result.get('symbols', []):
        if s['symbol'] not in syms or s['symbol'] in seen:
            continue
        seen.add(s['symbol'])
        levels = [dict(l, reason_ar=l['reason_ar'][:200]) for l in s.get('levels', [])[:8]]
        actions.append({'op': 'analysis', 'symbol': s['symbol'], 'decision': s['decision'], 'note': s['note_ar'][:1500],
                        'next_condition_ar': s['next_condition_ar'][:500], 'levels': levels,
                        'agent': {'provider': 'anthropic', 'model': model, 'via': 'claude-code-cli', 'version': AGENT_VERSION}})
    for s in syms - seen:  # the model skipped a symbol: record that honestly instead of inventing a reading
        actions.append({'op': 'analysis', 'symbol': s, 'decision': 'wait', 'note': 'ما وصلنا تحليل لهذا السهم في هذه الشمعة، ننتظر',
                        'agent': {'provider': 'anthropic', 'model': model, 'missing': True}})
    p = result.get('proposal')
    can_open = not portfolio.get('positions') and not portfolio.get('pending') and not portfolio.get('halted')
    if p and p.get('symbol') in syms and p['symbol'] != 'US:SPY':
        if not can_open:
            notes.append('proposal ignored: account already has a position or pending order')
        else:
            intent, errs = build_intent(p, p['symbol'], frames_by_sym[p['symbol']], portfolio, cut, model)
            if intent:
                actions.append(intent)
            else:
                notes.append('proposal refused before the gate: ' + '; '.join(errs))
                actions.append({'op': 'analysis_note', 'symbol': p['symbol'], 'errors': errs})
    pos = result.get('position')
    held = {x['symbol'] for x in portfolio.get('positions', [])}
    if pos and pos.get('action') == 'exit_next_open' and pos.get('symbol') in held:
        actions.append({'op': 'agent_exit', 'symbol': pos['symbol'], 'reason_ar': pos['reason_ar']})
    return actions, notes


# ---------------------------------------------------------------- loop
class Ledger:
    def __init__(self, path, max_calls, max_usd):
        self.path = Path(path); self.max_calls = max_calls; self.max_usd = max_usd
        self.s = json.loads(self.path.read_text()) if self.path.exists() else dict(
            attempted=0, completed=0, input_tokens=0, output_tokens=0, cached_tokens=0, cache_write_tokens=0,
            request_bytes=0, estimated_usd=0.0, stop_reason=None)

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp'); tmp.write_text(json.dumps(self.s)); os.replace(tmp, self.path)

    def allow(self):
        if self.s['attempted'] >= self.max_calls:
            self.s['stop_reason'] = 'call_limit'
        elif self.max_usd is not None and self.s['estimated_usd'] >= self.max_usd:
            self.s['stop_reason'] = 'spend_limit'
        else:
            return True
        self.save(); return False

    def record(self, nbytes, out):
        u = (out or {}).get('usage') or {}
        self.s['completed'] += 1; self.s['request_bytes'] += nbytes
        self.s['input_tokens'] += u.get('input_tokens', 0) + u.get('cache_read_input_tokens', 0) + u.get('cache_creation_input_tokens', 0)
        self.s['output_tokens'] += u.get('output_tokens', 0)
        self.s['cached_tokens'] += u.get('cache_read_input_tokens', 0)
        self.s['cache_write_tokens'] += u.get('cache_creation_input_tokens', 0)
        self.s['estimated_usd'] += float((out or {}).get('total_cost_usd') or 0)
        self.save()

    def telemetry(self):
        s = self.s; inp = max(1, s['input_tokens'])
        return {'completed': s['completed'], 'input_tokens': s['input_tokens'], 'output_tokens': s['output_tokens'], 'reasoning_tokens': 0,
                'cached_tokens': s['cached_tokens'], 'cache_write_tokens': s['cache_write_tokens'], 'request_bytes': s['request_bytes'],
                'estimated_usd': round(s['estimated_usd'], 4),
                'remaining_estimated_usd': round(max(0.0, (self.max_usd or 0) - s['estimated_usd']), 4),
                'cache_hit_rate': round(s['cached_tokens'] / inp, 3), 'stop_reason': s['stop_reason']}


def main(argv=None, caller=call_claude):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--execute-model', action='store_true', help='required: actually call Claude')
    ap.add_argument('--model', default='opus')
    ap.add_argument('--max-calls', type=int, required=True)
    ap.add_argument('--max-usd', type=float, help='cap on the CLI-reported cost (list price; notional on a subscription)')
    ap.add_argument('--allow-api-key', action='store_true', help='keep ANTHROPIC_API_KEY (billed). Owner approval required.')
    ap.add_argument('--port', type=int, default=8777)
    ap.add_argument('--timeout', type=int, default=420)
    ap.add_argument('--ledger', type=Path, required=True)
    ap.add_argument('--max-symbols', type=int, default=6)
    a = ap.parse_args(argv)
    if not a.execute_model:
        ap.error('--execute-model is required; nothing is called by default')
    if not 1 <= a.max_calls <= 2000:
        ap.error('--max-calls must be 1..2000')
    token = os.environ['TRADINGLAB_TERMINAL_TOKEN']
    base = f'http://127.0.0.1:{a.port}'
    model_id = ('claude-' + a.model) if not a.model.startswith('claude') else a.model
    model_id = ''.join(c for c in model_id if c.isalnum() or c in '-._:')[:100]

    def api(path, body=None):
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body, allow_nan=False).encode(),
                                     headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                return {'error': json.load(e)['error'], 'status': e.code}
            except ValueError:
                return {'error': str(e), 'status': e.code}

    ledger = Ledger(a.ledger, a.max_calls, a.max_usd)
    limit = min(a.max_calls, 20)  # the server's lifecycle field caps the displayed limit at 20

    def status(st, code=None):
        cur = api('/api/readiness')['cutoff']
        api('/api/action', dict(op='agent_status', status=st, model=model_id, code=code, cutoff=cur,
                                calls_used=min(ledger.s['attempted'], limit), calls_limit=limit, budget=ledger.telemetry()))

    if a.allow_api_key and os.environ.get('ANTHROPIC_API_KEY'):
        print('WARNING: ANTHROPIC_API_KEY kept: calls are billed to that key.', flush=True)
    system = system_prompt()
    print(f'Claude agent ready | model {a.model} | system prompt {len(system.encode())} bytes | max calls {a.max_calls}', flush=True)
    status('connected')
    last = None
    while True:
        st = api('/api/readiness'); cut = st['cutoff']
        if st.get('halted') or st.get('replay_complete'):
            break
        if st.get('agent_lifecycle', {}).get('awaiting_approval'):
            status('waiting'); time.sleep(1.5); continue
        if cut == last or st.get('agent_cutoff') == cut:
            status('waiting'); time.sleep(1.0); continue
        if st.get('event_mode'):
            screen = api('/api/screening')
            if screen.get('cutoff') != cut:
                continue
            if not screen['requires_model']:
                api('/api/action', dict(op='local_done', cutoff=cut)); last = cut; status('ready'); continue
            syms = screen['required_symbols']
        else:
            syms = [x['symbol'] for x in api('/api/stocks') if x['available']]
        if len(syms) > a.max_symbols:
            status('failed', 'unsupported_universe'); raise SystemExit(f'{len(syms)} symbols > --max-symbols; use --event-mode')
        if not ledger.allow():
            status('budget_exhausted', 'call_budget'); break
        status('investigating')
        obs = []
        for s in syms:
            frames = [api(f'/api/chart?symbol={quote(s)}&frame={f}&limit={BARS[f]}') for f in FRAMES]
            if any(f.get('cutoff') != cut for f in frames):
                break
            obs.append({'symbol': s, 'frames': frames})
        if len(obs) != len(syms):
            continue
        portfolio = api('/api/portfolio')
        prior = {s: o for s, o in api('/api/observations').items() if s in syms and o.get('cutoff', cut) < cut}
        user = user_message(cut, obs, portfolio, prior)
        ledger.s['attempted'] += 1; ledger.save()
        t0 = time.time()
        import threading
        beating = threading.Event()

        def heartbeat():  # long calls must not look like a dead agent to the workstation
            while not beating.wait(45):
                try:
                    status('investigating')
                except Exception:
                    pass
        threading.Thread(target=heartbeat, daemon=True).start()
        try:
            result, raw = caller(system, user, output_schema(syms), a.model, a.timeout, a.allow_api_key,
                                 None if a.max_usd is None else max(0.05, a.max_usd - ledger.s['estimated_usd']))
        except ModelError as e:
            beating.set()
            ledger.s['stop_reason'] = e.code; ledger.save()
            status('failed', e.code if e.code in ('missing_key', 'authentication', 'rate_limit', 'provider_error', 'network', 'invalid_response') else 'local_error')
            raise SystemExit(f'Claude call failed ({e}); replay stays paused. Nothing was invented.')
        beating.set()
        ledger.record(len(user.encode()), raw)
        if api('/api/readiness')['cutoff'] != cut:
            status('failed', 'stale_scan'); raise SystemExit('replay moved during reasoning')
        actions, notes = to_actions(result, obs, portfolio, cut, model_id)
        for x in actions:
            if x['op'] == 'analysis_note':
                continue
            x['cutoff'] = cut
            r = api('/api/action', x)
            if x['op'] == 'paper_intent':
                print('PTDP gate:', 'ACCEPTED - waiting for owner' if r.get('accepted') else 'REFUSED', (r.get('ptdp') or {}).get('errors') or r.get('error') or '', flush=True)
            elif 'error' in r:
                print(x['op'], x.get('symbol'), 'refused:', r['error'], flush=True)
        for n in notes:
            print(n, flush=True)
        done = api('/api/action', {'op': 'agent_done', 'cutoff': cut})
        if 'error' in done:
            print('agent_done refused:', done['error'], flush=True)
        if done.get('finalized') is False:  # event mode: more timing reviews due at this same candle
            print('more reviews due at this candle:', done.get('remaining_timing_reviews'), flush=True)
            continue
        last = cut; status('ready')
        print(f'{iso(cut)} | {len(syms)} symbols | {time.time()-t0:.0f}s | calls {ledger.s["completed"]}/{a.max_calls} | '
              f'~${ledger.s["estimated_usd"]:.3f} list', flush=True)
    status('disconnected' if not ledger.s['stop_reason'] else 'budget_exhausted', None if not ledger.s['stop_reason'] else 'call_budget')
    print('Claude agent stopped:', ledger.s['stop_reason'] or 'replay finished or halted', flush=True)


if __name__ == '__main__':
    main()
