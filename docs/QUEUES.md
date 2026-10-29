# Files d'attente CI (Mutua)

Même principe que le Radar : **une file par famille de fichiers écrits**. Les bots qui écrivent les mêmes fichiers partagent la même file. Les écrivains ne sont jamais annulés (`cancel-in-progress: false`, `queue: max` = FIFO, aucune exécution en attente n'est remplacée). Les lectures (vérifications, audits) remplacent une version périmée d'elles-mêmes.

| File (`concurrency.group`) | Qui | Écrit | Annulation |
|---|---|---|---|
| `mutua-registry-writers` | Global Runtime Sync, job `global-runtime` (mutua-ops) | mutua-jurisdictions main (registry.json, RUNTIME_MANIFEST.json), branche `bot/global-sync-*` du Studio, PR du hub | jamais |
| `mutua-studio-main-writers` | Global Runtime Sync, job `studio-gate` | mutua-studio main (fusion de la PR de synchro) | jamais |
| `pdf-audit-all` | Audit PDF complet (mutua-ops), 1 par jour + à la demande | rien (artefact) | jamais (FIFO) |
| `pdf-audit-<juridictions>` | Audit PDF ciblé (mutua-ops) | rien | un nouveau du même périmètre remplace l'ancien |
| `pdf-audit-studio` | Audit PDF (mutua-studio), à la demande seulement | rien | le plus récent remplace |
| `verif-<PR ou ref>` | Vérification (les 4 dépôts) | rien | seulement sur PR ; jamais sur main |

## Garde-fou Studio (zéro approbation humaine)

La synchro ne pousse plus directement dans mutua-studio main. Elle pousse une branche `bot/global-sync-<horodatage>` et ouvre une PR. Bot automerge la fusionne seul quand la Vérification de la PR (tests + **e2e toutes juridictions**, code de main + nouvelles données) et le DCO sont verts. Si c'est rouge ou en conflit, la PR reste ouverte et main reste intact ; la synchro suivante la ferme et la remplace.

## Règles pour un nouveau workflow

1. Il écrit des fichiers ? Il rejoint la file de cette famille, et le verrou ne couvre que le job qui pousse (la collecte se fait dans un job séparé, sans verrou).
2. Push : `git pull --rebase` puis `git push`, en boucle avec reprises.
3. Il ne fait que lire ? `cancel-in-progress: true`, groupé par PR ou par périmètre.

Le déploiement Pages du hub est géré par GitHub (« pages build and deployment »), qui sérialise déjà ses propres déploiements.

Note : la protection de branche et la merge queue ne sont pas offertes sur les dépôts privés du plan gratuit ; le job `studio-gate` les remplace.

## Bot automerge (les 4 dépôts)

Déclenché par la fin de « Vérification » ou « DCO » d'une PR `bot/*` (`workflow_run`). Il fusionne seulement si toutes les vérifications du commit sont vertes. Aucun job n'attend en boucle. (Avant, `--auto` sans protection de branche fusionnait immédiatement, même en rouge.)

## Garde-fou « CI cible verte »

Avant de pousser le registre dans mutua-jurisdictions main, la synchro vérifie que la CI du dernier commit de main n'a pas échoué et que la dernière Vérification est verte. Sinon le push est retenu (avertissement, pas d'échec) et la synchro suivante reprend seule. Côté Studio, ce rôle est tenu par `studio-gate` (PR + e2e).

## Économie de minutes Actions (estimation)

Hypothèse : environ 10 synchros, 20 fusions Studio et 15 PR bot par jour.

| Changement | Avant | Après | Gain/jour |
|---|---|---|---|
| Audit PDF complet : plus de déclenchement à chaque synchro (anti-rebond 1/jour, FIFO, jamais annulé) | ~10 lancements × ~40 min, la plupart annulés en route | 1 × ~40 min | ~300–360 min |
| Audit PDF Studio : plus de run à chaque push sur main | ~20 × ~8 min | 0 (à la demande) | ~160 min |
| Bot automerge : réaction à `workflow_run` au lieu d'attendre en boucle | jusqu'à 30 min de runner par PR bot | < 1 min | ~100–400 min |
| studio-gate : plus d'attente de l'e2e | 4–50 min par synchro | < 1 min | ~40–200 min |
| Vérification : PR périmées annulées ; push sur main ignore `*.md`, `docs/**` | — | — | ~20–50 min |
| `timeout-minutes` partout (DCO 5, tests 10, synchro 20, gate 5) | jobs bloqués jusqu'à 360 min | plafonnés | évite les pires cas |

