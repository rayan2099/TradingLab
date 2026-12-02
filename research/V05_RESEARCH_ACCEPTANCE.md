# TradingLab v0.5: dual-track research acceptance

## Scope

Comprehensively examine both experts' Telegram messages (Track A) and all referenced images (Track B). The unit of knowledge is a source-linked claim, not an isolated image. Keep Abu Abdullah and Mod separate; retain corrections and conflicting definitions. Track C is derived later, not a substitute for either primary track.

## Offline preparation (implemented)

Run the new vision_v05_prepare.py from the local v0.3 project directory (or specify --root).
- plan: read-only counts from research.sqlite.
- visual B00002: verify the original photo SHA against the existing index, prepare a full visual image and enlarged header crop with structured extraction.
- text --after 0 --limit 20: prepare full expert messages with direct parent context. Use the last_id only as a preparation cursor; never as a study checkpoint.
- score GOLD.json CANDIDATES.json: exact ID match, separately score correctness, errors and abstentions. Gold entries have photo_id and fields kind/name/ticker/interval; each known field may be a list of explicitly accepted aliases; null excludes a genuinely unverified truth.

Requires Python 3 and Pillow for crop preparation. No network calls or spending. Prepared files may contain private material; do not commit or publish them.

## Acceptance gates (proposed, not yet measured)

1. Independently adjudicate all 20 original pilot images, including disputed labels. Do not accept prior AI output as ground truth; preserve unknowns.
2. Run an improved extraction pilot under an explicitly approved budget. Target 100% exact request coverage, at least 95% image-type accuracy, at least 90% instrument and interval accuracy among known truths, zero invented expert attribution or realized outcomes in reviewed pilot. Report abstentions separately. A 20-image pilot is not statistically representative.
3. Hold out a new 100-image sample stratified across experts, dates, chart layouts, student corrections and non-charts. Repeat score and semantic audit; do not tune the prompt on the held-out labels.
4. Reconcile text and chart evidence before accepting claims. Exact quote must be a substring of its source; author and reply links must be validated; preserve edited message caveats and later updates separately.
5. Implement resumable batch submission/collection with a global conservative reservation ledger covering legacy jobs, explicit upload permission, selective retries, and strict schema/evidence checks. No launch using the v0.5 preparer alone.
6. Scale only after gates pass and price/usage are verified. Do not skip any failed job or unreviewed item.

## Coverage ledger requirements

Every expert message gets one target assessment: pending, prepared, submitted, returned, validated, reconciled, irrelevant with reason, or unresolved. Every referenced image gets one analogous state. A successful response or duplicate image alone is not accepted knowledge. Match duplicate bytes while retaining each caption/reply context. Include student charts whenever expert evidence refers to them, including multi-hop corrections; direct-reply priority alone is not a final relevance test. A chronological cursor may advance only through contiguous accounted targets. Store source IDs, original Arabic quote, expert, evidence image hash, interpretation, status, uncertainties, correction relations and reviewer type. Do not count the full corpus as read.

## Existing local constraints

The v0.4 ledger has a USD 3 reservation ceiling. Do not silently reset it or launch via legacy functions. The actual spend must be reconciled with provider usage. The current module is offline-only: no automated result parsing, upload, reconciliation, retry or knowledge database mutation implemented. The local pipeline's 100-image staging limit remains. Runtime tests have not been performed because the execution environment was unavailable.

## Next increment

Finalize the gold label manifest from original images and review, implement result validation and paired evidence reconciliation, integrate approved budget and retry guards, and run the benchmark. No actual accuracy improvement or comprehensive coverage claimed yet.
