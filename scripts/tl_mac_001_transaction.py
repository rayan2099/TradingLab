"""TL-MAC-001 engineering verification: ONE offline transaction through the production loop, on real historical candles, driven by a SCRIPTED agent (atie.tests.agents.ScriptedAgent).
No model, no network, no key, USD 0.00. It proves the wiring from evidence retrieval to exit; it says nothing about any model's ability or about the setup being profitable.

Production settings, nothing patched: D-116 measurement, target evidence, follow-ups, the event monitor with wakes, the registered atie-001 PTDP protocol and the real knowledge library.

Usage: python3 -B scripts/tl_mac_001_transaction.py SETUP.json OUT_DIR     (both private: they hold market data and teacher text; never commit them)"""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "runtime", ROOT / "core", ROOT / "scripts"):
    sys.path.insert(0, str(p))

from atie.config import ATIEConfig, validate_config                        # noqa: E402
from atie.loop import Examination                                          # noqa: E402
from atie.models import BudgetedModel, ScriptedModel                       # noqa: E402
from atie.replay import ReplayData                                         # noqa: E402
from atie.tests.agents import ScriptedAgent                                # noqa: E402
from core.knowledge_library import load_library                            # noqa: E402
from ptdp import Gate, ReportStore                                         # noqa: E402

UNIVERSE = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
setup, out = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
if out.exists():
    raise SystemExit(f"{out} exists; evidence is never overwritten")
ms = lambda iso: int(datetime.fromisoformat(iso).timestamp() * 1000)
start = ms(setup["review"][:10] + "T09:30:00" + setup["review"][-6:])
end = ms(setup["exit_by"][:10] + "T16:00:00" + setup["exit_by"][-6:])
data = ReplayData(Path.home() / "TradingLab_Data" / "alpaca_sip", sorted(set(UNIVERSE) | {setup["symbol"]}), start, end)
cfg = ATIEConfig()
cfg.monitor.enabled = cfg.monitor.wake_enabled = True
validate_config(cfg)
agent = ScriptedAgent(setup)
model = BudgetedModel(ScriptedModel(agent))
gate = Gate(ReportStore(out / "ptdp"))                                     # the REGISTERED protocols file
ex = Examination(cfg, data, load_library(Path.home() / "TradingLab_Data" / "knowledge_library"), model, out, gate)
res = ex.run()
summary = {"label": "OFFLINE ENGINEERING VERIFICATION, SCRIPTED AGENT, NOT A MODEL", "symbol": setup["symbol"], "review": setup["review"], "journal_ok": res["journal_ok"], "ptdp_chain_ok": res.get("ptdp_chain_ok"),
           "stats": {k: res["stats"][k] for k in sorted(res["stats"])}, "final_equity": round(ex.account.equity(ex.prices), 4),
           "closed_trades": ex.account.closed_trades, "open_positions": list(ex.account.positions.values())}
(out / "SUMMARY.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: summary[k] for k in ("journal_ok", "ptdp_chain_ok", "final_equity", "closed_trades")}, default=str))
