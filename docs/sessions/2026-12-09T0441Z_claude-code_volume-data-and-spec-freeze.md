---
type: agent-session
status: TESTED (synthetic) / VERIFIED (data integrity); no hypothesis run
---
# Session — 2026-12-09T0441Z / claude-code / data acquisition and specification freeze (D-132, D-133)

- Branch / starting commit: `tradinglab/v1-integration` / `055b023`
- Ending commit: the commit that adds this note (local only, not pushed).
- Objective and scope: acquire consolidated 2020-2023 data within $0.00 and the 5 GB floor; apply the owner's consolidated amendments; implement and synthetic-test the study; stop before any run.
- Sources and configuration: Alpaca market data (free Basic plan, `sip`, raw, `asof=-`) and read-only reference lists. No model call.
- Dataset partition / leakage checks: partitions by folder; loader cannot read a later partition than asked; zero rows outside partition. No return, outcome or event count looked at. Sealed material not opened.

## Completed work
- VERIFIED: 8 partitions, all file hashes match, no duplicates or invalid bars, regular-session volume is at most 98.5% of daily volume.
- TESTED (synthetic): `python -m unittest core.test_volume_study core.test_volume_study_run core.test_acquire_volume_study` (38 OK); full core suite 250 OK, 1 skipped; practice 10 OK.
- Found and fixed: the first downloader dropped the 16:00 bar; the amendments required keeping it. Restarted before any intraday file existed.

## Evidence
Manifest `registries/volume_study_data_manifest.json`. An early probe run was stopped and restarted once; the run log stays in the private data folder. A session restart interrupted the download once; it resumed from checkpoint.

## Unresolved issues and next executable action
See [next actions](../../NEXT_ACTIONS.md). Open: two split records show no price change on the ex-date; companies absent from every list remain invisible.

## Closeout
No secrets or market data committed; no order; no PTDP activation; no push or merge. `scripts/p0_and_8cases_inspect.py` left untracked.
