"""Canonical deterministic engine and V1 qualification adapter for TradingLab.

Reconciles:
- ``runtime/qualification_v5.py`` & ``runtime/methodology_v12.py`` (canonical pattern geometry)
- ``runtime/zones.py`` (higher-timeframe trend observations)
- ``runtime/ptdp.py`` (downstream mandatory safety gate)
- ``practice/engine.py`` (RTH session normalization & seller-zone conventions)

All evaluations are strictly causal (closed bars with ``end <= cutoff_ms`` only).
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple
from zoneinfo import ZoneInfo

RUNTIME_DIR = Path(__file__).resolve().parents[1] / "runtime"
if str(RUNTIME_DIR) not in sys.path:
    sys.path.insert(0, str(RUNTIME_DIR))

import ptdp  # noqa: E402
import qualification_v5  # noqa: E402
from methodology_v12 import Candle, mother_sequence  # noqa: E402
from zones import trend as zones_trend  # noqa: E402

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
FRAME_STEPS_MS = {5: 300_000, 15: 900_000, 60: 3_600_000, 1440: 86_400_000}


class SingleWindowPlatform:
    """Read-only closed-bar platform adapter for runtime/qualification_v5.evaluate."""

    def __init__(self, frames: Dict[int, List[Dict[str, Any]]], cutoff_ms: int) -> None:
        self._frames = frames
        self.cutoff = cutoff_ms

    def read_frame(self, frame: int) -> List[Dict[str, Any]]:
        return [b for b in self._frames.get(frame, []) if b["end"] <= self.cutoff]


def evaluate_canonical_candidate(
    frames: Dict[int, List[Dict[str, Any]]],
    cutoff_ms: int,
    candidate: Dict[str, Any],
) -> Dict[str, Any]:
    """Delegate candidate pattern geometry to canonical runtime/qualification_v5.evaluate."""
    platform = SingleWindowPlatform(frames=frames, cutoff_ms=cutoff_ms)
    return qualification_v5.evaluate(platform, candidate)


def parse_ts_ms(val: Any) -> int:
    """Parse epoch ms/s or ISO-8601 timestamp into UTC epoch milliseconds."""
    if isinstance(val, (int, float)):
        return int(val if val > 1e11 else val * 1000)
    s = str(val).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return int(dt.timestamp() * 1000)


def ms_to_utc_iso(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=UTC).isoformat()


def _valid_ohlcv(b: Dict[str, Any]) -> bool:
    try:
        o, h, l, c = float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"])
        v = float(b.get("v", 0.0))
    except (KeyError, TypeError, ValueError):
        return False
    return all(math.isfinite(x) for x in (o, h, l, c, v)) and 0 < l <= min(o, c) <= max(o, c) <= h and v >= 0


def normalize_rth_bars(raw_bars: Sequence[Dict[str, Any]], frame_min: int) -> List[Dict[str, Any]]:
    """Normalize intraday bars to regular US session (09:30-16:00 ET) closed bars."""
    step_ms = FRAME_STEPS_MS[frame_min]
    out: List[Dict[str, Any]] = []
    seen_t = set()
    for b in raw_bars:
        if not _valid_ohlcv(b):
            continue
        t_ms = parse_ts_ms(b["t"])
        end_ms = parse_ts_ms(b["end"]) if "end" in b else t_ms + step_ms
        if end_ms - t_ms != step_ms:
            continue
        dt_et = datetime.fromtimestamp(t_ms / 1000.0, tz=ET)
        end_et = datetime.fromtimestamp(end_ms / 1000.0, tz=ET)
        if dt_et.weekday() >= 5 or dt_et.date() != end_et.date():
            continue
        s_min = dt_et.hour * 60 + dt_et.minute
        e_min = end_et.hour * 60 + end_et.minute
        if s_min < 570 or e_min > 960 or t_ms in seen_t:
            continue
        seen_t.add(t_ms)
        out.append(
            {
                "t": t_ms,
                "end": end_ms,
                "t_iso": ms_to_utc_iso(t_ms),
                "end_iso": ms_to_utc_iso(end_ms),
                "et_date": dt_et.date().isoformat(),
                "first": s_min == 570,
                "last": e_min == 960,
                "o": float(b["o"]),
                "h": float(b["h"]),
                "l": float(b["l"]),
                "c": float(b["c"]),
                "v": float(b.get("v", 0.0)),
                "short_session_bar": bool(b.get("short_session_bar", False)),
            }
        )
    out.sort(key=lambda x: x["t"])
    return out


def normalize_daily_bars(raw_bars: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalize daily bars; marks end at 16:00 ET of that trading date for causal cutoff checks."""
    out: List[Dict[str, Any]] = []
    seen_dates = set()
    for b in raw_bars:
        if not _valid_ohlcv(b):
            continue
        t_ms = parse_ts_ms(b["t"])
        dt_et = datetime.fromtimestamp(t_ms / 1000.0, tz=ET)
        d_str = dt_et.date().isoformat()
        if d_str in seen_dates:
            continue
        seen_dates.add(d_str)
        close_et = datetime(dt_et.year, dt_et.month, dt_et.day, 16, 0, tzinfo=ET)
        end_ms = parse_ts_ms(b["end"]) if "end" in b else int(close_et.timestamp() * 1000)
        out.append(
            {
                "t": t_ms,
                "end": end_ms,
                "t_iso": ms_to_utc_iso(t_ms),
                "end_iso": ms_to_utc_iso(end_ms),
                "et_date": d_str,
                "o": float(b["o"]),
                "h": float(b["h"]),
                "l": float(b["l"]),
                "c": float(b["c"]),
                "v": float(b.get("v", 0.0)),
                "short_session_bar": bool(b.get("short_session_bar", False)),
            }
        )
    out.sort(key=lambda x: x["t"])
    return out


