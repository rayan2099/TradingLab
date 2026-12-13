"""Chronological replay data, realistic paper account and portfolio guard for ATIE-001.

Causality: the model sees only bars with `end <= tick`. A decision at tick T becomes an order that is filled at the OPEN of the first
bar of that symbol starting at or after T, and that bar is processed only after the tick. Stops are protective: a bar that opens through
the stop fills at the open (gap loss larger than planned); stop wins when stop and target are both inside one bar."""
from __future__ import annotations

import bisect
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "runtime")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from paper import Account, RiskLimitError  # noqa: E402

from atie import calendar as CAL  # noqa: E402
from atie.config import PortfolioConfig  # noqa: E402
from core.market_tools import load_developed_market  # noqa: E402

ET = ZoneInfo("America/New_York")


def iso_et(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, ET).isoformat()


class SessionFilteredMarket:
    """The V1 causal source restricted to the exchange calendar's regular session: bars outside it (post-close prints on early-close days, holidays)
    never reach any frame. 60m is re-aggregated from the filtered 15m bars; the 5m frame is filtered the same way. The V1 engine is not modified."""

    def __init__(self, base):
        from core.deterministic_engine import aggregate_rth_60m_causal
        self._base = base
        keep = lambda bars: [b for b in bars if CAL.in_session(b["t"], b["end"])]
        self.bars_15m = keep(base.bars_15m)
        self.ltf_bars = self.bars_15m if base.ltf_frame == 15 else keep(base.ltf_bars)
        self.ltf_ends = [b["end"] for b in self.ltf_bars]
        self.bars_60m = aggregate_rth_60m_causal(self.bars_15m, cutoff_ms=10 ** 18)
        self.h1_ends = [b["end"] for b in self.bars_60m]
        self.bars_5m = keep(getattr(base, "bars_5m", []))
        self.ends_5m = [b["end"] for b in self.bars_5m]
        self.dropped_out_of_session = len(base.bars_15m) - len(self.bars_15m)

    def __getattr__(self, name):
        return getattr(self._base, name)

    def causal_frames(self, cutoff_ms: int):
        i15, i60 = bisect.bisect_right(self.ltf_ends, cutoff_ms), bisect.bisect_right(self.h1_ends, cutoff_ms)
        i_d = bisect.bisect_right(self._base.daily_ends, cutoff_ms)
        fr = {self._base.ltf_frame: self.ltf_bars[:i15], 60: self.bars_60m[:i60], 1440: self._base.daily_bars[:i_d]}
        if self.bars_5m:
            fr[5] = self.bars_5m[:bisect.bisect_right(self.ends_5m, cutoff_ms)]
        return fr


class ReplayData:
    def __init__(self, data_root: Path, symbols: Sequence[str], start_ms: Optional[int] = None, end_ms: Optional[int] = None):
        self.root, self.symbols = Path(data_root), list(symbols)
        self.market, self.bars15, self.ends = {}, {}, {}
        for s in self.symbols:
            self.market[s] = SessionFilteredMarket(load_developed_market(self.root, s, 15))
            bars = [b for b in self.market[s].bars_15m if (start_ms is None or b["end"] >= start_ms) and (end_ms is None or b["end"] <= end_ms)]
            self.bars15[s], self.ends[s] = bars, [b["end"] for b in bars]
        self.event_times = sorted({e for s in self.symbols for e in self.ends[s]})

    def frames_at(self, symbol: str, cutoff_ms: int):
        return self.market[symbol].causal_frames(cutoff_ms)

    def closed_15m(self, symbol: str, cutoff_ms: int) -> List[Dict[str, Any]]:
        i = bisect.bisect_right(self.market[symbol].ltf_ends, cutoff_ms)
        return self.market[symbol].ltf_bars[:i]

    def bars_ending_at(self, t: int) -> List[Tuple[str, Dict[str, Any]]]:
        out = []
        for s in self.symbols:
            i = bisect.bisect_left(self.ends[s], t)
            if i < len(self.ends[s]) and self.ends[s][i] == t:
                out.append((s, self.bars15[s][i]))
        return out


def is_tick(end_ms: int, tick_minutes: int) -> bool:
    """A decision tick is a completed bar end inside the session, a whole number of tick intervals after the open, strictly before that day's close."""
    d = datetime.fromtimestamp(end_ms / 1000.0, ET)
    s = CAL.session_minutes(d.date().isoformat())
    if s is None:
        return False
    m = d.hour * 60 + d.minute
    return m - s[0] > 0 and (m - s[0]) % tick_minutes == 0 and m < s[1]


