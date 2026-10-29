#!/bin/bash
# Détecteur de quota Actions (compte azdak919, quota partagé par tous les repos privés).
# - Mode "github" : si un job récent a échoué sans runner (0 étape, aucun runner),
#   bascule RUNNER_MODE=self sur tous les repos privés.
# - Mode "self" : toutes les 6 h, lance la sonde hébergée (mutua-ops/quota-canary.yml) ;
#   si elle réussit, rebascule RUNNER_MODE=github.
# Ne lit ni n'affiche aucun jeton ; n'utilise que gh (déjà authentifié).
set -u
O=azdak919
REPOS="mutua mutua-studio mutua-jurisdictions mutua-ops focus-group claw-kit rate-my-fonctionnaire a-hauteur-deau-kiamika"
D=/home/box/gh-runners
STATE=$D/.mode; LAST=$D/.last-canary
now=$(date +%s)
[ $(( now - $(stat -c %Y $D/health.json 2>/dev/null || echo 0) )) -ge 600 ] && $D/health.sh
 mode=$(cat $STATE 2>/dev/null || gh variable get RUNNER_MODE -R $O/mutua-ops 2>/dev/null || echo github)
setall(){ for r in $REPOS; do gh variable set RUNNER_MODE -R $O/$r --body "$1" >/dev/null 2>&1; done; echo "$1" > $STATE; echo "$(date -Is) RUNNER_MODE=$1 ($2)"; }
runnerless(){ # 0 = un job hébergé a échoué sans runner dans les 30 dernières minutes
  local since=$(date -u -d '-30 min' +%Y-%m-%dT%H:%M:%SZ)
  for r in $REPOS; do
    for id in $(gh run list -R $O/$r -L 5 --status failure --json databaseId,createdAt -q ".[]|select(.createdAt>\"$since\")|.databaseId" 2>/dev/null); do
      n=$(gh api repos/$O/$r/actions/runs/$id/jobs -q '[.jobs[]|select(.conclusion=="failure" and ((.steps|length)==0) and ((.runner_name//"")==""))]|length' 2>/dev/null || echo 0)
      [ "${n:-0}" -gt 0 ] && return 0
    done
  done; return 1; }
if [ "$mode" = github ]; then
  # au plus une vérification toutes les 5 min
  [ $(( now - $(stat -c %Y $D/.last-check 2>/dev/null || echo 0) )) -lt 300 ] && exit 0; touch $D/.last-check
  runnerless && setall self "jobs hébergés refusés sans runner : quota épuisé"
else
  [ $(( now - $(cat $LAST 2>/dev/null || echo 0) )) -lt 21600 ] && exit 0
  echo $now > $LAST
  gh workflow run quota-canary.yml -R $O/mutua-ops >/dev/null 2>&1 || exit 0
  sleep 90
  id=$(gh run list -R $O/mutua-ops -w quota-canary.yml -L 1 --json databaseId -q '.[0].databaseId')
  c=$(gh api repos/$O/mutua-ops/actions/runs/$id/jobs -q 'if ([.jobs[]|select(.conclusion=="success" and ((.steps|length)>0) and ((.runner_name//"")!=""))]|length)>0 then "success" else "blocked" end')
  # échec rapide = toujours bloqué ; succès = quota revenu
  [ "$c" = success ] && setall github "sonde hébergée réussie : quota revenu"
  # ménage : supprime la notif d'échec de sonde ? non (rien n'est supprimé)
fi
exit 0
