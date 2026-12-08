"""V2-HYPOTHESIS-01 experiment runner. Offline research arithmetic only: no model, position, order or permit.

  python scripts/v2_experiment.py parity           # research copy with switches off vs evaluate_v1_setup, every close
  python scripts/v2_experiment.py freeze           # writes the manifest (commit it before the next step)
  python scripts/v2_experiment.py signals          # every configuration; no later candle is read
  python scripts/v2_experiment.py outcomes         # hypothetical results and all measures
"""
from __future__ import annotations

import bisect
import hashlib
import json
import pickle
import random
import statistics as st
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "runtime"):
    sys.path.insert(0, str(p))

from core import deterministic_engine as de  # noqa: E402
from core import v2_hypothesis as v2  # noqa: E402
from core import v2_outcomes as vo  # noqa: E402
from core.structural_trend import classify_structure  # noqa: E402
from platform_v3 import ScheduledPlatform  # noqa: E402

OUT = Path.home() / "TradingLab_Data" / "research_historical" / "v2_01"
PUBLIC_MANIFEST = REPO / "docs" / "V2_01_MANIFEST.json"
CODE = ["core/v2_hypothesis.py", "core/v2_outcomes.py", "scripts/v2_experiment.py", "scripts/v2_prepare.py",
        "core/deterministic_engine.py", "core/structural_trend.py", "runtime/methodology_v12.py",
        "runtime/platform_v3.py", "runtime/zones.py"]
FIRST, LAST = "2026-07-15", "2026-08-31"
PERIODS = (("2026-07-15..07-31", "2026-07-31"), ("2026-08-01..08-15", "2026-08-15"), ("2026-08-16..08-31", LAST))
ORIGINAL_34 = ("hypothesis_origin", "first_run_other", "frozen_case_stock", "development_other")
MIN_FOR_PRELIMINARY = 30


@dataclass(frozen=True)
class Config:
    name: str
    stage: str                      # baseline | single | combination | reference
    pattern: v2.PatternRule = v2.V1_PATTERN
    zones: v2.ZoneRule = v2.V1_ZONES
    clearance: bool = True
    frame: int = 15
    trends: tuple = ("V1", "ENGINE")  # V1 = engine trend label gate + D-117; ENGINE = before D-117 (descriptive)


P, Z = v2.PatternRule, v2.ZoneRule
STRUCTURAL = tuple(f"{a}:{k}" for k in (1, 2, 3) for a in v2.ALIGN)
FULL = P(min_len=3, cross_session=True, every_mother=True)
CONFIGS = [
    Config("B0", "baseline"),
    Config("B0_5m", "baseline", frame=5),
    Config("T_trend_grid", "single", trends=STRUCTURAL),     # alignment and trend pivot width on V1 signals
    Config("H1_no_2R", "single", clearance=False),
    Config("H2_seller_k2", "single", zones=Z(seller_k=2)),
    Config("H2_seller_k3", "single", zones=Z(seller_k=3)),
    Config("H2_buyer_k2", "single", zones=Z(buyer_k=2)),
    Config("H2_buyer_k3", "single", zones=Z(buyer_k=3)),
    Config("H3_reclaimed_zones", "single", zones=Z(reclaim=True)),
    Config("H4_all_mothers", "single", pattern=P(every_mother=True)),
    Config("H5_cross_session", "single", pattern=P(cross_session=True)),
    Config("H6A_three_candle", "single", pattern=P(min_len=3)),
    Config("H6A_three_candle_5m", "single", pattern=P(min_len=3), frame=5),
    Config("H6B_separate_sweep", "single", pattern=P(separate_sweep=True)),
    Config("H6B_separate_sweep_5m", "single", pattern=P(separate_sweep=True), frame=5),
    Config("H7_duration_80", "single", pattern=P(max_len=80)),
    Config("H4L_all_mothers_80", "combination", pattern=P(max_len=80, every_mother=True)),
    Config("C0_combined_with_2R", "combination", pattern=FULL, zones=Z(reclaim=True)),
    Config("C1_combined", "combination", pattern=FULL, zones=Z(reclaim=True), clearance=False),
    Config("C2_combined_seller_k2", "combination", pattern=FULL, zones=Z(seller_k=2, reclaim=True), clearance=False),
    Config("C3_combined_seller_k3", "combination", pattern=FULL, zones=Z(seller_k=3, reclaim=True), clearance=False),
    Config("C4_combined_80", "combination", pattern=P(min_len=3, max_len=80, cross_session=True, every_mother=True),
           zones=Z(reclaim=True), clearance=False),
    Config("C5_combined_60m_not_down", "combination", pattern=FULL, zones=Z(reclaim=True), clearance=False,
           trends=("daily_up_60m_not_down:1",)),
    Config("C6_combined_daily_only", "combination", pattern=FULL, zones=Z(reclaim=True), clearance=False,
           trends=("daily_up_60m_info_only:1",)),
    Config("R0_pattern_only", "reference"),                     # only the 3% execution limit
]
ZONE_RULES = {f: sorted({c.zones for c in CONFIGS if c.frame == f}, key=str) for f in (15, 5)}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def universe():
    return json.loads((OUT / "universe.json").read_text())


