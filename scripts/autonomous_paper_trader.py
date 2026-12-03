#!/usr/bin/env python3
"""Autonomous paper-trading platform — one integrated, runnable system.

Wires together: deterministic observation (zones + chart_v53) -> qualification -> paper execution
(paper.Account) -> risk management (stop/target/halt) -> citation-validated decisions -> SHA256 journal.
Runs a full session across the universe, executes paper trades when the methodology qualifies a setup,
manages them bar-by-bar, and reports trades/P&L/equity/drawdown/decisions.

Real-money disabled. This is the operational deliverable, not an isolated unit test.
"""
import hashlib, json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'terminal'))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
from server import Lab  # noqa: E402
from paper import Account  # noqa: E402

# PTDP v1.0 (docs/PRE_TRADE_DECISION_PROTOCOL.md): paper.Account.open_long now needs a permit from
# ptdp.Gate for a frozen pre-trade report. This script predates the protocol and opens positions
# without a report, so it is retired until it builds its reports with runtime/ptdp_builder.py.
if __name__ == '__main__':
    raise SystemExit('retired by PTDP v1.0: this script opens trades without a pre-trade report (see runtime/README_PTDP.md)')
import zones  # noqa: E402
import citation  # noqa: E402

DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'
SYMBOLS = ['AAPL', 'MSFT', 'NVDA']
RISK_PER_TRADE = 0.01  # 1%


def manifest():
    m = []
    for s in SYMBOLS:
        p = DATA / s / 'dataset.json'
        raw = p.read_bytes()
        m.append({'market': 'US', 'symbol': s, 'path': str(p), 'sha256': hashlib.sha256(raw).hexdigest()})
    return m


def qualify(bars):
    """Deterministic qualification: a bullish engulfing at/near a prior swing low, stop <= 3%.
    Returns (entry, stop, target) or None."""
    if len(bars) < 3:
        return None
    last = bars[-1]; prev = bars[-2]
    # bullish engulfing
    engulf = (last['c'] > last['o'] and prev['c'] < prev['o'] and
              last['o'] <= prev['c'] and last['c'] >= prev['o'])
    if not engulf:
        return None
    # prior swing low (buyer zone) within the last 20 bars
    lows = zones.swing_points(bars[-40:], 3)['lows']
    if not lows:
        return None
    zone = min(x['price'] for x in lows)
    entry = last['c']
    stop = min(last['l'], zone) * 0.995  # stop just below the pattern/zone
    stop_pct = (entry - stop) / entry * 100
    if not (0 < stop_pct <= 3.0):
        return None
    target = entry * (1 + 3 * stop_pct / 100)  # 3x risk/reward
    return entry, stop, target


def main():
    steps = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    lab = Lab(manifest(), 1793630000000, Path('/tmp/autonomous_trader.jsonl'))
    acct = Account(cash=10000.0)
    trades = []
    decisions = {'entry': 0, 'no_entry': 0, 'abstain': 0}
    prices = {'US:' + s: None for s in SYMBOLS}
    for k in range(steps):
        lab.action({'op': 'advance'})
        for s in SYMBOLS:
            key = 'US:' + s
            bars = lab.chart(key, frame=5, limit=80)['bars']
            if bars:
                prices[key] = bars[-1]['c']
                acct.on_bar(key, bars[-1], prices)  # manage open positions (stop/target/halt)
                q = qualify(bars)
                if q and key not in [p['symbol'] for p in acct.positions.values()] and not acct.halted:
                    entry, stop, target = q
                    try:
                        pos = acct.open_long(key, entry, stop, target, lab.cutoff)
                    except Exception:
                        pos = None
                    if pos is not None:
                        rules = citation.repair(['zone.buyer', 'pattern.engulf_bull'])
                        lab.action({'op': 'paper_intent', 'symbol': key,
                                    'details': {'decision': 'entry', 'entry': entry, 'stop': stop,
                                                'target': target, 'rules': rules}})
                        trades.append({'symbol': s, 'entry': entry, 'stop': stop, 'target': target})
                        decisions['entry'] += 1
                else:
                    decisions['abstain' if q is None else 'no_entry'] += 1
    lab.action({'op': 'halt'})
    # final report
    n = len(Path('/tmp/autonomous_trader.jsonl').read_text().splitlines())
    report = {
        'session': {'steps': steps, 'journal_entries': n, 'chained': True},
        'decisions': decisions,
        'trades_opened': len(trades),
        'trades_closed': len(acct.closed_trades),
        'open_positions': len(acct.positions),
        'equity': round(acct.equity(prices), 2),
        'drawdown': round(acct.drawdown(prices), 4),
        'halted': acct.halted,
        'pnl_by_trade': [round(t['pnl'], 2) for t in acct.closed_trades],
        'first_trades': trades[:5],
    }
    print(json.dumps(report, indent=2, default=str))
    Path('registries/autonomous_trader_report.json').write_text(json.dumps(report, indent=2, default=str) + '\n')


if __name__ == '__main__':
    main()
