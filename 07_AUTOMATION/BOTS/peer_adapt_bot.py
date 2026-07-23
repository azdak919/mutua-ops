#!/usr/bin/env python3
"""
peer_adapt_bot.py — When a local leaf changes, keep ALL territories Studio-equal.

Problem it solves:
  You improve CA/QC (types, members, journey). Other leaves must still open the
  same question-led Studio path without becoming second-class.

Actions:
  1. Discover every jurisdiction leaf (REF/BLUEPRINT or existing form_options)
  2. Complete/normalize form_options via peer_contract (types + defaultMembers by IR)
  3. Rebuild pack projections + global registry + hub UI projections
  4. Validate every pack against the peer Studio contract
  5. Emit report JSON

Does not invent local law text. Does not auto-merge substance.
Respects BOTS_KILL_SWITCH.

Manual:
  python3 07_AUTOMATION/BOTS/peer_adapt_bot.py
  PEER_ADAPT_APPLY=1  # write form_options + rebuild (default 1 when run in CI/workflow)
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

from peer_contract import (  # noqa: E402
    complete_form_options,
    validate_pack_peer_contract,
)

JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", OPS.parent / "mutua-jurisdictions")).resolve()
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", OPS.parent / "mutua-studio")).resolve()
HUB = Path(os.environ.get("MUTUA_HUB_ROOT", OPS.parent / "mutua")).resolve()
# Prefer full hub checkout when worktree is empty
if not (HUB / "assets" / "design-system" / "mutua.css").exists():
    alt = Path.home() / "VisualCode" / "mutua"
    if (alt / "assets" / "design-system" / "mutua.css").exists():
        HUB = alt

LOGS = OPS / "07_AUTOMATION" / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

SKIP = {"TEMPLATE", "00_CORE", ".git", "registry", "releases"}


def kill_switch() -> bool:
    if os.environ.get("MUTUA_BOTS_DISABLED") == "1":
        return True
    p = OPS / ".github" / "BOTS_KILL_SWITCH"
    return p.exists() and p.read_text(encoding="utf-8").strip().upper() == "ON"


def discover_leaves() -> list[str]:
    """Jurisdiction roots only (not REF/ blueprints nested folders)."""
    leaves: set[str] = set()
    if not JUR.is_dir():
        return []
    for bp in JUR.rglob("REF/BLUEPRINT.json"):
        if any(part in SKIP or part == "REF" for part in bp.parts):
            # still use parent of REF as leaf
            pass
        if "TEMPLATE" in bp.parts or "REF" in bp.parts[:-2]:
            # skip nested junk
            pass
        # leaf = directory that contains REF/
        if bp.parent.name != "REF":
            continue
        if any(part in SKIP for part in bp.parts):
            continue
        rel = bp.parent.parent.relative_to(JUR)
        leaves.add(str(rel).replace("\\", "/"))
    for fo in JUR.rglob("form_options.json"):
        if any(part in SKIP or part == "REF" for part in fo.parts):
            continue
        if fo.parent.name == "REF":
            continue
        rel = fo.parent.relative_to(JUR)
        leaves.add(str(rel).replace("\\", "/"))
    return sorted(leaves)


def adapt_leaf(leaf_rel: str, apply: bool) -> dict:
    root = JUR / leaf_rel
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
    changed = new_text != old_text
    if apply and changed:
        fo_path.parent.mkdir(parents=True, exist_ok=True)
        fo_path.write_text(new_text, encoding="utf-8")
        state_dir = root / ".bot_state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "peer_adapt_state.json").write_text(
            json.dumps(
                {
                    "bot": "peer_adapt",
                    "leaf": leaf_rel,
                    "last_run": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    "note": "form_options normalized for peer Studio journey",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    return {
        "leaf": leaf_rel,
        "changed": changed,
        "types": len(completed.get("cooperative_types") or []),
        "had_file": fo_path.exists() or changed,
    }


def run_builds() -> int:
    env = os.environ.copy()
    env["MUTUA_OPS_ROOT"] = str(OPS)
    env["MUTUA_JURISDICTIONS_ROOT"] = str(JUR)
    env["MUTUA_STUDIO_ROOT"] = str(STUDIO)
    env["MUTUA_HUB_ROOT"] = str(HUB)
    if (OPS.parent / "mutua-spec").is_dir():
        env.setdefault("MUTUA_SPEC_ROOT", str(OPS.parent / "mutua-spec"))
    steps = [
        [sys.executable, str(OPS / "scripts" / "build_pack_projections.py"), "--skip-scaffold"],
        [sys.executable, str(OPS / "scripts" / "build_global_registry_and_packs.py")],
    ]
    if (HUB / "assets" / "design-system" / "mutua.css").exists():
        steps.append([sys.executable, str(OPS / "scripts" / "build_ui_projections.py")])
    for cmd in steps:
        print("[peer-adapt] run", " ".join(cmd[-2:]))
        r = subprocess.run(cmd, cwd=str(OPS), env=env)
        if r.returncode != 0:
            print(f"[peer-adapt] FAIL exit {r.returncode}", file=sys.stderr)
            return r.returncode
    return 0


def validate_all_packs() -> list[str]:
    errs: list[str] = []
    packs_root = STUDIO / "public" / "packs"
    if not packs_root.is_dir():
        return ["packs directory missing"]
    for d in sorted(packs_root.iterdir()):
        if not d.is_dir():
            continue
        man_path = d / "manifest.json"
        if not man_path.exists():
            errs.append(f"{d.name}: no manifest")
            continue
        try:
            man = json.loads(man_path.read_text(encoding="utf-8"))
            leaf = man.get("leafId") or d.name
            ver = man.get("current")
            pack_path = d / f"{leaf}@{ver}.json"
            if not pack_path.exists():
                cands = [p for p in d.glob("*.json") if p.name != "manifest.json"]
                pack_path = cands[0] if cands else pack_path
            pack = json.loads(pack_path.read_text(encoding="utf-8"))
            errs.extend(validate_pack_peer_contract(pack))
        except Exception as exc:
            errs.append(f"{d.name}: {exc}")
    return errs


def main() -> int:
    if kill_switch():
        print("[peer-adapt] kill-switch ON — no-op")
        return 0

    apply = os.environ.get("PEER_ADAPT_APPLY", "1") == "1"
    leaves = discover_leaves()
    print(f"[peer-adapt] leaves={len(leaves)} apply={apply}")
    results = [adapt_leaf(leaf, apply) for leaf in leaves]
    changed = [r for r in results if r["changed"]]
    print(f"[peer-adapt] form_options updated={len(changed)}")
    for r in changed[:20]:
        print(f"  ~ {r['leaf']} types={r['types']}")

    if apply:
        code = run_builds()
        if code != 0:
            return code

    errors = validate_all_packs()
    report = {
        "schema_version": "1",
        "bot": "peer_adapt",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "leaves": len(leaves),
        "form_options_changed": len(changed),
        "changed_leaves": [r["leaf"] for r in changed],
        "pack_errors": errors,
        "ok": len(errors) == 0,
        "notes": [
            "Local leaf edits are normalized to the peer Studio contract.",
            "Membership composition is derived from type IR (worker/user/multi).",
            "Studio journey is pack-driven; no jurisdiction is special-cased in UI.",
        ],
    }
    out = LOGS / "peer-adapt-latest.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[peer-adapt] wrote {out}")
    print(f"[peer-adapt] pack_errors={len(errors)}")
    for e in errors[:30]:
        print(f"  ! {e}")
    if errors:
        return 1
    print("[peer-adapt] OK — all packs peer-ready for question-led Studio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
