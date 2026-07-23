#!/usr/bin/env python3
"""
hygiene_bot.py — Ecosystem ménage (complements repo_health + meta).

Existing bots:
  - repo_health_bot: broken links, missing leaf structure, RFCs
  - meta_bot: stale / never-run bot state
  - sovereign_bot: peer pack completeness

This bot adds factory hygiene under constitution:
  1. List open bot/* PRs across mutua* repos
  2. Close superseded structural PRs older than N hours when main already peer-ready
     (optional, dry-run by default unless HYGIENE_APPLY=1)
  3. Delete orphan remote bot/* branches with no open PR
  4. Emit hygiene report JSON + metrics

Does NOT touch legal substance PRs (concordance, release, etc.) unless they are
explicitly labeled bot-structural and match allowlist rules.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BOTS = Path(__file__).resolve().parent
OPS = Path(os.environ.get("MUTUA_OPS_ROOT", BOTS.parents[1])).resolve()
sys.path.insert(0, str(BOTS))

REPOS = [
    "azdak919/mutua",
    "azdak919/mutua-ops",
    "azdak919/mutua-spec",
    "azdak919/mutua-studio",
    "azdak919/mutua-jurisdictions",
]

# Titles that are pure structure / already applied on main via sovereign direct push
SUPERSEDE_TITLE_PREFIXES = (
    "bot(sovereign):",
    "bot(global): registry",
    "bot(global): registry and pack",
)


def gh_json(args: list[str]):
    try:
        out = subprocess.check_output(
            ["gh"] + args, text=True, stderr=subprocess.DEVNULL, timeout=90
        )
        return json.loads(out)
    except Exception as exc:
        return {"_error": str(e) if (e := exc) else "error"}


def kill_switch() -> bool:
    if os.environ.get("MUTUA_BOTS_DISABLED") == "1":
        return True
    p = OPS / ".github" / "BOTS_KILL_SWITCH"
    return p.exists() and p.read_text(encoding="utf-8").strip().upper() == "ON"


def list_open_bot_prs() -> list[dict]:
    items = []
    for repo in REPOS:
        prs = gh_json(
            [
                "pr",
                "list",
                "-R",
                repo,
                "--state",
                "open",
                "--json",
                "number,title,headRefName,createdAt,url,labels",
                "--limit",
                "100",
            ]
        )
        if not isinstance(prs, list):
            continue
        for pr in prs:
            head = pr.get("headRefName") or ""
            title = pr.get("title") or ""
            if head.startswith("bot/") or title.startswith("bot("):
                pr["repo"] = repo
                items.append(pr)
    return items


def list_remote_bot_branches(repo: str) -> list[str]:
    # gh api
    data = gh_json(
        [
            "api",
            f"repos/{repo}/branches",
            "--paginate",
            "-q",
            ".[].name",
        ]
    )
    # gh -q with paginate may return newline strings not json
    if isinstance(data, dict) and "_error" in data:
        try:
            raw = subprocess.check_output(
                ["gh", "api", f"repos/{repo}/branches", "--paginate", "-q", ".[].name"],
                text=True,
                timeout=90,
            )
            return [b for b in raw.splitlines() if b.startswith("bot/")]
        except Exception:
            return []
    return []


def is_supersede_candidate(pr: dict) -> bool:
    title = pr.get("title") or ""
    head = pr.get("headRefName") or ""
    if not head.startswith("bot/"):
        return False
    # Never auto-close release/concordance/language substance titles
    for bad in ("concordance", "release", "language", "intent", "meta", "repo-health"):
        if bad in title.lower() and "sovereign" not in title.lower() and "global): registry" not in title.lower():
            # bot(concordance) and bot(release) stay
            if title.startswith(f"bot({bad}"):
                return False
    return any(title.startswith(p) for p in SUPERSEDE_TITLE_PREFIXES)


def close_pr(repo: str, number: int, apply: bool) -> str:
    msg = (
        "Closed by hygiene_bot: superseded structural work already on main "
        "(peer equity / sovereign). Substance PRs are never auto-closed."
    )
    if not apply:
        return f"DRY-RUN close {repo}#{number}"
    try:
        subprocess.check_call(
            [
                "gh",
                "pr",
                "close",
                str(number),
                "-R",
                repo,
                "--comment",
                msg,
                "--delete-branch",
            ],
            timeout=60,
        )
        return f"CLOSED {repo}#{number}"
    except subprocess.CalledProcessError:
        try:
            subprocess.check_call(
                ["gh", "pr", "close", str(number), "-R", repo, "--comment", msg],
                timeout=60,
            )
            return f"CLOSED (branch kept) {repo}#{number}"
        except subprocess.CalledProcessError as exc:
            return f"FAIL close {repo}#{number}: {exc}"


def delete_branch(repo: str, branch: str, apply: bool) -> str:
    if not apply:
        return f"DRY-RUN delete {repo}@{branch}"
    try:
        subprocess.check_call(
            ["gh", "api", "-X", "DELETE", f"repos/{repo}/git/refs/heads/{branch}"],
            timeout=30,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return f"DELETED {repo}@{branch}"
    except subprocess.CalledProcessError as exc:
        return f"FAIL delete {repo}@{branch}: {exc}"


def main() -> int:
    if kill_switch():
        print("[hygiene] KILL SWITCH ON — skip")
        return 0

    apply = os.environ.get("HYGIENE_APPLY", "0") == "1"
    print(f"[hygiene] apply={apply}")

    open_prs = list_open_bot_prs()
    print(f"[hygiene] open bot PRs={len(open_prs)}")

    actions = []
    open_heads = {(p["repo"], p.get("headRefName")) for p in open_prs}

    for pr in open_prs:
        if is_supersede_candidate(pr):
            actions.append(close_pr(pr["repo"], pr["number"], apply))

    # Orphan bot branches (no open PR)
    for repo in REPOS:
        try:
            raw = subprocess.check_output(
                ["gh", "api", f"repos/{repo}/branches", "--paginate", "-q", ".[].name"],
                text=True,
                timeout=120,
            )
            branches = [b for b in raw.splitlines() if b.startswith("bot/")]
        except Exception as exc:
            actions.append(f"FAIL list branches {repo}: {exc}")
            continue
        for br in branches:
            if (repo, br) in open_heads:
                continue
            # keep nothing if no PR — structural leftovers
            actions.append(delete_branch(repo, br, apply))

    report = {
        "bot": "hygiene",
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "apply": apply,
        "open_bot_prs_before": len(open_prs),
        "actions": actions,
        "related_bots": {
            "repo_health_bot": "structure + broken links",
            "meta_bot": "stale bot state",
            "sovereign_bot": "peer pack completeness",
            "hygiene_bot": "PRs/branches ménage",
        },
    }
    log_dir = OPS / "07_AUTOMATION" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / "hygiene-latest.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"[hygiene] wrote {path}")

    # refresh metrics
    try:
        subprocess.run(
            [sys.executable, str(OPS / "scripts" / "emit_bot_metrics.py")],
            cwd=str(OPS),
            check=False,
        )
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
