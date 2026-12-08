# Session: TL-EXAM-008 correction and review ZIP (`D-121`)
- **UTC:** 2026-12-08. Branch `tradinglab/v1-integration`. No model call; `$0.00`.
- **Verified:** zip file list, text and PNG metadata; every CSV equals the closed bars at its cutoff at one price scale (16 of 16).
- **FAILED:** cross-case leak in the 16-case packet (`ERR-029`); delivered an 11-case copy.
- **Not touched:** original packet, sealed evaluation selection, code, V1.
- **TL-EXAM-008:** Mod question not mandatory; width question and other items open; not certified. Corrections for all cases in `registries/adjudication_corrections.json`.
- **Registry:** restored to its `8ed41b2` content (`git diff 8ed41b2 HEAD -- registries/unresolved_adjudication_registry.json` is empty). Commit `6dcef19` plus follow-up.
- **TESTED:** `python -m unittest discover -s core -t .` 140 OK, 1 skipped. Research and remediation suites not run (no code changed).
- **Next:** owner's decision after independent review.
