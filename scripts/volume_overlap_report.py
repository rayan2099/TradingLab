#!/usr/bin/env python3
"""Build docs/VOLUME_OVERLAP_FEASIBILITY_2021_2026-12-09.md from the private overlap JSON and the synthetic validation
(D-135). Counts and balance only; the report carries no ticker and no outcome."""
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
r = json.load(open(pathlib.Path.home() / "TradingLab_Data/volume_study/overlap_2021.json"))
v = json.load(open(ROOT / "registries/volume_inference_validation.json"))
pct = lambda x: f"{100 * x:.0f}%"
f2 = lambda x: f"{x:.2f}"
f3 = lambda x: f"{x:.3f}"
lines = lambda items: "\n".join(items)


def mde(ess, sigma=0.4, deff=2.0):
    return 3.2287 * sigma * math.sqrt(deff * sum(1 / e for e in ess))


def row(name, d):
    A, B, C = d["A"]["balance"], d["B"]["balance"], d["C"]["balance"]
    g, s = d["C"]["groups"], d["C"]["support"]
    return (f"| {name} | {d['events']:,} | {f2(A['max_abs'])} ({A['above_0_20']}) | {f2(B['max_abs'])} ({B['above_0_20']}) | "
            f"{f3(C['max_abs'])} ({C['above_0_20']}) | {g['high']['ess']:,.0f} | {g['ordinary']['ess']:,.0f} | {pct(s['high_on_support'])} | "
            f"{g['ordinary']['top1pct_share'] * 100:.0f}% | {g['high']['effective_sessions']:.0f} / {g['high']['effective_stocks']:.0f} |")


def smd_table(d, cols):
    out = ["| Covariate | Unadjusted | B (no delay) | C (full) |", "|---|---|---|---|"]
    for c in cols:
        out.append(f"| {c} | {f2(d['A']['balance']['smd'][c]['after'])} | {f2(d['B']['balance']['smd'][c]['after'])} | {f2(d['C']['balance']['smd'][c]['after'])} |")
    return "\n".join(out)


def q(x):
    return f"{x[1]:.2f} ({x[0]:.2f} to {x[2]:.2f})"


orig1, orig3 = r["H1_original_matching"], r["H3_original_matching"]
bal_rows = [row("H1 any-high", r["H1"]), row("H1 high-only", r["H1_high_only"]), row("H1 mixed", r["H1_mixed_only"]),
            row("H3 any-high", r["H3"]), row("H3 high-only", r["H3_high_only"]), row("H3 mixed", r["H3_mixed_only"])]
h1cols = ["log range / ATR", "body share", "log ATR %", "prior move / ATR", "SPY open to confirmation", "log liquidity", "time slot",
          "at zone (Z0)", "confirmation delay", "delay 1", "delay 4+", "wick below before confirm", "range x body", "log prior daily candles"]
h3cols = ["log range / ATR", "body share", "log ATR %", "prior move / ATR", "SPY prior 10 days", "log liquidity", "departure size", "age",
          "log age", "closed below on return", "range x body", "log prior daily candles"]
c1, c3 = r["H1"]["C"], r["H3"]["C"]
o1, n1, o3, n3 = c1["off_support_high"], c1["on_support_high"], c3["off_support_high"], c3["on_support_high"]
z = r["zones"]
ztab = ["| Definition | Coverage high / ordinary | Zones hit per covered event (high / ord.) | Median zone width, ATR (high / ord.) | Overlap density (high / ord.) | Median zone age, sessions (high / ord.) | Prior visits 0 / 1 / 2+ (ordinary) | Ordinary events changed vs Z0 |",
        "|---|---|---|---|---|---|---|---|"]
for k in ("Z0", "Z1", "Z2", "Z3"):
    h, o = z[k]["HIGH"], z[k]["ORDINARY"]
    ztab.append(f"| {k} | {pct(h['coverage'])} / {pct(o['coverage'])} | {f2(h['zones_hit_per_covered_event'])} / {f2(o['zones_hit_per_covered_event'])} | "
                f"{f2(h['median_width_atr'])} / {f2(o['median_width_atr'])} | {f2(h['overlap_density_mean'])} / {f2(o['overlap_density_mean'])} | "
                f"{h['age_quartiles'][1]:.0f} / {o['age_quartiles'][1]:.0f} | {' / '.join(pct(x) for x in o['prior_visits_0_1_2plus'])} | "
                f"{o['flipped_vs_Z0_in']} in, {o['flipped_vs_Z0_out']:,} out |")
