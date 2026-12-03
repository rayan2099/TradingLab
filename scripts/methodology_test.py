#!/usr/bin/env python3
"""Complete-methodology viability test on the SIP dataset (development partition only).

Qualification = higher-timeframe (daily) market-maker zone + intraday (5m) confirmation pattern +
consolidated volume confirmation. NOT the retired bullish-engulfing-only proxy.

- Zone: a prior daily swing LOW (buyer zone) that price has returned to.
- Confirmation: a bullish 5m engulfing OR a 5m false-break (broken low then close back above).
- Volume: the confirmation bar's volume is in the top third of recent bars (consolidated SIP).
- Entry at confirmation close; stop below the zone low; target 3x risk.

Measures expectancy / profit factor / drawdown / win rate on the development window.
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

DATA = Path.home() / 'TradingLab_Data' / 'alpaca_sip'
SYMBOLS = ['AAPL', 'MSFT', 'NVDA', 'AMZN', 'META', 'GOOGL', 'TSLA', 'AMD', 'JPM', 'XOM',
           'AVGO', 'COST', 'NFLX', 'ADBE', 'CRM', 'INTC', 'DIS', 'KO', 'PEP', 'WMT', 'JNJ', 'PG']
DEV_END = '2026-08-01'


def load(sym, tf):
    d = json.load(open(DATA / sym / f'{tf}.json'))
    return [b for b in d['bars'] if b['t'][:10] < DEV_END]  # development only


def daily_zones(daily):
    """Prior daily swing lows (buyer zones)."""
    bars = [{'t': b['t'], 'o': b['o'], 'h': b['h'], 'l': b['l'], 'c': b['c'], 'v': b['v']} for b in daily]
    return [z['price'] for z in zones.swing_points(bars, 2)['lows']]


def confirm_engulf(bars):
    if len(bars) < 2:
        return False
    last, prev = bars[-1], bars[-2]
    return last['c'] > last['o'] and prev['c'] < prev['o'] and last['o'] <= prev['c'] and last['c'] >= prev['o']


def confirm_false_break(bars):
    # a recent low broken, then close back above
    if len(bars) < 5:
        return False
    recent_low = min(b['l'] for b in bars[-5:-1])
    return bars[-1]['c'] > recent_low and any(b['l'] < recent_low for b in bars[-5:-1])


def volume_confirm(bars):
    """Consolidated volume: confirmation bar in the top third of the last 20 bars."""
    vols = sorted(b['v'] for b in bars[-20:])
    return bars[-1]['v'] >= vols[int(len(vols) * 0.67)]


def run():
    acct = Account(cash=10000.0, fee_rate=0.0015, slippage=0.0005)
    prices = {}
    trades = 0
    for sym in SYMBOLS:
        daily = load(sym, 'daily')
        m5 = load(sym, '5m')
        if not daily or len(m5) < 30:
            continue
        zones_list = daily_zones(daily)
        prices[sym] = m5[-1]['c']
        # walk 5m bars; when price is at/near a daily zone, look for confirmation
        for i in range(25, len(m5)):
            w = m5[i - 24:i + 1]
            prices[sym] = m5[i]['c']
            acct.on_bar(sym, m5[i], prices)
            if acct.halted:
                break
            if sym in [p['symbol'] for p in acct.positions.values()]:
                continue
            near_zone = any(abs(m5[i]['l'] - z) / z < 0.003 for z in zones_list)
            if not near_zone:
                continue
            if not (confirm_engulf(w) or confirm_false_break(w)) or not volume_confirm(w):
                continue
            entry = m5[i]['c']
            zone = min(z for z in zones_list if abs(m5[i]['l'] - z) / z < 0.003)
            stop = zone * 0.997
            sp = (entry - stop) / entry * 100
            if not (0.1 < sp <= 3.0):
                continue
            target = entry * (1 + 3 * sp / 100)
            try:
                acct.open_long(sym, entry, stop, target, m5[i]['t'])
                trades += 1
            except Exception:
                pass
    closed = acct.closed_trades
    wins = [t for t in closed if t['pnl'] > 0]
    losses = [t for t in closed if t['pnl'] <= 0]
    gw = sum(t['pnl'] for t in wins); gl = -sum(t['pnl'] for t in losses)
    return {'symbols_tested': len([s for s in SYMBOLS if load(s, '5m')]),
            'trades': len(closed), 'wins': len(wins), 'losses': len(losses),
            'win_rate': round(len(wins) / len(closed), 3) if closed else None,
            'expectancy_usd': round(sum(t['pnl'] for t in closed) / len(closed), 3) if closed else None,
            'profit_factor': round(gw / gl, 3) if gl > 0 else None,
            'max_drawdown': round(acct.drawdown(prices), 4),
            'net_pnl': round(sum(t['pnl'] for t in closed), 2),
            'fees': round(sum(t['fees'] for t in closed), 2)}


if __name__ == '__main__':
    r = run()
    print(json.dumps(r, indent=2))
    Path('registries/methodology_test_dev.json').write_text(json.dumps(r, indent=2) + '\n')
