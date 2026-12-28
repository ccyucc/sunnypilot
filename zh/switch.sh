#!/usr/bin/env bash
# Runs on the C3X. Makes sunnypilot's own updater follow the Chinese version on GitHub.
# Usage: switch.sh [restore]
set -eu
if [ "$(id -u)" = 0 ] && id comma >/dev/null 2>&1; then exec sudo -u comma bash "$0" "$@"; fi
URL="${URL:-https://github.com/ccyucc/sunnypilot}"
BRANCH="${BRANCH:-release-tizi}"
ROOT="${OPENPILOT_DIR:-/data/openpilot}"
PARAMS="${PARAMS_DIR:-/data/params/d}"
BAK="${BACKUP_DIR:-/data/zh-cht-backup}"
target() { printf %s "$1" > "$PARAMS/.zh_tmp"; mv -f "$PARAMS/.zh_tmp" "$PARAMS/UpdaterTargetBranch"; sync; }

[ -d "$ROOT/.git" ] && [ -d "$PARAMS" ] || { echo "STOP: sunnypilot not found in $ROOT. Nothing changed."; exit 1; }
cd "$ROOT"
if [ "${1:-}" = restore ]; then
  [ -s "$BAK/origin" ] && [ -s "$BAK/branch" ] || { echo "STOP: no saved source found."; exit 1; }
  git remote set-url origin "$(cat "$BAK/origin")"; target "$(cat "$BAK/branch")"
  echo "OK: back to $(cat "$BAK/origin"), branch $(cat "$BAK/branch")."
else
  if ! git ls-remote "$URL" "refs/heads/$BRANCH" > /tmp/zh_ls 2>&1 || [ ! -s /tmp/zh_ls ]; then
    echo "STOP: cannot reach $URL $BRANCH. Check the C3X internet. Nothing changed."; exit 1
  fi
  if [ "$(git remote get-url origin)" != "$URL" ]; then
    mkdir -p "$BAK"
    git remote get-url origin > "$BAK/origin"; git rev-parse --abbrev-ref HEAD > "$BAK/branch"
  fi
  git remote set-url origin "$URL"; target "$BRANCH"
  echo "OK: updates now come from $URL, branch $BRANCH."
fi
echo "Next: reboot, then Settings - Software - CHECK, DOWNLOAD, INSTALL."
