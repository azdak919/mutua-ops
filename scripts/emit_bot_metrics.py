#!/usr/bin/env python3
"""Emit public bot-factory metrics (proof over sermons)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

OPS = Path(os.environ.get("MUTUA_OPS_ROOT", Path(__file__).resolve().parents[1])).resolve()
JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", OPS.parent / "mutua-jurisdictions")).resolve()
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", OPS.parent / "mutua-studio")).resolve()
HUB = Path(os.environ.get("MUTUA_HUB_ROOT", OPS.parent / "mutua")).resolve()


def load_registry() -> dict:
    for path in (
        JUR / "registry" / "registry.json",
        STUDIO / "web" / "assets" / "jurisdictions" / "registry.json",
        HUB / "assets" / "data" / "registry.json",
    ):
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return {}


def kill_switch_on() -> bool:
    if os.environ.get("MUTUA_BOTS_DISABLED") == "1":
        return True
    p = OPS / ".github" / "BOTS_KILL_SWITCH"
    if p.exists() and p.read_text(encoding="utf-8").strip().upper() == "ON":
        return True
    return False


def gh_open_bot_prs() -> list[dict]:
    """Best-effort: open bot/* PRs across mutua* repos (needs network + gh)."""
    out: list[dict] = []
    if not shutil_which("gh"):
        return out
    for repo in (
        "azdak919/mutua-ops",
        "azdak919/mutua-jurisdictions",
        "azdak919/mutua-studio",
        "azdak919/mutua",
        "azdak919/mutua-spec",
    ):
        try:
            raw = subprocess.check_output(
                [
                    "gh",
                    "pr",
                    "list",
                    "-R",
                    repo,
                    "--state",
                    "open",
                    "--json",
                    "number,title,createdAt,headRefName,url",
                    "--limit",
                    "50",
                ],
                text=True,
                timeout=30,
            )
            for pr in json.loads(raw):
                head = pr.get("headRefName") or ""
                if head.startswith("bot/"):
                    pr["repo"] = repo
                    out.append(pr)
        except Exception:
            continue
    return out


def shutil_which(cmd: str) -> bool:
    from shutil import which

    return which(cmd) is not None


def main() -> int:
    reg = load_registry()
    juris = reg.get("jurisdictions") or []
    total = len(juris)
    ready = sum(
        1
        for j in juris
        if (j.get("pack") or {}).get("readiness", {}).get("status") == "ready"
    )
    with_source = sum(1 for j in juris if j.get("source_url"))
    peer = sum(1 for j in juris if j.get("grade") in ("peer", "S0", "S1", "S2", "S3") or j.get("grade") != "SX")
    # peer count properly
    peer = sum(1 for j in juris if j.get("grade") != "SX")
    enriched = 0
    base = 0
    for j in juris:
        ds = (j.get("pack") or {}).get("depth_signal") or {}
        if ds.get("label") == "enriched":
            enriched += 1
        elif j.get("grade") != "SX":
            base += 1

    open_prs = gh_open_bot_prs()
    now = datetime.now(timezone.utc)
    ages = []
    for pr in open_prs:
        try:
            created = datetime.fromisoformat(pr["createdAt"].replace("Z", "+00:00"))
            ages.append((now - created).total_seconds() / 3600.0)
        except Exception:
            pass

    metrics = {
        "schema_version": "1",
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "constitution": "bots-free-under-constitution",
        "kill_switch": kill_switch_on(),
        "catalogue": {
            "total": total,
            "peer": peer,
            "ready": ready,
            "ready_pct": round(100.0 * ready / total, 1) if total else 0,
            "with_official_source": with_source,
            "source_pct": round(100.0 * with_source / total, 1) if total else 0,
            "depth_enriched": enriched,
            "depth_base": base,
        },
        "bot_prs": {
            "open_count": len(open_prs),
            "max_age_hours": round(max(ages), 1) if ages else 0,
            "avg_age_hours": round(sum(ages) / len(ages), 1) if ages else 0,
            "items": [
                {
                    "repo": p.get("repo"),
                    "number": p.get("number"),
                    "title": p.get("title"),
                    "url": p.get("url"),
                    "head": p.get("headRefName"),
                }
                for p in open_prs[:20]
            ],
        },
        "notes": [
            "Metrics are proof of the factory loop, not a grade ladder.",
            "Kill-switch ON stops scheduled multi-repo bots.",
            "Substance PRs never auto-merge.",
        ],
    }

    targets = [
        OPS / "07_AUTOMATION" / "logs" / "bot-metrics.json",
        HUB / "assets" / "data" / "status" / "bot-metrics.json",
        STUDIO / "web" / "assets" / "jurisdictions" / "bot-metrics.json",
    ]
    for path in targets:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
            print(f"[metrics] wrote {path}")
        except Exception as exc:
            print(f"[metrics] skip {path}: {exc}")

    # Fold into ecosystem-status if present
    eco = HUB / "assets" / "data" / "status" / "ecosystem-status.json"
    if eco.exists():
        try:
            data = json.loads(eco.read_text(encoding="utf-8"))
            data["bot_factory"] = {
                "ready_pct": metrics["catalogue"]["ready_pct"],
                "source_pct": metrics["catalogue"]["source_pct"],
                "open_bot_prs": metrics["bot_prs"]["open_count"],
                "kill_switch": metrics["kill_switch"],
                "generated_at": metrics["generated_at"],
            }
            eco.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            print(f"[metrics] updated {eco}")
        except Exception as exc:
            print(f"[metrics] eco skip: {exc}")

    print(
        f"[metrics] peer_ready={ready}/{total} ({metrics['catalogue']['ready_pct']}%) "
        f"sources={with_source} open_bot_prs={len(open_prs)} kill={metrics['kill_switch']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
