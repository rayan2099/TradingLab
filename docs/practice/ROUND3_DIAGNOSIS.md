# Why the results were poor: six hypotheses checked (round 3, 2026-12-03)

Written before any new stock or period was looked at.

**Evidence base**
- Rounds 1–2.
- The teacher-source check in [METHOD_TAXONOMY](METHOD_TAXONOMY.md).
- `python -m practice.round3_diag` on the 22 stocks, 2026-07-01 → 11-30. That data was already spent in rounds 1–2, so **every number below generates hypotheses and proves nothing**. Nothing here was used to tune a rule.

**Short answer.** The main causes are the first, second and fifth hypotheses:
- **Incomplete understanding:** we applied the method to the wrong kind of stock and situation.
- **Wrong zones:** zones and signals are so common they carry no information.
- **Inaccurate implementation:** for example, the stop.

An absence of edge cannot be ruled out, and nothing so far could have shown one. Changing country is not the fix. Applying the method where the teacher says it applies is, and US speculative momentum stocks fit that.

## Results of the engine's own diagnostics (spent data)
| Measure | Value |
|---|---|
| Symbol-days, 22 stocks, Jul–Nov | 2,332 |
| Days the engine says price is "at a buyer zone" | **80 %** |
| Days with at least one engine buy signal | **70 %** |
| Days that closed ≥ +3 % ("big up days") | 8.7 % |
| Share of signal days that were big up days | **6.3 %**, *below* the 8.7 % base rate |
| Big up days that had a signal (any time / before noon) | 51 % / 35 % |
| Day's top gainer among the 22 that had a signal | 48 % |
| Mean move from the first signal to the close | −0.03 % |
| Days that were "momentum days" at 10:30 (up ≥ 2 % and above the 15m 200-bar average) | 10.5 % |
| …of which closed ≥ +3 % | 55 % |
| Period A v1 stop-outs (touch rule) | 90 |
| …that never *closed* below the stop and went on to reach 2R | **14** |
| Period A v1 mean R: touch stop → close-below-stop rule | +0.20 → +0.31, but 76 losses go beyond −1R (worst −6.2R) |

## The six hypotheses
| # | Hypothesis | Verdict | Evidence |
|---|---|---|---|
| 1 | **Incomplete methodological understanding** | **Supported, the largest cause** | See 1 below |
| 2 | **Incorrect identification of meaningful zones** | **Supported** | See 2 below |
| 3 | **Excessively rigid interpretation** | **Partly.** Rigid where it should flex, loose where it should be strict. | See 3 below |
| 4 | **Incorrect contextual reasoning** | **Supported** | See 4 below |
| 5 | **Inaccurate implementation of the teacher's rules** | **Supported** | See 5 below |
| 6 | **No sustainable edge** | **Open.** Neither shown nor excluded. | See 6 below |

**1. Incomplete methodological understanding.**
- AA's own selection steps were never part of the test:
  - speculative stocks with momentum now (`g#24328`);
  - above the 15m 200 MA (`g#25237`);
  - working from the top-gainers list (`g#2121`, `g#5464`);
  - market quality (`g#24328`).
- The 22 mega-caps give a momentum day on only 10.5 % of days. «النظرة الشمولية» was coded as a count of overlapping zones, but AA means different reasons at one price (`g#25237`).
- The uptrend, his zone 1 and "the backbone", is not a zone in the engine at all.

**2. Incorrect identification of meaningful zones.**
- Zones are found on 80 % of days and signals on 70 %.
- Signal days are *less* likely than average to be big up days, and the move after a signal averages zero.
- On this evidence the coded zone plus pattern carries no information about which day will move. That matches round 1: 1,175 of about 1,430 symbol-days were "at a zone".

**3. Excessively rigid interpretation.**
- **Rigid:**
  - fixed 1 %/3 % thresholds that mean "strong buyer" on KO and "an ordinary day" on AMD;
  - a fixed 2R;
  - always buying the next open;
  - a stop on a touch.
- **Too loose:** there is no selection, so it trades nearly every day.
- My round 2 reading was far more selective (5 trades in 30 sessions). That points to selectivity and context as what is missing, not looser rules.

**4. Incorrect contextual reasoning.**
- There is no market-context or "what is this stock doing today" layer.
- In round 1, buying in a daily uptrend did *worst* on these names. That fits mean-reverting mega-caps, not the momentum names AA trades.
- Each zone is judged alone, not as a story across timeframes.

**5. Inaccurate implementation of the teacher's rules.**
- **Stop:** AA exits on a close below the low of the candle that broke the level (`g#25823`). The engine stops on a touch. 14 of 90 Period A stop-outs were wicks that later reached 2R. The close rule also produces losses beyond 1R, so position size must allow for that.
- **Entry:** the engine takes the next open; AA allows a retest or batches.
- **Other people's rules mixed in:** the time stop and some zone grading come from Mod and course B, not AA.
- **Thresholds not verified:** weekly 10 % and 1h 3 % could not be found in the primary material.

**6. No sustainable edge.**
- No run's mean-R interval has excluded zero.
- The teacher's public record shows mostly winners, so it is subject to survivorship bias.
- The method has never been tested in the setting it describes: a speculative momentum stock, a strong higher-timeframe zone, an intraday pattern, a close-based stop.
- Round 3 tests that. If it fails there, "no edge as practised" becomes the leading explanation.

## Why changing market is not the answer
AA says candles and volume work in every market (`g#25223`). His US students trade US top gainers (`g#4019`, `g#4221`). The relevant difference is **which stocks and which days**, and the US market has plenty of speculative momentum names. That is what round 3 tests, on authorized Alpaca SIP data.
