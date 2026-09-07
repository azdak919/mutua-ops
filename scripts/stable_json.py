#!/usr/bin/env python3
"""Écriture JSON stable — ne pas réécrire pour un simple horodatage.

Les sorties générées portent des champs de provenance (generated_at,
source_commit) et un sceau content_hash. L'horodatage seul ne doit pas
réécrire 300 packs. Le sceau du *catalogue* (registry) doit suivre les
packs : l'ignorer laissait « hash mismatch » en Global Runtime Sync.
"""
from __future__ import annotations

import json
from pathlib import Path

# Horodatage / commit : ne pas réécrire 300 packs pour ça.
PROVENANCE_KEYS = frozenset(
    {
        "generatedAt",
        "generated_at",
        "sourceCommit",
        "source_commit",
    }
)
HASH_KEYS = frozenset({"contentHash", "content_hash"})
# Packs : le hash suit generatedAt ; l'ignorer évite le churn hebdomadaire.
VOLATILE_KEYS = PROVENANCE_KEYS | HASH_KEYS
# Catalogue (registry / packs-manifest) : le hash EST le sceau. L'ignorer
# laissait le registre figé alors que les packs avaient un sceau neuf —
# Global Runtime Sync échouait ensuite sur « hash mismatch » (2026-09-07).
CATALOG_VOLATILE_KEYS = PROVENANCE_KEYS


def without_volatile(obj, volatile_keys=VOLATILE_KEYS):
    """Copie de obj sans les champs de provenance, à toute profondeur."""
    if isinstance(obj, dict):
        return {
            k: without_volatile(v, volatile_keys)
            for k, v in obj.items()
            if k not in volatile_keys
        }
    if isinstance(obj, list):
        return [without_volatile(v, volatile_keys) for v in obj]
    return obj


def unchanged(previous: object, current: object, volatile_keys=VOLATILE_KEYS) -> bool:
    """Vrai si les deux objets ne diffèrent que par les clés volatiles."""
    return without_volatile(previous, volatile_keys) == without_volatile(
        current, volatile_keys
    )


def write_json_stable(
    path: Path,
    obj: object,
    *,
    indent: int = 2,
    volatile_keys=VOLATILE_KEYS,
) -> bool:
    """Écrire obj ; renvoie False si le fichier existant a été conservé."""
    if path.exists():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            if unchanged(previous, obj, volatile_keys):
                return False
        except Exception:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8"
    )
    return True
