"""
concordance_bot.py — Monitors cooperative/corporate law changes for every
jurisdiction that has a CONCORDANCE_BOT.md file under MUTUA_JURISDICTIONS_ROOT/.

Focus-group rule (2026-07-23, + client type; policy 2026-09-07):
  - `last_attempt` = bot re-fetched the source (machine).
  - `last_verified` advances when mapped articles are confirmed — never on a mere
    re-fetch or hash drift. No obligatory human/legal review gate on the bot.
  - User Mutua verifies the governance/constitution document.
  - No-change runs must not open PRs or bump verification dates.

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
    display_rel,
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
        print(f"  {display_rel(bf)}")

    changed_paths: list[Path] = []

    for bot_file in bot_files:
        process_jurisdiction(bot_file, changed_paths)

    if changed_paths:
        # Deduplicate while preserving order
        unique: list[Path] = []
        seen: set[str] = set()
        for p in changed_paths:
            key = str(p.resolve())
            if key not in seen:
                seen.add(key)
                unique.append(p)
        git_commit_and_push(
            unique,
            f"bot({BOT_TYPE.lower()}): source drift / baseline [{date.today()}]",
        )
    else:
        print(f"[{BOT_TYPE}] No trunk-worthy changes across all jurisdictions.")


def process_jurisdiction(bot_file: Path, changed_paths: list[Path]) -> None:
    """Process one CONCORDANCE_BOT.md. Appends paths only when trunk must change."""
    fm = parse_frontmatter(bot_file)
    jurisdiction = fm.get("jurisdiction", "UNKNOWN")
    source_url = normalize_source_url(fm.get("source_url", ""))
    law = fm.get("law", "")
    law_version = fm.get("law_version", "")

    print(f"\n[{BOT_TYPE}] Processing {jurisdiction} — {law}")

    if not source_url:
        print(f"  [WARN] No valid source_url in {bot_file}. Skipping.")
        return

    page_text = fetch_page_text(source_url)
    today = date.today().isoformat()
    state = load_state(bot_file, BOT_TYPE)

    if not page_text:
        # Machine attempt only — never claim human verification on fetch failure.
        prev_err = state.get("fetch_error")
        state["last_attempt"] = today
        state["fetch_error"] = "fetch_failed"
        state["source_url"] = source_url
        if prev_err != "fetch_failed":
            print(f"  [WARN] Could not fetch {source_url}. Recording new fetch failure.")
            save_state(bot_file, BOT_TYPE, state)
            changed_paths.append(_state_file(bot_file))
        else:
            print(f"  [WARN] Could not fetch {source_url} (already flagged; no PR noise).")
        return

    new_hash = content_hash(page_text)
    old_hash = state.get("content_hash", "")
    old_algo = int(state.get("hash_algo_version") or 1)

    if new_hash == old_hash and old_hash:
        # Re-fetch OK, no drift — silent. Do not bump last_verified or open a PR.
        print(f"  [OK] No change for {jurisdiction} (last_attempt not written to trunk).")
        return

    # First hash, or hash algorithm migration — silent rebaseline (no RFC flood)
    if not old_hash or old_algo < CONTENT_HASH_ALGO_VERSION:
        reason = "first hash" if not old_hash else f"hash algo v{old_algo}→v{CONTENT_HASH_ALGO_VERSION}"
        print(f"  [INIT] Baseline for {jurisdiction} ({reason}) — no RFC.")
        state["content_hash"] = new_hash
        state["hash_algo_version"] = CONTENT_HASH_ALGO_VERSION
        state["last_attempt"] = today
        # Baseline may seed last_verified only when absent (first contact).
        if not state.get("last_verified"):
            state["last_verified"] = today
            update_bot_file(bot_file, today, law_version)
            changed_paths.append(bot_file)
        state["law_version"] = law_version
        state["source_url"] = source_url
        state.pop("fetch_error", None)
        save_state(bot_file, BOT_TYPE, state)
        changed_paths.append(_state_file(bot_file))
        return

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
            "mechanisms are affected.\n\n"
            "**Note:** the bot does **not** advance `last_verified` on hash drift alone "
            "(focus-group 2026-07-23). Confirm mapped articles before bumping it; "
            "no obligatory legal-review gate."
        ),
        proposed_solution=(
            f"1. Fetch and review the updated text of **{law}** at {source_url}.\n"
            f"2. Compare each article referenced in `{display_rel(bot_file)}`.\n"
            "3. Update the CONCORDANCE registry rows where the legal text has changed.\n"
            "4. **Only then** update `law_version` and `last_verified` in the "
            "CONCORDANCE_BOT.md file (verification stamp).\n"
            "5. If mandatory provisions changed, update dependent governance documents.\n"
            "6. If this is only site chrome noise, keep the new hash baseline and close the RFC "
            "without advancing `last_verified`."
        ),
        supporting_evidence=(
            f"Stabilized content hash comparison of {source_url}. "
            f"Prior last_verified: {state.get('last_verified', 'unknown')}."
        ),
    )

    labels = ["bot-alert", f"jurisdiction:{jurisdiction}", "user-verification"]
    ensure_github_labels(labels)
    create_github_issue(
        title=f"[BOT] {BOT_TYPE} change detected — {jurisdiction} ({change_type})",
        body=(
            f"The concordance bot detected a change in the source law for **{jurisdiction}**.\n\n"
            f"- **Law:** {law}\n"
            f"- **Source:** {source_url}\n"
            f"- **Change type:** {change_type}\n"
            f"- **RFC generated:** `{display_rel(rfc_path)}`\n\n"
            "Please review the RFC and update the CONCORDANCE registry as needed.\n"
            "Do **not** treat bot run date as verification of the governance document — "
            "the Mutua user owns that check."
        ),
        labels=labels,
    )

    # Rebaseline hash so the factory does not re-open the same drift forever.
    # Keep previous last_verified — confirmation stamp, not a blocking gate.
    state["content_hash"] = new_hash
    state["hash_algo_version"] = CONTENT_HASH_ALGO_VERSION
    state["last_attempt"] = today
    state["pending_user_verification"] = True
    state.pop("pending_human_review", None)
    state["law_version"] = law_version
    state["source_url"] = source_url
    state.pop("fetch_error", None)
    save_state(bot_file, BOT_TYPE, state)

    changed_paths.append(rfc_path)
    changed_paths.append(_state_file(bot_file))


def _state_file(bot_file: Path) -> Path:
    return bot_file.parent / ".bot_state" / f"{BOT_TYPE.lower()}_state.json"


if __name__ == "__main__":
    run()
