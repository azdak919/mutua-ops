#!/usr/bin/env bash
# Install a global prepare-commit-msg hook adding Signed-off-by (DCO).
#
# Every mutua repo runs .github/workflows/dco.yml, which requires
# ^Signed-off-by: .+ <.+>$ on each pushed commit. Bots already use
# `git commit -s`; human and agent commits need this hook, otherwise the
# DCO job fails on every push to main.
#
# Idempotent. Run once per workstation:
#   bash scripts/ci/install-dco-hook.sh
set -euo pipefail

hooks_dir="${HOME}/.config/git/hooks"
hook="${hooks_dir}/prepare-commit-msg"

mkdir -p "$hooks_dir"

cat > "$hook" <<'HOOK'
#!/bin/sh
# DCO: append Signed-off-by when the message does not already carry one.
msg_file="$1"

grep -qE '^Signed-off-by: ' "$msg_file" && exit 0

name=$(git config user.name)
mail=$(git config user.email)
[ -n "$name" ] && [ -n "$mail" ] || exit 0

printf '\nSigned-off-by: %s <%s>\n' "$name" "$mail" >> "$msg_file"
HOOK

chmod +x "$hook"

# core.hooksPath replaces per-repo .git/hooks; check before clobbering a setup.
current="$(git config --global core.hooksPath || true)"
if [ -n "$current" ] && [ "$current" != "$hooks_dir" ]; then
  echo "::warning::core.hooksPath already set to $current — leaving it alone."
  echo "Copy $hook into $current manually."
  exit 0
fi

git config --global core.hooksPath "$hooks_dir"
echo "[ok] $hook installed; core.hooksPath=$hooks_dir"
