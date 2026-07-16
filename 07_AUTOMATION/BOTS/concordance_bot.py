"""
concordance_bot.py — Monitors cooperative/corporate law changes for every
jurisdiction that has a CONCORDANCE_BOT.md file under MUTUA_JURISDICTIONS_ROOT/.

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
    CONTENT_HASH_ALGO_VERSION,
    infer_law_change_type,
    load_state,
    normalize_source_url,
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
    """Process one CONCORDANCE_BOT.md. Returns True if files were updated."""
    fm = parse_frontmatter(bot_file)
    jurisdiction = fm.get("jurisdiction", "UNKNOWN")
    source_url = normalize_source_url(fm.get("source_url", ""))
    law = fm.get("law", "")
    law_version = fm.get("law_version", "")

    print(f"\n[{BOT_TYPE}] Processing {jurisdiction} — {law}")

    if not source_url:
        print(f"  [WARN] No valid source_url in {bot_file}. Skipping.")
        return False

    page_text = fetch_page_text(source_url)
    today = date.today().isoformat()
    state = load_state(bot_file, BOT_TYPE)

    if not page_text:
        print(f"  [WARN] Could not fetch {source_url}. Recording fetch failure state.")
        state["last_attempt"] = today
        state["last_verified"] = state.get("last_verified") or today
        state["fetch_error"] = "fetch_failed"
        state["source_url"] = source_url
        save_state(bot_file, BOT_TYPE, state)
        changed_paths.append(_state_file(bot_file))
        return True

    new_hash = content_hash(page_text)
    old_hash = state.get("content_hash", "")
    old_algo = int(state.get("hash_algo_version") or 1)

    def _write_ok_state(msg: str) -> None:
        print(msg)
        update_bot_file(bot_file, today, law_version)
        state["content_hash"] = new_hash
        state["hash_algo_version"] = CONTENT_HASH_ALGO_VERSION
        state["last_verified"] = today
        state["last_attempt"] = today
        state["law_version"] = law_version
        state["source_url"] = source_url
        state.pop("fetch_error", None)
        save_state(bot_file, BOT_TYPE, state)

    if new_hash == old_hash:
        _write_ok_state(f"  [OK] No change detected for {jurisdiction}.")
        return True

    # First hash, or hash algorithm migration — silent rebaseline (no RFC flood)
    if not old_hash or old_algo < CONTENT_HASH_ALGO_VERSION:
        reason = "first hash" if not old_hash else f"hash algo v{old_algo}→v{CONTENT_HASH_ALGO_VERSION}"
        _write_ok_state(f"  [INIT] Baseline for {jurisdiction} ({reason}) — no RFC.")
        return True

    print(f"  [CHANGE] Content hash changed for {jurisdiction}!")
    change_type = infer_law_change_type(old_hash, new_hash, page_text)

    rfc_path = generate_rfc(
        jurisdiction=jurisdiction,
        bot_type=BOT_TYPE,
        change_type=change_type,
        problem_statement=(
            f"The source law **{law}** ({jurisdiction}) appears to have changed.\n\n"
            f"- Source: {source_url}\n"
            f"- Previous hash: `{old_hash}`\n"
            f"- New hash: `{new_hash}`\n"
            f"- Detected: {today}\n"
            f"- Inferred type: `{change_type}` "
            f"(heuristic — confirm manually; pages often mention historical repeals)\n\n"
            "Review the CONCORDANCE registry entries to confirm whether any "
            "mapped articles, roles, processes, member categories, or economic "
            "mechanisms are affected."
        ),
        proposed_solution=(
            f"1. Fetch and review the updated text of **{law}** at {source_url}.\n"
            f"2. Compare each article referenced in `{bot_file.relative_to(REPO_ROOT)}`.\n"
            "3. Update the CONCORDANCE registry rows where the legal text has changed.\n"
            "4. Update `law_version` and `last_verified` in the CONCORDANCE_BOT.md file.\n"
            "5. If mandatory provisions changed, update dependent governance documents.\n"
            "6. If this is only site chrome noise, update the hash baseline and close the RFC."
        ),
        supporting_evidence=(
            f"Stabilized content hash comparison of {source_url} since "
            f"{state.get('last_verified', 'unknown')}."
        ),
    )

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

    state["content_hash"] = new_hash
    state["hash_algo_version"] = CONTENT_HASH_ALGO_VERSION
    state["last_verified"] = today
    state["last_attempt"] = today
    state["law_version"] = law_version
    state["source_url"] = source_url
    state.pop("fetch_error", None)
    save_state(bot_file, BOT_TYPE, state)
    update_bot_file(bot_file, today, law_version)

    changed_paths.append(rfc_path)
    return True


def _state_file(bot_file: Path) -> Path:
    return bot_file.parent / ".bot_state" / f"{BOT_TYPE.lower()}_state.json"


if __name__ == "__main__":
    run()
