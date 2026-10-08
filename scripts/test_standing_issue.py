#!/usr/bin/env python3
"""Offline tests for 07_AUTOMATION/BOTS/standing_issue.py (fake gh, no network)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "07_AUTOMATION" / "BOTS"))
import standing_issue as si  # noqa: E402


class FakeGH:
    def __init__(self, issues=None):
        self.issues = issues or {}  # number -> dict(title, body, createdAt, comments)
        self.calls: list[str] = []

    def __call__(self, args, stdin=None):
        verb = args[1]
        self.calls.append(verb)
        if verb == "list":
            return json.dumps([
                {"number": n, "title": i["title"], "body": i["body"], "createdAt": i["createdAt"]}
                for n, i in self.issues.items() if i.get("state", "open") == "open"
            ])
        if verb == "create":
            n = max(self.issues, default=0) + 1
            title = args[args.index("--title") + 1]
            self.issues[n] = {"title": title, "body": stdin, "createdAt": "2026-10-08T00:00:00Z", "comments": []}
            return f"https://github.com/o/r/issues/{n}\n"
        n = int(args[2])
        if verb == "edit":
            self.issues[n]["title"] = args[args.index("--title") + 1]
            self.issues[n]["body"] = stdin
            return ""
        if verb == "comment":
            self.issues[n]["comments"].append(stdin)
            return ""
        raise AssertionError(args)


def fresh(fake):
    si._CACHE.clear()
    si._gh = fake


def test_split_title():
    assert si.split_title("[BOT] Meta health issues detected (88) — 2026-10-04") == ("[BOT] Meta health issues detected", "")
    assert si.split_title("[BOT] CONCORDANCE change detected — CA/ON (repeal)") == ("[BOT] CONCORDANCE change detected", "CA/ON (repeal)")
    assert si.split_title("[BOT] INTENT top-down — Core changed (2026-10-04)") == ("[BOT] INTENT top-down", "Core changed")
    assert si.split_title("[BOT] founder-guard: 3 finding(s)") == ("[BOT] founder-guard", "")


def test_one_issue_per_kind_across_runs():
    fake = FakeGH()
    for run_day in ("2026-10-01", "2026-10-08"):
        fresh(fake)  # new process each run
        for jur in ("ZA", "CA/QC"):
            si.upsert_standing_issue(f"[BOT] INTENT surface change — {jur} (local_expression)",
                                     f"body {jur} {run_day}", ["bot-alert", f"jurisdiction:{jur}"],
                                     "o/r", today=run_day)
    assert len(fake.issues) == 1, fake.issues
    issue = fake.issues[1]
    assert "2 entries" in issue["title"]
    assert "| ZA (local_expression) | 2026-10-01 | 2026-10-08 | 2 |" in issue["body"]
    assert "body ZA 2026-10-08" in issue["body"]
    # created with ZA, then a comment only for the new CA/QC entry; nothing on run 2
    assert len(issue["comments"]) == 1 and "CA/QC" in issue["comments"][0]
    fresh(fake)  # run 3 touches only ZA: CA/QC details must survive
    si.upsert_standing_issue("[BOT] INTENT surface change — ZA (local_expression)", "body ZA run3",
                             [], "o/r", today="2026-10-15")
    assert "body CA/QC 2026-10-08" in fake.issues[1]["body"] and "body ZA run3" in fake.issues[1]["body"]
    state = si._parse_state(fake.issues[1]["body"])
    assert state["entries"]["ZA (local_expression)"]["count"] == 3


def test_health_comments_only_new_findings():
    fake = FakeGH()
    fresh(fake)
    si.upsert_standing_issue("[BOT] Meta health issues detected (1) — 2026-10-01", "x", [], "o/r",
                             findings=["[stale] a — last verified 2026-09-01 (30 days ago)"], today="2026-10-01")
    fresh(fake)
    si.upsert_standing_issue("[BOT] Meta health issues detected (1) — 2026-10-08", "y", [], "o/r",
                             findings=["[stale] a — last verified 2026-09-01 (37 days ago)"], today="2026-10-08")
    assert len(fake.issues) == 1 and fake.issues[1]["comments"] == []
    assert fake.issues[1]["title"] == "[BOT] Meta health issues detected (1) — 2026-10-08"
    fresh(fake)
    si.upsert_standing_issue("[BOT] Meta health issues detected (2) — 2026-10-15", "z", [], "o/r",
                             findings=["[stale] a — 44 days", "[never-run] b"], today="2026-10-15")
    assert len(fake.issues[1]["comments"]) == 1 and "[never-run] b" in fake.issues[1]["comments"][0]


def test_adopts_legacy_issue_and_reopens_after_close():
    fake = FakeGH({7: {"title": "[BOT] Repository health issues detected (86) — 2026-10-04",
                       "body": "old body", "createdAt": "2026-10-04T05:00:00Z", "comments": []}})
    fresh(fake)
    n = si.upsert_standing_issue("[BOT] Repository health issues detected (86) — 2026-10-11", "new", [], "o/r",
                                 today="2026-10-11")
    assert n == 7 and len(fake.issues) == 1
    assert si._KIND_RE.search(fake.issues[7]["body"]).group(1) == "[BOT] Repository health issues detected"
    fake.issues[7]["state"] = "closed"
    fresh(fake)
    n = si.upsert_standing_issue("[BOT] Repository health issues detected (3) — 2026-10-18", "b", [], "o/r",
                                 today="2026-10-18")
    assert n == 8


def test_state_marker_survives_tricky_text():
    st = {"entries": {"a --> b": {"first": "x", "last": "y", "count": 1}}, "details": {}}
    _, body = si.render("[BOT] K", st)
    assert si._parse_state(body)["entries"]["a --> b"]["count"] == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
