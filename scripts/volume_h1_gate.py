#!/usr/bin/env python3
"""Pre-outcome gate for the authorised H1 study (D-136): what the overlap-weighted estimator retains, how much weight
sits outside the comparability range, and the same diagnostics if those observations were removed. Blind rows only;
no outcome is read. Prints counts, weights and balance."""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import acquire_volume_study as A  # noqa: E402
from core import volume_study_overlap as O  # noqa: E402

rows = pickle.loads((A.OUT / "blind_events_2021.pkl").read_bytes())["intraday"]
assert not any("outcome" in r for r in rows[:1000])
g = np.array([r["status"] == "HIGH" for r in rows]).astype(int)


def balance_max(rows_, g_, w_):
    cols = O.balance_columns(rows_, "intraday")
    vals = [abs(O.weighted_smd(v, g_, w_, O.pooled_sd(v, g_))) for v in cols.values()]
    return max(vals), sum(x > 0.10 for x in vals), sum(x > 0.20 for x in vals)


out = {}
X = O.model_matrix(rows, "intraday", "C", zone_covariate=True)
w, e = O.overlap_weights(X, g, "binary")
inside, bounds = O.support(e, g)
out["bounds"] = bounds
for name, k in (("high", 1), ("ordinary", 0)):
    m = g == k
    total = w[m].sum()
    out[name] = {"n": int(m.sum()), "comparable_n": int((inside & m).sum()), "outside_n": int((~inside & m).sum()),
                 "ess_all": O.kish(w[m]), "ess_comparable_only_weights": O.kish(w[inside & m]),
                 "weight_mass_outside_range": float(w[~inside & m].sum() / total),
                 "weight_mass_inside_range": float(w[inside & m].sum() / total),
                 "median_weight_outside_over_inside": float(np.median(w[~inside & m]) / np.median(w[inside & m])) if (~inside & m).any() else None,
                 "max_weight_share": float(w[m].max() / total)}
out["primary_all_observations"] = dict(zip(("max_smd", "above_0.10", "above_0.20"), balance_max(rows, g, w)))
# Same diagnostics if observations outside the range were removed and weights refitted (alternative reading, NOT the estimator)
keep = inside
sub = [r for r, k in zip(rows, keep) if k]
gs = g[keep]
Xs = O.model_matrix(sub, "intraday", "C", zone_covariate=True)
ws, es = O.overlap_weights(Xs, gs, "binary")
ins2, b2 = O.support(es, gs)
res = {"high_events": int(gs.sum()), "ordinary_events": int((1 - gs).sum()),
       "ess_high": O.kish(ws[gs == 1]), "ess_ordinary": O.kish(ws[gs == 0]),
       "top1pct_ordinary_weight": O.concentration(ws[gs == 0])["top1pct_share"],
       "balance": dict(zip(("max_smd", "above_0.10", "above_0.20"), balance_max(sub, gs, ws))),
       "second_round_high_outside_range": int((~ins2 & (gs == 1)).sum())}
for sigma, deff in ((0.4, 1.0), (0.4, 2.0), (0.4, 4.0)):
    res[f"mde_sigma{sigma}_deff{deff}"] = float(3.2287 * sigma * np.sqrt(deff * (1 / res["ess_high"] + 1 / res["ess_ordinary"])))
out["restricted_alternative"] = res
full = {"ess_high": out["high"]["ess_all"], "ess_ordinary": out["ordinary"]["ess_all"]}
out["primary_mde_deff2"] = float(3.2287 * 0.4 * np.sqrt(2 * (1 / full["ess_high"] + 1 / full["ess_ordinary"])))
print(json.dumps(out, indent=1))
(A.OUT / "h1_gate.json").write_text(json.dumps(out, indent=1))
