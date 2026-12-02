"""V5.2 relevance selection: send the model only applicable rules and compact,
individually citable evidence. The full deterministic evidence is archived in
the case record (never silently dropped): every truncated list reports how many
items were omitted, and the model may page through them with an ``expand``
action.
"""
import json
from pathlib import Path

REGISTRY = json.loads(Path(__file__).with_name('COURSE_RULE_REGISTRY_V08.json').read_text())['rules']
RULE_BY_ID = {r['id']: r for r in REGISTRY}
RULE_FIELDS = ('id', 'term', 'kind', 'condition', 'qualification', 'expert', 'status', 'empirically_validated')
PAGE = 8  # items per page for contacts / obstruction references

VOLUME_RULES = ['volume.definition', 'volume.high', 'volume.above', 'volume.below', 'volume.range', 'volume.cause']
METHOD_RULES = ['method.entry', 'method.stop', 'method.stop5', 'method.confluence']


def relevant_rule_ids(candidate, side, gates=None):
    """Rule selection for the model payload.

    With ``gates=None`` (legacy / characterization): the static side+pattern mapping.

    With ``gates`` (evidence-grounded): a rule is included only when the deterministic
    gate evidence actually exhibits its applicability condition — obstruction rules only
    when opposing references exist, a prior-low/prior-high rule only when a matching
    contact is present, and only ``volume.definition`` among the volume rules (the engine
    gives a comparative ratio, not a "volume candle" identification, so the expert volume
    rules are not grounded). Still not an expert relevance judgement.
    """
    ids = [candidate.get('course_rule')]

    def add(x):
        if x and x in RULE_BY_ID and x not in ids:
            ids.append(x)

    if gates is None:
        if side == 'buy':
            zone = ['zone.buyer', 'zone.current', 'zone.opposite', 'zone.prior_low', 'zone.uptrend', 'zone.broken_high', 'zone.fib']
            obstruction = ['zone.seller', 'zone.prior_high']
        elif side == 'sell':
            zone = ['zone.seller', 'zone.current', 'zone.opposite', 'zone.prior_high', 'zone.downtrend', 'zone.broken_low', 'zone.fib']
            obstruction = ['zone.buyer', 'zone.prior_low']
        else:
            zone = ['zone.buyer', 'zone.seller', 'zone.current', 'zone.opposite']
            obstruction = []
        for x in zone + obstruction + VOLUME_RULES + METHOD_RULES:
            add(x)
        return ids

    # evidence-grounded selection
    zone = gates.get('zone', {}) or {}
    obstruction = gates.get('obstruction', {}) or {}
    contacts = zone.get('contacts', []) or []
    refs = obstruction.get('references', []) or []

    if side == 'buy':
        add('zone.buyer'); add('zone.current'); add('zone.opposite')
    elif side == 'sell':
        add('zone.seller'); add('zone.current'); add('zone.opposite')
    else:
        add('zone.buyer'); add('zone.seller'); add('zone.current'); add('zone.opposite')

    has_low = any(x.get('kind') == 'low' for x in contacts)
    has_high = any(x.get('kind') == 'high' for x in contacts)
    if side == 'buy' and has_low:
        add('zone.prior_low')
    if side == 'sell' and has_high:
        add('zone.prior_high')

    if refs:
        if side == 'buy':
            add('zone.prior_high'); add('zone.seller')
        elif side == 'sell':
            add('zone.prior_low'); add('zone.buyer')

    add('volume.definition')  # the descriptive volume rule; expert volume rules need a "volume candle"

    for x in METHOD_RULES:
        add(x)
    return ids


SHARED_FIELDS = ('expert', 'status', 'empirically_validated')


def compact_rules(ids):
    """Rules with provenance. Fields identical across the supplied rules are stated once in ``shared``."""
    rules = [RULE_BY_ID[i] for i in ids]
    shared = {}
    for k in SHARED_FIELDS:
        vals = {json.dumps(r.get(k)) for r in rules}
        if len(vals) == 1:
            shared[k] = rules[0].get(k)
    docs = {r['source']['document'] for r in rules if isinstance(r.get('source'), dict)}
    if len(docs) == 1:
        shared['source_document'] = docs.pop()
    items = []
    for r in rules:
        it = {k: r[k] for k in RULE_FIELDS if k in r and k not in shared}
        src = r.get('source') or {}
        it['source_lines'] = src.get('lines')
        if 'source_document' not in shared:
            it['source_document'] = src.get('document')
        items.append(it)
    return {'shared': shared, 'items': items}


