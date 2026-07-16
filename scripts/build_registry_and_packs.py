#!/usr/bin/env python3
"""
Build Mutua Atlas Registry + per-jurisdiction versioned packs.

Registry = catalogue only (no legal rules as SSOT).
Packs = derived projections from leaf metadata + prior runtime fields.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

OPS = Path(os.environ.get("MUTUA_OPS_ROOT", Path(__file__).resolve().parents[1])).resolve()
JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", OPS.parent / "mutua-jurisdictions")).resolve()
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", OPS.parent / "mutua-studio")).resolve()
SPEC = Path(os.environ.get("MUTUA_SPEC_ROOT", OPS.parent / "mutua-spec")).resolve()

G20 = JUR / "G20_REGISTRY.json"
RUNTIME_IN = STUDIO / "web" / "assets" / "jurisdictions" / ".runtime-packs.ephemeral.json"
OUT_REG_CANON = JUR / "registry" / "registry.json"
OUT_PUBLIC = STUDIO / "public"
OUT_REG_PUBLIC = OUT_PUBLIC / "registry" / "index.json"
OUT_PACKS = OUT_PUBLIC / "packs"
# Also mirror under web/assets for existing relative paths during transition
OUT_ASSETS = STUDIO / "web" / "assets" / "jurisdictions"

# Live handbook modules (deep) → S2; others scaffold → S0 unless form_options present → S1
LIVE_KEYS = {"qc", "on", "mb", "bc"}


def path_to_id(path: str) -> str:
    parts = path.strip("/").split("/")
    if len(parts) == 1:
        return parts[0].lower()
    # CA/QC → ca-qc; AU/NSW → au-nsw; EU/SCE → eu-sce
    return "-".join(p.lower() for p in parts)


def grade_for(key: str, leaf_status: str, leaf_path: Path) -> str:
    if leaf_status in ("deprecated", "sx"):
        return "SX"
    if key in LIVE_KEYS or leaf_status == "live":
        return "S2"
    if (leaf_path / "form_options.json").exists():
        return "S1"
    if leaf_status in ("scaffold", "planned", "draft"):
        return "S0"
    return "S0"


def content_hash(obj: object) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def git_head(repo: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
    except Exception:
        return "unknown"


def load_runtime_packs() -> dict:
    if RUNTIME_IN.exists():
        data = json.loads(RUNTIME_IN.read_text(encoding="utf-8"))
        return data.get("packs") or data
    # Generate via existing script
    env = os.environ.copy()
    env["MUTUA_OPS_ROOT"] = str(OPS)
    env["MUTUA_JURISDICTIONS_ROOT"] = str(JUR)
    env["MUTUA_STUDIO_ROOT"] = str(STUDIO)
    env["MUTUA_SPEC_ROOT"] = str(SPEC)
    subprocess.run(
        [sys.executable, str(OPS / "scripts" / "generate_g20_runtime.py"), "--skip-scaffold"],
        cwd=str(OPS),
        env=env,
        check=False,
    )
    if RUNTIME_IN.exists():
        data = json.loads(RUNTIME_IN.read_text(encoding="utf-8"))
        return data.get("packs") or data
    return {}


def main() -> int:
    if not G20.exists():
        print(f"FAIL: missing {G20}", file=sys.stderr)
        return 1
    g20 = json.loads(G20.read_text(encoding="utf-8"))
    runtime = load_runtime_packs()
    source_commit = git_head(JUR)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today = now[:10]

    jurisdictions = []
    packs_written = 0

    OUT_PACKS.mkdir(parents=True, exist_ok=True)
    OUT_REG_PUBLIC.parent.mkdir(parents=True, exist_ok=True)
    OUT_REG_CANON.parent.mkdir(parents=True, exist_ok=True)
    OUT_ASSETS.mkdir(parents=True, exist_ok=True)

    for member in g20.get("members") or []:
        g20_id = member.get("g20_id") or member.get("id") or ""
        country_name = member.get("name_local") or member.get("name") or g20_id
        country_en = member.get("name_en") or country_name
        for leaf in member.get("leaves") or []:
            path = leaf.get("path") or ""
            if not path:
                continue
            lid = path_to_id(path)
            # runtime key often matches lid (ca-qc) or short (qc)
            pack_src = runtime.get(lid) or runtime.get(lid.split("-")[-1]) or {}
            key = pack_src.get("key") or lid
            leaf_fs = JUR / path
            status_raw = leaf.get("status") or pack_src.get("status") or "scaffold"
            grade = grade_for(key, status_raw, leaf_fs)
            if grade == "SX":
                status = "deprecated"
            elif status_raw == "live":
                status = "active"
            elif status_raw in ("scaffold", "planned", "draft"):
                status = "scaffold"
            else:
                status = status_raw if status_raw in ("active", "stale", "unmaintained") else "scaffold"

            ver = "1.2.0" if grade == "S2" else ("0.8.0" if grade == "S1" else "0.1.0")
            last_verified = None
            # try bot state
            for st in leaf_fs.glob(".bot_state/*_state.json"):
                try:
                    js = json.loads(st.read_text(encoding="utf-8"))
                    last_verified = js.get("last_verified") or last_verified
                except Exception:
                    pass
            if not last_verified:
                last_verified = today if grade in ("S2", "S3") else None

            lang = leaf.get("lang") or pack_src.get("lang") or "en"
            names = {
                "en": leaf.get("name_en") or leaf.get("name") or path,
                lang: leaf.get("name_local") or leaf.get("name") or path,
            }
            if "fr" not in names and lang != "fr":
                names["fr"] = names["en"]

            # Build pack body (projection — not legal SSOT)
            pack_body = {
                "schemaVersion": 1,
                "leafId": key if re.match(r"^[a-z0-9-]+$", str(key)) else lid,
                "leafVersion": ver,
                "packVersion": ver,
                "specVersion": "1.0.0",
                "grade": grade,
                "sourceCommit": source_commit,
                "generatedAt": now,
                "lastVerified": last_verified,
                "status": status_raw,
                "path": path,
                "id": pack_src.get("id") or path.replace("/", "-"),
                "key": pack_src.get("key") or lid,
                "name": pack_src.get("name") or leaf.get("name") or path,
                "name_en": pack_src.get("name_en") or leaf.get("name_en") or names["en"],
                "countryName": pack_src.get("countryName") or country_name,
                "countryName_en": pack_src.get("countryName_en") or country_en,
                "law": pack_src.get("law")
                or {
                    "name": leaf.get("law_name") or "Local co-operative statute (verify)",
                    "source_url": leaf.get("source_url") or "",
                    "registry": pack_src.get("registry") or "",
                },
                "legalSources": [
                    {
                        "name": leaf.get("law_name") or "",
                        "url": leaf.get("source_url") or "",
                    }
                ],
                "lexicon": pack_src.get("lexicon") or {},
                "constraints": pack_src.get("constraints") or {},
                "formOptions": {},
                "types": pack_src.get("types") or [],
                "typeLabels": pack_src.get("typeLabels") or {},
                "missionLegalNote": pack_src.get("missionLegalNote") or "",
                "examples": pack_src.get("examples") or {},
                "coverage": {
                    "has_concordance": (leaf_fs / "CONCORDANCE.md").exists(),
                    "has_statuts": (leaf_fs / "STATUTS_TYPE.md").exists(),
                    "has_intent_map": (leaf_fs / "INTENT_MAP.md").exists(),
                    "has_form_options": (leaf_fs / "form_options.json").exists(),
                },
                "templates": {},
                "lang": lang,
                "langDefault": pack_src.get("langDefault") or lang,
                "uiLang": pack_src.get("uiLang") or lang,
                "fieldReady": grade in ("S2", "S3"),
                "disclaimerLevel": "standard" if grade in ("S2", "S3") else "draft",
                "hierarchy": pack_src.get("hierarchy") or "local_law_first_then_core",
                "licenses": {
                    "jurisdictionKnowledge": "CC-BY-SA-4.0",
                    "templates": "CC-BY-4.0",
                    "schemas": "Apache-2.0",
                    "software": "MPL-2.0",
                    "thirdPartyMaterials": "SEE-THIRD-PARTY-NOTICES",
                },
                "attribution": "Based on Mutua — see https://github.com/azdak919/mutua/blob/main/LICENSING.md",
                "matrix_url": "https://github.com/azdak919/mutua/blob/main/LICENSING.md",
                "publication": {
                    "visible_in_atlas": grade != "SX",
                    "visible_in_studio": grade != "SX",
                },
            }
            # form options if present
            fo = leaf_fs / "form_options.json"
            if fo.exists():
                try:
                    pack_body["formOptions"] = json.loads(fo.read_text(encoding="utf-8"))
                except Exception:
                    pass

            pack_body["contentHash"] = content_hash(
                {k: v for k, v in pack_body.items() if k != "contentHash"}
            )

            pack_id = pack_body["leafId"]
            pack_dir = OUT_PACKS / pack_id
            pack_dir.mkdir(parents=True, exist_ok=True)
            fname = f"{pack_id}@{ver}.json"
            pack_path = pack_dir / fname
            pack_path.write_text(json.dumps(pack_body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            # leaf manifest
            leaf_manifest = {
                "leafId": pack_id,
                "current": ver,
                "versions": [
                    {
                        "version": ver,
                        "file": fname,
                        "contentHash": pack_body["contentHash"],
                        "grade": grade,
                        "generatedAt": now,
                    }
                ],
            }
            (pack_dir / "manifest.json").write_text(
                json.dumps(leaf_manifest, indent=2) + "\n", encoding="utf-8"
            )
            # also under assets for Pages relative to web/
            assets_pack = OUT_ASSETS / "packs" / pack_id
            assets_pack.mkdir(parents=True, exist_ok=True)
            (assets_pack / fname).write_text(pack_path.read_text(encoding="utf-8"), encoding="utf-8")
            (assets_pack / "manifest.json").write_text(
                json.dumps(leaf_manifest, indent=2) + "\n", encoding="utf-8"
            )
            packs_written += 1

            country = path.split("/")[0] if "/" in path else path
            subdiv = path.split("/")[1] if "/" in path else None
            jurisdictions.append(
                {
                    "id": pack_id,
                    "country": country,
                    "subdivision": subdiv,
                    "names": names,
                    "deposit_languages": [lang],
                    "ui_languages": list({lang, "en", "fr"}),
                    "status": status,
                    "grade": grade,
                    "spec_compat": ">=1.0 <2.0",
                    "leaf_path": path,
                    "current_leaf_version": ver,
                    "current_pack_version": ver,
                    "last_verified": last_verified,
                    "maintainer_status": "maintained" if grade in ("S2", "S3") else "unknown",
                    "law_name": leaf.get("law_name") or "",
                    "source_url": leaf.get("source_url") or "",
                    "legal_system": leaf.get("legal_system") or pack_src.get("legal_system") or "",
                    "publication": {
                        "visible_in_atlas": grade != "SX",
                        "visible_in_studio": grade != "SX",
                    },
                    "pack": {
                        "path": f"packs/{pack_id}/{fname}",
                        "content_hash": pack_body["contentHash"],
                        "source_commit": source_commit,
                    },
                }
            )

    # sort by id
    jurisdictions.sort(key=lambda x: x["id"])

    registry = {
        "schema_version": "1",
        "github_owner": "azdak919",
        "generated_at": now,
        "notes": [
            "Registry is a catalogue only — not a source of legal rules.",
            "Legal truth lives in mutua-jurisdictions leaves.",
            "Packs are derived projections built by mutua-ops.",
        ],
        "counts": {
            "total": len(jurisdictions),
            "S0": sum(1 for j in jurisdictions if j["grade"] == "S0"),
            "S1": sum(1 for j in jurisdictions if j["grade"] == "S1"),
            "S2": sum(1 for j in jurisdictions if j["grade"] == "S2"),
            "S3": sum(1 for j in jurisdictions if j["grade"] == "S3"),
            "SX": sum(1 for j in jurisdictions if j["grade"] == "SX"),
        },
        "jurisdictions": jurisdictions,
    }

    OUT_REG_CANON.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_REG_PUBLIC.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT_ASSETS / "registry.json").write_text(
        json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Global packs manifest (derived index, not legal SSOT)
    global_manifest = {
        "schema_version": "1",
        "generated_at": now,
        "source_commit": source_commit,
        "packs": {
            j["id"]: {
                "grade": j["grade"],
                "version": j["current_pack_version"],
                "path": j["pack"]["path"],
                "content_hash": j["pack"]["content_hash"],
            }
            for j in jurisdictions
        },
    }
    (OUT_PUBLIC / "registry" / "packs-manifest.json").write_text(
        json.dumps(global_manifest, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_ASSETS / "packs-manifest.json").write_text(
        json.dumps(global_manifest, indent=2) + "\n", encoding="utf-8"
    )

    # Keep hub-index projection for Atlas UI (derived)
    hub = {
        "schema_version": "1",
        "generated_at": now,
        "live": [j for j in jurisdictions if j["grade"] in ("S2", "S3")],
        "draft": [j for j in jurisdictions if j["grade"] in ("S0", "S1")],
        "counts": registry["counts"],
    }
    # shape for existing index.html consumers
    def hub_card(j):
        return {
            "id": j.get("id", "").upper().replace("-", "-"),
            "key": j["id"],
            "name": j["names"].get("fr") or j["names"].get("en") or j["id"],
            "name_en": j["names"].get("en"),
            "country": j.get("country"),
            "law": j.get("law_name"),
            "grade": j["grade"],
            "status": j["status"],
            "last_verified": j.get("last_verified"),
            "generatorUrl": f"web/generate.html?jur={j['id']}",
            "path": j["leaf_path"],
        }

    hub_out = {
        "schema_version": "1",
        "generated_at": now,
        "live": [hub_card(j) for j in jurisdictions if j["grade"] in ("S2", "S3")],
        "draft": [hub_card(j) for j in jurisdictions if j["grade"] in ("S0", "S1")],
        "counts": registry["counts"],
    }
    (OUT_ASSETS / "hub-index.json").write_text(
        json.dumps(hub_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"[registry] jurisdictions={len(jurisdictions)} packs_written={packs_written}")
    print(f"[registry] wrote {OUT_REG_CANON}")
    print(f"[registry] wrote {OUT_REG_PUBLIC}")
    # Remove any monolith / ephemeral pack dump — Studio uses registry + per-leaf packs only
    for mono_name in ("runtime-packs.json", ".runtime-packs.ephemeral.json"):
        mono = OUT_ASSETS / mono_name
        if mono.exists():
            mono.unlink()
            print(f"[packs] removed {mono_name}")

    print(f"[packs] dir {OUT_PACKS}")
    return 0


if __name__ == "__main__":
    # fix pack_body_key bug - clean the false branch
    sys.exit(main())
