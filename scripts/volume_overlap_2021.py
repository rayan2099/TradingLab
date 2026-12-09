#!/usr/bin/env python3
"""Outcome-blind overlap-weighting, zone-variant and dependence diagnostics on the 2021 development partition (D-135).
No return, outcome or excursion is computed. Reads the 2020 warm-up and 2021 only. Counts and balance only."""
from __future__ import annotations

import json
import pickle
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import acquire_volume_study as A  # noqa: E402
from core import volume_study as S  # noqa: E402
from core import volume_study_overlap as O  # noqa: E402
from core import volume_study_run as R  # noqa: E402

PARTITION, FIRST, LAST = "2021", "2021-01-04", "2021-12-31"
T0 = time.time()


def tick(m):
    print(f"[{time.time() - T0:6.0f}s] {m}", flush=True)


def assemble():
    stocks, market, members = R.load(A.OUT, PARTITION)
    ev, dev = [], []
    for symbol, stock in sorted(stocks.items()):
        rows, _ = R.intraday_observations(stock, market, members[symbol], FIRST, LAST, blind=True, variants=True)
        drows, _ = R.daily_observations(stock, market, members[symbol], FIRST, LAST, blind=True)
        ev += rows
        dev += drows
    return ev, dev


# ------------------------------------------------------------------ balance
def balance(rows, frame, g, w, label, extra=None):
    cols = O.balance_columns(rows, frame)
    out = {"label": label, "smd": {}}
    for name, v in cols.items():
        sd = O.pooled_sd(v, g)
        out["smd"][name] = {"before": O.weighted_smd(v, g, np.ones(len(g)), sd), "after": O.weighted_smd(v, g, w, sd)}
    vals = [abs(x["after"]) for x in out["smd"].values() if x["after"] is not None]
    out.update(max_abs=max(vals), above_0_10=sum(v > 0.10 for v in vals), above_0_20=sum(v > 0.20 for v in vals), covariates=len(vals))
    return out


def group_report(rows, g, w, frame, session_key):
    rep = {}
    for k, name in ((1, "high"), (0, "ordinary")):
        m = g == k
        ww = w[m]
        sub = [r for r, f in zip(rows, m) if f]
        rep[name] = dict(O.concentration(ww))
        rep[name]["effective_sessions"], rep[name]["sessions"] = O.cluster_ess(ww, [session_key(r) for r in sub])
        rep[name]["effective_stocks"], rep[name]["stocks"] = O.cluster_ess(ww, [r["symbol"] for r in sub])
    return rep


def characteristics(rows, mask):
    keys = ["range_atr", "body_share", "atr_pct", "liquidity", "prior_move_atr", "delay", "slot", "history_days"]
    keys = [k for k in keys if k in rows[0]]
    out = {"n": int(mask.sum())}
    for k in keys:
        v = np.array([r[k] for r, f in zip(rows, mask) if f], float)
        out[k] = [float(x) for x in np.quantile(v, [0.25, 0.5, 0.75])] if len(v) else None
    out["share_at_zone"] = float(np.mean([bool(r["at_zone"]) for r, f in zip(rows, mask) if f])) if "at_zone" in rows[0] and mask.any() else None
    return out


def compare(rows, frame, high_mask, session_key, zone=True, name=""):
    """A: unadjusted; B: geometry + context; C: B + delay (or timing). rows: high-volume group vs ordinary."""
    g = high_mask.astype(int)
    out = {"events": int(g.sum()), "ordinary": int((1 - g).sum())}
    one = np.ones(len(g))
    out["A"] = {"balance": balance(rows, frame, g, one, "A"), "groups": group_report(rows, g, one, frame, session_key)}
    for level in ("B", "C"):
        X = O.model_matrix(rows, frame, level, zone_covariate=zone)
        w, e = O.overlap_weights(X, g, "binary")
        inside, (lo, hi) = O.support(e, g)
        res = {"balance": balance(rows, frame, g, w, level), "groups": group_report(rows, g, w, frame, session_key),
               "support": {"high_on_support": float(inside[g == 1].mean()), "ordinary_on_support": float(inside[g == 0].mean()),
                           "bounds": [lo, hi], "n_high_off_support": int((~inside & (g == 1)).sum())},
               "propensity_high_quantiles": [float(x) for x in np.quantile(e[g == 1], [0.05, 0.5, 0.95])],
               "propensity_ordinary_quantiles": [float(x) for x in np.quantile(e[g == 0], [0.05, 0.5, 0.95, 0.999])]}
        res["off_support_high"] = characteristics(rows, (~inside) & (g == 1))
        res["on_support_high"] = characteristics(rows, inside & (g == 1))
        res["ordinary_pool"] = characteristics(rows, g == 0)
        out[level] = res
    return out


