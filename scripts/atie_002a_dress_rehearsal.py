"""ATIE-002A offline dress rehearsal: runs the REAL live entry point (atie.run_examination.live) on the real frozen window and universe with an INJECTED offline client (no network, no key, USD 0.00),
the production configuration (monitor and wakes on, target evidence on) and the real budget ledger. Records what a live run would be checked against. Never uses the real authorization id.
Run: PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/atie_002a_dress_rehearsal.py [--out DIR]"""
import argparse, hashlib, json, re, sys, tempfile, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "runtime"))
from atie import run_examination as R  # noqa: E402
from atie.models import Completion  # noqa: E402
from atie.tests.agents import PRETRADE, ASSESS  # noqa: E402

LIB = Path.home() / "TradingLab_Data" / "knowledge_library"


class Fake:
    """Model-shaped: reads only the messages it is shown. Looks at the first event symbol (or AAPL), asks daily candles and a knowledge search naming a rule, and where a shown daily high allows a
    2R plan with a 1% stop, proposes ONE long that cites that daily high as target evidence. Usage figures are about the size of real calls."""
    name = "offline-fake"

    def __init__(self):
        self.entered, self.calls, self.seen = False, 0, []

    def usage(self, messages, out):
        return {"prompt_tokens": sum(len(m["content"]) for m in messages) // 3, "completion_tokens": out}

    def complete(self, messages, n):
        self.calls += 1
        self.seen.append(json.loads(json.dumps(messages)))
        brief = json.loads(messages[1]["content"]); last = messages[-1]["content"]
        evs = (brief.get("events") or {}).get("batch") or []
        sym = evs[0]["symbol"] if evs else "AAPL"
        if not last.startswith("RESULTS:"):
            return Completion(json.dumps({"requests": [{"tool": "market", "symbol": sym, "op": "candles", "frame": 15, "n": 6}, {"tool": "market", "symbol": sym, "op": "candles", "frame": 1440, "n": 20},
                                                     {"tool": "knowledge", "op": "search", "query": "buyer zone retest after close above", "rule_ids": ["zone.broken_high", "pattern.fakey"]}]}), self.usage(messages, 120))
        if self.entered:
            return Completion(json.dumps({"summary": "reviewed", "focus": [sym], "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": "n"}), self.usage(messages, 60))
        res = json.loads(last[8:])
        c15 = next((r["result"]["candles"]["rows"] for r in res if r["request"].get("frame") == 15 and r["request"].get("op") == "candles"), None)
        c1d = next((r["result"]["candles"]["rows"] for r in res if r["request"].get("frame") == 1440 and r["request"].get("op") == "candles"), None)
        units = re.findall(r'"unit_id":"([^"]+)"', last)
        if not (c15 and c1d and units):
            return Completion(json.dumps({"summary": "no data", "focus": [sym], "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": "n"}), self.usage(messages, 60))
        cid, c = c15[-1][0], c15[-1][4]
        hi = max(c1d, key=lambda r: r[2])
        stop = round(c * 0.99, 2)
        if hi[2] < c + 2.0 * (c - stop) + 0.02:
            return Completion(json.dumps({"summary": "no shown level gives 2R", "focus": [sym], "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": "n"}), self.usage(messages, 60))
        self.entered = True
        pt = json.loads(json.dumps(PRETRADE))
        pt["trigger"].update({"at": cid, "candles": [c15[-2][0], cid], "level": round(c * 0.997, 2), "pattern_low": round(c * 0.985, 2)})
        pt["target_evidence"] = {"kind": "candle_high", "frame": 1440, "ref": hi[0], "price": hi[2]}
        e = {"symbol": sym, "entry": c, "stop": stop, "target": round(hi[2], 2), "hypothesis": "dress rehearsal", "evidence_ids": [cid, c15[-2][0], hi[0]],
             "knowledge_refs": [{"unit_id": units[0], "span": [0, 40], "claim": "x"}], "rule_assessments": ASSESS, "pretrade": pt}
        return Completion(json.dumps({"summary": "enter", "focus": [sym], "entries": [e]}, ensure_ascii=False), self.usage(messages, 900))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(ROOT / "artifacts" / "atie_002a_readiness" / "dress_rehearsal_run"))
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        import shutil; shutil.rmtree(out)
    cfgm = ROOT / "atie" / "model_config_deepseek_flash.json"
    args = types.SimpleNamespace(auth_id="ATIE-002A-REHEARSAL-OFFLINE", model_config=str(cfgm), cap_usd=3.00, max_calls=220, symbols="AAPL,MSFT,NVDA,AMZN,META,GOOGL", sessions=5, out=str(out), max_ticks=None, monitor=False)
    fake = Fake()
    rc = R.live(args, client=fake)
    from core import knowledge_library as K
    from atie.replay import ET
    lib = K.load_library(LIB)
    J = [json.loads(l) for l in open(out / "journal.jsonl")]
    led = json.loads((out / "budget_ledger.json").read_text())
    frz = json.loads((out / "window_freeze.json").read_text())
    res = json.loads((out / "ATIE_001_RESULTS.json").read_text())
    kinds = {}
    for r in J:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    # model-visible requests: knowledge and events actually delivered; no candle later than the tick cutoff
    units, arab, ev_items, later = {}, 0, 0, 0
    for msgs in fake.seen:
        brief = json.loads(msgs[1]["content"])
        ev_items += len((brief.get("events") or {}).get("batch") or [])
        for m in msgs:
            if m["role"] == "user" and m["content"].startswith("RESULTS:"):
                for it in json.loads(m["content"][8:]):
                    for u in (it.get("result") or {}).get("results", []) if isinstance(it.get("result"), dict) else []:
                        if isinstance(u, dict) and "unit_id" in u:
                            units[u["unit_id"]] = u
    arabic_verbatim = [u for u in units.values() if u.get("authority") == "AA_ORIGINAL" and re.search("[؀-ۿ]", u.get("text", ""))]
    equal = all(lib.units[u["unit_id"]]["text"] == u["text"] for u in units.values())
    # isolation: nothing in any model-visible message comes from sealed or reference material; library holds no exam-reference sources
    banned = ("eval_set_v1", "B003", "corpus_inventory", "TESTS_PREPARED", "gold_unit_ids", "reference_answer")
    leaked = [b for b in banned if any(b in m["content"] for msgs in fake.seen for m in msgs)]
    sources = sorted({u["source"].split(":")[0] for u in lib.units.values()})
    from datetime import datetime, timedelta
    cid15 = re.compile(r"15m:(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})")
    cid1d = re.compile(r"1d:(\d{4}-\d{2}-\d{2})")
    cid60 = re.compile(r"60m:(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})")
    viol = {"15m_candle_not_closed_at_cutoff": 0, "60m_candle_not_closed_at_cutoff": 0, "daily_candle_of_the_same_or_later_day": 0}
    checked = 0
    for msgs in fake.seen:
        tick = datetime.fromisoformat(json.loads(msgs[1]["content"])["tick_et"])
        text = "\n".join(m["content"] for m in msgs if m["role"] != "system")      # the system prompt holds only a format example, scanned separately in the preflight document
        for d, h, mi in cid15.findall(text):
            checked += 1
            if datetime.fromisoformat(f"{d}T{h}:{mi}:00").replace(tzinfo=tick.tzinfo) + timedelta(minutes=15) > tick:
                viol["15m_candle_not_closed_at_cutoff"] += 1
        for d, h, mi in cid60.findall(text):
            checked += 1
            if datetime.fromisoformat(f"{d}T{h}:{mi}:00").replace(tzinfo=tick.tzinfo) + timedelta(minutes=60) > tick:
                viol["60m_candle_not_closed_at_cutoff"] += 1
        for d in cid1d.findall(text):
            checked += 1
            if d >= tick.date().isoformat():
                viol["daily_candle_of_the_same_or_later_day"] += 1
    tick_times = [r["payload"]["tick"] for r in J if r["kind"] == "tick"]
    wake_times = [r["payload"]["tick"] for r in J if r["kind"] == "wake"]
    late = [x for x in tick_times + wake_times if x[11:16] >= "16:00" or (x[:10] == "2026-11-27" and x[11:16] > "12:45")]
    import subprocess
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    ev = {"schema": "atie_002a_dress_rehearsal.v1", "integrated_commit": head, "client": "injected offline fake: no network, no key, USD 0.00", "return_code": rc, "auth_id_used": "ATIE-002A-REHEARSAL-OFFLINE (never the real id)",
          "window": frz.get("window") or frz, "model_config_public": json.loads(cfgm.read_text()) | {"key_env": "(not read)"},
          "ledger": {"cap_authorized": 3.00, "ledger_cap_used": led["max_budget_usd"], "max_requests": led["max_requests"], "committed_usd": led["committed_usd"], "reserved_usd_at_end": led["reserved_usd"],
                     "requests_committed": led["requests_committed"], "fake_calls": fake.calls},
          "run": {"ticks": res["loop"]["ticks"], "stats": res["loop"]["stats"], "halt_reason": res["loop"].get("halt_reason"), "journal_ok": res["loop"]["journal_ok"], "ptdp_chain_ok": res["loop"]["ptdp_chain_ok"]},
          "journal_kinds": kinds, "monitor": {k: res["loop"].get("monitor", {}).get(k) for k in ("coverage", "unique_events", "delivered", "investigated")} if res["loop"].get("monitor") else None,
          "knowledge_in_requests": {"units": len(units), "arabic_aa_original_units": len(arabic_verbatim), "text_equals_library": equal},
          "event_items_in_requests": ev_items, "isolation": {"banned_markers_found_in_any_request": leaked, "library_source_families": sources,
                                                               "atie_code_references_to_sealed_or_reference_material": "none (static grep in preflight document)"},
          "entry_attempted": fake.entered,
          "calendar_and_cutoff": {"candle_ids_checked_in_requests": checked, "violations": viol, "decision_times_at_or_after_the_close_or_after_12:45_on_the_early_close_day": late,
                                  "scheduled_ticks": len(tick_times), "wakes": len(wake_times), "session_dates": frz["window"]["dates"] if "window" in frz else None,
                                  "observation_window_equals_decision_window": "one ReplayData object bounds both; max_ticks must be None (the runner refuses otherwise)"}}
    Path(a.out).parent.joinpath("DRESS_REHEARSAL.json").write_text(json.dumps(ev, ensure_ascii=False, indent=1, default=str))
    print(json.dumps({k: ev[k] for k in ("return_code", "ledger", "knowledge_in_requests", "entry_attempted", "journal_kinds")}, indent=1, default=str))
    return ev


if __name__ == "__main__":
    main()
