#!/usr/bin/env python3
"""Registry must update content_hash even when only the seal moved.

Repro of Global Runtime Sync 2026-09-07: packs on disk had a new hash,
write_json_stable treated content_hash as volatile, skipped the registry
write, test_registry_packs.py then reported « hash mismatch » for ~50 leaves.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stable_json import (  # noqa: E402
    CATALOG_VOLATILE_KEYS,
    VOLATILE_KEYS,
    unchanged,
    write_json_stable,
)


def _registry(content_hash: str, generated_at: str) -> dict:
    return {
        "schema_version": "1",
        "generated_at": generated_at,
        "jurisdictions": [
            {
                "id": "mx",
                "grade": "peer",
                "pack": {
                    "path": "packs/mx/mx@1.json",
                    "content_hash": content_hash,
                    "source_commit": "abc",
                },
            }
        ],
    }


def main() -> int:
    errors = []
    old_hash = "sha256:old"
    new_hash = "sha256:new"
    previous = _registry(old_hash, "2026-08-31T00:00:00Z")
    current = _registry(new_hash, "2026-09-07T00:00:00Z")

    if not unchanged(previous, current, VOLATILE_KEYS):
        errors.append("packs: hash+timestamp only should still count as unchanged")
    if unchanged(previous, current, CATALOG_VOLATILE_KEYS):
        errors.append("catalog: hash change must count as a real change")

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "registry.json"
        path.write_text(json.dumps(previous, indent=2) + "\n", encoding="utf-8")
        wrote_pack_mode = write_json_stable(path, current, volatile_keys=VOLATILE_KEYS)
        if wrote_pack_mode:
            errors.append("pack-mode write_json_stable should skip hash-only catalog")
        on_disk = json.loads(path.read_text(encoding="utf-8"))
        if on_disk["jurisdictions"][0]["pack"]["content_hash"] != old_hash:
            errors.append("pack-mode must leave the stale hash (this is the old bug)")

        wrote_catalog = write_json_stable(
            path, current, volatile_keys=CATALOG_VOLATILE_KEYS
        )
        if not wrote_catalog:
            errors.append("catalog-mode write_json_stable must rewrite when hashes diverge")
        on_disk = json.loads(path.read_text(encoding="utf-8"))
        if on_disk["jurisdictions"][0]["pack"]["content_hash"] != new_hash:
            errors.append("catalog-mode must persist the pack seal")

        # Timestamp-only: still skip, no weekly empty commit.
        same_hash = _registry(new_hash, "2026-09-14T00:00:00Z")
        if write_json_stable(path, same_hash, volatile_keys=CATALOG_VOLATILE_KEYS):
            errors.append("catalog-mode must still skip generated_at-only churn")

    if errors:
        print("FAIL", len(errors))
        for e in errors:
            print(" ", e)
        return 1
    print("OK stable_json catalog hash seal")
    return 0


if __name__ == "__main__":
    sys.exit(main())
