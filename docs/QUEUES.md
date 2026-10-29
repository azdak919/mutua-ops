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
