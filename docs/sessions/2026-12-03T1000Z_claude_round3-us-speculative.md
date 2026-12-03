---
type: agent-session
status: TESTED
---
# Session — 2026-12-03 / Claude / round 3: the method on US speculative top gainers

- **Branch:** `claude/project-thread-bvavvt` (continues PR #11).
- **Objective:** the owner's round 3 mandate:
  - separate universal / teacher / market-specific / engineering / my-interpretation rules;
  - test the six hypotheses for poor results;
  - continue as a discretionary research trader on Alpaca SIP data, with a wider universe and fresh periods.
- **Leakage controls:**
  - Telegram read only through `HoldoutGuard`.
  - B001/B002/B003, the blind ZIPs and `_quarantine` were not opened.
  - The 22-stock Period B was not reused.
  - Universe chosen on Apr–Jun data only.
  - Protocol, code and engine v3 frozen (83cd12f) before any new symbol was fetched.

## Completed work
- [METHOD_TAXONOMY](../practice/METHOD_TAXONOMY.md), [ROUND3_DIAGNOSIS](../practice/ROUND3_DIAGNOSIS.md), [ROUND3_PROTOCOL](../practice/ROUND3_PROTOCOL.md) (with Deviations), [ROUND3_RESULTS](../practice/ROUND3_RESULTS.md), [DECISION_LOG D-089](../../DECISION_LOG.md).
- 8 Dev practice sessions with outcome review. They produced I-a..I-d, my category-I rules for Eval.
- 30 Eval blind sessions, engine runs v3/v2 with and without the halt, random baselines, and the teacher's recall test.

## Evidence
- `python3.11 -m unittest practice.test_practice`: 10 tests OK.
- Selection sha256: Dev `a77fcbca…`, Eval `3362324d…`, fixed before any session.
- Data: Alpaca SIP free historical feed, 444 MB, private.
- API cost: USD 0. No purchases, accounts, trials or live orders.

## Unresolved issues and next executable action
- Hypothesis 6 is open for the method and leads for the engine as coded.
- The discretionary sample is 6 trades and fragile to the exit rule.
- Next: forward blind sessions (see NEXT_ACTIONS round 3).

## Closeout
No market data, symbol lists, journals, charts, teacher media or transcripts committed.
