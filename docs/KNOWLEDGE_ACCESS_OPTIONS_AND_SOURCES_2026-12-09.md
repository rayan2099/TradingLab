---
type: report
status: IMPLEMENTED (offline, `$0.00`); live use of the request loop is NOT authorized
---
# TL-ISSUE-001 round 2: operating wiring, request tools, cost options, unlinked sources

Answers the owner's seven directives of 2026-12-09. Evidence: `registries/knowledge_wiring_acceptance.json`, `registries/knowledge_wide_eval.json`.

## 1. Library in actual operation (frozen copy kept)
- The live agent (`runtime/agent.py`) now loads the library by default (`$TRADINGLAB_KNOWLEDGE_DIR` or `~/TradingLab_Data/knowledge_library`); `--frozen` runs the old behavior. A missing library is printed, never hidden. Measured: default-on 65 events (8 knowledge events), frozen 57 events, decisions identical.
- The V1 scored-exam path stays frozen on purpose (comparison and verification). Its function accepts `knowledge=` and `AIDecisionProvider(knowledge_library=...)`, both off by default.

## 2. Request tools (isolated, frozen V1 untouched)
`core/knowledge_loop.py`: `KnowledgeLoopTransport` wraps any transport. The model may answer with `knowledge_requests` (search, fetch with neighbours, provenance) and is served exact passages with authority labels, then must return the unchanged V1 decision JSON. Measured offline: the V1 provider parsed a valid decision after a request round; 12 of 12 served units had exact text, all outside the 47 rules, from lessons-derived, Telegram and rules sources. Extra rounds are refused unless a budget hook is supplied (each round is a paid call), so nothing can spend by accident.

## 3. Cost options (nothing spent; worst-case ledger rates 0.30 / 1.20 USD per 1M tokens, token counts are heuristic upper bounds)
| Option | Calls per decision | Worst case per decision | 30-case run (worst) | Notes |
|---|---|---|---|---|
| A. Today: one call, up to 3,000 tokens of knowledge inside the 9,000 bound | 1 | about 0.0041 | about 0.12 | about 6 units; cannot ask for more |
| B. On-demand: up to 2 request rounds plus 1 forced final | 2 typical, 4 worst | typical 0.006, worst 0.012 | typical 0.17, worst 0.37 | agent fetches only what it needs; needs a per-call bound near 11,000 and a ledger hook; worst case exceeds the 0.20 owner cap, so it needs a new authorization |
| C. One larger call, bound 12,000 | 1 | about 0.0050 | about 0.15 | still guesses what to include |
| D. Runtime agent search and fetch, no model | 0 | 0 | 0 | already working |
Recommendation: B, first as a 10-case pilot (worst about 0.12), after authorization; D keeps running at no cost. Real billing is lower when the shared prefix hits the cache (billed from the server `usage` field).

## 4. Unlinked sources, exact and with the fastest route
| Source | What exists | Why not linked | Fastest route |
|---|---|---|---|
| Abu Abdullah's X posts | 7,998 tweets on this machine (`~/Downloads/twitter-UserTweets-*.json`; earlier notes saying not found are stale); 7,992 original tweets of 15 or more characters, 915,445 characters (about 5 times his Telegram text); 7,477 with images; media zips in `~/TradingLab_Data/archives` | The holdout guard covers Telegram ids, not tweet ids; exam and correction items come from these posts (ERR-035). Fail closed: the builder refuses to index tweets without an exclusion manifest | Owner (or an authorised step) lists the exposed tweet ids; `scripts/make_tweet_exclusion_manifest.py` writes salted hashes; rerun the builder. Tool and gate are built and tested; no tweet text is read or stored by me |
| Voice and video | 32 voice messages (3 by Abu Abdullah, 36.3 min) and 28 videos (Mod 11 videos, 31 min) as files | No transcripts; no speech-to-text installed | Local free transcription (one-time model download, needs your OK) or transcripts dropped into `sources/transcripts_aa/<message_id>.txt`. Start with his 3 voice messages |
| PDFs and images | Download-protected lesson PDFs; 564 Abu Abdullah chart images (9,000 more from Mod) | No text; PDFs cannot be opened | Unprotected PDF copies or slide text from the owner; local OCR for printed text; chart meaning needs a vision model (paid) |
| 23 lessons and 252 units | Only as a ChatGPT file | Not on this machine | Owner exports the file into `sources/extra_compiled/`; it is labelled EXTERNAL_COMPILED, searchable, never in the default prompt, never merged into his methodology (tested) |
| Short and reserved messages | 438 Abu Abdullah messages under 15 characters; 92 reserved-split | Fragments; reserved split protected | none needed |
| Sealed and holdout content | B001-B003, eval_set_v1 | Protected | never linked |

## 5. Unattributed material
Kept as UNCLASSIFIED (CVR 8.4-8.7, several research summaries): searchable on request, labelled, excluded from the default prompt, not part of his methodology.

## 6. Closure measures requested
- Reachability: 6,216 of 6,216 units fetchable and findable by their own terms (rate 1.00 in every source).
- Wider independent sample: 121 claims in `docs/CANDLES_VOLUME_RULES.md` that cite group messages (citations written by earlier work, not by the index). Derived units excluded as candidates, English claim to Arabic original: direct recall at 10 is 14.9 percent (MRR 0.145). This is a real weakness: English queries do not reach Arabic originals lexically. Through the provenance link (derived unit to its cited originals) the cited original is reached for 121 of 121 claims from the top 5; with the claim's own unit removed from the results, 45 of 121 (37 percent). The agent should therefore query in Arabic or use provenance; improving cross-language search is open work.
- Source coverage: lessons 1-5 transcript 99.96 percent of characters inside units; Abu Abdullah Telegram text 167,268 of 178,580 characters (93.7 percent), 2,409 of 2,939 text messages; Mod 170,386 of 220,189 characters. Tweets 0 of 915,445 characters, voice 0 of 36.3 minutes, images 0 of 564. By the known Abu Abdullah text volume (lessons 112k, Telegram 179k, tweets 915k characters), linked share is about 24 percent; most of the gap is the tweets.

## 7. Not closed
Open: tweet exposure list; transcription and image decisions; the extra lessons file; paid pilot of option B; cross-language retrieval improvement; DeepSeek verification (brief: `docs/DEEPSEEK_VERIFICATION_BRIEF_TL_ISSUE_001.md`).