# ---------------------------------------------------------------------------------------------- data (read only)
def load_frames(symbol: str, expected_sha: str):
    path = OUT / "slices" / f"{symbol}.json"
    if sha(path) != expected_sha:
        raise SystemExit(f"slice changed: {path.name}")
    data = json.loads(path.read_text())
    feed = ScheduledPlatform(data["rows"], symbol, data["sessions"], 1, data["source"])
    feed.cut = feed.total
    day = lambda ms: datetime.fromtimestamp(ms / 1000.0, tz=de.ET)
    frames = {f: [{**b, "et_date": day(b["t"]).date().isoformat(),
                   "closes_session": (day(b["end"]).hour, day(b["end"]).minute) == (16, 0)}
                  for b in feed.read_frame(f)] for f in (5, 15, 60, 1440)}
    return frames


def closes(frames, frame, frozen_days):
    """(cutoff, frames visible at that close) for every close in the window, frozen case days left out."""
    ends = {f: [b["end"] for b in v] for f, v in frames.items()}
    for bar in frames[frame]:
        if not FIRST <= bar["et_date"] <= LAST or bar["et_date"] in frozen_days:
            continue
        cut = bar["end"]
        yield cut, bar["et_date"], {f: v[max(0, bisect.bisect_right(ends[f], cut) - 500):
                                         bisect.bisect_right(ends[f], cut)] for f, v in frames.items()}


# ------------------------------------------------------------------------------------------------------- parity
def parity_symbol(row):
    frames = load_frames(row["symbol"], row["slice_sha256"])
    provider = de.DeterministicControlDecisionProvider()
    count, mismatches = Counter(), []
    for frame in (15, 5):
        for cut, _, view in closes(frames, frame, set(row["frozen_days"])):
            frozen_v1 = de.evaluate_v1_setup(row["symbol"], view, cut, ltf_frame=frame)
            research = v2.evaluate(row["symbol"], view, cut, ltf_frame=frame)
            count[f"{frame}m_closes"] += 1
            count[f"{frame}m_status_{frozen_v1.status}"] += 1
            same = (asdict(frozen_v1) == asdict(research)
                    and provider.decide(frozen_v1) == provider.decide(research))
            if frozen_v1.pattern is not None:
                count["pattern_closes_compared"] += 1
                for tf, key in ((1440, 0), (60, 1)):
                    count["trend_states_compared"] += 1
                    same &= classify_structure(view[tf], cut)["state"] == v2.classify(view[tf], 1)
                zones = v2.zone_sets(view[60], view[1440], cut, v2.V1_ZONES)
                engine = (de.detect_broken_high_buyer_zones(view[60][-120:], "60m", cut)
                          + de.detect_broken_high_buyer_zones(view[1440][-120:], "daily", cut),
                          de.detect_unbroken_seller_zones(view[60][-120:], "60m", cut)
                          + de.detect_unbroken_seller_zones(view[1440][-120:], "daily", cut))
                same &= zones == engine
                f = v2.gate_facts(v2.select(v2.completed_mothers(view[frame], frame), v2.V1_PATTERN)[0], *zones,
                                  v2.legacy_trends(view[60], view[1440]))
                # the experiment's own eligibility function must agree with the engine
                engine_ok = v2.blockers(f, {}, "ENGINE") == []
                same &= engine_ok == frozen_v1.eligible
            if not same:
                mismatches.append([row["symbol"], frame, cut])
    return count, mismatches