def aggregate_rth_60m_causal(bars_15m: Sequence[Dict[str, Any]], cutoff_ms: int) -> List[Dict[str, Any]]:
    """Causally aggregate complete 4x15m RTH buckets strictly closed by ``cutoff_ms``."""
    closed_15m = [b for b in bars_15m if b["end"] <= cutoff_ms and not b.get("short_session_bar")]
    buckets: Dict[Tuple[str, int], List[Dict[str, Any]]] = {}
    for b in closed_15m:
        dt_et = datetime.fromtimestamp(b["t"] / 1000.0, tz=ET)
        slot = ((dt_et.hour * 60 + dt_et.minute) - 570) // 60
        if 0 <= slot < 6:
            buckets.setdefault((b["et_date"], slot), []).append(b)
    out: List[Dict[str, Any]] = []
    for (d_str, _slot), chunk in sorted(buckets.items()):
        if len(chunk) != 4:
            continue
        chunk.sort(key=lambda x: x["t"])
        if not all(a["end"] == c["t"] for a, c in zip(chunk, chunk[1:])):
            continue
        if chunk[-1]["end"] > cutoff_ms:
            continue
        out.append(
            {
                "t": chunk[0]["t"],
                "end": chunk[-1]["end"],
                "t_iso": chunk[0]["t_iso"],
                "end_iso": chunk[-1]["end_iso"],
                "et_date": d_str,
                "o": chunk[0]["o"],
                "h": max(x["h"] for x in chunk),
                "l": min(x["l"] for x in chunk),
                "c": chunk[-1]["c"],
                "v": sum(x["v"] for x in chunk),
                "short_session_bar": False,
            }
        )
    return out


def is_same_session_contiguous(bars: Sequence[Dict[str, Any]], step_ms: int) -> Tuple[bool, str]:
    """Verify strict RTH same-session contiguity with no missing bars or auction bars."""
    if len(bars) < 2:
        return False, "too_few_bars"
    for i, b in enumerate(bars):
        if b.get("short_session_bar"):
            return False, f"short_session_bar_{i}"
        if b["end"] - b["t"] != step_ms:
            return False, f"unexpected_step_{i}"
        if i > 0:
            prev = bars[i - 1]
            if prev["et_date"] != b["et_date"]:
                return False, f"session_break_{i}"
            if prev["end"] != b["t"]:
                return False, f"non_contiguous_gap_{i}"
    return True, "ok"


