"""Model-agnostic interface. `complete(messages, max_output_tokens)` returns the model's text and its usage. Nothing here names a vendor in the
agent loop; `ChatCompletionsClient` speaks the common chat-completions JSON dialect and is configured by base URL, model id, key variable and price.
It cannot be constructed paid-enabled without an explicit authorization id, and `BudgetedModel` reserves the worst case before every call."""
from __future__ import annotations

import json
import math
import os
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Protocol

from core.ai_decision_provider import BudgetReservationLedger, InferenceAuthorizationError, estimate_tokens


@dataclass
class Completion:
    text: str
    usage: Dict[str, Any]
    raw: Any = None
    finish_reason: Optional[str] = "stop"


class ModelClient(Protocol):
    name: str
    def complete(self, messages: List[Dict[str, str]], max_output_tokens: int) -> Completion: ...


class ScriptedModel:
    """Offline stand-in: `script` is a callable (messages, n_call) -> str or a list of replies consumed in order."""
    name = "scripted-offline"

    def __init__(self, script):
        self.script, self.calls = script, []

    def complete(self, messages, max_output_tokens):
        self.calls.append([dict(m) for m in messages])
        n = len(self.calls) - 1
        text = self.script(messages, n) if callable(self.script) else self.script[min(n, len(self.script) - 1)]
        pt = estimate_tokens("\n".join(m["content"] for m in messages))
        return Completion(text, {"prompt_tokens": pt, "completion_tokens": estimate_tokens(text), "total_tokens": pt + estimate_tokens(text)})


def _secrets_file_value(name: str) -> str:
    """Same fallback the earlier runners use (~/.tradinglab_secrets.env). The value is returned to the caller only; never logged."""
    from pathlib import Path
    f = Path.home() / ".tradinglab_secrets.env"
    if f.exists():
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:].strip()
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


