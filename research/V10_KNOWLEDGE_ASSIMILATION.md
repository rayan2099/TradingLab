# v0.10 knowledge assimilation — stage 1

Run locally with Python 3.11+:

    python knowledge_v10.py --root "$PWD" --out knowledge_v10_run01

The SQLite connection is read-only. No model calls. Outputs contain private
Telegram content and must remain local; do not commit them.

- classification.jsonl: one row per recognized expert message, including reserved rows.
- candidate_evidence.jsonl: ranked lexical candidates, verbatim text and bounded
  reply context (depth 4, max 80 messages). Direct parent chart links are distinct
  from other candidate thread links.
- coverage.json: aggregate counts, overlapping topics, unknown mastery.

B001/B002 source messages, replies, duplicate image hashes and connected reply
components are excluded. B003, if present, is also reserved. This is not proof
of near-duplicate or same-event isolation. Reserve fresh B003 before semantic
assimilation, and rerun the classification using the frozen split. Do not select
holdout examples from evidence already reviewed for learning.

Review candidates against course rules, preserve expert and message IDs, distinguish
definitions from examples and exceptions, reject unresolved links, and require
human semantic approval. No rule is approved by lexical matching. Coverage is not
mastery. Keyword filters may miss spelling variants and implicit explanations.

Next gates: inspect aggregate report; reserve held-out threads; audit precision and
recall using stratified samples including unclassified messages; adjudicate
source-linked rules; integrate vision and reasoning; freeze model/prompt/rules;
run clean benchmark with independent gold; report abstentions and critical errors.
No live trading or profitability claims.
