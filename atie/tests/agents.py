"""Scripted stand-in agents for offline readiness checks. They read only what a real agent would be shown (the messages)."""
from __future__ import annotations

import json
import re

from atie.contract import CANDLE_ID

ASSESS = [{"rule_id": "zone.broken_high", "status": "MET"}, {"rule_id": "pattern.fakey", "status": "MET"}, {"rule_id": "method.stop", "status": "MET"},
          {"rule_id": "zone.downtrend", "status": "ABSENT"}, {"rule_id": "zone.seller", "status": "ABSENT"}]

PRETRADE = {
    "trend_ar": "مسار صاعد على الفاصل الأكبر حسب قراءة الوكيل",
    "zone": {"lo": 95.0, "hi": 99.0, "rule_id": "zone.broken_high", "type_ar": "منطقة مشتري", "timeframe": "يومي", "formed": "قبل أسبوعين", "state": "مختبرة",
             "state_evidence_ar": "السعر عاد للمنطقة ولمسها في الجلسة", "why_ar": "السعر الآن قريب من منطقة مشتري على اليومي، إذن نتداول من مكان وليس في الفراغ"},
    "trigger": {"rule_id": "pattern.fakey", "tf": 15, "at": None, "level": None, "candles": [], "pattern_low": None, "detail_ar": "الشمعة الأخيرة أغلقت أعلى المستوى", "relation_ar": "النموذج اكتمل داخل منطقة المشتري ويدعم الصعود"},
    "golden_rule": {"kind": "positive", "factor_ar": "إغلاق الشمعة فوق مستوى النموذج", "how_ar": "أغلق السعر أعلى المستوى على الربع ساعة، إذن تحققت الإيجابية"},
    "opposing": [{"factor_ar": "العمولة والانزلاق ينقصون من الربح", "kind": "spread", "blocking": False, "why_not_blocking_ar": "حسبناها في المخاطرة والعائد والهدف يبقى رابحا"}],
    "stop_reason_ar": "تحت قاع النموذج على الربع ساعة", "target_rationale_ar": "ضعف المخاطرة، اختيار الوكيل",
    "scenarios": {"positive_ar": "إذا وصل السعر للهدف نخرج", "negative_ar": "إذا كسر الوقف نخرج", "neutral_ar": "إذا تذبذب السعر ننتظر"},
    "reasons_ar": ["السعر قرب منطقة مشتري والنموذج مكتمل والمخاطرة داخل الحد"], "invalidate_if_ar": "إذا فتح السعر تحت الوقف أو تحرك كثيرا عن الدخول"}


def bar_at(data, symbol, tick_ms):
    return data.closed_15m(symbol, tick_ms)[-1]


# o, h, l, c of eight 15m bars as fractions of the last close: a top (second bar), its break (fourth), then a mother, an inside bar, a break of the mother's low and a close above its high
PLANT = ((.993, .994, .992, .993), (.993, .995, .992, .994), (.994, .9945, .992, .993), (.993, .9975, .993, .997),
         (.997, .998, .994, .996), (.996, .9975, .9945, .9965), (.9965, .9968, .993, .995), (.995, 1.0005, .9945, 1.0))


def plant_setup(data, symbol, tick_ms):
    """Writes a real fakey over a real broken top into the last eight closed 15m bars of a SYNTHETIC fixture (the last close, so the entry price, is unchanged) and returns claims that are then
    true of that data. It never consults the host verifier. Never use it on market data."""
    from core.market_tools import MarketView
    bars = data.closed_15m(symbol, tick_ms)[-8:]
    close = bars[-1]["c"]
    for b, (o, h, l, c) in zip(bars, PLANT):
        b.update(o=round(close * o, 2), h=round(close * h, 2), l=round(close * l, 2), c=round(close * c, 2))
    bars[-1]["c"] = close
    ids = [MarketView.cid(b, 15) for b in bars]
    zone = {"rule_id": "zone.broken_high", "frame": 15, "origin": [ids[1]], "lo": bars[1]["l"], "hi": bars[1]["h"], "state": "بكر"}
    trigger = {"rule_id": "pattern.fakey", "tf": 15, "at": ids[7], "level": bars[4]["h"], "candles": ids[4:], "pattern_low": min(b["l"] for b in bars[4:])}
    return zone, trigger


