#!/usr/bin/env python3
"""
check_pack_isolation.py — CI guard: Core + local particularities.

Fails if:
  - A non-QC pack carries QC fingerprints (C-67.2, objet note, Charte, 10% floor)
  - A non-ON pack carries Ontario “objects” article note
  - runtime-packs missing Core-safe empty missionLegalNote on generics
  - live packs missing required constraint keys
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKS_PATH = ROOT / "web" / "assets" / "jurisdictions" / "runtime-packs.json"


def main() -> int:
    if not PACKS_PATH.exists():
        print(f"[FAIL] missing {PACKS_PATH} — run generate_g20_runtime.py", file=sys.stderr)
        return 1

    data = json.loads(PACKS_PATH.read_text(encoding="utf-8"))
    packs = data.get("packs") or data
    errors: list[str] = []

    for key, pack in packs.items():
        note = pack.get("missionLegalNote") or ""
        c = pack.get("constraints") or {}

        if key != "qc":
            if "C-67.2" in note or "objet" in note.lower():
                errors.append(f"{key}: QC objet/C-67.2 note leaked into missionLegalNote")
            if c.get("reserveMinPercent") == 10 and key not in ("qc",):
                # only qc should default to 10 unless explicitly set later
                errors.append(f"{key}: unexpected reserveMinPercent=10 (QC floor)")
            if c.get("languageCharter") and key != "qc":
                errors.append(f"{key}: languageCharter=True outside QC")
            if c.get("solidarityMinClasses", 0) >= 2 and key != "qc":
                errors.append(f"{key}: solidarityMinClasses>=2 outside QC (verify intentional)")

        if key != "on":
            if "Ontario" in note and "objects" in note:
                errors.append(f"{key}: Ontario objects note leaked")

        # Generics must not invent synonym notes
        if key not in ("qc", "on") and note.strip():
            # allow empty only for non-verified; if non-empty must be intentional
            # currently only qc/on allowed non-empty
            errors.append(f"{key}: unexpected non-empty missionLegalNote (only qc/on verified)")

        # Core-safe: no pack may disable reserve intent at pack level
        # (compiler IR always requires reserve; pack only adds local floors)
        if "constraints" not in pack:
            errors.append(f"{key}: missing constraints object")

    if errors:
        print(f"[FAIL] pack isolation: {len(errors)} issue(s)")
        for e in errors:
            print(" -", e)
        return 1

    print(f"[OK] pack isolation — {len(packs)} packs checked (qc/on notes only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
