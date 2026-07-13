# Top-down adaptation — how COOP-OS stays coherent across jurisdictions

## The alpha (source rules)

`00_CORE/` defines **universal** principles (the project’s source thought):

1. Single mission (but / purpose — not capture of the co-op)  
2. Evidence-based decisions  
3. Institutional neutrality  
4. Rational / competence-based governance  
5. Deliberative process (e.g. cooling-off / 72 h)  
6. Economic accountability (indivisible reserves)  
7. Anti-capture (freeloaders **and** “virtuous” hijacks)

These are the **source**. They do not change when a province or country is added.

## The hierarchy (never reverse)

```
Local statute / public law          ← always wins
        ↓
COOP-OS Core (universal intent)     ← 00_CORE alpha
        ↓
Jurisdiction module                 ← 03_JURISDICTIONS/…
        ↓
Adopter statutes & internal rules
        ↓
Day-to-day practice (handbook)
```

A jurisdiction **adapts** Core language to local law. It must **never** weaken Core intent below what the law allows as a floor of integrity, and **never** invent rules that contradict local statute.

**No paradoxes:** if Québec work hardens a safeguard (e.g. clearer mission wording), other jurisdictions get the *same intent* expressed under *their* statute — not a copy of Québec law text, and not a silent Core fork.

## Vocabulary (human vs legal)

| Handbook (plain language) | Local legal synonym (examples) |
|---|---|
| But / mission | QC: « objet » (C-67.2); EN statutes: often “objects” / purpose |
| Règlement interne | bylaws / internal rules |
| Réserve impartageable | indivisible reserve (as law allows) |

The generator and manuals prefer **but / mission** so members understand. Statutes may note the legal synonym so filings stay valid.

## What bots must do

| Bot | Top-down duty |
|---|---|
| `concordance_bot` | Watch **local** law; RFCs stay in jurisdiction `RFC/` — map changes back to Core concepts via CONCORDANCE |
| `language_compliance_bot` | Local language obligations only; do not invent cross-jurisdiction mixing |
| `release_bot` | Per-jurisdiction release files; Core version referenced, not forked silently |
| `repo_health_bot` | Flag missing Core cross-refs, missing jurisdiction files, broken hierarchy docs |
| `meta_bot` | Watch the watchers — ensure bots still enforce separation and learn from peer jurisdictions |

When generating RFCs, bots remind humans:

> Core principles remain the source. Propose **local expression** changes, not silent Core rewrites.

### Feedback loop (adapt & improve)

```
Human edits one jurisdiction (e.g. CA/QC)
        ↓
Bots re-scan that module + siblings
        ↓
If only local law/expression → jurisdiction RFC + CONCORDANCE update
If universal intent → main RFC in 04_RFC/ → Core after review
        ↓
Other jurisdictions update *their* expression (bots propose, humans accept)
        ↓
Generator handbook stays one engine → same structure everywhere
```

Bots **improve** by:

1. Never hardcoding a single province’s statute into shared tools (`bot_utils` is jurisdiction-agnostic).  
2. Discovering modules under `03_JURISDICTIONS/**`.  
3. Attaching the hierarchy reminder to every bot RFC.  
4. Preferring peer learning: “QC found a clearer mission label → EN packs use purpose/mission with local legal note.”

## Generator (web)

All jurisdictions share one handbook engine (`web/assets/coop-generator.js`):

- Same document structure (identity → mission → statutes → field manual → hierarchy)  
- Same Core safeguards (mission, 72h, neutrality, reserves, anti-capture)  
- Jurisdiction-specific: law name, registry, language article, solidarity rules, OSM region packs  

Optional packs: `web/assets/jurisdictions/<key>.json` for future G20/world modules.

## When you change one jurisdiction

1. Update that module’s concordance / templates.  
2. If the change is **universal intent**, open a **main** RFC in `04_RFC/` and update `00_CORE/` after review.  
3. Let bots re-scan other jurisdictions for needed local expression updates — do not copy-paste law text across borders.

This is how one person’s work on Québec can reproduce in Ontario, Manitoba, B.C., then G20 — **same thought, local law**.
