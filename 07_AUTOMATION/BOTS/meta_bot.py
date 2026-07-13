"""
meta_bot.py — Watches the watchers (Quis custodiet ipsos custodes?).

Monitors the operational health of all jurisdiction bots in the COOP-OS
repository. This is the audit layer that ensures the monitoring layer
itself remains functional.

Checks performed:
1. Stale state     — bot state last_verified is older than MAX_STALE_DAYS.
2. Never-run       — a *_BOT.md exists but no state file has ever been written.
3. Missing REF/    — jurisdiction folder has no REF/BLUEPRINT.json.
4. Invalid JSON    — a .bot_state/*.json file exists but is not valid JSON.

When issues are found, generates a main-project RFC in 04_RFC/ and opens a
GitHub issue tagged `bot-health`.

Usage:
    python meta_bot.py [--max-stale-days N]

Environment variables:
    GITHUB_TOKEN — required for gh CLI calls (issue creation)
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from bot_utils import (
    JURISDICTIONS_DIR,
    REPO_ROOT,
    RFC_DIR,
    create_github_issue,
    discover_bot_files,
    ensure_github_labels,
    generate_rfc,
    git_commit_and_push,
    load_state,
    parse_frontmatter,
)

BOT_TYPE = "META"
DEFAULT_MAX_STALE_DAYS = 14

# All bot types that write state files (used to check never-run)
_MONITORED_BOT_TYPES = ["CONCORDANCE", "LANGUAGE_COMPLIANCE", "RELEASE"]

# Intent propagation uses a global state file under 07_AUTOMATION/.bot_state/
_INTENT_STATE = (
    Path(__file__).resolve().parents[1] / ".bot_state" / "intent_propagation_state.json"
)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def run(max_stale_days: int = DEFAULT_MAX_STALE_DAYS) -> None:
    today = date.today()
    print(f"[{BOT_TYPE}] Running meta health check — max_stale_days={max_stale_days}")

    issues: list[str] = []

    issues.extend(_check_stale_and_never_run(today, max_stale_days))
    issues.extend(_check_ref_blueprints())
    issues.extend(_check_invalid_state_json())
    issues.extend(_check_intent_propagation(today, max_stale_days))

    if not issues:
        print(f"[{BOT_TYPE}] All bots healthy. No issues detected.")
        return

    print(f"\n[{BOT_TYPE}] {len(issues)} issue(s) found:")
    for i, issue in enumerate(issues, 1):
        print(f"  {i}. {issue}")

    today_str = today.isoformat()
    issue_list = "\n".join(f"- {iss}" for iss in issues)

    rfc_path = generate_rfc(
        jurisdiction="MAIN",
        bot_type="META",
        change_type="bot-health",
        problem_statement=(
            f"The meta-bot detected **{len(issues)} issue(s)** with the "
            f"jurisdiction monitoring layer on {today_str}.\n\n"
            "These issues indicate that one or more bots may have stopped running, "
            "have stale state, or that required reference files are missing. "
            "The monitoring layer is not fully operational.\n\n"
            f"**Issues found:**\n\n{issue_list}"
        ),
        proposed_solution=(
            "Review each issue listed in Section 1 and apply the appropriate correction:\n\n"
            "1. **Stale state** — Verify that the GitHub Actions workflow for the affected "
            "bot is enabled and has run recently. Check for workflow errors.\n"
            "2. **Never-run** — Trigger the bot workflow manually via `workflow_dispatch` "
            "to initialize the bot state.\n"
            "3. **Missing REF/BLUEPRINT.json** — Create the file by copying "
            "`03_JURISDICTIONS/TEMPLATE/BLUEPRINT.json.template` and filling in all fields.\n"
            "4. **Invalid JSON** — Open the state file and fix the syntax error, or delete "
            "it to force the bot to reinitialise on its next run."
        ),
        supporting_evidence=(
            f"Automated meta-health scan of all jurisdiction bot states on {today_str}. "
            f"Max allowed staleness: {max_stale_days} days. "
            "Checked: stale/never-run state files, missing REF/BLUEPRINT.json, "
            "invalid JSON in .bot_state/."
        ),
        extra_fields={
            "Detailed Issue List": issue_list,
        },
        rfc_dir=RFC_DIR,
    )

    labels = ["bot-health", "meta-bot", "structural-review"]
    ensure_github_labels(labels)
    create_github_issue(
        title=f"[BOT] Meta health issues detected ({len(issues)}) — {today_str}",
        body=(
            f"The `meta-bot` detected **{len(issues)} issue(s)** with the "
            "jurisdiction monitoring layer.\n\n"
            f"**RFC generated:** `{rfc_path.relative_to(REPO_ROOT)}`\n\n"
            f"**Issues:**\n\n{issue_list}\n\n"
            "Please review the RFC and resolve each item listed above."
        ),
        labels=labels,
    )

    git_commit_and_push(
        [rfc_path],
        f"bot(meta): health issues RFC [{today_str}]",
    )


# ---------------------------------------------------------------------------
# Check 1 — Stale and never-run bot states
# ---------------------------------------------------------------------------


def _check_stale_and_never_run(
    today: date, max_stale_days: int
) -> list[str]:
    problems: list[str] = []

    for bot_type in _MONITORED_BOT_TYPES:
        bot_files = discover_bot_files(bot_type)
        for bot_file in bot_files:
            fm = parse_frontmatter(bot_file)
            jurisdiction = fm.get("jurisdiction", str(bot_file.relative_to(REPO_ROOT)))
            rel = bot_file.relative_to(REPO_ROOT)

            state = load_state(bot_file, bot_type)

            if not state:
                problems.append(
                    f"[never-run] `{rel}` — no state file found for bot type "
                    f"`{bot_type}`. The bot has never run for `{jurisdiction}`."
                )
                continue

            if state.get("fetch_error"):
                problems.append(
                    f"[fetch-error] `{rel}` — last fetch failed for `{jurisdiction}` "
                    f"(source may block bots or URL is wrong). "
                    f"last_attempt={state.get('last_attempt', '?')} "
                    f"url={state.get('source_url', '?')}"
                )

            # Concordance/Language: last_verified; Release: last_release_date;
            # failed fetch still counts as a run via last_attempt
            last_verified = (
                state.get("last_verified")
                or state.get("last_release_date")
                or state.get("last_attempt")
            )
            if not last_verified:
                problems.append(
                    f"[stale] `{rel}` — state exists but has no `last_verified` "
                    f"or `last_release_date` field for `{jurisdiction}`."
                )
                continue

            try:
                lv_date = date.fromisoformat(last_verified)
            except ValueError:
                problems.append(
                    f"[stale] `{rel}` — `last_verified` value `{last_verified}` "
                    f"is not a valid ISO date for `{jurisdiction}`."
                )
                continue

            delta = (today - lv_date).days
            if delta > max_stale_days:
                problems.append(
                    f"[stale] `{rel}` — last verified {last_verified} "
                    f"({delta} days ago, threshold {max_stale_days}) for `{jurisdiction}`."
                )

    print(
        f"[{BOT_TYPE}] Stale/never-run check: "
        f"{len(problems)} problem(s) found across {_MONITORED_BOT_TYPES}."
    )
    return problems


# ---------------------------------------------------------------------------
# Check 2 — Missing REF/BLUEPRINT.json
# ---------------------------------------------------------------------------


def _check_ref_blueprints() -> list[str]:
    problems: list[str] = []
    leaf_dirs = _find_jurisdiction_leaf_dirs()

    for jur_dir in leaf_dirs:
        blueprint = jur_dir / "REF" / "BLUEPRINT.json"
        if not blueprint.exists():
            rel = jur_dir.relative_to(REPO_ROOT)
            problems.append(
                f"[missing-blueprint] `{rel}/REF/BLUEPRINT.json` does not exist. "
                "Copy `03_JURISDICTIONS/TEMPLATE/BLUEPRINT.json.template` and fill it in."
            )

    print(
        f"[{BOT_TYPE}] REF/BLUEPRINT.json check: "
        f"{len(problems)} missing blueprint(s) in {len(leaf_dirs)} jurisdiction(s)."
    )
    return problems


# ---------------------------------------------------------------------------
# Check 3 — Invalid JSON in .bot_state/
# ---------------------------------------------------------------------------


def _check_invalid_state_json() -> list[str]:
    problems: list[str] = []

    for state_file in sorted(JURISDICTIONS_DIR.rglob(".bot_state/*.json")):
        if state_file.name == "README.md":
            continue
        try:
            json.loads(state_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            rel = state_file.relative_to(REPO_ROOT)
            problems.append(
                f"[invalid-json] `{rel}` — cannot parse state file: {exc}"
            )

    print(
        f"[{BOT_TYPE}] JSON validity check: {len(problems)} invalid state file(s)."
    )
    return problems


# ---------------------------------------------------------------------------
# Check 4 — Intent propagation bot health
# ---------------------------------------------------------------------------


def _check_intent_propagation(today: date, max_stale_days: int) -> list[str]:
    """Ensure intent_propagation_bot has run and INTENT_MAP files exist."""
    problems: list[str] = []

    # INTENT_MAP required in every leaf jurisdiction
    for jur_dir in _find_jurisdiction_leaf_dirs():
        imap = jur_dir / "INTENT_MAP.md"
        if not imap.exists():
            rel = jur_dir.relative_to(REPO_ROOT)
            problems.append(
                f"[missing-intent-map] `{rel}/INTENT_MAP.md` missing — "
                "copy from TEMPLATE/INTENT_MAP.md so intent_propagation_bot can map Core intents."
            )

    core_intents = REPO_ROOT / "00_CORE" / "core_intents.json"
    if not core_intents.exists():
        problems.append(
            "[missing-core-intents] `00_CORE/core_intents.json` missing — "
            "intent propagation has no alpha catalogue."
        )

    if not _INTENT_STATE.exists():
        problems.append(
            "[never-run] intent_propagation_bot has no global state "
            f"(`{_INTENT_STATE.relative_to(REPO_ROOT)}`). "
            "Trigger workflow `intent-propagation-bot.yml` once to baseline."
        )
    else:
        try:
            st = json.loads(_INTENT_STATE.read_text(encoding="utf-8"))
            last = st.get("last_run")
            if last:
                try:
                    lv = date.fromisoformat(last)
                    delta = (today - lv).days
                    if delta > max_stale_days:
                        problems.append(
                            f"[stale] intent_propagation_bot last_run={last} "
                            f"({delta} days ago, threshold {max_stale_days})."
                        )
                except ValueError:
                    problems.append(
                        f"[stale] intent_propagation_bot last_run={last!r} is not ISO date."
                    )
            else:
                problems.append(
                    "[stale] intent_propagation_bot state exists but has no last_run."
                )
        except (json.JSONDecodeError, OSError) as exc:
            problems.append(f"[invalid-json] intent propagation state: {exc}")

    print(f"[{BOT_TYPE}] Intent propagation check: {len(problems)} problem(s).")
    return problems


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _find_jurisdiction_leaf_dirs() -> list[Path]:
    """Return jurisdiction leaf directories (those containing at least one *_BOT.md)."""
    seen: list[Path] = []
    for bot_file in sorted(JURISDICTIONS_DIR.rglob("*_BOT.md")):
        jur_dir = bot_file.parent
        if jur_dir not in seen:
            seen.append(jur_dir)
    return seen


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="COOP-OS meta-bot (watches the watchers)")
    parser.add_argument(
        "--max-stale-days",
        type=int,
        default=DEFAULT_MAX_STALE_DAYS,
        metavar="N",
        help=(
            f"Flag a bot state as stale if last_verified is older than N days "
            f"(default: {DEFAULT_MAX_STALE_DAYS})."
        ),
    )
    args = parser.parse_args()
    run(max_stale_days=args.max_stale_days)
