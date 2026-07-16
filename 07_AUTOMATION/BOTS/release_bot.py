"""
release_bot.py — Monitors jurisdiction governance documents for changes and
automatically generates a minor-version release file in releases/.

Rules (per RELEASE_PROCESS.md §8 — Automated Releases):
- One jurisdiction = one set of release files, scoped by jurisdiction slug.
- Bot-generated releases are ALWAYS minor version bumps.
- Bot-generated releases are clearly identified as such in the release file.
- Major version promotion requires explicit human approval by the Lead
  Maintainer or the Maintainer responsible for the jurisdiction.

Usage:
    python release_bot.py

Environment variables:
    GITHUB_TOKEN   — required for gh CLI calls (issue creation)
"""

from __future__ import annotations

import hashlib
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from bot_utils import (
    JURISDICTIONS_DIR,
    SPEC_ROOT,
    OPS_ROOT,

    REPO_ROOT,
    display_rel,
    create_github_issue,
    discover_bot_files,
    ensure_github_labels,
    git_commit_and_push,
    load_state,
    parse_frontmatter,
    save_state,
)

BOT_TYPE = "RELEASE"
RELEASES_DIR = JURISDICTIONS_DIR / "releases"
CORE_DIR = SPEC_ROOT / "00_CORE"
GOVERNANCE_DIR = SPEC_ROOT / "01_GOVERNANCE"

# Pattern: v{MAJOR}.{MINOR}-{QUALIFIER}_{SCOPE}.md
_VERSION_RE = re.compile(
    r"^v(\d+)\.(\d+)-([a-z]+)_([A-Z]{2}-[A-Z]{2,})\.md$", re.IGNORECASE
)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def run() -> None:
    bot_files = discover_bot_files(BOT_TYPE)
    if not bot_files:
        print(f"[{BOT_TYPE}] No RELEASE_BOT.md files found. Nothing to do.")
        return

    print(f"[{BOT_TYPE}] Discovered {len(bot_files)} jurisdiction(s):")
    for bf in bot_files:
        print(f"  {display_rel(bf)}")

    all_changed: list[Path] = []

    for bot_file in bot_files:
        new_files = process_jurisdiction(bot_file)
        all_changed.extend(new_files)

    if all_changed:
        git_commit_and_push(
            all_changed,
            f"bot(release): auto minor release [{date.today()}]",
        )
    else:
        print(f"[{BOT_TYPE}] No governance changes detected across all jurisdictions.")


# ---------------------------------------------------------------------------
# Per-jurisdiction processing
# ---------------------------------------------------------------------------


def process_jurisdiction(bot_file: Path) -> list[Path]:
    """Process one RELEASE_BOT.md. Returns list of new/changed paths to commit."""
    fm = parse_frontmatter(bot_file)
    jurisdiction = fm.get("jurisdiction", "UNKNOWN")
    scope = fm.get("scope", jurisdiction.replace("/", "-"))
    maintainer = fm.get("maintainer", "Lead Maintainer")
    language = fm.get("language", "en")
    qualifier = fm.get("qualifier", "beta")

    jur_path = bot_file.parent
    print(f"\n[{BOT_TYPE}] Processing {jurisdiction} (scope: {scope})")

    # Compute current hash of governance documents
    current_hash = _hash_governance_docs(jur_path)
    state = load_state(bot_file, BOT_TYPE)
    last_hash = state.get("governance_hash", "")
    today = date.today().isoformat()

    if not last_hash:
        # First run — no baseline exists yet.  Record the current governance hash
        # so that future runs can detect REAL changes, but do NOT generate a
        # release.  The initial baseline release was created manually (e.g.
        # v1.0-beta_CA-QC.md); a bot-generated release is only warranted when
        # governance content actually changes after this baseline is set.
        print(
            f"  [INIT] First run for {jurisdiction}: recording baseline hash. "
            "No release generated."
        )
        current_version = _get_latest_version(scope)
        state["governance_hash"] = current_hash
        state["last_release_date"] = today
        if current_version:
            state["last_release"] = _format_version(current_version)
        save_state(bot_file, BOT_TYPE, state)
        return [bot_file.parent / ".bot_state"]

    if current_hash == last_hash:
        print(f"  [OK] No governance changes detected for {jurisdiction}.")
        return []

    print(f"  [CHANGE] Governance documents changed for {jurisdiction}.")

    # Determine next version
    current_version = _get_latest_version(scope)
    next_version = _bump_minor(current_version, qualifier)
    version_str = _format_version(next_version)

    print(f"  [VERSION] {_format_version(current_version) if current_version else '(none)'} → {version_str}")

    # Generate the release file
    release_path = _generate_release_file(
        jurisdiction=jurisdiction,
        scope=scope,
        version=next_version,
        maintainer=maintainer,
        language=language,
        jur_path=jur_path,
        today=today,
    )

    # Create GitHub issue for human review
    _create_review_issue(
        jurisdiction=jurisdiction,
        scope=scope,
        version_str=version_str,
        maintainer=maintainer,
        release_path=release_path,
    )

    # Persist state
    state["governance_hash"] = current_hash
    state["last_release"] = version_str
    state["last_release_date"] = today
    save_state(bot_file, BOT_TYPE, state)

    return [release_path, bot_file.parent / ".bot_state"]


