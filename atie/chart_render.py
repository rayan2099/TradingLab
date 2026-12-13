"""GTC-001: cutoff-safe multi-timeframe PNG chart renderer.

Renders candles up to (and only up to) `frames <= cutoff_ms`, writing PNG files to disk.
No binary bytes are ever placed in model messages or transcripts — the model receives only a
filesystem path/URI reference. Text-only models receive the existing view table instead.
"""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
from typing import Any, Dict, List, Optional


def render_png(frames: Dict[int, List[Dict[str, Any]]], cutoff_ms: int, out_dir: str,
               title: str = "", max_bars: int = 80) -> Optional[Dict[str, str]]:
    """One labelled panel per frame, highest first; only bars with `end <= cutoff_ms`. Returns {'path','name','sha256'} (no bytes), or None without a PNG backend or bars."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return None
    panels = [(f, [b for b in frames[f] if b.get("end", 0) <= cutoff_ms][-max_bars:]) for f in sorted(frames, reverse=True)]
    panels = [(f, bars) for f, bars in panels if bars]
    if not panels:
        return None
    W, PH = 900, 240
    img = Image.new("RGB", (W, PH * len(panels)), (16, 16, 20))
    dr = ImageDraw.Draw(img)
    for n, (frame, bars) in enumerate(panels):
        top, step = n * PH, W / max_bars
        lo, hi = min(b["l"] for b in bars), max(b["h"] for b in bars)
        y = lambda p: top + PH - 8 - (p - lo) / ((hi - lo) or 1.0) * (PH - 30)
        name = {10080: "weekly", 1440: "daily"}.get(frame, f"{frame}m")
        dr.text((4, top + 3), f"{title} {name}   high {hi:.2f}   low {lo:.2f}   last close {bars[-1]['c']:.2f}", fill=(220, 220, 220))
        dr.line([0, top, W, top], fill=(90, 90, 100))
        for i, b in enumerate(bars):
            x, col = i * step, (60, 180, 90) if b["c"] >= b["o"] else (220, 80, 80)
            dr.line([x + step / 2, y(b["h"]), x + step / 2, y(b["l"])], fill=col)
            dr.rectangle([x + 1, y(max(b["o"], b["c"])), x + step - 2, max(y(min(b["o"], b["c"])), y(max(b["o"], b["c"])) + 1)], fill=col)
    os.makedirs(out_dir, exist_ok=True)
    name = f"chart_{title or 'x'}_{cutoff_ms}.png".replace("/", "_")
    path = os.path.join(out_dir, name)
    img.save(path)
    return {"path": path, "name": name, "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}


def chart_available() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except Exception:
        return False
