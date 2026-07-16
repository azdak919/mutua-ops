#!/usr/bin/env python3
"""
bootstrap_jurisdiction.py

Token-efficient scaffolding tool for adding a new Mutua jurisdiction.

Usage (minimal LLM context):
    python scripts/bootstrap_jurisdiction.py \
        --jurisdiction CA/AB \
        --name "Alberta, Canada" \
        --primary-language en \
        --law-name "Cooperatives Act" \
        --law-url "https://www.alberta.ca/cooperatives-act" \
        --country CA \
        --legal-system common_law

What it does (designed for low token usage when an LLM is involved later):
- Creates the full directory skeleton from TEMPLATE + existing examples.
- Copies and lightly customizes BLUEPRINT.json.
- Creates stub files with clear [TODO] + instructions.
- Optionally fetches the first part of the law page (clean text) and saves it
  to REF/raw_law_snippet.txt so a follow-up LLM call can use a *very small* context.
- Prints a ready-to-use minimal prompt you can feed to any LLM (Claude, GPT, me, etc.)
  that references only the TEMPLATE + one closest existing jurisdiction (diff-style).

This dramatically reduces tokens compared to pasting full QC + ON files every time.

Dependencies (light):
    pip install requests beautifulsoup4

For even better extraction you can later add readability-lxml or trafilatura.
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from textwrap import dedent

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("Missing dependencies. Run: pip install requests beautifulsoup4")
    sys.exit(1)

import os
_OPS = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", _OPS.parent / "mutua-jurisdictions")).resolve()
if not ROOT.is_dir():
    raise SystemExit(f"MUTUA_JURISDICTIONS_ROOT missing: {ROOT}")
TEMPLATE_DIR = ROOT / "TEMPLATE"
JURS_DIR = ROOT
EXAMPLE_JUR = "ON"  # Use the smallest recent one as "closest example"

def slug_to_path(slug: str) -> Path:
    """'CA/AB' or 'FR' or 'US/NY' → under MUTUA_JURISDICTIONS_ROOT/."""
    parts = [p for p in slug.split("/") if p and p not in (".", "..")]
    if not parts:
        raise ValueError(f"Invalid jurisdiction slug: {slug!r}")
    return JURS_DIR.joinpath(*parts)

def fetch_law_snippet(url: str, max_chars: int = 8000) -> str:
    """Fetch and clean a small, useful snippet of the law page.
    Keeps token usage low for follow-up LLM calls.
    """
    headers = {"User-Agent": "Mutua-bootstrap/1.0 (https://github.com/azdak919/mutua)"}
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Remove noise
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()

        text = soup.get_text(separator="\n", strip=True)
        # Keep first useful part (intro + early sections)
        text = re.sub(r"\n{3,}", "\n\n", text)
        snippet = text[:max_chars]
        return snippet + "\n\n[... truncated for token efficiency ...]"
    except Exception as e:
        return f"[Could not fetch law page: {e}]"

def create_blueprint(jur_path: Path, args):
    blueprint = {
        "schema_version": "1.0",
        "jurisdiction": args.jurisdiction,
        "name": args.name,
        "primary_language": args.primary_language,
        "country": args.country,
        "province": args.province or None,
        "legal_system": args.legal_system,
        "cooperative_type": args.cooperative_type or "co-operative",
        "maintained_by": "Mutua Automation + [Your Name]",
        "latest_release": None,
        "monitored_laws": [
            {
                "id": "cooperative_law",
                "name": args.law_name,
                "citation": args.law_citation or "[Official citation]",
                "source_url": args.law_url,
                "bot_config": "CONCORDANCE_BOT.md",
                "governance_doc": "CONCORDANCE.md",
                "monitored": True
            }
        ],
        "governance_documents": [
            {"file": "CONCORDANCE.md", "title": "Concordance", "language": args.primary_language, "bot_counterpart": "CONCORDANCE_BOT.md"},
            {"file": "STATUTS_TYPE.md", "title": "Articles / Bylaws Template", "language": args.primary_language, "bot_counterpart": None},
            {"file": "REGLEMENT_REGIE_INTERNE.md", "title": "By-laws / Internal Rules", "language": args.primary_language, "bot_counterpart": None},
        ],
        "web_generator": {
            "enabled": True,
            "generator_file": f"web/generate-mutua-charter-{args.jurisdiction.split('/')[-1].lower()}.html",
            "language": args.primary_language
        }
    }

    target = jur_path / "REF" / "BLUEPRINT.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(blueprint, f, indent=2, ensure_ascii=False)
    print(f"  Created {target}")

def create_stubs(jur_path: Path, args):
    jur_code = args.jurisdiction.split("/")[-1]
    lower_code = jur_code.lower()

    files = {
        "CONCORDANCE.md": f"""# Concordance Mutua ↔ {args.law_name}

