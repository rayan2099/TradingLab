"""PTDP v1.0 gate: the mandatory pre-trade decision protocol as executable code.

docs/PRE_TRADE_DECISION_PROTOCOL.md says no trade may be simulated or executed until a
complete Arabic pre-trade report exists, is source-grounded, passes the risk limits and
is approved. This module is that rule. Nothing in TradingLab can open a position without
a ``Permit`` that only ``Gate`` issues:

    gate = Gate(ReportStore(out_dir))
    review = gate.submit(report, AccountState(equity=..., peak_equity=..., cash=...), now=...)
    # review.ok, review.errors, review.warnings, review.computed, review.sha256
    permit = review.permit                      # historical_experiment under an authorized protocol
    permit = gate.approve(review.sha256, by='rayan', at=...)   # paper_user: a human approves
    qty = permit.redeem(symbol, price, stop, target, at, account_state)  # called by paper.Account

What the gate checks (each error names the protocol section it enforces):
- structure: ``ptdp_schema.json`` (all ten sections for a complete opportunity);
- Arabic: every ``*_ar`` narrative field is Arabic, and every pattern, trigger and cited
  rule uses Abu Abdullah's term (registry term or a spoken form from ``terms_v53``);
- sources: every rule that drives the decision is cited with its source and a class
  (منصوص عليها / مستنبطة / إضافة هندسية / فرضية بحثية); the entry trigger must be a teacher rule;
- time: no evidence later than the data cutoff, no cutoff later than the analysis time;
- opposing evidence: present, and a blocking item forces a rejection;
- risk: the gate recomputes every fill scenario (first order only ... all orders) from the
  orders, stop, target and costs; it rejects a claimed number the prices do not support and
  any scenario over the risk policy limits (docs/RISK_POLICY.md);
- approval: human approval for user-facing paper trades, a registered experimental protocol
  for autonomous historical experiments; live execution is always refused.

Every submitted report, accepted or rejected, is frozen (sha256 over canonical JSON) in an
append-only hash-chained journal together with its Arabic rendering.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import terms_v53 as T
from evidence_v52 import RULE_BY_ID

HERE = Path(__file__).resolve().parent
SCHEMA = json.loads((HERE / 'ptdp_schema.json').read_text(encoding='utf-8'))
PROTOCOLS_PATH = HERE / 'ptdp_protocols.json'

# Real-money execution is not authorized. There is deliberately no setter.
LIVE_EXECUTION_ENABLED = False

# docs/RISK_POLICY.md (owner-approved 2026-11-27; 5% halt applies to every simulation, owner 2026-12-03).
# max_entry_deviation_r is a TradingLab engineering assumption (E): the protocol says approval expires when
# material conditions change but gives no number; we call a move of more than half the planned per-share
# risk "material".
DEFAULT_LIMITS = {
    'max_risk_equity_pct': 0.01,     # loss at the stop, costs included, as a share of equity
    'max_stop_pct': 0.05,            # stop distance from the average entry
    'drawdown_halt_pct': 0.05,       # no new trade once equity is this far below its peak
    'max_entry_deviation_r': 0.5,    # execution price may differ from the plan by at most 0.5 x risk/share
    'claim_tolerance': 0.02,         # relative tolerance when checking an agent's stated numbers
}

STATUS_AR = {
    'complete_awaiting_approval': 'فرصة مكتملة — بانتظار الاعتماد',
    'incomplete_waiting': 'فرصة غير مكتملة — بانتظار تحقق الشروط',
    'rejected': 'فرصة مرفوضة',
    'insufficient_data': 'بيانات غير كافية — الامتناع عن اتخاذ القرار',
}
APPROVAL_QUESTION_AR = 'هل تعتمد تنفيذ الصفقة وفق الخطة الموضحة أعلاه؟'
TEACHER_CLASSES = ('منصوص عليها', 'مستنبطة')
COMPLETE_SECTIONS = {'htf': '§1', 'golden_rule': '§2', 'entry_trigger': '§3', 'patterns': '§3', 'opposing_evidence': '§4',
                     'execution_plan': '§5', 'risk': '§6', 'targets': '§7', 'scenarios': '§8'}
MIN_ARABIC_RATIO = 0.6


class PTDPError(RuntimeError):
    """Raised when something tries to execute without a valid, approved, unexpired permit."""


# ---------------------------------------------------------------- small helpers

def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def report_hash(report):
    """sha256 of the frozen part of a report (approval and outcome are appended later)."""
    body = {k: v for k, v in report.items() if k not in ('approval', 'outcome')}
    return hashlib.sha256(canonical(body).encode('utf-8')).hexdigest()


def parse_time(s):
    """ISO-8601 with an explicit offset. Naive times are refused (the protocol needs the time zone)."""
    if not isinstance(s, str):
        raise ValueError('time must be an ISO-8601 string')
    t = datetime.fromisoformat(s.replace('Z', '+00:00'))
    if t.tzinfo is None:
        raise ValueError(f'time {s!r} has no time zone offset')
    return t


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


# ---------------------------------------------------------------- structural validation (mini JSON Schema)

def _resolve(node):
    if '$ref' in node:
        name = node['$ref'].split('/')[-1]
        return SCHEMA['$defs'][name]
    return node


_TYPES = {'object': dict, 'array': list, 'string': str, 'boolean': bool, 'null': type(None)}


def _type_ok(v, t):
    if t == 'number':
        return _num(v)
    if t == 'integer':
        return isinstance(v, int) and not isinstance(v, bool)
    return isinstance(v, _TYPES[t])


def schema_errors(value, node=None, path='$'):
    """Supports the subset of JSON Schema used by ptdp_schema.json."""
    node = _resolve(SCHEMA if node is None else node)
    errs = []
    if 'oneOf' in node:
        if not any(not schema_errors(value, alt, path) for alt in node['oneOf']):
            errs.append(f'{path}: does not match any allowed form')
        return errs
    if 'enum' in node and value not in node['enum']:
        return [f'{path}: {value!r} is not one of {node["enum"]}']
    t = node.get('type')
    if t:
        ts = t if isinstance(t, list) else [t]
        if not any(_type_ok(value, x) for x in ts):
            return [f'{path}: expected {t}']
    if isinstance(value, str) and len(value) < node.get('minLength', 0):
        errs.append(f'{path}: empty')
    if isinstance(value, dict):
        for k in node.get('required', []):
            if k not in value:
                errs.append(f'{path}.{k}: required')
        for k, sub in node.get('properties', {}).items():
            if k in value and not (value[k] is None and k not in node.get('required', [])):
                errs.extend(schema_errors(value[k], sub, f'{path}.{k}'))
    if isinstance(value, list):
        if len(value) < node.get('minItems', 0):
            errs.append(f'{path}: needs at least {node["minItems"]} item(s)')
        if 'items' in node:
            for i, x in enumerate(value):
                errs.extend(schema_errors(x, node['items'], f'{path}[{i}]'))
    return errs


# ---------------------------------------------------------------- risk arithmetic

def commission(notional, costs):
    if costs.get('commission_fixed'):
        return float(costs['commission_fixed'])
    c = notional * costs.get('commission_pct', 0.0)
    c = max(c, costs.get('commission_min', 0.0)) if notional > 0 else 0.0
    if costs.get('commission_max') is not None:
        c = min(c, costs['commission_max'])
    return c


def compute_risk(side, orders, stop, target, equity, costs, first_exit_fraction=1.0):
    """Every fill scenario: the first order only, the first two, ..., all orders.

    Loss assumes the exit happens AT the stop price plus slippage; a close-based stop or a gap
    can lose more (the report must say so in gap_risk_ar). Returns a list of scenario dicts."""
    s = 1 if side == 'long' else -1
    slip = costs.get('slippage_pct', 0.0)
    out = []
    for k in range(1, len(orders) + 1):
        filled = orders[:k]
        qty = sum(o['qty'] for o in filled)
        if qty <= 0:
            continue
        avg = sum(o['price'] * o['qty'] for o in filled) / qty
        entry_fees = sum(commission(o['price'] * o['qty'], costs) for o in filled)
        risk_ps = s * (avg - stop)
        reward_ps = s * (target - avg)
        exit_stop_fee = commission(stop * qty, costs)
        loss = qty * risk_ps + entry_fees + exit_stop_fee + slip * (avg + stop) * qty
        tq = qty * first_exit_fraction
        reward_net = tq * reward_ps - entry_fees * first_exit_fraction - commission(target * tq, costs) - slip * (avg + target) * tq
        out.append({
            'orders_filled': k, 'qty': round(qty, 6), 'avg_entry': round(avg, 6), 'notional': round(avg * qty, 4),
            'risk_per_unit': round(risk_ps, 6), 'reward_per_unit': round(reward_ps, 6),
            'stop_distance_pct': round(risk_ps / avg, 6) if avg else None,
            'rr_gross': round(reward_ps / risk_ps, 4) if risk_ps > 0 else None,
            'loss_at_stop': round(loss, 4), 'loss_pct_of_trade': round(loss / (avg * qty), 6),
            'loss_pct_of_equity': round(loss / equity, 6) if equity else None,
            'reward_first_target_net': round(reward_net, 4),
            'rr_net': round(reward_net / loss, 4) if loss > 0 else None,
            'fees_round_trip_at_stop': round(entry_fees + exit_stop_fee, 4),
        })
    return out


def size_for_risk(price, stop, equity, costs, max_risk_pct, side='long'):
    """Largest quantity whose loss at the stop, costs included, stays within max_risk_pct of equity."""
    s = 1 if side == 'long' else -1
    per = s * (price - stop) + costs.get('slippage_pct', 0.0) * (price + stop) \
        + (costs.get('commission_pct', 0.0) * (price + stop) if not costs.get('commission_fixed') else 0.0)
    if per <= 0:
        return 0.0
    budget = equity * max_risk_pct - (2 * costs['commission_fixed'] if costs.get('commission_fixed') else 0.0)
    qty = max(0.0, budget / per)
    # commission minimums can still push a small order over budget; shrink until it fits
    for _ in range(40):
        sc = compute_risk(side, [{'price': price, 'qty': qty}], stop, price + s * (price - stop), equity, costs)
        if not sc or sc[0]['loss_at_stop'] <= equity * max_risk_pct + 1e-9:
            break
        qty *= 0.97
    return qty


# ---------------------------------------------------------------- account state and permits

@dataclass
class AccountState:
    equity: float
    peak_equity: float
    cash: float
    halted: bool = False
    open_risk: float = 0.0   # sum of loss-at-stop of positions already open


@dataclass
class Review:
    ok: bool
    sha256: str
    status: str
    errors: list
    warnings: list
    computed: dict
    permit: 'Permit | None' = None


@dataclass
class Permit:
    report_sha256: str
    report_id: str
    mode: str
    symbol: str
    side: str
    planned_price: float
    stop: float
    target: float
    max_qty: float
    valid_until: str
    risk_per_unit: float
    costs: dict
    _gate: 'Gate' = field(repr=False, default=None)
    used: bool = False

    def redeem(self, symbol, price, stop, target, at, account):
        """Revalidate at execution time and return the quantity that may be executed."""
        return self._gate.redeem(self, symbol, price, stop, target, at, account)


# ---------------------------------------------------------------- the store

class ReportStore:
    """Append-only, hash-chained record of every report (accepted and rejected), approval,
    execution and outcome. ``root=None`` keeps everything in memory (tests, dry runs)."""

    def __init__(self, root=None):
        self.root = Path(root) if root else None
        self.entries = []
        self.prev = None
        if self.root:
            self.root.mkdir(parents=True, exist_ok=True)
            j = self.root / 'ptdp_journal.jsonl'
            if j.exists():
                for line in j.read_text(encoding='utf-8').splitlines():
                    e = json.loads(line)
                    self.entries.append(e)
                    self.prev = e['sha256']

    def append(self, kind, report_sha256, payload):
        e = {'seq': len(self.entries) + 1, 'prev': self.prev, 'kind': kind,
             'report_sha256': report_sha256, 'payload': payload}
        e['sha256'] = hashlib.sha256(canonical(e).encode('utf-8')).hexdigest()
        self.entries.append(e)
        self.prev = e['sha256']
        if self.root:
            with (self.root / 'ptdp_journal.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(e, ensure_ascii=False, allow_nan=False) + '\n')
                f.flush()
                os.fsync(f.fileno())
        return e

    def freeze(self, report, review):
        sha = review.sha256
        if self.root:
            (self.root / f'{sha}.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
            (self.root / f'{sha}.ar.md').write_text(render_ar(report), encoding='utf-8')
        return self.append('report', sha, {'report_id': report.get('report_id'), 'status': review.status,
                                           'ok': review.ok, 'errors': review.errors, 'warnings': review.warnings,
                                           'report': report})

    def report(self, sha):
        for e in self.entries:
            if e['kind'] == 'report' and e['report_sha256'] == sha:
                return e['payload']['report']
        return None

    def verify_chain(self):
        prev = None
        for e in self.entries:
            body = {k: v for k, v in e.items() if k != 'sha256'}
            if e['prev'] != prev or hashlib.sha256(canonical(body).encode('utf-8')).hexdigest() != e['sha256']:
                return False
            prev = e['sha256']
        return True


# ---------------------------------------------------------------- semantic validation

def _ar_fields(obj, path='$'):
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f'{path}.{k}'
            if k.endswith('_ar') and isinstance(v, str):
                yield p, v
            elif k.endswith('_ar') and isinstance(v, list):
                for i, x in enumerate(v):
                    if isinstance(x, str):
                        yield f'{p}[{i}]', x
            else:
                yield from _ar_fields(v, p)
    elif isinstance(obj, list):
        for i, x in enumerate(obj):
            yield from _ar_fields(x, f'{path}[{i}]')


def _term_ok(rule_id, text):
    return rule_id in RULE_BY_ID and any(T.contains_term(text, t) for t in T.accepted_terms(rule_id))


def validate(report, account, protocols, limits=DEFAULT_LIMITS, now=None):
    """Return (errors, warnings, computed). An empty error list means the report satisfies PTDP v1.0."""
    errors, warnings, computed = [], [], {}
    errors += [f'schema: {e}' for e in schema_errors(report)]
    if errors:
        return errors, warnings, computed
    h, dec = report['header'], report['decision']
    status = dec['status']
    complete = status == 'complete_awaiting_approval'

    # -- §1 header / §3 safeguards: time and no future information
    try:
        t_an = parse_time(h['analysis_time'])
        t_cut = parse_time(h['data_cutoff'])
        if t_cut > t_an:
            errors.append('safeguard: data_cutoff is later than analysis_time')
        if now is not None and t_an > parse_time(now):
            errors.append('safeguard: analysis_time is in the future of the decision clock')
        times = [('evidence.charts', c['to']) for c in report['evidence']['charts']]
        for i, p in enumerate(report.get('patterns') or []):
            times += [(f'patterns[{i}].candles', c) for c in p['candles']]
        if report.get('entry_trigger'):
            times.append(('entry_trigger.at', report['entry_trigger']['at']))
        for part in ('negation_of_negative', 'positive'):
            g = (report.get('golden_rule') or {}).get(part) or {}
            if g.get('at'):
                times.append((f'golden_rule.{part}.at', g['at']))
        for where, s in times:
            if parse_time(s) > t_cut:
                errors.append(f'safeguard: {where} = {s} is after the data cutoff (future information)')
    except ValueError as e:
        errors.append(f'header: {e}')

    # -- Arabic narrative
    for p, v in _ar_fields(report):
        if v.strip() and T.arabic_ratio(v) < MIN_ARABIC_RATIO:
            errors.append(f'arabic: {p} is not Arabic')
    if not dec['reasons_ar']:
        errors.append('§10: decision.reasons_ar must explain the decision')

    if status == 'insufficient_data':
        return errors, warnings, computed

    # -- sections required for a complete opportunity
    if complete:
        for s, sec in COMPLETE_SECTIONS.items():
            if not report.get(s):
                errors.append(f'{sec}: section {s} is required (and may not be empty) for a complete opportunity')
        if errors:
            return errors, warnings, computed
        if h['pattern_status'] != 'مكتمل':
            errors.append('§10: a complete opportunity needs pattern_status = مكتمل')

    refs = report['methodology_refs']
    cited = {r.get('rule_id') for r in refs if r.get('rule_id')}

    # -- §9 methodology references
    for i, r in enumerate(refs):
        rid = r.get('rule_id')
        if rid:
            if rid not in RULE_BY_ID:
                errors.append(f'§9: methodology_refs[{i}].rule_id {rid!r} is not in the course rule registry')
            elif not _term_ok(rid, r['term']):
                errors.append(f'§9: methodology_refs[{i}].term «{r["term"]}» is not Abu Abdullah\'s term for {rid} '
                              f'(accepted: {"، ".join(T.accepted_terms(rid))})')
        if r['classification'] == 'منصوص عليها' and not r['source'].strip():
            errors.append(f'§9: methodology_refs[{i}] is classed as منصوص عليها without a source')
        if r['classification'] in TEACHER_CLASSES and not rid and not r['source'].strip():
            errors.append(f'§9: methodology_refs[{i}] is attributed to the teacher without a verifiable source')

    # -- §2 golden rule
    g = report.get('golden_rule')
    if g:
        for part in ('negation_of_negative', 'positive'):
            x = g[part]
            if x['present'] and not (x.get('factor_ar') and x.get('how_ar') and _num(x.get('level'))):
                errors.append(f'§2: golden_rule.{part} is marked present but its factor, how and level are not all given')
        if complete and not (g['positive']['present'] or g['negation_of_negative']['present']):
            errors.append('§2: neither تحقق الإيجابية nor انتفاء السلبية is established')
        if complete:
            for part in ('negation_of_negative', 'positive'):
                x = g[part]
                if x['present'] and x.get('complete') is False:
                    errors.append(f'§2: golden_rule.{part} is still forming; the opportunity is not complete')

    # -- §3 entry trigger and patterns
    trig = report.get('entry_trigger')
    if complete and trig:
        rid = trig['rule_id']
        if rid not in RULE_BY_ID:
            errors.append(f'§3: entry_trigger.rule_id {rid!r} is not a teacher rule in the registry')
        elif not _term_ok(rid, trig['description_ar']):
            errors.append(f'§3: entry_trigger.description_ar does not use the teacher\'s term for {rid}')
        if rid not in cited:
            errors.append(f'§9: entry trigger rule {rid} is not cited in methodology_refs')
        for r in refs:
            if r.get('rule_id') == rid and r['classification'] not in TEACHER_CLASSES:
                errors.append('§3: the entry trigger must be a teacher rule, not an engineering addition or hypothesis')
    pats = report.get('patterns') or []
    if complete and not pats:
        errors.append('§3: at least one pattern is required')
    seen_candles = {}
    for i, p in enumerate(pats):
        rid = p['rule_id']
        if rid not in RULE_BY_ID:
            errors.append(f'§3: patterns[{i}].rule_id {rid!r} is not in the registry')
            continue
        if not _term_ok(rid, p['name_ar']):
            errors.append(f'§3: patterns[{i}].name_ar «{p["name_ar"]}» does not use Abu Abdullah\'s term for {rid} '
                          f'(accepted: {"، ".join(T.accepted_terms(rid))})')
        if rid not in cited:
            errors.append(f'§9: pattern rule {rid} is not cited in methodology_refs')
        side = h['side']
        if side == 'long' and not p['invalidation_level'] < p['confirm_level']:
            errors.append(f'§3: patterns[{i}] invalidation level must be below the confirmation level for a long')
        key = tuple(sorted(p['candles']))
        if key in seen_candles:
            warnings.append(f'§3: patterns[{i}] uses the same candles as patterns[{seen_candles[key]}]; '
                            'they are not independent evidence')
        seen_candles.setdefault(key, i)
    computed['independent_pattern_groups'] = len(seen_candles)

    # -- §4 opposing evidence
    opp = report.get('opposing_evidence') or []
    if complete and not opp:
        errors.append('§4: opposing evidence must be searched and listed (none given)')
    for i, o in enumerate(opp):
        if o['blocking'] and complete:
            errors.append(f'§4: opposing_evidence[{i}] is blocking, so the trade must be rejected')
        if not o['blocking'] and not (o.get('why_not_blocking_ar') or '').strip():
            errors.append(f'§4: opposing_evidence[{i}] needs why_not_blocking_ar')

    # -- §1 zones
    htf = report.get('htf')
    if htf:
        bz, sz = htf['buyer_zone'], htf.get('seller_zone')
        for name, z in (('buyer_zone', bz), ('seller_zone', sz)):
            if z and not z['lo'] <= z['hi']:
                errors.append(f'§1: htf.{name} lo is above hi')
            if z and z.get('rule_id') and not _term_ok(z['rule_id'], z['type_ar']):
                warnings.append(f'§1: htf.{name}.type_ar does not use the registry term for {z["rule_id"]}')
        price = h['price']
        computed['distance_to_buyer_zone_pct'] = round((price - bz['hi']) / price, 6) if price > bz['hi'] else 0.0
        if sz:
            computed['distance_to_seller_zone_pct'] = round((sz['lo'] - price) / price, 6)
        if complete and htf['zone_state'] in ('مخترقة', 'ملغاة') and h['side'] == 'long':
            errors.append(f'§1: the buyer zone is {htf["zone_state"]}; a long cannot rely on it')

    if not complete:
        # incomplete / rejected reports are kept as evidence; no risk gate needed
        return errors, warnings, computed

    # -- §5/§6/§7 plan, risk and targets
    plan, risk, tg = report['execution_plan'], report['risk'], report['targets']
    orders, stop, side = plan['orders'], risk['stop']['level'], h['side']
    target = tg['first']['price']
    s = 1 if side == 'long' else -1
    if len(orders) > 1 and not (plan.get('allocation_rationale_ar') or '').strip():
        errors.append('§5: several orders need allocation_rationale_ar (a fixed 50/50 split is not a rule)')
    for i, o in enumerate(orders):
        if o['qty'] <= 0:
            errors.append(f'§5: orders[{i}].qty must be positive')
        if s * (o['price'] - stop) <= 0:
            errors.append(f'§6: orders[{i}] price is on the wrong side of the stop')
        if s * (target - o['price']) <= 0:
            errors.append(f'§7: first target is not beyond orders[{i}] price')
    if not 0 < tg['first']['exit_fraction'] <= 1:
        errors.append('§7: targets.first.exit_fraction must be in (0, 1]')
    if risk['stop']['mechanism'] == 'close' and 'إغلاق' not in risk['gap_risk_ar'] and 'فجوة' not in risk['gap_risk_ar']:
        errors.append('§6: a close-based stop must state in gap_risk_ar that execution at the stop is not guaranteed')
    if errors:
        return errors, warnings, computed

    sc = compute_risk(side, orders, stop, target, account.equity, risk['costs'], tg['first']['exit_fraction'])
    computed['scenarios'] = sc
    total_notional = sc[-1]['notional'] + sum(commission(o['price'] * o['qty'], risk['costs']) for o in orders)
    computed['total_cost_all_orders'] = round(total_notional, 4)
    for x in sc:
        tag = f'§6 scenario {x["orders_filled"]}/{len(orders)} orders'
        if x['loss_pct_of_equity'] > limits['max_risk_equity_pct'] + 1e-9:
            errors.append(f'{tag}: loss at the stop {x["loss_at_stop"]:.2f} = {x["loss_pct_of_equity"]:.2%} of equity '
                          f'exceeds {limits["max_risk_equity_pct"]:.0%}')
        if x['stop_distance_pct'] > limits['max_stop_pct'] + 1e-9:
            errors.append(f'{tag}: stop distance {x["stop_distance_pct"]:.2%} exceeds {limits["max_stop_pct"]:.0%}')
        if x['reward_first_target_net'] <= 0:
            errors.append(f'§7 scenario {x["orders_filled"]}: the first target earns nothing after costs')
    if total_notional > account.cash + 1e-9:
        errors.append(f'§5: all orders cost {total_notional:.2f}, more than the available cash {account.cash:.2f} (no leverage)')
    if plan['capital'] > account.equity * 1.0001:
        errors.append('§5: execution_plan.capital exceeds account equity')

    # claimed numbers must match what the prices give (the protocol's 2.5:1 example)
    claimed = risk.get('claimed') or {}
    tol = limits['claim_tolerance']
    checks = {'rr_gross_all': sc[-1]['rr_gross'], 'rr_gross_first': sc[0]['rr_gross'],
              'rr_net_all': sc[-1]['rr_net'], 'loss_at_stop_all': sc[-1]['loss_at_stop'],
              'loss_pct_of_equity_all': sc[-1]['loss_pct_of_equity'], 'avg_entry_all': sc[-1]['avg_entry']}
    for k, v in claimed.items():
        if k not in checks:
            warnings.append(f'§6: claimed.{k} is not a number the gate checks')
            continue
        if v is None or checks[k] is None or abs(v - checks[k]) > tol * max(abs(checks[k]), 1e-9):
            errors.append(f'§6: claimed {k} = {v} is not supported by the prices (computed {checks[k]})')

    # portfolio state
    dd = 1 - account.equity / account.peak_equity if account.peak_equity else 0.0
    computed['drawdown_from_peak'] = round(dd, 6)
    computed['open_risk_after'] = round(account.open_risk + sc[-1]['loss_at_stop'], 4)
    if account.halted or dd >= limits['drawdown_halt_pct']:
        errors.append(f'risk policy: drawdown {dd:.2%} has reached the {limits["drawdown_halt_pct"]:.0%} halt; no new trades')

    # §10 expiry and approval question
    if not dec.get('valid_until'):
        errors.append('§10: decision.valid_until (when the opportunity expires) is required')
    else:
        try:
            if parse_time(dec['valid_until']) <= parse_time(h['analysis_time']):
                errors.append('§10: valid_until must be after the analysis time')
        except ValueError as e:
            errors.append(f'§10: {e}')
    if not (dec.get('invalidate_if_ar') or '').strip():
        errors.append('§10: decision.invalidate_if_ar is required')
    if (dec.get('approval_question_ar') or '').strip() != APPROVAL_QUESTION_AR:
        errors.append(f'§10: decision.approval_question_ar must be «{APPROVAL_QUESTION_AR}»')

    # mode
    mode = report['mode']
    if mode == 'live':
        errors.append('safeguard: live (real-money) execution is not authorized')
    if mode == 'historical_experiment':
        pid = report.get('experimental_protocol')
        if not pid or pid not in protocols:
            errors.append(f'safeguard: experimental protocol {pid!r} is not registered in ptdp_protocols.json')
    return errors, warnings, computed


def load_protocols(path=PROTOCOLS_PATH):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    return {p['id']: p for p in data['protocols']}


# ---------------------------------------------------------------- the gate

class Gate:
    def __init__(self, store=None, protocols=None, limits=None):
        self.store = store or ReportStore()
        self.protocols = load_protocols() if protocols is None else protocols
        self.limits = dict(DEFAULT_LIMITS, **(limits or {}))
        self._issued = {}

    def submit(self, report, account, now=None):
        """Validate, attach computed numbers, freeze (always) and issue a permit when allowed."""
        report = json.loads(json.dumps(report))  # private copy; the caller cannot edit what is frozen
        errors, warnings, computed = validate(report, account, self.protocols, self.limits, now)
        status = report.get('decision', {}).get('status', 'invalid')
        computed['gate'] = {'version': 'ptdp-gate-1', 'limits': self.limits, 'errors': errors, 'warnings': warnings,
                            'account': {'equity': account.equity, 'peak_equity': account.peak_equity,
                                        'cash': account.cash, 'halted': account.halted}}
        report['computed'] = computed
        sha = report_hash(report)
        review = Review(ok=not errors, sha256=sha, status=status, errors=errors, warnings=warnings, computed=computed)
        self.store.freeze(report, review)
        if review.ok and status == 'complete_awaiting_approval' and report['mode'] == 'historical_experiment':
            review.permit = self._issue(report, sha, {'kind': 'experimental_protocol',
                                                      'by': report['experimental_protocol'],
                                                      'at': report['header']['analysis_time']})
        return review

    def approve(self, sha, by, at, decision='approved'):
        """A human answers «هل تعتمد تنفيذ الصفقة...؟». Returns a Permit on approval, else None."""
        report = self.store.report(sha)
        if report is None:
            raise PTDPError('unknown report')
        errs = report['computed']['gate']['errors']
        if errs or report['decision']['status'] != 'complete_awaiting_approval':
            raise PTDPError('only a valid complete opportunity can be approved')
        if report['mode'] != 'paper_user':
            raise PTDPError(f'mode {report["mode"]} cannot be approved here')
        if not by or not str(by).strip():
            raise PTDPError('approval needs the approver')
        approval = {'kind': 'human', 'by': by, 'at': at, 'decision': decision, 'report_sha256': sha}
        self.store.append('approval', sha, approval)
        return self._issue(report, sha, approval) if decision == 'approved' else None

    def restore_permit(self, sha):
        """Rebuild one approved unused paper permit from the verified append-only store."""
        report=self.store.report(sha)
        entries=[e for e in self.store.entries if e['report_sha256']==sha]
        approvals=[e for e in entries if e['kind']=='approval' and e['payload'].get('decision')=='approved']
        if report is None or report.get('mode')!='paper_user' or len(approvals)!=1:
            raise PTDPError('permit is not an approved user permit')
        if any(e['kind'] in {'execution','execution_refused','outcome'} for e in entries):
            raise PTDPError('permit was already consumed or terminated')
        return self._issue(report,sha,approvals[0]['payload'])

    def _issue(self, report, sha, approval):
        if approval['kind'] == 'experimental_protocol':
            self.store.append('approval', sha, dict(approval, decision='approved', report_sha256=sha))
        sc = report['computed']['scenarios'][-1]
        p = Permit(report_sha256=sha, report_id=report['report_id'], mode=report['mode'],
                   symbol=report['header']['symbol'], side=report['header']['side'],
                   planned_price=sc['avg_entry'], stop=report['risk']['stop']['level'],
                   target=report['targets']['first']['price'], max_qty=sc['qty'],
                   valid_until=report['decision']['valid_until'], risk_per_unit=sc['risk_per_unit'],
                   costs=report['risk']['costs'], _gate=self)
        self._issued[sha] = p
        return p

    def redeem(self, permit, symbol, price, stop, target, at, account):
        """Execution-time revalidation. Returns the executable quantity or raises PTDPError."""
        def refuse(why):
            self.store.append('execution_refused', permit.report_sha256, {'why': why, 'symbol': symbol, 'price': price, 'at': at})
            raise PTDPError(why)
        if LIVE_EXECUTION_ENABLED is not False or permit.mode == 'live':
            refuse('live execution is not authorized')
        if self._issued.get(permit.report_sha256) is not permit:
            refuse('permit was not issued by this gate')
        if permit.used:
            refuse('permit already used')
        if symbol != permit.symbol or abs(stop - permit.stop) > 1e-9 or abs(target - permit.target) > 1e-9:
            refuse('execution does not match the approved plan (symbol, stop or target changed)')
        if at is not None and permit.valid_until:
            t_at = parse_time(at) if isinstance(at, str) else None
            if t_at and t_at > parse_time(permit.valid_until):
                refuse('approval expired (valid_until passed); revalidate the setup')
        s = 1 if permit.side == 'long' else -1
        if s * (price - stop) <= 0:
            refuse('price is already beyond the stop')
        if abs(price - permit.planned_price) > self.limits['max_entry_deviation_r'] * permit.risk_per_unit:
            refuse('price moved materially from the plan; the approval expired, revalidate')
        dd = 1 - account.equity / account.peak_equity if account.peak_equity else 0.0
        if account.halted or dd >= self.limits['drawdown_halt_pct']:
            refuse('drawdown halt is active')
        if (s * (price - stop)) / price > self.limits['max_stop_pct']:
            refuse('stop distance at the execution price exceeds the limit')
        qty = min(permit.max_qty, size_for_risk(price, stop, account.equity, permit.costs,
                                                self.limits['max_risk_equity_pct'], permit.side))
        if qty <= 0:
            refuse('no quantity fits the risk limit at this price')
        permit.used = True
        self.store.append('execution', permit.report_sha256, {'symbol': symbol, 'price': price, 'qty': qty,
                                                              'stop': stop, 'target': target, 'at': at,
                                                              'mode': permit.mode, 'real_money': False})
        return qty

    def record_outcome(self, sha, outcome):
        """Subsequent outcome (exit, P&L, R) linked to the frozen report."""
        return self.store.append('outcome', sha, outcome)


# ---------------------------------------------------------------- Arabic rendering (protocol order)

def _f(x, nd=2):
    return '—' if x is None else f'{x:,.{nd}f}'


def _pct(x):
    return '—' if x is None else f'{x * 100:.2f}٪'


def render_ar(r):
    """The human-readable Arabic report, in the order of the protocol's template."""
    h = r.get('header', {})
    L = [f'### تنبيه فرصة تداول — {h.get("asset_name", "")} ({h.get("symbol", "")})', '']
    L += [f'- السوق: {h.get("market", "")}، السعر الحالي: {_f(h.get("price"))} {h.get("currency", "")}',
          f'- وقت التحليل: {h.get("analysis_time", "")} ({h.get("timezone", "")})، آخر بيانات مستخدمة: {h.get("data_cutoff", "")}',
          f'- مصدر البيانات: {h.get("data_source", "")}، حالة السوق: {h.get("market_status", "")}',
          f'- نوع الفرصة: {h.get("opportunity_type", "")}، حالة اكتمال النموذج: {h.get("pattern_status", "")}',
          f'- معرف التقرير: `{r.get("report_id", "")}` — الوضع: {r.get("mode", "")}'
          + (f'، البروتوكول التجريبي: `{r["experimental_protocol"]}`' if r.get('experimental_protocol') else ''), '']
    htf = r.get('htf')
    if htf:
        bz, sz = htf['buyer_zone'], htf.get('seller_zone')
        L += ['### أولاً: قراءة الفاصل الكبير — تحديد المكان', '',
              f'- الاتجاه: {htf["trend_ar"]} — الفاصل المعتمد: {htf["timeframe"]}',
              f'- منطقة المشترين: {bz["type_ar"]} بين {_f(bz["lo"])} و{_f(bz["hi"])}' + (f' — {bz["why_ar"]}' if bz.get('why_ar') else ''),
              (f'- أقرب منطقة بائعين: {sz["type_ar"]} بين {_f(sz["lo"])} و{_f(sz["hi"])}' if sz else '- أقرب منطقة بائعين: لا توجد فوق السعر في البيانات المتاحة'),
              f'- حالة المنطقة: {htf["zone_state"]}' + (f' — {htf["zone_state_evidence_ar"]}' if htf.get('zone_state_evidence_ar') else ''),
              f'- البعد عن منطقة المشترين: {_pct(r.get("computed", {}).get("distance_to_buyer_zone_pct"))}، '
              f'وعن منطقة البائعين: {_pct(r.get("computed", {}).get("distance_to_seller_zone_pct"))}']
        if htf.get('tf_alignment_ar'):
            L.append(f'- توافق الفواصل: {htf["tf_alignment_ar"]}')
        L += ['', f'**لماذا هنا؟** {htf["why_here_ar"]}', '']
    g = r.get('golden_rule')
    if g:
        L += ['### ثانياً: القانون الذهبي — تحقق الإيجابية وانتفاء السلبية', '']
        for part, name in (('negation_of_negative', 'انتفاء السلبية'), ('positive', 'تحقق الإيجابية')):
            x = g[part]
            if x['present']:
                L.append(f'**{name}:** {x.get("factor_ar", "")} — {x.get("how_ar", "")} '
                         f'(المستوى {_f(x.get("level"))}، {"بالإغلاق" if x.get("by_close") else "بالاختراق اللحظي"}'
                         f'{"، مكتمل" if x.get("complete", True) else "، قيد التكون"}{"، " + x["at"] if x.get("at") else ""})')
            else:
                L.append(f'**{name}:** {x.get("how_ar") or "غير موجود في هذه الحالة"}')
        L.append('')
    trig, pats = r.get('entry_trigger'), r.get('patterns') or []
    if trig or pats:
        L += ['### ثالثاً: القراءة اللحظية والنظرة الشمولية', '']
        if trig:
            L += [f'**شرط الدخول:** {trig["description_ar"]} ({trig["timeframe"]}، {trig["at"]}، المستوى {_f(trig["level"])})', '']
        for p in pats:
            L += [f'- **{p["name_ar"]}** ({p["timeframe"]}) — الشموع: {"، ".join(p["candles"])}',
                  f'  - التأكيد {_f(p["confirm_level"])}، الإلغاء {_f(p["invalidation_level"])}',
                  f'  - الكميات: {p["volume_ar"]}', f'  - العلاقة بالفاصل الكبير: {p["relation_to_htf_ar"]}']
        if r.get('confluence_ar'):
            L += ['', f'**النظرة الشمولية:** {r["confluence_ar"]}']
        L.append('')
    opp = r.get('opposing_evidence')
    if opp is not None and r.get('decision', {}).get('status') != 'insufficient_data':
        L += ['### رابعاً: الأدلة المعارضة للصفقة', '']
        for o in opp:
            L.append(f'- {o["factor_ar"]} — ' + ('**مانع للدخول**' if o['blocking'] else f'لا يمنع الدخول: {o.get("why_not_blocking_ar", "")}'))
        if not opp:
            L.append('- لم تُذكر أدلة معارضة.')
        L.append('')
    plan = r.get('execution_plan')
    c = r.get('computed', {})
    if plan:
        cur = h.get('currency', '')
        L += ['### خامساً: خطة التنفيذ', '', f'- رأس المال المتاح: {_f(plan["capital"])} {cur}']
        for i, o in enumerate(plan['orders'], 1):
            L.append(f'- الأمر {i}: {o["type"]} عند {_f(o["price"], 4)} بكمية {_f(o["qty"], 4)}' + (f' — {o["validity_ar"]}' if o.get('validity_ar') else ''))
        if plan.get('allocation_rationale_ar'):
            L.append(f'- توزيع الكميات: {plan["allocation_rationale_ar"]}')
        if c.get('scenarios'):
            L.append(f'- متوسط التكلفة عند اكتمال التنفيذ: {_f(c["scenarios"][-1]["avg_entry"], 4)}، إجمالي القيمة مع العمولة: {_f(c.get("total_cost_all_orders"))} {cur}')
        L += [f'- إلغاء الأوامر المعلقة: {plan["cancel_conditions_ar"]}', '']
    risk = r.get('risk')
    if risk:
        st = risk['stop']
        L += ['### سادساً: إدارة المخاطر', '',
              f'- وقف الخسارة: {_f(st["level"], 4)} — {st["reason_ar"]} (يؤكد على {st["confirm_timeframe"]}، '
              f'{"بإغلاق الشمعة" if st["mechanism"] == "close" else "بملامسة السعر"})',
              f'- الفجوات وتجاوز الوقف: {risk["gap_risk_ar"]}']
        if risk.get('portfolio_impact_ar'):
            L.append(f'- أثر الصفقة على المحفظة: {risk["portfolio_impact_ar"]}')
        if c.get('scenarios'):
            L += ['', '| سيناريو التنفيذ | الكمية | متوسط الدخول | المخاطرة/وحدة | الخسارة عند الوقف | من المحفظة | العائد/المخاطرة (قبل التكاليف) | صافي الهدف الأول | العائد/المخاطرة (بعد التكاليف) |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
            n = len(c['scenarios'])
            for x in c['scenarios']:
                name = 'كل الأوامر' if x['orders_filled'] == n and n > 1 else ('الأمر الأول فقط' if x['orders_filled'] == 1 else f'أول {x["orders_filled"]} أوامر')
                L.append(f'| {name} | {_f(x["qty"], 4)} | {_f(x["avg_entry"], 4)} | {_f(x["risk_per_unit"], 4)} | {_f(x["loss_at_stop"])} | '
                         f'{_pct(x["loss_pct_of_equity"])} | {_f(x["rr_gross"])}:1 | {_f(x["reward_first_target_net"])} | {_f(x["rr_net"])}:1 |')
            L.append('')
            L.append('الحساب يفترض الخروج عند سعر الوقف مع الانزلاق؛ الوقف المعتمد على إغلاق الشمعة أو الفجوة قد يسبب خسارة أكبر.')
        L.append('')
    tg = r.get('targets')
    if tg:
        f1 = tg['first']
        L += ['### سابعاً: الأهداف والتدرج في الفواصل', '',
              f'**الهدف الأول:** {_f(f1["price"], 4)} — {f1["rationale_ar"]} (الخروج من {f1["exit_fraction"] * 100:.0f}٪ من الكمية)']
        for x in tg.get('next') or []:
            L.append(f'- هدف تالٍ {_f(x["price"], 4)} ({x.get("timeframe", "")}): {x["condition_ar"]}')
        if tg.get('management_ar'):
            L.append(f'- الإدارة: {tg["management_ar"]}')
        L.append('')
    scn = r.get('scenarios')
    if scn:
        L += ['### ثامناً: السيناريوهات المحتملة', '', f'- الإيجابي: {scn["positive_ar"]}', f'- السلبي: {scn["negative_ar"]}',
              f'- المحايد: {scn["neutral_ar"]}', f'- التنفيذ الجزئي: {scn["partial_fill_ar"]}', '']
    L += ['### تاسعاً: المرجعية المنهجية', '', '| المصطلح | القاعدة | المرجع | التصنيف | العلاقة بالوضع الحالي |', '|---|---|---|---|---|']
    for m in r.get('methodology_refs', []):
        L.append(f'| {m["term"]} | {m.get("rule_id") or "—"} | {m["source"] or "—"} | {m["classification"]} | {m["relation_ar"]} |')
    L.append('')
    dec = r.get('decision', {})
    L += ['### عاشراً: القرار النهائي', '', f'**{STATUS_AR.get(dec.get("status"), dec.get("status"))}**', '']
    L += [f'- {x}' for x in dec.get('reasons_ar', [])]
    gate = c.get('gate', {})
    if gate.get('errors'):
        L += ['', '**البوابة رفضت التقرير:**'] + [f'- `{e}`' for e in gate['errors']]
    if dec.get('status') == 'complete_awaiting_approval' and not gate.get('errors') and c.get('scenarios'):
        x = c['scenarios'][-1]
        L += ['', f'الملخص: دخول {_f(x["avg_entry"], 4)}، الكمية {_f(x["qty"], 4)}، الوقف {_f(r["risk"]["stop"]["level"], 4)}، '
                  f'الهدف الأول {_f(r["targets"]["first"]["price"], 4)}، المخاطرة النقدية {_f(x["loss_at_stop"])} {h.get("currency", "")}، '
                  f'صافي العائد المتوقع عند الهدف الأول {_f(x["reward_first_target_net"])} {h.get("currency", "")}، '
                  f'صلاحية الفرصة حتى {dec.get("valid_until", "")}' + (f'، وتلغى إذا {dec["invalidate_if_ar"]}' if dec.get('invalidate_if_ar') else ''),
              '', f'**{APPROVAL_QUESTION_AR}**']
    L += ['', '_لا يوجد تنفيذ بأموال حقيقية: التداول الحي غير مفعّل._', '']
    return '\n'.join(L)
