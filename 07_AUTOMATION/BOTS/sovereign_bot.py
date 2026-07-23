#!/usr/bin/env python3
"""
Sovereign bot — bot to rule them all.

Ensures every jurisdiction leaf can fully power Studio:
  1. form_options.json with complete types + language_options + lexicon
  2. bot state last_verified stamp
  3. rebuild pack projections + global registry (peer model)

Grades are not a product ladder. All non-deprecated leaves are peers.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow running from repo root or BOTS/
BOTS = Path(__file__).resolve().parent
OPS = Path(os.environ.get("MUTUA_OPS_ROOT", BOTS.parents[1])).resolve()
sys.path.insert(0, str(BOTS))

from bot_utils import (  # noqa: E402
    JURISDICTIONS_DIR,
    git_commit_and_push,
    list_jurisdiction_leaves,
)

STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", OPS.parent / "mutua-studio")).resolve()
HUB = Path(os.environ.get("MUTUA_HUB_ROOT", OPS.parent / "mutua")).resolve()

GENERIC_TYPES = [
    {
        "id": "worker",
        "label": "Worker co-operative",
        "label_fr": "Coopérative de travailleurs",
        "ir": "worker",
        "hint": "Members work in the co-operative.",
        "defaultMembers": {"user": False, "worker": True, "support": False},
    },
    {
        "id": "consumer",
        "label": "Consumer / user co-operative",
        "label_fr": "Coopérative de consommateurs",
        "ir": "consumer",
        "hint": "Members use the co-operative's goods or services.",
        "defaultMembers": {"user": True, "worker": False, "support": False},
    },
    {
        "id": "multi",
        "label": "Multi-stakeholder co-operative",
        "label_fr": "Coopérative multi-parties",
        "ir": "multi_stakeholder",
        "hint": "Several member classes share governance.",
        "defaultMembers": {"user": True, "worker": True, "support": True},
    },
    {
        "id": "producer",
        "label": "Producer co-operative",
        "label_fr": "Coopérative de producteurs",
        "ir": "producer",
        "hint": "Members are independent producers using shared services.",
        "defaultMembers": {"user": True, "worker": False, "support": False},
    },
    {
        "id": "other",
        "label": "Other co-operative form",
        "label_fr": "Autre forme coopérative",
        "ir": "other",
        "hint": "Local statute may define additional forms.",
        "defaultMembers": {"user": True, "worker": False, "support": False},
    },
]

DEFAULT_LEXICON = {
    "mission": "mission",
    "missionLegal": "objects",
    "articles": "articles / constitution",
    "bylaws": "bylaws / internal rules",
    "board": "board / directors",
    "shares": "shares / capital",
    "patronage": "patronage / surplus allocation",
    "reserve": "reserve",
    "office": "registered office",
    "meeting": "general meeting",
}

DEFAULT_LANGUAGE_OPTIONS = [
    {"value": "en", "label": "English"},
    {"value": "fr", "label": "Français"},
    {"value": "local", "label": "Local official language"},
]


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def complete_form_options(existing: dict | None, leaf_name: str) -> dict:
    fo = dict(existing or {})
    fo.setdefault("schema_version", "1.0")
    lexicon = dict(fo.get("lexicon") or {})
    for k, v in DEFAULT_LEXICON.items():
        if lexicon.get(k) in (None, ""):
            lexicon[k] = v
    fo["lexicon"] = lexicon
    if not fo.get("language_options"):
        fo["language_options"] = list(DEFAULT_LANGUAGE_OPTIONS)
    types = fo.get("cooperative_types") or []
    if not types:
        types = list(GENERIC_TYPES)
    fixed = []
    for item in types:
        if not isinstance(item, dict):
            continue
        base = dict(item)
        tid = base.get("id") or "other"
        base.setdefault("id", tid)
        base.setdefault("ir", tid)
        base.setdefault("label", tid.replace("_", " ").title())
        base.setdefault("hint", f"Local co-operative form: {base['label']}")
        if not isinstance(base.get("defaultMembers"), dict):
            base["defaultMembers"] = {"user": True, "worker": False, "support": False}
        fixed.append(base)
    fo["cooperative_types"] = fixed or list(GENERIC_TYPES)
    fo.setdefault("mission_legal_note", f"Objects under local co-operative law — {leaf_name}.")
    return fo


def ensure_leaf(leaf_rel: str) -> list[Path]:
    """Ensure leaf has complete form_options + sovereign state. Returns changed paths."""
    root = JURISDICTIONS_DIR / leaf_rel
    if not root.is_dir():
        return []
    changed: list[Path] = []
    fo_path = root / "form_options.json"
    existing = None
    if fo_path.exists():
        try:
            existing = json.loads(fo_path.read_text(encoding="utf-8"))
        except Exception:
            existing = None
    completed = complete_form_options(existing, leaf_rel)
    new_text = json.dumps(completed, ensure_ascii=False, indent=2) + "\n"
    old_text = fo_path.read_text(encoding="utf-8") if fo_path.exists() else ""
    if new_text != old_text:
        fo_path.write_text(new_text, encoding="utf-8")
        changed.append(fo_path)

    state_dir = root / ".bot_state"
    state_dir.mkdir(parents=True, exist_ok=True)
    state_path = state_dir / "sovereign_state.json"
    state = {
        "bot": "sovereign",
        "leaf": leaf_rel,
        "last_verified": today(),
        "model": "peer",
        "note": "Auto-completed for full Studio usability",
    }
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    changed.append(state_path)
    return changed


def run_build() -> int:
    env = os.environ.copy()
    env["MUTUA_OPS_ROOT"] = str(OPS)
    env["MUTUA_JURISDICTIONS_ROOT"] = str(JURISDICTIONS_DIR)
    env["MUTUA_STUDIO_ROOT"] = str(STUDIO)
    if (OPS.parent / "mutua-spec").is_dir():
        env.setdefault("MUTUA_SPEC_ROOT", str(OPS.parent / "mutua-spec"))
    steps = [
        [sys.executable, str(OPS / "scripts" / "build_pack_projections.py"), "--skip-scaffold"],
        [sys.executable, str(OPS / "scripts" / "build_global_registry_and_packs.py")],
        [sys.executable, str(OPS / "scripts" / "test_registry_packs.py")],
        [sys.executable, str(OPS / "scripts" / "build_ui_projections.py")],
    ]
    for cmd in steps:
        print("[sovereign] run", " ".join(cmd))
        r = subprocess.run(cmd, cwd=str(OPS), env=env)
        if r.returncode != 0:
            print(f"[sovereign] FAIL {cmd[-1]} exit {r.returncode}", file=sys.stderr)
            return r.returncode
    return 0


def sync_hub_registry() -> list[Path]:
    """Copy studio registry into hub assets for Pages Atlas."""
    src = STUDIO / "web" / "assets" / "jurisdictions" / "registry.json"
    if not src.exists() or not HUB.is_dir():
        return []
    dest = HUB / "assets" / "data" / "registry.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    body = json.loads(src.read_text(encoding="utf-8"))
    # Ensure hub notes reflect peer model
    body["notes"] = [
        "Peer catalogue — every non-deprecated territory is Studio-usable.",
        "Packs auto-completed by mutua-ops sovereign bot.",
        "Legal expression lives in mutua-jurisdictions leaves.",
    ]
    dest.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Simple ecosystem status without S0–S3 ladder
    status_path = HUB / "assets" / "data" / "status" / "ecosystem-status.json"
    status_path.parent.mkdir(parents=True, exist_ok=True)
    juris = body.get("jurisdictions") or []
    ready = sum(
        1
        for j in juris
        if (j.get("pack") or {}).get("readiness", {}).get("status") == "ready"
    )
    status = {
        "schema_version": "1",
        "generated_at": body.get("generated_at"),
        "jurisdictions": {
            "total": len(juris),
            "peer": sum(1 for j in juris if j.get("grade") == "peer"),
            "ready": ready,
        },
        "packs": {"ready": ready, "incomplete": len(juris) - ready},
        "forge": {"workflows": 8},
        "studio": {"build": "peer-equity"},
    }
    status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    return [dest, status_path]


def kill_switch_engaged() -> bool:
    if os.environ.get("MUTUA_BOTS_DISABLED") == "1":
        return True
    flag = OPS / ".github" / "BOTS_KILL_SWITCH"
    if flag.exists() and flag.read_text(encoding="utf-8").strip().upper() == "ON":
        return True
    return False


def main() -> int:
    if kill_switch_engaged():
        print("[sovereign] KILL SWITCH ON — factory paused (constitution emergency brake)")
        return 0
    print(f"[sovereign] JUR={JURISDICTIONS_DIR}")
    leaves = list_jurisdiction_leaves()
    print(f"[sovereign] leaves={len(leaves)}")
    all_changed: list[Path] = []
    for leaf in leaves:
        all_changed.extend(ensure_leaf(leaf))
    print(f"[sovereign] leaf files touched={len(all_changed)}")

    rc = run_build()
    if rc != 0:
        return rc

    hub_paths = sync_hub_registry()
    print(f"[sovereign] hub sync={len(hub_paths)}")

    # Audit log (tutelage): machines propose structure; humans merge substance
    audit_dir = OPS / "07_AUTOMATION" / "logs"
    audit_dir.mkdir(parents=True, exist_ok=True)
    audit = {
        "bot": "sovereign",
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": "peer",
        "tutelage": {
            "may_change": [
                "form_options structural fields",
                "lexicon defaults",
                "pack rebuild",
                "registry catalogue",
            ],
            "must_not_auto_merge": [
                "jurisdiction legal substance (CONCORDANCE, REFERENCE_LEGALE, STATUTS)",
                "SOUL.md",
                "stewardship covenant",
            ],
            "delivery": "pull requests only — never force-push main on substance",
        },
        "leaves_touched": len(all_changed),
        "hub_files": [str(x) for x in hub_paths],
    }
    audit_path = audit_dir / f"sovereign-{today()}.json"
    # append-safe daily log
    prior = []
    if audit_path.exists():
        try:
            prior = json.loads(audit_path.read_text(encoding="utf-8"))
            if not isinstance(prior, list):
                prior = [prior]
        except Exception:
            prior = []
    prior.append(audit)
    audit_path.write_text(json.dumps(prior, indent=2) + "\n", encoding="utf-8")
    print(f"[sovereign] audit {audit_path}")

    # Commit leaf form_options + state (workflows open PRs; local may commit)
    if os.environ.get("SOVEREIGN_COMMIT", "1") == "1" and all_changed:
        try:
            git_commit_and_push(
                all_changed,
                f"bot(sovereign): peer complete leaves [{today()}]",
            )
        except Exception as exc:
            print(f"[sovereign] commit skipped: {exc}")

    # Verify all peer packs ready
    reg = json.loads((JURISDICTIONS_DIR / "registry" / "registry.json").read_text(encoding="utf-8"))
    peers = [j for j in reg.get("jurisdictions") or [] if j.get("grade") != "SX"]
    not_ready = [
        j["id"]
        for j in peers
        if (j.get("pack") or {}).get("readiness", {}).get("status") != "ready"
    ]
    print(f"[sovereign] peers={len(peers)} not_ready={len(not_ready)}")
    if not_ready:
        print("[sovereign] still incomplete:", not_ready[:20], file=sys.stderr)
        return 1
    print("[sovereign] OK — all peer territories Studio-ready")
    # Public factory metrics (proof over sermons)
    try:
        subprocess.run(
            [sys.executable, str(OPS / "scripts" / "emit_bot_metrics.py")],
            cwd=str(OPS),
            env=os.environ.copy(),
            check=False,
        )
    except Exception as exc:
        print(f"[sovereign] metrics emit skipped: {exc}")
    # Optional light hygiene report (dry-run unless HYGIENE_APPLY=1)
    try:
        subprocess.run(
            [sys.executable, str(BOTS / "hygiene_bot.py")],
            cwd=str(OPS),
            env={**os.environ, "HYGIENE_APPLY": os.environ.get("HYGIENE_APPLY", "0")},
            check=False,
        )
    except Exception as exc:
        print(f"[sovereign] hygiene skipped: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
