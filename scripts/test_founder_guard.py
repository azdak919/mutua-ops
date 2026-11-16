#!/usr/bin/env python3
"""founder-guard must not treat Slovakia (sk) as a stale Canadian leaf.

``sk`` is the ISO country Slovakia (leaf_path SK). Saskatchewan is ``ca-sk``.
A short id is still a finding when the registry or the pack says Canada, or
when nothing readable proves it is some other jurisdiction.
"""
from __future__ import annotations

import json
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "07_AUTOMATION" / "BOTS"))
import founder_guard_bot as fg  # noqa: E402


@contextmanager
def isolated_roots():
    old = (fg.HUB, fg.JUR, fg.STUDIO)
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        fg.HUB = root / "hub"
        fg.JUR = root / "jur"
        fg.STUDIO = root / "studio"
        try:
            yield root
        finally:
            fg.HUB, fg.JUR, fg.STUDIO = old


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _slovakia_row(**extra) -> dict:
    row = {
        "id": "sk",
        "country": "SK",
        "leaf_path": "SK",
        "pack": {"path": "packs/sk/sk@1.0.0.json", "content_hash": "sha256:slovakia"},
    }
    row.update(extra)
    return row


def test_slovakia_registry_is_not_a_stale_ca_leaf():
    with isolated_roots():
        item = {"leaf": "sk", "path": "packs/sk/sk@1.0.0.json", "hash": "sha256:other"}
        assert fg._pack_health_leaf_is_stale_ca("sk", item, {"sk": _slovakia_row()}) is False


def test_saskatchewan_short_id_still_flagged():
    with isolated_roots():
        row = {"id": "sk", "country": "CA", "leaf_path": "CA/SK", "pack": {"path": "packs/sk/sk@1.0.0.json"}}
        item = {"leaf": "sk", "path": "packs/sk/sk@1.0.0.json"}
        assert fg._pack_health_leaf_is_stale_ca("sk", item, {"sk": row}) is True


def test_ca_leaf_path_wins_over_a_non_ca_country():
    with isolated_roots():
        row = {"id": "sk", "country": "SK", "leaf_path": "CA/SK"}
        assert fg._pack_health_leaf_is_stale_ca("sk", {"leaf": "sk"}, {"sk": row}) is True


def test_missing_proof_still_flags():
    with isolated_roots():
        assert fg._pack_health_leaf_is_stale_ca("qc", {"leaf": "qc"}, {}) is True
        silent = {"id": "on", "pack": {"path": "packs/on/on@1.0.0.json"}}
        assert fg._pack_health_leaf_is_stale_ca("on", {"leaf": "on"}, {"on": silent}) is True


def test_canonical_ca_sk_is_not_a_short_id():
    with isolated_roots():
        assert fg._pack_health_leaf_is_stale_ca("ca-sk", {"leaf": "ca-sk"}, {}) is False


def test_pack_file_proves_slovakia_when_registry_is_absent():
    with isolated_roots() as root:
        pack = root / "studio" / "web" / "assets" / "jurisdictions" / "packs" / "sk" / "sk@1.0.0.json"
        _write(pack, {"path": "SK", "leafId": "sk", "name": "Slovakia"})
        item = {"leaf": "sk", "path": "packs/sk/sk@1.0.0.json"}
        assert fg._pack_health_leaf_is_stale_ca("sk", item, {}) is False


def test_canadian_pack_file_still_flags_even_if_registry_says_slovakia():
    with isolated_roots() as root:
        pack = root / "studio" / "public" / "packs" / "sk" / "sk@1.0.0.json"
        _write(pack, {"path": "CA/SK", "leafId": "sk"})
        item = {"leaf": "sk", "path": "packs/sk/sk@1.0.0.json"}
        assert fg._pack_health_leaf_is_stale_ca("sk", item, {"sk": _slovakia_row()}) is True


def test_check_flags_only_unproven_short_leaves():
    with isolated_roots() as root:
        _write(
            root / "jur" / "registry" / "registry.json",
            {
                "jurisdictions": [
                    _slovakia_row(),
                    {"id": "ca-sk", "country": "CA", "leaf_path": "CA/SK"},
                    {"id": "ca-qc", "country": "CA", "leaf_path": "CA/QC"},
                ]
            },
        )
        ph = root / "hub" / "assets" / "data" / "status" / "pack-health.json"
        _write(
            ph,
            {
                "items": [
                    {"leaf": "sk", "path": "packs/sk/sk@1.0.0.json"},
                    {"leaf": "ca-sk", "path": "packs/ca-sk/ca-sk@1.0.0.json"},
                    {"leaf": "qc", "path": "packs/qc/qc@1.0.0.json"},
                    "not-a-row",
                ]
            },
        )
        findings: list[dict] = []
        fg.check_pack_health_projection(findings)
        assert [f["detail"] for f in findings] == [
            "pack-health still lists leaf 'qc' — rebuild UI projections (expect ca-qc)"
        ]
        assert findings[0]["kind"] == "stale_pack_health_leaf"
        assert findings[0]["severity"] == "warning"
        assert findings[0]["path"] == str(ph)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
