"""Deterministic paper-execution simulator. No broker, no real money, spot/long only.

Mirrors the Trading Lab hard risk limits in ``user_data/strategies/lab_risk.py``:

* per-trade risk is capped at ``RISK_PER_TRADE`` of current equity, sized so that a
  stopped-out trade (plus the ``FEE_BUFFER`` round-trip buffer) costs about 1% of equity
* a hard ``HARD_DRAWDOWN_LIMIT`` below peak equity exits everything and latches the
  account halted (only a human reset re-enables trading)
* spot, long only, 1x leverage (no shorts, no margin)

Fills are simulated against CLOSED bars only. When a stop and a target both lie inside
one bar's range, the STOP is filled first (conservative for a long). Slippage and a
per-side fee are applied to every fill.

This is the backbone of the SAR 1,000 -> SAR 1,100 experimental objective. It never
authorizes a real order and never claims profitability from a small sample.
"""
from __future__ import annotations

from ptdp import AccountState, PTDPError

RISK_PER_TRADE = 0.01        # a stopped-out trade costs at most ~1% of equity
FEE_BUFFER = 0.003           # round-trip fees + slippage assumed per trade (lab_risk)
HARD_DRAWDOWN_LIMIT = 0.05   # 5% below peak equity -> exit everything, halt (latched)
MAX_TRADE_STOPLOSS = 0.05    # no single trade may risk more than 5% of its stake


class RiskLimitError(ValueError):
    pass