**Jurisdiction:** {args.name}
**Law:** {args.law_name} ({args.law_citation or 'see source'})
**Version:** 0.1 (scaffold)

> This file was scaffolded. Fill the mappings using the law at {args.law_url}.

## 1. Roles

| Mutua Role     | Local Equivalent          | Notes |
|------------------|---------------------------|-------|
| Lead Maintainer  | [President / Chair]       |       |
| Domain Maintainer| [Director]                |       |
| Contributor      | Member                    |       |

## 2. Key Processes (72h cooling-off, etc.)

(Adapt from ON or QC example. Most Mutua processes have no direct legal equivalent and live in the by-laws.)

## 3. Member Categories

(Adapt from STATUTS_TYPE.md template)

## 4. Economic Mechanisms

(Shares, reserves, surplus allocation per local act)

## 5. Hierarchy of Norms

1. The Act
2. Articles of Incorporation
3. By-laws
4. Mutua Core (internal)

*Human-readable counterpart to CONCORDANCE_BOT.md*
""",

        "CONCORDANCE_BOT.md": f"""---
jurisdiction: {args.jurisdiction}
law: {args.law_name}
source_url: {args.law_url}
schema_version: "1.0"
last_verified: "{datetime.now().date()}"
monitored_sections: []
---

**Human-readable counterpart:** CONCORDANCE.md

(Add specific section IDs the bot should watch once you know them.)
""",

        "STATUTS_TYPE.md": f"""# Articles of Incorporation Template — {args.name} Co-operative

**Jurisdiction:** {args.jurisdiction}
**Law:** {args.law_name}
**Version:** 0.1 (scaffold)

Copy structure from ON/STATUTS_TYPE.md or QC and adapt the section numbers and language.

## Article 1 — Name

The co-operative is incorporated under the name of:

> **[NAME] Co-operative { 'Inc.' if args.primary_language == 'en' else '' }**

## Article 2 — Registered Office

...

## Article 3 — Object

...

(Continue with the standard 8–10 articles. Use the ON template as closest common-law example.)
""",

        "REGLEMENT_REGIE_INTERNE.md": f"""# By-laws Template — {args.name} Co-operative

**Jurisdiction:** {args.jurisdiction}
**Law:** {args.law_name}

Copy structure from ON/REGLEMENT_REGIE_INTERNE.md and adapt.

# TITLE I — GENERAL PROVISIONS

## Article 1 — Interpretation

...
""",

        f"REF/AI_PROMPT.md": f"""# AI Prompt for {args.name} Co-op Adopters (Mutua)

You are assisting with adopting the Mutua framework for a co-operative in {args.name} under {args.law_name}.

Primary language: {args.primary_language}.

Use:
- The files in this folder
- 00_CORE documents (English reference)
- Closest example: CA/{EXAMPLE_JUR}/ (for common-law style)

Key: Align with the local Act, use CONCORDANCE for mappings, adopt Mutua principles in the by-laws.

