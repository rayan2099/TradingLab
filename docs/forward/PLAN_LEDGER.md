# Pre-session plan ledger (forward paper trading)

Each row is the sha256 of a private pre-session plan (`~/TradingLab_Data/forward/<track>/<date>/PLAN.md`).
The plan itself stays private because it names symbols. The commit time of the row is the proof that the
plan existed before the US open (14:30 UTC, or 13:30 UTC from the US summer-time change in March).
A plan whose row was pushed after the open is excluded from the evaluation track (late-plan rule).

| Session date (US) | Track | Plan sha256 | Written (UTC) |
|---|---|---|---|
| 2026-12-03 | learning (shakedown) | `8f64f93f9b05ff8656a6a8d5e87340d3a3d6100e03f640492f7b5da82a9e37db` | 2026-12-03 10:11 (pushed in ed2a443) |
