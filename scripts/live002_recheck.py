"""Offline re-check of preserved ATIE-002A-LIVE-002 records with the corrected host code. NOT a replay: no model, no provider, no network; each item uses only bars at or before its own recorded cutoff.
(1) The 10 observations recorded as "contradicted" are re-verified. (2) The level-claim coverage check runs over every journaled decision with that review's own recorded requests.
(3) The META 2026-12-08 10:30 case: the follow-up text that review would now receive, and proof that a daily level request at that cutoff returns nothing later than it.
Usage: python3 -IB scripts/live002_recheck.py RECORDS_DIR OUT.json"""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "runtime", ROOT / "core"):
    sys.path.insert(0, str(p))

from atie import context as CTX                                          # noqa: E402
from atie import investigation as INV                                    # noqa: E402
from atie.contract import CANDLE_ID                                      # noqa: E402
from atie.replay import ReplayData                                       # noqa: E402
from core.market_tools import MarketView                                 # noqa: E402

records, out = Path(sys.argv[1]), Path(sys.argv[2])
SYMS = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
data = ReplayData(Path.home() / "TradingLab_Data" / "alpaca_sip_live002", SYMS)
J = [json.loads(l) for l in (records / "journal.jsonl").open(encoding="utf-8")]
T = [json.loads(l) for l in (records / "transcripts.jsonl").open(encoding="utf-8")]


def cutoff(tick_iso):
    return int(datetime.fromisoformat(tick_iso).timestamp() * 1000)


def reply_obj(t):
    s = t["reply_text"].strip()
    try:
        o = json.loads(s)
    except Exception:
        return None
    o.pop("type", None)
    return o


requests = {}                                                            # tick -> requests recorded for that review
for r in J:
    if r["kind"] in ("tick", "wake"):
        requests.setdefault(r["payload"]["tick"], []).extend(r["payload"]["tool_requests"])

observations, claims, meta = [], [], None
for r in J:
    if r["kind"] != "decision":
        continue
    d, tick = r["payload"], r["payload"]["tick"]
    finals = [o for o in (reply_obj(t) for t in T if t["tick"] == tick) if o and "requests" not in o]
    final = finals[-1] if finals else None
    for i, c in enumerate(d["observations_checked"]):
        if c["verdict"] != "contradicted":
            continue
        obs = {"symbol": c["symbol"], "frame": c["frame"], "kind": c["kind"], "value": c["value"], "status": c["declared_status"], "source": "tool"}
        if c["kind"] == "candle_value":
            raw = [o for o in (final or {}).get("observations", []) if o.get("kind") == "candle_value" and o.get("symbol") == c["symbol"] and o.get("value") == c["value"]]
            obs.update({"candle": raw[0]["candle"], "field": raw[0]["field"]} if raw else {})
        new = CTX.check_observations([obs], data=data, cutoff_ms=cutoff(tick), universe=SYMS, shown_events={})[0]
        observations.append({"tick": tick[5:16], "symbol": c["symbol"], "frame": c["frame"], "kind": c["kind"], "before": c["verdict"], "after": new["verdict"]})
    if final:
        lc = INV.level_claims(final, requests.get(tick, []), SYMS)
        if lc:
            claims.append({"tick": tick[5:16], "flagged": lc})
    if tick.startswith("2026-12-08T10:30"):
        pass

last = reply_obj(T[-1])                                                  # call 72: the META decision (it was never journaled because the run halted)
tick = T[-1]["tick"]
cov = INV.coverage(last, requests[tick], SYMS)
text = INV.follow_up_text(cov, 2, False)
view = MarketView(data.frames_at("META", cutoff(tick)), "META", cutoff(tick))
answer = view.execute([{"op": "pivots", "frame": 1440, "limit": 60}])[0]["results"][0]
dates = sorted({c[3:13] for c in CANDLE_ID.findall(json.dumps(answer)) if c.startswith("1d:")})
meta = {"review": tick, "level_claims": cov["level_claims_without_higher_frame_search"], "follow_up_facts_text": text,
        "text_reveals_no_price_level_above_the_market": not any(tok in (text or "") for tok in ("713", "779", "771", "747", "683")),
        "daily_pivot_request_at_that_cutoff": {"ok": answer.get("ok"), "daily_candles_referenced": len(dates), "latest_daily_candle_returned": dates[-1] if dates else None, "cutoff_date": tick[:10]}}
res = {"observations_previously_contradicted": observations,
       "summary": {v: sum(1 for o in observations if o["after"] == v) for v in sorted({o["after"] for o in observations})},
       "level_claim_check_over_journaled_decisions": {"decisions": sum(1 for r in J if r["kind"] == "decision"), "flagged": claims}, "meta_case": meta,
       "note": "host checks on recorded replies; says nothing about how a model would respond to the new follow-up"}
out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(res, indent=1, ensure_ascii=False))
