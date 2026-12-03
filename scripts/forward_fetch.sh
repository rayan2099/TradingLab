#!/usr/bin/env bash
# Post-close fetch for forward paper trading (FORWARD_PROTOCOL § 2). Run at 21:15 UTC or later (winter time),
# at least 15 minutes after the 16:00 ET close, because the free SIP history cannot serve the last 15 minutes.
#   scripts/forward_fetch.sh YYYY-MM-DD
# Universe: the U3 directories under ~/TradingLab_Data/alpaca_sip_r3 (private), plus SPY. Output:
# ~/TradingLab_Data/alpaca_sip_fwd (private, never committed). Credentials are read inside a subshell only.
set -euo pipefail
D="${1:?session date YYYY-MM-DD}"
HIST="${TRADINGLAB_SIP:-$HOME/TradingLab_Data/alpaca_sip_r3}"
OUT="${TRADINGLAB_SIP_FWD:-$HOME/TradingLab_Data/alpaca_sip_fwd}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
LIST="$(mktemp)"
python3 - "$HIST" "$LIST" <<'PY'
import json, os, sys
root, out = sys.argv[1], sys.argv[2]
json.dump(sorted(s for s in os.listdir(root) if os.path.isdir(os.path.join(root, s)) and s != 'SPY'), open(out, 'w'))
PY
(
  set +x; set -a
  # shellcheck disable=SC1090
  source "$HOME/.tradinglab_secrets.env"
  python3 "$HERE/scripts/acquire_alpaca_sip.py" --symbols-file "$LIST" --extra SPY --out "$OUT" \
    --start 2026-11-25 --intraday-start 2026-11-25 --end "${D}T21:00:00Z" --timeframes daily,15m,5m > "$OUT.fetch.log" 2>&1
)
rm -f "$LIST"
python3 - "$OUT" "$D" <<'PY'
import json, sys
m = json.load(open(sys.argv[1] + '/manifest.json'))
bad = [s for s, e in m['symbols'].items() if any('error' in v for v in e['timeframes'].values())]
print(f"fetched {len(m['symbols'])} symbols to {m['end']}; errors: {len(bad)}")
PY
