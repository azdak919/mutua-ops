#!/usr/bin/env python3
"""
scaffold_g20_jurisdictions.py

Create DRAFT jurisdiction leaves from G20_REGISTRY.json
for status=scaffold (skip live / planned).

Does not invent concordance content — stubs only, for bots + human fill-in.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import os
_OPS = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", _OPS.parent / "mutua-jurisdictions")).resolve()
REG = ROOT / "G20_REGISTRY.json"
JURS = ROOT
TODAY = date.today().isoformat()


def write_if_missing(path: Path, content: str) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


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
**Status:** `{status}` (G20 scaffold)  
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
4. When ready for handbook UI: add compiler pack + set status to `live` in `G20_REGISTRY.json`.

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

    if write_if_missing(
        base / "CONCORDANCE_BOT.md",
        f"""# CONCORDANCE_BOT — {name}

**jurisdiction:** {path}
**law:** {law}
**source_url:** {url}
**last_verified:** {TODAY}
**law_version:** draft-scaffold
**schema_version:** 1.0
**bot_type:** CONCORDANCE
**status:** scaffold

*Machine-readable config for concordance_bot. Fill registries after human review of the statute.*

**Human-readable counterpart:** CONCORDANCE.md
""",
    ):
        created.append("CONCORDANCE_BOT.md")

    if write_if_missing(
        base / "LANGUAGE_COMPLIANCE_BOT.md",
        f"""# LANGUAGE_COMPLIANCE_BOT — {name}

**jurisdiction:** {path}
**law:** [TODO language / official languages rules if any]
**authority:** [TODO]
**source_url:**
**last_verified:** {TODAY}
**law_version:** draft-scaffold
**schema_version:** 1.0
**bot_type:** LANGUAGE_COMPLIANCE
**status:** scaffold

Leave `source_url` empty until a stable official language-law page is identified.
Primary document language for this module: `{lang}`.

**Human-readable counterpart:** CONFORMITE_LINGUISTIQUE.md (optional until needed)
""",
    ):
        created.append("LANGUAGE_COMPLIANCE_BOT.md")

    if write_if_missing(
        base / "CONCORDANCE.md",
        f"""# Concordance — {name}

**Status:** Draft scaffold  
**Jurisdiction:** {path}

> Map Mutua Core concepts to **local** co-operative law. Do not copy foreign statute text.

## Law pointer

- {law}
- URL (verify): {url}

## TODO

- [ ] Roles table (Lead Maintainer ↔ local board office)
- [ ] Processes (RFC ↔ members’ meeting / board)
- [ ] Member classes
- [ ] Economic mechanisms (reserves, patronage)
- [ ] Norm hierarchy (local statute always first)

**Automated monitoring:** [`CONCORDANCE_BOT.md`](./CONCORDANCE_BOT.md)
""",
    ):
        created.append("CONCORDANCE.md")

    if write_if_missing(
        base / "STATUTS_TYPE.md",
        f"""# Articles / statutes template — {name}

**Status:** Draft scaffold  
**Language:** {lang}

> Replace with locally compliant articles. Structure only — not legal advice.

## 1. Name
## 2. Registered office
## 3. Purpose / objects
## 4. Members
## 5. Capital / shares
## 6. Governance bodies
## 7. Reserves and surplus
## 8. Dissolution
## 9. Amendments

Law reference: {law}
""",
    ):
        created.append("STATUTS_TYPE.md")

    if write_if_missing(
        base / "REGLEMENT_REGIE_INTERNE.md",
        f"""# Internal rules / bylaws template — {name}

**Status:** Draft scaffold  
**Language:** {lang}

> Operational rules under local law. Include Core safeguards (72h, neutrality, anti-capture) only where compatible.

## 1. Meetings
## 2. Board
## 3. Membership admission
## 4. Deliberation (cooling-off)
## 5. Conflict of interest
## 6. Amendment of these rules
""",
    ):
        created.append("REGLEMENT_REGIE_INTERNE.md")

    if write_if_missing(
        base / "RFC" / "README.md",
        f"""# RFC — {path}

Jurisdiction-local RFCs (law / language / concordance).  
Main Core RFCs stay in `04_RFC/`.
""",
    ):
        created.append("RFC/README.md")

    blueprint = {
        "schema_version": "1.0",
        "jurisdiction": path,
        "name": name,
        "status": status,
        "primary_language": lang,
        "country": path.split("/")[0],
        "legal_system": legal,
        "cooperative_type": "co-operative",
        "g20": True,
        "maintained_by": "Mutua scaffold — needs Domain Maintainer",
        "latest_release": None,
        "monitored_laws": [
            {
                "id": "cooperative_law",
                "name": law,
                "citation": "[TODO official citation]",
                "source_url": url,
                "bot_config": "CONCORDANCE_BOT.md",
                "governance_doc": "CONCORDANCE.md",
                "monitored": bool(url),
            }
        ],
        "notes": notes,
    }
    bp_path = base / "REF" / "BLUEPRINT.json"
    if not bp_path.exists():
        bp_path.parent.mkdir(parents=True, exist_ok=True)
        bp_path.write_text(json.dumps(blueprint, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        created.append("REF/BLUEPRINT.json")

    return created


def main() -> int:
    if not REG.exists():
        print(f"Missing {REG}", file=sys.stderr)
        return 1
    data = json.loads(REG.read_text(encoding="utf-8"))
    total_leaves = 0
    total_files = 0
    for member in data.get("members", []):
        cname = member.get("name", "")
        for leaf in member.get("leaves", []):
            if leaf.get("status") != "scaffold":
                continue
            # skip if already live path that exists fully
            created = scaffold_leaf(leaf, cname)
            total_leaves += 1
            total_files += len(created)
            rel = leaf["path"]
            if created:
                print(f"[scaffold] {rel}: +{len(created)} files ({', '.join(created)})")
            else:
                print(f"[ok] {rel}: already present")
    print(f"\nDone. Scaffold leaves processed: {total_leaves}; new files: {total_files}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
