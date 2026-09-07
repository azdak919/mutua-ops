#!/usr/bin/env python3
"""
scaffold_jurisdictions.py

Create DRAFT jurisdiction leaves from leaf blueprints / registry discovery
for status=scaffold (skip live).

Does not invent concordance content — stubs only, for bots + human fill-in.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

_OPS = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", _OPS.parent / "mutua-jurisdictions")).resolve()
JURS = ROOT
TODAY = date.today().isoformat()
SKIP_TOP = {
    "registry", "releases", "PROMPTS", "TEMPLATE", "LICENSES", ".reuse",
    ".github", "adopters",
}


def write_if_missing(path: Path, content: str) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def discover_leaves() -> list[dict]:
    """Discover published/scaffold leaves via REF/BLUEPRINT.json."""
    leaves = []
    for bp_path in sorted(ROOT.rglob("REF/BLUEPRINT.json")):
        if any(p in SKIP_TOP for p in bp_path.parts):
            continue
        if "TEMPLATE" in bp_path.parts:
            continue
        try:
            bp = json.loads(bp_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        rel = bp_path.parent.parent.relative_to(ROOT)
        path = str(rel).replace("\\", "/")
        law = ""
        url = ""
        for m in bp.get("monitored_laws") or []:
            law = m.get("name") or law
            url = m.get("source_url") or url
            break
        leaves.append(
            {
                "path": path,
                "name": bp.get("name") or path,
                "name_en": bp.get("name_en") or bp.get("name") or path,
                "status": bp.get("status") or "scaffold",
                "lang": bp.get("primary_language") or "en",
                "legal_system": bp.get("legal_system") or "unknown",
                "law_name": law,
                "source_url": url,
                "notes": bp.get("notes") or "",
                "country_name": bp.get("country_name") or path.split("/")[0],
            }
        )
    return leaves


def scaffold_leaf(leaf: dict, country_name: str) -> list[str]:
    path = leaf["path"]
    base = JURS / Path(*path.split("/"))
    created: list[str] = []
    name = leaf.get("name", path)
    lang = leaf.get("lang", "en")
    law = leaf.get("law_name", "[TODO law name]")
    url = leaf.get("source_url", "")
    notes = leaf.get("notes", "")
    legal = leaf.get("legal_system", "unknown")
    status = leaf.get("status", "scaffold")

    if write_if_missing(
        base / "README.md",
        f"""# {name}

**Path:** `{path}`  
**Country:** {country_name}  
**Status:** `{status}` (scaffold)  
**Primary language:** `{lang}`  
**Legal system tag:** `{legal}`

## Co-operative law (draft pointer)

- **Working title:** {law}
- **Source URL (verify):** {url or "—"}
- **Notes:** {notes}

## Fill order

1. Confirm official statute name + citation in `REF/BLUEPRINT.json` and `CONCORDANCE_BOT.md`.
2. Map Core intents in `INTENT_MAP.md`.
3. Draft `CONCORDANCE.md` / `STATUTS_TYPE.md` / `REGLEMENT_REGIE_INTERNE.md` under **local law only**.
4. When ready for deeper enrichment: raise grade via the Registry build (S0→S1→S2) after source confirmation.

**Never** paste another country’s statute text. Local law always wins.
""",
    ):
        created.append("README.md")

    if write_if_missing(
        base / "INTENT_MAP.md",
        f"""# INTENT_MAP — {name}

**jurisdiction:** {path}
**schema_version:** 1.0
**last_reviewed:** {TODAY}
**core_intents_ref:** 00_CORE/core_intents.json
**status:** draft scaffold

> Maps universal Core intent IDs → local expression.  
> **Local statute always wins.** Fill legal synonyms after verifying the law.

---

## Registry

| intent_id | local_label | local_refs | binding | notes |
|---|---|---|---|---|
| mission.single | [TODO purpose / objects / objet / but] | STATUTS_TYPE.md | mandatory | |
| decisions.evidence | [TODO] | REGLEMENT_REGIE_INTERNE.md | recommended | |
| neutrality.institutional | [TODO] | REGLEMENT_REGIE_INTERNE.md | recommended | |
| governance.rational | [TODO] | CONCORDANCE.md | mandatory | |
| deliberation.cooling | [TODO e.g. 72h internal] | REGLEMENT_REGIE_INTERNE.md | supplements | |
| economy.reserves | [TODO] | STATUTS_TYPE.md | mandatory | Floor = local law |
| anti.capture | [TODO] | REGLEMENT_REGIE_INTERNE.md | recommended | |
""",
    ):
        created.append("INTENT_MAP.md")

    # Minimal bot stubs already created by older scaffold — only README/INTENT if missing
    return created


def main() -> int:
    if not ROOT.is_dir():
        print(f"FAIL: jurisdictions root missing {ROOT}", file=sys.stderr)
        return 1
    leaves = discover_leaves()
    n = 0
    for leaf in leaves:
        if leaf.get("status") == "live":
            continue
        created = scaffold_leaf(leaf, leaf.get("country_name") or leaf["path"].split("/")[0])
        if created:
            n += 1
            print(f"[scaffold] {leaf['path']}: {', '.join(created)}")
    print(f"[scaffold] leaves={len(leaves)} updated={n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
