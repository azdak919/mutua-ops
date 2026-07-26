#!/usr/bin/env python3
"""Écriture JSON stable — ne pas réécrire pour un simple horodatage.

Les sorties générées (packs, registre, manifestes, hub) portent des champs de
provenance — generated_at, source_commit, content_hash — qui changent à chaque
exécution même quand rien du contenu n'a bougé. Réécrits tels quels, ils
suffisent à faire pousser aux bots un commit « rebuild packs » de 300 fichiers
à chaque passage, avec CI, DCO et déploiement Pages derrière.

Les champs restent dans le fichier et dans content_hash — celui-ci est un
sceau anti-altération que mutua-studio/web/assets/pack-loader.js recalcule.
Ils ne doivent simplement pas, à eux seuls, déclencher une réécriture.
"""
from __future__ import annotations

import json
from pathlib import Path

VOLATILE_KEYS = frozenset(
    {
        "generatedAt",
        "generated_at",
        "sourceCommit",
        "source_commit",
        "contentHash",
        "content_hash",
    }
)


def without_volatile(obj):
    """Copie de obj sans les champs de provenance, à toute profondeur."""
    if isinstance(obj, dict):
        return {k: without_volatile(v) for k, v in obj.items() if k not in VOLATILE_KEYS}
    if isinstance(obj, list):
        return [without_volatile(v) for v in obj]
    return obj


def unchanged(previous: object, current: object) -> bool:
    """Vrai si les deux objets ne diffèrent que par leur provenance."""
    return without_volatile(previous) == without_volatile(current)


def write_json_stable(path: Path, obj: object, *, indent: int = 2) -> bool:
    """Écrire obj ; renvoie False si le fichier existant a été conservé."""
    if path.exists():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            if unchanged(previous, obj):
                return False
        except Exception:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8"
    )
    return True