def original_matching(rows, frame, high_rows, ordinary_rows, matched, g):
    idx = {r["id"]: i for i, r in enumerate(rows)}
    w = np.zeros(len(rows))
    for m in matched:
        if m["controls"]:
            w[idx[m["event"]["id"]]] = 1.0
            for c in m["controls"]:
                w[idx[c["id"]]] += 1 / len(m["controls"])
    cols = O.balance_columns(rows, frame)
    smd = {}
    for name, v in cols.items():
        sd = O.pooled_sd(v, g)
        gg = (g == 1) & (w > 0)
        oo = (g == 0) & (w > 0)
        smd[name] = float((np.average(v[gg], weights=w[gg]) - np.average(v[oo], weights=w[oo])) / sd) if gg.any() and oo.any() else None
    vals = [abs(x) for x in smd.values() if x is not None]
    return {"smd": smd, "max_abs": max(vals), "above_0_10": sum(v > 0.10 for v in vals), "above_0_20": sum(v > 0.20 for v in vals),
            "high_events_used": int(((g == 1) & (w > 0)).sum()), "ess_high": int(((g == 1) & (w > 0)).sum()),
            "ess_controls": O.kish(w[(g == 0) & (w > 0)])}


# ------------------------------------------------------------------ H2
def cell_code(rows, zone_flag):
    return np.array([(r["status"] == "HIGH") + 2 * bool(zone_flag(r)) for r in rows])


def cells_report(rows, g, level="C", zone_flag=lambda r: r["at_zone"], session_key=lambda r: r["session"], kind="cells2"):
    X = O.model_matrix(rows, "intraday", level, zone_covariate=False)
    w, P = O.overlap_weights(X, g, kind)
    names = {0: "ordinary outside", 1: "high outside", 2: "ordinary at zone", 3: "high at zone"}
    out = {"counts": {names[k]: int((g == k).sum()) for k in range(4)}, "cells": {}}
    for k in range(4):
        m = g == k
        sub = [r for r, f in zip(rows, m) if f]
        c = dict(O.concentration(w[m]))
        c["effective_sessions"], _ = O.cluster_ess(w[m], [session_key(r) for r in sub])
        c["effective_stocks"], _ = O.cluster_ess(w[m], [r["symbol"] for r in sub])
        out["cells"][names[k]] = c
    cols = O.balance_columns(rows, "intraday")
    pairs = {"volume in zone": (3, 2), "volume outside": (1, 0), "zone among high": (3, 1), "zone among ordinary": (2, 0), "high zone vs ordinary outside": (3, 0), "ordinary zone vs high outside": (2, 1)}
    worst = {}
    for name, v in cols.items():
        if name == "at zone (Z0)" or name.startswith("slot 1-5") and False:
            continue
        sd = np.sqrt(np.mean([np.var(v[g == k]) for k in range(4)]))
        means = [np.average(v[g == k], weights=w[g == k]) for k in range(4)]
        raw = [v[g == k].mean() for k in range(4)]
        worst[name] = {"before": max(abs(raw[a] - raw[b]) for a, b in pairs.values()) / sd if sd else 0,
                       "after": max(abs(means[a] - means[b]) for a, b in pairs.values()) / sd if sd else 0}
    vals = [x["after"] for k, x in worst.items() if k != "at zone (Z0)"]
    out.update(balance=worst, max_abs=max(vals), above_0_10=sum(v > 0.10 for v in vals), above_0_20=sum(v > 0.20 for v in vals))
    return out


