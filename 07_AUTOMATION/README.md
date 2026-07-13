# 07_AUTOMATION

Maintenance tooling for COOP-OS — automation scripts that monitor law
changes and keep governance documents current. Not part of the governance
framework itself.

## Bidirectional intent rule

Bots **adapt local expression** and **never** silently rewrite Core or
copy-paste one jurisdiction’s statute into another.

| Direction | Bot | Notes |
|---|---|---|
| Top-down | `intent_propagation_bot` | Core change → RFCs in every jurisdiction |
| Bottom-up | `intent_propagation_bot` | Local intent change → optional main RFC |
| Lateral | `intent_propagation_bot` | Peer jurisdiction → same intent, their law |
| Local law gate | `concordance_bot`, `language_compliance_bot` | **Prime** for particularities of that place |

Read: [`TOP_DOWN_ADAPTATION.md`](./TOP_DOWN_ADAPTATION.md)

Hierarchy: **local law → Core intent → jurisdiction module → adopter docs**.

## Contents

- `BOTS/` — Python bots triggered by GitHub Actions workflows  
  - includes `intent_propagation_bot.py`
- `TOP_DOWN_ADAPTATION.md` — multi-jurisdiction coherence
- `.bot_state/` — global intent propagation hashes (when committed)

See `AGENTS.md` at the repository root for a full description of each bot
and the automation pipeline.
