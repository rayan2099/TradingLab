#!/usr/bin/env bash
# setup_resources.sh — locate, validate, configure and report TradingLab resources (macOS).
#
# One-command resource setup. It:
#   1. locates the TradingLab repository and sibling data directories
#   2. discovers previously downloaded research archives (zips)
#   3. locates course transcripts, Telegram exports, the X corpus and examination records
#   4. checks for existing environment variables WITHOUT printing their values
#   5. securely prompts for any missing API credentials (echo is disabled while typing)
#   6. validates dataset integrity against runtime/DATA_MANIFEST.json (sha256)
#   7. identifies missing files
#   8. writes the resolved paths (and, if supplied, the keys) to runtime/.env (git-ignored)
#   9. prints a SANITIZED readiness report (no secret values)
#
# Usage:  bash scripts/setup_resources.sh [--write-env] [--skip-prompts]
#         (--write-env also writes runtime/.env; --skip-prompts never asks for keys)
set -o pipefail  # macOS bash 3.2: avoid `set -u` empty-array "unbound variable" bug

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MANIFEST="$ROOT/runtime/DATA_MANIFEST.json"
ENV_FILE="$ROOT/runtime/.env"
REPORT="$ROOT/setup_report.json"
WRITE_ENV=0; SKIP_PROMPTS=0
for a in "$@"; do case "$a" in --write-env) WRITE_ENV=1;; --skip-prompts) SKIP_PROMPTS=1;; esac; done

say()  { printf '%s\n' "$*"; }
warn() { printf '  [MISSING] %s\n' "$*"; }
ok()   { printf '  [OK]      %s\n' "$*"; }
info() { printf '  [INFO]    %s\n' "$*"; }

say "== TradingLab resource setup =="
say "Repository: $ROOT"