def causal_pivots_k1(bars: Sequence[Dict[str, Any]], cutoff_ms: int) -> Dict[str, List[Dict[str, Any]]]:
    """Causal 1-neighbor pivots (equal highs/lows permitted); known only after bar i+1 closes."""
    closed = [b for b in bars if b["end"] <= cutoff_ms]
    highs: List[Dict[str, Any]] = []
    lows: List[Dict[str, Any]] = []
    for i in range(1, len(closed) - 1):
        a, b, c = closed[i - 1], closed[i], closed[i + 1]
        known_at = c["end"]
        if b["h"] >= max(a["h"], c["h"]):
            highs.append({"i": i, "t": b["t"], "end": b["end"], "known_at": known_at, "lo": b["l"], "hi": b["h"], "price": b["h"], "et_date": b["et_date"]})
        if b["l"] <= min(a["l"], c["l"]):
            lows.append({"i": i, "t": b["t"], "end": b["end"], "known_at": known_at, "lo": b["l"], "hi": b["h"], "price": b["l"], "et_date": b["et_date"]})
    return {"highs": highs, "lows": lows}


def detect_broken_high_buyer_zones(
    htf_bars: Sequence[Dict[str, Any]],
    htf_label: str,
    cutoff_ms: int,
) -> List[Dict[str, Any]]:
    """Detect causal broken-high buyer zones (closing break + departure + intact zone)."""
    closed = [b for b in htf_bars if b["end"] <= cutoff_ms]
    if len(closed) < 5:
        return []
    pivots = causal_pivots_k1(closed, cutoff_ms)["highs"]
    zones_out: List[Dict[str, Any]] = []
    for piv in pivots:
        i = piv["i"]
        lo, hi = piv["lo"], piv["hi"]
        # Break must happen strictly after confirmation candle i+1 closes
        break_idx = next((j for j in range(i + 2, len(closed)) if closed[j]["c"] > hi), None)
        if break_idx is None:
            continue
        # Departure: price must move/trade above hi on a later bar before any close invalidates lo
        # (not restricted to a full candle gap beyond hi).
        dep_idx = next((d for d in range(break_idx + 1, len(closed)) if closed[d]["h"] > hi), None)
        if dep_idx is None:
            continue
        invalidated = any(closed[k]["c"] < lo for k in range(break_idx + 1, len(closed)))
        if invalidated:
            continue
        htf_retested = any(closed[r]["l"] <= hi and closed[r]["c"] >= lo for r in range(dep_idx, len(closed)))
        zones_out.append(
            {
                "kind": "broken_high",
                "rule_id": "zone.broken_high",
                "type_ar": "قمة مخترقة",
                "timeframe": htf_label,
                "timeframe_spoken": "على الساعة" if htf_label == "60m" else "على اليومي",
                "lo": lo,
                "hi": hi,
                "formed": piv["et_date"],
                "pivot_t": piv["t"],
                "known_at": piv["known_at"],
                "broken_at": closed[break_idx]["end"],
                "departed_at": closed[dep_idx]["end"],
                "htf_retested": htf_retested,
            }
        )
    return zones_out


def detect_unbroken_seller_zones(
    htf_bars: Sequence[Dict[str, Any]],
    htf_label: str,
    cutoff_ms: int,
) -> List[Dict[str, Any]]:
    """Detect unbroken causal k=1 swing highs as opposing seller zones."""
    closed = [b for b in htf_bars if b["end"] <= cutoff_ms]
    if len(closed) < 4:
        return []
    pivots = causal_pivots_k1(closed, cutoff_ms)["highs"]
    out: List[Dict[str, Any]] = []
    for piv in pivots:
        i = piv["i"]
        if any(closed[j]["c"] > piv["hi"] for j in range(i + 2, len(closed))):
            continue
        b = closed[i]
        out.append(
            {
                "kind": "prior_high",
                "rule_id": "zone.prior_high",
                "type_ar": "قمة سابقة",
                "timeframe": htf_label,
                "lo": max(b["o"], b["c"]),
                "hi": b["h"],
                "formed": piv["et_date"],
                "known_at": piv["known_at"],
            }
        )
    return out


