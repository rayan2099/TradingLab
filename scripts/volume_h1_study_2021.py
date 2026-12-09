#!/usr/bin/env python3
"""H1 outcome study on the 2021 development partition (D-136). Authorised once by the owner (2026-12-09T06:57Z).

Amendment A1: overlap-weighted association (not causal). Comparisons A (unadjusted), B (geometry and context, no
confirmation delay), C (adds delay; PRIMARY), plus the predefined high-only and mixed-event sensitivities, a
comparable-range-only variant, and the original matching as a benchmark. Weights depend on covariates only and are
refitted inside every resample. Run with --dry to test the whole pipeline on placeholder outcomes (random noise, never
real outcomes). Reads the 2020 warm-up and 2021 only.
"""
from __future__ import annotations

import os

for k in ("VECLIB_MAXIMUM_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(k, "1")

import json
import pickle
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import acquire_volume_study as A  # noqa: E402
from core import volume_study as S  # noqa: E402
from core import volume_study_overlap as O  # noqa: E402
from core import volume_study_run as R  # noqa: E402

PARTITION, FIRST, LAST = "2021", "2021-01-04", "2021-12-31"
DELTA = S.MIN_EFFECT["H1"]
T0 = time.time()


def tick(m):
    print(f"[{time.time() - T0:6.0f}s] {m}", flush=True)


# ------------------------------------------------------------------ data
def real_rows():
    stocks, market, members = R.load(A.OUT, PARTITION)
    rows, counts = [], Counter()
    for symbol, stock in sorted(stocks.items()):
        got, c = R.intraday_observations(stock, market, members[symbol], FIRST, LAST, blind=False)
        for r in got:
            if r["status"] == "ORDINARY":
                r.update(zones=len(r["zones"]), volume={"status": "ORDINARY"})        # memory only; covariates untouched
        rows += got
        counts.update(c)
    return rows, counts


def dry_rows():
    """Placeholder outcomes: random noise unrelated to anything. Tests the pipeline; says nothing about data."""
    rows = pickle.loads((A.OUT / "blind_events_2021.pkl").read_bytes())["intraday"]
    rng = np.random.default_rng(0)
    for r in rows:
        r["outcome"] = float(rng.normal(0, 0.4))
        r["ret"] = r["outcome"] * r["atr_pct"]
    return rows, Counter()


def check_same_events(rows):
    blind = pickle.loads((A.OUT / "blind_events_2021.pkl").read_bytes())["intraday"]
    ok = len(blind) == len(rows) and all(a["id"] == b["id"] and a["range_atr"] == b["range_atr"] and a["delay"] == b["delay"]
                                         and a["status"] == b["status"] for a, b in zip(blind, rows))
    return bool(ok)


# ------------------------------------------------------------------ estimation helpers
def weight_function(X, g, kind):
    if kind == "ones":
        return lambda freq: np.ones(len(g))
    y = g.astype(float)
    beta0 = O.logit_fit(X, y)

    def fn(freq):
        beta = beta0 if freq is None else O.logit_fit(X, y, freq, start=beta0, iters=3, tol=1e-12)   # warm start; error ~1e-8
        e = O.logit_predict(X, beta)
        return np.where(g == 1, 1 - e, e)
    return fn


def outcomes(rows):
    raw = np.array([r["outcome"] for r in rows], float)
    capped = np.clip(raw, -S.WINSOR, S.WINSOR)
    bps = raw * np.array([r["atr_pct"] for r in rows], float) * 1e4              # (stock - SPY return) in basis points
    return {"capped": capped, "uncapped": raw, "bps": bps}


def run_comparison(name, rows, level, zone_cov, kind, n, workers):
    tick(f"{name}: {len(rows):,} rows, {n:,} resamples")
    g = np.array([r["status"] == "HIGH" for r in rows]).astype(int)
    X = O.model_matrix(rows, "intraday", level, zone_covariate=zone_cov) if kind != "ones" else None
    fn = weight_function(X, g, kind)
    ys = outcomes(rows)
    res = O.infer_many(X if X is not None else np.zeros((len(g), 1)), ys, g, [r["session"] for r in rows],
                       [r["symbol"] for r in rows], fn, n=n, workers=workers)
    w = fn(None)
    cols = O.balance_columns(rows, "intraday")
    smd = [abs(O.weighted_smd(v, g, w, O.pooled_sd(v, g))) for v in cols.values()]
    atr = float(np.average([r["atr_pct"] for r, f in zip(rows, g) if f], weights=w[g == 1]))
    out = {"rows": len(rows), "high": int(g.sum()), "ordinary": int((1 - g).sum()), "mean_atr_pct_overlap_high": atr,
           "ess_high": O.kish(w[g == 1]), "ess_ordinary": O.kish(w[g == 0]), "max_smd": max(smd),
           "above_0.10": int(sum(x > 0.10 for x in smd)), "estimates": res,
           "capped_counts": {"high_capped": int((np.abs(ys["uncapped"][g == 1]) > S.WINSOR).sum()),
                             "ordinary_capped": int((np.abs(ys["uncapped"][g == 0]) > S.WINSOR).sum())},
           "approx_bps_from_atr": res["capped"]["estimate"] * atr * 1e4}
    return out, w, g


def robustness(rows, g, w, y):
    """Fixed full-sample weights. Same sign without the 5% of sessions that push hardest, in at least 3 of 4 quarters,
    and in at least 60% of stocks with >= 10 high events."""
    est = lambda m: (w[m & (g == 1)] @ y[m & (g == 1)]) / w[m & (g == 1)].sum() - (w[m & (g == 0)] @ y[m & (g == 0)]) / w[m & (g == 0)].sum()
    full = est(np.ones(len(g), bool))
    sign = np.sign(full) or 1.0
    sessions = np.array([r["session"] for r in rows])
    symbols = np.array([r["symbol"] for r in rows])
    quarters = np.array([r["quarter"] for r in rows])
    uniq = np.unique(sessions)
    wh, wo = w[g == 1].sum(), w[g == 0].sum()
    influence = []
    for s in uniq:
        m = sessions == s
        influence.append((w[m & (g == 1)] @ y[m & (g == 1)]) / wh - (w[m & (g == 0)] @ y[m & (g == 0)]) / wo)
    influence = np.array(influence)
    drop = uniq[np.argsort(-sign * influence)[:max(1, len(uniq) // 20)]]
    without = est(~np.isin(sessions, drop))
    per_quarter = {q: float(est(quarters == q)) for q in sorted(set(quarters))}
    stock_est = []
    for s in np.unique(symbols):
        m = symbols == s
        if (m & (g == 1)).sum() >= 10 and (m & (g == 0)).sum() >= 10 and w[m & (g == 0)].sum() > 0:
            stock_est.append(est(m))
    same_q = sum(np.sign(v) == sign for v in per_quarter.values())
    share = float(np.mean([np.sign(v) == sign for v in stock_est])) if stock_est else None
    top = np.sort(np.abs(influence))[::-1]
    return {"estimate": float(full), "without_top_5pct_sessions": float(without), "same_sign_without": bool(np.sign(without) == sign),
            "per_quarter": per_quarter, "quarters_same_sign": int(same_q), "stocks_evaluated": len(stock_est),
            "share_of_stocks_same_sign": share,
            "stock_effect_quantiles": [float(x) for x in np.quantile(stock_est, [0.1, 0.25, 0.5, 0.75, 0.9])] if stock_est else None,
            "top_5pct_sessions_share_of_abs_influence": float(top[:max(1, len(top) // 20)].sum() / top.sum()),
            "top_1_session_share_of_abs_influence": float(top[0] / top.sum()),
            "passes": bool(np.sign(without) == sign and same_q >= 3 and share is not None and share >= 0.6)}


def quarter_intervals(rows, g, w, y, n=2000):
    """Per-quarter estimate with a session-cluster interval; weights held at the full-sample fit (descriptive)."""
    out = {}
    quarters = np.array([r["quarter"] for r in rows])
    sessions = np.array([r["session"] for r in rows])
    for q in sorted(set(quarters)):
        m = quarters == q
        codes = np.unique(sessions[m], return_inverse=True)[1]
        gm, wm, ym = g[m], w[m], y[m]
        k = codes.max() + 1
        rng = np.random.default_rng([20261209, int(q[:4]) * 10 + int(q[-1])])
        d = []
        for _ in range(n):
            f = np.bincount(rng.integers(0, k, k), minlength=k)[codes].astype(float)
            ww = wm * f
            d.append((ww[gm == 1] @ ym[gm == 1]) / ww[gm == 1].sum() - (ww[gm == 0] @ ym[gm == 0]) / ww[gm == 0].sum())
        pt = (wm[gm == 1] @ ym[gm == 1]) / wm[gm == 1].sum() - (wm[gm == 0] @ ym[gm == 0]) / wm[gm == 0].sum()
        out[q] = {"estimate": float(pt), "ci95": [float(np.quantile(d, 0.025)), float(np.quantile(d, 0.975))],
                  "high_events": int((gm == 1).sum())}
    return out


def benchmark_matching(rows, n):
    high = [r for r in rows if r["status"] == "HIGH"]
    low = [r for r in rows if r["status"] == "ORDINARY"]
    matched = S.match(high, low, "intraday")
    out = {"events": len(high), "matched": sum(1 for m in matched if m["controls"])}
    for label, winsor in (("capped", S.WINSOR), ("uncapped", 1e12)):
        S.WINSOR = winsor
        try:
            ses = S.bootstrap_effect(matched, False, lambda o: o["session"], n=n)
            sym = S.bootstrap_effect(matched, False, lambda o: o["symbol"], n=n)
        finally:
            S.WINSOR = 5.0
        out[label] = {"estimate": ses["estimate"], "session_ci95": [ses["low"], ses["high"]], "session_p": ses["p"],
                      "stock_ci95": [sym["low"], sym["high"]], "stock_p": sym["p"], "clusters": ses["clusters"]}
    return out


def main():
    dry = "--dry" in sys.argv
    n = 40 if dry else S.BOOTSTRAP_N
    workers = 4 if dry else max(1, (os.cpu_count() or 2) - 1)
    tick("assembling" + (" (DRY RUN: placeholder noise outcomes)" if dry else " outcomes on 2021 (authorised single run)"))
    rows, counts = dry_rows() if dry else real_rows()
    result = {"dry_run": dry, "resamples": n, "assembly_counts": dict(counts), "events": len(rows),
              "same_events_as_blind_feasibility": check_same_events(rows)}
    if not dry:
        (A.OUT / "outcome_events_2021.pkl").write_bytes(pickle.dumps(rows))
    tick(f"{len(rows):,} events; same as blind feasibility: {result['same_events_as_blind_feasibility']}")
    primary = {}
    plan = [("A", rows, "B", True, "ones"), ("B", rows, "B", True, "overlap"), ("C", rows, "C", True, "overlap")]
    ho = [r for r in rows if r["status"] == "ORDINARY" or r["attribution"]["class"] == "HIGH_ONLY"]
    mx = [r for r in rows if r["status"] == "ORDINARY" or r["attribution"]["class"] == "MIXED"]
    plan += [("C_high_only", ho, "C", True, "overlap"), ("C_mixed_only", mx, "C", True, "overlap")]
    # comparable-range-only variant, range fixed from the full-sample fit of C (no outcome involved)
    g = np.array([r["status"] == "HIGH" for r in rows]).astype(int)
    Xc = O.model_matrix(rows, "intraday", "C", True)
    _, e = O.overlap_weights(Xc, g, "binary")
    inside, bounds = O.support(e, g)
    comparable = [r for r, k in zip(rows, inside) if k]
    plan += [("C_comparable_only", comparable, "C", True, "overlap")]
    result["comparable_range"] = {"bounds": bounds, "high_inside": int((inside & (g == 1)).sum()), "high_outside": int((~inside & (g == 1)).sum()),
                                  "ordinary_outside": int((~inside & (g == 0)).sum())}
    kept = {}
    for name, sub, level, zone, kind in plan:
        out, w, gg = run_comparison(name, sub, level, zone, kind, n, workers)
        result[name] = out
        kept[name] = (sub, gg, w)
    tick("robustness, quarters, stocks (C, capped)")
    sub, gg, w = kept["C"]
    y = outcomes(sub)["capped"]
    result["robustness_C"] = robustness(sub, gg, w, y)
    result["robustness_C_uncapped"] = robustness(sub, gg, w, outcomes(sub)["uncapped"])
    result["quarters_C"] = quarter_intervals(sub, gg, w, y, n=200 if dry else 2000)
    tick("original matching benchmark")
    result["matching_benchmark"] = benchmark_matching(rows, 200 if dry else S.BOOTSTRAP_N)
    # Verdict: Holm over the predeclared family H1, H2, H3; only H1 was executed, H2 and H3 enter at p = 1
    c = result["C"]["estimates"]["capped"]
    holm = O.holm_adjust([c["p_final"], 1.0, 1.0])[0]
    h1_ess = [result["C"]["ess_high"], result["C"]["ess_ordinary"]]
    mde2 = 3.2287 * 0.4 * np.sqrt(2 * sum(1 / x for x in h1_ess))
    harmonic_ok = 1 / sum(1 / x for x in h1_ess) >= O.required_effective_n(DELTA, 0.4, design_effect=2) / 2
    precise = bool(mde2 <= DELTA and harmonic_ok)
    result["verdict_inputs"] = {"p_final": c["p_final"], "holm_adjusted_p": holm, "final_se": c["final_se"], "precise_planning": precise,
                                "planning_mde_design_effect_2": float(mde2), "high_only_estimate": result["C_high_only"]["estimates"]["capped"]["estimate"],
                                "robust": result["robustness_C"]["passes"]}
    result["verdict"] = O.verdict_a1("H1", c["estimate"], c["final_se"], holm, precise,
                                     result["C_high_only"]["estimates"]["capped"]["estimate"], result["robustness_C"]["passes"])
    path = A.OUT / ("h1_study_2021_DRY.json" if dry else "h1_study_2021.json")
    path.write_text(json.dumps(result, indent=1, default=float))
    tick(f"DONE -> {path.name}")
    if dry:
        print(result["verdict"])


if __name__ == "__main__":
    main()
