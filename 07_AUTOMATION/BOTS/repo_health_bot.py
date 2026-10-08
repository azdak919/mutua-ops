"""
repo_health_bot.py — Repository structural health checker for Mutua.

Inspired by copyleft (GPL v2 spirit) link-checking and linting tools,
this bot scans the repository for structural and consistency issues and
generates a main-project RFC in 04_RFC/ when problems are found.

Checks performed:
1. Broken internal Markdown links — relative [text](path) links that point
   to non-existent files.
2. Missing required jurisdiction structure — each jurisdiction folder under
   jurisdictions root /  must contain its required governance documents and an
   RFC/ subdirectory.
3. RFC template availability — 04_RFC/RFC_TEMPLATE.md must exist.

Usage:
    python repo_health_bot.py

Environment variables:
    GITHUB_TOKEN   — required for gh CLI calls (issue creation)
    GIT_AUTHOR_NAME / GIT_AUTHOR_EMAIL — set by the workflow
"""

from __future__ import annotations

import os
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).parent))

from bot_utils import (
    SPEC_ROOT,
    JURISDICTIONS_DIR,

    JURISDICTIONS_DIR,
    REPO_ROOT,
    display_rel,
    RFC_DIR,
    create_github_issue,
    ensure_github_labels,
    generate_rfc,
    git_commit_and_push,
)

BOT_TYPE = "REPO-HEALTH"

# Required files in every jurisdiction leaf folder (folder that contains *_BOT.md files)
REQUIRED_JURISDICTION_FILES = [
    "CONCORDANCE.md",
    "CONCORDANCE_BOT.md",
    "LANGUAGE_COMPLIANCE_BOT.md",
    "INTENT_MAP.md",  # Core intent ↔ local expression (intent_propagation_bot)
]

# Required RFC subfolder name inside every jurisdiction leaf folder
REQUIRED_RFC_SUBDIR = "RFC"

# Required REF/ files inside every jurisdiction leaf folder
REQUIRED_REF_FILES = [
    "BLUEPRINT.json",
]

# Regex: find Markdown links — [text](target) — capturing the target
_MD_LINK_RE = re.compile(r"\[(?:[^\[\]]*)\]\(([^)]+)\)")