# ---------------------------------------------------------------------------
# Hashing
# ---------------------------------------------------------------------------


def _hash_governance_docs(jur_path: Path) -> str:
    """Stable hash of all governance Markdown files in the jurisdiction folder.

    Excludes:
    - *_BOT.md files (bot configuration — metadata only, not governance content)
    - .bot_state/ directory (runtime state)
    - RFC/ subdirectory (bot-generated jurisdiction RFCs — not governance content)
    """
    hasher = hashlib.sha256()
    for f in sorted(jur_path.rglob("*.md")):
        if ".bot_state" in f.parts:
            continue
        if f.name.endswith("_BOT.md"):
            continue
        # Skip jurisdiction-local RFC folder — bot outputs should not trigger releases
        if "RFC" in f.relative_to(jur_path).parts:
            continue
        rel_path = f.relative_to(jur_path).as_posix()
        hasher.update(rel_path.encode("utf-8"))
        hasher.update(f.read_bytes())
    return hasher.hexdigest()


# ---------------------------------------------------------------------------
# Versioning
# ---------------------------------------------------------------------------


def _get_latest_version(scope: str) -> tuple[int, int, str] | None:
    """Find the highest existing version for *scope* in releases/."""
    best: tuple[int, int, str] | None = None
    if not RELEASES_DIR.exists():
        return None
    for f in RELEASES_DIR.iterdir():
        m = _VERSION_RE.match(f.name)
        if not m:
            continue
        file_scope = m.group(4).upper()
        if file_scope != scope.upper():
            continue
        major, minor, qual = int(m.group(1)), int(m.group(2)), m.group(3)
        if best is None or (major, minor) > (best[0], best[1]):
            best = (major, minor, qual)
    return best


def _bump_minor(
    current: tuple[int, int, str] | None, default_qualifier: str
) -> tuple[int, int, str]:
    """Return the next minor version tuple."""
    if current is None:
        # No previous release found for this scope — create the initial
        # baseline release at v1.0 rather than skipping directly to v1.1.
        return (1, 0, default_qualifier)
    major, minor, qualifier = current
    return (major, minor + 1, qualifier)


def _format_version(v: tuple[int, int, str] | None) -> str:
    if v is None:
        return "(none)"
    return f"v{v[0]}.{v[1]}-{v[2]}"


# ---------------------------------------------------------------------------
# Release file generation
# ---------------------------------------------------------------------------


def _generate_release_file(
    jurisdiction: str,
    scope: str,
    version: tuple[int, int, str],
    maintainer: str,
    language: str,
    jur_path: Path,
    today: str,
) -> Path:
    """Render and write the release Markdown file. Returns its Path."""
    version_str = f"{_format_version(version)}_{scope}"
    filename = f"{version_str}.md"
    release_path = RELEASES_DIR / filename

    RELEASES_DIR.mkdir(parents=True, exist_ok=True)

    jur_docs = _list_governance_docs(jur_path)
    core_docs = _list_docs(CORE_DIR)
    gov_docs = _list_docs(GOVERNANCE_DIR)

    is_french = language.lower() in ("fr", "french", "français")
    jur_rfc_path = f"{jurisdiction}/RFC"
    content = (
        _render_fr(version_str, scope, version, maintainer, jurisdiction, jur_docs, core_docs, gov_docs, today, jur_rfc_path)
        if is_french
        else _render_en(version_str, scope, version, maintainer, jurisdiction, jur_docs, core_docs, gov_docs, today, jur_rfc_path)
    )

    release_path.write_text(content, encoding="utf-8")
    print(f"  [RELEASE] Generated {display_rel(release_path)}")
    return release_path


