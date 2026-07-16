#!/usr/bin/env python3
from __future__ import annotations
import json, sys, os
from pathlib import Path

OPS = Path(os.environ.get("MUTUA_OPS_ROOT", Path(__file__).resolve().parents[1]))
JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", OPS.parent / "mutua-jurisdictions"))
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", OPS.parent / "mutua-studio"))

def main() -> int:
    errors = []
    reg_path = JUR / "registry" / "registry.json"
    if not reg_path.exists():
        print("FAIL missing", reg_path); return 1
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    juris = reg.get("jurisdictions") or []
    if len(juris) < 1:
        errors.append("expected at least 1 jurisdiction")

    # No G20 architecture in active registry notes
    blob = json.dumps(reg)
    if "G20" in blob or "g20" in blob:
        errors.append("registry still contains G20 markers")

    for j in juris:
        for req in ("id", "grade", "leaf_path", "pack"):
            if req not in j:
                errors.append(f"{j.get('id')}: missing {req}")
        # Access rule: non-SX must be studio-visible
        if j.get("grade") != "SX":
            pub = j.get("publication") or {}
            if pub.get("visible_in_studio") is False:
                errors.append(f"{j.get('id')}: S0–S3 must be usable in Studio (visible_in_studio false)")
            if pub.get("visible_in_atlas") is False:
                errors.append(f"{j.get('id')}: published grade hidden from Atlas")

        pack_rel = (j.get("pack") or {}).get("path") or ""
        candidates = [STUDIO / "public" / pack_rel, STUDIO / "web" / "assets" / "jurisdictions" / pack_rel]
        if not any(c.exists() for c in candidates):
            errors.append(f"{j.get('id')}: pack missing {pack_rel}")
            continue
        path = next(c for c in candidates if c.exists())
        raw = path.read_text(encoding="utf-8")
        if "COSL" in raw:
            errors.append(f"{j.get('id')}: pack still contains COSL")
        if "G20" in raw or '"g20"' in raw:
            errors.append(f"{j.get('id')}: pack still contains G20")
        body = json.loads(raw)
        if body.get("contentHash") and j.get("pack", {}).get("content_hash"):
            if body["contentHash"] != j["pack"]["content_hash"]:
                errors.append(f"{j.get('id')}: hash mismatch")
        if body.get("grade") != j.get("grade"):
            errors.append(f"{j.get('id')}: grade mismatch")
        if "licenses" not in body:
            errors.append(f"{j.get('id')}: missing licenses matrix")
        types = body.get("types") or []
        if not types:
            errors.append(f"{j.get('id')}: pack has empty types (Studio form would be unusable)")
        if body.get("usableInStudio") is False and body.get("grade") != "SX":
            errors.append(f"{j.get('id')}: usableInStudio false for non-SX")

    # No G20 source files
    if (JUR / "G20_REGISTRY.json").exists():
        errors.append("G20_REGISTRY.json still present")
    if (OPS / "scripts" / "generate_g20_runtime.py").exists():
        errors.append("generate_g20_runtime.py still present")
    if (OPS / ".github" / "workflows" / "g20-runtime.yml").exists():
        errors.append("g20-runtime.yml still present")

    comp = (STUDIO / "web" / "assets" / "compiler" / "mutua-compiler.js").read_text(encoding="utf-8")
    if "const PACKS = {};" not in comp:
        errors.append("compiler PACKS not emptied")
    if "Loi sur les coopératives (RLRQ" in comp:
        errors.append("compiler hardcodes QC statute")
    mono = STUDIO / "web" / "assets" / "jurisdictions" / "runtime-packs.json"
    if mono.exists():
        errors.append("deprecated runtime-packs.json still present")

    if errors:
        print("FAIL", len(errors))
        for e in errors[:50]:
            print(" ", e)
        return 1
    print(
        f"OK registry={len(juris)} counts={reg.get('counts')} "
        f"no_monolith no_cosl no_g20 studio_usable"
    )
    return 0

if __name__ == "__main__":
    sys.exit(main())
