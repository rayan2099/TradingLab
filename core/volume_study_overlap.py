"""Overlap-weighted comparison and dependence-aware inference (statistical amendment A1, D-135).

Observational association only; nothing here is a causal claim. Functions take covariates, group labels and (for
inference) outcomes as arrays. Blind feasibility code passes no outcomes.

Weights: overlap weights (Li, Morgan, Zaslavsky 2018): treated unit gets 1 - e(x), comparison unit gets e(x), with e the
fitted probability of the high-volume class. They target the population where both classes are plausible, so no
extrapolation to high-volume candles that have no ordinary counterpart. For the H2 interaction the four cells
(volume x zone) get generalised overlap weights (Li and Fraser 2015): weight = h(x) / e_k(x), h = 1 / sum_k(1 / e_k),
so all four weighted cells share one covariate population.
"""
from __future__ import annotations

import math

import numpy as np


# ------------------------------------------------------------------ propensity models
def standardise(M):
    M = np.asarray(M, float)
    sd = M.std(axis=0)
    sd[sd == 0] = 1.0
    return (M - M.mean(axis=0)) / sd


def with_intercept(M):
    return np.hstack([np.ones((len(M), 1)), standardise(M)])


def logit_fit(X, y, freq=None, ridge=1e-4, iters=60, tol=1e-9, start=None):
    n, p = X.shape
    f = np.ones(n) if freq is None else np.asarray(freq, float)
    beta = np.zeros(p)
    rate = min(max((f * y).sum() / max(f.sum(), 1e-12), 1e-6), 1 - 1e-6)
    beta[0] = math.log(rate / (1 - rate))
    if start is not None:
        beta = np.array(start, float)
    R = ridge * np.eye(p)
    R[0, 0] = 0.0
    for _ in range(iters):
        mu = 1 / (1 + np.exp(-np.clip(X @ beta, -30, 30)))
        grad = X.T @ (f * (y - mu)) - R @ beta
        hess = (X * (f * mu * (1 - mu))[:, None]).T @ X + R
        step = np.linalg.solve(hess, grad)
        base = _logit_ll(X, y, f, beta, R)
        t = 1.0
        while t > 1e-4 and _logit_ll(X, y, f, beta + t * step, R) < base - 1e-9:
            t /= 2
        beta += t * step
        if np.abs(t * step).max() < tol:
            break
    return beta


def _logit_ll(X, y, f, beta, R):
    eta = X @ beta
    return float((f * (y * eta - np.logaddexp(0, eta))).sum() - 0.5 * beta @ R @ beta)


def logit_predict(X, beta):
    return 1 / (1 + np.exp(-np.clip(X @ beta, -30, 30)))


def softmax_fit(X, g, k, freq=None, ridge=1e-4, iters=60, tol=1e-9):
    n, p = X.shape
    f = np.ones(n) if freq is None else np.asarray(freq, float)
    Y = np.eye(k)[g]
    B = np.zeros((k - 1, p))
    share = np.maximum((f[:, None] * Y).sum(axis=0) / max(f.sum(), 1e-12), 1e-6)
    B[:, 0] = np.log(share[:k - 1] / share[k - 1])
    R = ridge * np.eye(p)
    R[0, 0] = 0.0
    for _ in range(iters):
        P = softmax_predict(X, B)
        grad = np.concatenate([X.T @ (f * (Y[:, a] - P[:, a])) - R @ B[a] for a in range(k - 1)])
        H = np.zeros(((k - 1) * p, (k - 1) * p))
        for a in range(k - 1):
            for b in range(a, k - 1):
                w = f * P[:, a] * ((a == b) - P[:, b])
                block = (X * w[:, None]).T @ X
                H[a * p:(a + 1) * p, b * p:(b + 1) * p] = block
                if a != b:
                    H[b * p:(b + 1) * p, a * p:(a + 1) * p] = block
            H[a * p:(a + 1) * p, a * p:(a + 1) * p] += R
        step = np.linalg.solve(H, grad).reshape(k - 1, p)
        base = _softmax_ll(X, Y, f, B, R)
        t = 1.0
        while t > 1e-4 and _softmax_ll(X, Y, f, B + t * step, R) < base - 1e-9:
            t /= 2                                         # damped Newton: never step downhill
        B += t * step
        if np.abs(t * step).max() < tol:
            break
    return B


