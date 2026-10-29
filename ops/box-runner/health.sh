#!/bin/bash
# Santé des runners auto-hébergés Mutua : écrit health.json ; état "down" si un runner est hors ligne côté GitHub.
O=azdak919; out=/home/box/gh-runners/health.json; bad=""
for r in mutua mutua-studio mutua-jurisdictions mutua-ops focus-group claw-kit rate-my-fonctionnaire a-hauteur-deau-kiamika; do
  s=$(gh api repos/$O/$r/actions/runners -q '[.runners[]|select(.status=="online")]|length' 2>/dev/null || echo 0)
  [ "${s:-0}" -ge 1 ] || bad="$bad $r"
done
mode=$(cat /home/box/gh-runners/.mode 2>/dev/null)
printf '{"checked":"%s","mode":"%s","down":"%s","ok":%s}\n' "$(date -Is)" "$mode" "${bad# }" $([ -z "$bad" ] && echo true || echo false) > $out
[ -n "$bad" ] && echo "$(date -Is) RUNNER HORS LIGNE:$bad" >> /home/box/gh-runners/health.log
exit 0
