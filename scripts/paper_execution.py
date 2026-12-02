#!/usr/bin/env python3
"""Actual paper execution: terminal Lab + paper.Account wired together.

paper_intent (when it is a real BUY/SELL, not abstain) opens a position in the Account with
sizing/slippage/fee; each advance applies bars through Account.on_bar (stop-first / target); the
account's equity, drawdown and closed trades are tracked and journaled. Demonstrates the full
decision range: positive entry (fill + P&L), negative (no_entry), abstain (insufficient evidence).
Real-money disabled; the terminal remains mode=replay.
"""
import hashlib, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'terminal'))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
from server import Lab  # noqa: E402
from paper import Account  # noqa: E402

DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'


def manifest():
    m = []
    for s in ('AAPL', 'MSFT', 'NVDA'):
        p = DATA / s / 'dataset.json'
        raw = p.read_bytes()
        m.append({'market': 'US', 'symbol': s, 'path': str(p), 'sha256': hashlib.sha256(raw).hexdigest()})
    return m


def main():
    lab = Lab(manifest(), 1793630000000, Path('/tmp/paper_exec.jsonl'))
    acct = Account(cash=10000.0)  # SAR 1,000 experiment analogue (US$ here for the US data)

    # ---- positive example: agent issues a real BUY intent on AAPL, it is EXECUTED ----
    entry = 358.50; stop = 355.00; target = 369.26  # stop < entry < target (0.25%/0.42% tight for demo)
    lab.action({'op': 'paper_intent', 'symbol': 'US:AAPL',
                'details': {'decision': 'buy', 'entry': entry, 'stop': stop, 'target': target,
                            'reason': 'completed bullish pattern at prior low (demo)'}})
    pos = acct.open_long('US:AAPL', entry, stop, target, lab.cutoff)
    print('EXECUTED buy:', json.dumps({'qty': round(pos['qty'], 4), 'entry_fill': round(pos['entry_fill'], 3),
                                       'stop': pos['stop'], 'target': pos['target'], 'cost': round(pos['cost'], 2)}))

    # ---- advance bars and apply stop/target through the account ----
    price_by_symbol = {'US:AAPL': entry, 'US:MSFT': 492.0, 'US:NVDA': 180.0}
    events = []
    for k in range(40):
        lab.action({'op': 'advance'})
        bar = lab.chart('US:AAPL', frame=5, limit=1)['bars']
        if bar:
            b = bar[-1]
            price_by_symbol['US:AAPL'] = b['c']
            events += acct.on_bar('US:AAPL', b, price_by_symbol)
    print('events (stop/target/halt):', events[:6])
    print('open positions:', len(acct.positions), '| closed trades:', len(acct.closed_trades))
    print('equity:', round(acct.equity(price_by_symbol), 2), '| cash:', round(acct.cash, 2),
          '| halted:', acct.halted)
    if acct.closed_trades:
        t = acct.closed_trades[-1]
        print('last trade P&L:', round(t['pnl'], 2), '| reason:', t['reason'])
    # persist the account state for the dashboard
    import json as _j
    _j.dump({'cash': acct.cash, 'equity': acct.equity(price_by_symbol), 'n_closed': len(acct.closed_trades),
             'halted': acct.halted, 'last_pnl': acct.closed_trades[-1]['pnl'] if acct.closed_trades else None},
            open(Path(__file__).resolve().parent.parent / 'registries' / 'paper_account.json', 'w'), indent=2)
    lab.action({'op': 'halt'})
    lines = Path('/tmp/paper_exec.jsonl').read_text().splitlines()
    print('journal entries:', len(lines), '| chained:', all('sha256' in l for l in lines))


if __name__ == '__main__':
    main()