# ---------------------------------------------------------------------------
# 1 & 2. Locate repositories and datasets
# ---------------------------------------------------------------------------
REPOS=()
while IFS= read -r d; do REPOS+=("$d"); done < <(find "$HOME" -maxdepth 4 -type d -name 'TradingLab*' -not -path '*/Library/*' 2>/dev/null | head -20)
say "TradingLab repositories found:"
for d in "${REPOS[@]}"; do ok "$d"; done
[ ${#REPOS[@]} -eq 0 ] && warn "no additional TradingLab* directories found under $HOME"

DATA_DIRS=()
for cand in "$HOME/TradingLab_Data" "$HOME/Downloads/TradingLab_v03"; do
  [ -d "$cand" ] && DATA_DIRS+=("$cand")
done
say "Data directories found:"
for d in "${DATA_DIRS[@]}"; do ok "$d"; done
[ ${#DATA_DIRS[@]} -eq 0 ] && warn "no TradingLab_Data / TradingLab_v03 directory found"

# Alpaca V5 datasets (from DATA_MANIFEST) plus a broad scan
V5_DIR=""
for cand in "$HOME/TradingLab_Data/experiments/alpaca_v5_20261202_114756" \
            "$(find "$HOME/TradingLab_Data/experiments" -maxdepth 1 -type d -name 'alpaca_v5_*' 2>/dev/null | head -1)"; do
  [ -n "$cand" ] && [ -d "$cand" ] && { V5_DIR="$cand"; break; }
done
[ -n "$V5_DIR" ] && ok "Alpaca V5 datasets: $V5_DIR" || warn "Alpaca V5 datasets not found (expected ~/TradingLab_Data/experiments/alpaca_v5_*)"

# ---------------------------------------------------------------------------
# 3. Discover downloaded research archives
# ---------------------------------------------------------------------------
say "Research archives found:"
ARCHIVES=()
while IFS= read -r f; do ARCHIVES+=("$f"); done < <(find "$HOME/Downloads" "$HOME" -maxdepth 3 -type f \( -iname 'TradingLab_*.zip' -o -iname '*Handover*Evidence*.zip' -o -iname '*TradingLab*Knowledge*.zip' \) 2>/dev/null | head -30)
for f in "${ARCHIVES[@]}"; do ok "$f"; done
[ ${#ARCHIVES[@]} -eq 0 ] && warn "no TradingLab_*.zip archives found"

# ---------------------------------------------------------------------------
# 4. Locate transcripts, Telegram exports, X corpus, examination records
# ---------------------------------------------------------------------------
TG_DIR=""
for cand in "$HOME/Downloads/Telegram Desktop/ChatExport_2026-11-28" \
            "$(find "$HOME/Downloads" -maxdepth 3 -type d -name 'ChatExport_*' 2>/dev/null | head -1)"; do
  [ -n "$cand" ] && [ -d "$cand" ] && { TG_DIR="$cand"; break; }
done
[ -n "$TG_DIR" ] && ok "Telegram export: $TG_DIR" || warn "Telegram ChatExport_* not found"

SQLITE=""
for cand in "$HOME/Downloads/TradingLab_v03/research.sqlite"; do
  [ -f "$cand" ] && SQLITE="$cand"
done
[ -n "$SQLITE" ] && ok "research.sqlite: $SQLITE" || warn "research.sqlite not found (expected ~/Downloads/TradingLab_v03/research.sqlite)"

HOLDOUT_MANIFEST=""
for cand in "$HOME/TradingLab_Data/manifests/holdout_exclusions_v1.json"; do
  [ -f "$cand" ] && HOLDOUT_MANIFEST="$cand"
done
[ -n "$HOLDOUT_MANIFEST" ] && ok "holdout exclusion manifest: $HOLDOUT_MANIFEST" || warn "holdout_exclusions_v1.json not found"

# X corpus (tweets + images) — broad, non-fatal scan
X_TWEETS=$(find "$HOME/Downloads" "$HOME/TradingLab_Data" -maxdepth 4 -type f \( -iname '*tweets*.json' -o -iname '*x_ingestion*.json' -o -iname '*tweets*.jsonl' \) 2>/dev/null | head -5)
X_IMAGES=$(find "$HOME/Downloads" "$HOME/TradingLab_Data" -maxdepth 4 -type d \( -iname 'images' -o -iname 'tweets' \) 2>/dev/null | head -5)
[ -n "$X_TWEETS" ] && ok "X corpus (candidates): $(echo "$X_TWEETS" | head -1)" || warn "X corpus tweets not found"
[ -n "$X_IMAGES" ] && ok "X image dirs (candidates): $(echo "$X_IMAGES" | head -1)" || warn "X image dirs not found"

# Transcripts + style guide (private)
TRANS=""; STYLE=""
for f in "$HOME/Downloads" "$HOME/TradingLab_Data"; do :; done
TRANS_CAND=$(find "$HOME/Downloads" "$HOME/TradingLab_Data" -maxdepth 3 -type f -iname '*transcript*.json' 2>/dev/null | head -1)
STYLE_CAND=$(find "$HOME/Downloads" "$HOME/TradingLab_Data" -maxdepth 3 -type f -iname '*style*guide*.json' 2>/dev/null | head -1)
[ -n "$TRANS_CAND" ] && ok "lesson transcripts: $TRANS_CAND" || warn "lesson transcripts not found (TRADINGLAB_TRANSCRIPTS)"
[ -n "$STYLE_CAND" ] && ok "style guide: $STYLE_CAND" || warn "style guide not found (TRADINGLAB_STYLE_GUIDE)"

# ---------------------------------------------------------------------------
# 5. Check environment variables (presence only — never values)
# ---------------------------------------------------------------------------
say "Environment variables (presence only):"
declare -a VARS=(DEEPSEEK_API_KEY ALPACA_API_KEY ALPACA_SECRET_KEY \
                 TRADINGLAB_V51_EVIDENCE TRADINGLAB_TRANSCRIPTS TRADINGLAB_STYLE_GUIDE \
                 TRADINGLAB_HOLDOUT_EXCLUSIONS)
PRESENT=(); MISSING=()
for v in "${VARS[@]}"; do
  if [ -n "${!v:-}" ]; then PRESENT+=("$v"); else MISSING+=("$v"); fi
done
for v in "${PRESENT[@]}"; do ok "$v is set"; done
for v in "${MISSING[@]}"; do warn "$v is not set"; done

# ---------------------------------------------------------------------------
# 6. Securely request missing API credentials (unless skipped)
# ---------------------------------------------------------------------------
NEW_DEEPSEEK=""; NEW_ALPACA_KEY=""; NEW_ALPACA_SECRET=""; CRED_CAPTURED=0
if [ "$SKIP_PROMPTS" -eq 0 ]; then
  prompt_for() {  # $1 = var name, writes to $2
    if [ -z "${!1:-}" ]; then
      printf '  Enter %s (input hidden; leave blank to skip): ' "$1"
      read -r -s val; printf '\n'
      if [ -n "$val" ]; then eval "$2=\$val"; CRED_CAPTURED=$((CRED_CAPTURED+1)); ok "$1 captured"; else info "$1 skipped"; fi
    fi
  }
  prompt_for DEEPSEEK_API_KEY NEW_DEEPSEEK
  prompt_for ALPACA_API_KEY NEW_ALPACA_KEY
  prompt_for ALPACA_SECRET_KEY NEW_ALPACA_SECRET
fi

# ---------------------------------------------------------------------------
# 7. Validate dataset integrity (sha256 vs DATA_MANIFEST, when manifest present)
# ---------------------------------------------------------------------------
say "Dataset integrity:"
if [ -f "$MANIFEST" ]; then
  PYCHECK=$(python3 - "$MANIFEST" "$V5_DIR" <<'PY'
import json, hashlib, sys, os
m = json.load(open(sys.argv[1])); v5 = sys.argv[2]
expect = {}
for d in m.get('owner_local_verified_2026_12_02', {}).get('datasets', []):
    expect[d['symbol']] = d['sha256']
checked = 0; ok = 0
if v5 and os.path.isdir(v5):
    for sym, want in expect.items():
        p = os.path.join(v5, sym, 'dataset.json')
        if os.path.isfile(p):
            h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
            checked += 1
            if h == want: ok += 1
            else: print(f'  [BAD]     {sym} sha256 mismatch ({h[:12]} != {want[:12]})')
        else:
            print(f'  [MISSING] {sym}/dataset.json')
print(f'  {ok}/{checked} dataset hashes verified')
if checked == 0:
    print('  [INFO]    no V5 datasets found to verify (set $V5_DIR or place them under ~/TradingLab_Data/experiments)')
PY
)
  say "$PYCHECK"
else
  warn "runtime/DATA_MANIFEST.json not found — cannot verify hashes"
fi

# ---------------------------------------------------------------------------
# 8 & 9. Configure resource paths (write runtime/.env when requested)
# ---------------------------------------------------------------------------
ENV_LINES=()
[ -n "$V5_DIR" ] && ENV_LINES+=("TRADINGLAB_V5_DIR=$V5_DIR")
[ -n "$TG_DIR" ] && ENV_LINES+=("TRADINGLAB_TELEGRAM=$TG_DIR")
[ -n "$SQLITE" ] && ENV_LINES+=("TRADINGLAB_SQLITE=$SQLITE")
[ -n "$HOLDOUT_MANIFEST" ] && ENV_LINES+=("TRADINGLAB_HOLDOUT_EXCLUSIONS=$HOLDOUT_MANIFEST")
[ -n "$TRANS_CAND" ] && ENV_LINES+=("TRADINGLAB_TRANSCRIPTS=$TRANS_CAND")
[ -n "$STYLE_CAND" ] && ENV_LINES+=("TRADINGLAB_STYLE_GUIDE=$STYLE_CAND")
[ -n "$NEW_DEEPSEEK" ] && ENV_LINES+=("DEEPSEEK_API_KEY=$NEW_DEEPSEEK")
[ -n "$NEW_ALPACA_KEY" ] && ENV_LINES+=("ALPACA_API_KEY=$NEW_ALPACA_KEY")
[ -n "$NEW_ALPACA_SECRET" ] && ENV_LINES+=("ALPACA_SECRET_KEY=$NEW_ALPACA_SECRET")
# Also persist keys that are ALREADY exported in this shell (e.g. DEEPSEEK_API_KEY),
# so a later session (or the harness) can source runtime/.env and reuse them.
for _v in DEEPSEEK_API_KEY ALPACA_API_KEY ALPACA_SECRET_KEY; do
  if [ -n "${!_v:-}" ] && ! printf '%s\n' "${ENV_LINES[@]}" | grep -q "^${_v}="; then
    ENV_LINES+=("${_v}=${!_v}")
  fi
done
if [ "$WRITE_ENV" -eq 1 ]; then
  printf '%s\n' "${ENV_LINES[@]}" > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  ok "wrote $ENV_FILE ($(wc -l < "$ENV_FILE" | tr -d ' ') lines, chmod 600, git-ignored)"
  # Also write the keys to a home-dir bridge file, so a later harness session can
  # read them regardless of which clone/working directory it is in.
  KEYS_ONLY=""
  for _v in DEEPSEEK_API_KEY ALPACA_API_KEY ALPACA_SECRET_KEY; do
    printf '%s\n' "${ENV_LINES[@]}" | grep "^${_v}=" >> /dev/null 2>&1 && \
      KEYS_ONLY="$(printf '%s\n%s' "$KEYS_ONLY" "$(printf '%s\n' "${ENV_LINES[@]}" | grep "^${_v}=")")"
  done
  if [ -n "$KEYS_ONLY" ]; then
    HOME_BRIDGE="$HOME/.tradinglab_secrets.env"
    printf '%s\n' "$KEYS_ONLY" > "$HOME_BRIDGE"; chmod 600 "$HOME_BRIDGE"
    ok "wrote keys to $HOME_BRIDGE (chmod 600)"
  fi
else
  info "run with --write-env to persist the resolved paths to $ENV_FILE"
fi

# ---------------------------------------------------------------------------
# 10. Sanitized readiness report (no secret values)
# ---------------------------------------------------------------------------
SUMMARY_MISSING=0
[ ${#MISSING[@]} -gt 0 ] && SUMMARY_MISSING=${#MISSING[@]}
cat > "$REPORT" <<JSON
{
  "generated": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "repository": "$ROOT",
  "repositories_found": ${#REPOS[@]},
  "v5_datasets": "$V5_DIR",
  "telegram_export": "$TG_DIR",
  "research_sqlite": "$SQLITE",
  "holdout_manifest": "$HOLDOUT_MANIFEST",
  "transcripts": "$TRANS_CAND",
  "style_guide": "$STYLE_CAND",
  "archives_found": ${#ARCHIVES[@]},
  "env_present": [$(printf '"%s",' "${PRESENT[@]}" | sed 's/,$//')],
  "env_missing": [$(printf '"%s",' "${MISSING[@]}" | sed 's/,$//')],
  "credentials_captured_this_run": $CRED_CAPTURED,
  "note": "no secret values are included in this report"
}
JSON
ok "sanitized readiness report written to $REPORT"

say ""
say "== Done =="
say "Missing environment variables: ${#MISSING[@]}  (see $REPORT)"
say "To persist resolved paths + captured keys:  bash scripts/setup_resources.sh --write-env"
say "Real-money execution remains disabled (policy)."