class ChatCompletionsClient:
    """OpenAI-compatible chat completions. Construction requires the key variable; `complete` is only reachable through BudgetedModel."""

    def __init__(self, base_url: str, model: str, key_env: str, name: Optional[str] = None, extra: Optional[Dict[str, Any]] = None, http: Optional[Callable] = None):
        self.base_url, self.model, self.key_env, self.extra, self._http = base_url, model, key_env, dict(extra or {}), http
        self.name = name or model

    def complete(self, messages, max_output_tokens):
        body = {"model": self.model, "thinking": {"type": "disabled"}, "response_format": {"type": "json_object"}, "max_tokens": max_output_tokens, "messages": messages, **self.extra}
        if self._http is not None:
            raw = self._http(body)
        else:
            key = os.environ.get(self.key_env, "") or _secrets_file_value(self.key_env)
            if not key:
                raise InferenceAuthorizationError(f"no key in ${self.key_env}")
            req = urllib.request.Request(self.base_url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
            with urllib.request.urlopen(req, timeout=180) as r:
                raw = json.loads(r.read().decode())
        choice = (raw.get("choices") or [{}])[0]
        text = choice.get("message", {}).get("content") or ""
        finish = choice.get("finish_reason")
        if finish != "stop":                      # truncated ("length"), filtered or missing: unusable, fail closed (the loop treats an empty reply as malformed)
            text = ""
        return Completion(text, raw.get("usage") or {}, raw, finish)


class BudgetBreach(RuntimeError):
    pass


class BudgetedModel:
    """Reserves est x safety before every call through the persistent ledger (single-use authorization, request and USD ceilings),
    settles with the provider's usage, and halts if billed input exceeds the reservation. Offline use passes `ledger=None`: calls
    are counted, nothing is reserved, and `paid` is False so the live runner can refuse to start."""

    def __init__(self, inner: ModelClient, *, ledger: Optional[BudgetReservationLedger] = None, auth_id: Optional[str] = None, cap_usd: float = 0.0,
                 max_calls: int = 0, pricing: Optional[Dict[str, float]] = None, safety: float = 1.10, input_bound: int = 31000):
        self.inner, self.ledger, self.auth_id, self.cap, self.max_calls = inner, ledger, auth_id, cap_usd, max_calls
        self.pricing = pricing or {"input_cache_miss": 0.30, "output": 1.20}
        self.safety, self.authorized_bound = safety, input_bound
        self.input_bound = int(input_bound / safety)          # the ESTIMATE is bounded so that estimate x reservation factor stays inside the authorized bound (TL-ISSUE-003 call 1: est 30,426, billed 31,029)
        self.paid = ledger is not None
        self.name = inner.name
        self.calls = 0
        self.failures = 0
        self.spent_usd = 0.0
        self.halted: Optional[str] = None
        self.log: List[Dict[str, Any]] = []
        self.transcript_path = None                     # set by the runner: every call's full messages and raw answer are appended here
        self.tag: Optional[str] = None                  # current tick label, set by the loop
        if self.paid:
            ledger.bind_authorization(authorization_id=auth_id, max_budget_usd=cap_usd, max_requests=max_calls)

    def estimate(self, messages):
        return estimate_tokens("\n".join(m["content"] for m in messages))

    def complete(self, messages, max_output_tokens):
        if self.halted:
            raise BudgetBreach(self.halted)
        est = self.estimate(messages)
        if est > self.input_bound:
            raise BudgetBreach(f"INPUT_BOUND_EXCEEDED_NO_CALL_MADE est={est} > {self.input_bound} (authorized {self.authorized_bound} / {self.safety})")
        res_id, worst = None, 0.0
        if self.paid:
            try:
                res_id, worst = self.ledger.reserve_call(authorization_id=self.auth_id, case_key=f"call{self.calls + 1}", phase="scored_exam",
                                                         estimated_input_tokens=math.ceil(est * self.safety), max_output_tokens=max_output_tokens,
                                                         pricing=self.pricing, max_budget_usd=self.cap, max_requests=self.max_calls)
            except InferenceAuthorizationError as e:
                self.halted = f"LEDGER_REFUSED_NO_CALL_MADE: {e}"
                raise BudgetBreach(self.halted)
        try:
            out = self.inner.complete(messages, max_output_tokens)
        except Exception as exc:
            self.failures += 1
            if res_id:
                self.ledger.settle_call(res_id, usage=None, pricing=self.pricing, success=False)
            if self.transcript_path is not None:
                with open(self.transcript_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"call": self.calls + 1, "tick": self.tag, "messages": messages, "transport_error": str(exc)[:300], "reserved_usd": round(worst, 6)}, ensure_ascii=False) + "\n")
            raise
        self.calls += 1
        u = out.usage or {}
        if res_id:
            self.spent_usd += self.ledger.settle_call(res_id, usage=u, pricing=self.pricing, success=True)
        if int(u.get("prompt_tokens") or 0) > math.ceil(est * self.safety):
            self.halted = f"RESERVATION_UNDERESTIMATE_BREACH billed={u.get('prompt_tokens')} reserved={math.ceil(est * self.safety)}"
        if int(u.get("prompt_tokens") or 0) > self.authorized_bound:
            self.halted = f"BILLED_INPUT_ABOVE_AUTHORIZED_BOUND billed={u.get('prompt_tokens')} bound={self.authorized_bound}"
        if int(u.get("completion_tokens") or 0) > max_output_tokens:
            self.halted = f"OUTPUT_ABOVE_RESERVED_MAX billed={u.get('completion_tokens')} reserved={max_output_tokens}"
        self.log.append({"est_in": est, "reserved_usd": round(worst, 6), "usage": u})
        if self.transcript_path is not None:
            with open(self.transcript_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"call": self.calls, "tick": self.tag, "messages": messages, "reply_text": out.text, "finish_reason": getattr(out, "finish_reason", None),
                                     "usage": u, "reasoning_tokens": ((u.get("completion_tokens_details") or {}).get("reasoning_tokens")), "estimated_input_tokens": est,
                                     "reserved_usd": round(worst, 6), "raw": out.raw}, ensure_ascii=False) + "\n")
        return out

    def remaining_calls(self) -> Optional[int]:
        return None if not self.paid else max(0, self.max_calls - self.calls - self.failures)

    def close(self):
        if self.paid:
            self.ledger.close_authorization()
