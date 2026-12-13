"""ATIE-003 preparation: a BLIND review packet for an independent methodological reviewer. It draws candles and asks questions. It runs no detector, screen or verifier and states no verdict,
so what the reviewer marks does not depend on the project's code. The old deterministic V1 inventory is not used.

Output is private (market data): never commit it, never place it where a candidate agent reads.
Usage: python3 -B scripts/atie003_review_packet.py DATA_DIR FIRST_DAY LAST_DAY OUT_DIR"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "runtime", ROOT / "core", ROOT / "scripts"):
    sys.path.insert(0, str(p))

import matplotlib                                                          # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                            # noqa: E402

from atie.replay import ReplayData, iso_et                                 # noqa: E402
from core.market_tools import MarketView                                   # noqa: E402

SYMS = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
REVIEWS = ["10:30", "11:30", "12:30", "13:30", "14:30", "15:30"]
data_dir, first, last, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
data = ReplayData(data_dir, SYMS)
ms = lambda iso: int(datetime.fromisoformat(iso).timestamp() * 1000)
days = sorted({iso_et(t)[:10] for t in data.event_times if first <= iso_et(t)[:10] <= last})


def draw(ax, bars, frame, title, marks=()):
    for i, b in enumerate(bars):
        c = "green" if b["c"] >= b["o"] else "red"
        ax.plot([i, i], [b["l"], b["h"]], color=c, lw=0.9)
        ax.add_patch(plt.Rectangle((i - 0.32, min(b["o"], b["c"])), 0.64, max(abs(b["c"] - b["o"]), 0.01), color=c))
    step = max(1, len(bars) // 14)
    ids = [MarketView.cid(b, frame) for b in bars]
    ax.set_xticks(range(0, len(bars), step)); ax.set_xticklabels([ids[i].split(":", 1)[1][5:] for i in range(0, len(bars), step)], fontsize=7)
    for i, b in enumerate(bars):
        if iso_et(b["end"])[11:16] in marks and iso_et(b["end"])[:10] == marks_day:
            ax.axvline(i + 0.5, color="grey", lw=0.8, ls="--"); ax.text(i + 0.5, ax.get_ylim()[1], iso_et(b["end"])[11:16], fontsize=7, va="top")
    ax.set_title(title, fontsize=10); ax.set_xlim(-1, len(bars))


sheet = ["# ATIE-003 independent review sheet", "",
         "Reviewer: ______   Date: ______   I did not build the agent or its checks: yes / no", "",
         "For each symbol and day: go through the six review times in order, using only the candles up to that line. Answer from the teacher's lessons, not from any program.",
         "For each time at which you would enter: buy zone (kind, frame, candle), bullish pattern (kind, frame, candles), stop, target, any selling area below twice the risk, and whether you are sure.",
         "Write 'none' when there is no entry. 'unsure' is a valid answer. The dashed lines mark the review times; an order would fill at the next candle's open.", ""]
for day in days:
    for s in SYMS:
        marks_day = day
        end = ms(f"{day}T16:00:00-04:00")
        fr = data.frames_at(s, end)
        view = MarketView(fr, s, end)
        daily = [b for b in view.bars(1440) if iso_et(b["t"])[:10] < day][-80:]
        fig, axes = plt.subplots(4, 1, figsize=(15, 18))
        draw(axes[0], view.bars(10080)[-40:] if view.bars(10080) else daily, 10080, f"{s} weekly (completed weeks)")
        draw(axes[1], daily, 1440, f"{s} daily, up to the day before {day}")
        draw(axes[2], view.bars(60)[-60:], 60, f"{s} 60m, to the close of {day}", REVIEWS)
        draw(axes[3], view.bars(15)[-78:], 15, f"{s} 15m, three sessions to the close of {day}", REVIEWS)
        plt.tight_layout(); plt.savefig(out / f"{day}_{s}.png", dpi=80); plt.close(fig)
        sheet += [f"## {day} {s}  (chart {day}_{s}.png)", "", "| time | entry? | buy zone | pattern | stop | target | selling area below 2R | note |", "|---|---|---|---|---|---|---|---|"] + [f"| {t} | | | | | | | |" for t in REVIEWS] + [""]
(out / "REVIEW_SHEET.md").write_text("\n".join(sheet), encoding="utf-8")
print(len(days), "days", len(days) * len(SYMS), "charts ->", out)