def _bars_table(bars):
    return {'columns': ['t', 'end', 'o', 'h', 'l', 'c', 'v'], 'rows': [[b['t'], b['end'], b['o'], b['h'], b['l'], b['c'], b['v']] for b in bars]}


def _merge_levels(items, prefix):
    """Merge pivots at the same price/kind across frames into one level with an ID."""
    levels = {}
    for it in items:
        key = (it['kind'], it['price'])
        lv = levels.setdefault(key, {'kind': it['kind'], 'price': it['price'], 'frames': [], 'latest_t': it['t'], 'known_at': it['known_at']})
        if it['frame'] not in lv['frames']:
            lv['frames'].append(it['frame'])
        lv['latest_t'] = max(lv['latest_t'], it['t']); lv['known_at'] = min(lv['known_at'], it['known_at'])
    return list(levels.values())


def build(initial, candidate):
    """Return (sections, catalogue). sections are sent; catalogue holds all pages."""
    g = initial['gates']; side = initial.get('side')
    signal = g['pattern_geometry']['candles'][-1]; ref = candidate['reference']
    contacts = _merge_levels(g['zone'].get('contacts', []), 'zc')
    contacts.sort(key=lambda x: (-x['latest_t'], x['price']))  # most recent first
    obstacles = _merge_levels(g['obstruction'].get('references', []), 'ob')
    obstacles.sort(key=lambda x: (abs(x['price'] - ref), -x['latest_t']))  # nearest to reference first
    for i, x in enumerate(contacts, 1):
        x['id'] = f'zc{i}'
    for i, x in enumerate(obstacles, 1):
        x['id'] = f'ob{i}'
        x['distance_pct'] = round(abs(x['price'] - ref) / ref * 100, 4) if ref else None
    raw_obs = g['obstruction'].get('references', [])
    by_frame = {}
    for x in raw_obs:
        by_frame[str(x['frame'])] = by_frame.get(str(x['frame']), 0) + 1
    catalogue = {'zone.contacts': contacts, 'obstruction.references': obstacles}
    sections = {
        'pattern': {'id': 'pattern', 'state': g['pattern_geometry']['state'], 'rule_ids': g['pattern_geometry']['rule_ids'],
                    'candles': _bars_table(g['pattern_geometry']['candles']), 'side': side, 'side_basis': initial.get('side_basis'),
                    'note': 'geometry check by the same deterministic code that generated the candidate; not expert adjudication'},
        'zone.contacts': {'id': 'zone.contacts', 'deterministic_state': g['zone']['state'], 'rule_ids': g['zone']['rule_ids'],
                          'definition': 'prior pivot lows (buy) / highs (sell) whose price lies inside the signal candle range',
                          'total_levels': len(contacts), 'total_raw_pivots': len(g['zone'].get('contacts', [])),
                          'items': contacts[:PAGE], 'omitted': max(0, len(contacts) - PAGE),
                          **({'reason': g['zone']['reason']} if 'reason' in g['zone'] else {})},
        'obstruction.references': {'id': 'obstruction.references', 'deterministic_state': g['obstruction']['state'],
                                   'definition': f'opposing pivots beyond the reference {ref} on all frames before the signal; nearest first',
                                   'reason': g['obstruction'].get('reason'),
                                   'total_levels': len(obstacles), 'total_raw_pivots': len(raw_obs), 'raw_pivots_by_frame': by_frame,
                                   'price_span': [min((x['price'] for x in obstacles), default=None), max((x['price'] for x in obstacles), default=None)],
                                   'items': obstacles[:PAGE], 'omitted': max(0, len(obstacles) - PAGE)},
        'volume': {'id': 'volume', 'deterministic_state': g['volume']['state'], 'rule_ids': g['volume']['rule_ids'],
                   'observations': g['volume']['observations'], 'reason': g['volume']['reason']},
        'deterministic_gates': {'id': 'deterministic_gates', 'decision': initial.get('decision'),
                                'states': {k: v['state'] for k, v in g.items()}, 'entry_reason': g['entry']['reason']},
    }
    return sections, catalogue


def item_ids(sections):
    ids = set()
    for sid, s in sections.items():
        ids.add(sid)
        for it in s.get('items', []) or []:
            ids.add(it['id'])
        if sid.startswith('frame_'):
            ids.update(f'{sid}:{row[0]}' for row in s['bars']['rows'])
    return ids


def frame_section(frame, bars, source):
    return {'id': f'frame_{frame}', 'frame': frame, 'source': source, 'bars': _bars_table(bars),
            'citation': f'cite the whole frame as frame_{frame} or one bar as frame_{frame}:<t>'}