def parity():
    rows = universe()["symbols"]
    total, bad = Counter(), []
    with ProcessPoolExecutor() as pool:
        for count, mismatches in pool.map(parity_symbol, rows):
            total.update(count)
            bad += mismatches
    result = {"symbols": len(rows), "counts": dict(sorted(total.items())), "mismatches": len(bad),
              "code_sha256": {c: sha(REPO / c) for c in CODE}}
    (OUT / "parity.json").write_text(json.dumps({**result, "mismatch_examples": bad[:20]}, indent=1))
    print(json.dumps({k: v for k, v in result.items() if k != "code_sha256"}, indent=1))
    if bad:
        raise SystemExit("PARITY FAILED: stop and investigate before any comparison")


# ------------------------------------------------------------------------------------------------------- freeze
def manifest_body():
    uni = universe()
    done = json.loads((OUT / "parity.json").read_text())
    if done["mismatches"] or done["code_sha256"] != {c: sha(REPO / c) for c in CODE}:
        raise SystemExit("parity must pass on exactly this code before freezing")
    return {
        "experiment": "V2-HYPOTHESIS-01", "authorization": "cmsg_01HQSEBXCPjGGo16mFvVNwDu8fdnrJ9tiMMq3vK4rw8Ktw",
        "window_et": [FIRST, LAST], "periods": [p for p, _ in PERIODS],
        "configs": [asdict(c) for c in CONFIGS], "scenarios": vo.SCENARIOS,
        "outcome_rules": {"hold_sessions": vo.HOLD_SESSIONS, "target_r": vo.TARGET_R, "max_fill_risk": vo.MAX_FILL_RISK,
                          "path": "5m candles from the next open", "both_levels_in_one_candle":
                          "stop first (primary); target first reported as a bound"},
        "definitions": {
            "opportunity": "(symbol, frame, confirmation candle, stop price)",
            "one_trade_per_sweep": "a later confirmation reusing the same lowest-low candle is a duplicate",
            "open_trade": "a signal while the same symbol's hypothetical trade is open is skipped (overlap)",
            "several_stops_at_one_close": "the lowest stop (largest risk) is used",
            "all_mothers_bounds": "any = some mother in the cluster passes; all = every mother passes",
            "frozen_cases": "skip the day; drop a candidate whose pattern or 4-session holding period touches it",
            "incomplete": "data ends before an exit; counted, never filled in",
            "drawdown": "no portfolio drawdown (no capital allocation is defined); largest fall of the summed R sequence",
            "reporting": f"fewer than {MIN_FOR_PRELIMINARY} completed outcomes: descriptive only; otherwise preliminary "
                         "development evidence with a 95% interval from resampling symbols (2000, seed 1)",
            "recommendations": "chosen for coverage and method support, never by best outcome",
        },
        "already_seen": "docs/TREND_SENSITIVITY_2026-12-08.md §5 showed outcomes for the trend settings on the original "
                        "34 symbols; those cells are not outcome-blind there",
        "integrity": uni["integrity"],
        "code_sha256": done["code_sha256"],
        "parity": {"symbols": done["symbols"], "counts": done["counts"], "mismatches": done["mismatches"]},
        "private_universe_sha256": sha(OUT / "universe.json"),
    }


