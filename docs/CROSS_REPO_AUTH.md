# Cross-repository bot authentication

## Problem

Default `GITHUB_TOKEN` is scoped to the **workflow repository** (`mutua-ops`).
It cannot push/PR other private repos (`mutua-jurisdictions`, `mutua-studio`, `mutua-spec`, `mutua`).
It also cannot `actions/checkout` **other private** repositories.

Without a cross-repo token, scheduled bots fail at checkout with:

```text
##[error]Not Found - .../repos#get-a-repository
```

## Secret: `MUTUA_BOT_TOKEN`

Configure on **mutua-ops only** (Settings → Secrets and variables → Actions):

| Secret | Type |
|--------|------|
| `MUTUA_BOT_TOKEN` | Fine-grained PAT **or** classic PAT with repo scope |

### Recommended: fine-grained PAT

1. GitHub → Settings → Developer settings → Personal access tokens → Fine-grained  
2. Resource owner: **you** (`azdak919`)  
3. Repository access: **Only select**  
   - `mutua`  
   - `mutua-ops`  
   - `mutua-spec`  
   - `mutua-jurisdictions`  
   - `mutua-studio`  
4. Permissions:  
   - **Contents**: Read and write  
   - **Pull requests**: Read and write  
   - **Issues**: Read and write  
   - **Metadata**: Read  
5. Generate token, then:

```bash
# paste token when prompted (does not echo)
gh secret set MUTUA_BOT_TOKEN -R azdak919/mutua-ops
```

### Verify

```bash
gh secret list -R azdak919/mutua-ops
# should list MUTUA_BOT_TOKEN

gh workflow run "Concordance Bot" -R azdak919/mutua-ops
gh run list -R azdak919/mutua-ops --limit 5
```

### Preferred long-term

GitHub App “Mutua Bots” installed on those repos (installation token rotated automatically).

## Without the secret

- Multi-repo workflows **fail fast** at the “Require MUTUA_BOT_TOKEN” step (or at checkout).
- Local dry-runs still work with sibling clones under `VisualCode/mutua-ecosystem/`.
- Never commit tokens.

## Owner

All repos: `azdak919` (see hub `ecosystem.yaml`). No `mutua-org`.
