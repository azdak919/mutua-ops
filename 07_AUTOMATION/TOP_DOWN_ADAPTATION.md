# Top-down *and* bottom-up adaptation — multi-jurisdiction intent

## The alpha (source rules)

`00_CORE/` defines **universal** principles. Machine catalogue:

- [`00_CORE/core_intents.json`](../00_CORE/core_intents.json) — stable intent IDs  
- [`00_CORE/INTENT_REGISTRY.md`](../00_CORE/INTENT_REGISTRY.md) — human map  

1. `mission.single` — single mission / but / purpose  
2. `decisions.evidence` — evidence-based decisions  
3. `neutrality.institutional` — institutional neutrality  
4. `governance.rational` — competence-based governance  
5. `deliberation.cooling` — cooling-off / deliberation  
6. `economy.reserves` — indivisible reserves  
7. `anti.capture` — anti-capture  

These IDs are the **source thought**. Jurisdiction modules map **local expression** onto them via `INTENT_MAP.md`.

## Hierarchy (never reverse)

```
Local statute / public law          ← ALWAYS WINS in that place
        ↓
Mutua Core intents (alpha)
        ↓
Jurisdiction module (INTENT_MAP + concordance + language)
        ↓
Adopter statutes & internal rules
        ↓
Day-to-day practice (handbook)
```

**No paradoxes:** improving Québec expression of `mission.single` does **not** force Ontario to import C-67.2 text. Siblings receive the **same intent**, rewritten under **their** law. Concordance / language bots for each place stay the legal gatekeepers.

## Three directions (intent_propagation_bot)

| Direction | Trigger | What bots do | Who still primes |
|---|---|---|---|
| **Top-down** | `00_CORE/**` or `core_intents.json` changes | RFC in **each** jurisdiction: adapt local expression of affected intents | Local concordance + language bots validate law/language |
| **Bottom-up** | `INTENT_MAP` / statutes / RRI change in one jurisdiction | Classify `local_expression` vs `core_candidate`; main RFC in `04_RFC/` only if universal | Core not rewritten silently; humans deliberate |
| **Lateral** | One jurisdiction improves an intent | Sibling RFCs: “same intent_id under *your* statute” | Target jurisdiction bots / maintainers decide |

Implementation: `07_AUTOMATION/BOTS/intent_propagation_bot.py`  
Workflow: `.github/workflows/intent-propagation-bot.yml`

## What each bot must do

| Bot | Duty in this model |
|---|---|
| **`intent_propagation_bot`** | Understand intent IDs; open RFCs up / down / sideways — never auto-merge Core or foreign law |
| **`concordance_bot`** | **Primes** for local cooperative law truth in that jurisdiction |
| **`language_compliance_bot`** | **Primes** for local language obligations |
| **`release_bot`** | Per-jurisdiction releases; Core version referenced, not forked silently |
| **`repo_health_bot`** | Requires `INTENT_MAP.md`, Core catalogue, structure |
| **`meta_bot`** | Watches all bots including intent propagation staleness |

When generating RFCs, shared footer (`bot_utils.generate_rfc`) reminds:

> Core principles remain the source. Propose **local expression** changes, not silent Core rewrites. After a local improvement, scan siblings for the same **intent** (adapted wording).

## Local particularities (never globalize)

| Rule | Example |
|---|---|
| Legal synonyms are **pack-local** | QC « objet » (C-67.2); ON « objects » (CCA) — **not** world defaults |
| Numeric floors only if pack sets them | QC 10 % reserve floor via `constraints.reserveMinPercent` |
| Language charter clauses only if pack opts in | QC `languageCharter: true` |
| Solidarity min classes only if pack opts in | QC solidarity ≥ 2 classes |
| Core intents are universal | mission, evidence, neutrality, 72h, reserves, anti-capture |

CI: `scripts/check_pack_isolation.py` fails if QC/ON fingerprints leak into other packs.

## Multi-level law

Co-op statutes are **not always national**. Catalogue: `03_JURISDICTIONS/registry/registry.json (catalogue) + leaf REF/BLUEPRINT.json`.

| Pattern | Examples |
|---|---|
| National | FR, DE, BR, ZA, MX… |
| Subnational | CA provinces, AU states, US states |
| Mixed | IN multi-state federal + state acts |
| Sectoral national | JP (multiple co-op acts by type) |
| Supranational optional | EU SCE (never replaces national law) |

Bots discover any leaf under `03_JURISDICTIONS/**` with `*_BOT.md`. Empty `source_url` = skip fetch.

## Governance compiler (web)

Pipeline (see `web/assets/compiler/`):

```
Survey → Governance IR → Jurisdiction pack → Editorial → Presentation blocks → ODT/HTML/MD
```

- **IR** is jurisdiction-independent (concepts + intent IDs).  
- **Jurisdiction packs** translate IR into local legal expression (never rewrite Core philosophy).  
- **Editorial** improves readability only.  
- **Render** has no business logic.  
- UI shell: `web/assets/mutua-generator.js` (collect + geo only).

Optional geo packs: `web/assets/jurisdictions/<key>.json`.

## When you change one jurisdiction (checklist)

1. Edit that module’s templates / concordance / `INTENT_MAP.md` as needed.  
2. Expect **lateral** RFCs for siblings (same intent, their law).  
3. If the change is **universal intent**, open or accept a **main** RFC in `04_RFC/` and update Core after review.  
4. After Core lands, expect **top-down** RFCs for every module.  
5. Never copy-paste statute text across borders.

This is how work on Québec can reproduce in Ontario, Manitoba, B.C., then other jurisdictions — **same thought, local law, bots that adapt both ways**.
