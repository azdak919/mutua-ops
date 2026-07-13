"""
language_compliance_bot.py — Monitors language law changes for every
jurisdiction that has a LANGUAGE_COMPLIANCE_BOT.md file under 03_JURISDICTIONS/.

Also supports an org_size threshold review: when invoked with --org-size N,
it checks all jurisdictions' francisation/threshold obligations and creates
issues where thresholds are crossed.

Usage:
    python language_compliance_bot.py
    python language_compliance_bot.py --org-size 30
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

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
    load_state,
    normalize_source_url,
    parse_frontmatter,
    save_state,
    update_bot_file,
)

BOT_TYPE = "LANGUAGE_COMPLIANCE"


def run(org_size: int | None = None) -> None:
    bot_files = discover_bot_files(BOT_TYPE)
    if not bot_files:
        print(f"[{BOT_TYPE}] No LANGUAGE_COMPLIANCE_BOT.md files found. Nothing to do.")
        return

    print(f"[{BOT_TYPE}] Discovered {len(bot_files)} jurisdiction(s):")
    for bf in bot_files:
        print(f"  {bf.relative_to(REPO_ROOT)}")

    changed_paths: list[Path] = []

    for bot_file in bot_files:
        changed = process_jurisdiction(bot_file, changed_paths)
        if changed:
            changed_paths.append(bot_file)

        if org_size is not None:
            check_thresholds(bot_file, org_size)

    if changed_paths:
        git_commit_and_push(
            changed_paths,
            f"bot({BOT_TYPE.lower()}): update last_verified and state [{date.today()}]",
        )
    else:
        print(f"[{BOT_TYPE}] No law changes detected across all jurisdictions.")


def process_jurisdiction(bot_file: Path, changed_paths: list[Path]) -> bool:
    """Process one LANGUAGE_COMPLIANCE_BOT.md. Returns True if files were updated."""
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
        changed_paths.append(
            bot_file.parent / ".bot_state" / f"{BOT_TYPE.lower()}_state.json"
        )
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

    if not old_hash or old_algo < CONTENT_HASH_ALGO_VERSION:
        reason = "first hash" if not old_hash else f"hash algo v{old_algo}→v{CONTENT_HASH_ALGO_VERSION}"
        _write_ok_state(f"  [INIT] Baseline for {jurisdiction} ({reason}) — no RFC.")
        return True

    print(f"  [CHANGE] Language law content changed for {jurisdiction}!")

    affected_ids = _extract_obligation_ids(bot_file, jurisdiction)

    rfc_path = generate_rfc(
        jurisdiction=jurisdiction,
        bot_type="LANGUAGE",
        change_type="amendment",
        problem_statement=(
            f"The language law **{law}** ({jurisdiction}) appears to have changed.\n\n"
            f"- Source: {source_url}\n"
            f"- Previous hash: `{old_hash}`\n"
            f"- New hash: `{new_hash}`\n"
            f"- Detected: {today}\n\n"
            "Review all obligation registry entries to confirm whether any "
            "obligations have been added, amended, or repealed."
        ),
        proposed_solution=(
            f"1. Fetch and review the updated text of **{law}** at {source_url}.\n"
            f"2. Compare each obligation in `{bot_file.relative_to(REPO_ROOT)}`.\n"
            "3. Update `status`, `obligation`, and `notes` fields for affected rows.\n"
            "4. Update `law_version` and `last_verified` in the LANGUAGE_COMPLIANCE_BOT.md file.\n"
            "5. Communicate any new obligations to members and Domain Maintainer (Legal).\n"
            "6. If this is only site chrome noise, re-baseline the hash and close the RFC."
        ),
        supporting_evidence=(
            f"Stabilized content hash comparison of {source_url} since "
            f"{state.get('last_verified', 'unknown')}."
        ),
        extra_fields={
            "Affected Obligation IDs (preliminary)": (
                "\n".join(f"- {oid}" for oid in affected_ids)
                if affected_ids
                else "*(to be determined after manual review)*"
            )
        },
    )

    labels = ["bot-alert", f"jurisdiction:{jurisdiction}", "language-review"]
    ensure_github_labels(labels)
    create_github_issue(
        title=f"[BOT] Language law change detected — {jurisdiction}",
        body=(
            f"The language compliance bot detected a change in **{law}** for **{jurisdiction}**.\n\n"
            f"- **Source:** {source_url}\n"
            f"- **RFC generated:** `{rfc_path.relative_to(REPO_ROOT)}`\n\n"
            "Please review the RFC and update the obligation registry as needed."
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


def check_thresholds(bot_file: Path, org_size: int) -> None:
    """For a given bot_file, check if org_size crosses any threshold obligations
    and create GitHub issues for each newly-crossed threshold."""
    fm = parse_frontmatter(bot_file)
    jurisdiction = fm.get("jurisdiction", "UNKNOWN")
    law = fm.get("law", "")

    thresholds = _parse_thresholds(bot_file)
    if not thresholds:
        return

    state = load_state(bot_file, BOT_TYPE)
    notified: set[str] = set(state.get("threshold_notified", []))
    newly_notified: list[str] = []

    for entry in thresholds:
        threshold = entry["threshold"]
        if threshold == 0 or org_size < threshold:
            continue
        obl_id = entry["id"]
        if obl_id in notified:
            continue

        print(f"  [THRESHOLD] {jurisdiction}: org_size={org_size} >= threshold={threshold} — {obl_id}")
        labels = ["bot-alert", f"jurisdiction:{jurisdiction}", "size-review"]
        ensure_github_labels(labels)
        create_github_issue(
            title=f"[BOT] Threshold crossed — {obl_id} ({jurisdiction})",
            body=(
                f"Organization size **{org_size}** has crossed the threshold of "
                f"**{threshold}** for obligation `{obl_id}` under **{law}** ({jurisdiction}).\n\n"
                f"**Obligation:** {entry.get('obligation', '')}\n\n"
                f"**COOP-OS impact:** {entry.get('coop_os_impact', '')}\n\n"
                "Please review and update the obligation status in "
                f"`{bot_file.relative_to(REPO_ROOT)}`."
            ),
            labels=labels,
        )
        newly_notified.append(obl_id)

    if newly_notified:
        state.setdefault("threshold_notified", [])
        state["threshold_notified"] = list(notified | set(newly_notified))
        save_state(bot_file, BOT_TYPE, state)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_OBL_ID_RE = re.compile(r"\|\s*(OBL-[A-Z0-9/-]+-LNG-\d+)\s*\|")


def _extract_obligation_ids(bot_file: Path, jurisdiction: str) -> list[str]:
    text = bot_file.read_text(encoding="utf-8")
    return _OBL_ID_RE.findall(text)


_TABLE_ROW_RE = re.compile(
    r"\|\s*(OBL-[A-Z0-9/-]+-LNG-\d+)\s*\|[^|]*\|[^|]*\|"
    r"\s*(\d+)\s*\|([^|]*)\|([^|]*)\|"
)


def _parse_thresholds(bot_file: Path) -> list[dict]:
    """Extract rows that have a non-zero threshold from the obligation registry."""
    text = bot_file.read_text(encoding="utf-8")
    results = []
    for line in text.splitlines():
        m = _TABLE_ROW_RE.match(line.strip())
        if m:
            obl_id, threshold_str, obligation, coop_os_impact = m.groups()
            threshold = int(threshold_str)
            if threshold > 0:
                results.append(
                    {
                        "id": obl_id,
                        "threshold": threshold,
                        "obligation": obligation.strip(),
                        "coop_os_impact": coop_os_impact.strip(),
                    }
                )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="COOP-OS language compliance bot")
    parser.add_argument(
        "--org-size",
        type=int,
        default=None,
        metavar="N",
        help="Current organization size (number of workers/members). "
             "Triggers threshold review across all jurisdictions.",
    )
    args = parser.parse_args()
    run(org_size=args.org_size)