def _list_governance_docs(jur_path: Path) -> list[Path]:
    """Return sorted governance Markdown files (excluding _BOT.md, .bot_state, and RFC/)."""
    return [
        f for f in sorted(jur_path.glob("*.md"))
        if not f.name.endswith("_BOT.md")
    ]


def _list_docs(directory: Path) -> list[Path]:
    """Return sorted Markdown files in *directory*."""
    if not directory.exists():
        return []
    return sorted(directory.glob("*.md"))


def _doc_row(f: Path) -> str:
    rel = display_rel(f)
    return f"| [`{rel}`](../{rel}) | — | — |"


def _inventory_table(files: list[Path], language: str = "fr") -> str:
    no_docs = "*(aucun document)*" if language == "fr" else "*(no documents)*"
    header = "| Fichier | Version | Statut |" if language == "fr" else "| File | Version | Status |"
    if not files:
        return no_docs
    rows = "\n".join(_doc_row(f) for f in files)
    return f"{header}\n|---|---|---|\n{rows}"


def _inventory_table_en(files: list[Path]) -> str:
    return _inventory_table(files, language="en")


def _render_fr(
    version_str: str,
    scope: str,
    version: tuple[int, int, str],
    maintainer: str,
    jurisdiction: str,
    jur_docs: list[Path],
    core_docs: list[Path],
    gov_docs: list[Path],
    today: str,
    jur_rfc_path: str,
) -> str:
    major, minor, qualifier = version
    return f"""\
# Mutua — {version_str}

**Version :** {version_str}
**Date de publication :** {today}
**Périmètre :** Module juridictionnel {scope} + Noyau universel
**Statut :** Générée par bot (mineure) — En attente de validation humaine pour promotion majeure
**Généré par :** release-bot (automatisé)
**Mainteneur :** {maintainer}
**Licence :** [Mutua licensing](../LICENSE.md)

> **⚠ Publication générée automatiquement.**
> Ce fichier de publication a été créé par le `release-bot` après détection de
> modifications dans le dossier de juridiction `{jurisdiction}`.
> Un **incrément de version mineure** a été appliqué automatiquement.
> La **promotion en version majeure** requiert une révision explicite et
> l'approbation du Mainteneur principal ou du Mainteneur responsable de cette
> juridiction. Consulter l'issue GitHub associée pour le suivi.

---

## 1. Présentation

Cette publication mineure automatisée couvre le module juridictionnel **{scope}**,
générée à la suite de modifications détectées dans les documents de gouvernance
de la juridiction.

Vérifier les RFC et les issues GitHub associées dans `{jur_rfc_path}/` pour le détail
des changements ayant déclenché cette publication.

---

## 2. Inventaire des documents

### 2.1 Noyau universel (CORE)

{_inventory_table(core_docs)}

### 2.2 Gouvernance

{_inventory_table(gov_docs)}

### 2.3 Module juridictionnel {scope}

{_inventory_table(jur_docs)}

---

## 3. Limitations connues

Consulter la publication précédente de ce périmètre pour la liste complète
des points ouverts. Les RFC et issues générées par les bots de concordance et
de conformité linguistique détaillent les changements spécifiques.

---

## 4. Instructions d'adoption

Consulter la publication stable précédente pour les instructions d'adoption
complètes. Cette publication mineure reflète des mises à jour de références
légales ou de données de conformité. Les adoptants sont invités à consulter
les RFC et issues associées avant d'appliquer les changements.

---

## 5. Historique des changements

**{version_str} ({today}) — Publication mineure automatisée**

- Incrément de version mineure déclenché par des modifications détectées dans
  `{jurisdiction}/`.
- Consulter les RFC dans `{jur_rfc_path}/` et les issues GitHub pour les changements
  spécifiques.

---

## 6. Avertissement légal

Les documents inclus dans cette version sont fournis **à titre informatif
uniquement**. Ils ne constituent pas un avis juridique.

*(Réf. : [LICENSE.md](../LICENSE.md), Sections 7, 8 et 9)*

---

## 7. Attribution

> *« Basé sur Mutua — Sous licence Mutua licensing — {maintainer} »*

*(Réf. : [LICENSE.md](../LICENSE.md), Section 3.1)*

---

*Ce document fait partie de la version {version_str} de Mutua.
Maintenu sous le régime de licences Mutua ([LICENSING.md](https://github.com/azdak919/mutua/blob/main/LICENSING.md)).*
"""


