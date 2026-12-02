# PERCEPTION_FREEZE.md — TradingLab

> Frozen perception configuration after the 20-case B001 evaluation. B002/B003 remain untouched.

## Primary extractor (provisional)
**PaddleOCR** (`PP-OCRv6_medium`, `lang=en`), run in the dedicated venv `~/TradingLab_Data/pocr_venv`
(python3.11) — resolves the hardened-runtime + PEP-668 issues. API: `PaddleOCR(lang='en').predict(path)`
→ `rec_texts`.

## Measured 20-case result
| Field | PaddleOCR |
|---|---|
| Market | 10/20 (US 1 / crypto 1 / Saudi 8 / unknown 10) |
| OHLC | 8/20 |
| Timeframe | ~10/20 |
| Date/year | 3/20 |

## "Complete chart identity" — precise definition
`complete identity = symbol + market + timeframe + header OHLC` (the minimum to retrieve and align a
chart). The **date is a separate field**, required only to pin the exact bar during alignment; it is
often absent from the header region (it lives in the watermark/status bar) and is not part of
"complete identity".

The 8-OHLC vs 3-date apparent inconsistency is explained by this: the header OHLC is in the top band
PaddleOCR reads well, while the date is in a different region or absent. Cases with identity but no
date are reconstructible to within the symbol/timeframe/OHLC window (alignment narrows by OHLC, date
pins exactly).

## Confidence + UNKNOWN handling
- A field is reported only when PaddleOCR returns it explicitly; no value is inferred.
- Market is asserted only on explicit markers (TADAWUL/TASI/TickerChart, NASDAQ/NYSE/Apple, Binance/
  Tether); otherwise `unknown` (never "any Arabic char").
- The 10 `unknown` are the free-tool image-quality floor; they are NOT filled by guessing.

## Freeze
This configuration is frozen before any B002 evaluation. Any change (model, lang, preprocessing) is a
new config that must be re-evaluated on B001 first.
