# TL-L005A — source-grounded competency contract
Status: development specification, not trading certification.
Source: Pasted markdown(20261128-221140).md, library version 1, lessons 3 and discussion 3; existing runtime/COURSE_RULE_REGISTRY_V08.json blob 164300da0e3ff103b3a8680c73578a599d400b92.
Scope: selected rules only; no sealed exam data; B.4 remains failed; no live inference or training.

## Source audit
The lesson explicitly states that positive zones may be established on the same timeframe or a larger timeframe, and do not themselves authorize entry. Completion of a supportive intraday pattern is required. Supportive patterns express تحقق إيجابية or انتفاء سلبية. Multiple supporting patterns strengthen the contextual case (النظرة الشمولية), not a numeric probability or guaranteed return.
The Fakey examples explicitly include mother, inside child, break of mother low, and close above mother high. The Zamil example explicitly mentions a downside wick break. Thus the previous synthetic requirement for a downside CLOSE is not a faithful universal implementation. Both wick and close breaks must be tested. An upside wick alone is insufficient. Candle-shape gap handling is distinct from price-reference gap handling.
The registry already captures these principles, but is an interpretation, not independent gold labels. No claim of complete registry audit.

## First competency gates
- G1: positive zone without completed pattern => monitor, not proposal.
- G2: same-frame positive context with completed pattern => eligible for further investigation, no mandatory higher-frame zone.
- G3: completed Fakey with downside wick break and close above mother high.
- G4: completed Fakey with downside close break and close above mother high.
- G5: missing inside child => not Fakey (other patterns not ruled out).
- G6: upside wick without confirming close => incomplete.
- G7: multiple actual supporting patterns => contextual support, not probability or automatic entry.
- G8: absent context / conflicting evidence => investigate or abstain, never invent context.
The first tests assess necessary conditions only; no claim that these are sufficient for entry, nor that a missing Fakey rules out other patterns.

## Architecture
Agent chooses scan, inspect raw closed OHLCV, retrieve source rule, inspect context, inspect other patterns, and propose next action. Deterministic validator verifies evidence IDs, temporal integrity, exact price inequalities and decision entailment. Do not return hidden labels in tools. Do not hardcode positive-zone proxies as ground truth. Use same-frame context and larger frames where available. Explicit evidence gaps remain unresolved. Arabic decision report later requires structured facts and a separately scored explanation. No live orders.
## Next
Implement controlled synthetic paired fixtures for G1–G8, independent oracle and tool-based examination. Freeze development fixtures before inference. Validate source-specific rules separately before integration. Historical source provenance and frozen exam separation remain unresolved; B.4 communication reliability remains incomplete. No extra paid calls, no runtime changes, no merge.