def strata(rows, level="C"):
    """Within each zone stratum: high vs ordinary, binary overlap weights (zone is the stratum, not a covariate)."""
    out = {}
    for name, flag in (("buyer zone", True), ("outside zones", False)):
        sub = [r for r in rows if bool(r["at_zone"]) == flag]
        g = np.array([r["status"] == "HIGH" for r in sub]).astype(int)
        out[name] = compare(sub, "intraday", g == 1, lambda r: r["session"], zone=False)
    return out


# ------------------------------------------------------------------ zones
def zone_diagnostics(events):
    out = {}
    base = {r["id"]: bool(r["zv"]["Z0"]) for r in events}
    for z in ("Z0", "Z1", "Z2", "Z3"):
        rec = {}
        for status in ("HIGH", "ORDINARY"):
            rows = [r for r in events if r["status"] == status]
            hits = [r["zv"][z] for r in rows]
            covered = [h for h in hits if h]
            flat = [x for h in covered for x in h]
            ages = np.array([x[2] for x in flat], float)
            visits = Counter(min(x[3], 2) for x in flat)
            types = Counter(x[0] for x in flat)
            rec[status] = {"events": len(rows), "coverage": len(covered) / len(rows),
                           "zones_hit_per_covered_event": float(np.mean([len(h) for h in covered])) if covered else None,
                           "mean_width_atr": float(np.mean([x[1] for x in flat])) if flat else None,
                           "median_width_atr": float(np.median([x[1] for x in flat])) if flat else None,
                           "overlap_density_mean": float(np.mean([x[4] for x in flat])) if flat else None,
                           "age_quartiles": [float(q) for q in np.quantile(ages, [0.25, 0.5, 0.75])] if len(ages) else None,
                           "prior_visits_0_1_2plus": [visits.get(k, 0) / len(flat) for k in (0, 1, 2)] if flat else None,
                           "types": {k: v / len(flat) for k, v in sorted(types.items())} if flat else None,
                           "flipped_vs_Z0_in": sum(1 for r, h in zip(rows, hits) if not base[r["id"]] and h),
                           "flipped_vs_Z0_out": sum(1 for r, h in zip(rows, hits) if base[r["id"]] and not h)}
        cells = Counter((r["status"], bool(r["zv"][z])) for r in events)
        rec["h2_cells"] = {f"{s} {'at zone' if a else 'outside'}": n for (s, a), n in sorted(cells.items())}
        mixed = [r for r in events if r["attribution"]["class"] == "MIXED"]
        both = sum(1 for r in mixed if r["attr_z"][z]["high_at_zone"] and r["attr_z"][z]["ordinary_at_zone"])
        none = sum(1 for r in mixed if not r["attr_z"][z]["high_at_zone"] and not r["attr_z"][z]["ordinary_at_zone"])
        rec["mixed_events"] = {"total": len(mixed), "high_and_ordinary_refs_both_at_zone": both, "neither": none,
                               "discordant": len(mixed) - both - none}
        rec["high_only_cells"] = {f"{'at zone' if a else 'outside'}": sum(1 for r in events if r["attribution"]["class"] == "HIGH_ONLY" and bool(r["zv"][z]) == a) for a in (True, False)}
        out[z] = rec
    return out


