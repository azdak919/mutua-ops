#!/usr/bin/env python3
from __future__ import annotations
import hashlib, json, sys, os
from pathlib import Path

OPS = Path(os.environ.get("MUTUA_OPS_ROOT", Path(__file__).resolve().parents[1]))
JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", OPS.parent / "mutua-jurisdictions"))
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", OPS.parent / "mutua-studio"))


def content_hash(body: dict) -> str:
    unsigned = {k: v for k, v in body.items() if k != "contentHash"}
    raw = json.dumps(unsigned, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def main() -> int:
    errors = []
    reg_path = JUR / "registry" / "registry.json"
    if not reg_path.exists():
        print("FAIL missing", reg_path)
        return 1
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    juris = reg.get("jurisdictions") or []
    if len(juris) < 1:
        errors.append("expected at least 1 jurisdiction")

    blob = json.dumps(reg)
    if "G20" in blob or "g20" in blob:
        errors.append("registry still contains G20 markers")

    for j in juris:
        for req in ("id", "grade", "leaf_path", "pack"):
            if req not in j:
                errors.append(f"{j.get('id')}: missing {req}")
        if j.get("grade") != "SX":
            pub = j.get("publication") or {}
            if pub.get("visible_in_atlas") is False:
                errors.append(f"{j.get('id')}: published grade hidden from Atlas")

        pack_rel = (j.get("pack") or {}).get("path") or ""
        candidates = [
            STUDIO / "public" / pack_rel,
            STUDIO / "web" / "assets" / "jurisdictions" / pack_rel,
        ]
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
        if body.get("leafId") != j.get("id") or body.get("key") != j.get("id"):
            errors.append(f"{j.get('id')}: leafId/key mismatch")
        if body.get("schemaVersion") != 1:
            errors.append(f"{j.get('id')}: incompatible schemaVersion")
        if not str(body.get("specVersion") or "").startswith("1."):
            errors.append(f"{j.get('id')}: incompatible Standard version")
        if body.get("contentHash") != content_hash(body):
            errors.append(f"{j.get('id')}: computed content hash mismatch")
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
        readiness = body.get("runtimeReadiness") or {}
        registry_readiness = (j.get("pack") or {}).get("readiness") or {}
        if readiness != registry_readiness:
            errors.append(f"{j.get('id')}: Registry/pack readiness mismatch")
        if readiness.get("status") not in ("ready", "incomplete"):
            errors.append(f"{j.get('id')}: invalid runtime readiness")
        if body.get("usableInStudio") != (readiness.get("status") == "ready"):
            errors.append(f"{j.get('id')}: usableInStudio contradicts runtime readiness")
        if j.get("grade") != "SX" and readiness.get("status") != "ready":
            errors.append(f"{j.get('id')}: peer leaf must be Studio-ready")
        if j.get("grade") not in ("peer", "SX", "S0", "S1", "S2", "S3"):
            errors.append(f"{j.get('id')}: unexpected grade {j.get('grade')}")
        manifest_path = path.parent / "manifest.json"
        if not manifest_path.exists():
            errors.append(f"{j.get('id')}: missing leaf manifest")
        else:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            current = next(
                (v for v in manifest.get("versions", []) if v.get("version") == manifest.get("current")),
                None,
            )
            if manifest.get("leafId") != j.get("id") or not current:
                errors.append(f"{j.get('id')}: invalid leaf manifest")
            elif current.get("contentHash") != body.get("contentHash") or current.get("file") != path.name:
                errors.append(f"{j.get('id')}: manifest does not match pack")

    qc_entry = next((j for j in juris if j.get("leaf_path") == "CA/QC"), None)
    if not qc_entry or qc_entry.get("id") != "ca-qc":
        errors.append("CA/QC: canonical leafId must be ca-qc (hierarchical, like au-nsw)")
    elif (qc_entry.get("pack") or {}).get("readiness", {}).get("status") != "ready":
        errors.append("CA/QC: runtime pack must be ready")
    qc_options_path = JUR / "CA" / "QC" / "form_options.json"
    if qc_options_path.exists():
        qc_options = json.loads(qc_options_path.read_text(encoding="utf-8"))
        if qc_options.get("schema_version") != "1.0":
            errors.append("CA/QC: missing form options schema version")
        inherits = qc_options.get("inherits")
        if inherits:
            inherited = (qc_options_path.parent / inherits).resolve()
            if not inherited.exists():
                errors.append(f"CA/QC: broken form options inheritance path {inherited}")
        type_ids = {t.get("id") for t in qc_options.get("cooperative_types", [])}
        expected_qc_types = {
            "producteurs",
            "consommateurs",
            "travail",
            "travailleurs_actionnaire",
            "solidarite",
        }
        if type_ids != expected_qc_types:
            errors.append(f"CA/QC: incomplete legal type catalogue {sorted(type_ids)}")
        if len(qc_options.get("regions") or []) != 17:
            errors.append("CA/QC: expected 17 administrative regions")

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
        f"no_monolith no_cosl no_g20 readiness_explicit"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
