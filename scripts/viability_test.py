#!/usr/bin/env python3
"""Viability test: full-data deterministic replay with honest trading metrics.

Walks ALL bars of all 3 symbols (4,338 bars), rotates windows, applies the deterministic qualify
rule, and measures expectancy / profit factor / max drawdown / win rate / avg win & loss / costs.
This establishes whether the underlying hypothesis has ANY edge before attributing value to AI.
Real-money disabled.
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
import zones  # noqa: E402
from paper import Account  # noqa: E402

# PTDP v1.0 (docs/PRE_TRADE_DECISION_PROTOCOL.md): paper.Account.open_long now needs a permit from
# ptdp.Gate for a frozen pre-trade report. This script predates the protocol and opens positions
# without a report, so it is retired until it builds its reports with runtime/ptdp_builder.py.
if __name__ == '__main__':
    raise SystemExit('retired by PTDP v1.0: this script opens trades without a pre-trade report (see runtime/README_PTDP.md)')

DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'
SYMBOLS = ['AAPL', 'MSFT', 'NVDA']


def qualify(bars):
    if len(bars) < 3:
        return None
    last, prev = bars[-1], bars[-2]
    if not (last['c'] > last['o'] and prev['c'] < prev['o'] and last['o'] <= prev['c'] and last['c'] >= prev['o']):
        return None
    lows = zones.swing_points(bars[-40:], 3)['lows']
    if not lows:
        return None
    zone = min(x['price'] for x in lows)
    entry, stop = last['c'], min(last['l'], zone) * 0.995
    sp = (entry - stop) / entry * 100
    if not (0 < sp <= 3.0):
        return None
    return entry, stop, entry * (1 + 3 * sp / 100)


def run():
    acct = Account(cash=10000.0, fee_rate=0.0015, slippage=0.0005)
    prices = {s: None for s in SYMBOLS}
    trades = 0
    for s in SYMBOLS:
        rows = json.load(open(DATA / s / 'dataset.json'))['rows']
        for i in range(3, len(rows)):
            prices[s] = rows[i]['c']
            acct.on_bar(s, rows[i], prices)
            if acct.halted:
                break
            q = qualify(rows[max(0, i - 59):i + 1])
            if q and s not in [p['symbol'] for p in acct.positions.values()]:
                try:
                    acct.open_long(s, q[0], q[1], q[2], rows[i]['t'])
                    trades += 1
                except Exception:
                    pass
    closed = acct.closed_trades
    wins = [t for t in closed if t['pnl'] > 0]
    losses = [t for t in closed if t['pnl'] <= 0]
    gross_win = sum(t['pnl'] for t in wins)
    gross_loss = -sum(t['pnl'] for t in losses)
    pf = (gross_win / gross_loss) if gross_loss > 0 else float('inf')
    expectancy = (sum(t['pnl'] for t in closed) / len(closed)) if closed else 0.0
    # max drawdown via peak-to-trough of equity (approx: use account.drawdown)
    max_dd = acct.drawdown(prices)
    costs = sum(t['fees'] for t in closed)
    return {
        'bars_walked': sum(len(json.load(open(DATA / s / 'dataset.json'))['rows']) for s in SYMBOLS),
        'trades_opened': trades, 'trades_closed': len(closed),
        'wins': len(wins), 'losses': len(losses),
        'win_rate': round(len(wins) / len(closed), 3) if closed else None,
        'expectancy_usd': round(expectancy, 3),
        'profit_factor': round(pf, 3),
        'max_drawdown': round(max_dd, 4),
        'avg_win': round(sum(t['pnl'] for t in wins) / len(wins), 2) if wins else None,
        'avg_loss': round(sum(t['pnl'] for t in losses) / len(losses), 2) if losses else None,
        'execution_costs': round(costs, 2),
        'net_pnl': round(sum(t['pnl'] for t in closed), 2),
        'final_equity': round(acct.equity(prices), 2),
    }


if __name__ == '__main__':
    r = run()
    print(json.dumps(r, indent=2))
    Path('registries/viability_test.json').write_text(json.dumps(r, indent=2) + '\n')
