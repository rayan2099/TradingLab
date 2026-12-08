"""Claude Code CLI execution harness for Role B decisions (distinct from the Antigravity harness).

One headless `claude -p` process per decision, in a clean environment:
- environment rebuilt from scratch (`env -i` equivalent): no API key, no host-session variables;
  the CLI must report claude.ai subscription login (`verify_subscription_auth`) before any call;
- tools limited to built-in Read and Write (`--tools`), no MCP (`--strict-mcp-config`), no
  subagents, no user/project settings or hooks (`--setting-sources` limited, `--settings` given);
- permission mode `dontAsk`: only the listed case files may be read and only the one submission
  file may be written; engineering, repository and sealed paths are explicitly denied;
- cwd is an empty per-case run directory outside the repository and the Role B workspace;
- `--model` and `--effort` are REQUESTED settings; the served model is VERIFIED from the stream;
  effort is not reported back by the CLI and stays "requested, unverified";
- a hard deadline kills the local process group. That does NOT necessarily cancel remote inference.
- all stream-json telemetry is preserved; tool calls and token usage are counted from it.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

HOME = Path.home()
DEFAULT_DENY_ROOTS = (
    HOME / "TradingLab-Training",
    HOME / "TradingLab_Master",
    HOME / ".claude",
    HOME / ".gemini",
    HOME / "Downloads",
    HOME / "Documents",
    HOME / "Desktop",
)
NODE_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin")


def isolation_deny_roots(pilot_root: Path, keep: Iterable[str]) -> List[Path]:
    """Deny everything near the trader's case except the kept case folders.

    Covers the repository, the engineering transcripts (~/.claude), Antigravity data, every other
    data folder, the sealed keys, host state, and all other Role B input/submission folders.
    Entries are listed when the controller is built; anything created later in these parents is
    still refused by `dontAsk` unless it is an allowed case file.
    """
    pilot_root = Path(pilot_root)
    keep = set(keep)
    roots = list(DEFAULT_DENY_ROOTS)
    data_root = pilot_root.parent
    roots += [p for p in data_root.iterdir() if p.name != pilot_root.name]
    roots += [p for p in pilot_root.iterdir() if p.name != "role_b_workspace"]
    roots += [pilot_root / "host_state"] + [pilot_root / f"owner_sealed_{k}" for k in keep]
    for sub in ("inputs", "submissions"):
        d = pilot_root / "role_b_workspace" / sub
        if d.is_dir():
            roots += [p for p in d.iterdir() if p.name not in keep]
    return sorted({Path(r) for r in roots})


def _rule(tool: str, path: Path, recursive: bool = False) -> str:
    p = str(Path(path).resolve())
    return f"{tool}(/{p}/**)" if recursive else f"{tool}(/{p})"


def clean_env(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    env = {
        "HOME": str(HOME),
        "USER": os.environ.get("USER", ""),
        "LANG": "en_US.UTF-8",
        "PATH": ":".join(NODE_DIRS),
        "DISABLE_TELEMETRY": "1",
        "DISABLE_ERROR_REPORTING": "1",
        "DISABLE_AUTOUPDATER": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }
    env.update(extra or {})
    return env


def verify_subscription_auth(claude_bin: str = "claude", timeout_s: float = 30.0) -> Dict[str, Any]:
    """Non-inference login check. Returns only non-identifying fields; never prints credentials."""
    proc = subprocess.run([claude_bin, "auth", "status"], env=clean_env(), capture_output=True, text=True, timeout=timeout_s)
    try:
        st = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "reason": "unparseable auth status"}
    out = {k: st.get(k) for k in ("loggedIn", "authMethod", "apiProvider", "subscriptionType")}
    out["api_key_in_env"] = False  # clean_env never carries ANTHROPIC_API_KEY or an apiKeyHelper
    out["ok"] = bool(st.get("loggedIn")) and st.get("authMethod") == "claude.ai" and st.get("apiProvider") == "firstParty"
    return out


def parse_stream(lines: Iterable[str], read_allow: List[Path], write_allow: List[Path]) -> Dict[str, Any]:
    """Count tool calls, collect served models and usage, and audit every tool call's path."""
    write_ok = {str(Path(p).resolve()) for p in write_allow}
    read_ok = {str(Path(p).resolve()) for p in read_allow} | write_ok  # reading back its own file is fine
    tool_calls: List[Dict[str, Any]] = []
    denied_results: List[str] = []
    init_model = init_tools = init_mcp = None
    n_assistant = 0
    result: Dict[str, Any] = {}
    assistant_models: set = set()
    rate_limits: List[Dict[str, Any]] = []
    thinking_blocks = thinking_chars = recoveries = 0
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        t = ev.get("type")
        if t == "rate_limit_event":
            rate_limits.append(ev.get("rate_limit_info") or {})
        if t == "user" and "Output token limit hit" in line:
            recoveries += 1
        if t == "system" and ev.get("subtype") == "init":
            init_model = ev.get("model")
            init_tools = ev.get("tools")
            init_mcp = ev.get("mcp_servers")
        elif t == "assistant":
            n_assistant += 1
            msg = ev.get("message") or {}
            if msg.get("model"):
                assistant_models.add(msg["model"])
            for block in msg.get("content") or []:
                if block.get("type") == "thinking":
                    thinking_blocks += 1
                    thinking_chars += len(str(block.get("thinking") or ""))
                if block.get("type") == "tool_use":
                    tool_calls.append({"id": block.get("id"), "name": block.get("name"), "input": block.get("input") or {}})
        elif t == "user":
            for block in (ev.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error"):
                    denied_results.append(block.get("tool_use_id"))
        elif t == "result":
            result = ev
    violations: List[str] = []
    for tc in tool_calls:
        name, inp = tc["name"], tc["input"]
        path = inp.get("file_path")
        rp = str(Path(path).resolve()) if path else None
        if name == "Read" and rp in read_ok:
            continue
        if name == "Write" and rp in write_ok:
            continue
        violations.append(f"{name}:{path}")
    usage = result.get("usage") or {}
    model_usage = result.get("modelUsage") or {}
    return {
        "init_model": init_model,
        "init_tools": init_tools,
        "init_mcp_servers": init_mcp,
        "served_models": sorted(assistant_models),
        "model_usage_keys": sorted(model_usage),
        "assistant_events": n_assistant,
        "tool_calls": tool_calls,
        "tool_calls_count": len(tool_calls),
        "errored_tool_results": denied_results,
        "out_of_scope_attempts": violations,
        "input_tokens": int(usage.get("input_tokens") or 0),
        "cache_creation_input_tokens": int(usage.get("cache_creation_input_tokens") or 0),
        "cache_read_input_tokens": int(usage.get("cache_read_input_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "num_turns": result.get("num_turns"),
        "rate_limits": rate_limits,
        "thinking_blocks": thinking_blocks,
        "thinking_chars": thinking_chars,
        "max_token_recoveries": recoveries,
        "is_error": result.get("is_error"),
        "result_subtype": result.get("subtype"),
        "notional_cost_usd": result.get("total_cost_usd"),
        "final_text": result.get("result"),
        "has_result": bool(result),
    }


class ClaudeCodeController:
    """Drop-in for `RoleBController.invoke_once` used by `run_dev_validation_v2.run()`."""

    accepts_case_paths = True
    harness = "claude_code_cli"

    def __init__(
        self,
        *,
        model: str,
        effort: str,
        max_calls: int,
        timeout_seconds: float,
        run_root: Path,
        deny_roots: Any = DEFAULT_DENY_ROOTS,
        claude_bin: str = "claude",
        max_output_tokens_per_response: int = 4000,
        expected_model_prefix: str = "claude-sonnet-5-5",
        auth_check: Callable[[], Dict[str, Any]] = verify_subscription_auth,
    ) -> None:
        self.model, self.effort = model, effort
        self.max_calls, self.timeout_seconds = int(max_calls), float(timeout_seconds)
        self.run_root = Path(run_root)
        # A callable is re-evaluated at every call, so folders created after construction are covered.
        self._deny = deny_roots if callable(deny_roots) else (lambda roots=tuple(deny_roots): roots)
        self.claude_bin = claude_bin
        self.max_output_tokens_per_response = int(max_output_tokens_per_response)
        self.expected_model_prefix = expected_model_prefix
        self.auth_check = auth_check
        self.calls_made = 0
        self.seen_keys: set = set()
        self.invocation_ledger: List[Dict[str, Any]] = []
        self.auth: Optional[Dict[str, Any]] = None

    def preflight(self) -> Dict[str, Any]:
        """Non-inference checks to run BEFORE any turn is opened: login and CLI presence."""
        if shutil.which(self.claude_bin, path=clean_env()["PATH"]) is None and not Path(self.claude_bin).is_file():
            return {"ok": False, "reason": f"CLI not found: {self.claude_bin}"}
        self.auth = self.auth_check()
        return dict(self.auth, ok=bool(self.auth.get("ok")))

    def command(self, read_files: List[Path], write_file: Path, system_prompt: str) -> List[str]:
        # File-writing permissions are matched under Edit(...) as well as Write(...); allow both for the
        # one target, and let the model read back its own file.
        allow = [_rule("Read", f) for f in read_files] + [_rule(t, write_file) for t in ("Read", "Write", "Edit")]
        deny = [_rule(t, Path(d), recursive=True) for d in self._deny() for t in ("Read", "Write", "Edit")]
        settings = {"permissions": {"allow": allow, "deny": deny, "defaultMode": "dontAsk"}, "hooks": {}}
        return [
            self.claude_bin, "-p",
            "--model", self.model,
            "--effort", self.effort,
            "--output-format", "stream-json", "--verbose",
            "--tools", "Read,Write",
            "--strict-mcp-config",
            "--setting-sources", "local",
            "--settings", json.dumps(settings),
            "--permission-mode", "dontAsk",
            "--allowedTools", *allow,
            "--disallowedTools", *deny,
            "--no-session-persistence",
            "--system-prompt", system_prompt,
        ]

    def invoke_once(
        self,
        dedup_key: str,
        title: str,
        prompt: str,
        *,
        on_finish_or_timeout: Optional[Callable[[str], None]] = None,
        read_files: Optional[List[Path]] = None,
        write_file: Optional[Path] = None,
        system_prompt: str = "You are TradingLab Role B. Follow the user instructions exactly. Use only the files named.",
    ) -> Dict[str, Any]:
        if dedup_key in self.seen_keys:
            raise ValueError(f"Duplicate invocation refused for key {dedup_key!r}")
        if self.calls_made >= self.max_calls:
            raise RuntimeError(f"Bounded call limit reached ({self.max_calls})")
        if not read_files or write_file is None:
            raise ValueError("Claude Code harness needs explicit read_files and write_file")
        auth = self.auth if self.auth is not None else self.auth_check()
        if not auth.get("ok"):
            return {"ok": False, "status": "auth_unverified", "error": f"subscription auth not verified: {auth}", "auth": auth}
        self.seen_keys.add(dedup_key)
        self.calls_made += 1
        run_dir = self.run_root / dedup_key
        run_dir.mkdir(parents=True, exist_ok=False)
        cmd = self.command(list(read_files), Path(write_file), system_prompt)
        (run_dir / "command.json").write_text(json.dumps({"argv": cmd[:-1] + ["<system_prompt>"], "prompt": prompt}, ensure_ascii=False, indent=2))
        stream_path = run_dir / "stream.jsonl"
        env = clean_env({"CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(self.max_output_tokens_per_response)})
        t0 = time.monotonic()
        status = "completed"
        with open(stream_path, "w", encoding="utf-8") as out, open(run_dir / "stderr.txt", "w", encoding="utf-8") as err:
            proc = subprocess.Popen(cmd + [], stdin=subprocess.PIPE, stdout=out, stderr=err, cwd=run_dir, env=env,
                                    text=True, start_new_session=True)
            try:
                proc.communicate(prompt, timeout=self.timeout_seconds)
            except subprocess.TimeoutExpired:
                status = "timeout"
                if on_finish_or_timeout is not None:
                    on_finish_or_timeout("timeout")  # fence before anything else can be read
                for sig in (signal.SIGTERM, signal.SIGKILL):
                    try:
                        os.killpg(proc.pid, sig)
                        proc.wait(timeout=5)
                        break
                    except (ProcessLookupError, subprocess.TimeoutExpired):
                        continue
        latency = round(time.monotonic() - t0, 3)
        tel = parse_stream(stream_path.read_text(encoding="utf-8").splitlines(), list(read_files), [Path(write_file)])
        if status == "completed" and tel["assistant_events"] == 0:
            status = "launch_failed"  # the CLI ended before any model turn (e.g. argument or login error)
        elif status == "completed" and (proc.returncode != 0 or not tel["has_result"] or tel["is_error"]):
            status = "failed"
        # Served model = the model on every assistant message (the decision maker). modelUsage keys are
        # recorded separately: the CLI may list a small auxiliary model that made no decision.
        served = tel["served_models"]
        model_ok = bool(served) and all(m.startswith(self.expected_model_prefix) for m in served)
        sec = {
            "security_passed": not tel["out_of_scope_attempts"],
            "violations": tel["out_of_scope_attempts"],
            "tool_calls_count": tel["tool_calls_count"],
        }
        if status == "completed":
            if on_finish_or_timeout is not None:
                on_finish_or_timeout("completed" if sec["security_passed"] else "security_violation")
            if not sec["security_passed"]:
                status = "terminated_security_violation"
        row = {
            "ok": status == "completed",
            "status": status,
            "harness": self.harness,
            "requested_model": self.model,
            "requested_effort": self.effort,
            "effort_verified": False,
            "observed_models": served,
            "model_usage_keys": tel["model_usage_keys"],
            "assistant_events": tel["assistant_events"],
            "served_model_verified": model_ok,
            "security_audit": sec,
            "latency_seconds": latency,
            # "new input" = uncached input plus tokens written to cache in this call
            "input_tokens": tel["input_tokens"] + tel["cache_creation_input_tokens"],
            "uncached_input_tokens": tel["input_tokens"],
            "cache_creation_input_tokens": tel["cache_creation_input_tokens"],
            "cache_read_tokens": tel["cache_read_input_tokens"],
            "output_tokens": tel["output_tokens"],
            "num_turns": tel["num_turns"],
            # None when the CLI sent no rate-limit event: overage state is then unknown, not "off".
            "billing": ({"using_overage": any(r.get("isUsingOverage") is not False for r in tel["rate_limits"]),
                         "overage_status": sorted({str(r.get("overageStatus")) for r in tel["rate_limits"]}),
                         "limit_status": sorted({str(r.get("status")) for r in tel["rate_limits"]})}
                        if tel["rate_limits"] else None),
            "thinking_blocks": tel["thinking_blocks"],
            "thinking_chars": tel["thinking_chars"],
            "max_token_recoveries": tel["max_token_recoveries"],
            "tool_calls_count": tel["tool_calls_count"],
            "notional_cost_usd": tel["notional_cost_usd"],
            "returncode": proc.returncode,
            "telemetry_dir": str(run_dir),
            "auth": auth,
            "final_text": tel["final_text"],
            "local_process_terminated": status == "timeout",
            "note": "terminating the local CLI does not necessarily cancel remote inference",
        }
        self.invocation_ledger.append({k: row[k] for k in ("status", "observed_models", "latency_seconds", "input_tokens", "output_tokens")} | {"key": dedup_key})
        (run_dir / "summary.json").write_text(json.dumps({**row, "tool_calls": tel["tool_calls"], "errored_tool_results": tel["errored_tool_results"], "init": {k: tel[k] for k in ("init_model", "init_tools", "init_mcp_servers")}}, ensure_ascii=False, indent=2))
        return row

    def archive_conversation(self, conversation_id: str) -> None:  # no server-side conversation to archive
        return None
