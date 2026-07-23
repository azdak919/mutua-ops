"""
bot_utils.py — Shared utilities for jurisdiction-agnostic Mutua bots.

Design: zero jurisdiction hardcoding. Every function works with any
jurisdiction discovered under MUTUA_JURISDICTIONS_ROOT/**/*_BOT.md.

Top-down rule (see 07_AUTOMATION/TOP_DOWN_ADAPTATION.md):
  local law > Mutua Core intent > jurisdiction module > adopter docs.
Bots adapt local expression; they must not invent cross-jurisdiction mixes
or silently rewrite Core principles.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import requests

# ---------------------------------------------------------------------------
# Multi-repo roots — explicit env vars, no silent monorepo fallback
# ---------------------------------------------------------------------------

def _env_path(name: str) -> Path | None:
    raw = os.environ.get(name)
    return Path(raw).expanduser().resolve() if raw else None


def _require_dir(path: Path, label: str) -> Path:
    if not path.is_dir():
        raise RuntimeError(
            f"{label} not found at {path}. "
            f"Set MUTUA_JURISDICTIONS_ROOT / MUTUA_SPEC_ROOT / MUTUA_OPS_ROOT "
            f"or clone siblings under the same parent directory."
        )
    return path


# mutua-ops root: .../mutua-ops (this file is 07_AUTOMATION/BOTS/bot_utils.py)
OPS_ROOT = _env_path("MUTUA_OPS_ROOT") or Path(__file__).resolve().parents[2]
OPS_ROOT = _require_dir(OPS_ROOT, "MUTUA_OPS_ROOT")

_parent = OPS_ROOT.parent
JURISDICTIONS_DIR = _env_path("MUTUA_JURISDICTIONS_ROOT") or (_parent / "mutua-jurisdictions")
JURISDICTIONS_DIR = _require_dir(JURISDICTIONS_DIR, "MUTUA_JURISDICTIONS_ROOT")

SPEC_ROOT = _env_path("MUTUA_SPEC_ROOT") or (_parent / "mutua-spec")
SPEC_ROOT = _require_dir(SPEC_ROOT, "MUTUA_SPEC_ROOT")

STUDIO_ROOT = _env_path("MUTUA_STUDIO_ROOT") or (_parent / "mutua-studio")
# Studio optional for pure law bots
HUB_ROOT = _env_path("MUTUA_ROOT") or (_parent / "mutua")

# Back-compat alias used by older bot code
REPO_ROOT = OPS_ROOT

# Main-project RFCs live in mutua-spec (not ops)
RFC_DIR = SPEC_ROOT / "04_RFC"
RFC_TEMPLATE = RFC_DIR / "RFC_TEMPLATE.md"


def jurisdiction_rfc_dir(jurisdiction: str) -> Path:
    """Return the RFC directory local to a jurisdiction folder.

    'CA/QC' → <MUTUA_JURISDICTIONS_ROOT>/CA/QC/RFC/

    Jurisdiction-specific bot-generated RFCs are stored here, not in 04_RFC/.
    Main-project structural RFCs continue to use RFC_DIR (04_RFC/).

    *jurisdiction* must be a slash-separated path matching a real jurisdiction
    folder (e.g. 'CA/QC'). For main-project RFCs, pass ``rfc_dir=RFC_DIR``
    explicitly to ``generate_rfc()`` instead of relying on this function.
    """
    parts = jurisdiction.split("/")
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"Invalid jurisdiction path: {jurisdiction!r}")

    base_dir = JURISDICTIONS_DIR.resolve()
    jurisdiction_dir = (JURISDICTIONS_DIR.joinpath(*parts)).resolve()

    try:
        jurisdiction_dir.relative_to(base_dir)
    except ValueError as exc:
        raise ValueError(
            f"Jurisdiction path escapes {JURISDICTIONS_DIR}: {jurisdiction!r}"
        ) from exc

    if not jurisdiction_dir.is_dir():
        raise ValueError(
            f"Jurisdiction directory does not exist: {jurisdiction_dir}"
        )

    return jurisdiction_dir / "RFC"
# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def discover_bot_files(bot_type: str) -> list[Path]:
    """Return all *_BOT.md files of *bot_type* anywhere under MUTUA_JURISDICTIONS_ROOT.

    bot_type examples: "CONCORDANCE", "LANGUAGE_COMPLIANCE"
    """
    pattern = f"**/{bot_type}_BOT.md"
    return sorted(JURISDICTIONS_DIR.glob(pattern))


def list_jurisdiction_leaves() -> list[str]:
    """Return slash-paths for every jurisdiction leaf under MUTUA_JURISDICTIONS_ROOT.

    A leaf is a directory that contains at least one of:
    REFERENCE_LEGALE.md, CONCORDANCE.md, form_options.json, BLUEPRINT.json, REF/
    Excludes TEMPLATE, PROMPTS, registry, releases, LICENSES, .git, etc.
    """
    skip_names = {
        "TEMPLATE",
        "PROMPTS",
        "registry",
        "releases",
        "LICENSES",
        "docs",
        ".git",
        ".github",
        "node_modules",
    }
    markers = (
        "REFERENCE_LEGALE.md",
        "CONCORDANCE.md",
        "form_options.json",
        "BLUEPRINT.json",
        "STATUTS_TYPE.md",
    )
    leaves: list[str] = []
    base = JURISDICTIONS_DIR.resolve()
    for path in sorted(base.rglob("*")):
        if not path.is_dir():
            continue
        if any(part in skip_names or part.startswith(".") for part in path.relative_to(base).parts):
            continue
        if path.name in skip_names:
            continue
        if not any((path / m).exists() for m in markers) and not (path / "REF").is_dir():
            continue
        # Prefer deepest leaves only (skip pure country folders that only hold children)
        rel = path.relative_to(base).as_posix()
        child_leaves = [
            c
            for c in path.iterdir()
            if c.is_dir()
            and not c.name.startswith(".")
            and (
                any((c / m).exists() for m in markers) or (c / "REF").is_dir()
            )
        ]
        if child_leaves and not any((path / m).exists() for m in markers):
            continue
        leaves.append(rel)
    return leaves


# ---------------------------------------------------------------------------
# Frontmatter parsing
# ---------------------------------------------------------------------------

_FM_PATTERN = re.compile(r"^\*\*([^*:]+):\*\*\s*(.+)$", re.MULTILINE)


def parse_frontmatter(path: Path) -> dict[str, str]:
    """Parse bold-key frontmatter fields from a _BOT.md file.

    Supports lines of the form:  **key:** value
    Returns a dict of {key: value}.
    """
    text = path.read_text(encoding="utf-8")
    return {k.strip(): v.strip() for k, v in _FM_PATTERN.findall(text)}


def update_bot_file(path: Path, last_verified: str, law_version: str) -> None:
    """Patch **last_verified** and **law_version** in a _BOT.md file in-place."""
    text = path.read_text(encoding="utf-8")

    def _replace(field: str, value: str) -> str:
        return re.sub(
            rf"(\*\*{re.escape(field)}:\*\*\s*)(.+)",
            rf"\g<1>{value}",
            text,
        )

    text = _replace("last_verified", last_verified)
    text = _replace("law_version", law_version)
    path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# State management
# ---------------------------------------------------------------------------


def _state_path(bot_file: Path, bot_type: str) -> Path:
    state_dir = bot_file.parent / ".bot_state"
    state_dir.mkdir(exist_ok=True)
    return state_dir / f"{bot_type.lower()}_state.json"


def load_state(bot_file: Path, bot_type: str) -> dict[str, Any]:
    p = _state_path(bot_file, bot_type)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError) as exc:
        print(f"[WARN] Corrupt state {p}: {exc} — starting empty", file=sys.stderr)
        return {}


def save_state(bot_file: Path, bot_type: str, state: dict[str, Any]) -> None:
    p = _state_path(bot_file, bot_type)
    p.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Content fetching & hashing
# ---------------------------------------------------------------------------

_BROWSER_UA = (
    "Mozilla/5.0 (compatible; Mutua-Bot/1.1; +https://github.com/azdak919/mutua) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

_SCRIPT_STYLE_RE = re.compile(
    r"<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>",
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def normalize_source_url(raw: str) -> str:
    """Extract a clean http(s) URL from bot frontmatter (drops trailing notes)."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    # First http(s) URL token only — ignores " (search …)" junk after the host
    m = re.search(r"https?://[^\s)>\"]+", raw)
    if not m:
        return ""
    url = m.group(0).rstrip(".,;")
    return url


