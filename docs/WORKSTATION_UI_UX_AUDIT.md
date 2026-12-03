# Workstation UI/UX audit — 2026-12-03

Status: IMPLEMENTED and TESTED on the feature branch; not independently validated. This work does not change the frozen evaluation protocol, PTDP gate, simulator risk limits, or live-execution prohibition.

| Existing problem | Implemented solution | Operational benefit | Verification method |
|---|---|---|---|
| Generic hard-coded feed label. | Readiness reports exact loaded providers and historical mode. | Prevents IEX replay being mistaken for SIP or live data. | Unit assertion and browser rendering. |
| Model connectivity was ambiguous. | Model appears only when explicitly configured; otherwise it says not configured. | Avoids implied agent activity. | English and Arabic browser inspection. |
| Watchlist lacked operational context. | Rows show last revealed close, decision and provider; filters cover investigation, candidates, approval, positions and rejection. | Speeds supervision. | Three-symbol historical replay. |
| Replay completion and pending orders were unclear. | Readiness exposes completion; controls disable at completion; portfolio exposes pending-order facts. | Explains inactivity and approval consequences. | Automated test and browser inspection. |
| Portfolio omitted core risk metrics. | Snapshot derives starting capital, return, exposure, planned risk, maximum drawdown and marked P&L. | Risk-centered account supervision. | 11 terminal tests. |
| Refreshes lost common choices. | Language, symbol, speed and annotation visibility persist locally. | Reduces operational friction. | Manual browser inspection. |

## Browser verification

- English LTR and Arabic RTL rendered using the existing AAPL/MSFT/NVDA historical IEX manifest.
- Daily, 60m, 15m and 5m charts shared the same provider and revealed cutoff.
- A narrow responsive viewport wrapped controls without horizontal overflow.
- No paid model call was made.

## Known limitations

- Restart recovery, partial fills, resizable panels, drag/pan charts and richer management decisions remain unimplemented.
- Agent lifecycle still lacks a structured error/budget taxonomy; a model name is configuration metadata, not proof of connection.
- Browser verification did not exercise a real reasoning proposal or live/delayed feed.
- No calibrated probability exists; the UI continues to show it as unavailable.

