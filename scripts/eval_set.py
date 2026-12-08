"""Selection and freeze of the 23-case evaluation set (owner approval 2026-12-08, D-124). No model call.

  python scripts/eval_set.py counts                 # symbol pools per selection rule; no case chosen
  python scripts/eval_set.py freeze <out_dir>       # once: private manifest + blind assessment packet
  python scripts/eval_set.py check <out_dir>        # re-run the integrity checks against a frozen set

Selection bins say why a case was sampled. They are never reference labels, and the packet does not show them.
Everything written to <out_dir> holds market data or the case key and is never committed.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import historical_dataset as hd  # noqa: E402
import run_dev_research_01 as run01  # noqa: E402
from core.deterministic_engine import detect_unbroken_seller_zones, evaluate_v1_setup, scan_bullish_fakey_at  # noqa: E402
from core.historical_investigation import decorate  # noqa: E402
from core.perception import mother_sequences, rows_of  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402
from core.structural_trend import classify_structure  # noqa: E402

SEED = "tradinglab-evalset-v1-2026-12-08"
SELLER_GATES = {"ENTRY_INSIDE_SELLER_ZONE", "CONFLICTING_SELLER_INSIDE_BUYER_ZONE", "OPPOSING_SELLER_LT_2R_POLICY"}
BASE_GATES = {"STOP_GT_3.0PCT", "NO_RETESTED_BROKEN_HIGH_BUYER_ZONE", "CONFIRM_CLOSE_BELOW_BUYER_ZONE"}
# (bin, sub-rule, number of cases), filled in this order; the forced bin first
# The proposal counted six positive candidates. One of them is an engine ABSTAIN (zone over 8% wide), so it is kept
# as an ambiguous case; the other five are the only symbols with a close passing every zone, pattern and stop gate.
QUOTA = (("likely_positive", "all_v1_zone_pattern_stop_gates", 5),
         ("likely_ambiguous", "zone_wider_than_8pct", 1),
         ("likely_ambiguous", "seller_gate_fires", 3),
         ("likely_ambiguous", "mothers_on_both_sides_of_3pct", 3),
         ("likely_ambiguous", "only_cross_session_mothers", 2),
         ("likely_negative", "every_mother_over_3pct", 3),
         ("likely_negative", "no_completed_pattern", 3),
         ("random_control", "any_close", 3))


def _h(*parts) -> str:
    return hashlib.sha256("|".join((SEED, *map(str, parts))).encode()).hexdigest()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def used_in_first_run():
    """Symbols and dates the first development research run exposed (the ledger does not know them)."""
    symbols, dates = set(), set()
    mapping = json.loads((run01.OUT / "review_mapping.json").read_text())

    def walk(node):
        if isinstance(node, dict):
            symbols.update(str(s).split(":")[-1] for s in node.get("symbols", []) if isinstance(node.get("symbols"), (list, dict)))
            for key in ("symbol", "focal"):
                if isinstance(node.get(key), str):
                    symbols.add(node[key].split(":")[-1])
            for key in ("cutoff_ms",):
                if isinstance(node.get(key), int):
                    dates.add(datetime.fromtimestamp(node[key] / 1000, ET).date())
            for key in ("cutoffs",):
                for c in node.get(key, []):
                    if isinstance(c, int):
                        dates.add(datetime.fromtimestamp(c / 1000, ET).date())
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(mapping)
    for name in ("plan.json", "plan_smr.json"):
        walk(json.loads((run01.OUT / name).read_text()))
    return symbols, dates


def fresh_symbols():
    _, dev = hd.partitions()
    used, _ = used_in_first_run()
    out = []
    for sym in dev:
        path = hd.OUT / "dev" / "slices" / f"{sym}.json"
        if sym not in used and path.is_file() and not json.loads(path.read_text())["discontinuities"]:
            out.append(sym)
    return out


def excluded_dates():
    _, ledger = hd.exposure_ledger()
    return set(ledger) | used_in_first_run()[1]


def closes(symbol: str, skip_dates, scratch: Path):
    """Every usable 15m close of one symbol with the selection rules it satisfies and the facts used."""
    lab = Lab([run01._entry(symbol)], hd._ms(hd.DEV_LAST, 16, 0), scratch / f"{symbol}.jsonl", discovery_mode=True)
    lab.chart(f"US:{symbol}", 5, 1)
    full = {f: [decorate(b) for b in lab.feeds[f"US:{symbol}"].read_frame(f)] for f in (15, 60, 1440)}
    ends = {f: [b["end"] for b in v] for f, v in full.items()}
    for bar in full[15]:
        cut = bar["end"]
        day = datetime.fromtimestamp(cut / 1000, ET).date()
        if not hd.DEV_FIRST <= day <= hd.DEV_LAST or day in skip_dates:
            continue
        n = bisect.bisect_right(ends[15], cut)
        done = [r for r in rows_of(mother_sequences(full[15][max(0, n - 80):n], 15)["sequences"])
                if r["state"] == "complete" and r["shape"] == "swept_low" and r["completed_candles_before_cutoff"] == 0]
        rules = {"any_close"}
        facts = {"completed_mothers": len(done), "line_risk_pct": sorted(r["line_risk_pct"] for r in done)}
        if not done:
            rules.add("no_completed_pattern")
        else:
            risks = facts["line_risk_pct"]
            if risks[0] > 3:
                rules.add("every_mother_over_3pct")
            if risks[0] <= 3 < risks[-1]:
                rules.add("mothers_on_both_sides_of_3pct")
            if all(r["crosses_session"] for r in done) and risks[0] <= 3:
                rules.add("only_cross_session_mothers")
            frames = {f: v[max(0, bisect.bisect_right(ends[f], cut) - 500):bisect.bisect_right(ends[f], cut)]
                      for f, v in full.items()}
            pattern = scan_bullish_fakey_at(frames, 15, cut)
            if pattern:
                obs = evaluate_v1_setup(f"US:{symbol}", frames, cut, ltf_frame=15)
                gates = set(obs.disqualifiers)
                # the engine folds two causes into one code (ERR-030); split them
                if "HTF_NEGATIVITY_PRESENT" in gates:
                    gates.discard("HTF_NEGATIVITY_PRESENT")
                    if "down" in obs.htf_trends.values():
                        gates.add("LEGACY_TREND_DOWN")
                    sellers = (detect_unbroken_seller_zones(frames[60][-120:], "60m", cut)
                               + detect_unbroken_seller_zones(frames[1440][-120:], "daily", cut))
                    if any(z["lo"] <= pattern["entry_ref"] <= z["hi"] for z in sellers):
                        gates.add("ENTRY_INSIDE_SELLER_ZONE")
                states = {str(f): classify_structure(frames[f], cut)["state"] for f in (60, 1440)}
                facts.update(engine_status=obs.status, engine_disqualifiers=sorted(gates), structure_states=states)
                if "ESTABLISHED_DOWN" not in states.values() and not gates & (BASE_GATES | {"LEGACY_TREND_DOWN"}):
                    if gates & SELLER_GATES:
                        rules.add("seller_gate_fires")
                    elif obs.status == "QUALIFIED":
                        rules.add("all_v1_zone_pattern_stop_gates")
                    elif obs.status == "ABSTAIN":
                        rules.add("zone_wider_than_8pct")
        yield cut, rules, facts


def pools(scratch: Path, skip=None):
    skip = excluded_dates() if skip is None else skip
    table = {}
    for sym in fresh_symbols():
        per_rule = defaultdict(list)
        for cut, rules, facts in closes(sym, skip, scratch):
            for rule in rules:
                per_rule[rule].append((cut, {**facts, "all_rules_satisfied": sorted(rules)}))
        table[sym] = per_rule
    return table


def first_run_day_pools(scratch: Path):
    """The same rules on the days the first run exposed (for other symbols). Used only for a positive shortfall."""
    _, ledger = hd.exposure_ledger()
    run_days = used_in_first_run()[1]
    every_day = {datetime.fromisoformat(f"{hd.DEV_FIRST}").date().fromordinal(n)
                 for n in range(hd.DEV_FIRST.toordinal(), hd.DEV_LAST.toordinal() + 1)}
    return pools(scratch, skip=(every_day - run_days) | set(ledger))


def select(table, fallback):
    order = sorted(table, key=lambda s: _h("symbol", s))
    chosen = {}

    def take(sym, source, bin_name, rule, shares_day):
        cut, facts = min(source[sym][rule], key=lambda c: _h("cutoff", sym, c[0]))
        chosen[sym] = {"symbol": sym, "cutoff_ms": cut, "selection_bin": bin_name, "selection_rule": rule,
                       "shares_day_with_first_run": shares_day, "selection_facts": facts,
                       "slice_sha256": run01._entry(sym)["sha256"], "reference_label": None}

    for bin_name, rule, count in QUOTA:
        takers = [s for s in order if s not in chosen and table[s].get(rule)][:count]
        for sym in takers:
            take(sym, table, bin_name, rule, False)
        short = count - len(takers)
        if short and bin_name == "likely_positive":
            extra = [s for s in order if s not in chosen and fallback[s].get(rule)][:short]
            for sym in extra:
                take(sym, fallback, bin_name, rule, True)
            short -= len(extra)
        if short:
            raise SystemExit(f"cannot fill {bin_name}/{rule}: {short} cases missing")
    return sorted(chosen.values(), key=lambda c: _h("order", c["symbol"]))


def integrity(cases) -> dict:
    reserve, dev = hd.partitions()
    ledger_symbols, _ = hd.exposure_ledger()
    used, used_dates = used_in_first_run()
    late = {s for s, src in ledger_symbols.items() if src <= {"forward", "forward_rehearsal"}}
    holdout22 = {p.name for p in (hd.DATA / "alpaca_sip").iterdir() if p.is_dir()}
    symbols = [c["symbol"] for c in cases]
    days = [datetime.fromtimestamp(c["cutoff_ms"] / 1000, ET).date() for c in cases]
    return {
        "cases": len(cases),
        "one_cutoff_per_symbol": len(set(symbols)) == len(symbols),
        "all_in_development_partition": set(symbols) <= set(dev),
        "symbols_in_evaluation_reserve": len(set(symbols) & set(reserve)),
        "symbols_in_exposure_ledger": len((set(symbols) & set(ledger_symbols)) - late),
        "symbols_shown_in_first_run_or_expert_questions": len(set(symbols) & used),
        "symbols_in_22_symbol_sip_holdout": len(set(symbols) & holdout22),
        "dates_in_exposure_ledger": len(set(days) & set(hd.exposure_ledger()[1])),
        "cases_on_a_first_run_day": sum(d in used_dates for d in days),
        "every_first_run_day_case_is_marked_and_is_a_positive_candidate": all(
            (d in used_dates) == c["shares_day_with_first_run"]
            and (not c["shares_day_with_first_run"] or c["selection_bin"] == "likely_positive")
            for c, d in zip(cases, days)),
        "time_separation_from_development_data": "none: same 2026-07-15 to 2026-08-31 window",
        "aggregate_engineering_counts_already_covered_these_symbol_days": True,
        "all_dates_inside_development_window": all(hd.DEV_FIRST <= d <= hd.DEV_LAST for d in days),
        "all_dates_before_the_sealed_window_opens": max(days) < hd.EVAL_FIRST,
        "sealed_selection_sha256": _sha(hd.SEALED)[:12],
        "slices_unchanged": all(run01._entry(c["symbol"])["sha256"] == c["slice_sha256"] for c in cases),
        "reference_labels_empty": all(c["reference_label"] is None for c in cases),
    }


README = """# حزمة تقييم مستقلة

