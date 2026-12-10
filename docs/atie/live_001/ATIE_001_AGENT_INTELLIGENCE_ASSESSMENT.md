# ATIE-001 agent intelligence assessment (first live smoke test)

Basis: one run, 30 ticks, no trades, development smoke test. This is the preparer's reading of the transcripts and mechanical counts, NOT independent validation; every item marked UNREVIEWED needs the review package. Dimensions are separate; P&L is not used.

| Dimension | What the evidence shows | Status |
|---|---|---|
| Perception: numbers and times | 4 of 4 spot-checked prices and percent moves match the data exactly; candle ids it cited exist | partial, sampled |
| Perception: structure, trend, zones, breakout/retest chronology, candle patterns | Used the engine's D-116 structure, areas, shapes and nearby outputs; no recomputation done. It twice reported D-116 states that differ between frames (daily down, 60m undetermined) and handled them as the tool defined | UNREVIEWED |
| Knowledge application | Asked for the registry 27 times and applied the disqualifier/requirement vocabulary consistently in its reasoning; only 3 knowledge searches, no citations produced (no entries), so semantic support and relevance of retrieved knowledge are unassessed | UNREVIEWED, thin evidence |
| Investigation | 159 requests over 28 ticks, escalating from overview to structure to nearby to candles; used MISSING_EVIDENCE 12 times and followed with requests in later ticks; 3 oversized requests refused | positive on process, quality UNREVIEWED |
| Decision-making | 0 entries; justified no-trade reasons given each tick, mostly mandatory disqualifier present or no trigger. Missed valid opportunities: not determinable. Unjustified abstentions: none identified by the preparer, review needed | UNREVIEWED |
| Position management | no positions | NOT EXERCISED |
| Autonomous operation | 30/30 ticks, 0 interventions, 6 malformed (5 recovered via one repair, 1 lost tick), 0 gate rejections, 0 budget or context terminations | MEASURED |

Conclusion allowed by the evidence: the integrated loop ran an autonomous five-session replay end to end with a real model, within budget and without human help, using tools in a purposeful way and declining to trade for stated, rule-based reasons. Not shown: that it can find, qualify and manage a valid entry, cite knowledge correctly, or that its no-trade decisions were right. A second run, if authorized, should not start before the owner decides how to treat the entry path never being exercised.
