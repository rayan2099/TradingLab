---

> **Correction (2026-12-08, `D-118`):** section 3 and the implementation notes below credit the teacher with "a pullback
> in an uptrend is a re-buy" (`g#25936, 26354, 26369`). Those three messages are by the group member "Mod", not by
> Abu Abdullah (checked in the raw group export). They carry no methodological authority.
tags: [tradinglab, err-024, trend, entailment, token-accounting, offline]
date: 2026-12-08
status: INVESTIGATED_OFFLINE
---
# ERR-024 offline investigation (`D-115`)

Offline only: no inference, no retries, `$0.00`. Frozen: DV2-1 reference (ENTER), DV2-1 result (FAILED), commits
`eeca8cc`, `9d71d62`, packet, submission and telemetry. DV2-2..4 not run.

## 1. Verdict
- **Model error, not methodological ambiguity in the source.** Under the owner's Decision 1 and the teacher's
  definition of a trend by tops and bottoms, the 60m chart at the cutoff has **no confirmed lower high and no
  confirmed lower low**. The model called a single corrective leg a downtrend from candle-to-candle movement.
- **Contributing defects on our side:** the packet, rule digest, contract question and host trend calculation do not
  share one structural definition of trend (section 4). The host's `up` label is directionally defensible but rests on
  fragile evidence, so it should not be treated as authoritative.
- **The validator accepted the claim through asymmetric validation:** on a non-ENTER decision, a PRESENT disqualifier
  is never checked (section 5). This is an evidence-validation defect, not a legitimate alternative interpretation.

## 2. Confirmed swing points at the cutoff (2026-09-29 16:00 UTC)
These were rebuilt from the same deterministic builder the runner used. A pivot here is a bar whose high (or low) is
the extreme of `k` bars on each side, and it counts only once those bars have closed. `k` is an engineering
parameter, not a teacher rule (`runtime/zones.py`), so I checked `k = 1, 2, 3`.

| Frame | Confirmed swing highs | Confirmed swing lows | Lower high after the last peak? |
|---|---|---|---|
| 60m (80-bar window) | 47.6345 (09-14), **50.0785 (09-22)**: same for k = 1..3 | 46.3655 (09-15); with k = 1 only, also 47.6996 (09-28 18:30) | **No, for any k** |
| Daily (16 bars) | 47.94 (09-11), **50.29 (09-22)**: same for k = 1..3 | 46.154 (09-14) with k = 1; none with k ≥ 2 | **No, for any k** |

- **60m since the peak:** after 50.08, price fell bar by bar to 47.66, with no swing high or swing low in between.
  The last confirmed swing high is a higher high. A lower high, which a downtrend requires, does not exist.
- **The host's "higher low" at 47.6996 is fragile.** It exists only with `k = 1`, and only because the next session
  opened higher (47.846). It was then undercut by the fakey's own breaking bar (low 47.658). With `k ≥ 2` it
  disappears, and the host falls back to comparing the first and last closes.
- **The daily label `up` is that same non-structural fallback** (fewer than two swing lows), not swing structure.
- **What the model saw:** 16 numeric 60m bars (09-24 17:30 → cutoff), which lie entirely inside the decline and
  contain no swing point, plus a 60-bar 60m chart that shows the 50.08 peak but not the earlier 47.63 high. That
  view still contains no lower high. The model's own daily summary called the same shape "a corrective pullback after
  an uptrend".

**Structural reading:** a corrective pullback after a confirmed higher high, back into the daily broken-high zone
(BZ-1, 46.765–47.94). It is not an established downtrend. Uptrend continuation is only partly confirmed (the higher
high is confirmed; the higher low is not robust). The host did not overlook any structural down evidence; I found
none at any `k`.

## 3. Compatibility of Decision 1 with the sources and locked rules
- **Sources:** the teacher defines trend by tops and bottoms (قمم وقيعان) (`CANDLES_VOLUME_RULES.md` §2.1 zone 1,
  §2.2 zone 1). He also says "a pullback in an uptrend is a re-buy" (`g#25936, 26354, 26369`, CVR line 467) and
  treats a return to a prior buyer zone or a Fib pullback as a buy zone (§2.1 zones 2, 5, 7). Decision 1 is consistent
  with all of these. No source defines a numeric swing-confirmation rule.
- **V1 reconciliation (`METHODOLOGICAL_RECONCILIATION_V1.md` item 2):** only an *active* daily or 60m downtrend blocks;
  a sideways trend does not. This is consistent with Decision 1.
