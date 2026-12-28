#!/usr/bin/env bash
# Build the Chinese version of the newest official release and publish it.
# env: UPSTREAM, PUBLISH (git URLs), BRANCH, FORCE=1 to rebuild, WORK (scratch folder)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BRANCH="${BRANCH:-release-tizi}"
WORK="${WORK:-$(mktemp -d)}"
TREE="$WORK/tree"
PO=openpilot/selfdrive/ui/translations/app_zh-CHT.po
FONT=openpilot/selfdrive/assets/fonts/NotoSansCJKtc-Regular.otf

up=$(git ls-remote "$UPSTREAM" "refs/heads/$BRANCH" | cut -f1)
[ -n "$up" ] || { echo "ERROR: official branch $BRANCH not found"; exit 1; }
kit=$(cat "$HERE/apply.py" "$HERE/sync.sh" "$HERE/translations.json" "$HERE/NotoSansCJKtc-Regular.otf" | sha256sum | cut -c1-12)
mark="zh-cht: official=$up kit=$kit"
old=$(git ls-remote "$PUBLISH" "refs/heads/$BRANCH" | cut -f1)
if [ -n "$old" ] && [ "${FORCE:-0}" != 1 ]; then
  git init -q "$WORK/old"
  git -C "$WORK/old" fetch -q --depth 1 --filter=tree:0 "$PUBLISH" "$old"
  if git -C "$WORK/old" log -1 --format=%B FETCH_HEAD | grep -qxF "$mark"; then
    echo "Already up to date: $mark"; exit 0
  fi
fi

git clone -q --depth 1 -b "$BRANCH" "$UPSTREAM" "$TREE"
cd "$TREE"
[ "$(git rev-parse HEAD)" = "$up" ] || { echo "ERROR: the official branch moved during the run, try again"; exit 1; }
[ -f prebuilt ] || { echo "ERROR: the official branch is not prebuilt"; exit 1; }
[ -z "$(git ls-tree -r HEAD | awk '$2 == "commit"')" ] || { echo "ERROR: submodules in the release"; exit 1; }
[ ! -d .github/workflows ] || { echo "ERROR: the release now carries workflows"; exit 1; }
cp "$PO" "$WORK/official.po"

python3 "$HERE/apply.py" "$TREE" "$WORK/report.md"

git add -- "$PO" "$FONT"
changed=$(git diff --cached --name-only | sort)
[ "$changed" = "$(printf '%s\n' "$FONT" "$PO" | sort)" ] && [ -z "$(git status --porcelain | grep -v '^M  ' || true)" ] || {
  echo "ERROR: expected only the translation and font to change, got:"; git status --porcelain; exit 1; }

# one commit without parents, dated like the official one, so C3X shows the official version and date
export GIT_AUTHOR_NAME="zh-cht sync" GIT_AUTHOR_EMAIL="zh-cht-sync@users.noreply.github.com"
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
GIT_AUTHOR_DATE=$(git log -1 --format=%cI) && export GIT_AUTHOR_DATE GIT_COMMITTER_DATE="$GIT_AUTHOR_DATE"
new=$({ git log -1 --format=%B; echo; echo "$mark"; } | git commit-tree "$(git write-tree)")
git push -q --force-with-lease="refs/heads/$BRANCH:$old" "$PUBLISH" "$new:refs/heads/$BRANCH"
echo "Published $new ($mark)"
[ -z "${GITHUB_OUTPUT:-}" ] || { echo "published=$new" >> "$GITHUB_OUTPUT"; echo "report=$WORK/report.md" >> "$GITHUB_OUTPUT"; }