لكل حالة: رسوم وبيانات (يومي، ساعة، ربع ساعة، خمس دقائق) حتى لحظة القرار فقط. الأسماء والتواريخ مخفية والأسعار معاد قياسها.
احكم على كل حالة وحدها، ولا تبحث عن اسم السهم أو ما حدث بعده.

املأ ملف `answers.csv` لكل حالة:
- `source_method_label`: الحكم على المنهجية كما هي.
- `v1_label`: الحكم ضمن حدود `V1_SCOPE.md` (قيود من المالك وهندسية، وليست منهجية الأستاذ كاملة).
- القيم: `ENTER` أو `NO_TRADE` أو `ABSTAIN` (دليل ناقص) أو `AMBIGUOUS` (المنهجية نفسها تحتمل قراءتين).
- `deciding_evidence`: الشموع والمناطق التي حسمت الحكم، بمعرّفاتها كما في ملفات البيانات.
- `method_reference`: نص أو درس للأستاذ، أو «لا نص».
- إذا كان الحكم `AMBIGUOUS` فاذكر القراءتين.
"""


def freeze(out: Path) -> None:
    out = out.resolve()
    if REPO in out.parents or (out / "manifest.json").exists():
        raise SystemExit("write outside the repository; a frozen set is never rebuilt in place")
    paths = ["scripts/eval_set.py", "core/perception.py", "core/deterministic_engine.py", "core/structural_trend.py"]
    if subprocess.run(["git", "status", "--porcelain", "--", *paths], cwd=REPO, capture_output=True, text=True).stdout:
        raise SystemExit("commit the selection code before freezing")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "a").mkdir()
        (Path(tmp) / "b").mkdir()
        table, fallback = pools(Path(tmp) / "a"), first_run_day_pools(Path(tmp) / "b")
        if len(table) != 23:
            raise SystemExit(f"expected 23 unused symbols, found {len(table)}")
        cases = select(table, fallback)
        packet = out / "assessment_packet"
        packet.mkdir(parents=True)
        run01.OUT, original = Path(tmp), run01.OUT  # reuse the anonymising case builder with its scratch elsewhere
        (Path(tmp) / "scratch").mkdir()
        try:
            for n, case in enumerate(cases, 1):
                case["case"] = f"EV-{n:02d}"
                run01._packet_case(packet / case["case"], case["case"], case["symbol"], case["cutoff_ms"])
        finally:
            run01.OUT = original
    (packet / "README_ASSESSOR.md").write_text(README, encoding="utf-8")
    (packet / "V1_SCOPE.md").write_text(run01.V1_SCOPE)
    (packet / "METHOD_EXCERPTS.md").write_text(run01._excerpts(), encoding="utf-8")
    (packet / "answers.csv").write_text("case,source_method_label,v1_label,deciding_evidence,method_reference,note\n"
                                        + "".join(f"{c['case']},,,,,\n" for c in cases), encoding="utf-8")
    zipped = Path(shutil.make_archive(str(out / "TradingLab_assessment_packet_EV"), "zip", packet))
    manifest = {
        "set": "tradinglab-evalset-v1", "seed": SEED,
        "code_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip(),
        "code_sha256": {p: _sha(REPO / p) for p in paths},
        "packet_zip_sha256": _sha(zipped),
        "packet_files_sha256": {str(f.relative_to(packet)): _sha(f) for f in sorted(packet.rglob("*")) if f.is_file()},
        "integrity_at_freeze": integrity(cases), "cases": cases,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    for f in (out / "manifest.json", zipped):
        f.chmod(0o400)
    print(json.dumps({"manifest_sha256": _sha(out / "manifest.json"), "packet_zip_sha256": _sha(zipped),
                      "bins": dict(Counter(f"{c['selection_bin']}/{c['selection_rule']}" for c in cases)),
                      "integrity": manifest["integrity_at_freeze"]}, indent=1))


def check(out: Path) -> None:
    manifest = json.loads((out / "manifest.json").read_text())
    result = integrity(manifest["cases"])
    packet = out / "assessment_packet"
    result["packet_files_unchanged"] = manifest["packet_files_sha256"] == {
        str(f.relative_to(packet)): _sha(f) for f in sorted(packet.rglob("*")) if f.is_file()}
    result["packet_zip_unchanged"] = _sha(out / "TradingLab_assessment_packet_EV.zip") == manifest["packet_zip_sha256"]
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "a").mkdir()
        (Path(tmp) / "b").mkdir()
        again = select(pools(Path(tmp) / "a"), first_run_day_pools(Path(tmp) / "b"))
    key = lambda cs: [(c["symbol"], c["cutoff_ms"], c["selection_rule"]) for c in cs]
    result["selection_reproduces"] = key(again) == key(manifest["cases"])
    print(json.dumps({"manifest_sha256": _sha(out / "manifest.json"), **result}, indent=1))


def frozen_symbol_days(out: Path | None = None):
    """(symbol, date) pairs of the frozen set, so that later diagnostics can leave them out."""
    path = (out or hd.OUT / "eval_set_v1") / "manifest.json"
    if not path.is_file():
        return set()
    return {(c["symbol"], datetime.fromtimestamp(c["cutoff_ms"] / 1000, ET).date())
            for c in json.loads(path.read_text())["cases"]}


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "counts":
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("a", "b", "c"):
                (Path(tmp) / name).mkdir()
            table = pools(Path(tmp) / "a")
            first_run = first_run_day_pools(Path(tmp) / "b")
            ledger_only = pools(Path(tmp) / "c", skip=set(hd.exposure_ledger()[1]))
        print("unused symbols", len(table), "| first-run days", sorted(str(d) for d in used_in_first_run()[1]))
        print("rule: symbols with first-run days excluded / on first-run days / ledger exclusions only (quota)")
        for _, rule, quota in QUOTA:
            n = [sum(bool(t.get(rule)) for t in tab.values()) for tab in (table, first_run, ledger_only)]
            print(f"{rule}: {n[0]} / {n[1]} / {n[2]} (quota {quota})")
    elif command in ("freeze", "check") and len(sys.argv) == 3:
        (freeze if command == "freeze" else check)(Path(sys.argv[2]))
    else:
        raise SystemExit(__doc__)
