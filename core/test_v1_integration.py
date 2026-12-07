"""Offline integration tests for canonical V1 qualification and PTDP-compliant paper trading."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.deterministic_engine import (  # noqa: E402
    DeterministicControlDecisionProvider,
    aggregate_rth_60m_causal,
    causal_pivots_k1,
    detect_broken_high_buyer_zones,
    evaluate_v1_setup,
    normalize_daily_bars,
    normalize_rth_bars,
)
from paper import Account  # noqa: E402
from ptdp import LIVE_EXECUTION_ENABLED, PTDPError  # noqa: E402
from registry import verify_chain  # noqa: E402
from v1_paper_trader import CausalSymbolData, run_v1_paper_session  # noqa: E402

ET = ZoneInfo("America/New_York")


def _rth_bar(d: date, hour: int, minute: int, o: float, h: float, l: float, c: float, v: float = 10_000.0) -> dict:
    dt_et = datetime(d.year, d.month, d.day, hour, minute, tzinfo=ET)
    dt_utc = dt_et.astimezone(timezone.utc)
    return {"t": dt_utc.isoformat().replace("+00:00", "Z"), "o": o, "h": h, "l": l, "c": c, "v": v}


def _daily_bar(d: date, o: float, h: float, l: float, c: float, v: float = 100_000.0) -> dict:
    return {"t": f"{d.isoformat()}T05:00:00Z", "o": o, "h": h, "l": l, "c": c, "v": v}


def _build_uptrend_daily_with_broken_high(n_days: int = 18, start: date = date(2026, 6, 1)) -> tuple[list[dict], list[date]]:
    """Build causal daily bars in an uptrend with a confirmed k=1 broken-high zone around [99.5, 102.0]."""
    days: list[dict] = []
    dates: list[date] = []
    d = start
    while len(dates) < n_days:
        if d.weekday() < 5:
            dates.append(d)
        d += timedelta(days=1)

    # Construct clear higher highs & higher lows, with pivot high at index 4 (hi=102.0, lo=99.5),
    # confirmation at index 5, closing break at index 8 (c=103.5), departure at index 9 (h=105.0),
    # and remaining bars staying >= 100.0 (zone intact).
    specs = [
        (95.0, 96.0, 94.5, 95.8),
        (95.8, 97.5, 95.2, 97.0),
        (97.0, 99.0, 96.5, 98.5),
        (98.5, 100.5, 98.0, 100.0),
        (100.0, 102.0, 99.5, 101.2),  # idx 4: swing high [99.5, 102.0]
        (101.2, 101.4, 98.2, 98.8),   # idx 5: swing low confirm + swing low
        (98.8, 100.2, 98.5, 99.8),    # idx 6
        (99.8, 101.8, 99.6, 101.5),   # idx 7
        (101.5, 104.0, 101.0, 103.5), # idx 8: closing break above 102.0
        (103.5, 105.5, 102.5, 104.8), # idx 9: departure above 102.0 (no gap required)
        (104.8, 106.0, 103.0, 105.2), # idx 10
        (105.2, 107.0, 104.5, 106.5), # idx 11: higher swing high (nearest unbroken resistance >= 2R)
        (106.5, 106.8, 104.2, 104.8), # idx 12
        (104.8, 105.0, 102.8, 103.2), # idx 13
        (103.2, 103.4, 101.5, 102.1), # idx 14
        (102.1, 102.3, 100.8, 101.6), # idx 15: pullback into broken-high zone [99.5, 102.0]
        (101.6, 102.1, 101.0, 101.8), # idx 16
        (101.8, 102.2, 101.1, 101.9), # idx 17
    ]
    for dt, (o, h, l, c) in zip(dates, specs):
        days.append(_daily_bar(dt, o, h, l, c))
    return days, dates


def _full_15m_session(d: date, o_px: float = 101.5, c_px: float | None = None) -> list[dict]:
    """26 contiguous 15m RTH bars for a session moving smoothly from o_px to c_px."""
    if c_px is None:
        c_px = o_px
    bars = []
    for k in range(26):
        mins = 9 * 60 + 30 + k * 15
        hh, mm = divmod(mins, 60)
        b_o = o_px + (c_px - o_px) * (k / 26.0)
        b_c = o_px + (c_px - o_px) * ((k + 1) / 26.0)
        hi = max(b_o, b_c) + 0.15
        lo = min(b_o, b_c) - 0.15
        bars.append(_rth_bar(d, hh, mm, round(b_o, 4), round(hi, 4), round(lo, 4), round(b_c, 4)))
    return bars


def _build_synthetic_fakey_market(
    symbol: str,
    *,
    start: date = date(2026, 6, 1),
    stop_wide_pct: float | None = None,
    cross_session_fakey: bool = False,
    exit_mode: str = "target",
    downtrend_htf: bool = False,
    near_seller_wall: bool = False,
) -> tuple[CausalSymbolData, int]:
    """Construct a complete causal synthetic dataset for one symbol and return (market, signal_cutoff_ms)."""
    daily_raw, dates = _build_uptrend_daily_with_broken_high(18, start=start)
    if downtrend_htf:
        # Reverse prices downward so daily trend is 'down'
        daily_raw = [
            _daily_bar(dates[i], 130 - i * 1.5, 131 - i * 1.5, 128 - i * 1.5, 129 - i * 1.5)
            for i in range(len(dates))
        ]
    elif near_seller_wall:
        # Add an unbroken high just above entry (103.2) on the day before signal
        daily_raw[-3] = _daily_bar(dates[-3], 102.5, 103.3, 102.0, 102.6)
        daily_raw[-2] = _daily_bar(dates[-2], 102.6, 102.9, 101.5, 101.8)

    bars_15m: list[dict] = []
    for dt, day_row in zip(dates[:-2], daily_raw[:-2]):
        bars_15m.extend(_full_15m_session(dt, float(day_row["o"]), float(day_row["c"])))

    sig_day = dates[-2]
    next_day = dates[-1]

    # Signal day: first 6 bars flat around 101.8, then Bullish Fakey at bars 6..9 (11:00..11:45 ET)
    # Zone is [99.5, 102.0]; mother low touches <= 102.0, confirm closes > mother high (102.4).
    sess = _full_15m_session(sig_day, 101.8, 101.8)
    if stop_wide_pct is not None:
        # Make observed low deep enough that stop_pct > 3%
        mother_l, mother_h = 101.5, 102.4
        fake_l = round(102.5 * (1.0 - stop_wide_pct / 100.0), 4)
        sess[6] = _rth_bar(sig_day, 11, 0, 101.9, mother_h, mother_l, 102.0)
        sess[7] = _rth_bar(sig_day, 11, 15, 102.0, 102.2, 101.6, 101.9)
        sess[8] = _rth_bar(sig_day, 11, 30, 101.8, 102.1, fake_l, 101.6)
        sess[9] = _rth_bar(sig_day, 11, 45, 101.7, 102.6, 101.6, 102.5)
    elif cross_session_fakey:
        # Place mother + inside at 15:30, 15:45 of sig_day and downside break + confirm at 09:30, 09:45 of next_day
        sess[-2] = _rth_bar(sig_day, 15, 30, 101.9, 102.4, 101.4, 102.0)
        sess[-1] = _rth_bar(sig_day, 15, 45, 102.0, 102.3, 101.6, 101.9)
    else:
        # Tight valid Fakey: mother [101.4, 102.4], inside [101.6, 102.2], fake break 101.1, confirm close 102.5
        # stop_pct = (102.5 - 101.1) / 102.5 = 1.366% <= 3%, 2R target = 105.3
        sess[6] = _rth_bar(sig_day, 11, 0, 101.9, 102.4, 101.4, 102.0)
        sess[7] = _rth_bar(sig_day, 11, 15, 102.0, 102.2, 101.6, 101.9)
        sess[8] = _rth_bar(sig_day, 11, 30, 101.9, 102.1, 101.1, 101.5)
        sess[9] = _rth_bar(sig_day, 11, 45, 101.6, 102.7, 101.5, 102.5)

    # Bar 10 (12:00 ET) = next-open fill bar + exit bar behavior
    if not cross_session_fakey:
        if exit_mode == "target":
            sess[10] = _rth_bar(sig_day, 12, 0, 102.55, 102.9, 102.2, 102.8)
            sess[11] = _rth_bar(sig_day, 12, 15, 102.8, 105.6, 102.6, 105.5)  # hits 2R target ~105.3
        elif exit_mode == "stop_first":
            sess[10] = _rth_bar(sig_day, 12, 0, 102.55, 102.8, 102.2, 102.6)
            sess[11] = _rth_bar(sig_day, 12, 15, 102.6, 106.0, 100.8, 105.5)  # touches BOTH stop (101.1) and target (105.3)
        elif exit_mode == "stop":
            sess[10] = _rth_bar(sig_day, 12, 0, 102.55, 102.7, 102.2, 102.3)
            sess[11] = _rth_bar(sig_day, 12, 15, 102.3, 102.4, 100.9, 101.0)  # hits stop 101.1
    bars_15m.extend(sess)

    next_sess = _full_15m_session(next_day, 105.5 if exit_mode == "target" else 101.0)
    if cross_session_fakey:
        next_sess[0] = _rth_bar(next_day, 9, 30, 101.9, 102.1, 101.1, 101.5)
        next_sess[1] = _rth_bar(next_day, 9, 45, 101.6, 102.7, 101.5, 102.5)
    bars_15m.extend(next_sess)

    mkt = CausalSymbolData(symbol, bars_15m, bars_15m, daily_raw, ltf_frame=15)
    cutoff_bar = mkt.ltf_bars[-43] if not cross_session_fakey else mkt.ltf_bars[-25]
    return mkt, cutoff_bar["end"]


class TestV1CanonicalAndLifecycle(unittest.TestCase):
    def test_broken_high_departure_does_not_require_full_gap(self):
        days_raw, _ = _build_uptrend_daily_with_broken_high(14)
        days = normalize_daily_bars(days_raw)
        cutoff = days[-1]["end"]
        zones = detect_broken_high_buyer_zones(days, "daily", cutoff)
        self.assertTrue(any(abs(z["hi"] - 102.0) < 1e-6 for z in zones))

        # Verify equal highs are permitted in k=1 pivot detection
        pivs = causal_pivots_k1(days[:6], days[5]["end"])["highs"]
        self.assertTrue(any(abs(p["hi"] - 102.0) < 1e-6 for p in pivs))

    def test_valid_qualifies_and_rejects_invalid_variants(self):
        mkt_ok, cutoff_ok = _build_synthetic_fakey_market("SYN_OK")
        obs_ok = evaluate_v1_setup("SYN_OK", mkt_ok.causal_frames(cutoff_ok), cutoff_ok, ltf_frame=15)
        self.assertEqual(obs_ok.status, "QUALIFIED")
        self.assertTrue(obs_ok.eligible)
        self.assertLessEqual(obs_ok.stop_pct, 3.0)
        self.assertEqual(DeterministicControlDecisionProvider().decide(obs_ok).decision, "ENTER")

        # Stop > 3.0% rejected
        mkt_wide, cutoff_wide = _build_synthetic_fakey_market("SYN_WIDE", stop_wide_pct=4.5)
        obs_wide = evaluate_v1_setup("SYN_WIDE", mkt_wide.causal_frames(cutoff_wide), cutoff_wide, ltf_frame=15)
        self.assertEqual(obs_wide.status, "REJECTED")
        self.assertIn("STOP_GT_3.0PCT", obs_wide.disqualifiers)
        self.assertEqual(DeterministicControlDecisionProvider().decide(obs_wide).decision, "NO_TRADE")

        # Cross-session Fakey rejected (not a valid intraday Fakey)
        mkt_cross, cutoff_cross = _build_synthetic_fakey_market("SYN_CROSS", cross_session_fakey=True)
        obs_cross = evaluate_v1_setup("SYN_CROSS", mkt_cross.causal_frames(cutoff_cross), cutoff_cross, ltf_frame=15)
        self.assertEqual(obs_cross.status, "NO_CANDIDATE")

        # HTF downtrend negativity rejected
        mkt_down, cutoff_down = _build_synthetic_fakey_market("SYN_DOWN", downtrend_htf=True)
        obs_down = evaluate_v1_setup("SYN_DOWN", mkt_down.causal_frames(cutoff_down), cutoff_down, ltf_frame=15)
        self.assertEqual(obs_down.status, "REJECTED")
        self.assertIn("HTF_NEGATIVITY_PRESENT", obs_down.disqualifiers)

        # Opposing seller zone < 2R rejected
        mkt_wall, cutoff_wall = _build_synthetic_fakey_market("SYN_WALL", near_seller_wall=True)
        obs_wall = evaluate_v1_setup("SYN_WALL", mkt_wall.causal_frames(cutoff_wall), cutoff_wall, ltf_frame=15)
        self.assertEqual(obs_wall.status, "REJECTED")
        self.assertIn("OPPOSING_SELLER_LT_2R_POLICY", obs_wall.disqualifiers)

        # Synthetic inner-SZ inside BZ: BZ idx 4 = [99.5, 103.0] (broken by idx 8 c=103.5 > 103.0),
        # with unbroken daily pivot high idx 14 = [102.7, 102.95] inside [99.5, 103.0] and above entry 102.5
        days_w, dts_w = _build_uptrend_daily_with_broken_high(18)
        days_w[4] = _daily_bar(dts_w[4], 100.0, 103.0, 99.5, 101.2)
        days_w[13] = _daily_bar(dts_w[13], 102.5, 102.8, 101.8, 102.1)
        days_w[14] = _daily_bar(dts_w[14], 102.1, 102.95, 101.5, 102.7)
        days_w[15] = _daily_bar(dts_w[15], 102.7, 102.75, 100.8, 101.6)
        mkt_in_sz = CausalSymbolData("SYN_INSZ", mkt_ok.ltf_bars, mkt_ok.bars_60m, days_w, ltf_frame=15)
        obs_in_sz = evaluate_v1_setup("SYN_INSZ", mkt_in_sz.causal_frames(cutoff_ok), cutoff_ok, ltf_frame=15)
        self.assertEqual(obs_in_sz.status, "REJECTED")
        self.assertIn("CONFLICTING_SELLER_INSIDE_BUYER_ZONE", obs_in_sz.disqualifiers)

        # V1 ruling: extreme zone width without hard disqualifiers escalates to ABSTAIN (uncertainty policy)
        days_amb, dts_amb = _build_uptrend_daily_with_broken_high(18)
        days_amb[4] = _daily_bar(dts_amb[4], 93.0, 102.0, 92.5, 101.2)  # [92.5, 102.0] = 9.31% wide (>8%), zero SZ overlap
        mkt_amb = CausalSymbolData("SYN_AMB", mkt_ok.ltf_bars, mkt_ok.bars_60m, days_amb, ltf_frame=15)
        obs_amb = evaluate_v1_setup("SYN_AMB", mkt_amb.causal_frames(cutoff_ok), cutoff_ok, ltf_frame=15)
        self.assertEqual(obs_amb.status, "ABSTAIN")
        self.assertEqual(obs_amb.reason_code, "UNRESOLVED_EXTREME_ZONE_AMBIGUITY")
        self.assertEqual(DeterministicControlDecisionProvider().decide(obs_amb).decision, "ABSTAIN")

        # V1 ruling: execution_stop > 3% while pattern_stop (mother_high) <= 3% rejects on EXECUTION_STOP_RISK_GT_3.0PCT
        mkt_split, cut_split = _build_synthetic_fakey_market("SYN_SPLIT")
        # Construct confirm close far above mother_high=102.4 (mother_high - obs_low)/mother_high <= 3%, (confirm_close - obs_low)/confirm_close > 3%
        f_split = mkt_split.causal_frames(cut_split)
        ltf_sp = [dict(b) for b in f_split[15]]
        # mother_high=102.4, obs_low=99.6 -> mother_pct = (102.4 - 99.6)/102.4 = 2.734% <= 3%
        # confirm_close=103.5 -> exec_pct = (103.5 - 99.6)/103.5 = 3.768% > 3%
        ltf_sp[-2]["l"] = 99.6
        ltf_sp[-1]["h"] = 103.8
        ltf_sp[-1]["c"] = 103.5
        f_split[15] = ltf_sp
        obs_sp = evaluate_v1_setup("SYN_SPLIT", f_split, cut_split, ltf_frame=15)
        self.assertLessEqual(obs_sp.pattern_stop_pct, 3.0)
        self.assertGreater(obs_sp.stop_pct, 3.0)
        self.assertNotIn("STOP_GT_3.0PCT", obs_sp.disqualifiers)
        self.assertIn("EXECUTION_STOP_RISK_GT_3.0PCT", obs_sp.disqualifiers)

    def test_abstains_on_insufficient_htf_evidence(self):
        d0 = date(2026, 6, 1)
        bars_15m = _full_15m_session(d0)
        daily = [_daily_bar(d0, 100.0, 101.0, 99.0, 100.5)]
        mkt = CausalSymbolData("SYN_SHORT", bars_15m, bars_15m, daily, ltf_frame=15)
        cutoff = mkt.ltf_bars[-1]["end"]
        obs = evaluate_v1_setup("SYN_SHORT", mkt.causal_frames(cutoff), cutoff, ltf_frame=15)
        self.assertEqual(obs.status, "ABSTAIN")
        self.assertEqual(DeterministicControlDecisionProvider().decide(obs).decision, "ABSTAIN")

    def test_no_lookahead_truncation_invariance(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_NLA")
        full_obs = evaluate_v1_setup("SYN_NLA", mkt.causal_frames(cutoff), cutoff, ltf_frame=15)

        trunc_15m = [b for b in mkt.ltf_bars if b["end"] <= cutoff]
        trunc_daily = [b for b in mkt.daily_bars if b["end"] <= cutoff]
        trunc_60m = aggregate_rth_60m_causal(trunc_15m, cutoff)
        trunc_frames = {15: trunc_15m, 60: trunc_60m, 1440: trunc_daily}
        trunc_obs = evaluate_v1_setup("SYN_NLA", trunc_frames, cutoff, ltf_frame=15)

        self.assertEqual(full_obs.status, trunc_obs.status)
        self.assertEqual(full_obs.entry_ref, trunc_obs.entry_ref)
        self.assertEqual(full_obs.stop_ref, trunc_obs.stop_ref)
        self.assertEqual(full_obs.buyer_zone, trunc_obs.buyer_zone)
        self.assertEqual(full_obs.disqualifiers, trunc_obs.disqualifiers)

    def test_missing_permit_refused_and_duplicate_permit_blocked(self):
        from practice.ptdp_bridge import new_gate, report_for_v1_observation

        acct = Account(cash=1000.0)
        with self.assertRaises(PTDPError):
            acct.open_long("SYN_A", 102.5, 101.1, 105.3, "2026-06-23T16:00:00+00:00", permit=None)

        mkt, cutoff = _build_synthetic_fakey_market("SYN_DUP")
        frames = mkt.causal_frames(cutoff)
        obs = evaluate_v1_setup("SYN_DUP", frames, cutoff, ltf_frame=15)
        dec = DeterministicControlDecisionProvider().decide(obs)
        gate = new_gate()
        costs = {"commission_pct": acct.fee_rate, "slippage_pct": acct.slippage}
        rep = report_for_v1_observation(obs, dec, frames[15], 1000.0, 1000.0, costs)
        rv = gate.submit(rep, acct.state({"SYN_DUP": dec.entry}), now=obs.pattern["sequence_bars"][-1]["end_iso"])
        self.assertIsNotNone(rv.permit)
        fill_at = mkt.ltf_bars[-42]["t_iso"]
        acct.open_long("SYN_DUP", dec.entry, dec.stop, dec.target, fill_at, permit=rv.permit)
        with self.assertRaises(PTDPError):
            acct.open_long("SYN_DUP", dec.entry, dec.stop, dec.target, fill_at, permit=rv.permit)

    def test_end_to_end_lifecycle_target_stop_first_halt_and_journals(self):
        self.assertFalse(LIVE_EXECUTION_ENABLED)
        mkt_win, _ = _build_synthetic_fakey_market("SYN_WIN", exit_mode="target")
        mkt_stop_first, _ = _build_synthetic_fakey_market("SYN_SF", start=date(2026, 6, 4), exit_mode="stop_first")
        # Insufficient history symbol triggers ABSTAIN
        d_short = date(2026, 6, 22)
        bars_short = _full_15m_session(d_short)
        mkt_abstain = CausalSymbolData("SYN_ABS", bars_short, bars_short, [_daily_bar(d_short, 100, 101, 99, 100)], ltf_frame=15)

        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            res = run_v1_paper_session(
                {"SYN_WIN": mkt_win, "SYN_SF": mkt_stop_first, "SYN_ABS": mkt_abstain},
                ltf_frame=15,
                starting_cash_usd=1000.0,
                out_dir=out,
            )
            self.assertFalse(res["real_money"])
            self.assertEqual(res["decision_source"], "deterministic_control_v1")
            self.assertTrue(res["ptdp_chain_ok"])
            self.assertTrue(res["journal_chain_ok"])
            self.assertGreaterEqual(res["counts"].get("status_ABSTAIN", 0), 1)
            self.assertEqual(res["counts"].get("ptdp_permits_issued"), 2)
            self.assertEqual(res["closed_trades_count"], 2)

            reasons = {t["symbol"]: t["reason"] for t in res["closed_trades"]}
            self.assertEqual(reasons["SYN_WIN"], "target")
            self.assertEqual(reasons["SYN_SF"], "stop_first")
            self.assertGreater(res["total_fees_usd"], 0.0)

            # Verify journal file passes registry.verify_chain and fails when tampered
            jpath = out / "journal.jsonl"
            self.assertTrue(verify_chain(jpath))
            lines = jpath.read_text(encoding="utf-8").splitlines()
            tampered = json.loads(lines[0])
            tampered["record"]["event"] = "tampered"
            lines[0] = json.dumps(tampered)
            jpath.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.assertFalse(verify_chain(jpath))

    def test_drawdown_halt_enforcement(self):
        # 8 sequential 1% stop-outs across staggered dates; account must latch halted at >=5% drawdown
        # and prevent later symbols from opening.
        mkts = {}
        for i in range(8):
            sym = f"SYN_DD_{i}"
            mkt, _ = _build_synthetic_fakey_market(sym, start=date(2026, 6, 1) + timedelta(days=3 * i), exit_mode="stop")
            mkts[sym] = mkt

        with tempfile.TemporaryDirectory() as td:
            res = run_v1_paper_session(
                mkts,
                ltf_frame=15,
                starting_cash_usd=1000.0,
                out_dir=Path(td),
            )
            self.assertTrue(res["halted"])
            self.assertGreaterEqual(res["max_drawdown_pct"], 0.05)
            self.assertEqual(res["counts"].get("drawdown_halts"), 1)
            self.assertLess(res["closed_trades_count"], 8)
            self.assertEqual(res["open_positions"], 0)
            self.assertTrue(res["ptdp_chain_ok"])
            self.assertTrue(res["journal_chain_ok"])

    def test_rejects_fakey_outside_zone_despite_pre_breakout_bars(self):
        # Reproduces the A01-CASE-06 (SITM) chronological defect: pre-breakout bars inside the
        # last 8 LTF bars touched [99.5, 102.0], while the actual breakout closed after those bars
        # and the entire Fakey sequence formed strictly above 102.0 (lo=103.5 > 102.0).
        daily_raw, dates = _build_uptrend_daily_with_broken_high(13, start=date(2026, 6, 1))
        daily_raw = daily_raw[:12]
        sig_d = dates[11]
        bars_15m = _full_15m_session(dates[10], o_px=100.5, c_px=101.8)
        # On sig_d, 09:30..10:15 trade at 101.2 (inside [99.5, 102.0]), 10:30..11:15 break above 102.0 to 103.5,
        # and Fakey runs 11:30..12:15 strictly above 103.0 (never returning to <= 102.0).
        day_specs = [
            (9, 30, 101.2, 101.6, 101.0, 101.4),
            (9, 45, 101.4, 101.7, 101.1, 101.5),
            (10, 0, 101.5, 101.8, 101.3, 101.6),
            (10, 15, 101.6, 101.9, 101.4, 101.8),
            (10, 30, 101.8, 103.4, 101.7, 103.2),
            (10, 45, 103.2, 103.8, 102.9, 103.5),
            (11, 0, 103.5, 103.9, 103.1, 103.6),
            (11, 15, 103.6, 104.0, 103.3, 103.8),
            # Fakey sequence (strictly >= 103.1 > 102.0): mother 11:30, inside 11:45, break low 12:00, confirm 12:15
            (11, 30, 103.8, 104.2, 103.5, 103.9),
            (11, 45, 103.9, 104.1, 103.6, 103.85),
            (12, 0, 103.85, 103.95, 103.1, 103.6),
            (12, 15, 103.6, 104.5, 103.5, 104.4),
        ]
        for hh, mm, o, h, l, c in day_specs:
            bars_15m.append(_rth_bar(sig_d, hh, mm, o, h, l, c))
        mkt = CausalSymbolData("SYN_OUTSIDE", bars_15m, bars_15m, daily_raw, ltf_frame=15)
        cutoff_ms = mkt.bars_15m[-1]["end"]
        obs = evaluate_v1_setup("SYN_OUTSIDE", mkt.causal_frames(cutoff_ms), cutoff_ms, ltf_frame=15)
        self.assertEqual(obs.status, "REJECTED")
        self.assertIn("NO_RETESTED_BROKEN_HIGH_BUYER_ZONE", obs.disqualifiers)


if __name__ == "__main__":
    unittest.main()
