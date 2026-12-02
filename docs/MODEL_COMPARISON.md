# MODEL_COMPARISON.md — TradingLab

> Runtime-intelligence model selection on demonstrated performance, not provider loyalty. DeepSeek
> stays the **development agent**; the runtime reasoning/vision model is chosen empirically.

## Measured baseline (identical 18-case Stage B, correct observations supplied)

| Model | Rule recall | Decision accuracy | Tokens | Relative cost |
|---|---|---|---|---|
| `deepseek-flash` | 55.6 % | 55.6 % | 4.5 k | 1× |
| **`deepseek-v4-pro`** | **61.1 %** | **77.8 %** | 4.6 k | ~1.5× (still very cheap) |

**Conclusion:** model capability is a real blocker — v4-pro raises decision accuracy +22 pp — but it is
not the only one: 61 % recall means ~40 % of correct observations are still mis-mapped, so the
knowledge/annotation/example-based learning work remains necessary.

## Candidate runtime models (current, 2026) — to be A/B-tested on identical cases

| Layer | Candidates | Why |
|---|---|---|
| Reasoning / interpretation | `deepseek-v4-pro` (owned key), Claude Sonnet 4.x / Opus 4.x, GPT‑5o / o-series, Gemini 3 Pro | the ~50–61 % interpretation ceiling |
| Perception (chart vision) | GPT‑5o vision, Claude vision, Gemini 3 Pro vision, open-weight Qwen3.5‑VL / Llama 4 Maverick | the ~6–33 % perception floor |

Open-weight multimodal options (Qwen3.5‑VL, Llama 4 Maverick, Pixtral, Gemma 3) matter because a local
model can run the whole benchmark **without new API credentials**, and can be fine-tuned on the
teacher's visual examples.

## Estimated cost of the comparison experiments (verify official pricing before purchase)

The benchmark is small: **Stage B = 18 cases ≈ 4.6 k tokens; Stage A perception = 18 images ≈ 18–36 k
image tokens.** Estimated total per model (approx, 2026 list prices):

| Model | Stage B (18 cases) | Stage A vision (18 images) | ~/M tokens (in/out) |
|---|---|---|---|
| `deepseek-v4-pro` | < $0.01 (done) | < $0.05 | ~$0.3/$0.5 |
| GPT‑5o | ~$0.05 | ~$0.15 | ~$2.5/$10 |
| Claude Sonnet 4.x | ~$0.07 | ~$0.20 | ~$3/$15 |
| Claude Opus 4.x | ~$0.35 | ~$1.00 | ~$15/$75 |
| Gemini 3 Pro | ~$0.06 | ~$0.20 | ~$2/$12 |
| Qwen3.5‑VL / Llama 4 (local) | $0 (compute) | $0 (compute) | n/a |

**Total to compare all four external reasoning models + two open-weight models ≈ $2–5** (excluding
local GPU, which is $0 marginal on existing hardware). This is the cost before any new credentials are
requested.

## Controlled comparison protocol (per task 8)

1. Same 18 B001 development cases, same verified observations (Stage B) and same raw images (Stage A).
2. Same scoring (isolated reference labels + independent semantic grader), same decision taxonomy.
3. Comparable reasoning budget: cap output ~400 tokens/case; record actual tokens + cost per model.
4. Separate dimensions: perception (Stage A), reasoning/interpretation (Stage B), retrieval (index),
   measurement (compiler conventions), contextual (Stage B decision), autonomous investigation
   (self-rendered chart loop).
5. B001 = development only; B002 frozen; B003 untouched. No model result becomes ground truth.

## Next executable steps

1. Run Stage A (perception) on `deepseek-v4-pro` (owned key) to see if its vision also beats flash.
2. Then request the external credentials for GPT‑5o + Claude Sonnet (cheapest strong pair) and run the
   identical A/B — total ≈ $1, per the table above.
