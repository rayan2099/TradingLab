---
type: erratum
status: FAILED (a data-handling flaw in ATIE-001-LIVE-001, recorded; evidence NOT rewritten)
---
# ATIE-001-LIVE-001 erratum: early close treated as a full session

**Flaw.** The run treated 09:30 to 16:00 ET as the regular session on every weekday. 2026-11-27 closed at 13:00 ET. The frozen V1 engine `normalize_rth_bars` filters a fixed 570 to 960 minutes, and the vendor 15m file includes post-close prints, so bars from 13:00 on were presented as regular bars (AAPL volume fell from 2.9M at 12:45 to about 3.5K by 13:45).
**Affected.** Ticks 11-27 13:30, 14:30 and 15:30 ran on post-close data. A grep of the model-visible transcripts found 15 of 30 ticks citing 11-27 bars from 13:00 on (11-27 x3, 11-30 x5, 12-01 x1, 12-02 x6). The window rule (26 bars per session) wrongly accepted 11-27.
**Not affected.** The vendor daily bar for 11-27 looks consistent with a regular session (an earlier claim that it was invalid is withdrawn). The run made 0 trades, so no P&L was contaminated.
**Consequence.** The run is a DEVELOPMENT_SMOKE_TEST of mechanics only; behavioural observations for the affected ticks are not usable as evidence of judgement.
**Preserved untouched.** `window_freeze.json`, committed reports, `SHA256SUMS.txt`, transcripts. The examination is NOT rerun.
**Fixed offline (commit e0b482a and later).** `atie/calendar.py` (explicit NYSE table; early closes 2025-07-03, 2025-11-28, 2025-12-24, 2026-11-27, 2026-12-24), `SessionFilteredMarket` in `atie/replay.py`, calendar-aware ticks and eligibility, stub-path window counted by sessions. Tests: `atie/tests/test_calendar_and_mechanics.py`, using dates outside the ATIE-001 window.
**Not fixed.** The frozen V1 engine function itself (V1 stays frozen); the filter wraps it.
