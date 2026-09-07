# Mutua Forge — typed maintenance pipeline

Not free-form multi-agent chat. Each stage emits a **schema-shaped artifact**.

```text
Law Scout → Source Normalizer → Change Detector → Impact Analyst
  → Proposal Drafter → Legal Critic → Language Critic
  → Deterministic Policy Gate → Pack Builder → Publisher → Atlas Sync
```

| Stage | Kind | Output |
|-------|------|--------|
| Law Scout | bot | `LawChangeEvent` |
| Source Normalizer | bot | `NormalizedSource` + hash |
| Change Detector | bot | structured diff |
| Impact Analyst | LLM-capable | `ImpactReport` (may be UNKNOWN) |
| Proposal Drafter | LLM | patch / `BotProposal` |
| Legal Critic | LLM | risk list (never legal validation) |
| Language Critic | LLM | terminology risks |
| Policy Gate | **deterministic** | pass/fail |
| Pack Builder | bot | versioned pack + hash |
| Publisher | CI | push to Studio/public (main) |
| Atlas Sync | CI | registry projection |

Work packages: [docs/WORK_PACKAGES.md](../docs/WORK_PACKAGES.md).  
Cross-repo auth: [docs/CROSS_REPO_AUTH.md](../docs/CROSS_REPO_AUTH.md).

Multi-model: Drafter and Critic should prefer **different** providers when configured;
agreement is never legal validation. Human review is **not** required as a bot gate —
the Mutua user verifies the governance/constitution document.
