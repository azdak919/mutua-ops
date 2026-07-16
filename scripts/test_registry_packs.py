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
    if len(juris) != 38:
        errors.append(f"expected 38 jurisdictions, got {len(juris)}")
    for j in juris:
        for req in ("id", "grade", "leaf_path", "pack"):
            if req not in j:
                errors.append(f"{j.get('id')}: missing {req}")
        pack_rel = (j.get("pack") or {}).get("path") or ""
        candidates = [STUDIO / "public" / pack_rel, STUDIO / "web" / "assets" / "jurisdictions" / pack_rel]
        if not any(c.exists() for c in candidates):
            errors.append(f"{j.get('id')}: pack missing {pack_rel}")
        else:
            path = next(c for c in candidates if c.exists())
            body = json.loads(path.read_text(encoding="utf-8"))
            if body.get("contentHash") and j.get("pack", {}).get("content_hash"):
                if body["contentHash"] != j["pack"]["content_hash"]:
                    errors.append(f"{j.get('id')}: hash mismatch")
            if body.get("grade") != j.get("grade"):
                errors.append(f"{j.get('id')}: grade mismatch")
            if "license" not in body:
                errors.append(f"{j.get('id')}: missing license metadata")
    comp = (STUDIO / "web" / "assets" / "compiler" / "mutua-compiler.js").read_text(encoding="utf-8")
    if "Loi sur les coopératives (RLRQ" in comp:
        errors.append("compiler still hardcodes QC statute pack text")
    if "const PACKS = {};" not in comp:
        errors.append("compiler PACKS not emptied")
    for s in (STUDIO / "web").glob("generate-mutua-charter*.html"):
        txt = s.read_text(encoding="utf-8")
        if "location.replace" not in txt and "refresh" not in txt:
            errors.append(f"{s.name} not redirect")
    if errors:
        print("FAIL", len(errors))
        for e in errors[:50]:
            print(" ", e)
        return 1
    print(f"OK registry={len(juris)} counts={reg.get('counts')}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
