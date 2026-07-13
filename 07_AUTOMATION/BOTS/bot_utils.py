"""
bot_utils.py — Shared utilities for jurisdiction-agnostic COOP-OS bots.

Design: zero jurisdiction hardcoding. Every function works with any
jurisdiction discovered under 03_JURISDICTIONS/**/*_BOT.md.

Top-down rule (see 07_AUTOMATION/TOP_DOWN_ADAPTATION.md):
  local law > COOP-OS Core intent > jurisdiction module > adopter docs.
Bots adapt local expression; they must not invent cross-jurisdiction mixes
or silently rewrite Core principles.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import requests

# ---------------------------------------------------------------------------
# Repository root — resolved once at import time
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
JURISDICTIONS_DIR = REPO_ROOT / "03_JURISDICTIONS"
RFC_DIR = REPO_ROOT / "04_RFC"          # main-project RFCs only
RFC_TEMPLATE = RFC_DIR / "RFC_TEMPLATE.md"


def jurisdiction_rfc_dir(jurisdiction: str) -> Path:
    """Return the RFC directory local to a jurisdiction folder.

    'CA/QC' → 03_JURISDICTIONS/CA/QC/RFC/

    Jurisdiction-specific bot-generated RFCs are stored here, not in 04_RFC/.
    Main-project structural RFCs continue to use RFC_DIR (04_RFC/).

    *jurisdiction* must be a slash-separated path matching a real jurisdiction
    folder (e.g. 'CA/QC'). For main-project RFCs, pass ``rfc_dir=RFC_DIR``
    explicitly to ``generate_rfc()`` instead of relying on this function.
    """
    parts = jurisdiction.split("/")
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"Invalid jurisdiction path: {jurisdiction!r}")

    base_dir = JURISDICTIONS_DIR.resolve()
    jurisdiction_dir = (JURISDICTIONS_DIR.joinpath(*parts)).resolve()

    try:
        jurisdiction_dir.relative_to(base_dir)
    except ValueError as exc:
        raise ValueError(
            f"Jurisdiction path escapes {JURISDICTIONS_DIR}: {jurisdiction!r}"
        ) from exc

    if not jurisdiction_dir.is_dir():
        raise ValueError(
            f"Jurisdiction directory does not exist: {jurisdiction_dir}"
        )

    return jurisdiction_dir / "RFC"
# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def discover_bot_files(bot_type: str) -> list[Path]:
    """Return all *_BOT.md files of *bot_type* anywhere under 03_JURISDICTIONS.

    bot_type examples: "CONCORDANCE", "LANGUAGE_COMPLIANCE"
    """
    pattern = f"**/{bot_type}_BOT.md"
    return sorted(JURISDICTIONS_DIR.glob(pattern))


# ---------------------------------------------------------------------------
# Frontmatter parsing
# ---------------------------------------------------------------------------

_FM_PATTERN = re.compile(r"^\*\*([^*:]+):\*\*\s*(.+)$", re.MULTILINE)


def parse_frontmatter(path: Path) -> dict[str, str]:
    """Parse bold-key frontmatter fields from a _BOT.md file.

    Supports lines of the form:  **key:** value
    Returns a dict of {key: value}.
    """
    text = path.read_text(encoding="utf-8")
    return {k.strip(): v.strip() for k, v in _FM_PATTERN.findall(text)}


def update_bot_file(path: Path, last_verified: str, law_version: str) -> None:
    """Patch **last_verified** and **law_version** in a _BOT.md file in-place."""
    text = path.read_text(encoding="utf-8")

    def _replace(field: str, value: str) -> str:
        return re.sub(
            rf"(\*\*{re.escape(field)}:\*\*\s*)(.+)",
            rf"\g<1>{value}",
            text,
        )

    text = _replace("last_verified", last_verified)
    text = _replace("law_version", law_version)
    path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# State management
# ---------------------------------------------------------------------------


def _state_path(bot_file: Path, bot_type: str) -> Path:
    state_dir = bot_file.parent / ".bot_state"
    state_dir.mkdir(exist_ok=True)
    return state_dir / f"{bot_type.lower()}_state.json"


def load_state(bot_file: Path, bot_type: str) -> dict[str, Any]:
    p = _state_path(bot_file, bot_type)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def save_state(bot_file: Path, bot_type: str, state: dict[str, Any]) -> None:
    p = _state_path(bot_file, bot_type)
    p.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------------------
# Content fetching & hashing
# ---------------------------------------------------------------------------


def fetch_page_text(url: str, timeout: int = 30) -> str:
    """Fetch a URL and return its text content. Returns empty string on error."""
    try:
        resp = requests.get(url, timeout=timeout, headers={"User-Agent": "coop-os-bot/1.0"})
        resp.raise_for_status()
        return resp.text
    except requests.RequestException as exc:
        print(f"[WARN] Could not fetch {url}: {exc}", file=sys.stderr)
        return ""


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# RFC generation
# ---------------------------------------------------------------------------


def _jurisdiction_slug(jurisdiction: str) -> str:
    """'CA/QC' → 'CA-QC'"""
    return jurisdiction.replace("/", "-")


def generate_rfc(
    jurisdiction: str,
    bot_type: str,
    change_type: str,
    problem_statement: str,
    proposed_solution: str,
    supporting_evidence: str,
    extra_fields: dict[str, str] | None = None,
    rfc_dir: Path | None = None,
) -> Path:
    """Create a pre-filled RFC file and return its Path.

    Destination logic:
    - If *rfc_dir* is explicitly provided, write there.
    - Otherwise write to the jurisdiction-local RFC folder
      (03_JURISDICTIONS/<jurisdiction>/RFC/), keeping jurisdiction RFCs
      separate from main-project RFCs in 04_RFC/.
    """
    today = date.today().isoformat()
    slug = _jurisdiction_slug(jurisdiction)
    filename = f"RFC-{today}-{slug}-{bot_type}-{change_type}.md"

    target_dir = rfc_dir if rfc_dir is not None else jurisdiction_rfc_dir(jurisdiction)
    if rfc_dir is None and "/" not in jurisdiction:
        # Safeguard: a jurisdiction string without '/' (e.g. 'MAIN') is not a valid
        # jurisdiction path. Callers generating main-project RFCs must pass rfc_dir
        # explicitly (rfc_dir=RFC_DIR).  Fall back to RFC_DIR rather than creating a
        # bogus directory under 03_JURISDICTIONS/.
        target_dir = RFC_DIR
    rfc_path = target_dir / filename

    if RFC_TEMPLATE.exists():
        template = RFC_TEMPLATE.read_text(encoding="utf-8")
    else:
        template = _DEFAULT_RFC_TEMPLATE

    # Fill standard placeholders
    rfc_number = f"AUTO-{slug}-{bot_type}"
    title = f"[BOT] {bot_type} change detected — {jurisdiction} ({change_type})"

    content = (
        template
        .replace("[NUMBER]", rfc_number)
        .replace("[Title of Proposal]", title)
        .replace("[Name]", "concordance-bot (automated)")
        .replace("Draft | Under Review | Amended | Accepted | Rejected", "Draft")
        .replace("YYYY-MM-DD\n**Cooling-Off", f"{today}\n**Cooling-Off")
        .replace("**Date Submitted:** YYYY-MM-DD", f"**Date Submitted:** {today}")
        .replace(
            "Describe the issue or opportunity being addressed. "
            "State the facts, identify the gap, and explain why the current state is insufficient.",
            problem_statement,
        )
        .replace(
            "Detail the specific change or action recommended.\n\n"
            "- What is being changed?\n"
            "- If this involves a modification to the repository, "
            "specify the target file(s) and the nature of the changes.",
            proposed_solution,
        )
        .replace(
            "Provide the verifiable data, analysis, or documented operational experience "
            "that supports this proposal.\n\n"
            "- Why is this the most effective path toward the mission?\n"
            "- What are the expected measurable outcomes?\n"
            "- What sources or references support the analysis?",
            supporting_evidence,
        )
    )

    if extra_fields:
        for key, value in extra_fields.items():
            content += f"\n\n---\n\n## {key}\n\n{value}\n"

    # Top-down reminder so human reviewers never treat bot RFCs as Core rewrites
    content += (
        "\n\n---\n\n"
        "## Hierarchy reminder (COOP-OS top-down)\n\n"
        "1. **Local statute / public law** always prevails.\n"
        "2. **COOP-OS Core** (`00_CORE/`) holds universal intent "
        "(mission, evidence, neutrality, deliberation, reserves).\n"
        "3. **Jurisdiction modules** adapt Core expression to local law — "
        "they do not invent cross-jurisdiction mixes.\n"
        "4. Prefer changing *local expression* in this jurisdiction; "
        "if universal intent must change, open a **main** RFC in `04_RFC/` "
        "and update Core after review.\n"
        "5. After a local improvement, bots should re-scan **sibling** "
        "jurisdictions for the same Core intent (adapted wording), "
        "never copy-paste foreign statute text.\n"
        "\nSee `07_AUTOMATION/TOP_DOWN_ADAPTATION.md`.\n"
    )

    target_dir.mkdir(parents=True, exist_ok=True)
    rfc_path.write_text(content, encoding="utf-8")
    print(f"[RFC] Generated {rfc_path.relative_to(REPO_ROOT)}")
    return rfc_path


_DEFAULT_RFC_TEMPLATE = """\
# RFC [NUMBER]: [Title of Proposal]

