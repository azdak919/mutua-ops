#!/usr/bin/env python3
"""Mutua Forge — automated governance structure checks (non-legal)."""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDIO = Path(
    __import__("os").environ.get(
        "MUTUA_STUDIO_ROOT", ROOT.parent / "mutua-studio"
    )
).resolve()
SPEC = Path(
    __import__("os").environ.get(
        "MUTUA_SPEC_ROOT", ROOT.parent / "mutua-spec"
    )
).resolve()
FIX = STUDIO / "fixtures" / "governance"


def load_engine():
    # Run via node for JS engine fidelity
    return None


def main() -> int:
    errors = []
    schemas = [
        SPEC / "schemas" / "governance" / "common.json",
        SPEC / "schemas" / "governance" / "organization-model.json",
        SPEC / "schemas" / "governance" / "resilience-report.json",
    ]
    for s in schemas:
        if not s.exists():
            errors.append(f"missing schema {s}")
            continue
        try:
            json.loads(s.read_text(encoding="utf-8"))
        except Exception as e:
            errors.append(f"invalid schema {s}: {e}")

    engine = STUDIO / "web" / "assets" / "governance" / "mutua-governance-engine.js"
    master = STUDIO / "web" / "assets" / "governance" / "governance-document-assembler.js"
    if not engine.exists():
        errors.append("missing governance engine JS")
    if not master.exists():
        errors.append("missing master document assembler JS")

    forbidden = ["ULaVoile", "Université Laval", "régate", "ULaval", "ulavoile"]
    for p in list(FIX.glob("*.json")) + [engine]:
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for f in forbidden:
            if f.lower() in text.lower():
                errors.append(f"forbidden reference {f!r} in {p}")

    required_fixtures = [
        "fixture-simple-coop",
        "fixture-staggered-elections",
        "fixture-delegation-conflict",
        "fixture-quorum-collapse",
        "fixture-board-mass-resignation",
        "fixture-disciplinary-appeal",
        "fixture-emergency-ratification",
        "fixture-mission-capture",
        "fixture-policy-vs-charter",
        "fixture-dissolution",
        "fixture-cooperative-du-phare",
    ]
    for name in required_fixtures:
        if not (FIX / f"{name}.json").exists():
            errors.append(f"missing fixture {name}")

    # Node runner for scenarios
    runner = Path(__file__).with_name("run_document_assembler_tests.mjs")
    if not runner.exists():
        runner = Path(__file__).with_name("run_resilience_node.mjs")
    if runner.exists():
        import subprocess
        r = subprocess.run(
            ["node", str(runner)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        if r.returncode != 0:
            errors.append("resilience node runner failed: " + (r.stderr or r.stdout)[:500])
        else:
            print(r.stdout.strip())

    if errors:
        print("FAIL", len(errors))
        for e in errors:
            print(" ", e)
        return 1
    print(f"OK governance-schema-guard fixtures={len(required_fixtures)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
