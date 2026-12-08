# D-128: how the earnings restriction is applied (fixed before any result)

Source: teacher messages `g#4765`, `g#5705`, `g#5953`, `g#7445` (details in the final report).

- **Applied reading (`g#7445`):** in announcement time, a stock that has not announced is not held overnight. It is an
  exit rule: entries and same-day trading are untouched.
- **Pending (engineering definition, the source gives none):** at the 16:00 close of a session, a fiscal quarter has
  ended and its results are not yet public.
- **Exit:** a position still open on the first pending session is sold at the open of that session's last 5m candle.
- **Flagged-stock reading (`g#4765`, `g#5705`):** concerns a marking of the Saudi market. It is not mapped to US
  stocks; under that reading no trade here is affected, which equals the original result.
- **Dates:** a public earnings calendar queried by date only (no symbol sent). Retrospectively known actual dates are
  enough, because the rule asks only whether results were already public at that close.
- **Unknown hour:** both bounds are computed ("released before the open", "released after the close").
- **Unknown dates:** a stock with no calendar entry from 2026-07-01 to 2026-09-30 is marked insufficient; both bounds
  (never pending, always pending) are computed.
- Same frozen signals, configurations and costs; one trade per sweep and per stock; no parameter changed.
