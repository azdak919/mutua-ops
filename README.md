# Mutua Ops (`mutua-ops`)

Maintenance factory: bots, scripts, GitHub Actions, LLM work packages.

**GitHub owner:** `azdak919` (no organization required).

## History and provenance

Extracted with **`git filter-repo`** from [`azdak919/mutua`](https://github.com/azdak919/mutua)
(the original repo formerly named `coop-os-draft`, later renamed `mutua`).

- Source tip for extraction: tag `legacy-monorepo-final` on `mutua`
- Paths: `07_AUTOMATION/`, `scripts/`, `.github/`
- Full monorepo archive: [`mutua-legacy`](https://github.com/azdak919/mutua-legacy)

## Multi-repo roots (required)

| Variable | Points to |
|----------|-----------|
| `MUTUA_OPS_ROOT` | this repo |
| `MUTUA_JURISDICTIONS_ROOT` | `mutua-jurisdictions` |
| `MUTUA_SPEC_ROOT` | `mutua-spec` |
| `MUTUA_STUDIO_ROOT` | `mutua-studio` |
| `MUTUA_ROOT` | hub `mutua` (optional) |

If unset, bots look for **sibling directories** named exactly as above.  
**No silent fallback** to a monorepo `03_JURISDICTIONS/` tree.

## Local setup

```bash
# parent folder
gh repo clone azdak919/mutua-ops
gh repo clone azdak919/mutua-jurisdictions
gh repo clone azdak919/mutua-spec
gh repo clone azdak919/mutua-studio
cd mutua-ops
export MUTUA_JURISDICTIONS_ROOT=../mutua-jurisdictions
export MUTUA_SPEC_ROOT=../mutua-spec
export MUTUA_STUDIO_ROOT=../mutua-studio
python3 07_AUTOMATION/BOTS/repo_health_bot.py --help || true
```

## Authority

- Hygiene: PR or auto-merge allowlist only
- Legal substance: PR + human review
- Never auto-merge concordance/templates

See `docs/BOT_GUIDE.md` and `docs/WORK_PACKAGES.md`.
