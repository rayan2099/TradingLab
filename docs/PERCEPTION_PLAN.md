# PERCEPTION_PLAN.md — TradingLab

> Specialist perception for the teacher's chart screenshots: recover structured observations without
> fabricating precision. Key design decision: **do NOT extract OHLCV from pixels** (noisy, error-prone).
> Instead OCR only the chart *identity* (symbol/timeframe/date/header), then retrieve exact OHLCV from
> an authorized data source and align.

## Verified findings (2026-12-02)

- **Tesseract OCR (system binary `/opt/homebrew/bin/tesseract`) is available and works** on the B001
  screenshots: B001-001 → `Apple inc. 1D-NASDAQ  O228.65 H229.35 L225.73 C227.37 +0.90 (+0.40%)`.
  It extracts the symbol, timeframe, and the header OHLC correctly (Arabic annotation text is garbled,
  which is expected and ignored).
- **B001 mixes chart sources**: some are TradingView US charts (B001-001 Apple/NASDAQ), some are Saudi
  TickerChart charts (B001-010). So symbol extraction must branch: NASDAQ/Apple → US OHLCV (Alpaca/
  Polygon); Saudi symbol → SAHMK.
- OpenCV / PaddleOCR / pytesseract are NOT installed; Pillow + numpy + tesseract binary are present.

## Proposed pipeline (combined workflow)

```
teacher screenshot
  → OCR header: symbol, timeframe, date, last OHLC   (tesseract; identity only, never candle pixels)
  → branch: US symbol → Alpaca/Polygon; Saudi symbol → SAHMK   (authorized OHLCV)
  → chart reconstruction (re-render from retrieved OHLCV)
  → image/data alignment (verify last OHLC matches the screenshot header)
  → deterministic feature extraction (zones.py + chart_v53: gaps, engulfing, swing, trend, volume rank)
  → deepseek-v4-pro methodological interpretation (Config E, 93.3 % with deterministic facts)
```

Only cases where **symbol, timeframe, cutoff and price are verified** against the screenshot header
are accepted; the rest are reported as unresolved (no fabricated precision).

## Distinction (exact vs estimated)

- **Exact (from API):** OHLCV, gaps, engulfing geometry, volume rank, trend, swing levels — all computed
  from retrieved bars.
- **Estimated/uncertain (from image only):** anything the OCR cannot read (Arabic annotations, drawn
  zone rectangles, teacher lines). These stay `UNKNOWN` and are never converted to precise numbers.

## Next steps (free/open-source first)

1. Stand up the OCR-header extractor (tesseract via subprocess) over B001 → recover symbol/timeframe/date.
2. For the Saudi-symbol subset, confirm SAHMK access tier (needs owner authorization for any paid tier).
3. For the US-symbol subset, retrieve from Alpaca (already authorized) and verify alignment.
4. Wire the verified subset through Config E and measure methodology accuracy on *independently*
   reconstructed cases (teacher reference answers stay isolated).