def _softmax_ll(X, Y, f, B, R):
    P = np.maximum(softmax_predict(X, B), 1e-300)
    return float((f * (Y * np.log(P)).sum(axis=1)).sum() - 0.5 * sum(b @ R @ b for b in B))


def softmax_predict(X, B):
    Z = np.hstack([X @ B.T, np.zeros((len(X), 1))])
    Z -= Z.max(axis=1, keepdims=True)
    E = np.exp(Z)
    return E / E.sum(axis=1, keepdims=True)


def entropy_calibrate(Z, w0, target, iters=100, tol=1e-10):
    """Exponential tilt of start weights w0 so the weighted means of Z equal `target` (entropy balancing).
    Returns the multiplicative factor exp(Z @ lam). Damped Newton on the convex dual."""
    lam = np.zeros(Z.shape[1])
    def dual(l):
        return float(np.log((w0 * np.exp(np.clip(Z @ l, -50, 50))).sum()) - l @ target)
    for _ in range(iters):
        t = w0 * np.exp(np.clip(Z @ lam, -50, 50))
        t /= t.sum()
        mean = t @ Z
        grad = mean - target
        if np.abs(grad).max() < tol:
            break
        cov = (Z * t[:, None]).T @ Z - np.outer(mean, mean) + 1e-9 * np.eye(Z.shape[1])
        step = np.linalg.solve(cov, grad)
        base, k = dual(lam), 1.0
        while k > 1e-4 and dual(lam - k * step) > base + 1e-12:
            k /= 2
        lam -= k * step
    return np.exp(np.clip(Z @ lam, -50, 50))


def common_population_weights(X, g, freq=None):
    """H2 (cells 0 ordinary outside, 1 high outside, 2 ordinary at zone, 3 high at zone): overlap weights within each zone
    stratum, then each of the four cells is tilted so its weighted covariate means equal ONE common target (the average
    of the two strata's overlap-population means). The interaction therefore compares groups with the same covariate
    means, not two different weighted populations. X must not contain the zone indicator."""
    g = np.asarray(g)
    f = np.ones(len(g)) if freq is None else np.asarray(freq, float)
    w = np.zeros(len(g))
    means = []
    for zone in (0, 1):
        m = (g >= 2) == bool(zone)
        h = (g[m] % 2).astype(float)
        e = logit_predict(X[m], logit_fit(X[m], h, f[m]))
        w[m] = np.where(h == 1, 1 - e, e)
        hi = m & (g % 2 == 1)
        means.append((w[hi] * f[hi]) @ X[hi] / (w[hi] * f[hi]).sum())
    target = np.mean(means, axis=0)[1:]
    for k in range(4):
        m = g == k
        w[m] *= entropy_calibrate(X[m][:, 1:], w[m] * f[m], target)
    return w, np.array(means)


def overlap_weights(X, g, kind, freq=None):
    """Return (weights, propensity). kind 'binary' (g in {0,1}, 1 = high volume), 'cells' (g in 0..3, generalised overlap
    weights, kept as a benchmark) or 'cells2' (H2 common-population weights, see common_population_weights)."""
    g = np.asarray(g)
    if kind == "cells2":
        return common_population_weights(X, g, freq)[0], None
    if kind == "binary":
        e = logit_predict(X, logit_fit(X, g.astype(float), freq))
        return np.where(g == 1, 1 - e, e), e
    P = np.maximum(softmax_predict(X, softmax_fit(X, g, 4, freq)), 1e-12)
    return (1 / (1 / P).sum(axis=1)) / P[np.arange(len(g)), g], P


# ------------------------------------------------------------------ estimators (outcomes: synthetic or later authorised use)
def contrast(y, g, w):
    """Weighted mean of group 1 minus group 0."""
    a, b = g == 1, g == 0
    return (w[a] * y[a]).sum() / w[a].sum() - (w[b] * y[b]).sum() / w[b].sum()


# cells: 0 ordinary outside, 1 high outside, 2 ordinary at zone, 3 high at zone
def cell_means(y, g, w):
    return [(w[g == k] * y[g == k]).sum() / w[g == k].sum() for k in range(4)]


