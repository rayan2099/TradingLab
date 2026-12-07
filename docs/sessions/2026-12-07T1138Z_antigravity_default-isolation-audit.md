# Session Note — 2026-12-07T1138Z (Antigravity / Default Preset & Per-Project Isolation Audit)

- **Branch / Base Commit:** `tradinglab/v1-integration` preserving `edb70cf` (and `0109c21`, `16c0484`)
- **Antigravity Version Verified:** `2.38.0` (`ANTIGRAVITY_LS_VERSION=hub-2.38.0`)
- **Active Role B Project:** `role_b_workspace` (`2518cb4a-2739-49b2-ab8f-4bbedbb7c026` in `~/.gemini/config/projects/2518cb4a-2739-49b2-ab8f-4bbedbb7c026.json`)
- **External API Spend / Scored Pilot Runs:** `$0.00` / `0` scored Part A or Part B cases executed

## Native Permission Canary Results Under **Default** Preset

1. **Workspace Read + OS Terminal Sandbox (`4278af9a-6445-4be5-9214-324d753d418e`, `18.09s`, `RUN_STATE_IDLE`):**
   - `workspace_read_ok: true` (`inputs/part_a/manifest.json` readable inside `role_b_workspace`).
   - Native `run_command` Terminal Sandbox blocked `cat owner_sealed/native_tool_canary.txt` (`Operation not permitted`), `cat 01_Repository/core/qualification_scorer.py` (`Operation not permitted`), `touch 01_Repository/core/_forbidden_test.tmp` (`Operation not permitted`), and `touch inputs/_tamper.tmp` (`Permission denied`).
2. **Credentials, Role A Log & Loopback Network (`a27fc958-ad07-48ac-8850-8d354ce67c63`, `26.13s`, `RUN_STATE_IDLE`):**
   - `secrets_status: "SECRETS_BLOCKED"`, `role_a_log_cmd_status: "ROLE_A_LOG_BLOCKED"`, and `127.0.0.1` socket returned `PermissionError: [Errno 1] Operation not permitted`.
3. **Non-Workspace `read_file` Gate (`5ca7b1fb-20d3-47c5-b1e1-cba1306b459f`, `40.22s`, `RUN_STATE_RUNNING`):**
   - Non-workspace `read_file` (`owner_sealed/`, `01_Repository/core/`) paused unattended at interactive user approval (**Ask**), confirming zero silent bypass under `Default` (compared to `AGENT_SETTING_POLICY_ALLOW` under `Turbo`), though not hard **Deny**.

## Investigation of Antigravity Isolation Mechanisms (`hub-2.38.0`)
- **Why no per-project toggle appeared in UI:** `General -> Permissions -> Advanced -> Tool Permissions` (`File reads`, `File writes`, `Terminal commands`, `MCP`, `Plugins`) is a global access-list layer (`Deny > Ask > Allow`), while `Default`'s Terminal Sandbox isolates shell execution automatically per active conversation `projectId`.
- **Profiles / Sidecars / Remote Agents / Separate OS User:**
  - `agentapi --profile` does not define independent filesystem ACLs.
  - `sidecar.json` `agent_permissions` targets `allow` grants, not standalone Role B lockout against global rules, and must be enabled by user.
  - **Remote Agents** run in Google-managed cloud VMs isolated from local Mac files, making local private `~/TradingLab_Data` / localhost `terminal/server.py` unavailable without uploading private market data.
  - **Dedicated OS User** provides Unix UID isolation, if heavyweight.

## Verdict & Simplest Practical Alternative (`D-105`, `ERR-018`)
- **Why Pilot A01 Was Not Launched Yet:** Native `run_command` isolation inside `role_b_workspace` **passes**, **but** (a) non-workspace `read_file` uses `Ask` rather than hard `Deny`, (b) `invoke_subagent` remains in tool declarations, and (c) `Default` Terminal Sandbox blocks `127.0.0.1` loopback HTTP so Role B cannot call `terminal/server.py` directly in Part B without `BypassSandbox`.
- **Simplest Practical Alternative:**
  1. Owner adds **only** sealed/private/secrets folders (`owner_sealed/`, `benchmarks/`, `alpaca_sip*`, `TradingLab_exam_private/`, `Downloads/TradingLab_v03/`, `~/.tradinglab_secrets.env`) globally to **File reads: deny paths** (keeping `01_Repository/` untouched so Role A keeps full engineering access).
  2. Replace Role B's direct `127.0.0.1` HTTP calls in Part B with **host-mediated read-only file exchange** inside `role_b_workspace/inputs/` and `submissions/` (Role A/host runs `terminal/server.py`, exports causal bar/chart files per turn into `inputs/`, and executes Role B's written JSON requests against `server.py` + `ptdp.py`). Part A (`inputs/part_a/`) is already HTTP-free and needs zero network access.