Total estimé : **~600 à 1 100 minutes économisées par jour**.

## Quota Actions

Le compte azdak919 (plan Free) a 3 000 minutes Actions incluses par mois pour les repos privés, sans budget payant (0 $, « Usage blocked »). Quand le quota est épuisé, GitHub refuse les jobs hébergés : échec en 3 s, 0 étape, aucun runner.

**Bascule automatique, sans paiement ni action humaine**

- Chaque job des 4 repos Mutua utilise :
  `runs-on: ${{ vars.RUNNER_MODE == 'self' && fromJSON('["self-hosted","mutua"]') || 'ubuntu-24.04' }}`
  La variable de repo `RUNNER_MODE` est lue au moment de la mise en file : aucun job supplémentaire, rien ne consomme de minutes quand le quota est bloqué.
- Runners auto-hébergés sur le box (`/home/box/gh-runners`), un par repo privé Mutua (deux pour mutua et mutua-studio), étiquettes `self-hosted, linux, mutua`. Jamais enregistrés sur un repo public (le-radar, le-kiosque).
- `ops/box-runner/supervise.sh` relance tout runner arrêté (toutes les 60 s) et appelle le détecteur.
- `ops/box-runner/detector.sh` :
  - mode `github` : si un job a échoué sans runner (0 étape, `runner_name` vide) dans les 30 dernières minutes, il met `RUNNER_MODE=self` sur les 4 repos (le quota est commun au compte) ;
  - mode `self` : toutes les 6 h, il lance `quota-canary.yml` (toujours hébergé, `continue-on-error`, donc aucun courriel d'échec) ; si le job a vraiment tourné sur un runner GitHub, il remet `RUNNER_MODE=github`.
- `ops/box-runner/health.sh` (toutes les 10 min) : écrit `/home/box/gh-runners/health.json` (`ok:false` et la liste `down` si un repo n'a aucun runner en ligne) et journalise dans `health.log`.

**Files d'attente** : les groupes de concurrence ne changent pas. Sur le box, DCO et Vérification ont chacun leur runner libre ; l'audit PDF complet (quotidien) et l'e2e passent par la même file sans bloquer DCO.

**Adaptations auto-hébergé** : port du serveur de test choisi dynamiquement (`CI_PORT`, le box est partagé), `python -m pip` (Debian bloque le pip système), Python 3.12 préinstallé dans le cache d'outils du box.

**Redémarrage automatique (sans systemd)** : le box n'a ni systemd ni crontab. `ops/box-runner/ensure-supervisor.sh` (copié dans `/home/box/gh-runners/`) est appelé à la fin de `~/.bashrc` et `~/.profile` : à chaque ouverture de shell sur le box (toute session d'agent), il lit `.supervise.pid` et relance `supervise.sh` via `setsid -f` s'il ne tourne plus. `supervise.sh` (pidfile anti-doublon) vérifie toutes les 60 s chaque `*/.runner` et relance `run.sh` des runners absents, puis appelle `detector.sh`. Testé : superviseur + un runner tués → relancés au shell suivant. Relance manuelle possible : `bash /home/box/gh-runners/ensure-supervisor.sh`. En attendant, les jobs restent en file (pas d'échec, pas de courriel).

**Dépôts couverts** (RUNNER_MODE=self, runner dédié, label `box` ou `mutua`) : mutua, mutua-studio, mutua-jurisdictions, mutua-ops, focus-group, claw-kit, rate-my-fonctionnaire, a-hauteur-deau-kiamika. Jamais de runner sur un dépôt public ; mutua-spec (archivé) exclu.
