"""Deterministic evidence-entailment verification (V5.x repair, open issue #1).

``semantic_v52.validate_conclusion`` checks that cited rule/evidence ids EXIST.
This module checks that a *definitive* gate claim (SUPPORTED / REJECTED) is
actually SUPPORTED BY the cited deterministic evidence — i.e. the geometric
prerequisites the claim rests on are present, and nothing the engine computed
is contradicted.

It deliberately does NOT adjudicate the methodology. Zone identity, volume
classification and "is this *the* buyer zone" are expert calls the deterministic
engine does not make; when a model asserts them the checker returns
``unverifiable`` (geometry present, interpretation not mechanically provable) so
that such a claim can never be silently counted as validated.

Verdicts
    ok            claim is consistent with deterministic evidence (all UNKNOWN,
                  and mechanically entailed definitive claims such as a verified
                  obstruction clearance).
    overclaim     definitive claim whose geometric prerequisite is absent from
                  the cited evidence (or trade direction is UNKNOWN).
    contradicts   definitive claim contradicted by a deterministic fact.
    unverifiable  definitive claim whose geometry is present but whose expert
                  adjudication is not mechanically checkable.

Overall is ``fail`` when any gate is ``overclaim`` or ``contradicts``. This is
fail-closed: it never upgrades a gate; it only catches unsupported claims.
"""
from __future__ import annotations

GATES = ('zone', 'obstruction', 'volume', 'entry')
VERDICTS = ('ok', 'overclaim', 'contradicts', 'unverifiable')


def _verdict(verdict, gate, state, detail):
    return {'gate': gate, 'state': state, 'verdict': verdict, 'detail': detail}


def _has(items, prefix):
    return any(str(e).startswith(prefix) for e in items)


def _bar_close(sections, eid):
    """Return the close of a cited ``frame_<N>:<t>`` bar, or None if not resolvable."""
    if not sections or ':' not in eid:
        return None
    fname, t = eid.split(':', 1)
    sec = sections.get(fname)
    if not sec:
        return None
    for row in sec.get('bars', {}).get('rows', []) or []:
        if str(row[0]) == t:
            return row[5]  # columns: t, end, o, h, l, c, v
    return None


def _clearance_verified(evidence, obstruction_refs, side, sections):
    """True when a cited frame bar closes beyond at least one obstruction reference.

    This is the minimal geometric fact behind "obstruction cleared": a closed
    candle moved beyond an opposing pivot. It does NOT adjudicate that the
    obstruction's effect is gone; that remains an expert call.
    """
    if side not in ('buy', 'sell') or not obstruction_refs or not sections:
        return None  # cannot verify
    closes = [c for c in (_bar_close(sections, e) for e in evidence) if c is not None]
    if not closes:
        return False
    for ref in obstruction_refs:
        price = ref.get('price')
        if price is None:
            continue
        if side == 'buy' and any(c > price for c in closes):
            return True
        if side == 'sell' and any(c < price for c in closes):
            return True
    return False


def _check_zone(gate, side, zone_contacts):
    state = gate['state']
    if state == 'UNKNOWN':
        return _verdict('ok', 'zone', state, 'UNKNOWN is an honest, valid conclusion')
    if side is None:
        return _verdict('overclaim', 'zone', state,
                        'trade direction UNKNOWN; the deterministic engine collected no directional zone evidence')
    has_contact = _has(gate.get('evidence', []), 'zc')
    if not has_contact:
        return _verdict('overclaim', 'zone', state,
                        f'{state} zone claim cites no zone contact (zc*); deterministic evidence has '
                        f'{len(zone_contacts)} contact(s)')
    return _verdict('unverifiable', 'zone', state,
                    f'{len(zone_contacts)} contact(s) available; zone identity is an expert call, not mechanically entailed')


