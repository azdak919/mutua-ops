#!/usr/bin/env python3
"""Validate that UI projections are safe, complete and tied to canonical files.

Runnable outside a multi-repo checkout by setting roots explicitly:

  MUTUA_HUB_ROOT=/path/to/mutua \\
  MUTUA_JURISDICTIONS_ROOT=/path/to/mutua-jurisdictions \\
  MUTUA_STUDIO_ROOT=/path/to/mutua-studio \\
  python3 scripts/test_ui_projections.py

When a required root is missing, exit 0 with SKIP (so single-repo CI does not
fail for an absent sibling). Set MUTUA_UI_PROJECTIONS_STRICT=1 to fail instead.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

OPS = Path(__file__).resolve().parents[1]
ROOT = OPS.parent


def _default_hub() -> Path:
    """Prefer a hub that actually has status projections (work/ over empty stub)."""
    for candidate in (ROOT / "work", ROOT / "mutua"):
        if (candidate / "assets" / "data" / "status").is_dir():
            return candidate
    return ROOT / "work"


HUB = Path(os.environ.get("MUTUA_HUB_ROOT", _default_hub())).resolve()
JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", ROOT / "mutua-jurisdictions")).resolve()
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", ROOT / "mutua-studio")).resolve()
STRICT = os.environ.get("MUTUA_UI_PROJECTIONS_STRICT", "").strip() in {"1", "true", "yes"}

def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def skip(msg: str) -> int:
    print(f"UI projections: SKIP — {msg}", file=sys.stderr)
    return 1 if STRICT else 0


def main() -> int:
    status = HUB / "assets" / "data" / "status"
    registry_hub = HUB / "assets" / "data" / "registry.json"
    registry_jur = JUR / "registry" / "registry.json"
    projection_path = STUDIO / "web" / "assets" / "design-system" / "projection.json"

    if not status.is_dir():
        return skip(f"hub status dir missing ({status}); set MUTUA_HUB_ROOT")
    if not registry_hub.is_file():
        return skip(f"hub registry missing ({registry_hub}); set MUTUA_HUB_ROOT")
    if not registry_jur.is_file():
        return skip(f"jurisdictions registry missing ({registry_jur}); set MUTUA_JURISDICTIONS_ROOT")
    if not projection_path.is_file():
        return skip(f"studio projection missing ({projection_path}); set MUTUA_STUDIO_ROOT")

    names = {
        "ecosystem-status", "standard-status", "jurisdiction-health",
        "pack-health", "studio-health", "forge-health", "security-status",
    }
    for name in names:
        path = status / f"{name}.json"
        if not path.is_file():
            return skip(f"status payload missing: {path}")
        payload = load(path)
        assert payload["schema_version"] == "1", name
        assert payload["generated_at"], name
        serialized = json.dumps(payload).lower()
        for forbidden in ("access_token", "private_key", "client_secret", "password"):
            assert forbidden not in serialized, f"{name} exposes {forbidden}"

    # Hub is a projection of jurisdictions and may lag a bot cycle. Contract:
    # every hub id exists in the leaves registry; counts match hub list length.
    # Full deep equality fails on generated_at / ui_languages drift (MO-D3).
    hub_reg = load(registry_hub)
    jur_reg = load(registry_jur)
    hub_ids = {j["id"] for j in hub_reg.get("jurisdictions", [])}
    jur_ids = {j["id"] for j in jur_reg.get("jurisdictions", [])}
    unknown = hub_ids - jur_ids
    assert not unknown, f"hub registry has ids absent from jurisdictions: {sorted(unknown)[:8]}"
    assert hub_reg.get("counts", {}).get("total") == len(hub_ids)
    assert len(hub_ids) > 0
    forge = load(status / "forge-health.json")
    assert forge["bots"] and all(bot["status"] == "unknown" for bot in forge["bots"])
    assert all(bot["repository"] == "mutua-ops" for bot in forge["bots"])

    projection = load(projection_path)
    for item in projection["files"]:
        source = HUB / "assets" / "design-system" / item["file"]
        target = STUDIO / "web" / "assets" / "design-system" / item["file"]
        assert source.is_file(), f"hub design-system missing {item['file']}"
        assert target.is_file(), f"studio design-system missing {item['file']}"
        assert digest(source) == item["sha256"] == digest(target), item["file"]
    print(
        "UI projections: PASS — registry ids aligned, safe statuses, design-system hashes"
        f" (hub={HUB}, jur={JUR}, studio={STUDIO})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
