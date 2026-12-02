#!/usr/bin/env bash
# Safe GitHub sync for the Obsidian vault (~/TradingLab-Obsidian).
# Pull-only by default: fetch + fast-forward the tracked branch. Never forces, never
# auto-pushes, never touches uncommitted work. Pass --push to push documentation commits.
# The vault must be a git work tree of the authoritative TradingLab repo (single source of truth).
set -eo pipefail

VAULT="${TRADINGLAB_OBSIDIAN:-$HOME/TradingLab-Obsidian}"
BRANCH="${TRADINGLAB_SYNC_BRANCH:-deepseek/baseline}"

cd "$VAULT" 2>/dev/null || { echo "vault not found: $VAULT" >&2; exit 1; }
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || { echo "not a git work tree: $VAULT" >&2; exit 1; }

cur="$(git rev-parse --abbrev-ref HEAD 2>/dev/null)"
echo "current branch: ${cur:-<detached>} | target: $BRANCH"

git fetch origin --quiet

if [ "$cur" != "$BRANCH" ]; then
  if [ -n "$(git status --porcelain)" ]; then
    echo "NOT switching: uncommitted changes present. Commit or stash in the vault first." >&2
    echo "then:  git -C '$VAULT' checkout '$BRANCH'" >&2
    exit 2
  fi
  git checkout "$BRANCH" --quiet && echo "switched to $BRANCH"
fi

git pull --ff-only origin "$BRANCH"
echo "HEAD now: $(git log --oneline -1)"

if [ "${1:-}" = "--push" ]; then
  git push origin "$BRANCH" && echo "pushed $BRANCH"
else
  echo "pull-only (run with --push to push approved documentation commits)"
fi
