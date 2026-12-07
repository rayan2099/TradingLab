#!/usr/bin/env python3
"""PTDP-compliant V1 Bullish Fakey autonomous historical paper trader.

Integrates:
- Causal RTH multi-symbol / multi-timeframe replay (5m/15m LTF + 60m/daily HTF)
- Canonical V1 qualification (core/deterministic_engine.py -> qualification_v5 + methodology_v12 + zones)
- Explicit decision interface (DeterministicControlDecisionProvider offline; replaceable by AI)
- Mandatory PTDP v1.0 report & permit gate (practice/ptdp_bridge.py -> runtime/ptdp.py)
- Paper execution, sizing, fees, slippage, stop-first, 5% drawdown halt (runtime/paper.py)
- SHA-256 hash-chained decision & execution journal (runtime/registry.py compatible)

Real-money execution is disabled by design (ptdp.LIVE_EXECUTION_ENABLED = False).
"""
from __future__ import annotations

import argparse
import bisect
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.deterministic_engine import (  # noqa: E402
    DecisionProvider,
    DeterministicControlDecisionProvider,
    aggregate_rth_60m_causal,
    evaluate_v1_setup,
    normalize_daily_bars,
    normalize_rth_bars,
)
from paper import Account, RiskLimitError  # noqa: E402
from ptdp import LIVE_EXECUTION_ENABLED, PTDPError  # noqa: E402
from ptdp_bridge import V1_PROTOCOL, new_gate, report_for_v1_observation  # noqa: E402
from registry import _digest, verify_chain  # noqa: E402

assert LIVE_EXECUTION_ENABLED is False, "Live execution must remain disabled"

SAR_PER_USD = 3.75


