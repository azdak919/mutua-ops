#!/usr/bin/env python3
"""
founder_guard_bot.py — Detect founder-facing regressions and naming drift.

Triggered situations (focus group / peer equity):
  1. Grade ladder jargon (S0–S3) in public HTML/JS surfaces
  2. Forge / Status / Contribute leaked into primary nav
  3. TechnicalShell / machine-king copy in founder shell
  4. Canada leaf ids not hierarchical (CA/QC must be ca-qc like au-nsw)
  5. Stale short pack directories (packs/qc) when ca-qc exists
  6. Charter redirects still pointing at short jur=on / jur=qc
  7. pack-health still listing a Canadian short id (qc), not a country that
     shares the code (sk = Slovakia, leaf_path SK; Saskatchewan is ca-sk)

Does NOT auto-merge legal substance. Emits a report; with FOUNDER_GUARD_APPLY=1
can open a GitHub issue on mutua-ops when findings exist (optional).

Exit code 1 when findings are present (CI red).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BOTS = Path(__file__).resolve().parent
OPS = Path(os.environ.get("MUTUA_OPS_ROOT", BOTS.parents[1])).resolve()
ROOT = OPS.parent
HUB = Path(os.environ.get("MUTUA_HUB_ROOT", ROOT / "mutua" if (ROOT / "mutua").exists() else ROOT / "work")).resolve()
# Prefer sibling VisualCode hub if ecosystem worktree lacks design-system
if not (HUB / "assets" / "design-system" / "mutua.css").exists():
    alt = Path.home() / "VisualCode" / "mutua"
    if (alt / "assets" / "design-system" / "mutua.css").exists():
        HUB = alt
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", ROOT / "mutua-studio")).resolve()
JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", ROOT / "mutua-jurisdictions")).resolve()
LOGS = OPS / "07_AUTOMATION" / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

# --- Rules ---

# Uppercase S0–S3 only (do not match wizard step ids s1/s2/s3)
GRADE_RE = re.compile(
    r"(?<![#\w./-])S[0-3](?![\w-])|grade\s*ladder|promotions?\s+S[0-3]|grades?\s+S[0-3]"
)
# Allow mentions that explicitly forbid grades (anti-patterns documented)
GRADE_ALLOW_RE = re.compile(
    r"pas de jargon|no .*grade|without grade|sans.*grade|no founder-facing|"
    r"pas d.échelle|no product grade|peer equity|zéro grade|zero grade|"
    r"No S0|pas d.échelle de grades|soft transparency|not a rank|"
    r"No S0–S3|no S0-S3|S0–S3 founder",
    re.I,
)

TECH_SHELL_RE = re.compile(r"TechnicalShell", re.I)

# Primary nav must not list these for founders
NAV_FORBIDDEN = ("forge.html", "status.html", "contribute.html")

# Voice: institutional calm — not conversion / anxiety marketing
# (from maintainer feedback: prefer original short trust + dignified hero)
ANXIETY_MARKETING_RE = re.compile(
    r"Ce qui vous rassure|sans vous perdre|Passez de l.idée au dossier|"
    r"Vous hésitez encore|Je commence maintenant|soirée de fondateurs|"
    r"piège hiérarchique|Votre loi d.first|Votre loi d’abord|"
    r"esprit Mondragon|Impact collectif|grappes socio-économiques|"
    r"catalogue prêt pour démarrer|n.en ont pas besoin pour créer",
    re.I,
)

CA_SHORT = frozenset({"qc", "on", "mb", "bc", "ab", "sk", "fed"})
CA_CANONICAL = {s: f"ca-{s}" for s in CA_SHORT}

FINDER_HTML_JS = ("*.html", "*.js")
SKIP_DIR_NAMES = {
    "node_modules", ".git", "LICENSES", "packs",  # pack JSON may mention grade:peer
}


def kill_switch() -> bool:
    if os.environ.get("MUTUA_BOTS_DISABLED") == "1":
        return True
    p = OPS / ".github" / "BOTS_KILL_SWITCH"
    return p.exists() and p.read_text(encoding="utf-8").strip().upper() == "ON"


def finding(kind: str, path: str, detail: str, severity: str = "error") -> dict:
    return {
        "kind": kind,
        "path": path,
        "detail": detail,
        "severity": severity,
        "fix": "focus-group / peer equity / hierarchical leaf ids",
    }


def iter_text_files(root: Path, globs: tuple[str, ...]):
    if not root.exists():
        return
    for pattern in globs:
        for path in root.rglob(pattern):
            if any(part in SKIP_DIR_NAMES for part in path.parts):
                continue
            if path.is_file():
                yield path


def check_public_copy(findings: list[dict]) -> None:
    """Scan hub + studio web surfaces for founder-scary language."""
    roots = [
        HUB,
        STUDIO / "web",
        STUDIO / "index.html",
    ]
    for root in roots:
        paths = []
        if root.is_file():
            paths = [root]
        elif root.is_dir():
            paths = list(iter_text_files(root, FINDER_HTML_JS))
        for path in paths:
            # Skip founder_guard itself and markdown policies
            if "founder_guard" in str(path):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = str(path)

            # Grades — ignore lines that are clearly anti-grade education
            for m in GRADE_RE.finditer(text):
                start = max(0, m.start() - 80)
                end = min(len(text), m.end() + 80)
                ctx = text[start:end]
                if GRADE_ALLOW_RE.search(ctx):
                    continue
                # CONFORMANCE.md linked from HTML only as filename — still flag HTML body
                if path.suffix.lower() in {".html", ".js"} and "CONFORMANCE" not in path.name:
                    findings.append(
                        finding(
                            "founder_grade_jargon",
                            rel,
                            f"Founder surface contains grade jargon near: …{ctx.strip()[:120]}…",
                        )
                    )
                    break

            if path.suffix.lower() == ".html" and TECH_SHELL_RE.search(text):
                findings.append(
                    finding("technical_shell_label", rel, "TechnicalShell visible on page")
                )

            # Anxiety / conversion marketing on public HTML (maintainer voice preference)
            if path.suffix.lower() == ".html" and "FOCUS-GROUP" not in path.name:
                mkt = ANXIETY_MARKETING_RE.search(text)
                if mkt:
                    findings.append(
                        finding(
                            "anxiety_marketing_copy",
                            rel,
                            f"Prefer institutional calm voice; found: «{mkt.group(0)}»",
                            severity="warning",
                        )
                    )

            # Primary nav leak
            nav_m = re.search(
                r'<nav[^>]*id=["\']main-nav["\'][^>]*>(.*?)</nav>',
                text,
                re.S | re.I,
            )
            if nav_m:
                nav_body = nav_m.group(1)
                for forbidden in NAV_FORBIDDEN:
                    if forbidden in nav_body:
                        findings.append(
                            finding(
                                "founder_nav_leak",
                                rel,
                                f"Primary nav links to {forbidden} (should be footer / secondary only)",
                            )
                        )


def check_leaf_id_hierarchy(findings: list[dict]) -> None:
    """CA/* leaves must use ca-* ids; AU already hierarchical."""
    registry_paths = [
        JUR / "registry" / "registry.json",
        STUDIO / "web" / "assets" / "jurisdictions" / "registry.json",
        STUDIO / "public" / "registry" / "index.json",
        HUB / "assets" / "data" / "registry.json",
    ]
    for reg_path in registry_paths:
        if not reg_path.exists():
            continue
        try:
            data = json.loads(reg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            findings.append(finding("registry_unreadable", str(reg_path), str(exc)))
            continue
        juris = data.get("jurisdictions") or []
        for j in juris:
            if not isinstance(j, dict):
                continue
            jid = str(j.get("id") or "")
            path = str(j.get("leaf_path") or j.get("path") or "")
            if path.upper().startswith("CA/") or path.upper() == "CA":
                if jid in CA_SHORT:
                    findings.append(
                        finding(
                            "ca_short_leaf_id",
                            str(reg_path),
                            f"Leaf id '{jid}' for {path} must be '{CA_CANONICAL.get(jid, 'ca-…')}' "
                            f"(hierarchical like au-nsw)",
                        )
                    )
                elif path.count("/") == 1 and not jid.startswith("ca-"):
                    findings.append(
                        finding(
                            "ca_non_hierarchical_id",
                            str(reg_path),
                            f"CA path {path} has id '{jid}' — expected ca-* prefix",
                        )
                    )


def _pack_dir_is_canadian(pack_dir: Path) -> bool:
    """A short dir like packs/sk may be a real country (Slovakia), not a stale CA alias.

    Only flag it when its pack files point at a CA path; when nothing readable says
    otherwise, keep the old behaviour and flag it.
    """
    for pack_file in sorted(pack_dir.glob("*@*.json")):
        try:
            data = json.loads(pack_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        path = str(data.get("path") or data.get("leaf_path") or "").upper()
        if path:
            return path == "CA" or path.startswith("CA/")
    return True


def check_stale_pack_dirs(findings: list[dict]) -> None:
    """packs/qc must not exist once ca-qc is the canonical key."""
    pack_roots = [
        STUDIO / "public" / "packs",
        STUDIO / "web" / "assets" / "jurisdictions" / "packs",
    ]
    for root in pack_roots:
        if not root.is_dir():
            continue
        for short in CA_SHORT:
            stale = root / short
            canon = root / f"ca-{short}"
            if stale.is_dir() and _pack_dir_is_canadian(stale):
                findings.append(
                    finding(
                        "stale_ca_pack_dir",
                        str(stale),
                        f"Remove or rename to ca-{short}/"
                        + (f" (canonical exists at {canon.name}/)" if canon.is_dir() else ""),
                    )
                )


def check_charter_redirects(findings: list[dict]) -> None:
    web = STUDIO / "web"
    if not web.is_dir():
        return
    for path in web.glob("generate-mutua-charter*.html"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        # jur=on without ca- is a miss
        for m in re.finditer(r"jur=([a-z0-9-]+)", text):
            jur = m.group(1)
            if jur in CA_SHORT:
                findings.append(
                    finding(
                        "stale_charter_redirect",
                        str(path),
                        f"Redirect uses jur={jur}; use jur=ca-{jur} (aliases still work, canonical preferred)",
                        severity="warning",
                    )
                )


def check_path_to_key_regression(findings: list[dict]) -> None:
    """Ensure CA special-case short ids were not reintroduced."""
    candidates = [
        OPS / "scripts" / "build_pack_projections.py",
        OPS / "scripts" / "build_global_registry_and_packs.py",
    ]
    bad = re.compile(
        r'parts\[0\]\.upper\(\)\s*==\s*["\']CA["\'].*?return parts\[1\]\.lower\(\)',
        re.S,
    )
    for path in candidates:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        if bad.search(text) or re.search(
            r'CA/QC\s*→\s*qc|CA/QC -> qc|"CA".*return parts\[1\]', text
        ):
            # allow documentation of the old rule if it says "no longer"
            if re.search(r"no longer|plus de forme courte|hierarchical", text, re.I):
                # still fail if executable special case remains
                if re.search(
                    r'if len\(parts\) == 2 and parts\[0\]\.upper\(\) == ["\']CA["\']:\s*\n\s*return parts\[1\]\.lower\(\)',
                    text,
                ):
                    findings.append(
                        finding(
                            "path_to_key_ca_special_case",
                            str(path),
                            "CA special-case short id reintroduced in path_to_key/path_to_id",
                        )
                    )
            else:
                findings.append(
                    finding(
                        "path_to_key_ca_special_case",
                        str(path),
                        "CA→short leaf id logic detected; use hierarchical ca-* keys",
                    )
                )


def _load_registry_by_id() -> dict[str, dict]:
    """Jurisdiction rows keyed by id. Canonical registry wins over the hub copy."""
    found: dict[str, dict] = {}
    for reg_path in (
        JUR / "registry" / "registry.json",
        HUB / "assets" / "data" / "registry.json",
    ):
        if not reg_path.is_file():
            continue
        try:
            data = json.loads(reg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for row in data.get("jurisdictions") or []:
            if not isinstance(row, dict):
                continue
            jid = str(row.get("id") or "")
            if jid and jid not in found:
                found[jid] = row
    return found


def _registry_row_is_canadian(row: dict) -> bool | None:
    """True if the row is a Canadian leaf, False if it is some other jurisdiction.

    None when the row names neither a country nor a leaf path — that is not
    proof, and the caller must keep the finding.
    """
    country = str(row.get("country") or "").strip().upper()
    leaf_path = str(row.get("leaf_path") or "").strip().upper().replace("\\", "/")
    if country == "CA" or leaf_path == "CA" or leaf_path.startswith("CA/"):
        return True
    if country or leaf_path:
        return False
    return None


def _pack_health_file_candidates(item: dict) -> list[Path]:
    rel = str(item.get("path") or "").replace("\\", "/").lstrip("/")
    if rel.startswith("packs/"):
        rel = rel[len("packs/") :]
    if not rel or rel.endswith("/"):
        return []
    roots = (
        STUDIO / "public" / "packs",
        STUDIO / "web" / "assets" / "jurisdictions" / "packs",
    )
    return [root / rel for root in roots]


def _pack_file_is_canadian(item: dict) -> bool | None:
    """True/False from a readable pack's jurisdiction path; None if none says.

    Same evidence rule as ``_pack_dir_is_canadian``: ``path`` CA or CA/* is a
    stale Canadian alias; any other jurisdiction path (SK = Slovakia) is not.
    """
    saw_path = False
    canadian = False
    for path in _pack_health_file_candidates(item):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        jur_path = str(data.get("path") or data.get("leaf_path") or "").strip().upper().replace("\\", "/")
        if not jur_path or jur_path.startswith("PACKS/") or jur_path.endswith(".JSON"):
            continue
        saw_path = True
        if jur_path == "CA" or jur_path.startswith("CA/"):
            canadian = True
    if not saw_path:
        return None
    return canadian


def _pack_health_leaf_is_stale_ca(leaf: str, item: dict, by_id: dict[str, dict]) -> bool:
    """Short CA codes in pack-health are stale projections unless proven otherwise.

    ``sk`` is both the old Saskatchewan alias and the ISO country Slovakia.
    Clear the finding only when the registry or the pack file says this id is
    not a Canadian leaf. A Canadian row, a Canadian pack path, or no readable
    proof at all stays flagged — silence does not acquit.
    """
    if leaf not in CA_SHORT:
        return False
    row = by_id.get(leaf)
    registry_verdict = _registry_row_is_canadian(row) if isinstance(row, dict) else None
    pack_verdict = _pack_file_is_canadian(item if isinstance(item, dict) else {})
    if registry_verdict is True or pack_verdict is True:
        return True
    if registry_verdict is False or pack_verdict is False:
        return False
    return True


def check_pack_health_projection(findings: list[dict]) -> None:
    ph = HUB / "assets" / "data" / "status" / "pack-health.json"
    if not ph.exists():
        return
    try:
        data = json.loads(ph.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    by_id = _load_registry_by_id()
    for item in data.get("items") or []:
        if not isinstance(item, dict):
            continue
        leaf = str(item.get("leaf") or "")
        if _pack_health_leaf_is_stale_ca(leaf, item, by_id):
            findings.append(
                finding(
                    "stale_pack_health_leaf",
                    str(ph),
                    f"pack-health still lists leaf '{leaf}' — rebuild UI projections (expect ca-{leaf})",
                    severity="warning",
                )
            )


def maybe_open_issue(findings: list[dict]) -> str | None:
    if os.environ.get("FOUNDER_GUARD_APPLY", "0") != "1":
        return None
    if not findings:
        return None
    token = os.environ.get("MUTUA_BOT_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        return None
    body_lines = [
        "## Founder guard report",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "The founder-guard bot detected product-surface or naming regressions.",
        "Fix before shipping more founder UX.",
        "",
        "| Severity | Kind | Path | Detail |",
        "|----------|------|------|--------|",
    ]
    for f in findings:
        body_lines.append(
            f"| {f['severity']} | `{f['kind']}` | `{f['path']}` | {f['detail'][:200]} |"
        )
    body_lines.append("")
    body_lines.append("Run locally: `python3 07_AUTOMATION/BOTS/founder_guard_bot.py`")
    body = "\n".join(body_lines)
    title = f"[BOT] founder-guard: {len(findings)} finding(s)"
    # One standing issue (updated in place); comment only on never-seen findings.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from standing_issue import upsert_standing_issue

    os.environ.setdefault("MUTUA_BOT_TOKEN", token)
    number = upsert_standing_issue(
        title,
        body,
        ["bot-alert"],
        "azdak919/mutua-ops",
        kind="[BOT] founder-guard",
        entry="",
        findings=[f"{f['kind']} {f['path']}" for f in findings],
    )
    if number is None:
        return "issue_failed: see stderr"
    return f"{title} (#{number})"


def main() -> int:
    if kill_switch():
        print("[founder-guard] kill-switch ON — no-op")
        return 0

    findings: list[dict] = []
    check_public_copy(findings)
    check_leaf_id_hierarchy(findings)
    check_stale_pack_dirs(findings)
    check_charter_redirects(findings)
    check_path_to_key_regression(findings)
    check_pack_health_projection(findings)

    # Deduplicate
    seen = set()
    uniq = []
    for f in findings:
        key = (f["kind"], f["path"], f["detail"][:80])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(f)
    findings = uniq

    report = {
        "schema_version": "1",
        "bot": "founder_guard",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "hub": str(HUB),
        "studio": str(STUDIO),
        "findings_count": len(findings),
        "errors": sum(1 for f in findings if f["severity"] == "error"),
        "warnings": sum(1 for f in findings if f["severity"] == "warning"),
        "findings": findings,
    }
    out = LOGS / "founder-guard-latest.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[founder-guard] wrote {out}")
    print(f"[founder-guard] findings={len(findings)} errors={report['errors']} warnings={report['warnings']}")
    for f in findings:
        print(f"  [{f['severity']}] {f['kind']}: {f['path']} — {f['detail'][:100]}")

    issue = maybe_open_issue(findings)
    if issue:
        print(f"[founder-guard] {issue}")

    # CI fails on errors only; warnings print but exit 0 if no errors
    if report["errors"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
