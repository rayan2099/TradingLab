# DeepSeek independent verification brief, TL-ISSUE-001

Branch `tl-issue-001/knowledge-wiring`. Verify independently; do not rely on the implementer's counts. Needs no network and no paid call.
1. Completeness of linked sources: compare `~/TradingLab_Data/knowledge_library/inventory.json` against the real sources; check each "not linked" entry in `docs/KNOWLEDGE_ACCESS_OPTIONS_AND_SOURCES_2026-12-09.md`.
2. No distortion: `Library.verify_integrity()` on the built index; compare 200 random units to their sources; check that a unit that opens with a contrast or exception cue carries its previous sentence (`knowledge_context`).
3. Knowledge reaches the agent: run `scripts/knowledge_wiring_acceptance.py` section F and H; read `tr.calls[0]` of an offline provider run.
4. Request ability: `core/knowledge_loop.py` with a scripted transport (see `core/test_knowledge_library.py`); confirm extra rounds are refused without a budget hook.
5. No regression: `python -m unittest discover` in core, runtime, practice; default prompt byte-identical to commit `a8662c3`; `runtime/agent.py --headless --frozen` equals the old behavior.
Also build your own claim sample (different from the 19 and the 121 used here) and measure retrieval.
