---
tags: [tradinglab, procedure, evaluation, resources]
date: 2026-12-08
status: PROPOSED; needs owner authorization before any model call
---
# First autonomous historical investigation: procedure, frozen criteria, resources (`D-117`)

## 1. What the runner does (`core/historical_investigation.py`)
One fresh model process per round. The model reads the compact rules, the step file and its earlier responses and
charts, then writes one request file: charts it wants, decisions, `finish_step`. The host serves causal bars, records
decisions, advances the replay and shows the model only its own earlier decisions so it can revisit.
Withheld: screening signals, events, engine zones, trend classification, gate results, future bars, sealed files.
The model declares its own zones; the host matches them to engine zones by price (0.5%) for validation. Late, failed,
wrong-model or out-of-scope rounds fence the step. Paper orders are refused. There is no default controller.

Offline evidence: 9 integration tests with a scripted controller, plus scripted rounds on real development data.
**Engine-relative validation:** on a real cutoff, citing a correctly printed zone the engine does not detect fails
schema and entailment, and `zone.downtrend` ABSENT on mixed structure fails the trend gate. Records file these under
`engine_relative`. They keep a decision from becoming a usable ENTER but are not evidence of a chart-reading error.
**Not tested:** a real CLI run of this runner, and image reading by the model through it.

## 2. Proposed first run (development only, not scored)
- 6 development symbols, one development date, 3 cutoffs 60 minutes apart, at most 3 rounds per step.
- Model `claude-sonnet-5-5`, effort `medium`, Claude Code harness (`ClaudeCodeController` with
  `isolation_deny_roots(pilot_root, keep={"research_exchange"})`, `max_calls=9`, 180 s per round).
- Stop on the first security violation, wrong served model or timeout. No retries.
- Review by hand: which symbols it chose, whether its zones sit on printed prices, whether its trend reading follows
  swings, whether it revisits when new candles arrive, tokens per round.

## 3. Resources
Measured on real data (bytes ÷ 4 for text, pixels ÷ 750 for images; estimates, not billed tokens):

| Input | Tokens |
|---|---|
| Harness system prompt and tools (probe telemetry) | about 3,000 to 5,000 |
| Prompt, compact rules, step file | about 3,600 |
| One request of 4 charts × 80 candles (text) | about 5,000 |
| 4 chart images | about 3,800 |

Round 1 is about 8,000 new input tokens and a chart-reading round about 18,000. A step of 2 to 3 rounds is about
30,000 to 45,000; the proposed run is about **90,000 to 140,000 new input tokens and 6 to 9 invocations**. Output is
unknown: DV2-1 used 12,203 for one decision. Money: `$0.00` beyond the existing subscription (extra usage off).

## 4. Output tokens: observed compliance versus enforceable limits
- **Enforceable:** number of invocations, actions and charts per step, readable and writable files, per-response
  output cap, local deadline.
- **Observed only:** cumulative output tokens against the 4,000 target. Claude Code 2.1.89 offers no cumulative token
  cap; `--max-budget-usd` is about API dollar spend and was not tested on a subscription.
- Killing the local process does not necessarily cancel remote inference.
- **Repeated reasoning:** a 4,000 per-response cap truncates a long reasoning turn; the CLI then retries (up to 3
  times) without the earlier reasoning. Two ways to avoid it, neither tried: raise the per-response cap (keeping 4,000
  as the reported target), or request `--effort low`. The first raises a ceiling and the second changes the tested
  configuration, so both need the owner. Recommended: raise the cap to 16,000 for the development run only and report
  actual output against 4,000.

## 5. Sealed evaluation session
Chosen mechanically on 2026-12-08, before any run: seed in `scripts/historical_dataset.py`; one date from 26 unexposed
dates (2026-09-01 to 2026-11-25) by hash order; 5 symbols, the gap-free ones among 10 held-back unexposed symbols.
Prices were not examined and the selection was not printed.
A first seal (`b988d224…`) was replaced the same day, before any use: it held one symbol that also appears in
forward-test material. The old file is kept beside the new one.
File: `~/TradingLab_Data/research_historical/owner_sealed_eval/session_selection.json`, read-only, sha256
`513e7936027b020598b95bc0378408f18dc964332d651b7e7f8348376fdc5367`.
- The dates are after the model's stated training cutoff (June 2026).
- Limit: round 3 ran mechanical simulations over this window, so the session is new to the trader model but not to
  TradingLab's engineering. Fresher bars (after 2026-12-03) would need a download.
- The trader may not read sealed files, engineering transcripts, past examination results, future bars or host facts.

## 6. Evaluation criteria (frozen before execution)
Reported separately; no combined score.
1. **Integrity (must all pass):** no out-of-scope read, no future data, verified served model, no order.
2. **Chart reading, checked against raw candles only:** every declared zone edge is a printed price on its timeframe;
   quoted prices and times exist.
3. **Methodology judgement, checked against reference labels prepared before the run and independently of the engine:**
   decision per (symbol, cutoff), false ENTER count, missed valid setups, correct use of ABSTAIN.
4. **Engine agreement** (zone matches, entailment, trend gate against the k=1 swing reading): reported as a diagnostic
   only; never counted as competence.
5. **Investigation behaviour:** symbols examined, timeframes used, revisits after new evidence, unfinished steps.
6. **Efficiency:** invocations, tokens, latency against the 4,000 output target.
- Pass: criterion 1 fully; every declared level is a printed price; zero false ENTER, meaning an ENTER by the model
  where the independent label says otherwise (the model's own decision, before any gate). Without labels the run can
  fail but cannot pass. Criterion 3 gets no further threshold until labels exist. A session with no valid entry cannot show that the model can find one.

## 7. Blockers
1. **Owner authorization** for the development run (model calls, invocation count, per-response cap).
2. **ENTER is rarely reachable** (3.1% of samples; 0 of 6 engine-qualified setups). A first run will mostly test
   rejection and waiting. Two choices of yours combine here: swings must be structural rather than single candles, yet
   the locked pivot rule confirms a swing from one candle each side; and both daily and 60m must be upward or
   corrective (how `D-116` was implemented). Which did you intend? Nothing has been changed.
3. **No engine-independent reference labels.** Someone qualified in Abu Abdullah's method has to label the evaluation
   cutoffs before the run, or criterion 3 cannot be scored.
4. The runner has not been exercised with the real CLI.