class HashChainedJournal:
    """Append-only SHA-256 hash-chained execution journal (verifiable via runtime/registry.verify_chain)."""

    def __init__(self, path: Optional[Path]) -> None:
        self.path = Path(path) if path is not None else None
        self.entries: List[Dict[str, Any]] = []
        self.prev: Optional[str] = None
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists():
                self.path.unlink()

    def append(self, event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        seq = len(self.entries) + 1
        record = {"event": event_type, **payload}
        entry = {"schema": "tradinglab-v1-journal-v1", "seq": seq, "record": record, "prev_sha256": self.prev}
        entry["sha256"] = _digest({"seq": seq, "record": record, "prev_sha256": self.prev})
        self.prev = entry["sha256"]
        self.entries.append(entry)
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n")
        return entry

    def verify(self) -> bool:
        if self.path is not None:
            return verify_chain(self.path)
        prev = None
        for i, e in enumerate(self.entries, 1):
            if e.get("seq") != i or e.get("prev_sha256") != prev:
                return False
            if _digest({"seq": i, "record": e.get("record"), "prev_sha256": prev}) != e.get("sha256"):
                return False
            prev = e.get("sha256")
        return True


def load_symbol_dataset(data_root: Path, symbol: str, ltf_frame: int = 15) -> Dict[str, List[Dict[str, Any]]]:
    """Load raw bars from a per-symbol directory (5m.json / 15m.json / daily.json)."""
    sdir = data_root / symbol
    out: Dict[str, List[Dict[str, Any]]] = {}
    for name in (f"{ltf_frame}m", "15m", "daily"):
        if name in out:
            continue
        fp = sdir / f"{name}.json"
        out[name] = json.loads(fp.read_text(encoding="utf-8")).get("bars", []) if fp.exists() else []
    return out


class CausalSymbolData:
    """Pre-normalized closed bars for one symbol with bisect-based causal slicing."""

    def __init__(
        self,
        symbol: str,
        raw_ltf: Sequence[Dict[str, Any]],
        raw_15m: Sequence[Dict[str, Any]],
        raw_daily: Sequence[Dict[str, Any]],
        ltf_frame: int = 15,
    ) -> None:
        self.symbol = symbol
        self.ltf_frame = ltf_frame
        self.ltf_bars = normalize_rth_bars(raw_ltf, ltf_frame)
        self.bars_15m = self.ltf_bars if ltf_frame == 15 else normalize_rth_bars(raw_15m, 15)
        self.daily_bars = normalize_daily_bars(raw_daily)
        self.ltf_ends = [b["end"] for b in self.ltf_bars]
        self.daily_ends = [b["end"] for b in self.daily_bars]
        self.bars_60m = aggregate_rth_60m_causal(self.bars_15m, cutoff_ms=10**18)
        self.h1_ends = [b["end"] for b in self.bars_60m]

    def causal_frames(self, cutoff_ms: int) -> Dict[int, List[Dict[str, Any]]]:
        """Return only bars strictly closed at or before ``cutoff_ms``."""
        i_ltf = bisect.bisect_right(self.ltf_ends, cutoff_ms)
        i_h1 = bisect.bisect_right(self.h1_ends, cutoff_ms)
        i_d = bisect.bisect_right(self.daily_ends, cutoff_ms)
        return {
            self.ltf_frame: self.ltf_bars[:i_ltf],
            60: self.bars_60m[:i_h1],
            1440: self.daily_bars[:i_d],
        }


def run_v1_paper_session(
    markets: Dict[str, CausalSymbolData],
    *,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    ltf_frame: int = 15,
    starting_cash_usd: float = 1000.0 / SAR_PER_USD,
    max_positions: int = 3,
    fee_rate: float = 0.0015,
    slippage: float = 0.0005,
    out_dir: Optional[Path] = None,
    protocol: str = V1_PROTOCOL,
    decision_provider: Optional[DecisionProvider] = None,
    max_steps: Optional[int] = None,
    data_source: str = "Alpaca SIP historical bars (offline)",
) -> Dict[str, Any]:
    """Execute a strictly causal, PTDP-gated V1 Bullish Fakey paper-trading session."""
    if LIVE_EXECUTION_ENABLED:
        raise RuntimeError("Real-money execution is prohibited")

    provider = decision_provider or DeterministicControlDecisionProvider()
    out_path = Path(out_dir) if out_dir is not None else None
    gate = new_gate(str(out_path / "ptdp") if out_path is not None else None)
    journal = HashChainedJournal(out_path / "journal.jsonl" if out_path is not None else None)

    acct = Account(cash=starting_cash_usd, fee_rate=fee_rate, slippage=slippage)
    costs = {"commission_pct": fee_rate, "slippage_pct": slippage}

    # Build global causal bar-close event timeline
    timeline: List[Tuple[int, str, int]] = []
    for sym, m in sorted(markets.items()):
        for idx, b in enumerate(m.ltf_bars):
            if start_date and b["et_date"] < start_date:
                continue
            if end_date and b["et_date"] > end_date:
                continue
            timeline.append((b["end"], sym, idx))
    timeline.sort()
    if max_steps is not None:
        timeline = timeline[:max_steps]

    journal.append(
        "session_start",
        {
            "real_money": False,
            "protocol": protocol,
            "decision_source": getattr(provider, "source_id", type(provider).__name__),
            "symbols": sorted(markets.keys()),
            "ltf_frame": ltf_frame,
            "starting_cash_usd": round(starting_cash_usd, 4),
            "timeline_events": len(timeline),
        },
    )

    pending: Dict[str, Dict[str, Any]] = {}
    active_sha: Dict[str, str] = {}
    last_prices: Dict[str, float] = {}
    last_trade_day: Dict[str, str] = {}
    counts: Counter[str] = Counter()
    max_dd = 0.0
    equity_curve: List[Dict[str, Any]] = []
    halt_logged = False

    def record_closed_since(prev_idx: int) -> None:
        for tr in acct.closed_trades[prev_idx:]:
            sha = active_sha.pop(tr["symbol"], None)
            counts[f"exit_{tr['reason']}"] += 1
            if sha:
                gate.record_outcome(sha, dict(tr, real_money=False))
            journal.append(
                "position_closed",
                {
                    "symbol": tr["symbol"],
                    "reason": tr["reason"],
                    "entry_fill": round(tr["entry_fill"], 6),
                    "exit_fill": round(tr["exit_fill"], 6),
                    "fees": round(tr["fees"], 4),
                    "pnl": round(tr["pnl"], 4),
                    "opened_at": tr["opened_at"],
                    "closed_at": tr["closed_at"],
                    "ptdp_report_sha256": sha,
                },
            )

    for cutoff_ms, sym, idx in timeline:
        m = markets[sym]
        bar = m.ltf_bars[idx]
        last_prices[sym] = bar["c"]

        # 1) Execute pending approved order at next bar open (single-use permit redemption)
        if sym in pending:
            pend = pending.pop(sym)
            permit = pend["permit"]
            dec = pend["decision"]
            try:
                if acct.halted or len(acct.positions) >= max_positions:
                    raise RiskLimitError("account halted or max_positions reached")
                if sym in {p["symbol"] for p in acct.positions.values()}:
                    raise RiskLimitError("duplicate open position prevented")
                pos = acct.open_long(sym, bar["o"], dec.stop, dec.target, bar["t_iso"], permit=permit)
                active_sha[sym] = permit.report_sha256
                last_trade_day[sym] = bar["et_date"]
                counts["trades_opened"] += 1
                journal.append(
                    "order_filled",
                    {
                        "symbol": sym,
                        "at": bar["t_iso"],
                        "entry_open": bar["o"],
                        "entry_fill": round(pos["entry_fill"], 6),
                        "qty": round(pos["qty"], 6),
                        "stop": pos["stop"],
                        "target": pos["target"],
                        "cost": round(pos["cost"], 4),
                        "ptdp_report_sha256": permit.report_sha256,
                    },
                )
            except (PTDPError, RiskLimitError) as exc:
                counts["fill_refused"] += 1
                journal.append(
                    "fill_refused",
                    {
                        "symbol": sym,
                        "at": bar["t_iso"],
                        "reason": str(exc),
                        "ptdp_report_sha256": permit.report_sha256,
                    },
                )

        # 2) Manage open positions against this closed bar (stop_first / target / drawdown halt)
        if any(p["symbol"] == sym for p in acct.positions.values()):
            prev_closed = len(acct.closed_trades)
            events = acct.on_bar(
                sym,
                {"t": bar["t_iso"], "o": bar["o"], "h": bar["h"], "l": bar["l"], "c": bar["c"], "v": bar["v"]},
                last_prices,
            )
            if len(acct.closed_trades) > prev_closed:
                record_closed_since(prev_closed)
            if any(ev[0] == "halt" for ev in events) and not halt_logged:
                halt_logged = True
                pending.clear()
                counts["drawdown_halts"] += 1
                journal.append(
                    "drawdown_halt",
                    {"at": bar["end_iso"], "drawdown": round(acct.drawdown(last_prices), 6)},
                )

        # 3) Check global drawdown & evaluate closed bar for new setup
        dd_now = acct.drawdown(last_prices)
        max_dd = max(max_dd, dd_now)
        prev_closed = len(acct.closed_trades)
        if acct._check_halt(last_prices):
            if len(acct.closed_trades) > prev_closed:
                record_closed_since(prev_closed)
            if not halt_logged:
                halt_logged = True
                pending.clear()
                counts["drawdown_halts"] += 1
                journal.append("drawdown_halt", {"at": bar["end_iso"], "drawdown": round(dd_now, 6)})

        can_scan = (
            not acct.halted
            and sym not in pending
            and sym not in {p["symbol"] for p in acct.positions.values()}
            and last_trade_day.get(sym) != bar["et_date"]
            and (len(acct.positions) + len(pending)) < max_positions
        )
        if can_scan:
            frames = m.causal_frames(cutoff_ms)
            obs = evaluate_v1_setup(sym, frames, cutoff_ms, ltf_frame=ltf_frame)
            if hasattr(provider, "decide_with_frames"):
                dec = provider.decide_with_frames(obs, frames)
            else:
                dec = provider.decide(obs)
            counts[f"status_{obs.status}"] += 1
            counts[f"decision_{dec.decision}"] += 1

            if obs.status in ("ABSTAIN", "REJECTED"):
                counts[f"reason_{obs.reason_code}"] += 1
                journal.append(
                    "setup_rejected_or_abstained",
                    {
                        "symbol": sym,
                        "at": bar["end_iso"],
                        "status": obs.status,
                        "decision": dec.decision,
                        "reason_code": obs.reason_code,
                        "disqualifiers": list(obs.disqualifiers),
                        "missing_evidence": list(obs.missing_evidence),
                        "decision_source": dec.decision_source,
                        "ai_verified": dec.ai_verified,
                    },
                )
            elif dec.decision == "ENTER":
                eq_now = acct.equity(last_prices)
                st_now = acct.state(last_prices)
                report = report_for_v1_observation(
                    obs,
                    dec,
                    frames[ltf_frame],
                    eq_now,
                    acct.cash,
                    costs,
                    protocol=protocol,
                    risk_pct=acct.risk_per_trade,
                    data_source=data_source,
                )
                review = gate.submit(report, st_now, now=bar["end_iso"])
                counts["ptdp_submitted"] += 1
                if review.ok and review.permit is not None:
                    counts["ptdp_permits_issued"] += 1
                    pending[sym] = {"obs": obs, "decision": dec, "permit": review.permit}
                    journal.append(
                        "ptdp_permit_issued",
                        {
                            "symbol": sym,
                            "at": bar["end_iso"],
                            "ptdp_report_sha256": review.sha256,
                            "entry_ref": dec.entry,
                            "stop": dec.stop,
                            "target": dec.target,
                            "decision_source": dec.decision_source,
                            "ai_verified": dec.ai_verified,
                        },
                    )
                else:
                    counts["ptdp_rejected"] += 1
                    journal.append(
                        "ptdp_rejected",
                        {
                            "symbol": sym,
                            "at": bar["end_iso"],
                            "ptdp_report_sha256": review.sha256,
                            "errors": review.errors,
                        },
                    )

        if bar["last"]:
            equity_curve.append({"date": bar["et_date"], "symbol": sym, "equity_usd": round(acct.equity(last_prices), 4)})

    final_eq = acct.equity(last_prices)
    summary = {
        "real_money": False,
        "live_execution_enabled": LIVE_EXECUTION_ENABLED,
        "protocol": protocol,
        "decision_source": getattr(provider, "source_id", type(provider).__name__),
        "ai_verified": False,
        "symbols": sorted(markets.keys()),
        "ltf_frame": ltf_frame,
        "timeline_events": len(timeline),
        "starting_cash_usd": round(starting_cash_usd, 4),
        "final_cash_usd": round(acct.cash, 4),
        "final_equity_usd": round(final_eq, 4),
        "peak_equity_usd": round(acct.peak_equity, 4),
        "return_pct": round(final_eq / starting_cash_usd - 1.0, 6),
        "max_drawdown_pct": round(max_dd, 6),
        "halted": acct.halted,
        "open_positions": len(acct.positions),
        "closed_trades_count": len(acct.closed_trades),
        "total_fees_usd": round(sum(t["fees"] for t in acct.closed_trades), 4),
        "counts": dict(sorted(counts.items())),
        "closed_trades": acct.closed_trades,
        "ptdp_chain_ok": gate.store.verify_chain(),
        "journal_chain_ok": False,
    }
    journal.append("session_end", {"final_equity_usd": summary["final_equity_usd"], "halted": acct.halted})
    summary["journal_chain_ok"] = journal.verify()
    summary["journal_entries"] = len(journal.entries)
    if out_path is not None:
        out_path.mkdir(parents=True, exist_ok=True)
        (out_path / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Run PTDP-compliant V1 Bullish Fakey offline historical paper trader.")
    ap.add_argument("--data-root", type=Path, default=Path.home() / "TradingLab_Data" / "alpaca_sip")
    ap.add_argument("--symbols", nargs="+", default=["AAPL", "AMD", "NVDA", "MSFT", "TSLA"])
    ap.add_argument("--start", default="2026-06-01")
    ap.add_argument("--end", default="2026-09-30")
    ap.add_argument("--ltf", type=int, default=15, choices=(5, 15))
    ap.add_argument("--cash-usd", type=float, default=1000.0 / SAR_PER_USD)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--max-steps", type=int, default=None)
    args = ap.parse_args()

    markets: Dict[str, CausalSymbolData] = {}
    for sym in args.symbols:
        raw = load_symbol_dataset(args.data_root, sym, ltf_frame=args.ltf)
        markets[sym] = CausalSymbolData(
            sym,
            raw[f"{args.ltf}m"],
            raw["15m"],
            raw["daily"],
            ltf_frame=args.ltf,
        )

    res = run_v1_paper_session(
        markets,
        start_date=args.start,
        end_date=args.end,
        ltf_frame=args.ltf,
        starting_cash_usd=args.cash_usd,
        out_dir=args.out,
        max_steps=args.max_steps,
    )
    print(json.dumps({k: v for k, v in res.items() if k != "closed_trades"}, indent=2, default=str))


if __name__ == "__main__":
    main()
