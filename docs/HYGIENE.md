# Ecosystem hygiene

## Existing bots (division of labour)

| Bot | Job |
|-----|-----|
| **repo_health_bot** | Broken MD links, missing leaf files, RFC template |
| **meta_bot** | Stale / never-run bot state, missing REF |
| **sovereign_bot** | Peer packs complete, form_options, registry rebuild |
| **hygiene_bot** | Superseded `bot/*` PRs, orphan branches, report |
| **founder_guard_bot** | Founder UX regressions + leaf-id / pack naming drift |
| **peer_adapt_bot** | After local leaf edits: normalize ALL form_options + rebuild packs |

## When to run

- Scheduled: Hygiene Bot daily 04:45 UTC  
- Scheduled: Founder Guard daily 05:15 UTC  
- Manual: `HYGIENE_APPLY=1 python3 07_AUTOMATION/BOTS/hygiene_bot.py`  
- Manual: `python3 07_AUTOMATION/BOTS/founder_guard_bot.py` (exit 1 on errors)  
- Dry-run: `HYGIENE_APPLY=0` (default in sovereign embed)

## Founder guard (situations « focus group »)

When product surfaces reintroduce fear or naming debt, the bot fails CI and can open an issue:

| Detects | Example |
|---------|---------|
| Grade jargon on public HTML/JS | `S0`–`S3` outside anti-grade phrasing |
| Primary nav leak | `forge.html` / `status.html` / `contribute.html` in `#main-nav` |
| TechnicalShell label | Founder-facing shell branding |
| CA short leaf ids | `qc` instead of `ca-qc` (must match `au-nsw` pattern) |
| Stale pack dirs | `packs/qc/` when `packs/ca-qc/` is canonical |
| Stale charter redirects | `jur=on` instead of `jur=ca-on` |
| path_to_key regression | CA special-case short id reintroduced |
| Anxiety / conversion marketing | « Ce qui vous rassure », « sans vous perdre », « Je commence maintenant »… |

**Voice preference (maintainer):** institutional calm, short trust labels (Loi locale / Elle prime toujours), dignified hero — not fear-reassurance or growth-hack CTAs.

Log: `07_AUTOMATION/logs/founder-guard-latest.json`

## Peer adapt (local change → all territories)

When you improve one leaf (e.g. `CA/QC/form_options.json`), run:

```bash
python3 07_AUTOMATION/BOTS/peer_adapt_bot.py
```

This:

1. Completes every leaf’s `form_options` (types, `defaultMembers` by IR, journey contract)  
2. Rebuilds Studio packs + hub projections  
3. Fails if any pack breaks the peer Studio contract (worker IR must be workers-only, etc.)

Shared logic: `07_AUTOMATION/BOTS/peer_contract.py`  
Workflow: `peer-adapt-bot.yml` (daily + after Sovereign)

Studio does **not** hardcode Québec: membership UI modes come from pack `types[].ir` / `memberMode`.

## Safety

- Closes superseded structural titles (`bot(sovereign):`, `bot(global): registry…`) so the factory does not pile up  
- Does **not** close the single latest open PR of each bot title class when still needed — prefer automerge on green  
- Never touches SOUL / stewardship / trademarks  
- Founder guard reports UX regressions; does not rewrite constitution  
- Respects `BOTS_KILL_SWITCH`

**2026-08:** bot PRs ship on green CI (sole maintainer). Operators own product legal fitness.