class Account:
    """One symbol-independent account: cash, one or more long positions, and a halt latch."""

    def __init__(self, cash, fee_rate=0.0015, slippage=0.0005,
                 risk_per_trade=RISK_PER_TRADE, fee_buffer=FEE_BUFFER,
                 hard_drawdown=HARD_DRAWDOWN_LIMIT, max_stop=MAX_TRADE_STOPLOSS):
        if cash <= 0:
            raise ValueError('starting cash must be positive')
        self.cash = float(cash)
        self.fee_rate = float(fee_rate)
        self.slippage = float(slippage)
        self.risk_per_trade = float(risk_per_trade)
        self.fee_buffer = float(fee_buffer)
        self.hard_drawdown = float(hard_drawdown)
        self.max_stop = float(max_stop)
        self.peak_equity = float(cash)
        self.halted = False
        self.positions = {}    # id -> position dict
        self.closed_trades = []
        self.halt_events = []
        self._next_id = 1

    # -- equity ------------------------------------------------------------
    def equity(self, price_by_symbol):
        """Cash plus open positions marked to the given last close per symbol."""
        unrealized = 0.0
        for p in self.positions.values():
            price = price_by_symbol.get(p['symbol'])
            if price is None:
                price = p['entry_fill']
            unrealized += p['qty'] * price * (1 - self.slippage) * (1 - self.fee_rate)
        return self.cash + unrealized

    def drawdown(self, price_by_symbol):
        eq = self.equity(price_by_symbol)
        self.peak_equity = max(self.peak_equity, eq)
        if self.peak_equity <= 0:
            return 0.0
        return 1 - eq / self.peak_equity

    # -- sizing ------------------------------------------------------------
    def size_qty(self, entry, stop, equity=None, price_by_symbol=None):
        """Quantity so that a stop-out costs ~risk_per_trade of equity (incl. fee buffer)."""
        if not (0 < stop < entry):
            raise RiskLimitError(f'long stop {stop} must be below entry {entry}')
        stop_pct = (entry - stop) / entry
        if stop_pct > self.max_stop:
            raise RiskLimitError(f'stop distance {stop_pct:.2%} exceeds max {self.max_stop:.2%}')
        if equity is None:
            equity = self.equity(price_by_symbol or {})
        per_unit_risk = stop_pct + self.fee_buffer
        stake = equity * self.risk_per_trade / per_unit_risk
        return stake / entry

    # -- trading -----------------------------------------------------------
    def state(self, price_by_symbol=None):
        """Snapshot for the PTDP gate."""
        prices = price_by_symbol or {}
        eq = self.equity(prices)
        self.peak_equity = max(self.peak_equity, eq)
        open_risk = sum(p['qty'] * max(0.0, p['entry_fill'] - p['stop']) for p in self.positions.values())
        return AccountState(equity=eq, peak_equity=self.peak_equity, cash=self.cash, halted=self.halted, open_risk=open_risk)

    def open_long(self, symbol, entry, stop, target, opened_at, permit=None):
        """Open a market long at entry (with slippage and fee). Rejected while halted.

        PTDP v1.0 gate: ``permit`` must come from ``ptdp.Gate`` for a frozen, valid and approved
        pre-trade report. Without one nothing opens. The permit revalidates price, stop, target,
        expiry and the risk limits at this moment and caps the quantity."""
        if permit is None:
            raise PTDPError('PTDP v1.0: no pre-trade report permit; nothing may be opened without one')
        if self.halted:
            raise RiskLimitError('account is halted; no new trades')
        if not (stop < entry < target):
            raise RiskLimitError('require stop < entry < target for a long')
        allowed = permit.redeem(symbol, entry, stop, target, opened_at, self.state({symbol: entry}))
        qty = min(self.size_qty(entry, stop, price_by_symbol={symbol: entry}), allowed)
        fill = entry * (1 + self.slippage)
        fee = fill * qty * self.fee_rate
        cost = fill * qty + fee
        if cost > self.cash:
            raise RiskLimitError(f'insufficient cash: cost {cost:.2f} > cash {self.cash:.2f}')
        self.cash -= cost
        pos = {'id': self._next_id, 'symbol': symbol, 'qty': qty, 'entry': entry,
               'entry_fill': fill, 'stop': stop, 'target': target, 'cost': cost,
               'opened_at': opened_at, 'ptdp_report_sha256': permit.report_sha256}
        self._next_id += 1
        self.positions[pos['id']] = pos
        return pos

    def _close(self, pos, exit_price, reason, closed_at):
        fill = exit_price * (1 - self.slippage)
        fee = fill * pos['qty'] * self.fee_rate
        proceeds = fill * pos['qty'] - fee
        pnl = proceeds - pos['cost']
        self.cash += proceeds
        self.closed_trades.append({'symbol': pos['symbol'], 'qty': pos['qty'],
                                   'entry_fill': pos['entry_fill'], 'exit_fill': fill,
                                   'stop': pos['stop'], 'target': pos['target'],
                                   'fees': pos['entry_fill'] * pos['qty'] * self.fee_rate + fee,
                                   'pnl': pnl, 'reason': reason, 'opened_at': pos['opened_at'],
                                   'closed_at': closed_at})
        del self.positions[pos['id']]

    def on_bar(self, symbol, bar, prices):
        """Apply one closed bar. Returns list of (trade, halt) events that occurred."""
        events = []
        for pos in list(self.positions.values()):
            if pos['symbol'] != symbol:
                continue
            if bar['l'] <= pos['stop'] and bar['h'] >= pos['target']:
                self._close(pos, pos['stop'], 'stop_first', bar['t'])  # conservative
                events.append(('stop', pos['stop']))
            elif bar['l'] <= pos['stop']:
                self._close(pos, pos['stop'], 'stop', bar['t'])
                events.append(('stop', pos['stop']))
            elif bar['h'] >= pos['target']:
                self._close(pos, pos['target'], 'target', bar['t'])
                events.append(('target', pos['target']))
        halted = self._check_halt(prices)
        if halted:
            events.append(('halt', None))
        return events

    def _check_halt(self, prices):
        if self.halted:
            return False
        dd = self.drawdown(prices)
        if dd >= self.hard_drawdown:
            self.halt(prices)
            return True
        return False

    def halt(self, prices):
        """Exit every open position at the last price and latch the account halted."""
        self.halted = True
        for pos in list(self.positions.values()):
            price = prices.get(pos['symbol'], pos['entry_fill'])
            self._close(pos, price, 'risk_halt_max_drawdown', None)
        self.halt_events.append({'drawdown': self.drawdown(prices), 'equity': self.equity(prices),
                                 'peak_equity': self.peak_equity})
