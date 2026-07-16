# Cross-repository bot authentication

## Problem

Default `GITHUB_TOKEN` is scoped to the **workflow repository** (`mutua-ops`).
It cannot push/PR other private repos (`mutua-jurisdictions`, `mutua-studio`, `mutua-spec`).
It also cannot `actions/checkout` **other private** repositories unless granted.

## Secret: `MUTUA_BOT_TOKEN`

Configure in **mutua-ops → Settings → Secrets**:

| Secret | Type |
|--------|------|
| `MUTUA_BOT_TOKEN` | Fine-grained PAT **or** GitHub App installation token |

Minimum access on each of: `mutua`, `mutua-spec`, `mutua-jurisdictions`, `mutua-studio`, `mutua-ops`:

- Contents: Read and write  
- Pull requests: Read and write  
- Issues: Read and write  

**Preferred:** GitHub App “Mutua Bots” installed on those repos.

## Without the secret

- Multi-repo workflows **fail at checkout or at PR push** (loud failure).
- Local dry-runs still work with sibling clones.
- Never commit tokens.

## Owner

All repos: `azdak919` (see `ecosystem.yaml`). No `mutua-org`.
