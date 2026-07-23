# Ecosystem hygiene

## Existing bots (division of labour)

| Bot | Job |
|-----|-----|
| **repo_health_bot** | Broken MD links, missing leaf files, RFC template |
| **meta_bot** | Stale / never-run bot state, missing REF |
| **sovereign_bot** | Peer packs complete, form_options, registry rebuild |
| **hygiene_bot** | Superseded `bot/*` PRs, orphan branches, report |

## When to run

- Scheduled: Hygiene Bot daily 04:45 UTC  
- Manual: `HYGIENE_APPLY=1 python3 07_AUTOMATION/BOTS/hygiene_bot.py`  
- Dry-run: `HYGIENE_APPLY=0` (default in sovereign embed)

## Safety

- Never auto-closes `bot(concordance)` / `bot(release)` / language substance PRs  
- Only closes superseded structural titles (`bot(sovereign):`, `bot(global): registry…`)  
- Respects `BOTS_KILL_SWITCH`