cell_tab = ["| Definition | High at zone | High outside | Ordinary at zone | Ordinary outside | HIGH_ONLY at / outside | MIXED: both refs at zone / neither / discordant |",
            "|---|---|---|---|---|---|---|"]
for k in ("Z0", "Z1", "Z2", "Z3"):
    c, m, ho = z[k]["h2_cells"], z[k]["mixed_events"], z[k]["high_only_cells"]
    cell_tab.append(f"| {k} | {c['HIGH at zone']:,} | {c['HIGH outside']:,} | {c['ORDINARY at zone']:,} | {c['ORDINARY outside']:,} | "
                    f"{ho['at zone']} / {ho['outside']} | {m['high_and_ordinary_refs_both_at_zone']} / {m['neither']} / {m['discordant']} |")
types = z["Z0"]["ORDINARY"]["types"]
dep = r["dependence"]
H2c, H2g, H2b = r["H2_cells_Z0"], r["H2_generalised_overlap_benchmark"], r["H2_cells_Z0_modelB"]
cells_tab = ["| Cell | Events | Effective n (common population) | Effective sessions | Effective stocks | Top 1% weight share |", "|---|---|---|---|---|---|"]
for n, c in H2c["cells"].items():
    cells_tab.append(f"| {n} | {H2c['counts'][n]:,} | {c['ess']:,.0f} | {c['effective_sessions']:.0f} | {c['effective_stocks']:.0f} | {c['top1pct_share'] * 100:.0f}% |")
strat = r["H2_strata_Z0"]
st_tab = ["| Stratum | High events | Max difference A / B / C | Effective n high / ordinary (C) | High events with comparable ordinary |", "|---|---|---|---|---|"]
for n, d in strat.items():
    st_tab.append(f"| {n} | {d['events']:,} | {f2(d['A']['balance']['max_abs'])} / {f2(d['B']['balance']['max_abs'])} / {f3(d['C']['balance']['max_abs'])} | "
                  f"{d['C']['groups']['high']['ess']:,.0f} / {d['C']['groups']['ordinary']['ess']:,.0f} | {pct(d['C']['support']['high_on_support'])} |")
shift = r["H2_stratum_population_shift"]
prec = r["precision"]
prec_tab = ["| Hypothesis | Smallest meaningful effect | Effective n per weighted group | Assumed outcome spread | Minimum detectable effect at design effect 1 / 2 / 4 | Meets requirement at design effect 2 |",
            "|---|---|---|---|---|---|"]
for h, sig in (("H1", 0.4), ("H2", 0.4), ("H3", 1.5)):
    p = prec[h]
    gg = [x for x in p["grid"] if x["sigma"] == sig]
    ess = {"H1": f"{c1['groups']['high']['ess']:,.0f} / {c1['groups']['ordinary']['ess']:,.0f}",
           "H2": " / ".join(f"{c['ess']:,.0f}" for c in H2c["cells"].values()),
           "H3": f"{c3['groups']['high']['ess']:,.0f} / {c3['groups']['ordinary']['ess']:,.0f}"}[h]
    prec_tab.append(f"| {h} | {p['delta']} | {ess} | {sig} | {' / '.join(f2(x['minimum_detectable']) for x in gg)} | {'yes' if gg[1]['meets_delta'] else 'no'} |")
ho1, ho3 = r["H1_high_only"]["C"]["groups"], r["H3_high_only"]["C"]["groups"]
mde_ho1 = mde([ho1["high"]["ess"], ho1["ordinary"]["ess"]])
mde_ho3 = mde([ho3["high"]["ess"], ho3["ordinary"]["ess"]], 1.5)
vt = ["| Design | Events | Scheme | 95% interval covers truth | Mean width | Rejects zero |", "|---|---|---|---|---|---|"]
names = {"H1": "H1-like, weights refitted", "H1_weights_fixed": "H1-like, weights held fixed",
         "H1S": "H1-like stress (equal session and stock variance)", "H2": "H2-like interaction (common-population weights)",
         "H3": "H3-like (blocks, AR(1), 5-day windows)", "H3_weights_fixed": "H3-like, weights held fixed"}
