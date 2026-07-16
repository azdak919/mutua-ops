#!/usr/bin/env bash
# Open a PR from current branch against default branch of a repo.
# Uses MUTUA_BOT_TOKEN when set (cross-repo); else GITHUB_TOKEN (same-repo only).
set -euo pipefail
REPO="${1:?repo owner/name}"
BRANCH="${2:?branch}"
TITLE="${3:?title}"
BODY="${4:?body}"

if [[ -n "${MUTUA_BOT_TOKEN:-}" ]]; then
  export GH_TOKEN="$MUTUA_BOT_TOKEN"
  export GITHUB_TOKEN="$MUTUA_BOT_TOKEN"
fi

if ! git -C "${5:-.}" status --porcelain | grep -q . && \
   ! git -C "${5:-.}" log origin/main..HEAD --oneline 2>/dev/null | grep -q .; then
  # if branch has commits ahead, still open PR
  :
fi

ROOT="${5:-.}"
cd "$ROOT"

# Prefer push with bot token for cross-repo
if ! git push -u origin "$BRANCH" 2>/tmp/mutua_push_err; then
  echo "::warning::git push failed (cross-repo token may be required). See docs/CROSS_REPO_AUTH.md"
  cat /tmp/mutua_push_err || true
  # produce patch artifact
  git format-patch origin/main --stdout > /tmp/mutua-bot.patch || git diff origin/main > /tmp/mutua-bot.patch || true
  echo "Patch written to /tmp/mutua-bot.patch"
  exit 0
fi

if gh pr view "$BRANCH" --repo "$REPO" >/dev/null 2>&1; then
  echo "PR already exists for $BRANCH"
  exit 0
fi

gh pr create --repo "$REPO" --base main --head "$BRANCH" --title "$TITLE" --body "$BODY" || {
  echo "::warning::gh pr create failed — ensure MUTUA_BOT_TOKEN has contents:write + pull-requests:write on $REPO"
  exit 0
}