**Proposer:** [Name]
**Status:** Draft
**Date Submitted:** YYYY-MM-DD

---

## 1. Problem Statement

Describe the issue or opportunity being addressed. State the facts, identify the gap, and explain why the current state is insufficient.

---

## 2. Proposed Solution

Detail the specific change or action recommended.

- What is being changed?
- If this involves a modification to the repository, specify the target file(s) and the nature of the changes.

---

## 3. Supporting Evidence

Provide the verifiable data, analysis, or documented operational experience that supports this proposal.

- Why is this the most effective path toward the mission?
- What are the expected measurable outcomes?
- What sources or references support the analysis?

---

## 4. Impact Analysis

**Mission alignment** —

**Neutrality check** —

**Resource requirements** —

**Risks** —

---

## 5. Alternatives Considered

| Alternative | Reason for Rejection |
|---|---|
| *[Description]* | *[Rationale]* |

---

## 6. Review Record

### Principled Objections

| Objection | Raised By | Core Principle Affected | Status |
|---|---|---|---|

### Amendments

| Amendment | Date | Description |
|---|---|---|

---

## 7. Decision

**Outcome:** *(pending)*
**Decided by:**
**Date:**
**Rationale:**

---

*This proposal is governed by the [Decision Process](../01_GOVERNANCE/DECISION_PROCESS.md) and the [COSL-1.0](../LICENSE.md).*
"""


# ---------------------------------------------------------------------------
# GitHub issue creation via gh CLI
# ---------------------------------------------------------------------------


def create_github_issue(title: str, body: str, labels: list[str]) -> None:
    """Create a GitHub issue using the gh CLI (requires GITHUB_TOKEN in env)."""
    cmd = ["gh", "issue", "create", "--title", title, "--body", body]
    for label in labels:
        cmd += ["--label", label]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        print(f"[ISSUE] Created: {result.stdout.strip()}")
    except subprocess.CalledProcessError as exc:
        print(f"[WARN] gh issue create failed: {exc.stderr.strip()}", file=sys.stderr)


def ensure_github_labels(labels: list[str]) -> None:
    """Ensure all labels exist in the repo (create with a neutral colour if missing)."""
    for label in labels:
        subprocess.run(
            ["gh", "label", "create", label, "--color", "ededed", "--force"],
            capture_output=True,
        )


# ---------------------------------------------------------------------------
# Git helpers
# ---------------------------------------------------------------------------


def git_commit_and_push(paths: list[Path], message: str) -> None:
    """Stage *paths* and commit. Push is handled by the workflow."""
    str_paths = [str(p) for p in paths]
    subprocess.run(["git", "add", "--"] + str_paths, check=True)
    result = subprocess.run(["git", "diff", "--cached", "--quiet"])
    if result.returncode == 0:
        print("[GIT] Nothing to commit.")
        return
    subprocess.run(["git", "commit", "-m", message], check=True)
