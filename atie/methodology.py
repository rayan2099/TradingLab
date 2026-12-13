"""Buy zones and bullish patterns the teacher describes, and mechanical verification of what the agent claims about them (owner instruction TL-MAC-001, 2026-12-13).

The AGENT identifies the zone and the pattern. This module never searches for one. It only checks that what the agent cites exists in closed market data at the decision cutoff and happened in the order claimed.
Each entry carries the teacher units it rests on (docs/atie/METHODOLOGY_AUTHORITY_TRACEABILITY.md). Where a check needs a number or a shape the teacher stated only in words, the reading used is written
next to it as `reading`. Nothing here judges whether a zone is a GOOD zone; that stays the agent's.

Methodological qualification (this module) is separate from execution eligibility (risk limits, 2R, 3 percent, downtrend, target evidence, PTDP), which atie/loop.py applies afterwards."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from core.market_tools import MarketView

# Who a check comes from. A refusal is never presented as the teacher's when it rests on a number or shape the project chose.
TEACHER, READING, EVIDENCE = "[teacher] ", "[engineering reading] ", "[evidence] "
VERBATIM_PCT = (15, 1440)                               # his own words give the percent only for these frames (MSG.2446 15m 1%; MSG.1264 daily 3%); 5m, 60m and weekly are the project's compiled figures
TOL = 0.011                                             # one cent plus float rounding
ZONE_FRAMES = (5, 15, 60, 1440, 10080)                  # a zone may sit on the pattern's own frame (MSG.1975) or a higher one (AAL.L1.003.00); never a lower one
TRIGGER_FRAMES = (5, 15, 60)                            # 15m preferred, 5m allowed with more risk (MSG.4769, MSG.1919); 5m only where the vendor's own 5m rows exist
FRAME_AR = {5: "خمس دقائق", 15: "ربع ساعة", 60: "ساعة", 1440: "يومي", 10080: "أسبوعي"}
THRESHOLD = {5: 1.0, 15: 1.0, 60: 3.0, 1440: 3.0, 10080: 10.0}      # buying or selling candle, percent close to close (MSG.2446, MSG.1264; runtime/terms_v53.THRESHOLD)
LENIENCY = 0.96                                         # he accepted a candle just under 1 percent against the 1 percent line and said not to be narrow (AAL.L3.010.10)
STATE_FRESH, STATE_TESTED, STATE_INVALID, STATE_BROKEN_TOP = "بكر", "مختبرة", "ملغاة", "مخترقة"

# id -> (teacher sources, what the agent must show). `origin` is the list of candle ids on the zone's frame.
BUYER_ZONES: Dict[str, Tuple[Tuple[str, ...], str]] = {
    "zone.broken_high": (("AAL.L1.004.05", "AAL.L2.005.00", "MSG.968"), "origin=[the top candle]; a later close above its high; price then returns to it"),
    "zone.prior_low": (("AAL.L1.004.02", "AAL.L2.005.00", "MSG.1975"), "origin=[the bottom candle]; price rose from it, then returns to it"),
    "volume.definition": (("AAL.L1.004.02", "AAL.L1.004.03", "MSG.868"), "origin=[volume candle, more volume than the one before]; a later close above its high; price then returns"),
    "candle.prominent_buy": (("AAL.L1.004.03", "AAL.L1.004.04", "MSG.1264", "MSG.2446"), "origin=[buying candle]; zone from its low to its close; price rose, then returns"),
    "candle.gap_down_buy": (("MSG.997", "MSG.1000", "MSG.1264"), "origin=[candle that opened below the previous low and closed strongly up]; low line may be the previous close; price rose, then returns"),
    "candle.sell": (("AAL.L1.004.06",), "origin=[strong selling candle]; a later close above its high (his cancelled negativity)"),
    "pattern.engulf_bull": (("AAL.L2.005.00", "MSG.1264", "MSG.868"), "origin=[bullish engulfing candle]; zone from its low to its close; price rose, then returns"),
    "zone.fib": (("AAL.L1.004.09", "AAL.L1.004.08"), "origin=[wave bottom candle, wave top candle]; ratio 50 or 61.8; lo=hi=that level; price reaches it"),
    "zone.uptrend": (("AAL.L2.005.00", "AAL.L1.004.01"), "origin=[earlier low, earlier high, later low, later high], rising; zone drawn on the later low; price then returns to it"),
    "zone.current": (("AAL.L1.003.02", "AAL.L1.004.07"), "positivity formed where price is: origin=[the volume or selling candle the pattern closes above]; only with volume.above or pattern.above_sell"),
}
# id -> (teacher sources, what completes it). The FIRST candle in trigger.candles is the key candle; trigger.at is the candle that completes the pattern.
BULL_PATTERNS: Dict[str, Tuple[Tuple[str, ...], str]] = {
    "pattern.fakey": (("MSG.2429", "AAL.L3.011.08", "AAL.L3.011.09"), "key=mother; the very next candle(s) inside it; its low then broken; a close above its high"),
    "pattern.inside": (("AAL.L3.010.06", "AAL.L3.010.09"), "key=mother; next candle(s) inside it; a close above its high"),
    "pattern.engulf_bull": (("AAL.L3.011.00", "AAL.L3.011.01", "AAL.L3.011.02", "MSG.853"), "candles=[engulfed, engulfing]; complete at the engulfing candle's own close; level=that close"),
    "pattern.failed_bear": (("AAL.L3.011.02", "AAL.L3.011.03"), "key=bearish engulfing candle; a close above its high"),
    "pattern.pin": (("AAL.L3.011.03", "AAL.L3.011.04", "AAL.L3.011.05"), "key=pin bar (long lower wick, small upper wick, body at the top, any colour); a close above its high"),
    "pattern.doji_bull": (("MSG.5666", "MSG.2296"), "key=doji; a close above its high"),
    "pattern.above_sell": (("AAL.L3.010.06", "AAL.L3.010.10"), "key=selling candle; a close above its high"),
    "volume.above": (("AAL.L3.010.06", "AAL.L1.004.07", "MSG.868"), "key=volume candle; a close above its high"),
    "pattern.broken_buy": (("AAL.L3.010.05", "AAL.L3.011.06", "MSG.2385"), "key=buying candle; first broken below its low (a wick is enough), then a close above its high"),
    "pattern.false_break": (("AAL.L3.010.04",), "key=earlier low candle; a later candle breaks that low; then a close above the breaking candle's high"),
}
# Where the host's check of an id uses a number or shape that is the project's, not the teacher's. Shown to the agent beside the requirement.
ENGINEERING_BY_ID = {
    "zone.broken_high": "a top = not exceeded by the one candle on each side", "zone.prior_low": "a bottom = no lower than the one candle on each side; rose = a later close above its high",
    "zone.uptrend": "tops and bottoms judged against the one candle on each side", "volume.definition": "volume candle = more volume than the one before",
    "volume.above": "volume candle = more volume than the one before", "candle.prominent_buy": "percent for 5m, 60m, weekly is the project's figure; 4 percent tolerance",
    "candle.sell": "percent for 5m, 60m, weekly is the project's figure; 4 percent tolerance", "pattern.above_sell": "percent for 5m is the project's figure; 4 percent tolerance",
    "pattern.broken_buy": "percent for 5m is the project's figure; 4 percent tolerance", "pattern.pin": "lower wick longer than the body and than the upper wick",
    "pattern.doji_bull": "body less than half the range", "pattern.fakey": "complete at the first close above the line", "pattern.inside": "complete at the first close above the line",
    "zone.current": "allowed only with a close above a volume or selling candle",
}
SUPPORT_ONLY = {"pattern.div_bull": ("AAL.L3.011.10",)}          # for reassurance, never an entry by itself
# Named by the course but NOT supported here, because the only source found is a project compilation of the slides: a separate "role reversal / retest" trigger and the spinning top.


KEEP_LOW_STATED = ("candle.prominent_buy", "candle.gap_down_buy", "volume.definition", "pattern.engulf_bull")      # MSG.1264: these four stay positive while their low is held


def authority(problem: str) -> str:
    return "teacher" if problem.startswith(TEACHER) else "engineering_reading" if problem.startswith(READING) else "evidence"


def _relied_pattern(rid, tf, bars, k) -> List[str]:
    """Engineering choices a PASSING pattern rested on. None of them is the teacher's figure or definition."""
    out = []
    if rid == "pattern.pin":
        out.append("pin shape: lower wick longer than the body and than the upper wick")
    if rid == "pattern.doji_bull":
        out.append("doji shape: body less than half the range")
    if rid == "volume.above":
        out.append("volume candle: more volume than the one candle before")
    if rid in ("pattern.fakey", "pattern.inside"):
        out.append("completion is the first close above the line")
    if rid in ("pattern.above_sell", "pattern.broken_buy"):
        out += _relied_percent(bars, k, tf, "key candle")
    return out


