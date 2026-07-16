# META_BOT — Global Configuration

**bot_type:** META
**max_stale_days:** 14
**schema_version:** 1.0

---

## Purpose

This file configures the **meta-bot** (`meta_bot.py`) — the audit layer that
watches all other jurisdiction bots. Inspired by the principle
*Quis custodiet ipsos custodes?* (Who watches the watchers?).

The meta-bot does **not** monitor external law sources. It monitors the
**internal health of the monitoring layer itself**:

| Check | What it detects |
|---|---|
| **Stale state** | A bot's `last_verified` is older than `max_stale_days` — the bot may have stopped running |
| **Never-run** | A `*_BOT.md` config exists but no state file has ever been written |
| **Missing REF/BLUEPRINT.json** | A jurisdiction has no machine-readable metadata file |
| **Invalid JSON** | A `.bot_state/*.json` file is corrupted |

When issues are found, the meta-bot generates a **main-project RFC** in `04_RFC/`
and opens a GitHub issue tagged `bot-health`.

---

## Monitored bot types

- `CONCORDANCE` — monitors cooperative law sources
- `LANGUAGE_COMPLIANCE` — monitors language law sources
- `RELEASE` — monitors governance document changes

The meta-bot itself is **not** recursively self-monitored (it is stateless and
runs to completion on every invocation).

---

## Configuration fields

| Field | Description | Default |
|---|---|---|
| `max_stale_days` | Days before a bot state is flagged as stale | `14` |

---

## Bot protocol

```yaml
trigger:
  - schedule: weekly (Sunday 03:00 UTC)
  - workflow_dispatch

on_issue_detected:
  action: generate_rfc
  destination: 04_RFC/
  create_github_issue: true
  issue_labels: [bot-health, meta-bot, structural-review]
```

---

*Global bot configuration for the Mutua meta-bot.
Maintained under Mutua licensing ([LICENSING.md](https://github.com/azdak919/mutua/blob/main/LICENSING.md)).*