def scan_bullish_fakey_at(
    frames: Dict[int, List[Dict[str, Any]]],
    frame_min: int,
    cutoff_ms: int,
    min_len: int = 4,
    max_len: int = 10,
) -> Optional[Dict[str, Any]]:
    """Find a canonical Bullish Fakey completing exactly on the closed bar at ``cutoff_ms``."""
    step_ms = FRAME_STEPS_MS[frame_min]
    bars = [b for b in frames.get(frame_min, []) if b["end"] <= cutoff_ms]
    if len(bars) < min_len or bars[-1]["end"] != cutoff_ms:
        return None
    for seq_len in range(min_len, min(max_len, len(bars)) + 1):
        seq = bars[-seq_len:]
        ok_contig, _ = is_same_session_contiguous(seq, step_ms)
        if not ok_contig:
            continue
        candles = [Candle(b["o"], b["h"], b["l"], b["c"], closed=True, session="regular") for b in seq]
        ms = mother_sequence(candles)
        if ms.get("state") != "complete" or ms.get("pattern") != "fakey" or ms.get("index") != len(seq) - 1:
            continue
        cand = {
            "frame": frame_min,
            "previous_t": seq[0]["t"],
            "t": seq[-1]["t"],
            "known_at": seq[-1]["end"],
            "pattern": "fakey",
            "reference": ms["reference"],
            "course_rule": "pattern.fakey",
        }
        q = evaluate_canonical_candidate({frame_min: bars}, cutoff_ms, cand)
        if q.get("gates", {}).get("pattern_geometry", {}).get("state") == "SUPPORTED" and q.get("side") == "buy":
            return {
                "candidate": cand,
                "qualification_v5": q,
                "sequence_bars": seq,
                "mother_high": float(ms["reference"]),
                "observed_low": float(ms["observed_low"]),
                "inside_count": int(ms["inside_count"]),
                "entry_ref": float(seq[-1]["c"]),
                "stop_ref": float(ms["observed_low"]),
            }
    return None


@dataclass(frozen=True)
class V1Observation:
    """Complete causal V1 deterministic observation & rule-check bundle."""

    symbol: str
    cutoff_ms: int
    ltf_frame: int
    status: str  # QUALIFIED | REJECTED | NO_CANDIDATE | ABSTAIN
    reason_code: str
    eligible: bool
    disqualifiers: Tuple[str, ...]
    missing_evidence: Tuple[str, ...]
    htf_trends: Dict[str, str]
    buyer_zone: Optional[Dict[str, Any]]
    seller_zone: Optional[Dict[str, Any]]
    pattern: Optional[Dict[str, Any]]
    entry_ref: Optional[float]
    stop_ref: Optional[float]
    stop_pct: Optional[float]
    target_ref: Optional[float]
    rr_to_seller: Optional[float]
    opposing_evidence: Tuple[Dict[str, Any], ...]
    rule_ids: Tuple[str, ...]
    notes: Tuple[str, ...] = field(default_factory=tuple)
    pattern_stop_pct: Optional[float] = None  # Teacher mother_high denominator ((mother_high - stop_ref) / mother_high * 100)


def _touch_recent_bars(
    zone: Dict[str, Any],
    bars: Sequence[Dict[str, Any]],
    tol: float = 0.0,
    min_bar_start_ms: Optional[int] = None,
) -> bool:
    """Check whether pattern LTF bars causally reached [zone.lo, zone.hi] strictly post-breakout.

    Preserves wick sweeps slightly below ``zone['lo']`` (line 480 separately rejects
    ``confirm_close < zone['lo']``), while requiring ``b['l'] <= zone['hi']`` (no upper
    air-gap inflation) and ``b['t'] >= min_bar_start_ms`` so pre-breakout candles cannot
    masquerade as post-breakout retests.
    """
    for b in bars:
        if min_bar_start_ms is not None and int(b["t"]) < int(min_bar_start_ms):
            continue
        if b["l"] <= zone["hi"] * (1.0 + tol) and b["h"] >= zone["lo"] * (1.0 - 0.005):
            return True
    return False


