"""
concordance_bot.py — Monitors cooperative/corporate law changes for every
jurisdiction that has a CONCORDANCE_BOT.md file under 03_JURISDICTIONS/.

Usage:
    python concordance_bot.py

Environment variables:
    GITHUB_TOKEN   — required for gh CLI calls (issue creation)
    GIT_AUTHOR_NAME / GIT_AUTHOR_EMAIL — set by the workflow
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

# Make bot_utils importable when running from any working directory
sys.path.insert(0, str(Path(__file__).parent))

from bot_utils import (
    REPO_ROOT,
    content_hash,
    create_github_issue,
    discover_bot_files,
    ensure_github_labels,
    fetch_page_text,
    generate_rfc,
    git_commit_and_push,
    jurisdiction_rfc_dir,
    load_state,
    parse_frontmatter,
    save_state,
    update_bot_file,
)

BOT_TYPE = "CONCORDANCE"


def run() -> None:
    bot_files = discover_bot_files(BOT_TYPE)
    if not bot_files:
        print(f"[{BOT_TYPE}] No CONCORDANCE_BOT.md files found. Nothing to do.")
        return

    print(f"[{BOT_TYPE}] Discovered {len(bot_files)} jurisdiction(s):")
    for bf in bot_files:
        print(f"  {bf.relative_to(REPO_ROOT)}")

    changed_paths: list[Path] = []

    for bot_file in bot_files:
        changed = process_jurisdiction(bot_file, changed_paths)
        if changed:
            changed_paths.append(bot_file)

    if changed_paths:
        git_commit_and_push(
            changed_paths,
            f"bot({BOT_TYPE.lower()}): update last_verified and state [{date.today()}]",
        )
    else:
        print(f"[{BOT_TYPE}] No changes detected across all jurisdictions.")


def process_jurisdiction(bot_file: Path, changed_paths: list[Path]) -> bool:
    """Process one CONCORDANCE_BOT.md. Returns True if a change was detected."""
    fm = parse_frontmatter(bot_file)
    jurisdiction = fm.get("jurisdiction", "UNKNOWN")
    source_url = fm.get("source_url", "")
    law = fm.get("law", "")
    law_version = fm.get("law_version", "")

    print(f"\n[{BOT_TYPE}] Processing {jurisdiction} — {law}")

    if not source_url:
        print(f"  [WARN] No source_url in {bot_file}. Skipping.")
        return False

    page_text = fetch_page_text(source_url)
    if not page_text:
        print(f"  [WARN] Could not fetch {source_url}. Skipping.")
        return False

    new_hash = content_hash(page_text)
    state = load_state(bot_file, BOT_TYPE)
    old_hash = state.get("content_hash", "")
    today = date.today().isoformat()

    if new_hash == old_hash:
        print(f"  [OK] No change detected for {jurisdiction}.")
        # Still update last_verified so the file reflects the check date
        update_bot_file(bot_file, today, law_version)
        state["last_verified"] = today
        save_state(bot_file, BOT_TYPE, state)
        return True  # commit the last_verified update

    print(f"  [CHANGE] Content hash changed for {jurisdiction}!")
    change_type = _infer_change_type(old_hash, new_hash, page_text)

    # Generate RFC
    rfc_path = generate_rfc(
        jurisdiction=jurisdiction,
        bot_type=BOT_TYPE,
        change_type=change_type,
        problem_statement=(
            f"The source law **{law}** ({jurisdiction}) appears to have changed.\n\n"
            f"- Source: {source_url}\n"
            f"- Previous hash: `{old_hash or 'none (first run)'}`\n"
            f"- New hash: `{new_hash}`\n"
            f"- Detected: {today}\n\n"
            "Review the CONCORDANCE registry entries to confirm whether any "
            "mapped articles, roles, processes, member categories, or economic "
            "mechanisms are affected."
        ),
        proposed_solution=(
            f"1. Fetch and review the updated text of **{law}** at {source_url}.\n"
            f"2. Compare each article referenced in `{bot_file.relative_to(REPO_ROOT)}`.\n"
            "3. Update the CONCORDANCE registry rows where the legal text has changed.\n"
            "4. Update `law_version` and `last_verified` in the CONCORDANCE_BOT.md file.\n"
            "5. If mandatory provisions changed, update dependent governance documents."
        ),
        supporting_evidence=(
            f"Automated hash comparison detected a difference in the page content of "
            f"{source_url} since the last verified snapshot ({state.get('last_verified', 'unknown')})."
        ),
    )

    # Create GitHub issue
    slug = jurisdiction.replace("/", "-")
    labels = ["bot-alert", f"jurisdiction:{jurisdiction}", "legal-review"]
    ensure_github_labels(labels)
    create_github_issue(
        title=f"[BOT] {BOT_TYPE} change detected — {jurisdiction} ({change_type})",
        body=(
            f"The concordance bot detected a change in the source law for **{jurisdiction}**.\n\n"
            f"- **Law:** {law}\n"
            f"- **Source:** {source_url}\n"
            f"- **Change type:** {change_type}\n"
            f"- **RFC generated:** `{rfc_path.relative_to(REPO_ROOT)}`\n\n"
            "Please review the RFC and update the CONCORDANCE registry as needed."
        ),
        labels=labels,
    )

    # Update state
    state["content_hash"] = new_hash
    state["last_verified"] = today
    state["law_version"] = law_version
    save_state(bot_file, BOT_TYPE, state)
    update_bot_file(bot_file, today, law_version)

    changed_paths.append(rfc_path)
    return True


def _infer_change_type(old_hash: str, new_hash: str, page_text: str) -> str:
    """Heuristic: classify the change type from page content keywords."""
    text_lower = page_text.lower()
    if not old_hash:
        return "initial_scan"
    if any(w in text_lower for w in ["abrogé", "abrogée", "repealed", "abrogado"]):
        return "repeal"
    if any(w in text_lower for w in ["nouveau", "new", "added", "ajouté", "nuevo"]):
        return "new_provision"
    return "amendment"


if __name__ == "__main__":
    run()
