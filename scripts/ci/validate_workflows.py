#!/usr/bin/env python3
from __future__ import annotations
import sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"

def active_lines(text: str) -> str:
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            continue
        if "grep" in s and ("03_" in s or "mutua-org" in s or "forbidden" in s):
            continue
        if "forbidden marker" in s or "legacy marker" in s:
            continue
        out.append(line)
    return "\n".join(out)

def main() -> int:
    errors = []
    files = sorted(WF.glob("*.yml"))
    for path in files:
        text = path.read_text(encoding="utf-8")
        try:
            list(yaml.safe_load_all(text))
        except Exception as exc:
            errors.append(f"{path.name}: YAML error: {exc}")
            continue
        body = active_lines(text)
        # Split literals so a repo-health grep of this file is not a hit.
        forbidden = ("03_JURI" + "SDICTIONS", "mutua-" + "org")
        for bad in forbidden:
            if bad in body:
                errors.append(f"{path.name}: forbidden marker {bad!r} in active config")
        bots = {
            "concordance-bot.yml", "language-compliance-bot.yml",
            "intent-propagation-bot.yml", "release-bot.yml",
            "global-runtime.yml", "meta-bot.yml", "repo-health-bot.yml",
        }
        if path.name in bots and "assert_roots.sh" not in text:
            errors.append(f"{path.name}: missing assert_roots.sh")
        if path.name in bots and "MUTUA_JURISDICTIONS_ROOT" not in text:
            errors.append(f"{path.name}: missing MUTUA_JURISDICTIONS_ROOT")
    if errors:
        print("FAIL")
        for e in errors:
            print(" ", e)
        return 1
    print(f"OK — {len(files)} workflow files valid")
    return 0

if __name__ == "__main__":
    sys.exit(main())