class EnterOnce:
    """Investigates (candles + knowledge), then enters `symbol` at tick `enter_tick`, holds, then exits at `exit_tick`. Everything else: no entry."""

    def __init__(self, data, symbol, enter_tick, exit_tick=None, evidence_override=None, bad_unit=True):
        self.data, self.symbol, self.enter_tick, self.exit_tick = data, symbol, enter_tick, exit_tick
        self.evidence_override, self.bad_unit = evidence_override, bad_unit
        self.tick = 0
        self.last_brief = None
        self.entered = False

    def __call__(self, messages, n):
        user_first = messages[1]["content"]
        brief = json.loads(user_first)
        if brief is not self.last_brief and (self.last_brief is None or brief["tick_et"] != self.last_brief["tick_et"]):
            self.tick += 1
            self.last_brief = brief
        t_iso = brief["tick_et"]
        last = messages[-1]["content"]
        base = {"summary": f"tick {self.tick}", "focus": [self.symbol], "notes_for_next_tick": "n"}
        pos = brief["portfolio"]["positions"]
        if self.tick == self.enter_tick and not self.entered:
            from atie.replay import iso_et
            tick_end = next(b["end"] for b in self.data.bars15[self.symbol] if iso_et(b["end"]) == t_iso)
            zone, trigger = plant_setup(self.data, self.symbol, tick_end)          # before the tools answer, so what the agent is shown is what it claims
            if not last.startswith("RESULTS:"):
                return json.dumps({"requests": [{"tool": "market", "symbol": self.symbol, "op": "candles", "frame": 15, "n": 4}, {"tool": "knowledge", "op": "search", "query": "buyer zone"}]})
            ids = self.evidence_override if self.evidence_override is not None else CANDLE_ID.findall(last)[:2]
            pt = json.loads(json.dumps(PRETRADE))
            pt["zone"].update(zone)
            pt["trigger"].update(trigger)
            entry = round(bar_at(self.data, self.symbol, tick_end)["c"], 2)
            refs = [{"unit_id": "cvr:L1", "span": [0, 10], "claim": "zone"}] + ([{"unit_id": "not:delivered"}] if self.bad_unit else [])
            self.entered = True
            return json.dumps({**base, "entries": [{"symbol": self.symbol, "entry": entry, "stop": round(entry * 0.99, 2), "target": round(entry + 2.5 * (entry - round(entry * 0.99, 2)), 2), "hypothesis": "h",
                                                     "evidence_ids": ids, "knowledge_refs": refs, "rule_assessments": ASSESS, "pretrade": pt}]})
        if self.exit_tick and self.tick == self.exit_tick and pos:
            return json.dumps({**base, "manage": [{"position_id": pos[0]["position_id"], "action": "EXIT", "reason": "plan"}]})
        if pos and self.tick == self.enter_tick + 1:
            return json.dumps({**base, "manage": [{"position_id": pos[0]["position_id"], "action": "HOLD", "reason": "ok"}]})
        return json.dumps({**base, "uncertainty": {"kind": "NONE"}})


class BreakoutStub:
    """NOT a model: a deterministic stand-in that exercises the loop on real bars (investigate, enter, hold). Wiring evidence only."""

    def __init__(self, data, lookback=12, max_entries=3):
        self.data, self.lookback, self.entries, self.max_entries = data, lookback, 0, max_entries
        self.target = None

    def __call__(self, messages, n):
        from atie.replay import iso_et
        brief = json.loads(messages[1]["content"])
        t_iso, last = brief["tick_et"], messages[-1]["content"]
        base = {"summary": "stub scan", "focus": [], "notes_for_next_tick": "stub"}
        held = {p["symbol"] for p in brief["portfolio"]["positions"]}
        if not last.startswith("RESULTS:"):
            for s in self.data.symbols:
                if s in held or self.entries >= self.max_entries:
                    continue
                bars = [b for b in self.data.bars15[s] if iso_et(b["end"]) <= t_iso]
                if len(bars) <= self.lookback + 1:
                    continue
                b, prev = bars[-1], bars[-1 - self.lookback:-1]
                if b["c"] > max(x["h"] for x in prev) and b["et_date"] == prev[-1]["et_date"] and len(brief["portfolio"]["positions"]) < 3:
                    self.target = (s, b, min(x["l"] for x in prev))
                    return json.dumps({"requests": [{"tool": "market", "symbol": s, "op": "candles", "frame": 15, "n": 4}]})
            return json.dumps({**base, "uncertainty": {"kind": "NONE"}})
        s, b, low = self.target
        t_iso_bar = iso_et(b["end"])
        entry, stop = round(b["c"], 2), round(min(low, b["c"] * 0.99), 2)
        stop = max(stop, round(entry * 0.97, 2))
        pt = json.loads(json.dumps(PRETRADE))
        pt["zone"].update({"lo": round(low * 0.99, 2), "hi": round(low, 2)})
        pt["trigger"].update({"at": t_iso_bar, "level": round(max(x["h"] for x in self.data.closed_15m(s, b["end"])[-13:-1]), 2), "candles": [t_iso_bar], "pattern_low": stop})
        self.entries += 1
        return json.dumps({**base, "focus": [s], "entries": [{"symbol": s, "entry": entry, "stop": stop, "target": round(entry + 2.05 * (entry - stop), 2), "hypothesis": "breakout stub",
                                                                 "evidence_ids": CANDLE_ID.findall(last)[:2], "rule_assessments": ASSESS, "pretrade": pt}]})
