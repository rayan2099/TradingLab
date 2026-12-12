---
type: register
status: UNVERIFIED completeness. TL-KA-001 is NOT declared complete (owner ruling 2026-12-12).
date: 2026-12-12
---
# Missing sources, source authority and owner rulings (TL-KA-001)

Retrieval reach does not establish semantic relevance, understanding or correct application. Nothing here is INDEPENDENTLY VALIDATED.

## Owner rulings of 2026-12-12 (verbatim substance)
- Lessons 6 onward: availability remains unconfirmed. Documented below as missing; no content is fabricated.
- The 23-lesson collection (file `TRADINGLAB_23_LESSONS_252_KNOWLEDGE_UNITS.md`, 605 library units, authority `EXTERNAL_COMPILED`) keeps that authority and its provenance. Its own header says: "Consolidated research record; source recovery incomplete; NOT an approved methodology specification or execution authorization" (dated 2026-12-09). It is not Abu Abdullah's own words.
- Voice messages: no speech-model installation or transcription is authorized.
- Independent recall, understanding and application examinations: DeepSeek will prepare and adjudicate them. This agent writes none and must not see their reference answers. The item schema and deterministic retrieval scorer in `scripts/ka_build_tests.py` are ready to receive them.
- `TRADINGLAB_OPERATING_PROTOCOL.md`: received as a reconstructed protocol; preserved in `docs/governance/`. It does not replace AGENTS.md or any owner ruling.

## Sources known to be absent or unprocessed
| Source | State | Evidence |
|---|---|---|
| Course lessons 6 onward (original transcripts or recordings) | NOT HELD, availability unconfirmed | only lessons 1 to 5 raw transcript on disk (143 units, `aa_lessons_1_5_raw`); the 23-lesson collection lists lessons 6 to 23 only as compiled records, its lessons 8 to 16 as recovered records with bodies unavailable |
| Abu Abdullah voice messages | NOT TRANSCRIBED, not authorized | 32 voice files in the Telegram export, 3 by Abu Abdullah (36.3 min) |
| Videos | NOT TRANSCRIBED | 28 video files (Mod) |
| Tweets withheld as exam-exposed | WITHHELD by owner | 2,408 of 7,998 |
| Short Telegram messages | SKIPPED | 438 Abu Abdullah messages under 15 characters |
| Reserved-split and protected material | EXCLUDED | 92 reserved-split messages; B001 to B003; `eval_set_v1`; 2022 and 2023 partitions |
| Teaching PDFs | NONE ON DISK | |
| OCR text files | 561 on disk, 558 in units; 4 tiny files (1 to 17 bytes) hold no text | `registries/knowledge_assurance/SOURCE_INVENTORY.json` |

## What is verified, and what is not
VERIFIED mechanically (TESTED): text of all 11,575 lesson, Telegram and X units equals the raw files; all 12,964 units are fetchable; ATIE tool path now serves Abu Abdullah's verbatim words first, with rule-id expansion.
NOT VERIFIED: that a retrieved passage supports the rule it was retrieved for (candidates are labelled `his_words_retrieval_candidates_unreviewed`); recall, understanding and application (every unit is `NOT_RUN`); completeness of the knowledge.

Register: `registries/knowledge_assurance/UNIT_TRACEABILITY.jsonl` (per unit) and `TRACEABILITY_SUMMARY.json`. Regenerate with `scripts/ka_register.py`.
