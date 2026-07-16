#!/usr/bin/env bash
# Fail loudly if multi-repo roots are missing.
set -euo pipefail
need() {
  local var="$1"
  local val="${!var:-}"
  if [[ -z "$val" ]]; then
    echo "::error::$var is not set"
    exit 1
  fi
  if [[ ! -d "$val" ]]; then
    echo "::error::$var=$val is not a directory"
    exit 1
  fi
  echo "[ok] $var=$val"
}
need MUTUA_OPS_ROOT
need MUTUA_JURISDICTIONS_ROOT
need MUTUA_SPEC_ROOT
# studio optional for pure law bots
if [[ -n "${MUTUA_STUDIO_ROOT:-}" ]]; then
  need MUTUA_STUDIO_ROOT
fi
# forbid monorepo layout markers inside ops when multi-repo is required
if [[ -d "${MUTUA_OPS_ROOT}/03_JURISDICTIONS" ]]; then
  echo "::error::Legacy monorepo path MUTUA_OPS_ROOT/03_JURISDICTIONS must not exist in active ops"
  exit 1
fi
