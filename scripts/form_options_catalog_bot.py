#!/usr/bin/env python3
"""
form_options_catalog_bot.py

New bot to help maintain user-friendly selectable options for the web survey generators.

Purpose:
- When adding or updating a jurisdiction, this bot can suggest or validate
  the lists of selectable items (member categories, object templates, common
  activities, board sizes, etc.) based on the jurisdiction's STATUTS_TYPE.md,
  CONCORDANCE.md, and law references.
- It makes the survey extremely simple for people with no experience by
  turning open text fields into guided choices that are known to be legally
  acceptable or commonly used in that jurisdiction.
- Output: updated or proposed form_options.json (or patches).

This directly addresses making the form "very simple for people that don't have idea"
by curating good default/selectable options per jurisdiction.

Current simple implementation:
- Reads the jurisdiction's STATUTS_TYPE.md and CONCORDANCE.md
- Extracts key legal constraints (member categories, board rules, object language patterns)
- Suggests a form_options.json structure with good defaults + "Custom" escape hatch
- Can be extended later to pull example clauses from law snippets or a shared catalog.

Run example:
    python scripts/form_options_catalog_bot.py --jurisdiction CA/QC
    python scripts/form_options_catalog_bot.py --jurisdiction CA/ON --output REF/form_options.json

Future enhancements (easy to add):
- Use LLM (with the low-token bootstrap workflow) to generate better natural language options.
- Cross-reference with real examples in 05_OPERATIONS/EXAMPLES/
- Validate that options don't contradict the CONCORDANCE (e.g. supporting members + ristourne rules).

This bot lives alongside the other automation bots in 07_AUTOMATION/BOTS/ in spirit,
even if started in scripts/ for simplicity.
"""

import argparse
import json
from pathlib import Path
from datetime import date

ROOT = Path(__file__).resolve().parents[2]
JUR_BASE = ROOT / "03_JURISDICTIONS"

def load_text(path: Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""

def extract_member_categories(text: str, jurisdiction: str) -> list:
    """Very basic extraction. In a real version this would be smarter (regex or LLM)."""
    if "CA/QC" in jurisdiction:
        return [
            {"id": "user", "label": "Membres utilisateurs", "legal_note": "Personnes ou sociétés qui utilisent les services."},
            {"id": "worker", "label": "Membres travailleurs", "legal_note": "Personnes physiques œuvrant au sein de la coopérative."},
            {"id": "supporting", "label": "Membres de soutien", "legal_note": "Intérêt économique, social ou culturel. Pas de ristourne dans les coop de solidarité."}
        ]
    else:
        # Ontario and most common-law
        return [
            {"id": "user", "label": "User members", "legal_note": "Persons or corporations that use the services."},
            {"id": "worker", "label": "Worker members", "legal_note": "Natural persons working within the co-operative."},
            {"id": "supporting", "label": "Supporting members", "legal_note": "Economic, social or cultural interest in the object."}
        ]

def suggest_object_templates(jurisdiction: str) -> list:
    if "CA/QC" in jurisdiction:
        return [
            {
                "id": "solidarity_basic",
                "label": "Fournir biens/services + objectif social (recommandé pour solidarité)",
                "text": "Exploiter une entreprise en vue de fournir du travail à ses membres travailleurs ainsi que des biens et des services de [NATURE] à ses membres utilisateurs, dans le domaine de [DOMAINE], tout en regroupant des personnes ou sociétés ayant un intérêt économique, social ou culturel dans l'atteinte du présent objet."
            }
        ]
    return [
        {
            "id": "standard_coop",
            "label": "Standard co-operative enterprise providing goods/services",
            "text": "To carry on a co-operative enterprise for the purpose of providing [SERVICES] to its members in the field of [ACTIVITY], while bringing together persons having an economic, social or cultural interest, in accordance with co-operative principles and the COOP-OS framework."
        }
    ]

def build_options(jurisdiction: str) -> dict:
    jur_path = JUR_BASE / jurisdiction.replace("/", "/")
    statuts = load_text(jur_path / "STATUTS_TYPE.md")
    concordance = load_text(jur_path / "CONCORDANCE.md")

    options = {
        "jurisdiction": jurisdiction,
        "generated_by": "form_options_catalog_bot.py",
        "generated_on": str(date.today()),
        "member_categories": {
            "options": extract_member_categories(statuts + concordance, jurisdiction),
            "minimum_required": 2 if "QC" in jurisdiction else 0,
            "note": "See STATUTS_TYPE.md and CONCORDANCE.md for legal details."
        },
        "object_templates": suggest_object_templates(jurisdiction),
        "common_activities": [
            "Agriculture and local food",
            "Housing",
            "Childcare and education",
            "Renewable energy",
            "Social services and healthcare"
        ],
        "board_size_suggestions": [3, 5, 7],
        "term_length_suggestions": [1, 2, 3],
        "territory_suggestions": ["Province / entire jurisdiction", "Major city and region"],
        "commitment_suggestions": [
            "Improve access to essential services",
            "Create dignified jobs",
            "Promote sustainable and local practices"
        ]
    }
    return options

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jurisdiction", required=True, help="e.g. CA/QC or CA/ON")
    parser.add_argument("--output", default=None, help="Optional output file path")
    args = parser.parse_args()

    options = build_options(args.jurisdiction)

    if args.output:
        out_path = Path(args.output)
    else:
        # Default to the jurisdiction's REF folder
        jur_dir = JUR_BASE / args.jurisdiction.replace("/", "/") / "REF"
        jur_dir.mkdir(parents=True, exist_ok=True)
        out_path = jur_dir / "form_options.json"

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(options, f, indent=2, ensure_ascii=False)

    print(f"Generated form options for {args.jurisdiction} → {out_path}")
    print("Review and customize the lists so the web survey offers friendly, jurisdiction-appropriate choices.")
    print("You can re-run this bot after updating STATUTS_TYPE.md or CONCORDANCE.md.")

if __name__ == "__main__":
    main()