def evaluate_v1_setup(
    symbol: str,
    frames: Dict[int, List[Dict[str, Any]]],
    cutoff_ms: int,
    ltf_frame: int = 15,
    min_daily_bars: int = 10,
    min_60m_bars: int = 10,
    max_stop_pct: float = 3.0,
    max_execution_stop_pct: float = 3.0,
    min_rr_clearance: float = 2.0,
    extreme_zone_ambiguity_pct: float = 8.0,
) -> V1Observation:
    """Canonical V1 Bullish Fakey qualification at closed bar ``cutoff_ms`` (no look-ahead).

    Applies approved V1 engineering restrictions separately from teacher rules:
    - Enforces teacher 3% methodological pattern-stop using mother_high denominator (CVR#L198).
    - Independently enforces actual execution entry-risk stop limit (confirm_close denominator).
    - Rejects conflicting unbroken seller zone inside the active buyer zone.
    - Rejects confirm_close below buyer_zone.lo (while preserving wick-sweep behavior when close >= bz.lo).
    - Does NOT invalidate zones by age and does NOT invent a numerical max HTF zone width;
      extreme single-candle width escalates to ABSTAIN as unresolved methodological ambiguity.
    """
    ltf_bars = [b for b in frames.get(ltf_frame, []) if b["end"] <= cutoff_ms]
    h1_bars = [b for b in frames.get(60, []) if b["end"] <= cutoff_ms]
    d_bars = [b for b in frames.get(1440, []) if b["end"] <= cutoff_ms]

    missing: List[str] = []
    if len(d_bars) < min_daily_bars and len(h1_bars) < min_60m_bars:
        missing.append("insufficient_htf_history")
    if not ltf_bars or ltf_bars[-1]["end"] != cutoff_ms:
        missing.append("no_closed_ltf_bar_at_cutoff")
    if missing:
        return V1Observation(
            symbol=symbol, cutoff_ms=cutoff_ms, ltf_frame=ltf_frame,
            status="ABSTAIN", reason_code=missing[0], eligible=False,
            disqualifiers=(), missing_evidence=tuple(missing),
            htf_trends={}, buyer_zone=None, seller_zone=None, pattern=None,
            entry_ref=None, stop_ref=None, stop_pct=None, target_ref=None,
            rr_to_seller=None, opposing_evidence=(), rule_ids=(),
        )

    pat = scan_bullish_fakey_at(frames, ltf_frame, cutoff_ms)
    if pat is None:
        return V1Observation(
            symbol=symbol, cutoff_ms=cutoff_ms, ltf_frame=ltf_frame,
            status="NO_CANDIDATE", reason_code="no_completed_bullish_fakey", eligible=False,
            disqualifiers=(), missing_evidence=(), htf_trends={},
            buyer_zone=None, seller_zone=None, pattern=None,
            entry_ref=None, stop_ref=None, stop_pct=None, target_ref=None,
            rr_to_seller=None, opposing_evidence=(), rule_ids=(),
        )

    d_trend = zones_trend(d_bars[-80:], lookback=1)["dir"] if len(d_bars) >= 5 else "unknown"
    h1_trend = zones_trend(h1_bars[-80:], lookback=1)["dir"] if len(h1_bars) >= 5 else "unknown"
    htf_trends = {"daily": d_trend, "60m": h1_trend}

    entry_ref = pat["entry_ref"]
    stop_ref = pat["stop_ref"]
    mother_high = float(pat["mother_high"])
    # 1) Teacher methodological pattern stop (mother_high denominator, msg 44 / CVR#L198)
    pattern_stop_pct = ((mother_high - stop_ref) / mother_high * 100.0) if mother_high > 0 else 999.0
    # 2) Independent execution entry-risk stop (confirm_close denominator, paper/PTDP)
    stop_pct = ((entry_ref - stop_ref) / entry_ref * 100.0) if entry_ref > 0 else 999.0
    risk_unit = entry_ref - stop_ref
    target_ref = entry_ref + min_rr_clearance * risk_unit if risk_unit > 0 else None

    bz_all = (
        detect_broken_high_buyer_zones(h1_bars[-120:], "60m", cutoff_ms)
        + detect_broken_high_buyer_zones(d_bars[-120:], "daily", cutoff_ms)
    )
    pattern_bars = pat["sequence_bars"]
    touched_bz = [
        z
        for z in bz_all
        if _touch_recent_bars(z, pattern_bars, tol=0.0, min_bar_start_ms=z.get("broken_at"))
    ]
    buyer_zone = max(touched_bz, key=lambda z: z["hi"]) if touched_bz else None

    sellers_all = (
        detect_unbroken_seller_zones(h1_bars[-120:], "60m", cutoff_ms)
        + detect_unbroken_seller_zones(d_bars[-120:], "daily", cutoff_ms)
    )
    inside_seller = [z for z in sellers_all if z["lo"] <= entry_ref <= z["hi"]]
    conflicting_sz_in_bz = (
        [z for z in sellers_all if z["lo"] <= buyer_zone["hi"] and z["hi"] >= buyer_zone["lo"]]
        if buyer_zone is not None
        else []
    )
    above_sellers = sorted((z for z in sellers_all if z["lo"] > entry_ref), key=lambda z: z["lo"])
    nearest_seller = above_sellers[0] if above_sellers else None
    rr_to_seller = ((nearest_seller["lo"] - entry_ref) / risk_unit) if (nearest_seller and risk_unit > 0) else None

    disqualifiers: List[str] = []
    opposing: List[Dict[str, Any]] = []

    if risk_unit <= 0 or pattern_stop_pct > max_stop_pct:
        disqualifiers.append(f"STOP_GT_{max_stop_pct:.1f}PCT")
    if stop_pct > max_execution_stop_pct:
        disqualifiers.append(f"EXECUTION_STOP_RISK_GT_{max_execution_stop_pct:.1f}PCT")
    if buyer_zone is None:
        disqualifiers.append("NO_RETESTED_BROKEN_HIGH_BUYER_ZONE")
    elif entry_ref < buyer_zone["lo"]:
        disqualifiers.append("CONFIRM_CLOSE_BELOW_BUYER_ZONE")
    if d_trend == "down" or h1_trend == "down" or inside_seller:
        disqualifiers.append("HTF_NEGATIVITY_PRESENT")
        opposing.append({
            "factor_ar": "وجود سلبية على الفاصل الأكبر أو تداخل نقطة الدخول مع منطقة بائعين",
            "kind": "timeframe_conflict",
            "blocking": True,
            "why_not_blocking_ar": "",
        })
    if conflicting_sz_in_bz:
        disqualifiers.append("CONFLICTING_SELLER_INSIDE_BUYER_ZONE")
        opposing.append({
            "factor_ar": "وجود منطقة بائع غير مخترقة متداخلة داخل منطقة المشتري (سياسة هندسية V1)",
            "kind": "seller_zone",
            "blocking": True,
            "why_not_blocking_ar": "",
        })
    if nearest_seller is not None and rr_to_seller is not None and rr_to_seller < min_rr_clearance:
        disqualifiers.append("OPPOSING_SELLER_LT_2R_POLICY")
        opposing.append({
            "factor_ar": f"منطقة بائع عند {nearest_seller['lo']:.2f} أقرب من {min_rr_clearance:g}R (سياسة هندسية)",
            "kind": "seller_zone",
            "blocking": True,
            "why_not_blocking_ar": "",
        })

    bz_width_pct = (
        ((buyer_zone["hi"] - buyer_zone["lo"]) / buyer_zone["hi"] * 100.0)
        if buyer_zone is not None and buyer_zone["hi"] > 0
        else 0.0
    )
    if not disqualifiers and buyer_zone is not None and bz_width_pct > extreme_zone_ambiguity_pct:
        return V1Observation(
            symbol=symbol, cutoff_ms=cutoff_ms, ltf_frame=ltf_frame,
            status="ABSTAIN", reason_code="UNRESOLVED_EXTREME_ZONE_AMBIGUITY", eligible=False,
            disqualifiers=(), missing_evidence=("unresolved_extreme_zone_width_ambiguity",),
            htf_trends=htf_trends, buyer_zone=buyer_zone, seller_zone=nearest_seller,
            pattern=pat, entry_ref=round(entry_ref, 4), stop_ref=round(stop_ref, 4),
            stop_pct=round(stop_pct, 4), target_ref=round(target_ref, 4) if target_ref else None,
            rr_to_seller=round(rr_to_seller, 3) if rr_to_seller is not None else None,
            opposing_evidence=tuple(opposing),
            rule_ids=("pattern.fakey", "zone.broken_high", "method.stop"),
            notes=(
                "Engineering uncertainty ABSTAIN: no teacher numeric max HTF zone width exists; "
                "extreme zone width escalates as unresolved ambiguity rather than forced rejection.",
            ),
            pattern_stop_pct=round(pattern_stop_pct, 4),
        )

    eligible = not disqualifiers
    status = "QUALIFIED" if eligible else "REJECTED"
    reason_code = "v1_bullish_fakey_qualified" if eligible else disqualifiers[0]
    rules = ("pattern.fakey", "zone.broken_high", "method.stop", "method.entry")
    return V1Observation(
        symbol=symbol, cutoff_ms=cutoff_ms, ltf_frame=ltf_frame,
        status=status, reason_code=reason_code, eligible=eligible,
        disqualifiers=tuple(disqualifiers), missing_evidence=(),
        htf_trends=htf_trends, buyer_zone=buyer_zone, seller_zone=nearest_seller,
        pattern=pat, entry_ref=round(entry_ref, 4), stop_ref=round(stop_ref, 4),
        stop_pct=round(stop_pct, 4), target_ref=round(target_ref, 4) if target_ref else None,
        rr_to_seller=round(rr_to_seller, 3) if rr_to_seller is not None else None,
        opposing_evidence=tuple(opposing), rule_ids=rules,
        notes=(
            "Approved V1 engineering policies applied (inner-SZ ban, confirm>=bz.lo, independent execution risk limit, "
            "2R clearance/target, protective touch stop) without asserting engineering limits as teacher rules.",
        ),
        pattern_stop_pct=round(pattern_stop_pct, 4),
    )