- **Host code (no rule doc locks it):** `zones.trend(lookback=1)` and `causal_pivots_k1`.
  - Consistent: it uses swing points and compares the last two highs and lows.
  - Inconsistent with Decision 1 in two ways:
    - **Fallback:** with fewer than two swing highs and lows, it returns up or down from the first-versus-last close.
      That is candle movement, not structure. Decision 1 needs this case to be treated as insufficient structure,
      not as a direction.
    - **`k = 1`:** a one-bar blip, such as a session gap, counts as a confirmed swing.

## 4. How trend is represented across the system
| Layer | What it says | Gap |
|---|---|---|
| Rule registry `zone.downtrend` | "قمم وقيعان أدنى" | Says nothing about swing points versus candles, or about pullbacks |
| Packet compact guide | Blocks on "`daily == down` or `60m == down`" | Refers to host labels that the packet withholds; gives no definition |
| Packet data | 16 numeric 60m bars; 60-bar chart | The numeric window holds no swing point; "pullback in an uptrend is a re-buy" is missing |
| Contract question | "Is the daily or 60m chart in a downtrend?" | Does not say established or structural |
| Host engine | k = 1 pivots, non-structural fallback | Fragile, as section 2 shows |
| Validator | Checks only ABSENT claims against the host label | See section 5 |

## 5. Why entailment passed (`core/ai_decision_provider.py`, `_completeness_v2`)
1. It looks up host facts only for disqualifiers declared **ABSENT** (`seen.get(rid) == "ABSENT"`).
2. For any decision other than ENTER it then returns `ok` at once (`if dec != "ENTER": return "ok"`).
3. Cited evidence only has to exist. The model cited `MKT-OBS` ("the raw bars and charts"), which supports any claim.

A NO_TRADE resting on a false disqualifier therefore always passes. The asymmetry is intentional for safety, because
a PRESENT claim can only block. As evidence validation, though, it is a defect: the claim "lower highs and lower lows"
can be checked against the bars, and nothing checks it. Checking PRESENT against the current host label would not fix
this. It would make the fragile label authoritative, which the owner rejected. The check needs a structural host fact
(section 7).

## 6. Where the 12,203 output tokens went
**Sources used:** `stream.jsonl`, the result `usage`, and the Claude Code 2.1.89 source (`cli.js`).

**Limits of the evidence:**
- Per-request output counts are not in the stream; only the total is reported.
- Reasoning text is withheld: thinking blocks carry only a signature.
- The figures below are therefore **estimates**, inferred from request boundaries, cache deltas and the CLI code.

| Source | Estimate | Basis |
|---|---|---|
| Internal reasoning, total | ≈ 10,300 (≈ 85%) | Remainder after the visible parts |
| …of which repeated reasoning, discarded | ≈ 8,000 | Two requests (`…19ciSt6i`, `…wEzFoLUk`) produced only thinking, with no tool result in between, and the next request added only about 63 tokens of context |
| Visible analytical response | ≈ 20 | Final text of 39 characters |
| Tool-call generation | ≈ 150 for 4 Reads | Short JSON inputs |
| Final structured decision (the Write) | ≈ 1,500–1,900 | 5,292 characters of JSON, 200 of them Arabic |
| CLI harness overhead | 0 direct | It caused two extra requests (below) |

**Mechanism (verified in `cli.js`):**
- When a response reaches `CLAUDE_CODE_MAX_OUTPUT_TOKENS` (we set it to 4,000), the CLI sends a new request with the
  meta message "Output token limit hit. Resume directly…", up to 3 times (`p9Y=3`).
- Because we set that variable, its escalation path is disabled.
- The earlier thinking was not carried forward. The cache grew by only about 63 tokens per retry. So each retry
  reasoned again from the start.

**Consequences:**
- The 4,000 per-response cap did not bound the total. It probably **increased** it, because each truncated attempt
  was thrown away. The worst case is about 4 × 4,000.
- Whether the truncations also affected the decision is a hypothesis I cannot test, since the thinking text is
  hidden.

**Not a recommendation to raise the budget.** The levers that need no larger budget are:
- Avoid truncate-and-retry. The 4,000 target should be measured per decision, not imposed as a per-response cap that
  triggers retries.
- Shorten the required output fields.
- Test a lower effort setting, as a separately authorized experiment.

Excess tokens are not evidence of wrong reasoning: the zone, the pattern, the stop and the R:R were all correct.

## 7. Smallest justified next action
1. **Owner:** confirm the operational wording of Decision 1 (Arabic, question 8 in `OWNER_ADJUDICATION_ARABIC.md`).
   - A swing point is confirmed only after `k` closed bars on each side (`k` is an engineering parameter).
   - Established downtrend = the last two confirmed swing highs are descending **and** the last two confirmed swing
     lows are descending.
   - A fall after the last confirmed higher high, with no confirmed lower high, is a corrective movement.
   - If there are too few confirmed swings to tell → insufficient → no ENTER.
