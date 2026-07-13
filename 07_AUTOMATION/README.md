# 07_AUTOMATION

Maintenance tooling for COOP-OS — automation scripts that monitor law
changes and keep governance documents current. Not part of the governance
framework itself.

## Top-down rule

Bots **adapt local expression** and **never** silently rewrite Core or
copy-paste one jurisdiction’s statute into another.

Read: [`TOP_DOWN_ADAPTATION.md`](./TOP_DOWN_ADAPTATION.md)

Hierarchy: local law → Core intent → jurisdiction module → adopter docs.

## Contents

- `BOTS/` — Python bots triggered by GitHub Actions workflows
- `TOP_DOWN_ADAPTATION.md` — how multi-jurisdiction coherence works

See `AGENTS.md` at the repository root for a full description of each bot
and the automation pipeline.