def _render_en(
    version_str: str,
    scope: str,
    version: tuple[int, int, str],
    maintainer: str,
    jurisdiction: str,
    jur_docs: list[Path],
    core_docs: list[Path],
    gov_docs: list[Path],
    today: str,
    jur_rfc_path: str,
) -> str:
    major, minor, qualifier = version
    return f"""\
# Mutua — {version_str}

**Version:** {version_str}
**Date:** {today}
**Scope:** {scope} Jurisdiction Module + Universal Core
**Status:** Bot-Generated (Minor) — Pending Human Review for Major Promotion
**Generated by:** release-bot (automated)
**Maintainer:** {maintainer}
**License:** [Mutua licensing](../LICENSE.md)

> **⚠ Automated release.**
> This release file was created by `release-bot` after detecting changes in
> the `{jurisdiction}` jurisdiction folder. A **minor version bump** has been
> applied automatically. **Major version promotion** requires explicit review
> and approval by the Lead Maintainer or the Maintainer responsible for this
> jurisdiction. See the associated GitHub issue for tracking.

---

## 1. Overview

This automated minor release covers the **{scope}** jurisdiction module,
generated following detected updates to governance documents.

Review the RFCs and GitHub issues in `{jur_rfc_path}/` for details on the changes
that triggered this release.

---

## 2. Document Inventory

### 2.1 Universal Core

{_inventory_table_en(core_docs)}

### 2.2 Governance

{_inventory_table_en(gov_docs)}

### 2.3 {scope} Jurisdiction Module

{_inventory_table_en(jur_docs)}

---

## 3. Known Limitations

Refer to the previous release in this scope for the full list of open items.
Review the RFC(s) and GitHub issue(s) generated by the concordance and
language-compliance bots for details on what triggered this release.

---

## 4. Adoption Instructions

See the previous stable release for full adoption instructions. This minor
release reflects updated legal references or compliance data. Adopters should
review the associated RFC(s) and GitHub issue(s) before applying changes.

---

## 5. Changelog

**{version_str} ({today}) — Bot-generated minor release**

- Minor version bump triggered by changes detected in
  `{jurisdiction}/`.
- Review RFC(s) in `{jur_rfc_path}/` and GitHub issue(s) for specific changes.

---

## 6. Legal Disclaimer

The documents included in this release are provided for informational
purposes only. They do not constitute legal advice.

*(Ref.: [LICENSE.md](../LICENSE.md), Sections 7, 8 and 9)*

---

## 7. Attribution

> *"Based on Mutua — Licensed under Mutua licensing — {maintainer}"*

*(Ref.: [LICENSE.md](../LICENSE.md), Section 3.1)*

---

*This document is part of Mutua {version_str}. Governed under [Mutua licensing](../LICENSE.md).*
"""


# ---------------------------------------------------------------------------
# GitHub issue
# ---------------------------------------------------------------------------


def _create_review_issue(
    jurisdiction: str,
    scope: str,
    version_str: str,
    maintainer: str,
    release_path: Path,
) -> None:
    jur_rfc_path = f"{jurisdiction}/RFC"
    labels = ["release-candidate", f"jurisdiction:{jurisdiction}", "human-review-required"]
    ensure_github_labels(labels)
    create_github_issue(
        title=f"[BOT] Auto-release {version_str} — human review required",
        body=(
            f"The release bot has automatically generated a **minor release** for "
            f"the **{jurisdiction}** jurisdiction:\n\n"
            f"- **Release file:** `{display_rel(release_path)}`\n"
            f"- **Version:** `{version_str}`\n"
            f"- **Scope:** {scope}\n\n"
            "## Review checklist\n\n"
            "- [ ] Verify that the governance documents changed as expected.\n"
            f"- [ ] Review any associated RFC(s) in `{jur_rfc_path}/`.\n"
            "- [ ] Confirm that the minor version increment is appropriate.\n\n"
            "## Major version promotion\n\n"
            f"If this release warrants a **major version increment**, the "
            f"Lead Maintainer or **{maintainer}** (Maintainer responsible for "
            f"{jurisdiction}) must:\n\n"
            "1. Review and approve this release via the RFC process "
            "([DECISION_PROCESS.md](/blob/main/mutua-spec 01_GOVERNANCE/DECISION_PROCESS.md)).\n"
            "2. Create a new release file manually following "
            "[RELEASE_PROCESS.md](/blob/main/releases/RELEASE_PROCESS.md) with the "
            "incremented major version.\n"
            "3. Close this issue with an approval comment.\n\n"
            "> **This issue was opened automatically by `release-bot`. "
            "No action is required if the minor release is sufficient.**"
        ),
        labels=labels,
    )


if __name__ == "__main__":
    run()
