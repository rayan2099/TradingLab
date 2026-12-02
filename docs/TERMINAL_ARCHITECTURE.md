# TradingLab Terminal — experimental environment
Status: IMPLEMENTED initial replay shell on feature branch; test execution UNVERIFIED at initial connector commit. Separate from the frozen evaluation configuration.

## Run
Use Python 3.11+ from repository root. Prepare a private JSON manifest (array of objects with market US/SA, symbol, absolute path to existing authorized dataset.json, sha256 of raw file). Dataset uses existing runtime ScheduledPlatform schema: symbol, source, sessions with UTC millisecond start/end, rows with t,o,h,l,c,v at 5-minute intervals. Saudi files additionally require market SA. Never commit licensed data or secrets.
Run:
`python terminal/server.py --manifest /private/manifest.json --cutoff UTC_MILLISECONDS --journal /private/new-session.jsonl`
Open http://127.0.0.1:8777 and enter the session token shown locally. Tests: `python -m unittest discover -s terminal -p 'test_*.py' -v`.
The 20-symbol watchlist is a target universe, not a claim of loaded data. Missing data is disabled; no fabricated bars. Weekly unsupported until calendar integration. Rendering uses dependency-free SVG initially.

## Agent interface
Bearer token required. GET /api/stocks, /api/readiness, /api/chart?symbol=US:AAPL&frame=5&limit=120. POST /api/action with op advance, halt, analysis, zone, trendline, paper_intent (last four require symbol). Intent records are not fills or validated methodology. One shared UTC clock, completed bars only, existing ScheduledPlatform and volume_rank reused. Append-only journal with hash linkage (not tamper-proof). Run one isolated instance per agent; no future files or reference answers in agent workspace. Local loopback is not a production security boundary; enforce process/container isolation before blind exams.

## Live preparation
Same provider-independent closed-bar contract should be fed by authorized read-only live market adapters, exchange calendar, feed provenance and freshness, gap/duplicate/revision detection, reconnect and reconciliation. Shadow sessions must use observed timestamps, not replay advancement. No brokerage adapter or order route exists. No live feed connected. Readiness endpoint fails closed. Before paper fills integrate existing runtime/paper.py, correct next-bar execution and gap assumptions, currency segregation, risk gates, idempotency, persistent halt and audit. Before any real execution require independently met ACCEPTANCE_CRITERIA, broker/exchange eligibility, verified operational controls and explicit owner authorization. No credentials in agent process. No risk policy changes.

## Next
Run regression and HTTP isolation tests; integrate real authorized datasets and runtime investigation; add chart overlays, weekly calendar, per-agent sessions and evaluator isolation; integrate paper simulator and live read-only adapter. No B002/B003 access; no examination credit.
