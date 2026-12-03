# Round 2 protocol: 30 blind analyst sessions (pre-registered 2026-12-03, before session 1)

Purpose: measure **my own chart reading**, separately from the coded engine, on development data I have
not looked at bar by bar. Code: [`practice/round2.py`](../../practice/round2.py), blind mode of
[`practice/replay.py`](../../practice/replay.py).

## Selection (`python -m practice.round2 select --seed 20261203`)
- Period A sessions 2026-07-01 → 2026-09-24, so every hold ends before October (Period B is spent and untouched here).
- Removed: the four demo dates and the three sessions after each.
- **One symbol per date.** The 22 stocks are correlated, so two symbols on one date would leak market direction.
- Symbol drawn at random among those whose previous close sat near an engine buyer zone. **This filter is itself a hint** that a zone is nearby; the zones are not shown to me.
- 30 symbol-days from 48 eligible dates. Selection file sha256 `80b519b93be2ac7440ff9fc5f2fba18f50d5e42bf27f6a0af644b221fa279454` (private).

## Blind replay
- `init --blind` shows weekly and daily charts of closed bars only, with **no engine zones, patterns or decisions**.
- `step` reveals 15m bars (plus a 5m view) and **refuses** unless the latest journal entry is my decision at the current cursor (`decide`). This is enforced in code, which fixes the round 1 JPM void.
- A decision is `wait`, `cancel`, `exit_next_open`, or a **standing order** («إغلاق أعلى L», stop S, 2R, optional expiry). A standing order logged first covers the bars until it triggers or expires.
- Nothing after the session's last bar is displayed. A trade still open is resolved afterwards by `round2 resolve`, sealed until all 30 sessions are done.
- I run the sessions in date order. Later daily charts can show how an earlier symbol moved; decisions already in the hash-chained journal cannot change.

## My frozen trading rules (reading hypotheses H1–H4 from the teacher-example study, not engine parameters)
1. Before the open: from the weekly and daily charts, write the one or two buyer zones I would trade and the seller zone above.
2. Enter only on a completed 15m bullish pattern from the teacher's list, at my zone.
3. Entry order: buy at the next open after a 15m close above the pattern line (the high of the engulfed, selling or volume candle).
4. **Stop at the structural low**: the day low, base low or reaction-candle low, not the micro-low. Maximum 3 %. I avoid stops inside ordinary 15m noise.
5. Target 2R. At most one trade per session. No entry decided on the opening bar alone.
6. Hold up to the close of the 3rd following session: stop first if stop and target share a bar, otherwise time exit.

## Accounts and reporting
- SAR 1,000, 1 % risk per trade, trades in chronological order, zero commission, plus the minimum-fee scenarios from round 1.
- **5 % drawdown halt:** the account freezes once equity is 5 % below its peak. Later sessions are still read but reported separately, as "post-halt".
- Engine v1 and v2 are computed afterwards on the same 30 symbol-days and the same hold window, from this commit.
- Until resolve, I do not open the round 1 Period A trade lists or review rows (`periodA/trades_*.json`, `review_rows.json`).
- **Contamination disclosed:** I saw Period A *aggregate* statistics in round 1 (for example, opening-bar entries and tight stops did badly). Rules 4 and 5 partly reflect that.
- About 10–20 trades are **descriptive only**. They cannot show that I beat the engine or that any edge exists.

## Deviations recorded after the run (see ROUND2_RESULTS)
- **"2R must fit below the next seller":** applied from session 1, but not written into the frozen rules above.
- **INTC 3 Aug:** the stop used the pattern low, because the structural day-low stop exceeded 3 %.
- **Decision granularity:** "wait" decisions often covered several bars (median 6). No bar was revealed without a prior decision.
