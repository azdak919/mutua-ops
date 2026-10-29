# Files d'attente CI (Mutua)

Même principe que le Radar : **une file par famille de fichiers écrits**. Les bots qui écrivent les mêmes fichiers partagent la même file. Les écrivains ne sont jamais annulés (`cancel-in-progress: false`, `queue: max` = FIFO, aucune exécution en attente n'est remplacée). Les lectures (vérifications, audits) remplacent une version périmée d'elles-mêmes.

| File (`concurrency.group`) | Qui | Écrit | Annulation |
|---|---|---|---|
| `mutua-registry-writers` | Global Runtime Sync, job `global-runtime` (mutua-ops) | mutua-jurisdictions main (registry.json, RUNTIME_MANIFEST.json), branche `bot/global-sync-*` du Studio, PR du hub | jamais |
| `mutua-studio-main-writers` | Global Runtime Sync, job `studio-gate` | mutua-studio main (fusion de la PR de synchro) | jamais |
| `pdf-audit-<périmètre>` | Audit PDF toutes juridictions (mutua-ops) | rien (artefact) | un audit plus récent du même périmètre remplace l'ancien ; un audit ciblé n'est pas annulé par un audit complet |
| `pdf-audit-studio` | Audit PDF (mutua-studio, push main) | rien | le plus récent remplace |
| `verif-<PR ou ref>` | Vérification (les 4 dépôts) | rien | seulement sur PR ; jamais sur main |

## Garde-fou Studio (zéro approbation humaine)

La synchro ne pousse plus directement dans mutua-studio main. Elle pousse une branche `bot/global-sync-<horodatage>`, ouvre une PR, attend les vérifications de la PR (tests + **e2e toutes juridictions**, sur le code de main fusionné avec les nouvelles données), puis fusionne seule si c'est vert. Si c'est rouge, la PR reste ouverte avec un commentaire et main reste intact ; la synchro suivante la remplace. Le bot automerge générique ignore ces branches.

## Règles pour un nouveau workflow

1. Il écrit des fichiers ? Il rejoint la file de cette famille, et le verrou ne couvre que le job qui pousse (la collecte se fait dans un job séparé, sans verrou).
2. Push : `git pull --rebase` puis `git push`, en boucle avec reprises.
3. Il ne fait que lire ? `cancel-in-progress: true`, groupé par PR ou par périmètre.

Le déploiement Pages du hub est géré par GitHub (« pages build and deployment »), qui sérialise déjà ses propres déploiements.

Note : la protection de branche et la merge queue ne sont pas offertes sur les dépôts privés du plan gratuit ; le job `studio-gate` les remplace.

## Bot automerge (les 4 dépôts)

Une PR `bot/*` n'est fusionnée qu'après une Vérification verte sur cette PR (attente dans le job, via l'API Actions). Sinon elle reste ouverte et main reste intact. Avant, `--auto` sans protection de branche fusionnait immédiatement, même en rouge.

## Garde-fou « CI cible verte »

Avant de pousser le registre dans mutua-jurisdictions main, la synchro vérifie que la CI du dernier commit de main n'a pas échoué et que la dernière Vérification est verte. Sinon le push est retenu (avertissement, pas d'échec) et la synchro suivante reprend seule. Côté Studio, ce rôle est tenu par `studio-gate` (PR + e2e).
