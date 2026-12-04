# TradingLab learning research
Base: 531afaa78c7134b953dbf65f3cf05f515564c2a2. No changes to runtime or frozen exams.
## Inventory (initial, incomplete)
- runtime/COURSE_RULE_REGISTRY_V08.json: inspected, 47 source_interpretation rules; none marked empirically validated. Not automatic gold labels.
- Original transcript Pasted markdown(20261128-221140).md: recovered from owner's ChatGPT Library (203582 bytes per metadata); inspected relevant passages from lesson 3. Not fully audited.
- seed_development.jsonl: four text-only, source-backed paraphrase QA examples from the same lesson; correlated, not four independent trading examples. No teacher review yet.
- Local chart images, original videos, prior decision journals, market manifests: reported available, not inventoried on Mac. No access to local filesystem from current chat.
- B002/B003, frozen examination, forward period: excluded from training and tuning. No exam labels inspected in this track.
## Learning objective
Visual literacy, concept recognition, context, observation versus wait versus reject versus entry, temporal entry, investigation, management. Keep factual recognition separate from executable decisions.
## Gates
1. Build provenance-linked candidate examples from original instruction. Group by original demonstration and market episode, not paraphrase. Verify charts have no bars after cutoff or annotations revealing the answer. Distinguish source statements, derived labels and synthetic arithmetic.
2. Independent qualified review of discretionary chart labels. Quarantine ambiguous, contradictory or incomplete cases. Deduplicate exact and near-duplicate chart crops and episodes against an independently held exclusion manifest; never use sealed labels. Require source-use permission.
3. Freeze training, development and evaluation manifests. Compare identical foundation checkpoint (A), course-prompted checkpoint (B), supervised LoRA checkpoint (C), and only later retrieval/memory (D). Same input evidence, candidate universe, output schema and risk policy.
4. Score macro F1 by verdict, concept precision/recall, abstentions, false positives, entry delay, ungrounded evidence, costs. Compare majority baseline. Report uncertainty and label coverage. Separate candidate classification from full-universe discovery. Paper profitability is a separate forward test.
## Tools (documentation reviewed Dec 4 2026)
- Tinker hosted vision SFT: https://tinker-docs.thinkingmachines.ai/cookbook/recipes/vlm-classifier/ ; model candidate Qwen/Qwen3.6-35B-A3B. Verify model ID, renderer, export rights and rates before launch. Pricing https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/
- MLX-VLM local Apple Silicon alternative: https://github.com/Neywa-Labs/mlx-vlm ; hardware compatibility and RAM not verified.
- TRL VLM SFT + PEFT: https://github.com/huggingface/trl/blob/main/docs/source/sft_trainer.md ; GPU requirements depend on model.
- Prefer local feasibility check before paid training. No automatic cloud requests.
## Current status
Not training-ready. Four examples are development seeds, not an approved training corpus. No model weights changed, no paid calls, no new course uploads. Do not train on registry automatically. The next gate is verified multimodal data, not a new trading engine.
