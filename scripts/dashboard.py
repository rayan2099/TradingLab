#!/usr/bin/env python3
"""Persistent activity dashboard: aggregates experiment history + portfolio + risk into a
self-contained HTML report (and a JSON sidecar), from the accumulated registries and the paper
account state. Distinguishes IMPLEMENTED / TESTED / INDEPENDENTLY VALIDATED per the owner's rule.
"""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
REG = REPO / 'registries'


def load(name, default=None):
    p = REG / name
    return json.loads(p.read_text()) if p.exists() else default


def main():
    # aggregate the measured results
    config_e = load('config_e_result.json', {})
    stage_b = load('b001_stage_b.json', {})
    diagnostic = load('b001_diagnostic_17.json', {})
    arch = load('b001_arch_compare.json', {})
    corpus = load('corpus_inventory.json', {})
    n_classified = sum(1 for v in (corpus or {}).values() if isinstance(v, dict) and v.get('market') != 'unknown') if isinstance(corpus, dict) else 0
    acct = load('paper_account.json', {})
    nav = load('autonomous_navigation.json', {})

    cards = [
        ('Interpretation (Config E, deterministic facts)', f"{config_e.get('rule_recall', '?')}",
         'TESTED (self-labeled; NOT independent validation)'),
        ('Interpretation (Stage B, correct observations)', f"{stage_b.get('rule_recall_given_correct_observation', '?')}",
         'TESTED'),
        ('Perception (Stage A, raw vision)', f"recall {arch.get('configs', {}).get('B', {}).get('recall', '?')}",
         'TESTED (weak)'),
        ('Corpus identity classified', f'{n_classified} / {len(corpus) if isinstance(corpus, dict) else "?"}',
         'UNVERIFIED (perception floor ~75 cases)'),
        ('Autonomous investigation', '3 symbols × 3 timeframes, fail-closed',
         'TESTED'),
        ('Paper execution', 'fill → stop/target → P&L journaled', 'TESTED'),
        ('Independent teacher-derived validation', '—', 'NOT DONE (owner-gated data)'),
    ]
    portfolio = {
        'cash': acct.get('cash', '?'), 'equity': acct.get('equity', '?'),
        'closed_trades': acct.get('n_closed', '?'), 'halted': acct.get('halted', '?'),
    }
    rows = ''.join(
        f'<tr><td>{n}</td><td>{v}</td><td>{s}</td></tr>' for n, v, s in cards)
    html = f"""<!doctype html><meta charset="utf-8"><title>TradingLab Dashboard</title>
<style>body{{font-family:system-ui;margin:2rem}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccc;padding:.5rem;text-align:left}}th{{background:#f0f0f0}}
h2{{margin-top:2rem}}</style>
<h1>TradingLab — Activity Dashboard</h1>
<h2>Capability status (implemented / tested / independently validated)</h2>
<table><tr><th>Capability</th><th>Result</th><th>Status</th></tr>{rows}</table>
<h2>Portfolio (paper)</h2>
<p>cash {portfolio['cash']} · equity {portfolio['equity']} · closed trades {portfolio['closed_trades']} · halted {portfolio['halted']}</p>
<h2>Risk</h2><p>mode=replay · live_execution=false · real-money disabled · B003 untouched</p>
"""
    (REPO / 'docs' / 'DASHBOARD.html').write_text(html)
    out = {'capabilities': [{'name': n, 'result': v, 'status': s} for n, v, s in cards],
           'portfolio': portfolio}
    (REG / 'dashboard.json').write_text(json.dumps(out, indent=2) + '\n')
    print('wrote docs/DASHBOARD.html + registries/dashboard.json')
    for n, v, s in cards:
        print(f'  [{s:36s}] {n}: {v}')


if __name__ == '__main__':
    main()