def can_decide(end_ms: int) -> bool:
    """A decision may be taken on a completed bar inside the session and strictly before that day's close (the order fills at the next in-session bar open)."""
    d = datetime.fromtimestamp(end_ms / 1000.0, ET)
    s = CAL.session_minutes(d.date().isoformat())
    if s is None:
        return False
    m = d.hour * 60 + d.minute
    return m - s[0] > 0 and m < s[1]


class RealisticAccount(Account):
    """paper.Account with gap-aware exits. Entry, fees, slippage, halt latch and the PTDP permit requirement are inherited unchanged. Sizing is inherited and then limited to what cash can pay for."""

    def size_qty(self, entry, stop, equity=None, price_by_symbol=None):
        """With a tight stop the 1% risk size costs more than the cash held (no leverage), and the permit's cash cap ignored slippage and a higher open, so such an order could never fill
        (found by the TL-MAC-001 transaction: cost 266.68 > cash 266.67). This only ever REDUCES the quantity, at the actual fill price."""
        affordable = self.cash / (entry * (1 + self.slippage) * (1 + self.fee_rate)) * (1 - 1e-9)
        return min(super().size_qty(entry, stop, equity, price_by_symbol), affordable)

    def on_bar(self, symbol, bar, prices):
        events = []
        for pos in list(self.positions.values()):
            if pos["symbol"] != symbol:
                continue
            if bar["o"] <= pos["stop"]:
                self._close(pos, bar["o"], "stop_gap", bar["t"]); events.append(("stop_gap", bar["o"]))
            elif bar["l"] <= pos["stop"]:
                self._close(pos, pos["stop"], "stop_first" if bar["h"] >= pos["target"] else "stop", bar["t"]); events.append(("stop", pos["stop"]))
            elif bar["o"] >= pos["target"]:
                self._close(pos, bar["o"], "target_gap", bar["t"]); events.append(("target", bar["o"]))
            elif bar["h"] >= pos["target"]:
                self._close(pos, pos["target"], "target", bar["t"]); events.append(("target", pos["target"]))
        if self._check_halt(prices):
            events.append(("halt", None))
        return events

    def _close(self, pos, exit_price, reason, closed_at):
        super()._close(pos, exit_price, reason, closed_at)
        self.closed_trades[-1]["ptdp_report_sha256"] = pos.get("ptdp_report_sha256")
        self.closed_trades[-1]["position_id"] = pos["id"]

    def exit_at(self, pid: int, price: float, reason: str, at):
        pos = self.positions.get(pid)
        if pos is not None:
            self._close(pos, price, reason, at)
            return True
        return False


class PortfolioGuard:
    """Host-side risk enforcement beyond paper.Account/PTDP. Tighten-only configuration (see atie.config)."""

    def __init__(self, cfg: PortfolioConfig):
        self.cfg = cfg
        self.day = None
        self.day_start_equity = None
        self.stopped_days: set = set()

    def new_bar_time(self, ms: int, equity: float):
        d = datetime.fromtimestamp(ms / 1000.0, ET).date()
        if d != self.day:
            self.day, self.day_start_equity = d, equity

    def daily_stop_active(self, equity: float) -> bool:
        return self.day_start_equity is not None and equity <= self.day_start_equity * (1 - self.cfg.daily_loss_limit_pct)

    def refuse_reasons(self, account: RealisticAccount, symbol: str, entry: float, stop: float, pending: Dict[str, Any], prices: Dict[str, float]) -> List[str]:
        c, r = self.cfg, []
        eq = account.equity(prices)
        if account.halted:
            r.append("account halted by the 5% drawdown latch")
        if self.daily_stop_active(eq):
            r.append("daily loss limit reached: no new entries today")
        held = {p["symbol"] for p in account.positions.values()} | set(pending)
        if symbol in held:
            r.append(f"{symbol} already has a position or pending order")
        if len(held) >= c.max_open_positions:
            r.append(f"max open positions {c.max_open_positions} reached")
        open_risk = sum(p["qty"] * max(0.0, p["entry_fill"] - p["stop"]) for p in account.positions.values())
        if open_risk >= eq * c.max_total_open_risk_pct:
            r.append("total open risk at its limit")
        gross = sum(p["qty"] * prices.get(p["symbol"], p["entry_fill"]) for p in account.positions.values())
        if gross >= eq * c.max_gross_exposure_pct:
            r.append("gross exposure at its limit (no leverage)")
        if not (0 < stop < entry) or (entry - stop) / entry > c.max_stop_pct:
            r.append("stop must be below entry and within the approved distance")
        return r