def _check_obstruction(gate, side, obstruction_refs, sections):
    state = gate['state']
    evidence = gate.get('evidence', [])
    if state == 'UNKNOWN':
        return _verdict('ok', 'obstruction', state, 'UNKNOWN is an honest, valid conclusion')
    if side is None:
        return _verdict('overclaim', 'obstruction', state,
                        'trade direction UNKNOWN; obstruction side undefined')
    has_ref = _has(evidence, 'ob')
    has_bar = any(':' in str(e) and str(e).split(':', 1)[0].startswith('frame_') for e in evidence)
    if state == 'SUPPORTED':
        if not has_ref:
            return _verdict('overclaim', 'obstruction', state,
                            f'SUPPORTED (obstruction present) cites no obstruction reference (ob*); '
                            f'deterministic evidence has {len(obstruction_refs)} reference(s)')
        return _verdict('unverifiable', 'obstruction', state,
                        'obstruction presence is an expert call; geometry present but not mechanically entailed')
    # state == 'REJECTED'  (cleared)
    if not has_ref:
        return _verdict('overclaim', 'obstruction', state,
                        'REJECTED (cleared) cites no obstruction reference (ob*) to clear')
    if not has_bar:
        return _verdict('overclaim', 'obstruction', state,
                        'REJECTED (cleared) requires a closed-bar citation (frame_<N>:<t>); none cited')
    cleared = _clearance_verified(evidence, obstruction_refs, side, sections)
    if cleared is True:
        return _verdict('ok', 'obstruction', state, 'closed bar beyond an opposing pivot verified')
    if cleared is False:
        return _verdict('overclaim', 'obstruction', state,
                        'cited bars do not close beyond any obstruction reference')
    return _verdict('unverifiable', 'obstruction', state,
                    'bar cited but clearance not mechanically verifiable (no frame sections supplied)')


def _check_volume(gate, volume_obs):
    state = gate['state']
    if state == 'UNKNOWN':
        return _verdict('ok', 'volume', state, 'UNKNOWN is an honest, valid conclusion')
    ratio = volume_obs.get('ratio')
    classification = volume_obs.get('expert_classification')
    return _verdict('unverifiable', 'volume', state,
                    f'engine provides relative volume only (ratio={ratio}, expert_classification={classification}); '
                    f'definitive volume classification is an expert visual call')


def _check_entry(gate, side, pattern_state, zone_contacts):
    state = gate['state']
    if state == 'UNKNOWN':
        return _verdict('ok', 'entry', state, 'UNKNOWN is an honest, valid conclusion')
    if state == 'REJECTED':
        return _verdict('ok', 'entry', state, 'REJECTED is consistent with fail-closed behaviour')
    # state == 'SUPPORTED'
    if pattern_state == 'REJECTED':
        return _verdict('contradicts', 'entry', state,
                        'entry SUPPORTED but the candidate pattern geometry is REJECTED by the deterministic engine')
    if side is None:
        return _verdict('overclaim', 'entry', state, 'entry SUPPORTED but trade direction is UNKNOWN')
    if not zone_contacts:
        return _verdict('overclaim', 'entry', state,
                        'entry SUPPORTED but the deterministic evidence contains no zone contact to anchor the entry')
    has_zone_ref = any(str(e).startswith('zc') or str(e) == 'zone.contacts' for e in gate.get('evidence', []))
    if not has_zone_ref:
        return _verdict('overclaim', 'entry', state,
                        'entry SUPPORTED must cite a zone contact (zc*) or the zone.contacts section; none cited')
    return _verdict('unverifiable', 'entry', state,
                    'entry SUPPORTED requires zone/obstruction/volume SUPPORTED; this is an expert adjudication, not a mechanical fact')


def check_gate(name, gate, initial, sections=None):
    g = initial.get('gates', {}) if isinstance(initial, dict) else {}
    side = initial.get('side')
    pattern_state = g.get('pattern_geometry', {}).get('state')
    zone_contacts = g.get('zone', {}).get('contacts', []) or []
    obstruction_refs = g.get('obstruction', {}).get('references', []) or []
    volume_obs = g.get('volume', {}).get('observations', {}) or {}

    if name == 'zone':
        return _check_zone(gate, side, zone_contacts)
    if name == 'obstruction':
        return _check_obstruction(gate, side, obstruction_refs, sections)
    if name == 'volume':
        return _check_volume(gate, volume_obs)
    if name == 'entry':
        return _check_entry(gate, side, pattern_state, zone_contacts)
    raise ValueError(f'unknown gate {name!r}')


def check_conclusion(gates, initial, sections=None):
    """Return {overall, gates, failed_gates}. Fail-closed: any overclaim/contradicts fails."""
    results = {}
    for name in GATES:
        if name not in gates:
            results[name] = _verdict('overclaim', name, None, 'gate missing from conclusion')
            continue
        results[name] = check_gate(name, gates[name], initial, sections)
    failed = [n for n, r in results.items() if r['verdict'] in ('overclaim', 'contradicts')]
    return {'overall': 'fail' if failed else 'pass', 'gates': results, 'failed_gates': failed}
