# DeepSeek independent verification brief, TL-ISSUE-001

Branch `tl-issue-001/knowledge-wiring`. Verify independently; do not rely on the implementer's counts. Needs no network and no paid call.
1. Completeness of linked sources: compare `~/TradingLab_Data/knowledge_library/inventory.json` against the real sources; check each "not linked" entry in `docs/KNOWLEDGE_ACCESS_OPTIONS_AND_SOURCES_2026-12-09.md`.
2. No distortion: `Library.verify_integrity()` on the built index; compare 200 random units to their sources; check that a unit that opens with a contrast or exception cue carries its previous sentence (`knowledge_context`).
3. Knowledge reaches the agent: run `scripts/knowledge_wiring_acceptance.py` section F and H; read `tr.calls[0]` of an offline provider run.
4. Request ability: `core/knowledge_loop.py` with a scripted transport (see `core/test_knowledge_library.py`); confirm extra rounds are refused without a budget hook.
5. No regression: `python -m unittest discover` in core, runtime, practice; default prompt byte-identical to commit `a8662c3`; `runtime/agent.py --headless --frozen` equals the old behavior.
Also build your own claim sample (different from the 19 and the 121 used here) and measure retrieval.

## Round 3 additions
6. Tweets: re-derive the exclusion rules from `scripts/derive_tweet_exclusions.py` and `TradingLab_X_split_v71.json` yourself; confirm no indexed tweet (`kind == verbatim_tweet`) has an image outside the learning split, a withheld conversation partner, or an unknown image; confirm text equals the source JSON. Run `scripts/tweet_link_acceptance.py`.
7. OCR class: confirm `AA_OCR` units never appear in default searches or the default prompt, and that held-out images were skipped (`scripts/ocr_aa_images.py`).
8. Owner's lessons file: `scripts/lesson_source_compare.py` (identical to the indexed transcript, 142 units, 100 percent availability).
9. Build your own independent claim sample over lessons, tweets and Telegram (this brief's samples were written by the implementer's side or the earlier auditor) and report recall; check the English-to-Arabic weakness.
Status and open decisions: `docs/TL_ISSUE_001_STATUS_AND_DECISIONS_2026-12-09.md`.

## Final: one-command gate and last additions
Run `PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python scripts/knowledge_minimum_checks.py` (offline, no spend, about 1 minute; exit 0 means all seven checks pass). Also verify: the owner-supplied 23-lessons compilation is linked as EXTERNAL_COMPILED and never appears in default search or prompt (`scripts/extra_source_check.py`); the five owner rulings in `docs/TL_ISSUE_001_STATUS_AND_DECISIONS_2026-12-09.md` round 4. What the gate cannot prove: live model behavior (owner has not authorised a paid pilot).