for k, nm in names.items():
    x = v[k]
    for s in ("session", "stock", "cell", "pigeonhole", "wider_of_two", "cgm"):
        y = x["schemes"][s]
        vt.append(f"| {nm} | {x['mean_events']:.0f} | {s} | {y['coverage_95'] * 100:.1f}% | {y['mean_width']:.2f} | {y['rejects_zero'] * 100:.0f}% |")
        nm = ""
cover = [v[k]["schemes"][s]["coverage_95"] for k in names for s in ("session", "stock", "cell")]
doc = f"""---
tags: [tradinglab, research, volume, overlap-weighting, outcome-blind]
date: 2026-12-09
status: OUTCOME-BLIND diagnostics on the 2021 development partition; no return, excursion or outcome computed; 2022 and 2023 not read; $0.00
---
# Volume study: overlap-weighting feasibility, zone diagnostics and inference validation (`D-135`)

Amendment: [[VOLUME_STATISTICAL_AMENDMENT_A1_2026-12-09]]. Original design and its failed feasibility: [[VOLUME_FEASIBILITY_2021_2026-12-09]] (unchanged). Code: `core/volume_study_overlap.py`, `scripts/volume_overlap_2021.py`, `scripts/volume_inference_validation.py`, `scripts/volume_overlap_report.py`. Event counts reproduce the earlier report exactly ({'yes' if r['counts_identical_to_D134'] else 'NO'}).

## Bottom line
- **H1 can proceed to outcome authorization on this design; H2 and H3 cannot.** This is about design adequacy only. No effect has been looked at.
- **Balance is solved, overlap is not.** With confirmation delay in the model (comparison C) every one of {c1['balance']['covariates']} covariates is within {f3(c1['balance']['max_abs'])} standardised difference for H1 (target 0.10). Without delay (B) delay stays at {f2(r['H1']['B']['balance']['max_abs'])}. The original matching left {orig1['above_0_10']} covariates above 0.10 and one at {f2(orig1['max_abs'])}.
- **Coverage is the cost:** only {pct(c1['support']['high_on_support'])} of H1 high-volume events and {pct(c3['support']['high_on_support'])} of H3 have comparable ordinary candles ({pct(strat['buyer zone']['C']['support']['high_on_support'])} at zones and {pct(strat['outside zones']['C']['support']['high_on_support'])} outside for H2). The estimand is the difference in the overlap population, not in all high-volume candles. The rest are the largest candles with the longest delays (section 4).
- **Precision:** H1 meets the proposed requirement under planning assumptions; H2 (minimum detectable about 0.10 against 0.05) and H3 (about 0.27 against 0.15) do not. Reaching them needs more events, not a looser rule.
- **Zone location:** the {pct(z['Z0']['ORDINARY']['coverage'])} coverage is not an artefact of the range definition. Z1 to Z3 change little and the ordinary rate stays above 50%. Zones are wide (median {f2(z['Z0']['ORDINARY']['median_width_atr'])} ATR, about ten candle ranges) and stacked ({f2(z['Z0']['ORDINARY']['zones_hit_per_covered_event'])} zones per covered event).
- **Inference:** validated on synthetic data with known truth (section 11). One-way intervals undercover ({min(cover) * 100:.0f}% to {max(cover) * 100:.0f}%), an independent two-way bootstrap is far too wide, and the combination of session, stock and cell variances with weights refitted reaches 95% to 97%.

## 1. Preserved
Original frozen specification, matching implementation, D-134 counts and feasibility are untouched. The original matched comparison is kept as a benchmark (section 5). Hypotheses, definitions, smallest meaningful effects (0.05, 0.05, 0.15), Holm correction, partitions and adequacy thresholds are unchanged. The new run adds zone-variant fields to blind rows; it does not change which events exist.

## 2. Overlap and balance by comparison
A = unadjusted. B = candle geometry and historical and market context, no confirmation delay. C = B plus confirmation delay (H3: plus departure size and age of the reference). Standardised differences use the pooled unweighted spread of the two groups, the same for all methods. Values are the largest absolute difference across {c1['balance']['covariates']} covariates (H3 {c3['balance']['covariates']}), including terms the weight model does not contain; the number above 0.20 is in brackets. Effective n is Kish's (sum w)^2 / sum w^2.

| Comparison | High events | A max (above 0.20) | B max | C max | Effective n high | Effective n ordinary | High events with comparable ordinary | Top 1% share of ordinary weight | Effective sessions / stocks, high |
|---|---|---|---|---|---|---|---|---|---|
{lines(bal_rows)}

**H1 balance detail (largest weighted difference)**

{smd_table(r['H1'], h1cols)}

Delay is the covariate that matters: high-volume candles confirm later (unadjusted 0.79), mixed events later still. It is a post-reference timing variable, so A and B ignore it by design; C is the intended primary.

**H3 balance detail**

{smd_table(r['H3'], h3cols)}

## 3. Weight distribution and concentration
Overlap weights give high events weight 1 - e and ordinary events weight e, so the ordinary candles that resemble volume candles carry the comparison. Under C for H1, {c1['groups']['ordinary']['ess']:,.0f} effective ordinary candles stand in for {r['H1']['ordinary']:,}; the top 1% of ordinary candles hold {c1['groups']['ordinary']['top1pct_share'] * 100:.0f}% of their weight and the largest single weight is {c1['groups']['ordinary']['max_share'] * 100:.2f}%. High events: {c1['groups']['high']['ess']:,.0f} effective of {r['H1']['events']:,}. H3: ordinary {c3['groups']['ordinary']['ess']:,.0f} effective of {r['H3']['ordinary']:,}, top 1% hold {c3['groups']['ordinary']['top1pct_share'] * 100:.0f}%, largest single weight {c3['groups']['ordinary']['max_share'] * 100:.2f}%. Effective sessions and stocks under C: H1 {c1['groups']['high']['effective_sessions']:.0f} sessions and {c1['groups']['high']['effective_stocks']:.0f} stocks (high), {c1['groups']['ordinary']['effective_sessions']:.0f} and {c1['groups']['ordinary']['effective_stocks']:.0f} (ordinary); H3 {c3['groups']['high']['effective_sessions']:.0f} sessions and {c3['groups']['high']['effective_stocks']:.0f} stocks (high).

## 4. Coverage of the original high-volume population and who is left out
Predefined rule: a high event is comparable if its fitted probability lies inside the 0.5% to 99.5% range of the ordinary events' probabilities. H1 under C: {pct(c1['support']['high_on_support'])} comparable ({c1['support']['n_high_off_support']:,} not). Medians with quartiles:

| Characteristic | Not comparable (H1, n = {o1['n']:,}) | Comparable (H1, n = {n1['n']:,}) | Not comparable (H3, n = {o3['n']}) | Comparable (H3, n = {n3['n']}) |
|---|---|---|---|---|
| Range / ATR | {q(o1['range_atr'])} | {q(n1['range_atr'])} | {q(o3['range_atr'])} | {q(n3['range_atr'])} |
| Confirmation delay | {q(o1['delay'])} | {q(n1['delay'])} | n/a | n/a |
| Prior move / ATR | {q(o1['prior_move_atr'])} | {q(n1['prior_move_atr'])} | {q(o3['prior_move_atr'])} | {q(n3['prior_move_atr'])} |
| Liquidity, median dollars | {o1['liquidity'][1] / 1e6:.0f}M | {n1['liquidity'][1] / 1e6:.0f}M | {o3['liquidity'][1] / 1e6:.0f}M | {n3['liquidity'][1] / 1e6:.0f}M |

They are the biggest candles after the largest prior runs, with the longest delays and the most liquid names. Any result applies to volume candles of ordinary-to-large size, not to the extremes, and results must say so.

## 5. Original matching as a benchmark
Same covariates and scale. Matching used {orig1['high_events_used']:,} of {r['H1']['events']:,} H1 events and {orig3['high_events_used']:,} of {r['H3']['events']:,} H3 events (effective controls {orig1['ess_controls']:,.0f} and {orig3['ess_controls']:,.0f}).

| | Max difference | Covariates above 0.10 | Above 0.20 | High events used (effective n) |
|---|---|---|---|---|
| H1 original matching | {f2(orig1['max_abs'])} | {orig1['above_0_10']} | {orig1['above_0_20']} | {orig1['high_events_used']:,} |
| H1 overlap weighting C | {f3(c1['balance']['max_abs'])} | {c1['balance']['above_0_10']} | {c1['balance']['above_0_20']} | {c1['groups']['high']['ess']:,.0f} |
| H3 original matching | {f2(orig3['max_abs'])} | {orig3['above_0_10']} | {orig3['above_0_20']} | {orig3['high_events_used']:,} |
| H3 overlap weighting C | {f3(c3['balance']['max_abs'])} | {c3['balance']['above_0_10']} | {c3['balance']['above_0_20']} | {c3['groups']['high']['ess']:,.0f} |

## 6. H2: common population across zone strata
Two problems appeared. (a) Generalised overlap weights across the four volume-by-zone cells do **not** balance: largest difference {f2(H2g['max_abs'])}, {H2g['above_0_20']} covariates above 0.20. Kept as a failed benchmark. (b) The two zone strata have different overlap populations: in standardised units buyer-zone candles follow stronger prior moves (shift {f2(shift['prior move'])}), have a different direction mix ({f2(shift['direction'])}) and confirm earlier ({f2(shift['log delay'])} on log delay).

Candidate: overlap weights within each stratum, then each of the four cells is tilted (entropy balancing) to one common covariate mean, the average of the two strata's populations. All four cells then share the same weighted covariate means; the interaction compares groups with the same covariate profile. Largest difference across the extended set: **{f3(H2c['max_abs'])}**. Without delay (B) the same procedure leaves {f2(H2b['max_abs'])}.

{lines(cells_tab)}

Within-stratum adequacy (binary overlap weights; zone is the stratum):

{lines(st_tab)}

The effective n of the two high cells (about 900 each) limits H2: the interaction has four cell variances, so its minimum detectable size is about twice that of a single contrast. Under the diagnostic zone definitions the high-cell effective n is Z2 {r['H2_cells_by_zone_variant']['Z2']['ess']['high outside']:,.0f} / {r['H2_cells_by_zone_variant']['Z2']['ess']['high at zone']:,.0f} and Z3 {r['H2_cells_by_zone_variant']['Z3']['ess']['high outside']:,.0f} / {r['H2_cells_by_zone_variant']['Z3']['ess']['high at zone']:,.0f} (outside / at zone), balance unchanged. The calibration is a candidate method; its inference was validated only through the generic resampling scheme (section 11), and H2 outcome analysis stays blocked.

## 7. Buyer-zone diagnostics (diagnostic only; Z0 stays the definition)
Z0 = defined-range overlap (frozen). Z1 = raw candle range overlaps. Z2 = raw low inside the zone. Z3 = close inside the zone. Overlap density = share of the candle range inside the zone (1.00 by construction for Z2 and Z3).

{lines(ztab)}

Zone types (ordinary events, Z0): {', '.join(f"{k.replace('_', ' ')} {pct(x)}" for k, x in types.items())}; high-volume events have the same mix. Cells and per-reference relationship by definition:

{lines(cell_tab)}

Readings, with no proposal. (1) Z1 differs from Z0 for {z['Z1']['ORDINARY']['flipped_vs_Z0_out']} ordinary events: candle gaps are rare. (2) Requiring the low (Z2) or close (Z3) inside the zone removes {z['Z2']['ORDINARY']['flipped_vs_Z0_out']:,} and {z['Z3']['ORDINARY']['flipped_vs_Z0_out']:,} ordinary events; coverage becomes {pct(z['Z2']['ORDINARY']['coverage'])} and {pct(z['Z3']['ORDINARY']['coverage'])} for ordinary and {pct(z['Z2']['HIGH']['coverage'])} and {pct(z['Z3']['HIGH']['coverage'])} for high-volume events. The ordinary rate stays above half under every definition. (3) The cause is the zones, not the candle: they are about {f2(z['Z0']['ORDINARY']['median_width_atr'])} ATR wide against a candle range near 0.12 ATR, about {f2(z['Z0']['ORDINARY']['zones_hit_per_covered_event'])} overlap each covered candle, and {pct(1 - z['Z0']['HIGH']['prior_visits_0_1_2plus'][0])} to {pct(1 - z['Z0']['ORDINARY']['prior_visits_0_1_2plus'][0])} have been visited before. (4) Location barely separates the groups ({pct(z['Z0']['HIGH']['coverage'])} against {pct(z['Z0']['ORDINARY']['coverage'])}), so an H2 interaction would rest on a weak classifier. Per-reference zone status is kept; mixed events whose references disagree on location number {z['Z0']['mixed_events']['discordant']} at Z0, so combining references is not what blurs location.

## 8. Mixed-reference events
Counts: HIGH_ONLY 1,305, MIXED 1,622, ORDINARY_ONLY 180,727 (H3: 520, 738, 5,504). Independent comparisons under C:

| Group | High events | Max difference | Effective n high | High events with comparable ordinary | Minimum detectable (planning, design effect 2) |
|---|---|---|---|---|---|
| H1 high-only | {r['H1_high_only']['events']:,} | {f3(r['H1_high_only']['C']['balance']['max_abs'])} | {ho1['high']['ess']:,.0f} | {pct(r['H1_high_only']['C']['support']['high_on_support'])} | {f3(mde_ho1)} |
| H1 mixed | {r['H1_mixed_only']['events']:,} | {f3(r['H1_mixed_only']['C']['balance']['max_abs'])} | {r['H1_mixed_only']['C']['groups']['high']['ess']:,.0f} | {pct(r['H1_mixed_only']['C']['support']['high_on_support'])} | n/a |
| H3 high-only | {r['H3_high_only']['events']:,} | {f3(r['H3_high_only']['C']['balance']['max_abs'])} | {ho3['high']['ess']:,.0f} | {pct(r['H3_high_only']['C']['support']['high_on_support'])} | {f3(mde_ho3)} |
| H3 mixed | {r['H3_mixed_only']['events']:,} | {f3(r['H3_mixed_only']['C']['balance']['max_abs'])} | {r['H3_mixed_only']['C']['groups']['high']['ess']:,.0f} | {pct(r['H3_mixed_only']['C']['support']['high_on_support'])} | n/a |

Mixed events behave differently: they confirm later (unadjusted delay difference {f2(r['H1_mixed_only']['A']['balance']['smd']['confirmation delay']['before'])} against {f2(r['H1_high_only']['A']['balance']['smd']['confirmation delay']['before'])} for high-only) and only about half have a comparable ordinary candle. Any-high results blend two populations. The high-only analysis is a required predefined sensitivity; its precision is marginal for H1 (minimum detectable {f3(mde_ho1)} against 0.05). If any-high and high-only estimates differ by more than the smallest meaningful effect, the verdict is reported as sensitive to attribution and cannot be SUPPORTED.

## 9. Dependence and overlapping windows (counts only)
- **H1/H2:** {dep['intraday_HIGH']['with_other_event_window_overlapping_same_stock_session']:,} of {dep['intraday_HIGH']['events']:,} high events ({pct(dep['intraday_HIGH']['with_other_event_window_overlapping_same_stock_session'] / dep['intraday_HIGH']['events'])}) share a stock-session with another event whose 60-minute window overlaps; they sit in {dep['intraday_HIGH']['stock_sessions']:,} stock-sessions. Ordinary: {pct(dep['intraday_ORDINARY']['with_other_event_window_overlapping_same_stock_session'] / dep['intraday_ORDINARY']['events'])}. Effective sessions {dep['intraday_HIGH']['kish_sessions']:.0f} of 251, effective stocks {dep['intraday_HIGH']['kish_stocks']:.0f} of 349; no session holds more than {dep['intraday_HIGH']['max_share_one_session'] * 100:.1f}% and no stock more than {dep['intraday_HIGH']['max_share_one_stock'] * 100:.1f}% of high events.
- **H3:** {pct(dep['daily_HIGH']['share_overlapping'])} of high events and {pct(dep['daily_ORDINARY']['share_overlapping'])} of ordinary events have another event on the same stock whose five-day window overlaps (median gap between same-stock events {dep['daily_HIGH']['median_gap_between_same_stock_events']:.0f} sessions). They fall into {dep['daily_HIGH']['blocks']} ten-session blocks (effective {dep['daily_HIGH']['kish_blocks']:.0f}) and {dep['daily_HIGH']['kish_stocks']:.0f} effective stocks. A year gives about 25 time blocks, so serial dependence cannot be averaged away.

## 10. Precision requirement and what each hypothesis has
Proposed, predefined from assumptions and the smallest meaningful effects (never observed outcomes). A hypothesis is adequately precise only if: (i) the effect detectable at the Holm level (alpha 0.0167, power 0.80) is no larger than its smallest meaningful effect, using the weighted effective n, an assumed outcome spread and a design effect of 2; (ii) effective n per weighted group is at least the n required under those assumptions; (iii) balance is below 0.10, and any value above 0.20 is justified before authorization; (iv) the original thresholds for sessions, stocks and cell sizes still hold; (v) coverage of the high-volume population is reported with every result. Planning spreads are derived without data: a daily standard deviation of about ATR / 1.6, scaled to 60 minutes (square root of 60/390) and allowed 1.5 times that after confirmation, gives about 0.4 ATR; the five-day equivalent is about 1.5 ATR. These are assumptions for you to confirm; the full grid (0.2 to 0.8 and 0.75 to 2.5) is in the private JSON.

{lines(prec_tab)}

H1 passes at design effect 2 and fails at 4 (minimum detectable 0.056). H2 needs about four times the effective n in its high cells. H3 would need about 2,100 effective events per group at design effect 1 and 4,200 at 2, against {c3['groups']['high']['ess']:,.0f} effective high events; a second year would not close that gap alone.

## 11. Inference validation on synthetic data (known truth, 240 replications each, 200 resamples)
Designs carry two dependence structures at once, a component shared within stock-session (overlapping windows), event density varying by session, repeated use of comparison units through the weights, and weights estimated from the data. Truth: 0.30 (H1-like), 0.25 interaction (H2-like), 0.15 (H3-like with an AR(1) market shock and five-day overlapping windows). All estimators are unbiased in these designs (bias 0.00 to 0.01). Monte Carlo error on a coverage figure is about 1.5 points.

{lines(vt)}

Findings. (1) Resampling only sessions, only stocks or only stock-session cells undercovers ({min(cover) * 100:.0f}% to {max(cover) * 100:.0f}%). (2) Resampling sessions and stocks independently (pigeonhole) is far too wide (99% to 100%, power collapses) and is rejected. (3) The wider of the two one-way intervals and the combination V(session) + V(stock) - V(cell) (`cgm`) reach 94.6% to 96.7% here. They are close in these designs because one structure dominated; the wider-of-two rule has no guarantee when both matter, so the adopted procedure uses the largest of the three standard errors (cgm, session, stock). (4) Refitting the weights in every resample gives intervals no wider than holding them fixed here, so weight estimation adds no extra width in these designs, but refitting is the correct procedure and is kept. (5) Limits: 25 to 60 clusters per dimension; normal intervals need enough clusters and 25 time blocks is near the lower end. The H2 calibration was checked only through this generic scheme.

## 12. Recommendation
- **H1: sufficiently supported to proceed to outcome authorization**, under comparison C as primary, with A and B reported, the restricted overlap estimand stated, both any-high and high-only analyses required, and the planning assumptions confirmed by you first.
- **H2: not ready.** Balance of the common population is fine, but the effective n of the two high cells is about 900, the minimum detectable interaction is about 0.10 against 0.05, and the zone guard is unresolved. Needs your decision on the zone definition and on whether more data may be used.
- **H3: not ready on 2021 alone.** Balance and coverage are acceptable ({pct(c3['support']['high_on_support'])}), but the minimum detectable effect is about 0.27 against 0.15 at design effect 2, only about 25 time blocks exist, and about three quarters of events share a window with another event on the same stock.

## 13. Decisions needed
1. Authorize outcome analysis for H1 only, with the stated estimand and sensitivities, or hold everything.
2. Confirm or replace the planning spread (0.4 and 1.5 ATR) and design effect (2).
3. For H2 and H3: stop at 2021, or authorize additional historical data under your rules (2022 stays validation, 2023 reserve).
4. Zone definition review for H2.
"""
(ROOT / "docs/VOLUME_OVERLAP_FEASIBILITY_2021_2026-12-09.md").write_text(doc)
print(len(doc))
