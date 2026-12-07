---
tags: [tradinglab, session, forensic, root-cause, pilot-a01]
date: 2026-12-07
status: OFFLINE_FORENSIC_AUDIT_ZERO_SPEND
---
# Session Note — Post-A01 Offline Forensic Root-Cause Investigation

## Scope & Preservations
- Preserved commit `f992c6c`, transcripts, `core/role_b_file_exchange.py`, security controls, and frozen reference labels untouched.
- External expenditure: **`$0.00`** (offline forensic investigation only; zero inference, zero training, zero benchmark expansion).

## Key Forensic Findings (`ERR-020`, `D-107`)
1. **Part A (`6` cases) had zero perception/schema/trap failures (`1.0` entailment, `0` trap FPs):**
   - `A01-CASE-06` (`SITM`): `core/deterministic_engine.py#L453` (`ltf_bars[-max(len(pat["sequence_bars"]), 8):]`) credited `BZ-1 [673.1, 690.0]` from a pre-breakout `16:30 UTC` bar (`low=684.98`) even though `BZ-1` broke at `17:30 UTC`, had `htf_retested=False`, and `PAT-FAKEY-1` (`low=698.01`) formed completely above `690.0` (Reference/engine defect, NOT an AI error).
   - `A01-CASE-05` (`AMZN`): Disputed discretionary vs deterministic interpretation (`60m` `13:30` false break + bearish engulfing + `volume.below`, `4` visits to `BZ-1`, `+$0.01` close, `+0.645%` to `SZ-1` vs deterministic `2.274R >= 2R`).
   - `A01-CASE-01` & `CASE-03`: Precedence ambiguity between `ABSTAIN` (`>8%` wide zones) and `NO_TRADE` (visually detected `60m` negative signals).
   - Authored full Arabic teacher/owner adjudication guide in [docs/PART_A_ARABIC_ADJUDICATION_REPORT.md](../PART_A_ARABIC_ADJUDICATION_REPORT.md).
2. **Part B (`session_1` `2` missed `US:LEU` setups) were 100% infrastructure/coverage artifacts — ZERO reasoning misses:**
   - `export_terminal_slice` (`core/pilot_a01.py#L132-135`) dropped any day with missing 5m bars (`LEU.json` had `0` rows on `2026-08-26`, `CDNL.json` `0` rows on `2026-09-10`, `SWMR.json` `0` rows on `2026-08-12`). Role B accurately abstained on `US:LEU` for missing `2026-08-26` bars.
   - `run_part_b` also exhausted `max_wakeups=6` at `13:15 ET`, so Role B never woke up at `14:45 ET` or `15:30 ET`.
3. **Computational Audit across all `37` transcripts (`56,843,316` total input+cache tokens, `88.4%` cached):**
   - `6,589,632` uncached input + `50,253,684` cache read + `1,230,799` output; `938` `read_file` (`135` methodology chunks, `374` PNGs) + `157` bash calls.
   - Driven by: Antigravity's `~11.5k` per-conversation harness + quadratic $O(N^2)$ sequential tool replay, amplified by our controller spawning `37` fresh conversations (`RoleBController.invoke_once`), allowing `30`-action PNG batches (`360s` timeout in `322b53db` & `426530d6`), and dropping timed-out conversation tokens (`181,956` in + `90,038` out in `A01-CASE-03`; `512,503` in + `47,445` out in `session_2` `322b53db`) in result summaries.
4. **Minimal Discriminating Next Experiment (`H1`, unexecuted):**
   - Step 0 (`$0.00`): Owner/teacher adjudicates the `6` Part A cases via [PART_A_ARABIC_ADJUDICATION_REPORT.md](../PART_A_ARABIC_ADJUDICATION_REPORT.md).
   - Step 1 (requires separate budget authorization): Re-run the exact stateless `deepseek-flash` exam on frozen `TL-EXAM-001..030` changing ONLY `max_tokens: 1,200 -> 4,096` (`<= 36` requests, `<= 410k` tokens, **`<= $0.26` Peak worst-case**).

See [docs/FORENSIC_POST_A01_ROOT_CAUSE_REPORT.md](../FORENSIC_POST_A01_ROOT_CAUSE_REPORT.md).
