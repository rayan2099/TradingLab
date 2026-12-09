#!/usr/bin/env python3
"""Synthetic validation of the dependence-aware inference (D-135). No market data; known truth.

Designs (all with two dependence structures at once, a shared outcome component per stock-session or overlapping
windows, repeated use of comparison units through the weights, and weights estimated from the data):
  H1: 60 sessions x 30 stocks, effect 0.30.   H2: same, four cells, interaction 0.25.
  H3: 250 days in 10-day blocks x 40 stocks, AR(1) market shock, five-day overlapping windows, effect 0.15.
H1S (stress): 40 x 40 with equal session and stock variance, where taking the wider of two one-way intervals must undercover.
Coverage of the true value by each scheme's 95% interval, mean interval width, and rejection of zero at 0.05.
"""
from __future__ import annotations

import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import volume_study_overlap as O  # noqa: E402

REPS, RESAMPLES = 240, 200


def design_h1(rng, kind="binary", balanced=False):
    S, N = (40, 40) if balanced else (60, 30)
    sd = 1.0 if balanced else 0.7
    a, b = rng.normal(0, sd, S), rng.normal(0, sd, N)
    c = rng.normal(0, 0.5, (S, N))                       # shared by events of one stock-session (overlapping windows)
    u = rng.normal(0, 0.5, S)                            # event density varies by session
    s = rng.integers(0, S, 2600)
    i = rng.integers(0, N, 2600)
    x = rng.normal(size=(2600, 3)) + b[i][:, None] * 0.5
    if kind == "binary":
        g = (rng.random(2600) < 1 / (1 + np.exp(-(-1.2 + 0.8 * x[:, 0] + 0.5 * x[:, 1] + u[s])))).astype(int)
        y = 0.30 * g + 0.5 * x[:, 0] + 0.3 * x[:, 1] + a[s] + b[i] + c[s, i] + rng.normal(size=2600)
        return x, y, g, s, i, 0.30
    high = (rng.random(2600) < 1 / (1 + np.exp(-(-0.8 + 0.8 * x[:, 0] + u[s])))).astype(int)
    zone = (rng.random(2600) < 1 / (1 + np.exp(-(-0.2 + 0.5 * x[:, 1] + 0.3 * high)))).astype(int)
    g = high + 2 * zone                                  # 0 ord out, 1 high out, 2 ord zone, 3 high zone
    y = 0.4 * high + 0.3 * zone + 0.25 * high * zone + 0.5 * x[:, 0] + 0.3 * x[:, 1] + a[s] + b[i] + c[s, i] + rng.normal(size=2600)
    return x, y, g, s, i, 0.25


def design_h3(rng):
    T, N = 250, 40
    m = np.zeros(T + 5)
    for t in range(1, T + 5):
        m[t] = 0.6 * m[t - 1] + rng.normal(0, 0.8)
    b = rng.normal(0, 0.6, N)
    eps = rng.normal(0, 1.0, (N, T + 5))
    daily = m[None, :] + eps + b[:, None]                # persistent stock component, market shock, daily noise
    csum = np.cumsum(daily, axis=1)
    rows = []
    for i in range(N):
        xi = rng.normal()
        for t in range(T):
            if rng.random() < 0.09:
                rows.append((i, t, xi + rng.normal(), rng.normal()))
    i = np.array([r[0] for r in rows]); t = np.array([r[1] for r in rows])
    x = np.array([[r[2], r[3]] for r in rows])
    g = (rng.random(len(rows)) < 1 / (1 + np.exp(-(-0.8 + 0.7 * x[:, 0] + 0.3 * x[:, 1])))).astype(int)
    window = (csum[i, t + 5] - csum[i, t]) / np.sqrt(5)  # five-day outcome window; overlaps for nearby events of a stock
    y = 0.15 * g + 0.4 * x[:, 0] + window
    return x, y, g, t // 10, i, 0.15


def replicate(args):
    name, seed, refit = args
    rng = np.random.default_rng(seed)
    if name in ("H1", "H1S"):
        x, y, g, s, i, truth = design_h1(rng, balanced=name == "H1S")
        kind = "binary"
    elif name == "H2":
        x, y, g, s, i, truth = design_h1(rng, "cells")
        kind = "cells2"
    else:
        x, y, g, s, i, truth = design_h3(rng)
        kind = "binary"
    X = O.with_intercept(x)
    r = O.infer(X, y, g, kind, s, i, n=RESAMPLES, seed=seed + 1, refit=refit)
    out = {}
    for scheme, v in r["schemes"].items():
        if "ci9500" in v:
            lo, hi = v["ci9500"]
            out[scheme] = (lo <= truth <= hi, hi - lo, not (lo <= 0 <= hi), v["se"])
    out["estimate_error"] = r["estimate"] - truth
    out["n"] = len(y)
    return out


def summarise(results):
    names = [k for k in results[0] if k not in ("estimate_error", "n")]
    table = {}
    for k in names:
        cov = np.mean([r[k][0] for r in results])
        table[k] = {"coverage_95": float(cov), "mean_width": float(np.mean([r[k][1] for r in results])),
                    "rejects_zero": float(np.mean([r[k][2] for r in results])),
                    "mean_se": float(np.mean([r[k][3] for r in results])),
                    "coverage_mc_se": float(np.sqrt(cov * (1 - cov) / len(results)))}
    return {"replications": len(results), "mean_events": float(np.mean([r["n"] for r in results])),
            "bias": float(np.mean([r["estimate_error"] for r in results])),
            "empirical_sd_of_estimate": float(np.std([r["estimate_error"] for r in results], ddof=1)), "schemes": table}


if __name__ == "__main__":
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else REPS
    only = sys.argv[2:]
    path = ROOT / "registries" / "volume_inference_validation.json"
    out = json.loads(path.read_text()) if only and path.exists() else {}
    runs = [("H1", True), ("H1", False), ("H1S", True), ("H2", True), ("H3", True), ("H3", False)]
    with Pool() as pool:
        for name, refit in [r for r in runs if not only or r[0] in only]:
            key = name + ("" if refit else "_weights_fixed")
            out[key] = summarise(pool.map(replicate, [(name, 10_000 * {'H1': 1, 'H2': 2, 'H3': 3, 'H1S': 4}[name] + r, refit) for r in range(reps)]))
            print(key, json.dumps({k: round(v["coverage_95"], 3) for k, v in out[key]["schemes"].items()}), flush=True)
    path.write_text(json.dumps({**out, "resamples": RESAMPLES, "note": "synthetic data only; true effects known"}, indent=1))
