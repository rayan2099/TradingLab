"""Offline reconciliation of the independent AI assessment with the engine and recorded model submissions.

  python scripts/reconcile_independent_review.py <out_dir>    # out_dir under ~/TradingLab_Data; never committed
No model call, no sealed data, no change to the engine. Reads only the 11 delivered review cases.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import historical_dataset as hd  # noqa: E402
from core.deterministic_engine import (detect_broken_high_buyer_zones, detect_unbroken_seller_zones,  # noqa: E402
                                       evaluate_v1_setup, scan_bullish_fakey_at)
from core.historical_investigation import decorate, lab_frames  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402
from core.structural_trend import build_host_structural_facts  # noqa: E402
from zones import trend as zones_trend  # noqa: E402

RUN = hd.OUT / "dev_run_01"
REPORT = RUN / "independent_review" / "TradingLab_Independent_Case_Assessment.md"
REPORT_SHA = "137f3a14159c7b5bf11788bb431faee2b979582ce62f16cc8087415cc344a052"
RECORDS = Path.home() / "TradingLab_Data" / "role_b_pilot" / "host_state" / "research_records"
FRAMES = (("daily", 1440, 500), ("h1", 60, 120), ("m15", 15, 80), ("m5", 5, 80))


def sections():
    text = REPORT.read_text(encoding="utf-8")
    parts = re.split(r"^## (CASE-\d\d) — (.*)$", text.split("## Consolidated decisions")[0], flags=re.M)
    return {parts[i]: (parts[i + 1], parts[i + 2]) for i in range(1, len(parts), 3)}


def load(case, symbol, cutoff, scratch):
    p = hd.OUT / "dev" / "slices" / f"{symbol}.json"
    entry = {"market": "US", "symbol": symbol, "path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    journal = scratch / f"{case}.jsonl"
    for f in scratch.glob(journal.name + "*"):
        f.unlink()
    lab = Lab([entry], cutoff, journal, discovery_mode=True)
    sym = f"US:{symbol}"
    daily = lab.chart(sym, 1440, 500)["bars"]
    anchor = 20 + int(hd._h("scale", case)[:6], 16) % 6000 / 100
    return lab, sym, anchor / daily[0]["c"]


def check_case(case, meta, header, body, scratch):
    symbol, cutoff = meta["symbol"], meta["cutoff_ms"]
    lab, sym, factor = load(case, symbol, cutoff, scratch)
    when = datetime.fromtimestamp(cutoff / 1000, ET)
    out = {"symbol": symbol, "cutoff_et": f"{when:%Y-%m-%d %H:%M}", "price_factor": round(factor, 6),
           "header_time_matches": f"{when:%H:%M}" in header}
    # 1) delivered CSVs equal the closed original bars at one price factor
    rows, worst, mismatched = {}, 0.0, 0
    for label, frame, keep in FRAMES:
        bars = lab.chart(sym, frame, keep)["bars"]
        data = list(csv.DictReader((RUN / "review_packet" / case / f"{label}.csv").open()))
        mismatched += abs(len(bars) - len(data))
        for b, r in zip(bars, data):
            for k, name in zip("ohlc", ("open", "high", "low", "close")):
                worst = max(worst, abs(b[k] * factor - float(r[name])))
        rows[label] = data
    out["csv_row_count_mismatch"], out["csv_max_abs_price_error"] = mismatched, round(worst, 6)
    # 2) every candle row the reviewer tabulated, and every cited range, against the CSVs
    table_bad, table_n, frame = [], 0, None
    for line in body.splitlines():
        m = re.match(r"\*\*(m15|m5) final", line)
        frame = m.group(1) if m else frame
        m = re.match(r"\| (S-?\d+ \d\d:\d\d) \| (.*) \|$", line)
        if m and frame:
            table_n += 1
            want = [float(x) for x in m.group(2).split("|")]
            row = next((r for r in rows[frame] if r["time"] == m.group(1)), None)
            got = [float(row[k]) for k in ("open", "high", "low", "close", "volume")] if row else None
            if got != want:
                table_bad.append((frame, m.group(1)))
    prose = body.split("### Numerical audit trail")[0]
    every = [r for v in rows.values() for r in v]
    unmatched = []
    for lo, hi in re.findall(r"(\d+\.\d{3})–(\d+\.\d{3})", prose):
        if not any(float(r["low"]) == float(lo) and float(r["high"]) == float(hi) for r in every):
            unmatched.append(f"{lo}–{hi}")
    prices = {float(r[k]) for r in every for k in ("open", "high", "low", "close")}
    out["reviewer_table_rows"], out["reviewer_table_mismatches"] = table_n, table_bad
    out["ranges_not_a_single_candle"] = unmatched
    out["prices_not_printed"] = sorted({x for x in re.findall(r"(?<![\d.])\d+\.\d{3}(?!\d)", prose)
                                        if float(x) not in prices})
    # 3) engine, both layers, in original prices; zones also shown on the reviewer's scale
    frames = lab_frames(lab, sym)
    obs = evaluate_v1_setup(sym, frames, cutoff, ltf_frame=15)
    facts = build_host_structural_facts(frames, cutoff)["frames"]
    last = frames[15][-1]["c"]

    def scale(z):
        return {"tf": z["timeframe"], "lo": round(z["lo"] * factor, 3), "hi": round(z["hi"] * factor, 3),
                "formed": z["formed"]}

    buyers = detect_broken_high_buyer_zones(frames[60][-120:], "60m", cutoff) + \
        detect_broken_high_buyer_zones(frames[1440][-120:], "daily", cutoff)
    sellers = detect_unbroken_seller_zones(frames[60][-120:], "60m", cutoff) + \
        detect_unbroken_seller_zones(frames[1440][-120:], "daily", cutoff)
    fakeys = []
    for f in (15, 5):
        series = [decorate(b) for b in lab.chart(sym, f, 160)["bars"]]
        for b in series:
            if datetime.fromtimestamp(b["t"] / 1000, ET).date() != when.date():
                continue
            x = scan_bullish_fakey_at({f: series}, f, b["end"])
            if x:
                fakeys.append({"tf": f, "mother": f"{datetime.fromtimestamp(x['candidate']['previous_t'] / 1000, ET):%H:%M}",
                               "confirm_bar": f"{datetime.fromtimestamp(b['t'] / 1000, ET):%H:%M}",
                               "mother_high": round(x["mother_high"] * factor, 3),
                               "low": round(x["observed_low"] * factor, 3),
                               "close": round(x["entry_ref"] * factor, 3),
                               "line_risk_pct": round((x["mother_high"] - x["stop_ref"]) / x["mother_high"] * 100, 2),
                               "fill_risk_pct": round((x["entry_ref"] - x["stop_ref"]) / x["entry_ref"] * 100, 2)})
    out["engine"] = {
        "status": obs.status, "disqualifiers": list(obs.disqualifiers), "reason": obs.reason_code,
        "legacy_trend": {n: zones_trend(frames[f][-80:], lookback=1)["dir"] for n, f in (("daily", 1440), ("60m", 60))},
        "structure_D117": {n: v["state"] for n, v in facts.items()},
        "buyer_zone_used": scale(obs.buyer_zone) if obs.buyer_zone else None,
        "entry": round(obs.entry_ref * factor, 3) if obs.entry_ref else None,
        "stop": round(obs.stop_ref * factor, 3) if obs.stop_ref else None,
        "pattern_stop_pct": obs.pattern_stop_pct, "fill_stop_pct": obs.stop_pct, "rr_to_seller": obs.rr_to_seller,
        "intact_buyer_zones_near_price": [scale(z) for z in buyers if z["lo"] <= last * 1.02 and z["hi"] >= last * 0.97],
        "seller_zones_near_price": [scale(z) for z in sorted(sellers, key=lambda z: z["lo"])
                                    if z["hi"] >= last and z["lo"] <= last * 1.08],
        "fakeys_on_cutoff_day": fakeys, "last_close": round(last * factor, 3)}
    # 4) recorded model submissions at exactly this cutoff
    out["sonnet"] = None
    for f in RECORDS.glob(f"dr01*/s*-US_{symbol}.json"):
        r = json.loads(f.read_text())
        if r["cutoff_ms"] == cutoff:
            s = r["model_submission"]
            out["sonnet"] = {"record": f"{f.parent.name}/{f.name}", "raw": r["model_decision"], "gated": r["gated_decision"],
                             "structure": s["verified_observations"]["htf_structure"],
                             "rules": {x["rule_id"]: x["status"] for x in s["mandatory_rule_evaluation"]},
                             "frames_shown": (r.get("investigation") or {}).get("frames_shown_at_this_cutoff"),
                             "host_only": r.get("host_only")}
    return out


def main(out_dir: Path):
    if hashlib.sha256(REPORT.read_bytes()).hexdigest() != REPORT_SHA:
        raise SystemExit("preserved assessment changed")
    out_dir.mkdir(parents=True, exist_ok=True)
    mapping = json.loads((RUN / "review_mapping.json").read_text())
    result = {c: check_case(c, mapping[c], h, b, out_dir) for c, (h, b) in sections().items()}
    (out_dir / "crosswalk.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