def stabilize_page_text(html_or_text: str) -> str:
    """Strip scripts/styles/tags and collapse whitespace so hashes ignore chrome noise."""
    text = html_or_text or ""
    text = _SCRIPT_STYLE_RE.sub(" ", text)
    text = _TAG_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text).strip().lower()
    return text


def fetch_page_text(url: str, timeout: int = 45) -> str:
    """Fetch a URL and return stabilized text for hashing. Empty string on error."""
    url = normalize_source_url(url)
    if not url:
        print("[WARN] Empty or invalid source_url", file=sys.stderr)
        return ""
    headers = {
        "User-Agent": _BROWSER_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "fr-CA,fr;q=0.9,en-CA;q=0.8,en;q=0.7",
    }
    try:
        resp = requests.get(url, timeout=timeout, headers=headers, allow_redirects=True)
        resp.raise_for_status()
        # Prefer decoded text; stabilize for durable hashes
        return stabilize_page_text(resp.text)
    except requests.RequestException as exc:
        print(f"[WARN] Could not fetch {url}: {exc}", file=sys.stderr)
        return ""


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# Bump when stabilize_page_text / hash input changes — bots rebaseline silently.
CONTENT_HASH_ALGO_VERSION = 2


def infer_law_change_type(old_hash: str, new_hash: str, page_text: str) -> str:
    """Classify law page changes without false 'repeal' from boilerplate words.

    Legal pages almost always contain 'repealed' / 'abrogé' for historical sections.
    We only return 'repeal' on strong whole-page signals; default is 'amendment'.
    """
    if not old_hash:
        return "initial_scan"
    if not new_hash or old_hash == new_hash:
        return "none"
    # Strong title-level signals only (avoid any in-body 'repealed' hit)
    head = (page_text or "")[:800].lower()
    if re.search(
        r"\b(act repealed|loi abrogée|this act is repealed|la présente loi est abrogée)\b",
        head,
    ):
        return "repeal"
    if re.search(
        r"\b(this act is enacted|nouvelle loi intitulée|an act to enact)\b",
        head,
    ):
        return "new_provision"
    return "amendment"


