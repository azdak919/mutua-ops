# Journal des modifications

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) · versions : [SemVer](https://semver.org/lang/fr/).

## [Unreleased]

### Corrigé
- founder-guard : `sk` dans pack-health est la Slovaquie, pas un id canadien court (#67).

## [1.0.0] — 2026-10-29

Première version stable. Plus aucun suffixe « draft », « alpha » ou « beta » dans les numéros de version.

### Ajouté
- Global Runtime Sync : nouvelle étape qui synchronise le registre, `hub-index.json` et les projections de statut du hub (PR automatique).
- Table des langues par juridiction (#39) ; synchro du questionnaire d'orientation (#43, #44).
- Noms français des territoires dans le registre (#36) ; respect de `publication.json` (#33).
- Fichier `VERSION` (1.0.0).

### Modifié
- `hub-index.json` : la liste `draft` devient `in_test`.
- `scaffold_jurisdictions.py` écrit « generated template » au lieu de « draft scaffold » (l'ancien marqueur reste reconnu).
- Une seule synchro à la fois, limitée à main (#34, #40).
- Attribution à Charles Tison, charles@tison.pro (#41, #42).

### Corrigé
- founder-guard : packs/sk est la Slovaquie (#38).

### Retiré
- Bots arrêtés (#31) ; dates last_verified inventées (#30) ; mention de CONCORDANCE_BOT.md (#32).

[1.0.0]: https://github.com/azdak919/mutua-ops/releases/tag/v1.0.0