def freeze():
    if (OUT / "results.json").exists():
        raise SystemExit("results already exist; a re-freeze after outcomes must be recorded by hand")
    PUBLIC_MANIFEST.write_text(json.dumps(manifest_body(), indent=1) + "\n")
    print("manifest written", sha(PUBLIC_MANIFEST))


def require_frozen():
    committed = subprocess.run(["git", "-C", str(REPO), "show", "HEAD:docs/V2_01_MANIFEST.json"],
                               capture_output=True, check=True).stdout
    if committed != PUBLIC_MANIFEST.read_bytes():
        raise SystemExit("manifest is not the committed one")
    m = json.loads(committed)
    if m["code_sha256"] != {c: sha(REPO / c) for c in CODE} or m["private_universe_sha256"] != sha(OUT / "universe.json"):
        raise SystemExit("code or data changed after the freeze")
    return hashlib.sha256(committed).hexdigest()


# ------------------------------------------------------------------------------------------------------ signals
def merged_areas(zones):
    areas, top = 0, float("-inf")
    for z in sorted(zones, key=lambda z: z["lo"]):
        areas += z["lo"] > top
        top = max(top, z["hi"])
    return areas


def signals_symbol(row):
    frames = load_frames(row["symbol"], row["slice_sha256"])
    sessions = sorted({b["et_date"] for b in frames[5]})
    frozen = set(row["frozen_days"])
    out = {"symbol": row["symbol"], "group": row["group"], "closes": {}, "events": {15: [], 5: []}}
    for frame in (15, 5):
        cache = {}
        n = 0
        for cut, day, view in closes(frames, frame, frozen):
            n += 1
            mothers = v2.completed_mothers(view[frame], frame)
            if not mothers:
                continue
            legacy = v2.legacy_trends(view[60], view[1440])
            states = v2.trend_states(view[60], view[1440])
            when = datetime.fromtimestamp(cut / 1000.0, tz=de.ET)
            at = bisect.bisect_right(sessions, day) if (when.hour, when.minute) == (16, 0) else sessions.index(day)
            holding = set(sessions[at:at + 1 + vo.HOLD_SESSIONS])
            event = {"cut": cut, "day": day, "states": states, "mothers": []}
            for m in mothers:
                dates = {b["et_date"] for b in m["seq"]}
                item = {k: m[k] for k in ("len", "cross", "separate_sweep", "observed_low", "low_t", "candles_after_low")}
                item["mother_t"] = m["seq"][0]["t"]
                item["frozen_touch"] = bool(frozen & (dates | holding))
                item["facts"] = {}
                for rule in ZONE_RULES[frame]:
                    key = (rule, view[60][-1]["end"] if view[60] else 0, view[1440][-1]["end"] if view[1440] else 0)
                    if key not in cache:
                        cache[key] = v2.zone_sets(view[60], view[1440], cut, rule)
                    f = v2.gate_facts(m, *cache[key], legacy)
                    near = f["nearest"]
                    item["facts"][rule] = {
                        **{k: f[k] for k in ("entry", "stop", "pattern_stop_pct", "stop_pct", "rr", "stop_pattern",
                                             "stop_exec", "no_bz", "below_bz", "legacy_down", "inside_seller",
                                             "conflicting", "clearance", "wide", "buyer_zones_touched")},
                        "sellers_above": len(f["above"]), "seller_areas_above": merged_areas(f["above"]),
                        "nearest": (near["lo"], near["hi"], near["timeframe"]) if near else None}
                event["mothers"].append(item)
            out["events"][frame].append(event)
        out["closes"][frame] = n
    return out


def signals():
    frozen_hash = require_frozen()
    rows = universe()["symbols"]
    with ProcessPoolExecutor() as pool:
        result = list(pool.map(signals_symbol, rows))
    (OUT / "signals.pkl").write_bytes(pickle.dumps({"manifest": frozen_hash, "symbols": result}))
    print("signals written; baseline path check:",
          check_baseline(result, json.loads(PUBLIC_MANIFEST.read_text())["parity"]["counts"]))