# ---------------------------------------------------------------------------
# RFC generation
# ---------------------------------------------------------------------------


def _jurisdiction_slug(jurisdiction: str) -> str:
    """'CA/QC' → 'CA-QC'"""
    return jurisdiction.replace("/", "-")


def generate_rfc(
    jurisdiction: str,
    bot_type: str,
    change_type: str,
    problem_statement: str,
    proposed_solution: str,
    supporting_evidence: str,
    extra_fields: dict[str, str] | None = None,
    rfc_dir: Path | None = None,
) -> Path:
    """Create a pre-filled RFC file and return its Path.

    Destination logic:
    - If *rfc_dir* is explicitly provided, write there.
    - Otherwise write to the jurisdiction-local RFC folder
      (MUTUA_JURISDICTIONS_ROOT/<jurisdiction>/RFC/), keeping jurisdiction RFCs
      separate from main-project RFCs in 04_RFC/.
    """
    today = date.today().isoformat()
    slug = _jurisdiction_slug(jurisdiction)
    safe_type = re.sub(r"[^A-Za-z0-9_-]+", "-", bot_type).strip("-") or "BOT"
    safe_change = re.sub(r"[^A-Za-z0-9_-]+", "-", change_type).strip("-") or "change"
    base_name = f"RFC-{today}-{slug}-{safe_type}-{safe_change}"

    target_dir = rfc_dir if rfc_dir is not None else jurisdiction_rfc_dir(jurisdiction)
    if rfc_dir is None and "/" not in jurisdiction:
        # Safeguard: a jurisdiction string without '/' (e.g. 'MAIN') is not a valid
        # jurisdiction path. Callers generating main-project RFCs must pass rfc_dir
        # explicitly (rfc_dir=RFC_DIR).  Fall back to RFC_DIR rather than creating a
        # bogus directory under MUTUA_JURISDICTIONS_ROOT/.
        target_dir = RFC_DIR

    target_dir.mkdir(parents=True, exist_ok=True)
    rfc_path = target_dir / f"{base_name}.md"
    # Avoid silent overwrite if the bot runs twice the same day
    n = 2
    while rfc_path.exists():
        rfc_path = target_dir / f"{base_name}-{n}.md"
        n += 1

    if RFC_TEMPLATE.exists():
        template = RFC_TEMPLATE.read_text(encoding="utf-8")
    else:
        template = _DEFAULT_RFC_TEMPLATE

    # Fill standard placeholders
    rfc_number = f"AUTO-{slug}-{safe_type}"
    title = f"[BOT] {bot_type} change detected — {jurisdiction} ({change_type})"
    proposer = f"{safe_type.lower()}-bot (automated)"

    content = (
        template
        .replace("[NUMBER]", rfc_number)
        .replace("[Title of Proposal]", title)
        .replace("[Name]", proposer)
        .replace("Draft | Under Review | Amended | Accepted | Rejected", "Draft")
        .replace("YYYY-MM-DD\n**Cooling-Off", f"{today}\n**Cooling-Off")
        .replace("**Date Submitted:** YYYY-MM-DD", f"**Date Submitted:** {today}")
        .replace(
            "Describe the issue or opportunity being addressed. "
            "State the facts, identify the gap, and explain why the current state is insufficient.",
            problem_statement,
        )
        .replace(
            "Detail the specific change or action recommended.\n\n"
            "- What is being changed?\n"
            "- If this involves a modification to the repository, "
            "specify the target file(s) and the nature of the changes.",
            proposed_solution,
        )
        .replace(
            "Provide the verifiable data, analysis, or documented operational experience "
            "that supports this proposal.\n\n"
            "- Why is this the most effective path toward the mission?\n"
            "- What are the expected measurable outcomes?\n"
            "- What sources or references support the analysis?",
            supporting_evidence,
        )
    )

    if extra_fields:
        for key, value in extra_fields.items():
            content += f"\n\n---\n\n## {key}\n\n{value}\n"

    # Top-down reminder so human reviewers never treat bot RFCs as Core rewrites
    content += (
        "\n\n---\n\n"
        "## Hierarchy reminder (Mutua top-down)\n\n"
        "1. **Local statute / public law** always prevails.\n"
        "2. **Mutua Core** (`00_CORE/`) holds universal intent "
        "(mission, evidence, neutrality, deliberation, reserves).\n"
        "3. **Jurisdiction modules** adapt Core expression to local law — "
        "they do not invent cross-jurisdiction mixes.\n"
        "4. Prefer changing *local expression* in this jurisdiction; "
        "if universal intent must change, open a **main** RFC in `04_RFC/` "
        "and update Core after review.\n"
        "5. After a local improvement, bots should re-scan **sibling** "
        "jurisdictions for the same Core intent (adapted wording), "
        "never copy-paste foreign statute text.\n"
        "\nSee `07_AUTOMATION/TOP_DOWN_ADAPTATION.md`.\n"
    )

    rfc_path.write_text(content, encoding="utf-8")
    print(f"[RFC] Generated {display_rel(rfc_path)}")
    return rfc_path


