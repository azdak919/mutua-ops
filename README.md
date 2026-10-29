# Mutua Ops (`mutua-ops`)

Maintenance factory: bots, scripts, GitHub Actions, and pack generation.

**GitHub owner:** `azdak919`

**Dashboard :** [Mutua Forge](https://azdak919.github.io/mutua/forge.html)

## Fonctionnalités (v1.0.0)

- **155 territoires** dans l'Atlas, dont les 17 communautés autonomes espagnoles et les provinces, États et Länder qui ont leur propre loi ; chacun affiche « Prêt » ou « En test ». Seul `<J>/publication.json` masque un territoire.
- **Questionnaire d'orientation** : 6 à 10 questions, recommande le type de coop permis par la loi locale.
- **Interface multilingue** : s'ouvre dans la langue de la juridiction ; 38 langues, droite à gauche pour l'arabe et l'hébreu ; anglais et français en option.
- **Documents dans la langue de la juridiction** (fr, en, es, de, it, nl, pt ; d'autres suivent), annexes en français et en anglais en option.
- **Avis juridique unique en page 2**, dans la langue de la juridiction, puis en français, puis en anglais.
- **Minimums légaux** (convocation, quorum, conseil) et **fondateurs nommés** avec signatures.
- **Lois archivées article par article**, avec la source et le lien officiel.
- **Audit PDF automatique** de toutes les juridictions en CI.
- **Basecoat + Tailwind CSS v4**.
- Auteur : **Charles Tison** <charles@tison.pro>. Historique : [CHANGELOG.md](./CHANGELOG.md).

## Multi-repo roots (required)

| Variable | Points to |
|----------|-----------|
| `MUTUA_OPS_ROOT` | this repo |
| `MUTUA_JURISDICTIONS_ROOT` | `mutua-jurisdictions` |
| `MUTUA_SPEC_ROOT` | `mutua-spec` |
| `MUTUA_STUDIO_ROOT` | `mutua-studio` |
| `MUTUA_ROOT` | hub `mutua` (optional) |

If unset, bots look for **sibling directories** named exactly as above.

## Pack pipeline

```bash
export MUTUA_OPS_ROOT=$PWD
export MUTUA_JURISDICTIONS_ROOT=../mutua-jurisdictions
export MUTUA_STUDIO_ROOT=../mutua-studio
export MUTUA_SPEC_ROOT=../mutua-spec
python3 scripts/build_pack_projections.py
python3 scripts/build_global_registry_and_packs.py
python3 scripts/test_registry_packs.py
```

Output: Registry catalogue + one versioned pack per leaf. **Every non-SX Registry entry is usable in Studio** (grade = depth, not access). No regional-club filter and no monolithic `runtime-packs.json`.

Safe UI projections (no secret values, unknown remote states remain unknown):

```bash
python3 scripts/build_ui_projections.py
python3 scripts/test_ui_projections.py
```

## Synchro du hub

Global Runtime Sync (`.github/workflows/global-runtime.yml`) régénère les packs, puis ouvre une PR sur le hub avec `registry.json`, `orientation.json`, `hub-index.json` et les projections de statut (`scripts/build_ui_projections.py`, `mutua/scripts/sync-registry.mjs`). Aucune copie à la main.

## Ecosystem

- Hub + SOUL: https://github.com/azdak919/mutua  
- Standard: https://github.com/azdak919/mutua-spec  
- Jurisdictions: https://github.com/azdak919/mutua-jurisdictions  
- Studio: https://github.com/azdak919/mutua-studio  

## License

| Content | License |
|---------|---------|
| Bots, workflows, scripts, libraries | MPL-2.0 |
| Interop schemas | Apache-2.0 |
| Documentation | CC-BY-SA-4.0 |

See [`LICENSE.md`](./LICENSE.md) and [LICENSING.md](https://github.com/azdak919/mutua/blob/main/LICENSING.md).


## Governance checks

```bash
export MUTUA_STUDIO_ROOT=../mutua-studio MUTUA_SPEC_ROOT=../mutua-spec
python3 scripts/governance/run_governance_checks.py
node scripts/governance/run_resilience_node.mjs
```

Ops possède les bots, workflows et générateurs; il ne possède aucune vérité juridique. Responsabilité et contact : owner `azdak919`, revue dans [CONTRIBUTING.md](./CONTRIBUTING.md).

## Auteur

Mutua est une œuvre de **Charles Tison** (© 2026). Le dépôt est hébergé par le compte GitHub `azdak919`. Coordonnées : [charles@tison.pro](mailto:charles@tison.pro) (voir `AUTHORS`).