When drafting new text for this jurisdiction, prefer small, focused changes and reference only the relevant sections.
""",
    }

    for filename, content in files.items():
        target = jur_path / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"  Created {target}")

def create_raw_snippet(jur_path: Path, url: str):
    if not url:
        return
    snippet = fetch_law_snippet(url)
    target = jur_path / "REF" / "raw_law_snippet.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(f"# Raw snippet fetched from {url}\n")
        f.write(f"# Date: {datetime.now().isoformat()}\n\n")
        f.write(snippet)
    print(f"  Created {target} (small extract for low-token LLM follow-up)")

def print_minimal_prompt(args, jur_path: Path):
    prompt = dedent(f"""
    You are helping add a new Mutua jurisdiction: {args.jurisdiction} ({args.name}).

    RULES FOR LOW TOKEN USAGE:
    - Only read the following small set of files:
      - TEMPLATE/README.md
      - TEMPLATE/BLUEPRINT.json.template
      - CA/{EXAMPLE_JUR}/STATUTS_TYPE.md   (use as closest structural example)
      - CA/{EXAMPLE_JUR}/CONCORDANCE.md    (use as mapping style)
      - The new jurisdiction folder that was just scaffolded: {jur_path}
      - 00_CORE/MISSION_AND_PRINCIPLES.md (English)
      - 00_CORE/CONSTITUTIONAL_CHARTER.md (English)
    - Do NOT paste entire previous jurisdictions (QC + ON) into the context.
    - Produce minimal diffs or complete small files only.

    Task:
    1. Fill REF/BLUEPRINT.json completely.
    2. Improve CONCORDANCE.md with accurate mappings for the {args.law_name}.
    3. Complete a first draft of STATUTS_TYPE.md based on the Ontario example + local Act.
    4. Create a first version of REGLEMENT_REGIE_INTERNE.md.
    5. If a web generator is needed, propose only the *differences* from the existing generate-mutua-charter-on.html instead of a full copy.

    Law to reference (small extract available in the folder):
    {args.law_url}

    Output only the files that changed, in clean markdown code blocks.
    """).strip()

    print("\n" + "="*60)
    print("MINIMAL PROMPT (copy-paste to any LLM to continue with very low token cost):")
    print("="*60)
    print(prompt)
    print("="*60)

def main():
    parser = argparse.ArgumentParser(description="Bootstrap a new Mutua jurisdiction with token efficiency in mind.")
    parser.add_argument("--jurisdiction", required=True, help="e.g. CA/AB or CA/BC")
    parser.add_argument("--name", required=True, help="Human name, e.g. 'Alberta, Canada'")
    parser.add_argument("--primary-language", default="en", choices=["en", "fr"])
    parser.add_argument("--law-name", required=True)
    parser.add_argument("--law-url", required=True)
    parser.add_argument("--law-citation", default=None)
    parser.add_argument("--country", default="CA")
    parser.add_argument("--province", default=None)
    parser.add_argument("--legal-system", default="common_law", choices=["common_law", "civil_law", "mixed"])
    parser.add_argument("--cooperative-type", default=None)
    args = parser.parse_args()

    jur_path = slug_to_path(args.jurisdiction)
    if jur_path.exists():
        print(f"WARNING: {jur_path} already exists. Files may be overwritten.")
        # continue anyway for idempotency

    jur_path.mkdir(parents=True, exist_ok=True)
    (jur_path / "RFC").mkdir(exist_ok=True)
    (jur_path / "REF").mkdir(exist_ok=True)

    print(f"\nBootstrapping {args.jurisdiction} ...")

    create_blueprint(jur_path, args)
    create_stubs(jur_path, args)
    create_raw_snippet(jur_path, args.law_url)

    # Copy README from template for convenience
    readme_src = TEMPLATE_DIR / "README.md"
    readme_dst = jur_path / "README.md"
    if not readme_dst.exists():
        readme_dst.write_text(readme_src.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"  Created {readme_dst}")

    print_minimal_prompt(args, jur_path)

    print("\nNext steps (low token):")
    print("1. Run the printed minimal prompt against your LLM of choice.")
    print("2. Fill the real law sections in CONCORDANCE_BOT.md once you have the structure.")
    print("3. When ready, run the concordance_bot on the new jurisdiction.")
    print("4. (Future) A single config-driven generator will make the web part trivial to add.")

if __name__ == "__main__":
    main()