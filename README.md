# Mutua Ops (`mutua-ops`)

Maintenance factory: bots, scripts, GitHub Actions, and pack generation.

**GitHub owner:** `azdak919`

## Multi-repo roots (required)

| Variable | Points to |
|----------|-----------|
| `MUTUA_OPS_ROOT` | this repo |
| `MUTUA_JURISDICTIONS_ROOT` | `mutua-jurisdictions` |
| `MUTUA_SPEC_ROOT` | `mutua-spec` |
| `MUTUA_STUDIO_ROOT` | `mutua-studio` |
| `MUTUA_ROOT` | hub `mutua` (optional) |

If unset, bots look for **sibling directories** named exactly as above.

## Pack pipeline

```bash
export MUTUA_OPS_ROOT=$PWD
export MUTUA_JURISDICTIONS_ROOT=../mutua-jurisdictions
export MUTUA_STUDIO_ROOT=../mutua-studio
export MUTUA_SPEC_ROOT=../mutua-spec
python3 scripts/build_pack_projections.py
python3 scripts/build_global_registry_and_packs.py
python3 scripts/test_registry_packs.py
```

Output: Registry catalogue + one versioned pack per leaf. **Every non-SX Registry entry is usable in Studio** (grade = depth, not access). No regional-club filter.
ue + one versioned pack per leaf. **No** monolithic `runtime-packs.json`.

## Ecosystem

- Hub + SOUL: https://github.com/azdak919/mutua  
- Standard: https://github.com/azdak919/mutua-spec  
- Jurisdictions: https://github.com/azdak919/mutua-jurisdictions  
- Studio: https://github.com/azdak919/mutua-studio  

## License

| Content | License |
|---------|---------|
| Bots, workflows, scripts, libraries | MPL-2.0 |
| Interop schemas | Apache-2.0 |
| Documentation | CC-BY-SA-4.0 |

See [`LICENSE.md`](./LICENSE.md) and [LICENSING.md](https://github.com/azdak919/mutua/blob/main/LICENSING.md).


## Governance checks

```bash
export MUTUA_STUDIO_ROOT=../mutua-studio MUTUA_SPEC_ROOT=../mutua-spec
python3 scripts/governance/run_governance_checks.py
node scripts/governance/run_resilience_node.mjs
```
