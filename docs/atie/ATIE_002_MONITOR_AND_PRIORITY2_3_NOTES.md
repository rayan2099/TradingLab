---
type: notes
status: SUPERSEDED for the monitor by ATIE_002_POLICY_DESIGN_AND_CAPABILITIES.md (monitor is now wired into the loop, default OFF). Priority 2 and D-116 notes still apply.
---
# ATIE-002 notes: monitor layer, Priority 2 inventory, D-116 status

## Monitor (`atie/monitor.py`)
At each completed 15m bar, for each symbol, it reads the existing `volume` (rank 1 within the op's own lookback, no multiplier) and `structure` (D-116 at 60m, state change) ops. Events are neutral measurements with op, parameters and cutoff, plus a fixed label saying they are not trade signals. `assert_neutral` rejects trade-shaped keys. Bounded queue (40), dedupe by symbol, kind and candle, a freshness horizon, and counted missed events (expired or evicted before delivery). The ledger keeps discovered, delivered, first investigated (latency), qualified and executed separate, and records whether discovery was event-assisted or agent-initiated. Not done: wiring into the tick loop, between-tick wake-ups, cost accounting per event, more event kinds (shape completed, close across an area boundary). Those need the owner's go-ahead on how the agent should be woken.

## Priority 2 inventory (no detectors, no thresholds added)
Available now through existing ops: `pivots` and `areas` (previous swing-low zones as candidate origin candles with close history), `breaks` and `candle_history` (closes across a level, retests, later touches), `volume` (rank, ratios), `shapes`. Needs work: a retest listing keyed to a chosen swing low, and a view tying a volume candle to the zone it created. Methodologically unresolved: numeric definitions of "prominent buying candle" and "broken bearish candle zone"; none is documented, so none is implemented.

## D-116 status (Priority 3)
The `structure` op already returns D-116 labelled "owner-approved V1 operational definition", approved for 60m and daily only; on 15m it labels itself outside the approved frames. In ATIE-001 the agent used its output as a trend gate on most ticks, so it is already acting as the working trend reading. It has not been independently verified, and I have not replaced or activated anything further. Explicit owner approval and independent verification are still required before it formally replaces the current trend policy.

## "2R"
Read as the existing seller-clearance policy judged by the agent; no mechanical reward-to-risk gate exists. Gross, net and seller-clearance R are reported only (`atie/economics.py`). No new gate was added.
