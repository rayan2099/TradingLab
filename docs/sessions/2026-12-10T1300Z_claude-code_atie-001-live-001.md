# Session note: ATIE-001 preflight and live smoke test
- UTC 2026-12-10T13:00Z. Agent claude-code. Branch `atie-001/autonomous-examination`, run head `90a3dc1`.
- IMPLEMENTED/TESTED: preflight items 1-8 (`docs/atie/ATIE_001_PREFLIGHT_REPORT.md`), 56 atie tests, core 385, runtime 59, practice 40.
- TESTED live: one run, USD 0.2079, 77 calls, 30/30 ticks, no trades. UNVERIFIED: entry path, management, citations, all judgments.
- Command: `python -m atie.run_examination --mode live --auth-id ATIE-001-LIVE-001 --model-config atie/model_config_deepseek_flash.json --cap-usd 0.50 --max-calls 105 --symbols AAPL,MSFT,NVDA,AMZN,META,GOOGL --sessions 5 --accept-smoke-test --out <new dir>` (authorization consumed).
- PTDP: every entry path goes through the gate; none was attempted.