@dataclass(frozen=True)
class DecisionResult:
    """Structured decision emitted by a DecisionProvider (deterministic control or AI model)."""

    decision: str  # ENTER | NO_TRADE | ABSTAIN
    decision_source: str
    ai_verified: bool
    reason: str
    reason_ar: str
    rule_ids: Tuple[str, ...]
    entry: Optional[float] = None
    stop: Optional[float] = None
    target: Optional[float] = None
    parsed_model_response: Optional[Any] = None


class DecisionProvider(Protocol):
    """Interface separating deterministic observation from decision reasoning."""

    def decide(self, obs: V1Observation) -> DecisionResult:
        ...


class DeterministicControlDecisionProvider:
    """Explicitly labelled offline deterministic control (NOT AI competence)."""

    source_id = "deterministic_control_v1"

    def decide(self, obs: V1Observation) -> DecisionResult:
        if obs.status == "ABSTAIN":
            return DecisionResult(
                decision="ABSTAIN", decision_source=self.source_id, ai_verified=False,
                reason=f"abstain:{obs.reason_code}",
                reason_ar="بيانات إلزامية غير كافية — الامتناع عن القرار",
                rule_ids=obs.rule_ids,
            )
        if obs.status == "NO_CANDIDATE":
            return DecisionResult(
                decision="NO_TRADE", decision_source=self.source_id, ai_verified=False,
                reason="no_completed_bullish_fakey",
                reason_ar="لم يكتمل نموذج فيكي شرائي على الشموع المغلقة",
                rule_ids=(),
            )
        if not obs.eligible:
            return DecisionResult(
                decision="NO_TRADE", decision_source=self.source_id, ai_verified=False,
                reason=",".join(obs.disqualifiers),
                reason_ar="النموذج مكتمل لكن شروط التأهيل الإلزامية غير مستوفاة",
                rule_ids=obs.rule_ids,
            )
        return DecisionResult(
            decision="ENTER", decision_source=self.source_id, ai_verified=False,
            reason="v1_bullish_fakey_at_broken_high_zone",
            reason_ar="اكتمال نموذج فيكي شرائي داخل قمة سابقة مخترقة مع وقف <= 3% وعدم وجود عائق معترض",
            rule_ids=obs.rule_ids, entry=obs.entry_ref, stop=obs.stop_ref, target=obs.target_ref,
        )