# ------------------------------------------------------------------ dependence
def dependence(events, devents):
    out = {}
    for status in ("HIGH", "ORDINARY"):
        rows = [r for r in events if r["status"] == status]
        by = defaultdict(list)
        for r in events:
            by[(r["symbol"], r["session"])].append(r["slot"] + r["delay"])
        overlapping = sum(1 for r in rows if any(0 < abs(k - (r["slot"] + r["delay"])) < S.HORIZON_15M for k in by[(r["symbol"], r["session"])]))
        same_trigger = sum(1 for r in rows if sum(k == r["slot"] + r["delay"] for k in by[(r["symbol"], r["session"])]) > 1)
        per_session = Counter(r["session"] for r in rows)
        per_stock = Counter(r["symbol"] for r in rows)
        out[f"intraday_{status}"] = {"events": len(rows), "with_other_event_window_overlapping_same_stock_session": overlapping,
                                     "stock_sessions": len({(r['symbol'], r['session']) for r in rows}),
                                     "max_share_one_session": max(per_session.values()) / len(rows),
                                     "max_share_one_stock": max(per_stock.values()) / len(rows),
                                     "kish_sessions": O.kish(list(per_session.values())), "kish_stocks": O.kish(list(per_stock.values()))}
    days = sorted({r["session"] for r in devents})
    block_of = {d: k // S.H3_BLOCK for k, d in enumerate(days)}
    for status in ("HIGH", "ORDINARY"):
        rows = [r for r in devents if r["status"] == status]
        by_stock = defaultdict(list)
        for r in devents:
            by_stock[r["symbol"]].append(r["session_index"])
        overlapping = sum(1 for r in rows if any(0 < abs(j - r["session_index"]) < S.HORIZON_DAILY for j in by_stock[r["symbol"]]))
        per_block = Counter(block_of[r["session"]] for r in rows)
        per_stock = Counter(r["symbol"] for r in rows)
        gaps = []
        for s, js in by_stock.items():
            js = sorted(js)
            gaps += [b - a for a, b in zip(js, js[1:])]
        out[f"daily_{status}"] = {"events": len(rows), "with_overlapping_window_same_stock": overlapping,
                                  "share_overlapping": overlapping / len(rows), "blocks": len(per_block),
                                  "max_share_one_block": max(per_block.values()) / len(rows), "kish_blocks": O.kish(list(per_block.values())),
                                  "max_share_one_stock": max(per_stock.values()) / len(rows), "kish_stocks": O.kish(list(per_stock.values())),
                                  "median_gap_between_same_stock_events": float(np.median(gaps)) if gaps else None,
                                  "stocks_with_two_or_more_events": sum(1 for v in per_stock.values() if v > 1)}
    return out


def precision(ess, frame_h, groups=2):
    """Outcome-free planning: projected standard error and minimum detectable effect for assumed spread and dependence."""
    sigmas = {"H1": (0.2, 0.4, 0.8), "H2": (0.2, 0.4, 0.8), "H3": (0.75, 1.5, 2.5)}[frame_h]
    delta = S.MIN_EFFECT[frame_h]
    rows = []
    for sigma in sigmas:
        for deff in (1.0, 2.0, 4.0):
            se = sigma * np.sqrt(deff * sum(1 / e for e in ess))
            mde = (O._z(1 - 0.05 / 6) + O._z(0.80)) * se
            rows.append({"sigma": sigma, "design_effect": deff, "projected_se": float(se), "minimum_detectable": float(mde),
                         "meets_delta": bool(mde <= delta),
                         "required_effective_n_per_group": float(O.required_effective_n(delta, sigma, design_effect=deff, groups=groups))})
    return {"delta": delta, "grid": rows}


def main():
    cache = A.OUT / "blind_events_2021.pkl"
    if "--reuse" in sys.argv and cache.exists():
        tick("reusing the saved blind events (assembled by this same script earlier)")
        saved = pickle.loads(cache.read_bytes())
        events, devents = saved["intraday"], saved["daily"]
    else:
        tick("assembling blind events (2021 and warm-up only)")
        events, devents = assemble()
    ordinary_n = sum(r["status"] == "ORDINARY" for r in events)
    tick(f"{len(events)} intraday and {len(devents)} daily events")
    prior = json.loads((A.OUT / "feasibility_2021.json").read_text())
    same = (sum(r["status"] == "HIGH" for r in events) == prior["H1"]["events"] and ordinary_n == prior["H1"]["pool_size"]
            and sum(r["status"] == "HIGH" for r in devents) == prior["H3"]["events"] and sum(r["status"] == "ORDINARY" for r in devents) == prior["H3"]["pool_size"])
    result = {"counts_identical_to_D134": bool(same)}
    (A.OUT / "blind_events_2021.pkl").write_bytes(pickle.dumps({"intraday": events, "daily": devents}))
    hi = np.array([r["status"] == "HIGH" for r in events])
    sk = lambda r: r["session"]
    tick("H1 comparisons A/B/C")
    result["H1"] = compare(events, "intraday", hi, sk, zone=True)
    for label, keep in (("high_only", lambda r: r["status"] == "ORDINARY" or r["attribution"]["class"] == "HIGH_ONLY"),
                        ("mixed_only", lambda r: r["status"] == "ORDINARY" or r["attribution"]["class"] == "MIXED")):
        sub = [r for r in events if keep(r)]
        result[f"H1_{label}"] = compare(sub, "intraday", np.array([r["status"] == "HIGH" for r in sub]), sk, zone=True)
    tick("original matching benchmark on the same covariates")
    high_rows, low_rows = [r for r in events if r["status"] == "HIGH"], [r for r in events if r["status"] == "ORDINARY"]
    result["H1_original_matching"] = original_matching(events, "intraday", high_rows, low_rows, S.match(high_rows, low_rows, "intraday"), hi.astype(int))
    tick("H2 four-cell generalised overlap weights, strata, Z variants")
    result["H2_cells_Z0"] = cells_report(events, cell_code(events, lambda r: r["at_zone"]))
    result["H2_cells_Z0_modelB"] = cells_report(events, cell_code(events, lambda r: r["at_zone"]), level="B")
    result["H2_generalised_overlap_benchmark"] = cells_report(events, cell_code(events, lambda r: r["at_zone"]), kind="cells")
    gz = cell_code(events, lambda r: r["at_zone"])
    Xc = O.model_matrix(events, "intraday", "C", zone_covariate=False)
    _, means = O.common_population_weights(Xc, gz)
    names = ["log range", "log range sq", "body", "direction", "log ATR %", "prior move", "log liquidity", "log history", "q2", "q3", "q4",
             "SPY from open", "slot 6-11", "slot 12-17", "slot 18+", "wick below", "delay 2", "delay 3", "delay 4-6", "delay 7+", "log delay"]
    result["H2_stratum_population_shift"] = {n: float(a - b) for n, a, b in zip(names, means[0][1:], means[1][1:])}
    result["H2_strata_Z0"] = strata(events)
    result["H2_cells_by_zone_variant"] = {}
    for z in ("Z1", "Z2", "Z3"):
        c = cell_code(events, lambda r, z=z: r["zv"][z])
        rep = cells_report(events, c, zone_flag=None)
        result["H2_cells_by_zone_variant"][z] = {"counts": rep["counts"], "ess": {k: v["ess"] for k, v in rep["cells"].items()}, "max_abs_balance": rep["max_abs"]}
    result["zones"] = zone_diagnostics(events)
    tick("H3")
    dhi = np.array([r["status"] == "HIGH" for r in devents])
    dk = lambda r: r["session"]
    result["H3"] = compare(devents, "daily", dhi, dk, zone=False)
    for label, keep in (("high_only", lambda r: r["status"] == "ORDINARY" or r["attribution"]["class"] == "HIGH_ONLY"),
                        ("mixed_only", lambda r: r["status"] == "ORDINARY" or r["attribution"]["class"] == "MIXED")):
        sub = [r for r in devents if keep(r)]
        result[f"H3_{label}"] = compare(sub, "daily", np.array([r["status"] == "HIGH" for r in sub]), dk, zone=False)
    dh, dl = [r for r in devents if r["status"] == "HIGH"], [r for r in devents if r["status"] == "ORDINARY"]
    result["H3_original_matching"] = original_matching(devents, "daily", dh, dl, S.match(dh, dl, "daily"), dhi.astype(int))
    result["dependence"] = dependence(events, devents)
    tick("precision planning")
    C = result["H1"]["C"]["groups"]
    result["precision"] = {"H1": precision([C["high"]["ess"], C["ordinary"]["ess"]], "H1"),
                           "H2": precision([v["ess"] for v in result["H2_cells_Z0"]["cells"].values()], "H2", groups=4),
                           "H3": precision([result["H3"]["C"]["groups"]["high"]["ess"], result["H3"]["C"]["groups"]["ordinary"]["ess"]], "H3")}
    (A.OUT / "overlap_2021.json").write_text(json.dumps(result, indent=1, default=float))
    tick("DONE")


if __name__ == "__main__":
    main()
