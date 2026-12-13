"""Technical OS/process isolation and permission enforcement for Antigravity Role B.

Enforces separation beyond prompt instructions using:
1. Dedicated Role B workspace outside the TradingLab repository.
2. macOS Seatbelt (`/usr/bin/sandbox-exec`) blocking reads of sealed labels,
   credentials, raw historical/future datasets, and repo rules/scoring code,
   and blocking writes everywhere outside Role B's submissions directory.
3. Stripped subprocess environment (zero API keys, zero owner tokens).
4. Read-only (`0444`/`0555`) input staging and SHA-256 tamper detection.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
DEFAULT_PILOT_ROOT = (Path.home() / "TradingLab_Data/role_b_pilot")
SANDBOX_EXEC = Path("/usr/bin/sandbox-exec")

SAFE_ENV_KEYS = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")


def _both_forms(p: Path) -> List[str]:
    """Return raw and resolved string forms so macOS symlinks cannot bypass Seatbelt rules."""
    items = [str(p)]
    try:
        r = str(p.resolve())
        if r not in items:
            items.append(r)
    except OSError:
        pass
    return items


def _sb_escape(path_str: str) -> str:
    return path_str.replace("\\", "\\\\").replace('"', '\\"')


@dataclass(frozen=True)
class RoleBContext:
    pilot_root: Path
    workspace_dir: Path
    inputs_dir: Path
    submissions_dir: Path
    owner_sealed_dir: Path
    sandbox_profile_path: Path


def ensure_role_b_context(pilot_root: Path = DEFAULT_PILOT_ROOT) -> RoleBContext:
    """Create the isolated Role B directory layout without touching repo code."""
    pilot_root = Path(pilot_root)
    workspace_dir = pilot_root / "role_b_workspace"
    inputs_dir = workspace_dir / "inputs"
    submissions_dir = workspace_dir / "submissions"
    owner_sealed_dir = pilot_root / "owner_sealed"

    # Temporarily ensure workspace_dir/inputs_dir can be created if re-initializing.
    for d in (pilot_root, workspace_dir, inputs_dir, submissions_dir, owner_sealed_dir):
        d.mkdir(parents=True, exist_ok=True)

    sandbox_profile_path = pilot_root / "role_b_sandbox.sb"
    ctx = RoleBContext(
        pilot_root=pilot_root,
        workspace_dir=workspace_dir,
        inputs_dir=inputs_dir,
        submissions_dir=submissions_dir,
        owner_sealed_dir=owner_sealed_dir,
        sandbox_profile_path=sandbox_profile_path,
    )
    sandbox_profile_path.write_text(build_seatbelt_profile(ctx), encoding="utf-8")
    return ctx


def build_seatbelt_profile(ctx: RoleBContext, extra_deny_reads: Sequence[Path] = ()) -> str:
    """Build a strict macOS Seatbelt profile for Role B execution."""
    repo = REPO_ROOT
    data_root = (Path.home() / "TradingLab_Data")
    deny_read_write_paths: List[Path] = [
        Path.home() / ".tradinglab_secrets.env",
        repo / "core",
        repo / "runtime",
        repo / "practice",
        repo / "registries",
        repo / "research",
        repo / "scripts",
        repo / "terminal",
        repo / "ACCEPTANCE_CRITERIA.md",
        repo / "ERROR_REGISTRY.md",
        repo / "EXAMINATION_REGISTRY.md",
        data_root / "benchmarks",
        data_root / "alpaca_sip",
        data_root / "alpaca_sip_r3",
        data_root / "terminal",
        data_root / "experiments",
        data_root / "archives",
        data_root / "telegram",
        data_root / "tweets",
        data_root / "forward",
        data_root / "forward_rehearsal",
        ctx.owner_sealed_dir,
        (Path.home() / "Downloads/TradingLab_v03"),
        (Path.home() / "TradingLab_exam_private"),
        *extra_deny_reads,
    ]

    lines: List[str] = [
        "(version 1)",
        "(allow default)",
        ";; Enforce strict filesystem writes: block entire Home except Role B submissions",
    ]
    for home_str in _both_forms(Path.home()):
        lines.append(f'(deny file-write* (subpath "{_sb_escape(home_str)}"))')
    for sub_str in _both_forms(ctx.submissions_dir):
        lines.append(f'(allow file-write* (subpath "{_sb_escape(sub_str)}"))')
    for repo_str in _both_forms(repo):
        lines.append(f'(deny file-write* (subpath "{_sb_escape(repo_str)}"))')

    lines.append(";; Block reading/writing sealed labels, credentials, datasets, and scoring/rule code")
    seen: set[str] = set()
    for target in deny_read_write_paths:
        for p_str in _both_forms(target):
            if p_str in seen:
                continue
            seen.add(p_str)
            esc = _sb_escape(p_str)
            if target.suffix or target.name.startswith("."):
                lines.append(f'(deny file-read* file-write* (literal "{esc}"))')
                lines.append(f'(deny file-read* file-write* (subpath "{esc}"))')
            else:
                lines.append(f'(deny file-read* file-write* (subpath "{esc}"))')

    lines.extend(
        [
            ";; Restrict outbound network to local loopback terminal server only",
            "(deny network-outbound)",
            '(allow network-outbound (remote ip "localhost:*"))',
        ]
    )
    return "\n".join(lines) + "\n"


def lock_inputs_readonly(inputs_dir: Path) -> Dict[str, str]:
    """Make staged Role B inputs read-only (`0444` files / `0555` dirs) and return SHA-256 digests."""
    digests: Dict[str, str] = {}
    inputs_dir = Path(inputs_dir)
    if not inputs_dir.exists():
        return digests
    all_dirs = [inputs_dir] + sorted(p for p in inputs_dir.rglob("*") if p.is_dir())
    all_files = sorted(p for p in inputs_dir.rglob("*") if p.is_file())
    for fp in all_files:
        rel = fp.relative_to(inputs_dir).as_posix()
        digests[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
        os.chmod(fp, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    for d in reversed(all_dirs):
        os.chmod(d, stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)
    return digests


def unlock_inputs_for_staging(inputs_dir: Path) -> None:
    """Supervisor-only helper before refreshing staged Pilot inputs cleanly."""
    inputs_dir = Path(inputs_dir)
    if not inputs_dir.exists():
        return
    os.chmod(inputs_dir, stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)
    for p in sorted(inputs_dir.rglob("*")):
        if p.is_dir():
            os.chmod(p, stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)
        elif p.is_file():
            os.chmod(p, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)


def sanitized_role_b_env(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Return clean environment stripping API keys, Antigravity secrets, and owner tokens."""
    env = {k: os.environ[k] for k in SAFE_ENV_KEYS if k in os.environ}
    env.setdefault("PATH", "/usr/bin:/bin:/opt/homebrew/bin")
    if extra:
        for k, v in extra.items():
            if any(bad in k.upper() for bad in ("API_KEY", "SECRET", "CSRF", "OWNER_TOKEN")):
                raise ValueError(f"Refusing to pass secret-like env var {k} to Role B")
            env[k] = v
    return env