def _relied_percent(bars, i, frame, what) -> List[str]:
    change = abs(change_pct(bars, i) or 0.0)
    out = []
    if frame not in VERBATIM_PCT:
        out.append(f"{what}: the {THRESHOLD[frame]} percent figure for {frame}m is the project's compiled figure, not a verbatim one")
    if change < THRESHOLD[frame]:
        out.append(f"{what}: passed only inside the 4 percent tolerance under {THRESHOLD[frame]} percent")
    return out


def _relied_zone(rid, frame, bars, i) -> List[str]:
    out = []
    if rid in ("zone.broken_high", "zone.prior_low", "zone.uptrend"):
        out.append("top or bottom: not exceeded by the one candle on each side")
    if rid in ("zone.prior_low", "candle.prominent_buy", "candle.gap_down_buy", "pattern.engulf_bull"):
        out.append("price rose from it: a later close above its high or close")
    if rid == "volume.definition":
        out.append("volume candle: more volume than the one candle before")
    if rid in ("candle.prominent_buy", "candle.sell"):
        out += _relied_percent(bars, i, frame, "zone candle")
    if rid == "zone.current":
        out.append("positivity formed now: only with a close above a volume or selling candle")
    if rid not in KEEP_LOW_STATED:
        out.append("invalidation: a close below the zone's lower line")
    return out


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= TOL


