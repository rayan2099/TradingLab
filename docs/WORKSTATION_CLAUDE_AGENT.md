# Workstation: Claude as the reasoning agent

Paper replay only. No broker route, no real money. Separate from the frozen forward evaluation
(own journal under `~/TradingLab_Data/terminal/`, past dates only).

## Start (one command, on the Mac)

```bash
cd ~/TradingLab && git pull
python3 terminal/launch_workstation.py \
  --manifest ~/TradingLab_Data/terminal/manifest.json \
  --agent claude --max-calls 60
```

The browser opens already signed in as owner and the replay plays by itself. Claude reads each
closed 5-minute bar and writes its Arabic reading per stock. When it finds a trade it builds a PTDP
report; the replay stops and the page shows «بانتظار اعتمادك» with the report, entry, stop, target,
quantity, net R/R and planned risk. Approve, reject or wait. Nothing after the current bar is visible
to you or to Claude before you decide.

Options: `--claude-model sonnet` (faster, cheaper on quota), `--event-mode` for large universes
(the local screen picks at most a few stocks per bar for Claude), `--no-autoplay`, `--journal <file>`
to resume a session.

## What Claude can and cannot do

- Sees only what the server reveals: closed bars up to the replay clock, the paper portfolio and its own
  earlier notes. The CLI runs with every tool disabled, no MCP servers, no settings, in an empty folder.
- Can record analysis, draw levels (kept only if they equal a revealed OHLC price), propose one long trade,
  and close an open position at the next open (risk reducing). It cannot approve, advance the replay,
  move a stop, or see the owner token.
- A plan is refused before the gate if a cited bar was not revealed, the stop is wider than 3%, the
  reward/risk is under 1.5, or the target sits in a seller zone. Then `ptdp.Gate` checks the report like any
  other. Sizing is the server's: 1% risk, no leverage, 0.1% slippage per side, $0.02 minimum fee,
  5% drawdown halt. Gaps can make a loss larger than planned.

## Cost

The agent uses the Claude Code login on the Mac. With a Claude subscription login there is no per-call
bill (it uses plan quota). `ANTHROPIC_API_KEY` is removed from the agent unless `--allow-api-key` is
given, because API-key calls are billed and need the owner's approval. `--max-calls` (and optional
`--max-estimated-usd`, compared with the CLI's list-price figure) always cap a run. Measured on test data:
6–12 s per bar with `sonnet`, about 53k input tokens per call, mostly cached.

## Not claimed

No statistical edge, no calibrated success probability, no verified teacher fidelity. A replay over
data that was already studied is an operational rehearsal, not evidence.
