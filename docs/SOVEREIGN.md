# Sovereign bot — orchestrator under constitution

See **[BOTS-CONSTITUTION.md](./BOTS-CONSTITUTION.md)** for the full mandate.

## Role

Keep every non-deprecated territory **Studio-usable** (peer model).  
Orchestrate the factory loop — **not** own the law.

## Freedom

- Run without prior human permission for structure + rebuild + metrics  
- Open PRs on unique `bot/*` branches  
- Auto-merge when CI is green (see `bot-automerge-structural.yml`; constitution files stay human)

## Chains (constitution)

- No force-push of legal substance to `main`  
- Audit log: `07_AUTOMATION/logs/sovereign-*.json`  
- Metrics: `scripts/emit_bot_metrics.py` → hub `assets/data/status/bot-metrics.json`

## Kill-switch

| Switch | Effect |
|--------|--------|
| `.github/BOTS_KILL_SWITCH` = `ON` | Factory pauses |
| Secret `MUTUA_BOTS_DISABLED=1` | Factory pauses |

Default file content: `OFF`.
