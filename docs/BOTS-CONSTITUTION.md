# Bots free under constitution

Unanimous mandate (focus group: philosophy, co-ops, social economy, Ulysses, Elon Musk, Linus Torvalds).

> **Free bots in the factory. Chain them only to the constitution.**  
> Elon provides the loop. Linus provides the trunk. Ulysses provides the equal quay.

## 1. Freedom of initiative (no daily babysitting)

Bots **must** be able to run without prior human permission to:

| Action | Examples |
|--------|----------|
| Discover | scan leaves, detect drift |
| Complete **structure** | `form_options.json`, lexicon defaults, types |
| Rebuild | pack projections, registry, hub catalogue |
| Prove | CI tests, pack isolation, peer-ready metrics |
| Deliver | open PRs on unique `bot/*` branches, retry on failure |

Loop: **propose → test → PR → (re)try**. Ship evidence, not sermons.

## 2. Forbidden sacraments (no machine king)

Bots **must not** silently land on `main`:

| Forbidden | Why |
|-----------|-----|
| Jurisdiction **legal substance** | CONCORDANCE, REFERENCE_LEGALE, STATUTS, legal prose |
| Constitution | `SOUL.md` |
| Stewardship / trademarks | covenant, brand |
| Founder grade ladders | no S0–S3 product hierarchy |

Substance changes: **human merge only**.

### Verification stamps (focus group 2026-07-23 + client type)

| Field | Owner | Meaning |
|-------|--------|---------|
| `last_attempt` | Bot | Machine re-fetched the source URL |
| `last_verified` (human-facing in `*_BOT.md`) | Human after review | Mapped articles checked — **not** a re-fetch date |

Bots must not open PR noise on no-op re-fetches, nor advance human-facing `last_verified` on hash drift alone.

### Founder surface (focus group)

| Rule | Enforcement |
|------|-------------|
| No S0–S3 in founder HTML/JS | `founder_guard_bot` |
| Primary nav = Créer / Atlas / Aide / Comprendre | same |
| Leaf ids hierarchical (`ca-qc` like `au-nsw`) | same + pack builders |
| Technical tools (Forge) not in founder primary nav | same |

When a regression of this class appears, **do not babysit daily** — run or schedule `founder_guard_bot` and fix the finding.

## 3. Constitution replaces tutelage theatre

| Control | Mechanism |
|---------|-----------|
| Proof | CI + public metrics (peer ready %, sources, open bot PR age, pack failures) |
| Emergency | kill-switch (below) |
| Capture resistance | multi-stewards; no single permanent bot monarch on law |
| Experimentation | `bot/*` sandboxes free; trunk protected |

**Sovereign bot** = orchestrator under this constitution, not law-owner.

## 4. Auto-merge allowlist (structure only)

PRs from `bot/**` may auto-merge **only if all changed paths match the allowlist** and **none match the blocklist** (see workflow `bot-automerge-structural.yml`).

### Allowlist (examples)

- `**/form_options.json`
- `**/.bot_state/**`
- `registry/**`
- `**/packs/**`
- `**/registry.json`
- `**/packs-manifest.json`
- `**/hub-index.json`
- `assets/data/**` (hub projections)
- `07_AUTOMATION/logs/**`
- `RUNTIME_MANIFEST.json`

### Blocklist (always human)

- `**/CONCORDANCE.md`
- `**/REFERENCE_LEGALE.md`
- `**/STATUTS_TYPE.md`
- `**/LEXIQUE.md`
- `**/REGLEMENT*.md`
- `SOUL.md`
- `MUTUA-STEWARDSHIP*`
- `TRADEMARKS*`
- `STEWARDS.md` (except stewards themselves)

## 5. Kill-switch

| Switch | Effect |
|--------|--------|
| File `mutua-ops/.github/BOTS_KILL_SWITCH` contains `ON` | All scheduled multi-repo bots no-op at start |
| Secret `MUTUA_BOTS_DISABLED=1` on mutua-ops | Same |
| Remove / rotate `MUTUA_BOT_TOKEN` | Cross-repo PRs stop |

Kill-switch is **emergency brake**, not daily approval queue.

## 6. Founder experience (Ulysses)

- Same journey every territory  
- Official source one click when known  
- Soft transparency `base` \| `enriched` — never a rank  
- No anxiety banners as product identity  

## Success criteria

A non-tech founder finishes a dossier in &lt; 45 min on a “thin” leaf,  
and a kernel maintainer would still merge the CI pipeline.
