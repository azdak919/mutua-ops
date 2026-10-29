#!/usr/bin/env python3
"""
check_pack_isolation.py — CI guard: Core + local particularities.

Fails if:
  - A non-QC pack carries QC fingerprints (C-67.2, objet note, Charte, 10% floor)
  - A non-ON pack carries Ontario “objects” article note
  - per-leaf packs missing Core-safe empty missionLegalNote on generics
  - live packs missing required constraint keys
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import os
_OPS = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("MUTUA_STUDIO_ROOT", _OPS.parent / "mutua-studio")).resolve()
REGISTRY_PATH = ROOT / "web" / "assets" / "jurisdictions" / "registry.json"


def main() -> int:
    if not REGISTRY_PATH.exists():
        print(f"[FAIL] missing {REGISTRY_PATH} — run build_global_registry_and_packs.py", file=sys.stderr)
        return 1

    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    packs = {}
    for entry in registry.get("jurisdictions") or []:
        key = entry.get("id")
        rel = (entry.get("pack") or {}).get("path")
        if not key or not rel:
            continue
        pack_path = ROOT / "web" / "assets" / "jurisdictions" / rel
        if not pack_path.exists():
            print(f"[FAIL] missing {pack_path}", file=sys.stderr)
            return 1
        packs[key] = json.loads(pack_path.read_text(encoding="utf-8"))
    errors: list[str] = []

    for key, pack in packs.items():
        note = pack.get("missionLegalNote") or ""
        c = pack.get("constraints") or {}

        types = pack.get("types") or []
        type_ids = {str(t.get("id") or "") for t in types if isinstance(t, dict)}

        is_qc = key in ("ca-qc", "qc")
        is_on = key in ("ca-on", "on")
        if not is_qc:
            if "C-67.2" in note or "objet" in note.lower():
                errors.append(f"{key}: QC objet/C-67.2 note leaked into missionLegalNote")
            if c.get("reserveMinPercent") == 10:
                # only ca-qc should default to 10 unless explicitly set later
                errors.append(f"{key}: unexpected reserveMinPercent=10 (QC floor)")
            if c.get("languageCharter"):
                errors.append(f"{key}: languageCharter=True outside QC")
            if c.get("solidarityMinClasses", 0) >= 2:
                errors.append(f"{key}: solidarityMinClasses>=2 outside QC (verify intentional)")
            # QC statutory type ids must not be the only catalogue elsewhere
            qc_triad = {"travailleurs", "consommateurs", "solidarite"}
            if type_ids and type_ids <= qc_triad and len(type_ids) == 3:
                errors.append(f"{key}: QC statutory type triad (travailleurs/consommateurs/solidarite) leaked")
            for t in types:
                if not isinstance(t, dict):
                    continue
                blob = " ".join(str(t.get(x) or "") for x in ("label", "hint"))
                if "québec" in blob.lower() or "c-67.2" in blob.lower() or "loi du québec" in blob.lower():
                    errors.append(f"{key}: QC-specific wording in type option {t.get('id')}")

        if not is_on:
            if "Ontario" in note and "objects" in note:
                errors.append(f"{key}: Ontario objects note leaked")

        # Generics must not invent synonym notes
        if not is_qc and not is_on and note.strip():
            # allow empty only for non-verified; if non-empty must be intentional
            # currently only ca-qc / ca-on allowed non-empty
            errors.append(f"{key}: unexpected non-empty missionLegalNote (only ca-qc/ca-on verified)")

        # Core-safe: no pack may disable reserve intent at pack level
        # (compiler IR always requires reserve; pack only adds local floors)
        if "constraints" not in pack:
            errors.append(f"{key}: missing constraints object")

        # Mutua survey: every pack must ship local place examples (auto from generate_global_runtime)
        ex = pack.get("examples")
        if not isinstance(ex, dict) or not (ex.get("cities") or ex.get("name")):
            errors.append(f"{key}: missing examples.cities/name (run build_pack_projections.py)")
        else:
            # Cross-bleed guard: Ontario-only place names outside Canada
            blob = " ".join(
                str(ex.get(k) or "")
                for k in ("cities", "name", "activity")
            ) + " " + " ".join(str(r) for r in (ex.get("regions") or []))
            path = str(pack.get("path") or key)
            is_ca = path.upper().startswith("CA") or key.startswith("ca-") or key in (
                "on", "qc", "mb", "bc", "ab", "sk", "fed",
            )
            if not is_ca and (
                "Thunder Bay" in blob
                or "Northern Ontario" in blob
                or "Greater Toronto Area" in blob
            ):
                errors.append(f"{key}: Ontario place examples leaked into pack.examples")
            # Australia states must not show Canadian cities
            if path.upper().startswith(("AU/", "AUS/")) and (
                "Toronto" in blob or "Montréal" in blob or "Montreal" in blob or "Winnipeg" in blob
            ):
                errors.append(f"{key}: non-Australian city in examples")
        # Types catalogue required
        if not types:
            errors.append(f"{key}: empty types catalogue")

    if errors:
        print(f"[FAIL] pack isolation: {len(errors)} issue(s)")
        for e in errors:
            print(" -", e)
        return 1

    print(f"[OK] pack isolation — {len(packs)} packs checked (qc/on notes only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