def interaction(y, g, w):
    m = cell_means(y, g, w)
    return (m[3] - m[2]) - (m[1] - m[0])


# ------------------------------------------------------------------ diagnostics (no outcomes)
def kish(w):
    w = np.asarray(w, float)
    return float(w.sum() ** 2 / (w ** 2).sum()) if len(w) and (w ** 2).sum() else 0.0


def concentration(w):
    w = np.sort(np.asarray(w, float))[::-1]
    total = w.sum()
    top = max(1, math.ceil(0.01 * len(w)))
    mean = total / len(w)
    return {"n": len(w), "ess": kish(w), "ess_share": kish(w) / len(w), "max_share": float(w[0] / total),
            "top1pct_share": float(w[:top].sum() / total), "p50_over_mean": float(np.median(w) / mean),
            "p99_over_mean": float(np.quantile(w, 0.99) / mean), "max_over_mean": float(w[0] / mean)}


def cluster_ess(w, labels):
    sums = {}
    for x, c in zip(w, labels):
        sums[c] = sums.get(c, 0.0) + x
    return kish(list(sums.values())), len(sums)


def weighted_smd(v, g, w, sd=None):
    """Standardised difference of weighted group means. The scale `sd` defaults to the pooled unweighted spread of the
    two groups; pass the same value for before and after (and for other methods) so results compare."""
    v = np.asarray(v, float)
    a, b = g == 1, g == 0
    if a.sum() < 2 or b.sum() < 2:
        return None
    sd = pooled_sd(v, g) if sd is None else sd
    if not sd:
        return 0.0
    return float(((w[a] * v[a]).sum() / w[a].sum() - (w[b] * v[b]).sum() / w[b].sum()) / sd)


def pooled_sd(v, g):
    v = np.asarray(v, float)
    a, b = g == 1, g == 0
    return math.sqrt((np.var(v[a]) + np.var(v[b])) / 2)


def support(e, g, lo_q=0.005, hi_q=0.995):
    """Predefined overlap rule: a high-volume unit has comparable ordinary units if its propensity lies inside the
    [0.5%, 99.5%] range of the ordinary units' propensities."""
    ordinary = e[g == 0]
    lo, hi = np.quantile(ordinary, lo_q), np.quantile(ordinary, hi_q)
    return (e >= lo) & (e <= hi), (float(lo), float(hi))


# ------------------------------------------------------------------ inference
def _codes(labels):
    index = {}
    return np.array([index.setdefault(x, len(index)) for x in labels]), len(index)


def resample_multiplicity(codes, n_clusters, rng):
    return np.bincount(rng.integers(0, n_clusters, n_clusters), minlength=n_clusters)[codes].astype(float)


def one_estimate(X, y, g, kind, freq=None, refit=True, fixed=None):
    if refit or fixed is None:
        w, _ = overlap_weights(X, g, kind, freq)
    else:
        w = fixed
    ww = w if freq is None else w * freq
    return contrast(y, g, ww) if kind == "binary" else interaction(y, g, ww)