# ------------------------------------------------------------------------------------- selection per configuration
def candidates(config: Config, event, trend: str, bound: str, drop_frozen: bool = True):
    """Opportunity clusters at one close: [(stop, representative mother, blockers)] plus the number dropped."""
    chosen = v2.select(event["mothers"], config.pattern)
    kept = [m for m in chosen if not (drop_frozen and m["frozen_touch"])]
    dropped = len(chosen) - len(kept)
    clusters = defaultdict(list)
    for m in kept:
        clusters[m["observed_low"]].append(m)
    out = []
    for stop, mothers in sorted(clusters.items()):
        judged = []
        for m in mothers:
            f = m["facts"][config.zones]
            why = (["execution_stop_gt_3pct"] if f["stop_exec"] else []) if config.stage == "reference" \
                else v2.blockers(f, event["states"], trend, config.clearance)
            judged.append((m, why))
        passing = [j for j in judged if not j[1]]
        failing = [j for j in judged if j[1]]
        ok = bool(passing) if bound == "any" else not failing
        rep = (passing if ok else failing)[0]
        out.append((stop, rep[0], [] if ok else rep[1]))
    return out, dropped


def views(config: Config):
    for trend in (("none",) if config.stage == "reference" else config.trends):
        for bound in (("any", "all") if config.pattern.every_mother else ("any",)):
            yield trend, bound


def label(config, trend, bound):
    return f"{config.name}|{trend}" + (f"|{bound}" if config.pattern.every_mother else "")


def evaluate_view(config: Config, symbols, trend: str, bound: str, drop_frozen: bool = True):
    """Eligibility for one configuration view. Reads signal facts only, never a later candle."""
    funnel, why_count, sole = Counter(), Counter(), Counter()
    eligible, seen, mothers_at, keys = [], [], {}, set()
    for sym in symbols:
        funnel["closes_examined"] += sym["closes"][config.frame]
        for event in sym["events"][config.frame]:
            found, dropped = candidates(config, event, trend, bound, drop_frozen)
            funnel["mothers_dropped_for_frozen_case"] += dropped
            if not found:
                continue
            funnel["closes_with_pattern"] += 1
            mothers_at[(sym["symbol"], event["cut"])] = frozenset(
                m["mother_t"] for m in v2.select(event["mothers"], config.pattern)
                if not (drop_frozen and m["frozen_touch"]))
            passing = []
            for stop, mother, why in found:
                funnel["opportunities"] += 1
                why_count.update(why)
                if len(why) == 1:
                    sole[why[0]] += 1
                seen.append((sym["symbol"], event["cut"], mother))
                if not why:
                    funnel["eligible_opportunities"] += 1
                    keys.add((sym["symbol"], event["cut"], stop))
                    passing.append((sym["symbol"], sym["group"], event["cut"], event["day"], stop, mother))
            if passing:
                eligible.append(min(passing, key=lambda s: s[4]))  # lowest stop, never the smallest risk
                funnel["eligible_closes"] += 1
    return {"funnel": funnel, "rejections": why_count, "sole": sole, "eligible": eligible, "seen": seen,
            "mothers_at": mothers_at, "keys": keys}


def check_baseline(symbols, parity_counts):
    """The path the arms use must give the same pattern closes and engine-eligible closes as the V1 comparison."""
    out = {}
    for config in CONFIGS[:2]:
        f = evaluate_view(config, symbols, "ENGINE", "any", drop_frozen=False)["funnel"]
        want = parity_counts[f"{config.frame}m_status_QUALIFIED"]
        patterns = sum(parity_counts.get(f"{config.frame}m_status_{s}", 0) for s in ("QUALIFIED", "REJECTED", "ABSTAIN"))
        out[config.name] = {"pattern_closes": f["closes_with_pattern"], "eligible": f["eligible_closes"]}
        if (f["closes_with_pattern"], f["eligible_closes"]) != (patterns, want):
            raise SystemExit(f"baseline path differs from V1 at {config.frame}m: {out[config.name]} != {patterns}, {want}")
    return out


