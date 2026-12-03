# Running the forward experiment without constant owner intervention

Requirements for [FORWARD_PROTOCOL](FORWARD_PROTOCOL.md), as of 2026-12-03. Nothing here buys anything,
opens a subscription or touches real money.

## The daily cycle (US winter time; everything moves one hour earlier from 2027-03-08)
| When (UTC) | Riyadh | Step | Command |
|---|---|---|---|
| 21:15 or later on session day D | 00:15+ | Fetch D's bars (free SIP history needs data ≥ 15 min old) | `scripts/forward_fetch.sh D` |
| right after | | Replay session D bar by bar on one clock; every bar decided; PTDP report before any order | `python -m practice.forward open/show/decide/step ...` |
| right after | | Scan, charts and plan for D+1 from daily bars through D; hash the plan; add the row to `PLAN_LEDGER.md`; commit and push | `python -m practice.forward_scan --date D+1`, then git |
| before 14:30 on D+1 | before 17:30 | **Deadline.** A plan pushed later makes D+1 a learning-track day only | |
| fallback ~12:00 on D+1 | 15:00 | If the evening run failed: fetch, replay and plan now | same |

One evening run does both jobs. The morning run is only a fallback. A missed day never leaves a position
unmanaged: its bars are replayed in order at the next run.

## What must be in place
1. **The Mac awake and online at the run times.**
   - Keep-awake: the Claude app's keep-awake setting, or `pmset`/`caffeinate`.
   - Power connected.
2. **A local scheduled task in the Claude desktop app** that starts a session in
   `~/TradingLab_Data/code/TradingLab_v53` at about 21:30 UTC on US trading days, with the daily cycle as
   its prompt.
   - It must run on this Mac, not in the cloud: the bars, journals and credentials are private and live
     only here.
   - **I have not created it.** Creating a schedule is your decision. Proposed prompt: "TradingLab forward
     run: follow docs/forward/OPERATIONS.md for the last US session, then plan the next one."
3. **File permissions for that session.**
   - It writes to `~/TradingLab_Data/forward`, `~/TradingLab_Data/alpaca_sip_fwd` and the repo.
   - Those paths are outside the default sandbox write list. Without a change, every write needs an
     approval, which defeats unattended running.
   - Option: add those two data folders (not credential files) to the sandbox write allowlist in your
     Claude Code settings. That is a settings change for you to make.
4. **Alpaca market-data keys** in `~/.tradinglab_secrets.env` (already present).
   - Free plan; historical SIP only; no subscription.
   - Read inside a subshell; never printed or committed.
5. **Git push access** to `rayan2099/TradingLab` from this Mac (already working).
   - Plan hashes, aggregates and docs go to the PR branch.
   - Symbols, bars, journals and reports never do.
6. **Python.** `~/TradingLab_Data/vision_env/bin/python` (3.15 with Pillow) runs the harness, the scan
   and the charts.
7. **Model usage** on your existing Claude plan. One session is about 26 bars × the watchlist. No paid API
   calls are made.

## What needs you, and how often
| Item | When |
|---|---|
| Merge or comment on the PR that registers `forward-discretionary-v1` | once (the owner review the gate expects) |
| Create the local scheduled task and the sandbox allowance (items 2–3) | once, if you want it unattended |
| Read the weekly summary I post | weekly, optional |
| Decide on method v2 (from `LEARNING_LOG.md`) | only at the end of the evaluation, or if you choose |

Nothing else needs approval. Paper trades under a registered protocol get their permit from the gate.
`paper_user` mode, where you approve each trade, is not used here.

## Known operating limits
- **Integrity.** The day's bars are on disk before the replay. The protection is the harness, which shows
  nothing after the cursor, plus the hash chains. A real-time feed would remove the gap. Alpaca's real-time
  SIP is a paid plan, so it is **not** proposed.
- **Half days** (2026-12-24, 2027-11-26) close at 13:00 ET with 14 bars. They are listed in the harness's
  calendar; later ones must be added there before they happen, which is a code change recorded as a
  deviation. Holidays have no bars.
- **Splits after 2026-12-02** can make the stored history and the new fetch disagree. The scan would show a
  jump; the fix is a re-fetch of that symbol, recorded in `DEVIATIONS.md`.
- **Survivorship.** U3 was chosen on April–June 2026 data. A delisted name simply stops having bars.
- **Universe staleness.** U3 is frozen for v1. Refreshing it is a v2 change.
