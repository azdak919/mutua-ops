"""
standing_issue.py — one standing GitHub issue per bot alert kind.

Bots used to run `gh issue create` on every run, which piled up hundreds of
identical "[BOT] … detected" issues. This module instead keeps ONE open issue
per (repo, kind) and updates it in place:

* the body carries a table of every entry (e.g. one row per jurisdiction)
  with first seen / last seen / number of runs, plus the latest details per
  entry, so history stays visible without new issues;
* a comment is posted only when something genuinely new shows up (an entry
  never seen before, or a health finding never seen before), so real news
  still notifies;
* if nobody has an open standing issue for the kind (first run, or it was
  closed after being handled), a fresh one is created.

No dependency on the multi-repo roots: safe to import from any bot.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import date
from typing import Any

KIND_MARKER = "mutua-bot-kind"
STATE_MARKER = "mutua-bot-state"
MAX_BODY = 60000          # GitHub hard limit is 65536
MAX_DETAIL = 1500         # per-entry detail excerpt kept in the body
MAX_SEEN_FINDINGS = 1000

_KIND_RE = re.compile(r"<!--\s*" + KIND_MARKER + r":\s*(.*?)\s*-->")
_STATE_RE = re.compile(r"<!--\s*" + STATE_MARKER + r":\s*(\{.*?\})\s*-->", re.S)
_ISO_DATE = r"\d{4}-\d{2}-\d{2}"

# (repo, kind) -> {"number": int|None, "state": dict, "title": str}
_CACHE: dict[tuple[str, str], dict[str, Any]] = {}


# ---------------------------------------------------------------------------
# Title helpers (also used to recognise legacy one-issue-per-run titles)
# ---------------------------------------------------------------------------

def split_title(title: str) -> tuple[str, str]:
    """'[BOT] X — rest' -> ('[BOT] X', 'rest'); volatile counts/dates dropped.

    >>> split_title("[BOT] Meta health issues detected (88) — 2026-10-04")
    ('[BOT] Meta health issues detected', '')
    >>> split_title("[BOT] INTENT surface change — ZA (local_expression)")
    ('[BOT] INTENT surface change', 'ZA (local_expression)')
    >>> split_title("[BOT] INTENT top-down — Core changed (2026-10-04)")
    ('[BOT] INTENT top-down', 'Core changed')
    """
    t = title.strip()
    t = re.sub(r"\s*—\s*" + _ISO_DATE + r"$", "", t)
    t = re.sub(r"\s*\(" + _ISO_DATE + r"\)$", "", t)
    kind, _, entry = t.partition(" — ")
    kind = re.sub(r"\s*\(\d+\)$", "", kind.strip())
    kind = re.sub(r":\s*\d+\s+finding\(s\)$", "", kind)   # founder-guard
    return kind.strip(), entry.strip()


def normalize_finding(text: str) -> str:
    """Stable key for a health finding: dates/numbers do not make it 'new'."""
    t = re.sub(_ISO_DATE, "<date>", text)
    t = re.sub(r"\d+", "#", t)
    return re.sub(r"\s+", " ", t).strip()


# ---------------------------------------------------------------------------
# gh plumbing
# ---------------------------------------------------------------------------

def _env() -> dict[str, str]:
    env = os.environ.copy()
    if os.environ.get("MUTUA_BOT_TOKEN"):
        env["GH_TOKEN"] = os.environ["MUTUA_BOT_TOKEN"]
        env["GITHUB_TOKEN"] = os.environ["MUTUA_BOT_TOKEN"]
    return env


def _gh(args: list[str], stdin: str | None = None) -> str:
    res = subprocess.run(
        ["gh", *args], input=stdin, capture_output=True, text=True, check=True, env=_env()
    )
    return res.stdout


def _find_open(repo: str, kind: str) -> dict[str, Any] | None:
    """Newest open issue for *kind*: marker match first, then legacy title match."""
    out = _gh([
        "issue", "list", "--repo", repo, "--state", "open", "--limit", "1000",
        "--json", "number,title,body,createdAt",
    ])
    items = json.loads(out or "[]")
    marked = [i for i in items if (m := _KIND_RE.search(i.get("body") or "")) and m.group(1) == kind]
    legacy = [i for i in items if split_title(i.get("title", ""))[0] == kind]
    pool = marked or legacy
    if not pool:
        return None
    return max(pool, key=lambda i: i["number"])


def _parse_state(body: str) -> dict[str, Any]:
    m = _STATE_RE.search(body or "")
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return {}


_DETAILS_RE = re.compile(
    r"<details><summary>(.*?) — latest report \(.*?\)</summary>\n\n(.*?)\n\n</details>", re.S
)


def _parse_details(body: str) -> dict[str, str]:
    """Recover per-entry latest details rendered in a previous run."""
    return {m.group(1): m.group(2) for m in _DETAILS_RE.finditer(body or "")}


def _dump_state(state: dict[str, Any]) -> str:
    raw = json.dumps(state, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return raw.replace(">", "\\u003e").replace("--", "-\\u002d")


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def render(kind: str, state: dict[str, Any]) -> tuple[str, str]:
    """Return (title, body) for the standing issue."""
    entries: dict[str, dict[str, Any]] = state.get("entries", {})
    updated = state.get("updated", date.today().isoformat())
    multi = any(k for k in entries)
    if multi:
        n = len(entries)
        title = f"{kind} — {n} entr{'y' if n == 1 else 'ies'} (updated {updated})"
    else:
        title = state.get("title") or kind

    lines = [
        f"<!-- {KIND_MARKER}: {kind} -->",
        f"<!-- {STATE_MARKER}: {_dump_state({k: v for k, v in state.items() if k != 'details'})} -->",
        "**Standing issue.** The bot updates this issue in place on each run instead of "
        "opening a new one. It comments only when a new, distinct finding appears. "
        "Close it once handled; a fresh one opens if something new comes up.",
        "",
        f"**Last update:** {updated}",
    ]
    if state.get("consolidated"):
        lines.append(f"**Consolidated:** {state['consolidated']}")
    lines.append("")

    if multi:
        lines += ["| Entry | First seen | Last seen | Runs |", "|---|---|---|---|"]
        for key in sorted(entries, key=lambda k: (entries[k].get("last", ""), k), reverse=True):
            e = entries[key]
            lines.append(f"| {key} | {e.get('first', '?')} | {e.get('last', '?')} | {e.get('count', 1)} |")
        lines.append("")

    details: dict[str, str] = state.get("details", {})
    order = sorted(details, key=lambda k: (entries.get(k, {}).get("last", ""), k), reverse=True)
    detail_blocks: list[str] = []
    for key in order:
        text = details[key]
        if len(text) > MAX_DETAIL and multi:
            text = text[:MAX_DETAIL].rstrip() + "\n\n…"
        if multi:
            last = entries.get(key, {}).get("last", "?")
            detail_blocks.append(
                f"<details><summary>{key} — latest report ({last})</summary>\n\n{text}\n\n</details>"
            )
        else:
            detail_blocks.append(f"## Latest report\n\n{text}")
    body = "\n".join(lines)
    for block in detail_blocks:
        if len(body) + len(block) + 2 > MAX_BODY:
            body += "\n\n_(older details omitted to fit GitHub's size limit)_"
            break
        body += "\n\n" + block
    return title, body


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def upsert_standing_issue(
    title: str,
    body: str,
    labels: list[str],
    repo: str | None = None,
    *,
    kind: str | None = None,
    entry: str | None = None,
    findings: list[str] | None = None,
    today: str | None = None,
) -> int | None:
    """Record one alert into the standing issue for its kind.

    *title* is the legacy per-run title; *kind*/*entry* default to
    ``split_title(title)``. *findings* (health bots) are compared to the
    findings already seen so that only brand-new ones trigger a comment.
    Returns the issue number, or None when gh is unavailable/failed.
    """
    repo = repo or os.environ.get("MUTUA_ISSUE_REPO") or os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        print("[ISSUE] No repo configured (MUTUA_ISSUE_REPO/GITHUB_REPOSITORY); skipped.")
        return None
    d_kind, d_entry = split_title(title)
    kind = kind or d_kind
    entry = d_entry if entry is None else entry
    today = today or date.today().isoformat()

    try:
        cached = _CACHE.get((repo, kind))
        if cached is None:
            found = _find_open(repo, kind)
            if found:
                state = _parse_state(found.get("body") or "")
                state["details"] = _parse_details(found.get("body") or "")
                if not state.get("entries"):
                    # legacy per-run issue: seed from it so its content isn't lost
                    _, legacy_entry = split_title(found["title"])
                    seed_day = (found.get("createdAt") or today)[:10]
                    state["entries"] = {legacy_entry: {"first": seed_day, "last": seed_day, "count": 1}}
                    state["details"] = {legacy_entry: found.get("body") or ""}
                cached = {"number": found["number"], "state": state}
            else:
                cached = {"number": None, "state": {"entries": {}, "details": {}, "seen": []}}
            _CACHE[(repo, kind)] = cached

        state = cached["state"]
        entries = state.setdefault("entries", {})
        details = state.setdefault("details", {})
        seen = state.setdefault("seen", [])

        is_new_entry = entry not in entries
        e = entries.setdefault(entry, {"first": today, "last": today, "count": 0})
        e["last"] = today
        e["count"] = int(e.get("count", 0)) + 1
        details[entry] = body
        state["updated"] = today
        if not entry:
            state["title"] = title

        new_findings: list[str] = []
        for f in findings or []:
            key = normalize_finding(f)
            if key not in seen:
                seen.append(key)
                new_findings.append(f)
        state["seen"] = seen[-MAX_SEEN_FINDINGS:]

        new_title, new_body = render(kind, state)
        edit_labels = [l for l in labels if not l.startswith("jurisdiction:")]

        if cached["number"] is None:
            args = ["issue", "create", "--repo", repo, "--title", new_title, "--body-file", "-"]
            for label in labels:
                args += ["--label", label]
            url = _gh(args, stdin=new_body).strip()
            cached["number"] = int(url.rstrip("/").rsplit("/", 1)[-1])
            print(f"[ISSUE] Created standing issue: {url}")
            return cached["number"]

        number = str(cached["number"])
        args = ["issue", "edit", number, "--repo", repo, "--title", new_title, "--body-file", "-"]
        for label in edit_labels:
            args += ["--add-label", label]
        _gh(args, stdin=new_body)
        print(f"[ISSUE] Updated standing issue #{number} ({kind} / {entry or '-'})")

        comment = ""
        if is_new_entry and entry:
            comment = f"New entry **{entry}** ({today}).\n\n{body}"
        elif new_findings:
            listed = "\n".join(f"- {f}" for f in new_findings[:50])
            more = f"\n- … and {len(new_findings) - 50} more" if len(new_findings) > 50 else ""
            comment = f"{len(new_findings)} new finding(s) on {today}:\n\n{listed}{more}"
        if comment:
            _gh(["issue", "comment", number, "--repo", repo, "--body-file", "-"], stdin=comment[:MAX_BODY])
            print(f"[ISSUE] Commented on #{number} (new finding)")
        return cached["number"]
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError) as exc:
        err = getattr(exc, "stderr", None) or str(exc)
        print(f"[WARN] standing issue update failed: {str(err).strip()}", file=sys.stderr)
        return None