# Paths to skip when scanning for broken links (bot state, hidden dirs, RFC outputs)
_SKIP_PATH_PARTS = {".bot_state", ".git", ".github", "RFC"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def run() -> None:
    issues: list[str] = []

    print(f"[{BOT_TYPE}] Scanning jurisdictions={JURISDICTIONS_DIR} spec={SPEC_ROOT}")

    link_issues = check_internal_links()
    issues.extend(link_issues)

    structure_issues = check_jurisdiction_structure()
    issues.extend(structure_issues)

    template_issues = check_rfc_template()
    issues.extend(template_issues)

    if not issues:
        print(f"[{BOT_TYPE}] No structural issues detected. Repository is healthy.")
        return

    print(f"\n[{BOT_TYPE}] {len(issues)} issue(s) found:")
    for i, issue in enumerate(issues, 1):
        print(f"  {i}. {issue}")

    # Generate a main-project RFC in 04_RFC/
    today = date.today().isoformat()
    issue_list = "\n".join(f"- {i}" for i in issues)

    rfc_path = generate_rfc(
        jurisdiction="MAIN",
        bot_type="REPO-HEALTH",
        change_type="structural",
        problem_statement=(
            f"The repository health bot detected **{len(issues)} structural issue(s)** "
            f"on {today}.\n\n"
            "These issues may indicate broken navigation, missing required governance "
            "documents, or configuration gaps that could affect adopters and maintainers.\n\n"
            f"**Issues found:**\n\n{issue_list}"
        ),
        proposed_solution=(
            "Review each issue listed in Section 1 and apply the appropriate correction:\n\n"
            "1. **Broken links** — Update the Markdown link to point to the correct file "
            "or remove the reference if the target no longer exists.\n"
            "2. **Missing jurisdiction files** — Create the missing governance document "
            "using the appropriate template.\n"
            "3. **Missing RFC subfolder** — Create the `RFC/` directory inside the "
            "jurisdiction folder with a `README.md` following the CA/QC example.\n"
            "4. **Missing RFC_TEMPLATE** — Restore `04_RFC/RFC_TEMPLATE.md` from the "
            "repository history or recreate it from the canonical template."
        ),
        supporting_evidence=(
            f"Automated structural scan of the repository on {today}. "
            "The repo-health bot checks: (1) internal Markdown link targets, "
            "(2) required files in each jurisdiction folder, "
            "(3) RFC template availability. "
            "These checks are inspired by copyleft link-checking tools (GPL v2 spirit) "
            "and adapted for the Mutua governance framework."
        ),
        extra_fields={
            "Detailed Issue List": issue_list,
        },
        rfc_dir=RFC_DIR,  # main-project RFC — goes to 04_RFC/, not a jurisdiction folder
    )

    labels = ["bot-alert", "repo-health", "structural-review"]
    ensure_github_labels(labels)
    create_github_issue(
        title=f"[BOT] Repository health issues detected ({len(issues)}) — {today}",
        body=(
            f"The `repo-health-bot` detected **{len(issues)} structural issue(s)**.\n\n"
            f"**RFC generated:** `{display_rel(rfc_path)}`\n\n"
            f"**Issues:**\n\n{issue_list}\n\n"
            "Please review the RFC and resolve each item listed above."
        ),
        labels=labels,
        findings=issues,
    )

    if os.getenv("GITHUB_TOKEN") or os.getenv("CI"):
        git_commit_and_push(
            [rfc_path],
            f"bot(repo-health): structural issues RFC [{today}]",
        )
    else:
        print(f"[REPO-HEALTH] Local run: RFC generated at {rfc_path}. Review and commit manually (no GITHUB_TOKEN/CI).")


# ---------------------------------------------------------------------------
# Check 1 — Broken internal Markdown links
# ---------------------------------------------------------------------------


def check_internal_links() -> list[str]:
    """Return a list of human-readable problem descriptions for broken links."""
    problems: list[str] = []
    md_files = _collect_markdown_files(JURISDICTIONS_DIR) + _collect_markdown_files(SPEC_ROOT)

    for md_file in md_files:
        file_problems = _check_file_links(md_file)
        problems.extend(file_problems)

    print(f"[{BOT_TYPE}] Link check: scanned {len(md_files)} files, "
          f"found {len(problems)} broken link(s).")
    return problems


def _collect_markdown_files(root: Path) -> list[Path]:
    files = []
    for f in sorted(root.rglob("*.md")):
        if any(part in _SKIP_PATH_PARTS for part in f.parts):
            continue
        files.append(f)
    return files


def _check_file_links(md_file: Path) -> list[str]:
    problems: list[str] = []
    try:
        text = md_file.read_text(encoding="utf-8")
    except OSError:
        return problems

    rel_file = display_rel(md_file)

    for match in _MD_LINK_RE.finditer(text):
        target = match.group(1).strip()

        # Skip external URLs, anchors-only, and mailto links
        if _is_external(target):
            continue

        # Strip fragment identifier
        target_path_str = target.split("#")[0].strip()
        if not target_path_str:
            continue  # anchor-only link — no file to check

        # Resolve relative to the file's directory
        resolved = (md_file.parent / target_path_str).resolve()

        if not resolved.exists():
            problems.append(
                f"Broken link in `{rel_file}`: `{target}` → target does not exist"
            )

    return problems


def _is_external(target: str) -> bool:
    """Return True if *target* is an external URL or mailto."""
    parsed = urlparse(target)
    return bool(parsed.scheme) and parsed.scheme in ("http", "https", "mailto", "ftp")


# ---------------------------------------------------------------------------
# Check 2 — Jurisdiction folder structure
# ---------------------------------------------------------------------------


def check_jurisdiction_structure() -> list[str]:
    """Check that every jurisdiction leaf folder has the required files and RFC/ dir."""
    problems: list[str] = []

    leaf_dirs = _find_jurisdiction_leaf_dirs()
    print(f"[{BOT_TYPE}] Structure check: found {len(leaf_dirs)} jurisdiction folder(s).")

    for jur_dir in leaf_dirs:
        rel_dir = display_rel(jur_dir)

        for required in REQUIRED_JURISDICTION_FILES:
            if not (jur_dir / required).exists():
                problems.append(
                    f"Missing required file `{required}` in jurisdiction folder `{rel_dir}/`"
                )

        rfc_dir = jur_dir / REQUIRED_RFC_SUBDIR
        if not rfc_dir.is_dir():
            problems.append(
                f"Missing `RFC/` subdirectory in jurisdiction folder `{rel_dir}/` "
                f"(jurisdiction-local RFCs must be stored there)"
            )

        ref_dir = jur_dir / "REF"
        for required_ref in REQUIRED_REF_FILES:
            if not (ref_dir / required_ref).exists():
                problems.append(
                    f"Missing `REF/{required_ref}` in jurisdiction folder `{rel_dir}/` "
                    "(copy `TEMPLATE/BLUEPRINT.json.template` and fill it in)"
                )

    return problems


def _find_jurisdiction_leaf_dirs() -> list[Path]:
    """Return jurisdiction leaf directories — those containing at least one *_BOT.md file."""
    leaf_dirs: list[Path] = []
    for bot_file in sorted(JURISDICTIONS_DIR.rglob("*_BOT.md")):
        jur_dir = bot_file.parent
        if jur_dir not in leaf_dirs:
            leaf_dirs.append(jur_dir)
    return leaf_dirs


# ---------------------------------------------------------------------------
# Check 3 — RFC template availability
# ---------------------------------------------------------------------------


def check_rfc_template() -> list[str]:
    """Verify that the main RFC_TEMPLATE.md exists in 04_RFC/."""
    rfc_template = RFC_DIR / "RFC_TEMPLATE.md"
    if not rfc_template.exists():
        return [
            f"Missing `{display_rel(rfc_template)}` — "
            "the RFC template is required for both main-project and jurisdiction RFCs"
        ]
    return []


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    run()
