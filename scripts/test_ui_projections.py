#!/usr/bin/env python3
"""Validate that UI projections are safe, complete and tied to canonical files."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

OPS = Path(__file__).resolve().parents[1]
ROOT = OPS.parent
DEFAULT_HUB = ROOT / "mutua" if (ROOT / "mutua").exists() else ROOT / "work"
HUB = Path(os.environ.get("MUTUA_HUB_ROOT", DEFAULT_HUB)).resolve()
JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", ROOT / "mutua-jurisdictions")).resolve()
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", ROOT / "mutua-studio")).resolve()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    status = HUB / "assets" / "data" / "status"
    names = {
        "ecosystem-status", "standard-status", "jurisdiction-health",
        "pack-health", "studio-health", "forge-health", "security-status",
    }
    for name in names:
        payload = load(status / f"{name}.json")
        assert payload["schema_version"] == "1", name
        assert payload["generated_at"], name
        serialized = json.dumps(payload).lower()
        for forbidden in ("access_token", "private_key", "client_secret", "password"):
            assert forbidden not in serialized, f"{name} exposes {forbidden}"

    assert load(HUB / "assets" / "data" / "registry.json") == load(JUR / "registry" / "registry.json")
    forge = load(status / "forge-health.json")
    assert forge["bots"] and all(bot["status"] == "unknown" for bot in forge["bots"])
    assert all(bot["repository"] == "mutua-ops" for bot in forge["bots"])

    projection = load(STUDIO / "web" / "assets" / "design-system" / "projection.json")
    for item in projection["files"]:
        source = HUB / "assets" / "design-system" / item["file"]
        target = STUDIO / "web" / "assets" / "design-system" / item["file"]
        assert digest(source) == item["sha256"] == digest(target), item["file"]
    print("UI projections: PASS — canonical Registry, safe statuses, design-system hashes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
