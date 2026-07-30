# AGENTS.md

> Instructions pour agents IA (Grok, Claude, Cursor, etc.) travaillant sur ce dépôt.
> Pas de `package.json` ici — lancer directement : `node scripts/agents-ledger.mjs`.

## Ledger — dettes techniques volontaires

> **Avertissement pour tout agent IA (Grok, Claude, Cursor, etc.)** : ce ledger enregistre une
> **dette technique volontaire**, pas du travail oublié. On la solde à un rythme raisonnable,
> une ligne à la fois, avec l'accord de l'humain.

Statuts : `open` · `ready` (tech/tests OK pour tenter) · `blocked` · `wontfix` (décision).

| ID | Dette | Pourquoi c'est volontaire | Signaux « tech assez mûre » | Effort | Statut |
|----|-------|---------------------------|------------------------------|--------|--------|
| D1 | `COUNTRY_PRIMARY_LANG` / `LANG_LABELS` dans `peer_contract.py` sont des tables statiques dupliquant une connaissance qui pourrait dériver de `registry.json` (mutua-jurisdictions) | Éviter un couplage réseau/inter-repo prématuré pour un champ qui vient d'être introduit (`ui.language`) | Le champ `ui.language` s'est avéré stable sur plusieurs cycles de régénération sans dérive constatée entre les deux sources | S | resolved |
| D2 | **`contentHash` scelle la provenance en plus du contenu** — `generatedAt` et `sourceCommit` entrent dans le hash (`build_global_registry_and_packs.py`, `content_hash()`), donc un pack diffère de lui-même à chaque exécution | Le hash est un sceau anti-altération que `mutua-studio/web/assets/pack-loader.js` **recalcule à l'identique** : le changer impose une modification coordonnée des deux dépôts et de `pack-loader.test.js` (`tampered pack produces a corrupt result`). Le churn qu'il causait est déjà neutralisé côté écriture (`scripts/stable_json.py`), donc le gain restant est cosmétique | Un besoin réel de comparer deux packs **par leur seul hash** (déduplication, cache CDN, diff inter-versions) — aujourd'hui personne ne le fait | M | open |
| D3 | **`scripts/test_ui_projections.py` inutilisable hors checkout multi-dépôt** — il résout `<workspace>/work/assets/data/status/forge-health.json` et lève `FileNotFoundError` sinon | Appelé par **aucun** workflow, donc invisible en CI : le réparer sans le brancher ne prouve rien, et le brancher demande d'abord de lui donner une racine explicite | Le jour où on veut l'ajouter à `ci-smoke.yml` : lui passer une racine par variable d'environnement, comme `scripts/ci/assert_roots.sh` le fait déjà pour `MUTUA_*_ROOT` | S | resolved |

*(Ajouter une ligne seulement si le même problème revient 2× dans des sessions distinctes, ou si l'humain le demande.)*

### Dettes résolues (historique)

| ID | Résolu | Note |
|----|--------|------|
| D1 | 2026-07-30 | `primary_lang_for_leaf` lit ui_languages du registry (overlay) avec repli table statique |
| D3 | 2026-07-30 | `MUTUA_*_ROOT` + SKIP si racines absentes ; comparé ids registry (pas deep-equal) ; branché dans `ci-smoke.yml` |

### Balises anti-glouton

| Balise | Règle dure |
|--------|------------|
| **MAX 1 dette / session de chat** | Après une dette **soldée** → `npm run agents:propose` (ou `node scripts/agents-ledger.mjs --propose`) → **STOP**. |
| **MAX 2 dettes / jour calendaire** | Même sur plusieurs sessions le même jour. |
| **« Continue » ≠ carte blanche** | = finir le ticket en cours, pas « tout le ledger ». |
| **Ticket métier d'abord** | Si l'humain a un bug/feature, zéro dette ledger tant que ce n'est pas livré. |
| **Ajouter une ligne au ledger** | Seulement si le problème est réel et récurrent — jamais inventer une dette pour prolonger la session. |

Commandes :

```bash
node scripts/agents-ledger.mjs              # tableau open|ready
node scripts/agents-ledger.mjs --propose    # 1 suggestion OU balise STOP
node scripts/agents-ledger.mjs --record-sold D1
node scripts/agents-ledger.mjs --reset-session
node scripts/agents-ledger.mjs --json
```

## Git safety

Obey `../../GIT-AND-TEST-SAFETY.md` (VisualCode root). Branch + local tests before main.
