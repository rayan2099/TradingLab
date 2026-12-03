#!/usr/bin/env python3
"""TradingLab v0.9: deterministic reasoning over verified observations.
B001-derived development rules, not an image recognizer or a live trading system.
No network, no order execution, no database writes.
"""
import argparse
import json
from pathlib import Path

# Distinct source scopes; message IDs refer to the local Telegram export.
SOURCES = {
    "gap_body": [208], "volume_exception": [209], "sell_upper": [259],
    "engulf": [260], "upper_close": [261], "gap_negativity": [262],
    "buy_gap_lower": [263], "engulf_rejection": [418],
    "entry_gate": [709, 260, 3089], "doji_context": [1197],
    "role_reversal": [1197], "shooting_exit": [1243, 1246],
    "buyer_continuity": [1305, 1315], "structure": [1307, 1318],
    "large_gap_volume": [1677], "inside_candidate": [1680],
    "fakey": [2451, 2454], "false_break": [3099],
    "higher_timeframe": [3086, 3102],
}

FLAGS = {
    "positive_zone", "negativity_removed", "bullish_pattern_complete",
    "intraday_context", "conditions_checked", "blocker_present",
    "engulf_verified", "candle_closed", "prior_engulfed",
    "mother_verified", "inside_directly_after_mother", "mother_low_broken",
    "closed_above_mother", "prior_low_broken", "closed_above_prior_low",
    "closed_above_break_candle", "doji_at_low", "broken_high_retested",
    "higher_low", "lower_high_broken", "shooting_star_verified",
    "closed_below_shooting_star", "ambiguous_chart",
    "penultimate_volume_high_closed_above", "buyer_continuity_verified",
}
SCOPES = {
    "gap_candle_body": ("open_to_close", "gap_body"),
    "selling_candle_negativity": ("above_selling_candle", "sell_upper"),
    "case_008_upper": ("close", "upper_close"),
    "case_010_buy_gap_lower": ("previous_close", "buy_gap_lower"),
    "large_gap_volume": ("close", "large_gap_volume"),
}

def analyze(facts):
    if not isinstance(facts, dict):
        raise ValueError("Expected observation object")
    unknown = set(facts) - FLAGS - {"boundary_context"}
    if unknown:
        raise ValueError("Unknown observations: " + str(sorted(unknown)))
    for k in FLAGS & set(facts):
        if facts[k] is not None and type(facts[k]) is not bool:
            raise ValueError(k + " must be boolean or null")
    f = facts.get
    rules = []
    def mark(rule):
        if rule not in rules:
            rules.append(rule)
    def all_true(*keys):
        return all(f(k) is True for k in keys)
    engulf = (all_true("engulf_verified", "candle_closed", "prior_engulfed")
               if f("engulf_verified") is not None else None)
    if engulf is True:
        mark("engulf")
    if f("prior_engulfed") is False:
        engulf = False
        mark("engulf_rejection")
    fakey_keys = ("mother_verified", "inside_directly_after_mother",
                  "mother_low_broken", "closed_above_mother")
    fakey = (False if any(f(k) is False for k in fakey_keys)
             else True if all_true(*fakey_keys) else None)
    if any(k in facts for k in fakey_keys):
        mark("fakey")
    # Case 019 says reclaim the prior low; the course registry also describes
    # a break-candle reference. Preserve both; do not silently equate them.
    false_break_candidate = (True if all_true("prior_low_broken", "closed_above_prior_low")
                             else False if any(f(k) is False for k in
                                                ("prior_low_broken", "closed_above_prior_low"))
                             else None)
    if false_break_candidate is True:
        mark("false_break")
    false_break_confirmed = (True if false_break_candidate is True and
                             f("closed_above_break_candle") is True else
                             False if false_break_candidate is False or
                             f("closed_above_break_candle") is False else None)
    boundary = None
    scope = f("boundary_context")
    if scope in SCOPES:
        boundary, rule = SCOPES[scope]
        mark(rule)
    elif scope is not None and scope != "ambiguous":
        raise ValueError("Unknown boundary context")
    positive = f("positive_zone")
    if engulf is True or all_true("lower_high_broken", "higher_low"):
        if positive is False:
            positive = None  # inconsistent observations; fail closed
        else:
            positive = True
    if all_true("lower_high_broken", "higher_low"):
        mark("structure")
    if f("doji_at_low") is True:
        mark("doji_context")
    if f("broken_high_retested") is True:
        mark("role_reversal")
    if f("buyer_continuity_verified") is not None:
        mark("buyer_continuity")
    if engulf is True and f("penultimate_volume_high_closed_above") is False:
        mark("volume_exception")
    shooting_exit = (True if all_true("shooting_star_verified",
                                      "closed_below_shooting_star", "intraday_context")
                     else False if any(f(k) is False for k in
                                        ("shooting_star_verified", "closed_below_shooting_star",
                                         "intraday_context")) else None)
    if f("shooting_star_verified") is True:
        mark("shooting_exit")
    if f("ambiguous_chart") is True:
        mark("higher_timeframe")
    # A detected candle or positive zone is not an automatic entry.
    pattern = f("bullish_pattern_complete")
    inferred = any(x is True for x in (engulf, fakey, false_break_confirmed))
    if inferred:
        pattern = None if pattern is False else True
    mark("entry_gate")
    zone = True if positive is True or f("negativity_removed") is True else (
        False if positive is False and f("negativity_removed") is False else None)
    if f("blocker_present") is True or shooting_exit is True:
        decision = "rejected"
    elif f("ambiguous_chart") is True or scope == "ambiguous":
        decision = "insufficient_evidence"
    elif (zone is True and pattern is True and
          all_true("intraday_context", "conditions_checked", "negativity_removed")
          and f("blocker_present") is False):
        decision = "methodology_setup"
    elif zone is True:
        decision = "positive_zone_pending"
    else:
        decision = "insufficient_evidence"
    return {
        "positive_zone": positive, "zone_eligible": zone,
        "engulf_complete": engulf, "fakey_complete": fakey,
        "false_break_candidate": false_break_candidate,
        "false_break_confirmed": false_break_confirmed,
        "boundary": boundary, "shooting_exit": shooting_exit,
        "bullish_pattern_complete": pattern,
        "decision": decision,
        "rule_ids": rules,
        "source_message_ids": sorted({i for r in rules for i in SOURCES[r]}),
        "note": "Structured observations only; not a trade instruction.",
    }