def infer(X, y, g, kind, clusters_a, clusters_b, n=1000, seed=20261209, alphas=(0.05, 0.05 / 3), refit=True):
    """Dependence-aware inference for an overlap-weighted contrast (kind 'binary') or interaction (kind 'cells').
    clusters_a, clusters_b: the two dependence structures (sessions or time blocks; stocks). Schemes:
      session  : resample clusters_a only          stock : resample clusters_b only
      cell     : resample (a, b) pairs             pigeonhole : resample a and b independently, multiplicities multiply
    The propensity model is refitted in every resample (weight-estimation uncertainty). `cgm` combines the three
    one-way variances as V_a + V_b - V_ab (Cameron, Gelbach, Miller 2011). All return percentile intervals except cgm."""
    y, g = np.asarray(y, float), np.asarray(g)
    a, na = _codes(clusters_a)
    b, nb = _codes(clusters_b)
    ab, nab = _codes(list(zip(clusters_a, clusters_b)))
    est = one_estimate(X, y, g, kind)
    fixed = None if refit else overlap_weights(X, g, kind)[0]
    rng = np.random.default_rng(seed)
    draws = {k: np.empty(n) for k in ("session", "stock", "cell", "pigeonhole")}
    for r in range(n):
        draws["session"][r] = one_estimate(X, y, g, kind, resample_multiplicity(a, na, rng), refit, fixed)
        draws["stock"][r] = one_estimate(X, y, g, kind, resample_multiplicity(b, nb, rng), refit, fixed)
        draws["cell"][r] = one_estimate(X, y, g, kind, resample_multiplicity(ab, nab, rng), refit, fixed)
        draws["pigeonhole"][r] = one_estimate(X, y, g, kind, resample_multiplicity(a, na, rng) * resample_multiplicity(b, nb, rng), refit, fixed)
    out = {"estimate": float(est), "clusters": {"a": na, "b": nb, "cells": nab}, "resamples": n, "schemes": {}}
    for name, d in draws.items():
        d = d[np.isfinite(d)]
        out["schemes"][name] = {"se": float(d.std(ddof=1)), "p": float(max(2 * min((d <= 0).mean(), (d >= 0).mean()), 1 / (len(d) + 1))),
                                **{f"ci{int(round(100 * (1 - al), 2) * 100)}": [float(np.quantile(d, al / 2)), float(np.quantile(d, 1 - al / 2))]
                                   for al in alphas}}
    va, vb, vab = (out["schemes"][k]["se"] ** 2 for k in ("session", "stock", "cell"))
    se = math.sqrt(max(va + vb - vab, max(va, vb)))
    out["schemes"]["wider_of_two"] = {"se": max(out["schemes"]["session"]["se"], out["schemes"]["stock"]["se"])}
    out["schemes"]["cgm"] = {"se": se}
    for name in ("wider_of_two", "cgm"):
        s = out["schemes"][name]["se"]
        out["schemes"][name]["p"] = float(math.erfc(abs(est) / s / math.sqrt(2))) if s else 0.0
        for al in alphas:
            z = _z(1 - al / 2)
            out["schemes"][name][f"ci{int(round(100 * (1 - al), 2) * 100)}"] = [float(est - z * s), float(est + z * s)]
    return out