# ----------------------------------------------------------------------------------------------------- outcomes
def stats(trades, seed=1):
    values = [t["net_r"] for t in trades]
    if not values:
        return {"n": 0}
    gains, losses = sum(v for v in values if v > 0), -sum(v for v in values if v < 0)
    total, peak, fall = 0.0, 0.0, 0.0
    for t in sorted(trades, key=lambda t: (t["cut"], t["symbol"])):
        total += t["net_r"]
        peak = max(peak, total)
        fall = max(fall, peak - total)
    by_symbol = defaultdict(float)
    for t in trades:
        by_symbol[t["symbol"]] += t["net_r"]
    best = max(by_symbol, key=by_symbol.get)
    rest = [t["net_r"] for t in trades if t["symbol"] != best]
    out = {"n": len(values), "symbols": len(by_symbol), "symbol_days": len({(t["symbol"], t["day"]) for t in trades}),
           "wins": sum(v > 0 for v in values), "mean_net_r": round(st.mean(values), 3),
           "median_net_r": round(st.median(values), 3), "sum_net_r": round(sum(values), 2),
           "profit_factor": round(gains / losses, 2) if losses else None,
           "median_mfe_r": round(st.median(t["mfe_r"] for t in trades), 2),
           "median_mae_r": round(st.median(t["mae_r"] for t in trades), 2),
           "ambiguous_candles": sum(t["ambiguous_bar"] for t in trades),
           "exits": dict(Counter(t["reason"] for t in trades)),
           "largest_fall_of_r_sequence": round(fall, 2),
           "best_symbol_share_of_gains": round(max(0.0, by_symbol[best]) / gains, 2) if gains else None,
           "mean_without_best_symbol": round(st.mean(rest), 3) if rest else None}
    if len(values) >= MIN_FOR_PRELIMINARY:
        rng, groups, means = random.Random(seed), defaultdict(list), []
        for t in trades:
            groups[t["symbol"]].append(t["net_r"])
        names = sorted(groups)
        for _ in range(2000):
            sample = [v for s in rng.choices(names, k=len(names)) for v in groups[s]]
            means.append(st.mean(sample))
        means.sort()
        out["mean_95pct_interval_by_symbol"] = [round(means[49], 3), round(means[1949], 3)]
    return out


def brief(trades):
    values = [t["net_r"] for t in trades]
    return {"n": len(values), "wins": sum(v > 0 for v in values),
            "mean_net_r": round(st.mean(values), 3) if values else None,
            "sum_net_r": round(sum(values), 2) if values else 0.0}


def run_trades(signals_, path_of, scenario, target_first=False):
    """Sequential, per symbol. signals_: [(symbol, group, cut, day, stop, mother)] of eligible opportunities."""
    trades, tally = [], Counter()
    used, open_until = set(), {}
    for symbol, group, cut, day, stop, mother in sorted(signals_, key=lambda s: (s[0], s[2], s[4])):
        if (symbol, mother["low_t"]) in used:
            tally["duplicate_same_sweep_low"] += 1
            continue
        if open_until.get(symbol, 0) > cut:
            tally["skipped_trade_already_open"] += 1
            continue
        res = vo.outcome(path_of(symbol, cut), stop, **vo.SCENARIOS[scenario], target_first=target_first)
        tally[res["status"]] += 1
        if res["status"] == "skipped_fill_risk":
            continue
        used.add((symbol, mother["low_t"]))
        if res["status"] == "incomplete":
            open_until[symbol] = float("inf")
            continue
        open_until[symbol] = res["exit_end"]
        trades.append({**res, "symbol": symbol, "group": group, "cut": cut, "day": day})
    return trades, tally


