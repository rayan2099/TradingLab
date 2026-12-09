---
type: report
status: IMPLEMENTED and own-TESTED; INDEPENDENT VERIFICATION PENDING; not closed
---
# TL-ISSUE-001 status after round 3 (all local, `$0.00`, no model call)

Evidence: `registries/tweet_exclusion_derivation.json`, `registries/tweet_link_acceptance.json`, `registries/knowledge_wiring_acceptance.json`, `registries/knowledge_wide_eval.json`, `registries/lesson_source_comparison.json`.

## What is linked now (12,359 units)
| Source | Units | Class | Default prompt |
|---|---|---|---|
| Lessons 1-5 transcript (identical to the owner's file) | 142 | AA_ORIGINAL | yes |
| Abu Abdullah Telegram text | 2,409 | AA_ORIGINAL | yes |
| Abu Abdullah tweets (X) | 5,585 | AA_ORIGINAL | yes |
| 47-rule registry, CVR 1-5 and 8.1, teacher notes | about 150 | AA_DERIVED | yes |
| OCR of his Telegram chart images | 558 | AA_OCR (machine-read, not verbatim) | no |
| Mod, other teachers, owner rulings, engineering, unclassified | about 3,550 | separate classes | no |

## Tweets and exam protection (local derivation, fail closed)
- Source: `~/Downloads/twitter-UserTweets-*.json`, 7,998 tweets. The project's own split manifest (`TradingLab_X_split_v71.json`) classifies all 9,795 chart images as learning 6,833, development 1,516, exam_candidate 964, sealed_candidate 482.
- A tweet is withheld if any of its images is outside the learning split, if it shares a conversation group, replies to or quotes a withheld tweet, is named in a local non-sealed record, or has an image missing from the split manifest (uncertain). 2,408 tweets are withheld; 5,590 are eligible; 5,585 indexed (5 under 15 characters). Sealed and private paths were never opened (skipped by name).
- Independent re-check written separately from the deriver: 0 violations among the 5,585 indexed tweets. Text equals the source JSON for 5,585 of 5,585. Withheld tweets cannot reach the agent.
- Retrieval: all 5,585 fetchable; 6-word fragments return the right tweet first in 65 percent and in the top 5 in 76 percent; 98 percent of the time a returned unit contains the fragment (37 percent of fragments are shared by several templated tweets). Request tool served the exact tweet in 52 of 72 trials at k=3.
- Coverage of his known text: tweets 71.3 percent of characters (653,056 of 915,445); with lessons (100 percent) and Telegram (93.7 percent) about 77 percent of his known text is linked.

## OCR (free, local, tesseract Arabic+English, no download)
558 of 561 eligible Telegram images yielded text (3 images were held out and skipped). The text is noisy (38.6 percent of its words occur in his verbatim vocabulary), so it is its own class, searchable on request and kept out of the default prompt. Chart meaning is not captured. 6,833 learning-split tweet images were not OCRed: same tool works, about 40 minutes, but the value is low until quality is improved.

## Regression after all changes
Core 293, runtime 295 (4 skipped, as before), practice 40 tests pass. Default prompt byte-identical to the frozen commit; live-agent decisions identical with and without the library; earlier measures unchanged or within 1.5 points (lesson fragment recall at 5: 96.9 to 95.9 percent after 5,585 tweets joined the index).

## Decisions I cannot pass without the owner
1. **Voice messages (his 3, 36 minutes).** macOS on-device Arabic recognition exists on this Mac, but it needs the owner to allow Speech Recognition (a system permission prompt that only he can approve) and the Opus audio files need a decoder that is not installed (one small free download, for example ffmpeg). Both need approval; nothing else is blocking.
2. **Confirm the tweet account is Abu Abdullah.** The file's handle is `ahmed_0562`; the project notes say it is his X corpus, but I cannot verify identity from local files. Until confirmed, tweets are labelled AA_ORIGINAL on the owner's earlier statement only.
3. **Release of withheld tweets.** The 1,516 development-split images and their tweets stay withheld because they feed development benchmarks. Releasing them would reclassify cases.
4. **The 23 lessons and 252 units.** Owner must export the ChatGPT file (route in the options report).
5. **Lesson PDFs.** Unprotected copies needed.
6. **Chart meaning in images (paid vision model).** Optional; needs budget authorization.
7. **Paid pilot of the request loop and the V1 input-token bound** (options report, option B).
8. **Attribution of CVR 8.4-8.7** and the unclassified research summaries.

## Remaining engineering gap (not a decision)
Search across English queries to Arabic originals is lexical (15 percent direct recall); the provenance link covers cited claims. Improving it is optional work after closure.

## Round 4: owner's final rulings (2026-12-09T17:06Z) applied
1. Voice and video transcription: not needed. Declared, not a blocker.
2. Account `ahmed_0562` confirmed by the owner as Abu Abdullah's: the 5,585 linked tweets stay AA_ORIGINAL.
3. Withheld tweets (2,408) stay withheld; no further analysis.
4. The 23 lessons and 252 units: file found at `~/Downloads/TRADINGLAB_23_LESSONS_252_KNOWLEDGE_UNITS.md` and linked as the independent class EXTERNAL_COMPILED: 605 units, 100 percent of its characters inside exact slices, 482 of 483 RAY identifiers findable by search (99.8 percent). None of its units quote Abu Abdullah's verbatim text (0 of 605 share half of their 6-word runs with it), so it is kept apart. It never enters the default prompt or default search (0 leaks); the agent reaches it through a labelled all-authority search. The file states it is an incomplete-recovery consolidation, not an approved methodology.
5. PDFs: no teaching PDF exists on this machine. The only mention is one line in `docs/CANDLES_VOLUME_RULES.md` (line 435, "PDFs: download-protected"). The PDFs in Downloads are unrelated personal and business files. Not a blocker.
6. Paid image analysis: not requested.
7. Minimum proof gate: `scripts/knowledge_minimum_checks.py` (offline, `$0`, about 1 minute), seven checks: C1 integrity and reachability, C2 authority separation, C3 exam protection, C4 request channel through the real provider with a scripted model, C5 live agent default-on versus frozen, C6 frozen V1 prompt byte-identical, C7 existing suites. Result: all 7 pass (`registries/knowledge_minimum_checks.json`). Not provable without spend: that a live model chooses to ask for knowledge; a 3-call pilot (worst case under 0.05 USD) would test it. Not run.
8. Unattributed material stays separate and unclassified; no more time spent.
Total linked: 12,964 units. Knowledge gathering stops here as ordered.
