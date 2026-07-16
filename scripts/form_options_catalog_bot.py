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

import os
_OPS = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", _OPS.parent / "mutua-jurisdictions")).resolve()
JUR_BASE = ROOT
if not JUR_BASE.is_dir():
    raise SystemExit(f"MUTUA_JURISDICTIONS_ROOT missing: {JUR_BASE}")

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
            "text": "To carry on a co-operative enterprise for the purpose of providing [SERVICES] to its members in the field of [ACTIVITY], while bringing together persons having an economic, social or cultural interest, in accordance with co-operative principles and the Mutua framework."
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

def print_llm_assist_prompt(jurisdiction: str, law_url: str = None):
    """Prints a minimal low-token prompt the user can feed to an LLM (using our existing PROMPTS workflow)
    to generate richer form_options for this jurisdiction.
    """
    prompt = f"""You are helping improve the beginner-friendly survey for the {jurisdiction} Mutua module.

Use only these small files for context (low token usage):
- TEMPLATE/form_options.json
- {jurisdiction}/STATUTS_TYPE.md
- {jurisdiction}/CONCORDANCE.md
- {jurisdiction}/form_options.json (the current scaffold)
- 00_CORE/MISSION_AND_PRINCIPLES.md (for Mutua alignment)

Task:
Improve and expand the form_options.json so the web survey becomes extremely easy for people with zero experience.

Add or refine these sections with good, jurisdiction-appropriate selectable options:
- member_categories (with legal notes)
- object_templates (3-5 safe pre-written mission/object phrasings that match the law + Mutua)
- common_activities (10+ common co-op sectors)
- board_size_suggestions
- term_length_suggestions
- territory_suggestions
- commitment_suggestions (for vision/engagements)
- fiscal_year_end_suggestions (common dates)
- share_value_suggestions (typical qualifying share amounts)

Make the language user-friendly and encouraging. Always allow "custom" / "other".

Output ONLY the complete updated form_options.json content.

Law reference (use if provided): {law_url or 'use the one in the files'}
"""
    print("\n=== LOW-TOKEN LLM PROMPT FOR BETTER OPTIONS ===\n")
    print(prompt)
    print("\n(Feed this + the allowed files to the LLM. Then save the output JSON.)")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jurisdiction", required=True, help="e.g. CA/QC or CA/ON or CA/MB")
    parser.add_argument("--output", default=None, help="Optional output file path")
    parser.add_argument("--llm-assist", action="store_true", help="Print a minimal prompt for LLM to generate richer options (uses our low-token workflow)")
    parser.add_argument("--law-url", default=None, help="Optional law URL for the LLM prompt")
    args = parser.parse_args()

    if args.llm_assist:
        print_llm_assist_prompt(args.jurisdiction, args.law_url)
        return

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
    print("Re-run with --llm-assist to get a low-token prompt for even better AI-generated options.")

if __name__ == "__main__":
    main()