def outcomes():
    frozen_hash = require_frozen()
    data = pickle.loads((OUT / "signals.pkl").read_bytes())
    if data["manifest"] != frozen_hash:
        raise SystemExit("signals were produced under a different manifest")
    rows = {r["symbol"]: r for r in universe()["symbols"]}
    paths, frames_of = {}, {}
    for symbol, row in rows.items():
        frames_of[symbol] = load_frames(symbol, row["slice_sha256"])
        paths[symbol] = (frames_of[symbol][5], [b["t"] for b in frames_of[symbol][5]])

    def path_of(symbol, cut):
        bars, starts = paths[symbol]
        i = bisect.bisect_left(starts, cut)
        return bars[i:i + 400]

    def reaction(symbol, cut, near):
        lo, hi, timeframe = near
        later = path_of(symbol, cut)
        days = sorted({b["et_date"] for b in later})[:1 + vo.HOLD_SESSIONS]
        reached = any(b["h"] >= lo for b in later if b["et_date"] in days)
        frame = 60 if timeframe == "60m" else 1440
        broke = any(b["c"] > hi for b in frames_of[symbol][frame] if b["end"] > cut and b["et_date"] in days)
        return reached, broke

    results, per_symbol = {}, []
    check_baseline(data["symbols"], json.loads(PUBLIC_MANIFEST.read_text())["parity"]["counts"])
    reference = {(c.frame, trend): evaluate_view(c, data["symbols"], trend, "any")
                 for c in CONFIGS[:2] for trend in c.trends}
    for config in CONFIGS:
        for trend, bound in views(config):
            name = label(config, trend, bound)
            view = evaluate_view(config, data["symbols"], trend, bound)
            funnel, why_count, sole = view["funnel"], view["rejections"], view["sole"]
            eligible, seen, mothers_at = view["eligible"], view["seen"], view["mothers_at"]
            baseline = reference.get((config.frame, trend), reference[(config.frame, "V1")])

            facts = [m["facts"][config.zones] for _, _, m in seen]
            near = [reaction(s, c, m["facts"][config.zones]["nearest"]) for s, c, m in seen
                    if m["facts"][config.zones]["nearest"]]
            med = lambda xs: round(st.median(xs), 2) if xs else None
            measures = {
                "zone_relevance": {
                    "median_seller_zones_above": med([f["sellers_above"] for f in facts]),
                    "median_seller_price_areas_above": med([f["seller_areas_above"] for f in facts]),
                    "median_nearest_seller_distance_r": med([f["rr"] for f in facts if f["rr"] is not None]),
                    "share_with_buyer_zone": round(sum(f["buyer_zones_touched"] > 0 for f in facts) / len(facts), 3) if facts else None,
                    "proxy_nearest_seller_reached": sum(r for r, _ in near),
                    "proxy_then_closed_above_it": sum(r and b for r, b in near),
                    "proxy_of": len(near)},
                "stop_compliance": {
                    "opportunities": len(facts),
                    "pattern_line_within_3pct": sum(f["pattern_stop_pct"] <= 3.0 for f in facts),
                    "confirm_close_within_3pct": sum(not f["stop_exec"] for f in facts)},
                "discovery_delay_minutes_low_to_confirm": {
                    "all_opportunities_median": med([m["candles_after_low"] * config.frame for _, _, m in seen]),
                    "eligible_median": med([m["candles_after_low"] * config.frame for *_, m in eligible])},
            }
            base_closes = baseline["mothers_at"]
            shared = mothers_at.keys() & base_closes.keys()
            measures["pattern_coverage_vs_baseline"] = {
                "new_closes": len(mothers_at.keys() - base_closes.keys()),
                "lost_closes": len(base_closes.keys() - mothers_at.keys()),
                "shared_closes_where_v1_mother_not_used": sum(not base_closes[k] <= mothers_at[k] for k in shared),
                "shared_closes_with_extra_mothers": sum(bool(mothers_at[k] - base_closes[k]) for k in shared)}
            measures["eligibility_vs_baseline"] = {
                "baseline": f"{'B0' if config.frame == 15 else 'B0_5m'}|{trend if (config.frame, trend) in reference else 'V1'}",
                "opportunities_added": len(view["keys"] - baseline["keys"]),
                "opportunities_removed": len(baseline["keys"] - view["keys"])}

            scen = {}
            for key, scenario, first in (("base", "base", False), ("low_cost", "low_cost", False),
                                         ("stress", "stress", False), ("base_target_first", "base", True)):
                trades, tally = run_trades(eligible, path_of, scenario, first)
                scen[key] = (trades, tally)
            trades, tally = scen["base"]
            incomplete = tally["incomplete"]
            performance = {
                "sequencing": dict(tally),
                "base": stats(trades),
                "other_scenarios": {k: brief(v[0]) for k, v in scen.items() if k != "base"},
                "mean_if_every_incomplete_lost_1R": round((sum(t["net_r"] for t in trades) - incomplete)
                                                          / (len(trades) + incomplete), 3) if trades or incomplete else None,
                "on_closes_v1_also_had_a_pattern": brief([t for t in trades if (t["symbol"], t["cut"]) in base_closes]),
                "on_closes_v1_had_no_pattern": brief([t for t in trades if (t["symbol"], t["cut"]) not in base_closes]),
                "by_period": {p: brief([t for t in trades if (lo or "") < t["day"] <= hi])
                              for (p, hi), lo in zip(PERIODS, (None, PERIODS[0][1], PERIODS[1][1]))},
                "by_group": {g: brief([t for t in trades if t["group"] == g])
                             for g in sorted({r["group"] for r in rows.values()})},
                "original_34": brief([t for t in trades if t["group"] in ORIGINAL_34]),
                "added_previously_examined": brief([t for t in trades if t["group"] == "previously_examined"]),
                "verdict": "descriptive only (fewer than 30 completed)" if len(trades) < MIN_FOR_PRELIMINARY
                           else "preliminary development evidence, not proof of profitability",
            }
            results[name] = {"stage": config.stage, "frame": config.frame, "trend": trend, "bound": bound,
                             "funnel": dict(funnel), "rejections": dict(why_count.most_common()),
                             "sole_rejections": dict(sole.most_common()), **measures, "performance": performance}
            by = defaultdict(list)
            for t in trades:
                by[t["symbol"]].append(t)
            per_symbol += [{"configuration": name, "symbol": s, **brief(v)} for s, v in sorted(by.items())]

    # 5m and 15m views of the same turn: same stock, lowest low inside the same 15m candle
    low_15 = {}
    for sym in data["symbols"]:
        for frame in (15, 5):
            for event in sym["events"][frame]:
                for m in v2.select(event["mothers"], v2.V1_PATTERN):
                    if not m["frozen_touch"]:
                        bucket = (m["low_t"] // 900_000) * 900_000
                        key = (sym["symbol"], bucket)
                        low_15.setdefault(key, {}).setdefault(frame, event["cut"])
    both = [v for v in low_15.values() if 15 in v and 5 in v]
    matched = {"turns_seen_15m": sum(15 in v for v in low_15.values()), "turns_seen_5m": sum(5 in v for v in low_15.values()),
               "turns_seen_both": len(both),
               "median_minutes_5m_confirms_before_15m": round(st.median((v[15] - v[5]) / 60_000 for v in both), 1) if both else None}
    (OUT / "results.json").write_text(json.dumps({"manifest_sha256": frozen_hash, "matched_5m_15m": matched,
                                                  "results": results}, indent=1))
    (OUT / "results_by_symbol.json").write_text(json.dumps(per_symbol, indent=1))
    print("configurations/views:", len(results), "| results written")


if __name__ == "__main__":
    {"parity": parity, "freeze": freeze, "signals": signals, "outcomes": outcomes}[sys.argv[1]]()