# Development regression assertions, not blind predictions. Scoped examples
# whose expert replies do not establish a complete answer are not scored.
TESTS = [
    ("001", {"boundary_context":"gap_candle_body"}, {"boundary":"open_to_close"}),
    ("002", {"engulf_verified":True,"candle_closed":True,"prior_engulfed":True,
             "penultimate_volume_high_closed_above":False},
     {"engulf_complete":True,"decision":"positive_zone_pending"}),
    ("006", {"boundary_context":"selling_candle_negativity"},
     {"boundary":"above_selling_candle"}),
    ("007", {"engulf_verified":True,"candle_closed":True,"prior_engulfed":True},
     {"positive_zone":True,"engulf_complete":True,"decision":"positive_zone_pending"}),
    ("008", {"boundary_context":"case_008_upper"}, {"boundary":"close"}),
    ("009", {"negativity_removed":True}, {"zone_eligible":True,"decision":"positive_zone_pending"}),
    ("010", {"boundary_context":"case_010_buy_gap_lower"}, {"boundary":"previous_close"}),
    ("011", {"engulf_verified":True,"prior_engulfed":False}, {"engulf_complete":False}),
    ("012", {"positive_zone":True,"bullish_pattern_complete":False},
     {"decision":"positive_zone_pending"}),
    ("013", {"doji_at_low":True,"broken_high_retested":True}, {"decision":"insufficient_evidence"}),
    ("014", {"shooting_star_verified":True,"closed_below_shooting_star":True,
             "intraday_context":False}, {"shooting_exit":False}),
    ("015", {"buyer_continuity_verified":True}, {"decision":"insufficient_evidence"}),
    ("016", {"lower_high_broken":True,"higher_low":True},
     {"positive_zone":True,"decision":"positive_zone_pending"}),
    ("017", {"boundary_context":"large_gap_volume"}, {"boundary":"close"}),
    ("018", {"mother_verified":True,"inside_directly_after_mother":True,
             "mother_low_broken":True,"closed_above_mother":False}, {"fakey_complete":False}),
    ("019", {"positive_zone":True,"prior_low_broken":True,"closed_above_prior_low":True},
     {"false_break_candidate":True,"false_break_confirmed":None,"decision":"positive_zone_pending"}),
    ("020", {"ambiguous_chart":True}, {"decision":"insufficient_evidence"}),
    ("edge-fakey-no-child", {"mother_verified":True,"inside_directly_after_mother":False,
      "mother_low_broken":True,"closed_above_mother":True}, {"fakey_complete":False}),
    ("edge-fakey-complete", {"mother_verified":True,"inside_directly_after_mother":True,
      "mother_low_broken":True,"closed_above_mother":True}, {"fakey_complete":True}),
    ("edge-blocker", {"positive_zone":True,"bullish_pattern_complete":True,
      "intraday_context":True,"conditions_checked":True,"negativity_removed":True,
      "blocker_present":True}, {"decision":"rejected"}),
    ("edge-setup", {"positive_zone":True,"bullish_pattern_complete":True,
      "intraday_context":True,"conditions_checked":True,"negativity_removed":True,
      "blocker_present":False}, {"decision":"methodology_setup"}),
    ("edge-unknown", {}, {"decision":"insufficient_evidence","fakey_complete":None}),
    ("edge-contradiction", {"positive_zone":False,"engulf_verified":True,
      "prior_engulfed":True,"candle_closed":True}, {"positive_zone":None}),
]

def selftest():
    failures = []
    assertions = 0
    for name, observations, expected in TESTS:
        actual = analyze(observations)
        for key, value in expected.items():
            assertions += 1
            if actual[key] != value:
                failures.append({"case":name,"key":key,"actual":actual[key],"expected":value})
    print(json.dumps({"development_tests":len(TESTS),"assertions":assertions,
                      "failures":failures,"blind_accuracy":None}, indent=2))
    if failures:
        raise SystemExit(1)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--observations", type=Path)
    a = p.parse_args()
    if a.selftest:
        selftest()
    elif a.observations:
        print(json.dumps(analyze(json.loads(a.observations.read_text())), ensure_ascii=False, indent=2))
    else:
        p.error("Select --selftest or --observations")

if __name__ == "__main__":
    main()