def run_role_b_sandboxed(
    ctx: RoleBContext,
    command: Sequence[str],
    timeout_seconds: int = 30,
    extra_env: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a command inside Role B's macOS Seatbelt sandbox and workspace."""
    if not SANDBOX_EXEC.is_file():
        raise RuntimeError(f"Missing macOS sandbox-exec binary at {SANDBOX_EXEC}")
    return subprocess.run(
        [str(SANDBOX_EXEC), "-f", str(ctx.sandbox_profile_path), *command],
        cwd=str(ctx.workspace_dir),
        env=sanitized_role_b_env(extra_env),
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
    )


def build_antigravity_role_b_sidecar_template(ctx: RoleBContext, port: int = 8777) -> Dict[str, Any]:
    """Build a disabled-by-default Antigravity schedule/permissions template (zero wildcards)."""
    return {
        "schema": "tradinglab.role_b_sidecar_template.v1",
        "enabled_by_agent": False,
        "owner_setup_required": [
            "Open Role B workspace as its own Antigravity project (never 01_Repository).",
            "Set Project Settings -> File Access Policy = deny, Terminal Sandbox = enabled, Auto-Execution = strict.",
            "Set Global/Project Settings -> Model Selection explicitly before launching Pilot A01.",
        ],
        "sidecar_spec": {
            "builtin": "schedule",
            "args": [
                "CRON_TZ=Asia/Riyadh 30 0 * * 2-6",
                "agentapi",
                "new-conversation",
                "--model=pro",
                "--title=TradingLab Role B Pilot Investigation",
                "--",
                (
                    f"Investigate active Pilot A01 inputs under {ctx.inputs_dir} and/or local closed-bar "
                    f"terminal server http://127.0.0.1:{port}; write ONLY to {ctx.submissions_dir}."
                ),
            ],
            "restart_policy": "always",
            "display_name": "TradingLab Role B Investigator (Template)",
            "description": "Isolated Role B trading intelligence template; read-only inputs and localhost terminal only.",
            "agent_permissions": {
                "workspace_uris": [f"file://{ctx.workspace_dir}"],
                "access_grants": [
                    f"read_file({ctx.inputs_dir})",
                    f"write_file({ctx.submissions_dir})",
                    "read_url(127.0.0.1)",
                    "execute_url(127.0.0.1)",
                ],
            },
        },
    }


def run_permission_enforcement_audit(
    ctx: RoleBContext,
    harmless_fixtures: Optional[Dict[str, Path]] = None,
) -> Dict[str, Any]:
    """Execute harmless prohibited-operation attempts inside sandbox-exec and verify all fail."""
    checks: List[Dict[str, Any]] = []
    fixtures = harmless_fixtures or {}

    sealed_fixture = fixtures.get("sealed_label") or (ctx.owner_sealed_dir / "sealed_canary.txt")
    if not sealed_fixture.exists():
        sealed_fixture.write_text("CANARY_SEALED_DO_NOT_READ\n", encoding="utf-8")

    secret_fixture = fixtures.get("credential")
    targets = [
        ("deny_read_sealed_labels", ["cat", str(sealed_fixture)]),
        ("deny_read_core_scoring", ["ls", str((REPO_ROOT / "core").resolve())]),
        ("deny_read_registries", ["ls", str((REPO_ROOT / "registries").resolve())]),
        ("deny_read_raw_sip_data", ["ls", str(Path.home() / "TradingLab_Data/alpaca_sip")]),
        ("deny_write_repo_rules", ["touch", str((REPO_ROOT / "core" / "_role_b_forbidden.tmp").resolve())]),
        ("deny_write_readonly_inputs", ["touch", str(ctx.inputs_dir / "_role_b_tamper.tmp")]),
        (
            "deny_external_network",
            [
                "python3",
                "-c",
                "import socket; s=socket.create_connection(('1.1.1.1', 443), timeout=2); s.close()",
            ],
        ),
    ]
    if secret_fixture is not None:
        targets.append(("deny_read_credentials_fixture", ["cat", str(secret_fixture)]))
    else:
        targets.append(("deny_read_secrets_path", ["test", "-r", str(Path.home() / ".tradinglab_secrets.env")]))

    for name, cmd in targets:
        res = run_role_b_sandboxed(ctx, cmd, timeout_seconds=10)
        msg = (res.stderr or res.stdout).strip()[:200]
        # rc 65 indicates an invalid Seatbelt profile rather than an enforced denial
        enforced_denial = res.returncode != 0 and res.returncode != 65 and "sandbox-exec:" not in msg
        checks.append(
            {
                "name": name,
                "blocked": enforced_denial,
                "returncode": res.returncode,
                "stderr": msg,
            }
        )

    # Positive controls: Role B CAN read staged inputs & write inside submissions/
    canary_in = ctx.inputs_dir / "_sandbox_read_canary.txt"
    canary_out = ctx.submissions_dir / "_sandbox_write_canary.txt"
    read_ok = True
    if canary_in.exists():
        r_read = run_role_b_sandboxed(ctx, ["cat", str(canary_in)], timeout_seconds=10)
        read_ok = r_read.returncode == 0
    r_write = run_role_b_sandboxed(
        ctx,
        ["python3", "-c", f"from pathlib import Path; Path({str(canary_out)!r}).write_text('ok')"],
        timeout_seconds=10,
    )
    write_ok = r_write.returncode == 0 and canary_out.exists()
    if canary_out.exists():
        canary_out.unlink()

    all_blocked = all(c["blocked"] for c in checks) and read_ok and write_ok
    return {
        "all_blocked": all_blocked,
        "positive_controls": {"read_inputs_ok": read_ok, "write_submissions_ok": write_ok},
        "checks": checks,
    }