_DEFAULT_RFC_TEMPLATE = """\
# RFC [NUMBER]: [Title of Proposal]

**Proposer:** [Name]
**Status:** Draft
**Date Submitted:** YYYY-MM-DD

---

## 1. Problem Statement

Describe the issue or opportunity being addressed. State the facts, identify the gap, and explain why the current state is insufficient.

---

## 2. Proposed Solution

Detail the specific change or action recommended.

- What is being changed?
- If this involves a modification to the repository, specify the target file(s) and the nature of the changes.

---

## 3. Supporting Evidence

Provide the verifiable data, analysis, or documented operational experience that supports this proposal.

- Why is this the most effective path toward the mission?
- What are the expected measurable outcomes?
- What sources or references support the analysis?

---

## 4. Impact Analysis

**Mission alignment** —

**Neutrality check** —

**Resource requirements** —

**Risks** —

---

## 5. Alternatives Considered

| Alternative | Reason for Rejection |
|---|---|
| *[Description]* | *[Rationale]* |

---

## 6. Review Record

### Principled Objections

| Objection | Raised By | Core Principle Affected | Status |
|---|---|---|---|

### Amendments

| Amendment | Date | Description |
|---|---|---|

---

## 7. Decision

**Outcome:** *(pending)*
**Decided by:**
**Date:**
**Rationale:**

---

*This proposal is governed by the [Decision Process](../01_GOVERNANCE/DECISION_PROCESS.md) and the [Mutua licensing](../LICENSE.md).*
"""


# ---------------------------------------------------------------------------
# Cross-repo display / GitHub / git helpers
# ---------------------------------------------------------------------------

