#!/usr/bin/env python3
"""Build safe, static UI projections for the Mutua Hub and Studio.

The projections are evidence summaries, never legal or operational sources of
truth. Unknown remote state remains unknown; no token, secret value or private
GitHub response is written to the frontend.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

OPS = Path(__file__).resolve().parents[1]
ROOT = OPS.parent
DEFAULT_HUB = ROOT / "mutua" if (ROOT / "mutua").exists() else ROOT / "work"
HUB = Path(os.environ.get("MUTUA_HUB_ROOT", DEFAULT_HUB)).resolve()
SPEC = Path(os.environ.get("MUTUA_SPEC_ROOT", ROOT / "mutua-spec")).resolve()
JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", ROOT / "mutua-jurisdictions")).resolve()
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", ROOT / "mutua-studio")).resolve()
OUT = HUB / "assets" / "data"
STATUS = OUT / "status"


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {} if default is None else default


def git_head(repo: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def write_json(path: Path, payload: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def file_status(path: Path) -> str:
    return "present" if path.exists() else "missing"


def sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    registry = read_json(JUR / "registry" / "registry.json", {"jurisdictions": []})
    jurisdictions = registry.get("jurisdictions") or []
    write_json(OUT / "registry.json", registry)

    jurisdiction_health = {
        "schema_version": "1",
        "generated_at": now,
        "source": "mutua-jurisdictions/registry/registry.json",
        "source_commit": git_head(JUR),
        "items": [
            {
                "id": item.get("id"),
                "grade": item.get("grade"),
                "status": item.get("status"),
                "last_verified": item.get("last_verified"),
                "maintainer_status": item.get("maintainer_status"),
                "source_url": item.get("source_url"),
                "readiness": ((item.get("pack") or {}).get("readiness") or {}).get("status", "unknown"),
                "depth_signal": (item.get("pack") or {}).get("depth_signal"),
                "source_url": item.get("source_url") or "",
                "repository": "mutua-jurisdictions",
            }
            for item in jurisdictions
        ],
    }
    write_json(STATUS / "jurisdiction-health.json", jurisdiction_health)

    pack_health = {
        "schema_version": "1",
        "generated_at": now,
        "source": "canonical Registry pack entries",
        "source_commit": git_head(JUR),
        "items": [
            {
                "leaf": item.get("id"),
                "version": item.get("current_pack_version"),
                "grade": item.get("grade"),
                "hash": (item.get("pack") or {}).get("content_hash"),
                "source_commit": (item.get("pack") or {}).get("source_commit"),
                "path": (item.get("pack") or {}).get("path"),
                "validation": ((item.get("pack") or {}).get("readiness") or {}).get("status", "unknown"),
                "missing": ((item.get("pack") or {}).get("readiness") or {}).get("missing", []),
                "consumed_by_studio": item.get("publication", {}).get("visible_in_studio", False),
            }
            for item in jurisdictions
        ],
    }
    write_json(STATUS / "pack-health.json", pack_health)

    standard_status = {
        "schema_version": "1",
        "generated_at": now,
        "source_commit": git_head(SPEC),
        "version": "1.x",
        "spec_compat": ">=1.0 <2.0",
        "schemas": len(list((SPEC / "schemas").rglob("*.json"))),
        "intents": file_status(SPEC / "00_CORE" / "core_intents.json"),
        "open_rfcs": "unknown",
        "breaking_changes": "unknown",
        "validation": "source-present" if (SPEC / "schemas").exists() else "incomplete",
        "repository": "mutua-spec",
    }
    write_json(STATUS / "standard-status.json", standard_status)

    studio_status = {
        "schema_version": "1",
        "generated_at": now,
        "source_commit": git_head(STUDIO),
        "release": "static-main",
        "build": "static-files-present" if (STUDIO / "web" / "generate.html").exists() else "missing",
        "e2e": "not-run-in-projection",
        "ui_languages": ["fr", "en", "pack locale"],
        "exports": ["ODT", "HTML", "structured JSON"],
        "packs_total": len(jurisdictions),
        "packs_ready": sum(1 for item in jurisdictions if ((item.get("pack") or {}).get("readiness") or {}).get("status") == "ready"),
        "accessibility": "automated-and-manual-tests-required",
        "repository": "mutua-studio",
    }
    write_json(STATUS / "studio-health.json", studio_status)

    workflows = []
    for workflow in sorted((OPS / ".github" / "workflows").glob("*.yml")):
        workflows.append(
            {
                "id": workflow.stem,
                "file": str(workflow.relative_to(OPS)),
                "status": "unknown",
                "last_run": None,
                "duration": None,
                "repository": "mutua-ops",
                "review_required": False,  # bots: no obligatory human/legal gate
                "logs_url": f"https://github.com/azdak919/mutua-ops/actions/workflows/{workflow.name}",
            }
        )
    forge_status = {
        "schema_version": "1",
        "generated_at": now,
        "source_commit": git_head(OPS),
        "bots": workflows,
        "work_packages": "local-or-github-only",
        "human_review_queue": "none",
        "repository": "mutua-ops",
    }
    write_json(STATUS / "forge-health.json", forge_status)

    security_status = {
        "schema_version": "1",
        "generated_at": now,
        "source": "local public repository evidence only",
        "dependency_vulnerabilities": "unknown-without-remote-audit",
        "dco": {repo: file_status(path / ".github" / "workflows" / "dco.yml") for repo, path in {
            "mutua": HUB, "mutua-spec": SPEC, "mutua-jurisdictions": JUR,
            "mutua-studio": STUDIO, "mutua-ops": OPS,
        }.items()},
        "licenses": {repo: file_status(path / "LICENSE.md") for repo, path in {
            "mutua-spec": SPEC, "mutua-jurisdictions": JUR,
            "mutua-studio": STUDIO, "mutua-ops": OPS,
        }.items()},
        "soul_sync": file_status(SPEC / ".github" / "workflows" / "soul-sync-check.yml"),
        "secrets": "values-never-projected",
        "github_app": "unknown",
        "incidents": [],
    }
    write_json(STATUS / "security-status.json", security_status)

    counts = registry.get("counts") or {}
    ecosystem_status = {
        "schema_version": "1",
        "generated_at": now,
        "sources": {
            "mutua": git_head(HUB), "mutua-spec": git_head(SPEC),
            "mutua-jurisdictions": git_head(JUR), "mutua-studio": git_head(STUDIO),
            "mutua-ops": git_head(OPS),
        },
        "standard": standard_status,
        "jurisdictions": {"total": len(jurisdictions), "grades": counts},
        "packs": {
            "total": len(jurisdictions),
            "ready": studio_status["packs_ready"],
            "incomplete": len(jurisdictions) - studio_status["packs_ready"],
        },
        "studio": {"build": studio_status["build"], "release": studio_status["release"]},
        "forge": {"workflows": len(workflows), "remote_health": "unknown"},
        "security": {"dco": security_status["dco"], "vulnerabilities": security_status["dependency_vulnerabilities"]},
        "incidents": [],
    }
    write_json(STATUS / "ecosystem-status.json", ecosystem_status)

    # Versioned design-system projection for Studio. Hub remains canonical.
    design_source = HUB / "assets" / "design-system"
    design_target = STUDIO / "web" / "assets" / "design-system"
    design_target.mkdir(parents=True, exist_ok=True)
    files = ["mutua-tokens.css", "mutua.css", "mutua.js"]
    projection_files = []
    for name in files:
        source = design_source / name
        target = design_target / name
        shutil.copyfile(source, target)
        projection_files.append({"file": name, "sha256": sha256(source)})
    write_json(
        design_target / "projection.json",
        {
            "design_system_version": "1.0.0",
            "generated_at": now,
            "source": "mutua/assets/design-system",
            "source_commit": git_head(HUB),
            "files": projection_files,
        },
    )

    print(
        f"[ui] registry={len(jurisdictions)} ready={studio_status['packs_ready']} "
        f"workflows={len(workflows)} design-system=1.0.0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
