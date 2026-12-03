# V5.3: the agent works the chart and speaks the teacher's language

Stacked on V5.2 (`semantic_v52.py`, PR #6). Nothing in V5.1 or V5.2 changes.
No paid model call has been made with V5.3; every result below is **mocked**.

## What changed

### 1. Chart tools (`chart_v53.py`)

V5.2 let the model ask for "the last 40 closed candles of one timeframe", at most twice.
V5.3 gives it a chart viewport and these operations:

| Op | Arguments | Effect |
|---|---|---|
| `set_timeframe` | `frame`: 5, 15, 60, 1440 (daily), 10080 (weekly) | switch timeframe, keeping the same moment in view |
| `zoom` | `to`: `"in"` (half), `"out"` (double), or 20..200 candles | narrower or wider window |
| `pan` | `direction` + `bars`, or `to_t` | move the right edge; it stops at the last closed candle and says `clamped_at_cutoff` |
| `inspect_candle` | `frame`, `t` | OHLCV, close-to-close change %, candle classes with sources, Arabic label, volume rank |
| `volume_profile` | none | volume rank of each candle in the view against the 20 before it (description only) |
| `render` | none | SVG of the view (candles + volume), archived with the case |

The model sends `{"action": "chart", "ops": [...]}` with up to 4 ops per call, 12 per case, 4 rounds.
The view after the ops becomes `evidence.chart.current`; earlier views are summarized and their candles stay citable as `frame_<F>:<t>`.

Safety:
- A view can never show a candle that closed after the cutoff. If the platform ever returns one, the case fails closed (`FUTURE_CANDLE`).
- Returning to a viewport already shown is `REPEATED_VIEW`. This is the V5.1 repeated-inspection failure, generalized to the chart.
- Ops in one call are atomic: if one is invalid, none of them applies.

### 2. Teacher's terms (`terms_v53.py`)

- **Rule terms** come straight from the registry's Arabic `term` field (47 rules, all attributed to Abu Abdullah).
- **Candle classes** come from `docs/CANDLES_VOLUME_RULES.md` at PR #5 head `588c3915`, with line numbers:

| Class | Term | Rule | Source |
|---|---|---|---|
| buying | شمعة شرائية | close-to-close ≥ +1 % (5 m, 15 m), +3 % (1 h, daily), +10 % (weekly) | L38, L173, L192 |
| selling | شمعة بيعية | mirror | L44, L49 |
| gap_up_selling | شمعة بيعية ذات فجوة علوية | opens above the previous high, falls open→close by the threshold | L50 |
| gap_down_buying | شمعة شرائية ذات فجوة سفلية | mirror | L39 |
| engulf_* | الابتلاعية الشرائية / البيعية, مثالية / غير مثالية | the same engulf code the engine uses | L40, L51 |

Candles get labels like «الابتلاعية البيعية مثالية −0.16% (خمس دقائق)».

**Volume is described, never labelled.** The teacher's «شمعة الكميات» is a visual call on the volume bars. The code only reports rank and ratio against the candles before it, and says so in Arabic.

Every gate in a conclusion now needs a `reason_ar` field, and the validator checks three things:
1. It is a non-empty string written in Arabic.
2. It contains the teacher's term for **every** rule the gate cites. Matching ignores only spelling details: harakat, tatweel, alef and taa-marbuta forms, and the article with attached prefixes («ال», «وال», «بال», «لل», «فال» …), plus a bare و/ف/ب/ك/ل on the first word of an indefinite phrase («لمنطقة مقابلة»). Otherwise the wording must be exact. If terms are missing, one error lists every gate and every missing term, so the model can fix them all in its single repair.
3. If it says «شمعة بيعية» or «شمعة شرائية» but cites no candle the code classified that way, the result gets a `CLASS_CLAIM_UNCITED` warning.

Breaking rule 1 or 2 is repaired once. A second violation fails closed.

**No phrase is invented.** Wording that isn't in the registry or the rules doc, such as «شمعة بيعية مقابلها شمعة», is not added until it is found in his messages with a message id (Phase B, behind `holdout_guard.py`).

### 3. His spoken voice (added after the owner's review)

The owner found the first Arabic output too formal and shared transcripts of lessons 1–5. Two changes came from them:

- **Spoken terms.** Several registry terms are written summaries he never says. For example, «الابتلاعية البيعية» occurs 0 times in the transcripts and «شمعة ابتلاعية سلبية» occurs 17 times; «الدخول بعد الاكتمال» occurs 0 times. `terms_v53.SPOKEN` lists the forms he does say, with counts and lessons. The term check accepts either the registry term or a spoken form. Candle labels now read the way he says them, e.g. «شمعة ابتلاعية سلبية مثالية على فاصل الخمس دقائق، نسبتها −0.16%».
- **Voice.** The system prompt asks for spoken explanation over the chart: point at the candle, say what price did, then who is behind it, then what is missing. Bookish phrasing is out. An optional **private** style guide (`TRADINGLAB_STYLE_GUIDE`) adds his voice rules and short passages from the lessons. The transcripts and that guide are never committed; a test checks the spoken counts against the transcripts only when `TRADINGLAB_TRANSCRIPTS` points at the private file.

## Results (mocked, owner's V5 datasets, 3 symbols × 2 cases)

Each run below used a scripted policy that stands in for the model (`mock_policy_v53.py`). Run `replay_v53_datasets.py` to reproduce them; the market data is not in the repository.

| Policy | Valid / cases | Calls | Repairs | Candles after cutoff shown |
|---|---:|---:|---:|---:|
| compliant (works the chart, then concludes) | 6 / 6 | 18 | 0 | 0 |
| repeats the first view once | 6 / 6 | 24 | 6 | 0 |
| omits «شمعة الكميات» once | 6 / 6 | 24 | 6 | 0 |
| both lapses in one case | 0 / 6 (fails closed by design) | 24 | 6 | 0 |

The compliant policy views 5 m or 15 m, then 1 h, then daily (17 closed days at the cutoff). Each case uses 6 ops. Requests are about 17–22 KB of payload plus a 5 KB system prompt.

These results prove the controller and the contract. They say nothing about trading skill or whether the Arabic explanations are right; that needs a real model and the owner's review.

## First paid case (1 case, owner-approved)

One AAPL 5 m case was run with `run_v53.py --execute-model` (5 calls, 162 KB of requests, about 51k tokens). The model worked the chart (1 h zoomed out, back to 5 m, inspected the signal candle, panned right) and concluded no entry, in line with the code's ABSTAIN. The case failed closed on `MISSING_TEACHER_TERM`, but that was a false negative in the checker: it did not match «للقمة السابقة» or the plural «قمم سابقة». Both are fixed and covered by tests; re-checked offline, the model's second answer passes every term check. Raw replies stay on the owner's machine.

## Files

- `chart_v53.py`, `terms_v53.py`, `semantic_v53.py`: the session, the glossary and the controller.
- `run_v53.py`: paid runner. Needs `--execute-model` plus ceilings, at most 5 calls per case. Never run by CI.
- `mock_policy_v53.py`, `replay_v53_datasets.py`: offline replay.
- `test_v53.py`: 34 tests (2 run only with the private transcripts or style guide).
