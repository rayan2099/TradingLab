"""Optional evidence interface: the existing research exchange plus one op, `get_observations`.

The model still receives raw charts and OHLCV (`get_chart`) and methodology text (`get_methodology`) exactly as
before; this only adds the computed observations of `core/perception.py`. The plain `ResearchExchangeHost` is
unchanged and remains the arm without observations. Nothing here starts a model call.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from core.historical_investigation import ResearchExchangeHost
from core.perception import observe_lab
from core.role_b_file_exchange import atomic_write_json
from core.role_b_isolation import lock_inputs_readonly, unlock_inputs_for_staging


class ObservationExchangeHost(ResearchExchangeHost):
    _asks_observations = False

    def process_request_file(self, request_file: Path) -> Dict[str, Any]:
        try:
            acts = json.loads(Path(request_file).read_text(encoding="utf-8")).get("actions")
        except (OSError, ValueError, AttributeError):
            acts = None
        self._asks_observations = isinstance(acts, list) and any(
            isinstance(a, dict) and a.get("op") == "get_observations" for a in acts)
        return super().process_request_file(request_file)

    def stage_step_state(self, *, reset_turn_counter: bool = True) -> Path:
        path = super().stage_step_state(reset_turn_counter=reset_turn_counter)
        state = json.loads(path.read_text(encoding="utf-8"))
        state["ops"]["get_observations"] = {"symbol": "US:XXX"}
        state["observations_note"] = ("get_observations returns measurements and candidates computed from the closed "
                                      "candles, with candle ids. It is not a verdict and may be wrong or irrelevant. "
                                      "Do not send finish_step in the same request.")
        unlock_inputs_for_staging(self.in_dir)
        atomic_write_json(path, state)
        lock_inputs_readonly(self.in_dir)
        return path

    def _execute_action(self, act: Dict[str, Any], req_id: str, idx: int) -> Dict[str, Any]:
        op = act.get("op") if isinstance(act, dict) else None
        if op == "get_observations":
            symbol = str(act.get("symbol", ""))
            if symbol not in self.lab.feeds:
                raise ValueError(f"Unknown symbol: {symbol!r}")
            return {"op": op, "ok": True, "observations": observe_lab(self.lab, symbol)}
        if op == "finish_step" and self._asks_observations:
            raise ValueError("finish_step refused: this request also asks for data, which arrives only in your next round")
        return super()._execute_action(act, req_id, idx)