def display_rel(path: Path) -> str:
    """Path relative to the most specific known root (for logs/issues)."""
    path = path.resolve()
    roots = [JURISDICTIONS_DIR, SPEC_ROOT, OPS_ROOT]
    for name in ("STUDIO_ROOT", "HUB_ROOT"):
        if name in globals() and globals()[name] is not None:
            roots.append(globals()[name])
    for root in roots:
        try:
            return str(path.relative_to(Path(root).resolve()))
        except ValueError:
            continue
    return str(path)


def git_repo_root(path: Path) -> Path:
    """Return the .git worktree root containing *path*."""
    path = path.resolve()
    cur = path if path.is_dir() else path.parent
    while True:
        if (cur / ".git").exists():
            return cur
        if cur.parent == cur:
            raise RuntimeError(f"No git repository found for {path}")
        cur = cur.parent


def create_github_issue(title: str, body: str, labels: list[str], repo: str | None = None) -> None:
    """Create a GitHub issue via gh. Cross-repo needs MUTUA_BOT_TOKEN + --repo."""
    repo = repo or os.environ.get("MUTUA_ISSUE_REPO") or os.environ.get("GITHUB_REPOSITORY")
    cmd = ["gh", "issue", "create", "--title", title, "--body", body]
    if repo:
        cmd += ["--repo", repo]
    for label in labels:
        cmd += ["--label", label]
    env = os.environ.copy()
    # Prefer dedicated bot token for cross-repo when present
    if os.environ.get("MUTUA_BOT_TOKEN"):
        env["GH_TOKEN"] = os.environ["MUTUA_BOT_TOKEN"]
        env["GITHUB_TOKEN"] = os.environ["MUTUA_BOT_TOKEN"]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
        print(f"[ISSUE] Created: {result.stdout.strip()}")
    except subprocess.CalledProcessError as exc:
        print(f"[WARN] gh issue create failed: {exc.stderr.strip()}", file=sys.stderr)


def ensure_github_labels(labels: list[str], repo: str | None = None) -> None:
    """Ensure labels exist (best-effort)."""
    repo = repo or os.environ.get("MUTUA_ISSUE_REPO") or os.environ.get("GITHUB_REPOSITORY")
    env = os.environ.copy()
    if os.environ.get("MUTUA_BOT_TOKEN"):
        env["GH_TOKEN"] = os.environ["MUTUA_BOT_TOKEN"]
        env["GITHUB_TOKEN"] = os.environ["MUTUA_BOT_TOKEN"]
    for label in labels:
        cmd = ["gh", "label", "create", label, "--color", "ededed", "--force"]
        if repo:
            cmd += ["--repo", repo]
        subprocess.run(cmd, capture_output=True, env=env)


def git_commit_and_push(paths: list[Path], message: str) -> None:
    """Stage and commit paths in their respective git repos. Never push (workflows open PRs)."""
    if not paths:
        print("[GIT] No paths.")
        return
    by_root: dict[Path, list[Path]] = {}
    for pth in paths:
        pth = Path(pth).resolve()
        if not pth.exists():
            # still stage parent if deleted
            root = git_repo_root(pth.parent)
        else:
            root = git_repo_root(pth)
        by_root.setdefault(root, []).append(pth)

    for root, repo_paths in by_root.items():
        str_paths = []
        for pth in repo_paths:
            try:
                str_paths.append(str(pth.relative_to(root)))
            except ValueError:
                str_paths.append(str(pth))
        print(f"[GIT] commit in {root}: {str_paths}")
        # Ensure identity for bot commits (local/CI)
        subprocess.run(
            ["git", "-C", str(root), "config", "user.email", "mutua-ops-bot@users.noreply.github.com"],
            check=False,
        )
        subprocess.run(
            ["git", "-C", str(root), "config", "user.name", "mutua-ops-bot"],
            check=False,
        )
        subprocess.run(["git", "-C", str(root), "add", "--"] + str_paths, check=False)
        result = subprocess.run(["git", "-C", str(root), "diff", "--cached", "--quiet"])
        if result.returncode == 0:
            print(f"[GIT] Nothing to commit in {root}.")
            continue
        # -s adds Signed-off-by for DCO checks on bot PRs
        subprocess.run(["git", "-C", str(root), "commit", "-s", "-m", message], check=True)

