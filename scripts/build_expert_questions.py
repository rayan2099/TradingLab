"""Render docs/EXPERT_QUESTIONS_ARABIC.md with anonymised development charts into one self-contained HTML file.

  python scripts/build_expert_questions.py <out.html>      # outside the repository; holds market data images
This script is the private key (symbol and cutoff per question): do not give it to the expert.
Every chart stops at the candle the question is about. No engine, model or reviewer verdict is shown.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import historical_dataset as hd  # noqa: E402
from core.perception import ET, candle_id, mother_sequences, rows_of  # noqa: E402
from core.role_b_file_exchange import Lab  # noqa: E402

SOURCE = REPO / "docs" / "EXPERT_QUESTIONS_ARABIC.md"
BLUE, GREY, BLACK = (40, 90, 200), (120, 120, 120), (20, 20, 20)
# lines: (label, price, colour). marks: (label, candle id). All prices are original; they are rescaled when drawn.
Q4_MOTHERS = ("15m:2026-08-24T10:30", "15m:2026-08-24T11:45", "15m:2026-08-24T12:00", "15m:2026-08-24T13:15",
              "15m:2026-08-24T14:30", "15m:2026-08-25T09:30")
CASES = {
    "q1": ("FIG", "2026-08-17 15:15", 60, 20, [
        ("Entry", 25.27, BLACK), ("Stop", 25.02, GREY), ("A low", 25.2002, BLUE), ("A high", 25.98, BLUE),
        ("B low", 25.56, BLUE), ("B high", 25.665, BLUE), ("C low", 26.33, BLUE), ("C high", 26.795, BLUE)], []),
    "q2": ("SMR", "2026-08-25 10:30", 1440, 40, [], [("K", "1d:2026-08-19")]),
    "q3": ("SMR", "2026-08-25 10:30", 60, 36, [("Z low", 9.105, BLUE), ("Z high", 9.28, BLUE)],
           [("Z", "60m:2026-08-19T13:30")]),
    "q4": ("SMR", "2026-08-25 10:30", 15, 32, [("Stop", 9.03, GREY)],
           [(f"M{n}", mother) for n, mother in enumerate(Q4_MOTHERS, 1)]),
    "q5": ("RMBS", "2026-08-25 09:45", 15, 16, [("M high", 87.98, BLUE), ("M low", 87.43, BLUE)],
           [("M", "15m:2026-08-24T15:00"), ("T", "15m:2026-08-25T09:30")]),
    "q6": ("LITE", "2026-08-17 14:50", 5, 20, [("M high", 982.0, BLUE), ("M low", 978.38, BLUE)],
           [("M", "5m:2026-08-17T14:35"), ("T", "5m:2026-08-17T14:45")]),
}


def case_bars(key: str, scratch: Path):
    symbol, cutoff, frame, keep, lines, marks = CASES[key]
    if symbol not in hd.partitions()[1]:
        raise SystemExit("development-partition symbols only")
    path = hd.OUT / "dev" / "slices" / f"{symbol}.json"
    when = int(datetime.strptime(cutoff, "%Y-%m-%d %H:%M").replace(tzinfo=ET).timestamp() * 1000)
    lab = Lab([{"market": "US", "symbol": symbol, "path": str(path),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}], when, scratch / f"{key}.jsonl",
              discovery_mode=True)
    return lab.chart(f"US:{symbol}", frame=frame, limit=keep)["bars"], when, frame, lines, marks


def draw(key: str, scratch: Path) -> bytes:
    from render import render  # noqa: PLC0415
    bars, _, frame, lines, marks = case_bars(key, scratch)
    ids = [candle_id(b, frame) for b in bars]
    days = sorted({i.split(":", 1)[1][:10] for i in ids})
    scale = 100.0 / bars[-1]["c"]
    shown = []
    for b, cid in zip(bars, ids):
        stamp = cid.split(":", 1)[1]
        session = f"S{days.index(stamp[:10]) - len(days) + 1}"
        shown.append({"o": b["o"] * scale, "h": b["h"] * scale, "l": b["l"] * scale, "c": b["c"] * scale,
                      "v": b["v"], "lab": session if frame == 1440 else f"{session} {stamp[11:]}"})
    out = scratch / f"{key}.png"
    render(shown, str(out), {1440: "Daily", 60: "60 min", 15: "15 min", 5: "5 min"}[frame],
           height=800, lines=[{"y": p * scale, "label": n, "color": c} for n, p, c in lines],
           marks=[{"idx": ids.index(cid), "text": n} for n, cid in marks], label_fmt=lambda b: b["lab"])
    return out.read_bytes()


def to_html(markdown: str, images: dict) -> str:
    def inline(s: str) -> str:
        s = html.escape(s)
        s = re.sub(r"`([^`]+)`", r"<bdi><code>\1</code></bdi>", s)
        return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)

    body, items = [], []

    def flush():
        if items:
            body.append("<ol>" + "".join(f"<li>{i}</li>" for i in items) + "</ol>")
            items.clear()

    for line in markdown.splitlines():
        numbered = re.match(r"\d+\. (.*)", line)
        if numbered:
            items.append(inline(numbered.group(1)))
            continue
        flush()
        chart = re.match(r"\[\[chart:(q\d)\]\]", line)
        if chart:
            data = base64.b64encode(images[chart.group(1)]).decode()
            body.append(f'<img alt="{chart.group(1)}" src="data:image/png;base64,{data}">')
        elif line.startswith("## "):
            body.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("# "):
            body.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.strip():
            body.append(f"<p>{inline(line)}</p>")
    flush()
    return ('<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>أسئلة للخبير</title>'
            "<style>body{font-family:-apple-system,'Geeza Pro',Arial,sans-serif;max-width:900px;margin:24px auto;"
            "padding:0 16px;line-height:1.8}img{max-width:100%;border:1px solid #ccc}h2{margin-top:40px}</style>"
            + "".join(body) + "</html>")


def build(out: Path) -> Path:
    out = out.resolve()
    if REPO in out.parents:
        raise SystemExit("write the document outside the repository")
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        bars = case_bars("q4", scratch)[0]
        rows = {r["mother"]: r for r in rows_of(mother_sequences(bars, 15)["sequences"])}
        text = SOURCE.read_text(encoding="utf-8")
        for n, mother in enumerate(Q4_MOTHERS, 1):
            text = text.replace("{m%d}" % n, f"{(rows[mother]['mother_high'] - rows[mother]['lowest_low']) / rows[mother]['mother_high'] * 100:.2f}")
        images = {}
        for key in CASES:
            case_dir = scratch / key
            case_dir.mkdir()
            images[key] = draw(key, case_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(to_html(text, images), encoding="utf-8")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    path = build(Path(sys.argv[1]))
    print(path, path.stat().st_size, "bytes", hashlib.sha256(path.read_bytes()).hexdigest()[:12])