def number(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


class Frames:
    """Closed bars by frame at the cutoff, with candle ids, through the same MarketView the agent's tools use (weekly is built from completed daily candles; 5m exists only if the vendor's rows do)."""

    def __init__(self, data, symbol: str, cutoff_ms: int):
        self.view = MarketView(data.frames_at(symbol, cutoff_ms), symbol, cutoff_ms)

    def bars(self, frame: int) -> List[Dict[str, Any]]:
        try:
            return self.view.bars(frame) or []
        except (KeyError, ValueError):
            return []

    def find(self, frame: int, cid: Any) -> Optional[int]:
        for i, b in enumerate(self.bars(frame)):
            if self.view.cid(b, frame) == cid:
                return i
        return None

    def cid(self, frame: int, bar: Dict[str, Any]) -> str:
        return self.view.cid(bar, frame)


def change_pct(bars: List[Dict[str, Any]], i: int) -> Optional[float]:
    return None if i == 0 else (bars[i]["c"] / bars[i - 1]["c"] - 1.0) * 100.0


def _is_buying(bars, i, frame) -> bool:
    c = change_pct(bars, i)
    return c is not None and c >= THRESHOLD[frame] * LENIENCY


def _is_selling(bars, i, frame) -> bool:
    c = change_pct(bars, i)
    return c is not None and c <= -THRESHOLD[frame] * LENIENCY


def _is_volume(bars, i) -> bool:                                                         # reading: "higher than the previous bars" -> at least higher than the one before
    return i > 0 and bars[i]["v"] > bars[i - 1]["v"]


def _inside(b, m) -> bool:
    return b["h"] <= m["h"] and b["l"] >= m["l"]


def _engulfs_body(cur, prev) -> bool:
    return max(cur["o"], cur["c"]) >= max(prev["o"], prev["c"]) and min(cur["o"], cur["c"]) <= min(prev["o"], prev["c"])


def _swing(bars, i, key, sign) -> bool:                                                  # reading: a "previous top or bottom" is at least higher / lower than its two neighbours
    if not 0 < i < len(bars) - 1:
        return False
    near = (bars[i - 1][key], bars[i + 1][key])
    return bars[i][key] >= max(near) if sign > 0 else bars[i][key] <= min(near)


def verify_pattern(trigger: Any, frames: Frames) -> Tuple[List[str], Dict[str, Any]]:
    """Checks the agent's trigger claim on its own frame. Returns (problems, facts). facts carry the line, the lowest point of the pattern and the candle indexes."""
    if not isinstance(trigger, dict):
        return [EVIDENCE + "pretrade.trigger missing"], {}
    rid, tf = trigger.get("rule_id"), trigger.get("tf")
    if not isinstance(rid, str):
        return [EVIDENCE + f"trigger.rule_id {rid!r} is not a supported bullish pattern; one of {sorted(BULL_PATTERNS)}"], {}
    if rid in SUPPORT_ONLY:
        return [TEACHER + f"{rid} is supporting evidence only and cannot be the entry pattern ({', '.join(SUPPORT_ONLY[rid])})"], {}
    if rid not in BULL_PATTERNS:
        return [EVIDENCE + f"trigger.rule_id {rid!r} is not a supported bullish pattern; one of {sorted(BULL_PATTERNS)}"], {}
    if tf not in TRIGGER_FRAMES:
        return [EVIDENCE + f"trigger.tf must be one of {list(TRIGGER_FRAMES)}"], {}
    bars = frames.bars(tf)
    if not bars:
        return [EVIDENCE + f"there is no {tf}m data for this symbol at this cutoff; a lower frame is never built from a higher one"], {}
    ids, at, level = trigger.get("candles"), trigger.get("at"), number(trigger.get("level"))
    if not isinstance(ids, list) or not ids or not all(isinstance(c, str) for c in ids) or not isinstance(at, str):
        return [EVIDENCE + "trigger.at must be a candle id and trigger.candles a list of candle ids, the key candle first"], {}
    if level is None:
        return [EVIDENCE + "trigger.level must be a number"], {}
    pos = [frames.find(tf, c) for c in ids]
    end = frames.find(tf, at)
    missing = [c for c, p in zip(ids, pos) if p is None] + ([at] if end is None else [])
    if missing:
        return [EVIDENCE + f"trigger candle {c} is not a closed {tf}m bar at the cutoff" for c in missing], {}
    if pos != sorted(pos) or pos[0] > end or pos[-1] > end:
        return [EVIDENCE + "trigger.candles must be in time order, the key candle first and none after trigger.at"], {}
    k = pos[0]
    key, conf = bars[k], bars[end]
    errs: List[str] = []
    prev_close = bars[k - 1]["c"] if k > 0 else None
    lines = [key["h"]]                                                                   # the line is the key candle's high; with a gap his candle classes measure from the previous close (MSG.4232)
    if rid in ("pattern.above_sell", "volume.above", "pattern.broken_buy") and prev_close is not None and prev_close > key["h"]:
        lines.append(prev_close)
    after = range(k + 1, end + 1)

    if rid == "pattern.engulf_bull":
        if end < 1 or not (conf["c"] > conf["o"] and _engulfs_body(conf, bars[end - 1])):
            errs.append(TEACHER + f"{at} is not a bullish engulfing of the candle before it (its body does not cover that body)")
        if pos[-1] != end:
            errs.append(TEACHER + "an engulfing is complete at its own close: trigger.at must be the engulfing candle")
        k = max(0, end - 1)
        lines = [conf["c"]]
    else:
        if end <= k:
            errs.append(TEACHER + f"{rid} needs a later candle that closes above the line; {at} does not come after the key candle")
        elif rid in ("pattern.fakey", "pattern.inside"):
            n = 0
            while k + 1 + n < end and _inside(bars[k + 1 + n], key):
                n += 1
            if n == 0:
                errs.append(TEACHER + "the candle right after the mother is not inside it")
            if rid == "pattern.fakey" and not any(bars[i]["l"] < key["l"] for i in range(k + 1 + max(n, 1), end + 1)):
                errs.append(TEACHER + "the mother's low was not broken after the inside candle(s)")
        elif rid == "pattern.failed_bear":
            if not (k > 0 and key["c"] < key["o"] and _engulfs_body(key, bars[k - 1])):
                errs.append(TEACHER + f"{ids[0]} is not a bearish engulfing candle")
        elif rid == "pattern.pin":
            body, low, up = abs(key["c"] - key["o"]), min(key["o"], key["c"]) - key["l"], key["h"] - max(key["o"], key["c"])
            if not (low > body and low > up):                                             # reading of "long lower wick against the body, small upper wick"
                errs.append(READING + f"{ids[0]} has no long lower wick (lower {low:.4f}, body {body:.4f}, upper {up:.4f})")
        elif rid == "pattern.doji_bull":
            body = abs(key["c"] - key["o"])
            if not body < (key["h"] - key["l"]) - body:                                   # reading of "doji": the body is less than half the range
                errs.append(READING + f"{ids[0]} is not a doji (its body is at least half its range)")
        elif rid == "pattern.above_sell" and not _is_selling(bars, k, tf):
            errs.append((TEACHER if tf in VERBATIM_PCT else READING) + f"{ids[0]} is not a selling candle on {tf}m (change {change_pct(bars, k)}, threshold -{THRESHOLD[tf]} percent)")
        elif rid == "volume.above" and not _is_volume(bars, k):
            errs.append(READING + f"{ids[0]} does not have more volume than the candle before it")
        elif rid == "pattern.broken_buy":
            if not _is_buying(bars, k, tf):
                errs.append((TEACHER if tf in VERBATIM_PCT else READING) + f"{ids[0]} is not a buying candle on {tf}m (change {change_pct(bars, k)}, threshold {THRESHOLD[tf]} percent)")
            if not any(bars[i]["l"] < key["l"] for i in after):
                errs.append(TEACHER + "the buying candle's low was never broken; closing above it alone is not a pattern (MSG.2385)")
        elif rid == "pattern.false_break":
            brk = next((i for i in after if bars[i]["l"] < key["l"]), None)
            if brk is None or brk >= end:
                errs.append(TEACHER + "no later candle broke the earlier low before the confirming close")
            else:
                lines = [bars[brk]["h"]] + ([bars[brk - 1]["c"]] if bars[brk - 1]["c"] > bars[brk]["h"] else [])
    if not any(_close(level, x) for x in lines):
        errs.append(EVIDENCE + f"trigger.level {level} is not the pattern's line")
    elif rid != "pattern.engulf_bull":
        line = min(lines, key=lambda x: abs(x - level))
        if not conf["c"] > line:
            errs.append(TEACHER + f"the pattern is not complete: {at} closed {conf['c']}, not above the line {line}")
        elif rid in ("pattern.fakey", "pattern.inside") and any(bars[i]["c"] > line for i in range(k + 1, end)):
            errs.append(READING + "a candle already closed above the mother's high before trigger.at: the pattern completed earlier, not there")
    low = min(b["l"] for b in bars[k:end + 1])
    stated = number(trigger.get("pattern_low"))
    if stated is None or not _close(stated, low):
        errs.append(EVIDENCE + f"trigger.pattern_low must be the lowest point from the key candle to the completing candle; {trigger.get('pattern_low')!r} is not it")
    failed = next((i for i in range(end + 1, len(bars)) if bars[i]["c"] < low - TOL), None)          # MSG.2482: a completed pattern fails on a CLOSE below its lowest point
    if failed is not None:
        errs.append(TEACHER + f"the pattern has failed since it completed: {frames.cid(tf, bars[failed])} closed below its lowest point")
    facts = {"rule_id": rid, "tf": tf, "key_index": k, "confirm_index": end, "line": level, "confirm_close": conf["c"], "lowest_point": low, "key_candle": frames.cid(tf, bars[k]),
             "confirm_candle": at, "start_ms": bars[k]["t"], "confirm_end_ms": conf["end"], "low_from_key": low, "sources": list(BULL_PATTERNS[rid][0]),
             "relied_on_engineering_readings": [] if errs else _relied_pattern(rid, tf, bars, k)}
    return errs, facts


def verify_zone(zone: Any, frames: Frames, pattern: Dict[str, Any]) -> Tuple[List[str], Dict[str, Any]]:
    """Checks the agent's zone claim: real candles, real prices, the claimed formation in the claimed order, not invalidated by a close below it, and reached by the pattern."""
    if not isinstance(zone, dict):
        return [EVIDENCE + "pretrade.zone missing"], {}
    rid, frame = zone.get("rule_id"), zone.get("frame")
    if not isinstance(rid, str) or rid not in BUYER_ZONES:
        return [EVIDENCE + f"zone.rule_id {rid!r} is not a supported buy zone; one of {sorted(BUYER_ZONES)}"], {}
    if frame not in ZONE_FRAMES:
        return [EVIDENCE + f"zone.frame must be one of {list(ZONE_FRAMES)} (minutes; 1440 daily, 10080 weekly)"], {}
    if not pattern:
        return [EVIDENCE + "the zone cannot be checked without a verifiable trigger"], {}
    if frame < pattern["tf"]:
        return [TEACHER + f"zone.frame {frame} is lower than the pattern's {pattern['tf']}: a zone sits on the same frame or a higher one"], {}
    bars = frames.bars(frame)
    ids = zone.get("origin")
    need = {"zone.fib": 2, "zone.uptrend": 4}.get(rid, 1)
    if not isinstance(ids, list) or len(ids) != need or not all(isinstance(c, str) for c in ids):
        return [EVIDENCE + f"zone.origin must list {need} candle id(s) on the zone's frame: {BUYER_ZONES[rid][1]}"], {}
    pos = [frames.find(frame, c) for c in ids]
    if None in pos:
        return [EVIDENCE + f"zone.origin candle {c} is not a closed {frame}m candle at the cutoff" for c, p in zip(ids, pos) if p is None], {}
    lo, hi = number(zone.get("lo")), number(zone.get("hi"))
    if lo is None or hi is None or lo > hi or (lo == hi and rid != "zone.fib"):
        return [EVIDENCE + "zone.lo and zone.hi must be numbers with lo below hi"], {}
    errs: List[str] = []
    state = str(zone.get("state") or "")
    if state == STATE_INVALID:
        errs.append(EVIDENCE + "you describe this zone as invalidated; a long cannot rest on it")
    elif state == STATE_BROKEN_TOP and rid != "zone.broken_high":
        errs.append(READING + f"state {STATE_BROKEN_TOP} is ambiguous: a broken TOP that now supports price is zone.broken_high (state {STATE_FRESH} or {STATE_TESTED}); an invalidated zone is {STATE_INVALID}")
    elif state not in ("", STATE_FRESH, STATE_TESTED, STATE_BROKEN_TOP):
        errs.append(EVIDENCE + f"zone.state must be {STATE_FRESH} (not yet revisited), {STATE_TESTED} (revisited and held) or {STATE_INVALID} (invalidated)")
    i = pos[0]
    origin = bars[i]
    prices = []
    for j in pos:
        prices += [bars[j][x] for x in "ohlc"] + ([bars[j - 1]["c"]] if j > 0 else [])
    formed_end = max(bars[j]["end"] for j in pos)
    start_ms, confirm_end = pattern["start_ms"], pattern["confirm_end_ms"]
    pattern_bars = frames.bars(pattern["tf"])[pattern["key_index"]:pattern["confirm_index"] + 1]
    pattern_low = min(b["l"] for b in pattern_bars)
    current = rid == "zone.current"
    if not current and formed_end > start_ms:
        errs.append(EVIDENCE + "the zone's candle does not come before the pattern")
    facts: Dict[str, Any] = {"rule_id": rid, "frame": frame, "origin": ids, "lo": lo, "hi": hi, "sources": list(BUYER_ZONES[rid][0])}

    if rid == "zone.fib":
        bottom, top = bars[pos[0]], bars[pos[1]]
        ratio = number(zone.get("ratio"))
        if ratio not in (50.0, 61.8):
            return errs + [TEACHER + "zone.ratio must be 50 or 61.8"], facts
        lvl = top["h"] - (top["h"] - bottom["l"]) * ratio / 100.0
        facts["level"] = round(lvl, 4)
        if pos[0] >= pos[1] or top["h"] <= bottom["l"]:
            errs.append(TEACHER + "the Fibonacci wave needs its bottom candle before its top candle")
        if abs(lo - lvl) > 0.02 or abs(hi - lvl) > 0.02:
            errs.append(EVIDENCE + f"zone.lo and zone.hi must equal the {ratio} level of the wave you named")
        lo_break, after_from, bottom_price = bottom["l"], pos[1], lo
    else:
        if not any(_close(lo, p) for p in prices) or not any(_close(hi, p) for p in prices):
            errs.append(EVIDENCE + "zone.lo and zone.hi must each be a price (open, high, low, close or previous close) of an origin candle")
        lo_break, after_from, bottom_price = lo, i, lo

    confirm_positive = None                                                              # index of the close that made the origin a buy zone
    later = [j for j in range(i + 1, len(bars)) if bars[j]["end"] <= start_ms]
    if rid == "zone.broken_high":
        if not _swing(bars, i, "h", 1):
            errs.append(READING + f"{ids[0]} is not a top: a candle next to it is higher")
        confirm_positive = next((j for j in later if bars[j]["c"] > origin["h"]), None)
        if confirm_positive is None:
            errs.append(TEACHER + "no close above this top before the pattern: it has not been broken")
    elif rid == "zone.prior_low":
        if not _swing(bars, i, "l", -1):
            errs.append(READING + f"{ids[0]} is not a bottom: a candle next to it is lower")
        confirm_positive = next((j for j in later if bars[j]["c"] > origin["h"]), None)
        if confirm_positive is None:
            errs.append(READING + "price did not rise from this bottom (no later close above its high)")
    elif rid == "volume.definition":
        if not _is_volume(bars, i):
            errs.append(READING + f"{ids[0]} does not have more volume than the candle before it")
        confirm_positive = next((j for j in later if bars[j]["c"] > origin["h"]), None)
        if confirm_positive is None:
            errs.append(TEACHER + "no later close above the volume candle: its positivity is not established")
    elif rid == "candle.prominent_buy":
        if not _is_buying(bars, i, frame):
            errs.append((TEACHER if frame in VERBATIM_PCT else READING) + f"{ids[0]} is not a buying candle on this frame (change {change_pct(bars, i)}, threshold {THRESHOLD[frame]} percent)")
        confirm_positive = next((j for j in later if bars[j]["c"] > origin["c"]), None)
        if confirm_positive is None:
            errs.append(READING + "price did not rise from this candle")
    elif rid == "candle.gap_down_buy":
        if not (i > 0 and origin["o"] < bars[i - 1]["l"] and (origin["c"] / origin["o"] - 1) * 100 >= THRESHOLD[1440] * LENIENCY):
            errs.append(TEACHER + f"{ids[0]} is not a gap-down candle that rose at least {THRESHOLD[1440]} percent from its open (MSG.997)")
        confirm_positive = next((j for j in later if bars[j]["c"] > origin["c"]), None)
        if confirm_positive is None:
            errs.append(READING + "price did not rise from this candle")
    elif rid == "candle.sell":
        if not _is_selling(bars, i, frame):
            errs.append((TEACHER if frame in VERBATIM_PCT else READING) + f"{ids[0]} is not a selling candle on this frame (change {change_pct(bars, i)}, threshold -{THRESHOLD[frame]} percent)")
        confirm_positive = next((j for j in range(i + 1, len(bars)) if bars[j]["c"] > origin["h"] and bars[j]["end"] <= confirm_end), None)
        if confirm_positive is None:
            errs.append(TEACHER + "no close above the selling candle: its negativity still stands")
    elif rid == "pattern.engulf_bull":
        if not (i > 0 and origin["c"] > origin["o"] and _engulfs_body(origin, bars[i - 1])):
            errs.append(TEACHER + f"{ids[0]} is not a bullish engulfing candle")
        confirm_positive = next((j for j in later if bars[j]["c"] > origin["c"]), None)
        if confirm_positive is None:
            errs.append(READING + "price did not rise from this candle")
    elif rid == "zone.uptrend":
        l1, h1, l2, h2 = (bars[j] for j in pos)
        if not (pos[0] < pos[2] and pos[1] < pos[3] and l2["l"] > l1["l"] and h2["h"] > h1["h"]):
            errs.append(TEACHER + "the listed candles do not show a later low above the earlier low and a later high above the earlier high")
        if not all(_swing(bars, pos[n], "l", -1) for n in (0, 2)) or not all(_swing(bars, pos[n], "h", 1) for n in (1,)):
            errs.append(READING + "the listed lows and highs are not swing points")
        if not any(_close(lo, l2[x]) for x in "ohlc") or not any(_close(hi, l2[x]) for x in "ohlc"):
            errs.append(READING + "an uptrend zone is drawn on its later low candle")
        after_from = pos[2]
    elif current:
        if pattern["rule_id"] not in ("volume.above", "pattern.above_sell") or ids[0] != pattern["key_candle"] or frame != pattern["tf"]:
            errs.append(READING + "zone.current is positivity formed now: use it with volume.above or pattern.above_sell, origin = that pattern's key candle on the same frame")

    break_from = confirm_positive if confirm_positive is not None and rid in ("zone.broken_high", "candle.sell") else after_from
    below = next((j for j in range(break_from + 1, len(bars)) if bars[j]["c"] < lo_break - TOL), None)          # up to the cutoff, so a zone lost after the pattern completed is lost
    if below is not None and not current:
        errs.append((TEACHER if rid in KEEP_LOW_STATED else READING) + f"the zone was invalidated: {frames.cid(frame, bars[below])} closed below it")
    returns_needed = not current and not (rid == "candle.sell" and pattern["key_candle"] == ids[0])
    if returns_needed and pattern_low > hi + TOL:
        errs.append(TEACHER + f"the pattern did not reach the zone: its lowest point is above zone.hi {hi}")
    if not current and pattern["confirm_close"] < bottom_price - TOL:
        errs.append(READING + "the pattern completed below the zone, not in it")

    visits, inside = 0, False
    if confirm_positive is not None:
        left = False
        for j in range(confirm_positive + 1, len(bars)):
            if bars[j]["end"] > start_ms:
                break
            now = bars[j]["l"] <= hi
            left = left or not now
            visits += int(left and now and not inside)
            inside = now
    computed = STATE_INVALID if below is not None else (STATE_TESTED if visits else STATE_FRESH)
    facts.update({"break_or_confirmation_candle": frames.cid(frame, bars[confirm_positive]) if confirm_positive is not None else None, "earlier_returns": visits, "computed_state": computed,
                  "relied_on_engineering_readings": [] if errs else _relied_zone(rid, frame, bars, i),
                  "claimed_state": state or None, "invalidated_by": frames.cid(frame, bars[below]) if below is not None else None, "pattern_low_reaches": pattern_low})
    return errs, facts


def verify_stop(stop: Any, pattern: Dict[str, Any]) -> List[str]:
    """MSG.2137 and MSG.2367: the stop is the lowest point between the pattern's line and the close above it. A stop at or below that point is the teacher's; one above it is tighter than his."""
    s = number(stop)
    if s is None or not pattern:
        return []
    if s > pattern["lowest_point"] + TOL:
        return [TEACHER + f"method.stop: the stop {s} is above the pattern's lowest point; his stop is at that point (a wider stop must still pass the risk limits)"]
    return []


def verify_entry(entry: Dict[str, Any], data, symbol: str, cutoff_ms: int) -> Dict[str, Any]:
    """The methodological qualification of one proposal: zone, pattern and stop, each with problems and facts. No price, risk or policy judgement is made here."""
    pt = entry.get("pretrade") if isinstance(entry.get("pretrade"), dict) else {}
    frames = Frames(data, symbol, cutoff_ms)
    perr, pfacts = verify_pattern(pt.get("trigger"), frames)
    usable = pfacts if pfacts else {}
    zerr, zfacts = verify_zone(pt.get("zone"), frames, usable)
    return {"pattern_problems": perr, "zone_problems": zerr, "stop_problems": verify_stop(entry.get("stop"), usable), "pattern": pfacts, "zone": zfacts}


def report_view(pretrade: Dict[str, Any], facts: Dict[str, Any], data, symbol: str, cutoff_ms: int) -> Dict[str, Any]:
    """The same narrative with the mechanical fields the PTDP report needs filled from VERIFIED facts: frame name, zone state (never the ambiguous broken-top word) and candle times in ISO form."""
    import json
    out = json.loads(json.dumps(pretrade))
    frames = Frames(data, symbol, cutoff_ms)
    z, tg = out["zone"], out["trigger"]
    z["timeframe"] = FRAME_AR[facts["zone"]["frame"]]
    z["state"] = facts["zone"]["computed_state"]
    z["formed"] = ", ".join(facts["zone"]["origin"])
    bars = frames.bars(tg["tf"])

    def iso(cid):
        from atie.replay import iso_et
        return iso_et(bars[frames.find(tg["tf"], cid)]["end"])
    tg["at"] = iso(tg["at"])
    tg["candles"] = [iso(c) for c in tg["candles"]]
    return out