2. **Then, offline, with no inference** (needs the owner's go-ahead for code):
   - A host structural trend fact with explicit states and no non-structural fallback.
   - The validator checks a PRESENT trend disqualifier against that fact and records an unsupported claim as an
     entailment failure. The gated decision stays non-ENTER, so nothing is weakened.
   - Regression-test against the frozen DV2-1 submission as a replay.

## 8. Correction implemented (`D-116`, owner-approved V1 operational definition, offline)
Owner approval of 2026-12-08 13:24Z (question 8, with clarifications). Not teacher-certified.

- **Structural trend fact:** `core/structural_trend.py`. It uses the locked `causal_pivots_k1` rule and the existing
  80-bar window, with no new sensitivity parameter and no first-versus-last-close fallback. Each frame gets one of five
  states: ESTABLISHED_UP, ESTABLISHED_DOWN, CORRECTIVE_IN_UPTREND, UNDETERMINED or INSUFFICIENT.
  - CORRECTIVE_IN_UPTREND requires an established upward structure first.
  - A close below the last confirmed swing low inside an upward structure → UNDETERMINED.
  - Mixed or equal swings → UNDETERMINED.
- **Host-only:** `build_host_structural_facts` is passed to `DecisionTurnGuard.accept(host_facts=…)` by the runner.
  It is never added to `build_blinded_ai_payload`, the packet or the legacy prompt (tested).
- **Validator (`trend` gate), on every decision:**
  - What it checks: PRESENT/ABSENT for `zone.downtrend`, OBSERVED/NOT_OBSERVED for `zone.uptrend`, and every
    `disqualifying_conditions` code or `opposing_evidence` kind containing "downtrend", per frame when the code names
    one.
  - Verdicts: refuted by the structure → contradicts; unsupported → overclaim; INSUFFICIENT/NA claims pass.
  - Under contract v2, missing host facts fail closed.
  - ENTER also requires a downtrend fact of `clear` on both frames: `present` → NO_TRADE, `unknown` → ABSTAIN.
  - No path turns NO_TRADE or ABSTAIN into ENTER (tested over five fact sets).
- **Knowledge packet:** `docs/COMPACT_V1_KNOWLEDGE.md` §3 adds the teacher's trend definition (`msg 7`, `msg 26`
  @2:45), the pullback/re-buy explanation (CVR line 467, `g#25936, 26354, 26369`) and the D-116 definition. The old
  wording "`daily == down` or `60m == down`" is removed.
- **Frozen DV2-1, offline regression only:**
  - Host structure: 60m ESTABLISHED_UP (highs 47.6345 → 50.0785, lows 46.3655 → 47.6996); daily INSUFFICIENT (one
    confirmed swing low).
  - Replaying the frozen snapshot `16ba7073…`: trend gate **contradicts** (HTF_DOWNTREND_60M against a 60m upward
    structure), entailment fails, gated decision stays NO_TRADE. The snapshot is unchanged.
  - **Finding:** under D-116 the frozen ENTER reference is not reachable, because the daily frame is INSUFFICIENT. The
    reference and the FAILED result stay frozen. DV2-2..4 and the old synthetic downtrend fixture also lack enough
    confirmed swings; the downtrend fixture is a candle sequence, not structure.
- **Not changed:** `evaluate_v1_setup` and the legacy labels in the blinded payload (frozen A01/A02/TL-L003
  reproducibility). The new pathway enforces D-116 through the guard instead.
- **Open (owner):** mixed structure (a higher high with a lower low, or the reverse) is UNDETERMINED and blocks ENTER.
  This is stricter than reconciliation item 2 ("sideways is valid").

## 9. Per-response generation limit versus cumulative consumption
- **Per-response limit** (`CLAUDE_CODE_MAX_OUTPUT_TOKENS`, the API `max_tokens`): caps one model response. When it is
  reached, Claude Code 2.1.89 sends a "resume" request, up to 3 times, and the earlier hidden reasoning is not carried
  forward.
- **Cumulative invocation consumption** (result `usage.output_tokens`): the sum over every request in one decision.
  Claude Code has no setting that caps it. The host can only stop the process at the deadline, which does not
  necessarily cancel remote inference.
- **DV2-1:** a 4,000 per-response cap gave 12,203 cumulative tokens, about 8,000 of them discarded reasoning
  (estimate). The cap made consumption worse and could not enforce the owner's 4,000 per-decision ceiling. The DV2
  computational failure stays recorded.
- **Status:** 4,000 is the optimization target and no budget increase is proposed. Competence and efficiency are scored
  separately in future experiments, which need new authorization.
