"""Offline rehearsal of the LIVE-002 runner path on the authorized window with a scripted stand-in (no model, no key, no network). Proves the runner reaches the end; it says nothing about the agent."""
import argparse, json, sys, tempfile
from pathlib import Path
from atie import run_examination as R
from atie.models import Completion
R.AUTH_LIMITS["ATIE-002A-REHEARSAL-OFFLINE-LIVE002"] = dict(R.AUTH_LIMITS["ATIE-002A-LIVE-002"])
class Stub:
    name = "scripted-rehearsal"
    n = 0
    def complete(self, messages, mx):
        Stub.n += 1
        t = json.dumps({"summary": "rehearsal stub", "focus": [], "uncertainty": {"kind": "NONE"}})
        return Completion(t, {"prompt_tokens": 3000, "completion_tokens": 30, "total_tokens": 3030})
out = Path(tempfile.mkdtemp()) / "run"
a = argparse.Namespace(auth_id="ATIE-002A-REHEARSAL-OFFLINE-LIVE002", model_config="atie/model_config_deepseek_flash.json", cap_usd=3.0, max_calls=300, symbols="AAPL,MSFT,NVDA,AMZN,META,GOOGL",
                       sessions=6, max_ticks=None, monitor=True, out=str(out))
rc = R.live(a, client=Stub())
print("rc", rc, "calls", Stub.n, "out", out)
