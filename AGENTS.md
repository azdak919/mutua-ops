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
| D1 | `COUNTRY_PRIMARY_LANG` / `LANG_LABELS` dans `peer_contract.py` sont des tables statiques dupliquant une connaissance qui pourrait dériver de `registry.json` (mutua-jurisdictions) | Éviter un couplage réseau/inter-repo prématuré pour un champ qui vient d'être introduit (`ui.language`) | Le champ `ui.language` s'est avéré stable sur plusieurs cycles de régénération sans dérive constatée entre les deux sources | S | open |

*(Tableau vierge — ajouter une ligne seulement si le même problème revient 2× dans des sessions distinctes, ou si l'humain le demande.)*

### Dettes résolues (historique)

| ID | Résolu | Note |
|----|--------|------|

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