def _z(q):
    """Standard normal quantile (Acklam's approximation, enough for intervals)."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    if q < 0.02425:
        t = math.sqrt(-2 * math.log(q))
        return (((((c[0] * t + c[1]) * t + c[2]) * t + c[3]) * t + c[4]) * t + c[5]) / ((((d[0] * t + d[1]) * t + d[2]) * t + d[3]) * t + 1)
    if q > 1 - 0.02425:
        return -_z(1 - q)
    t = q - 0.5
    r = t * t
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * t / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


# ------------------------------------------------------------------ predefined precision requirement
def required_effective_n(delta, sigma, alpha=0.05 / 3, power=0.80, design_effect=1.0, groups=2):
    """Effective sample per weighted group so a true difference `delta` is detected at the Holm-conservative level.
    sigma: assumed outcome spread (ATR units); design_effect: assumed inflation from dependence. Interaction (groups=4)
    has four cell variances, so twice the two-group variance."""
    z = _z(1 - alpha / 2) + _z(power)
    return 2 * (groups / 2) * (z * sigma / delta) ** 2 * design_effect


def half_width_target_n(delta, sigma, design_effect=1.0, groups=2):
    """Effective sample per group for a 95% interval whose half-width is no larger than `delta`."""
    return 2 * (groups / 2) * (1.959964 * sigma / delta) ** 2 * design_effect


# ------------------------------------------------------------------ covariate sets (cutoff-available characteristics only)
def _log(v):
    return np.log(np.maximum(np.asarray(v, float), 1e-9))


def _col(rows, key):
    return np.array([o[key] for o in rows], float)


def model_matrix(rows, frame, level, zone_covariate=True):
    """Covariates for the weight model. Level 'B' = candle geometry + historical and market context (no confirmation
    delay); 'C' = B plus confirmation delay (15m) or the reference-to-return timing (daily: departure size and age)."""
    lr = _log(_col(rows, "range_atr"))
    cols = [lr, lr ** 2, _col(rows, "body_share"), _col(rows, "direction"), _log(_col(rows, "atr_pct")),
            np.clip(_col(rows, "prior_move_atr"), -5, 5), _log(_col(rows, "liquidity")), _log(_col(rows, "history_days"))]
    quarter = np.array([o["quarter"][-1] for o in rows])
    cols += [(quarter == q).astype(float) for q in "234"]
    if frame == "intraday":
        slot = np.minimum(_col(rows, "slot") // 6, 3)
        cols += [_col(rows, "market_from_open") * 100] + [(slot == k).astype(float) for k in (1, 2, 3)]
        cols.append(np.array([bool(o["wick_below"]) for o in rows], float))
        if zone_covariate:
            cols.append(np.array([bool(o["at_zone"]) for o in rows], float))
        if level == "C":
            d = _col(rows, "delay")
            cols += [(d == 2).astype(float), (d == 3).astype(float), ((d >= 4) & (d <= 6)).astype(float), (d >= 7).astype(float), _log(d)]
    else:
        cols += [_col(rows, "market_prior_10") * 100]
        if level == "C":
            cols += [_col(rows, "departure_pct"), _log(1 + _col(rows, "age"))]
    return with_intercept(np.column_stack(cols))


def balance_columns(rows, frame):
    """Extended set used to judge balance, including terms the weight model does not contain (checks beyond the
    fitted means) and confirmation delay whether or not it was adjusted for."""
    lr = _log(_col(rows, "range_atr"))
    body = _col(rows, "body_share")
    cols = {"log range / ATR": lr, "log range squared": lr ** 2, "range x body": lr * body, "body share": body,
            "direction": _col(rows, "direction"), "log ATR %": _log(_col(rows, "atr_pct")),
            "prior move / ATR": np.clip(_col(rows, "prior_move_atr"), -5, 5), "log liquidity": _log(_col(rows, "liquidity")),
            "log prior daily candles": _log(_col(rows, "history_days")),
            "quarter 2": np.array([o["quarter"].endswith("2") for o in rows], float),
            "quarter 3": np.array([o["quarter"].endswith("3") for o in rows], float),
            "quarter 4": np.array([o["quarter"].endswith("4") for o in rows], float)}
    if frame == "intraday":
        slot, d = _col(rows, "slot"), _col(rows, "delay")
        cols.update({"time slot": slot, "slot 1-5": (slot <= 5).astype(float), "slot 18+": (slot >= 18).astype(float),
                     "SPY open to confirmation": _col(rows, "market_from_open") * 100, "at zone (Z0)": np.array([bool(o["at_zone"]) for o in rows], float),
                     "confirmation delay": d, "delay 1": (d == 1).astype(float), "delay 4+": (d >= 4).astype(float),
                     "wick below before confirm": np.array([bool(o["wick_below"]) for o in rows], float)})
    else:
        cols.update({"SPY prior 10 days": _col(rows, "market_prior_10") * 100, "departure size": _col(rows, "departure_pct"),
                     "age": _col(rows, "age"), "log age": _log(1 + _col(rows, "age")),
                     "closed below on return": np.array([bool(o["closed_below_on_return"]) for o in rows], float)})
    return cols


# ------------------------------------------------------------------ amendment A1 verdict rules
MIN_EFFECT = {"H1": 0.05, "H2": 0.05, "H3": 0.15}          # unchanged from the frozen specification (ATR units)


def holm_adjust(p_values):
    """Holm step-down adjusted p-values for the three hypotheses (same order as input)."""
    order = sorted(range(len(p_values)), key=lambda i: p_values[i])
    out, running = [0.0] * len(p_values), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[i]))
        out[i] = running
    return out


def verdict_a1(name, estimate, se, adjusted_p, precise, high_only_estimate=None, robust=True):
    """Final verdict for one hypothesis. `se` is the largest of the cgm, session and stock standard errors.
    precise: the predefined precision requirement was met before outcomes were seen.
    The wording keeps lack of meaningful effect (needs precision) apart from lack of precision."""
    delta = MIN_EFFECT[name]
    half = _z(1 - 0.05 / 6) * se                                  # Holm-conservative 98.33% interval
    low, high = estimate - half, estimate + half
    if not precise:
        return "INSUFFICIENT PRECISION (design requirement not met; says nothing about the effect)"
    if low > -delta and high < delta:
        if adjusted_p < 0.05 and (low > 0 or high < 0):
            return "DIFFERENCE BELOW MEANINGFUL SIZE (precisely estimated, smaller than the smallest meaningful effect)"
        return "NO MEANINGFUL DIFFERENCE DETECTED (whole 98.33% interval within the smallest meaningful effect)"
    if adjusted_p < 0.05 and abs(estimate) >= delta and (low > 0 or high < 0):
        if high_only_estimate is not None and (np.sign(high_only_estimate) != np.sign(estimate) or abs(high_only_estimate - estimate) > delta):
            return "SENSITIVE TO REFERENCE ATTRIBUTION (not supported)"
        return "SUPPORTED IN THIS SAMPLE (observational association)" if robust else "NOT ROBUST"
    return "INCONCLUSIVE (precision met, interval spans both zero and a meaningful size)"


# ------------------------------------------------------------------ one-pass inference for several outcome vectors
def infer_many(X, ys, g, clusters_a, clusters_b, weight_fn, n=1000, seed=20261209, alphas=(0.05, 0.05 / 3), workers=1):
    """As `infer` for kind 'binary', but returns results for every outcome vector in `ys` (name -> array) from the same
    resamples, so capped and uncapped (or basis-point) outcomes share one set of refitted weights. weight_fn(freq) returns
    the weights for a resample (freq None = the sample itself); it must not look at any outcome. Resample r uses
    default_rng([seed, r]), so results do not depend on the number of workers."""
    g = np.asarray(g)
    a, na = _codes(clusters_a)
    b, nb = _codes(clusters_b)
    ab, nab = _codes(list(zip(clusters_a, clusters_b)))
    names = list(ys)
    Y = np.column_stack([np.asarray(ys[k], float) for k in names])

    def est(freq):
        w = weight_fn(freq)
        ww = w if freq is None else w * freq
        up, dn = g == 1, g == 0
        return (ww[up] @ Y[up]) / ww[up].sum() - (ww[dn] @ Y[dn]) / ww[dn].sum()

    schemes = ("session", "stock", "cell", "pigeonhole")
    def one(r):
        rng = np.random.default_rng([seed, r])
        return np.array([est(resample_multiplicity(a, na, rng)), est(resample_multiplicity(b, nb, rng)),
                         est(resample_multiplicity(ab, nab, rng)),
                         est(resample_multiplicity(a, na, rng) * resample_multiplicity(b, nb, rng))])
    point = est(None)
    if workers > 1:
        import multiprocessing as mp
        global _WORK
        _WORK = one
        with mp.get_context("fork").Pool(workers) as pool:
            draws = np.array(pool.map(_run_one, range(n), chunksize=max(1, n // (workers * 8))))
    else:
        draws = np.array([one(r) for r in range(n)])
    out = {}
    for j, name in enumerate(names):
        res = {"estimate": float(point[j]), "clusters": {"a": na, "b": nb, "cells": nab}, "resamples": n, "schemes": {}}
        for k, sch in enumerate(schemes):
            d = draws[:, k, j]
            d = d[np.isfinite(d)]
            res["schemes"][sch] = {"se": float(d.std(ddof=1)),
                                   "p": float(max(2 * min((d <= 0).mean(), (d >= 0).mean()), 1 / (len(d) + 1))),
                                   **{f"ci{int(round(100 * (1 - al), 2) * 100)}": [float(np.quantile(d, al / 2)), float(np.quantile(d, 1 - al / 2))] for al in alphas}}
        va, vb, vab = (res["schemes"][k]["se"] ** 2 for k in ("session", "stock", "cell"))
        cgm = math.sqrt(max(va + vb - vab, max(va, vb)))
        final = max(cgm, res["schemes"]["session"]["se"], res["schemes"]["stock"]["se"])
        res["schemes"]["cgm"] = {"se": cgm}
        res["final_se"] = final
        res["combined_variance"] = {"session": va, "stock": vb, "cell": vab, "combination": va + vb - vab}
        res["p_final"] = float(math.erfc(abs(point[j]) / final / math.sqrt(2))) if final else 0.0
        for al in alphas:
            z = _z(1 - al / 2)
            res[f"ci{int(round(100 * (1 - al), 2) * 100)}_final"] = [float(point[j] - z * final), float(point[j] + z * final)]
        out[name] = res
    return out


_WORK = None


def _run_one(r):
    return _WORK(r)
