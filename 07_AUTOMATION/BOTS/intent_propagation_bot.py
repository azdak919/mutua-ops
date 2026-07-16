"""
intent_propagation_bot.py — Bidirectional Core ↔ jurisdiction intent flow.

Purpose
-------
When humans improve Mutua in one place, bots should understand the *intent*
and propose adaptations elsewhere — without creating legal paradoxes.

Directions
----------
1. TOP-DOWN   — Core (00_CORE / core_intents.json) changed
                → RFC in every jurisdiction: adapt local expression of affected intents.
2. BOTTOM-UP  — Jurisdiction INTENT_MAP or governance docs changed around an intent
                → classify: local_expression (stay + siblings) vs core_candidate (04_RFC/).
3. LATERAL    — One jurisdiction improved an intent row
                → sibling RFCs: same intent_id under *their* law (never copy statute text).

Priority (never reverse)
------------------------
Local statute / public law  >  Core intent  >  jurisdiction module  >  adopter docs

Jurisdiction bots (concordance, language compliance) remain the authority for
local particularities. This bot only proposes intent-level RFCs; it never
auto-merges Core rewrites or pastes foreign law into another module.

State
-----
Global state: 07_AUTOMATION/.bot_state/intent_propagation_state.json
(hashes of Core bundle + each jurisdiction intent surface)

Usage:
    python intent_propagation_bot.py
    python intent_propagation_bot.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from bot_utils import (
    SPEC_ROOT,
    OPS_ROOT,

    JURISDICTIONS_DIR,
    REPO_ROOT,
    display_rel,
    RFC_DIR,
    content_hash,
    create_github_issue,
    ensure_github_labels,
    generate_rfc,
    git_commit_and_push,
)

BOT_TYPE = "INTENT"
CORE_INTENTS_PATH = SPEC_ROOT / "00_CORE" / "core_intents.json"
STATE_DIR = OPS_ROOT / "07_AUTOMATION" / ".bot_state"
STATE_PATH = STATE_DIR / "intent_propagation_state.json"

# Governance files that may carry intent expression (hashed with INTENT_MAP)
_JUR_SURFACE_NAMES = (
    "INTENT_MAP.md",
    "CONCORDANCE.md",
    "STATUTS_TYPE.md",
    "REGLEMENT_REGIE_INTERNE.md",
)

# Phrases that suggest a change may be universal (bottom-up → Core candidate).
# Avoid bare "core" — INTENT_MAP files always mention core_intents.json.
_CORE_CANDIDATE_HINTS = re.compile(
    r"("
    r"\buniversal intent\b|"
    r"\bcore candidate\b|"
    r"\bupdate 00_CORE\b|"
    r"\bmodify core\b|"
    r"\beverywhere\b|"
    r"\bpartout\b|"
    r"\ball jurisdictions\b|"
    r"\btoutes les juridictions\b|"
    r"\bmust_not_weaken\b|"
    r"\bfoundational principle\b|"
    r"\bprincipe fondateur\b|"
    r"\bintentions?\s+universelles?\b"
    r")",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def load_core_intents() -> dict[str, Any]:
    if not CORE_INTENTS_PATH.exists():
        raise FileNotFoundError(f"Missing {CORE_INTENTS_PATH}")
    return json.loads(CORE_INTENTS_PATH.read_text(encoding="utf-8"))


def discover_jurisdiction_dirs() -> list[Path]:
    """Leaf dirs that have CONCORDANCE_BOT.md or INTENT_MAP.md."""
    found: set[Path] = set()
    for p in JURISDICTIONS_DIR.rglob("CONCORDANCE_BOT.md"):
        found.add(p.parent)
    for p in JURISDICTIONS_DIR.rglob("INTENT_MAP.md"):
        if "TEMPLATE" not in p.parts:
            found.add(p.parent)
    return sorted(found)


def jurisdiction_id(jur_dir: Path) -> str:
    rel = jur_dir.relative_to(JURISDICTIONS_DIR)
    return str(rel).replace("\\", "/")


def hash_paths(paths: list[Path]) -> str:
    parts: list[str] = []
    for p in sorted(paths, key=lambda x: str(x)):
        if p.is_file():
            parts.append(f"{display_rel(p)}:{content_hash(p.read_text(encoding='utf-8'))}")
    return content_hash("\n".join(parts))


def core_bundle_paths(intents_doc: dict[str, Any]) -> list[Path]:
    paths = {CORE_INTENTS_PATH, SPEC_ROOT / "00_CORE" / "INTENT_REGISTRY.md"}
    for intent in intents_doc.get("intents", []):
        for rel in intent.get("core_paths", []):
            paths.add(SPEC_ROOT / rel if not Path(rel).is_absolute() else Path(rel))
    return sorted(p for p in paths if p.exists())


def jurisdiction_surface_paths(jur_dir: Path) -> list[Path]:
    out: list[Path] = []
    for name in _JUR_SURFACE_NAMES:
        p = jur_dir / name
        if p.is_file():
            out.append(p)
    return out


def parse_intent_map_ids(intent_map: Path) -> set[str]:
    """Extract intent_id values from the registry table in INTENT_MAP.md."""
    if not intent_map.exists():
        return set()
    text = intent_map.read_text(encoding="utf-8")
    ids = set(re.findall(r"\|\s*([a-z]+\.[a-z_]+)\s*\|", text))
    # filter known pattern only
    return {i for i in ids if re.match(r"^[a-z]+\.[a-z_]+$", i)}


def load_state() -> dict[str, Any]:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_state(state: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------


def classify_bottom_up(diff_text: str) -> str:
    """Return 'core_candidate' or 'local_expression'.

    Default is local_expression: most jurisdiction edits stay local + lateral.
    Humans (or explicit wording) must mark universal Core intent for bottom-up
    main RFCs — keeps concordance/language bots as local gates.
    """
    if _CORE_CANDIDATE_HINTS.search(diff_text or ""):
        return "core_candidate"
    return "local_expression"


def intents_touched_by_text(text: str, intents_doc: dict[str, Any]) -> list[str]:
    lowered = text.lower()
    hit: list[str] = []
    for intent in intents_doc.get("intents", []):
        iid = intent["id"]
        keys = [iid] + list(intent.get("keywords", []))
        if any(k.lower() in lowered for k in keys if k):
            hit.append(iid)
    return hit or ["mission.single"]  # default anchor if map changed generically


# ---------------------------------------------------------------------------
# RFC writers
# ---------------------------------------------------------------------------


def _priority_blurb() -> str:
    return (
        "**Priority (never reverse):** local statute > Core intent > jurisdiction "
        "module > adopter docs.\n\n"
        "Concordance and language-compliance bots for each jurisdiction remain "
        "the gatekeepers of local legal and linguistic particularities. "
        "This RFC proposes *intent alignment only* — never paste foreign statute "
        "text across borders.\n\n"
        "See `00_CORE/INTENT_REGISTRY.md` and `07_AUTOMATION/TOP_DOWN_ADAPTATION.md`."
    )


def rfc_top_down(
    jur: str,
    intent_ids: list[str],
    dry_run: bool,
) -> Path | None:
    ids = ", ".join(f"`{i}`" for i in intent_ids) or "`(all)`"
    problem = (
        f"**Top-down signal:** Core intent sources changed.\n\n"
        f"Affected intent IDs: {ids}\n\n"
        f"Jurisdiction **{jur}** must review local expression so Core intent "
        f"is preserved **without contradicting local law**.\n\n"
        + _priority_blurb()
    )
    solution = (
        "1. Open `INTENT_MAP.md` for this jurisdiction.\n"
        "2. For each affected intent_id, update `local_label` / `local_refs` / notes "
        "so expression matches Core intent under **this** statute.\n"
        "3. Update STATUTS_TYPE / REGLEMENT / CONCORDANCE only as needed for local law.\n"
        "4. Run concordance_bot / language_compliance_bot review if law text is involved.\n"
        "5. Do **not** weaken a `must_not_weaken` intent below legal minimum integrity.\n"
    )
    if dry_run:
        print(f"  [dry-run] would write top-down RFC for {jur}: {ids}")
        return None
    return generate_rfc(
        jurisdiction=jur,
        bot_type=BOT_TYPE,
        change_type="top-down",
        problem_statement=problem,
        proposed_solution=solution,
        supporting_evidence=(
            f"Core bundle hash change detected on {date.today().isoformat()}. "
            "Source of truth: `00_CORE/core_intents.json`."
        ),
    )


def rfc_bottom_up_main(
    source_jur: str,
    intent_ids: list[str],
    classification: str,
    dry_run: bool,
) -> Path | None:
    ids = ", ".join(f"`{i}`" for i in intent_ids)
    problem = (
        f"**Bottom-up signal** from jurisdiction **{source_jur}** "
        f"(classification: `{classification}`).\n\n"
        f"Intent IDs involved: {ids}\n\n"
        "A human change in that module may carry universal Core intent. "
        "Review whether `00_CORE/` should be updated **after** deliberation — "
        "not by silent bot rewrite.\n\n"
        + _priority_blurb()
    )
    solution = (
        "1. Read the diff / INTENT_MAP change in the source jurisdiction.\n"
        "2. If the change is **only** local legal expression → close this RFC; "
        "keep jurisdiction RFC / sibling lateral RFCs.\n"
        "3. If the change is **universal intent** → draft Core language in "
        "`00_CORE/` and `core_intents.json`, follow 72h / maintainer process.\n"
        "4. After Core lands, expect **top-down** pass for other jurisdictions.\n"
    )
    if dry_run:
        print(f"  [dry-run] would write main bottom-up RFC from {source_jur}")
        return None
    return generate_rfc(
        jurisdiction="MAIN",
        bot_type=BOT_TYPE,
        change_type="bottom-up",
        problem_statement=problem,
        proposed_solution=solution,
        supporting_evidence=(
            f"Source jurisdiction: {source_jur}. Classification: {classification}."
        ),
        rfc_dir=RFC_DIR,
    )


def rfc_lateral(
    target_jur: str,
    source_jur: str,
    intent_ids: list[str],
    dry_run: bool,
) -> Path | None:
    ids = ", ".join(f"`{i}`" for i in intent_ids)
    problem = (
        f"**Lateral signal:** jurisdiction **{source_jur}** improved expression "
        f"of intent(s) {ids}.\n\n"
        f"Please review whether **{target_jur}** should adapt the **same intent** "
        f"under **{target_jur} local law**.\n\n"
        f"**Do not** copy {source_jur} statute or civil/common-law wording blindly.\n\n"
        + _priority_blurb()
    )
    solution = (
        f"1. Compare `{source_jur}/INTENT_MAP.md` rows for {ids} with this module.\n"
        "2. If the *intent* is already well expressed here → note and close.\n"
        "3. If a clearer local expression is needed → update INTENT_MAP + local "
        "templates only as allowed by this jurisdiction’s law.\n"
        "4. Defer to concordance_bot / language_compliance_bot for legal/linguistic gates.\n"
    )
    if dry_run:
        print(f"  [dry-run] would write lateral RFC {source_jur} → {target_jur}")
        return None
    return generate_rfc(
        jurisdiction=target_jur,
        bot_type=BOT_TYPE,
        change_type="lateral",
        problem_statement=problem,
        proposed_solution=solution,
        supporting_evidence=f"Peer jurisdiction change: {source_jur}.",
    )


# ---------------------------------------------------------------------------
# Main logic
# ---------------------------------------------------------------------------


def run(dry_run: bool = False) -> None:
    today = date.today().isoformat()
    print(f"[{BOT_TYPE}] Intent propagation — {today} (dry_run={dry_run})")

    intents_doc = load_core_intents()
    intent_ids_all = [i["id"] for i in intents_doc.get("intents", [])]
    print(f"[{BOT_TYPE}] Loaded {len(intent_ids_all)} core intent(s).")

    jur_dirs = discover_jurisdiction_dirs()
    print(f"[{BOT_TYPE}] Discovered {len(jur_dirs)} jurisdiction folder(s).")

    state = load_state()
    prev_core = state.get("core_hash")
    prev_jurs: dict[str, str] = state.get("jurisdiction_hashes") or {}

    core_paths = core_bundle_paths(intents_doc)
    core_hash = hash_paths(core_paths)
    print(f"[{BOT_TYPE}] Core bundle hash: {core_hash[:12]}…")

    changed_paths: list[Path] = []
    actions: list[str] = []

    # --- TOP-DOWN ---
    if prev_core is None:
        print(f"[{BOT_TYPE}] First run: recording Core baseline (no top-down RFCs).")
    elif prev_core != core_hash:
        print(f"[{BOT_TYPE}] TOP-DOWN: Core changed — cascading to all jurisdictions.")
        # which intents? re-hash is whole bundle; list all for human review
        for jur_dir in jur_dirs:
            jid = jurisdiction_id(jur_dir)
            p = rfc_top_down(jid, intent_ids_all, dry_run=dry_run)
            if p:
                changed_paths.append(p)
            actions.append(f"top-down → {jid}")
        if not dry_run:
            issue_body = (
                f"Core intent sources changed ({today}).\n\n"
                "Top-down RFCs generated for each jurisdiction to adapt "
                "**local expression** of Core intents.\n\n"
                + _priority_blurb()
            )
            ensure_github_labels(["bot-alert", "intent-propagation", "top-down"])
            create_github_issue(
                title=f"[BOT] INTENT top-down — Core changed ({today})",
                body=issue_body,
                labels=["bot-alert", "intent-propagation", "top-down"],
            )
    else:
        print(f"[{BOT_TYPE}] Core unchanged.")

    # --- BOTTOM-UP + LATERAL ---
    new_jur_hashes: dict[str, str] = {}
    for jur_dir in jur_dirs:
        jid = jurisdiction_id(jur_dir)
        surface = jurisdiction_surface_paths(jur_dir)
        if not surface:
            print(f"  [skip] {jid}: no intent surface files")
            continue
        h = hash_paths(surface)
        new_jur_hashes[jid] = h
        old = prev_jurs.get(jid)

        if old is None:
            print(f"  [init] {jid}: baseline surface hash recorded")
            continue
        if old == h:
            print(f"  [ok] {jid}: no surface change")
            continue

        print(f"  [change] {jid}: intent surface changed")
        # Read combined surface for classification / intent detection
        blob = "\n".join(p.read_text(encoding="utf-8") for p in surface)
        touched = intents_touched_by_text(blob, intents_doc)
        # Prefer IDs present in INTENT_MAP if available
        map_ids = parse_intent_map_ids(jur_dir / "INTENT_MAP.md")
        if map_ids:
            # keep order from catalogue when possible
            touched = [i for i in intent_ids_all if i in map_ids] or touched

        classification = classify_bottom_up(blob)
        print(f"         intents≈{touched} class={classification}")

        # Always lateral to siblings
        for other in jur_dirs:
            oid = jurisdiction_id(other)
            if oid == jid:
                continue
            p = rfc_lateral(oid, jid, touched, dry_run=dry_run)
            if p:
                changed_paths.append(p)
            actions.append(f"lateral {jid} → {oid}")

        # Bottom-up main RFC when candidate or always a light main note?
        # Policy: core_candidate → main RFC; local_expression → only lateral
        # (still log local jurisdiction RFC for the source itself as reminder)
        if classification == "core_candidate":
            p = rfc_bottom_up_main(jid, touched, classification, dry_run=dry_run)
            if p:
                changed_paths.append(p)
            actions.append(f"bottom-up main from {jid}")
        else:
            # Source-local RFC: document the local expression change
            if not dry_run:
                p = generate_rfc(
                    jurisdiction=jid,
                    bot_type=BOT_TYPE,
                    change_type="local-expression",
                    problem_statement=(
                        f"Intent surface changed in **{jid}** "
                        f"(classification: local_expression).\n\n"
                        f"Touched intents: {', '.join(f'`{i}`' for i in touched)}\n\n"
                        "Confirm this stays within local law. Sibling jurisdictions "
                        "received lateral RFCs to consider the same **intent** "
                        "under their own statutes.\n\n"
                        + _priority_blurb()
                    ),
                    proposed_solution=(
                        "1. Validate against concordance / language bots for this jurisdiction.\n"
                        "2. Update INTENT_MAP rows if labels/refs drifted.\n"
                        "3. If the change was actually universal, re-open as core_candidate "
                        "via a main RFC in 04_RFC/.\n"
                    ),
                    supporting_evidence=f"Surface hash changed on {today}.",
                )
                changed_paths.append(p)
            actions.append(f"local-expression RFC {jid}")

        if not dry_run:
            ensure_github_labels(
                ["bot-alert", "intent-propagation", "bottom-up", f"jurisdiction:{jid}"]
            )
            create_github_issue(
                title=f"[BOT] INTENT surface change — {jid} ({classification})",
                body=(
                    f"Jurisdiction **{jid}** intent surface changed ({today}).\n\n"
                    f"- Classification: `{classification}`\n"
                    f"- Intents: {', '.join(touched)}\n"
                    f"- Lateral RFCs opened for sibling jurisdictions.\n\n"
                    + _priority_blurb()
                ),
                labels=["bot-alert", "intent-propagation", "bottom-up"],
            )

    # --- Persist state ---
    if not dry_run:
        state = {
            "core_hash": core_hash,
            "jurisdiction_hashes": new_jur_hashes,
            "last_run": today,
            "last_actions": actions,
        }
        save_state(state)
        changed_paths.append(STATE_PATH)
        # dedupe
        uniq = []
        seen = set()
        for p in changed_paths:
            rp = p.resolve()
            if rp not in seen:
                seen.add(rp)
                uniq.append(p)
        if uniq and any(p != STATE_PATH for p in uniq):
            try:
                git_commit_and_push(
                    uniq,
                    f"bot(intent): propagation pass [{today}]",
                )
            except Exception as exc:
                print(f"[{BOT_TYPE}] Git commit skipped or failed: {exc}")
                print(f"[{BOT_TYPE}] Paths to review manually: {uniq}")
        elif uniq == [STATE_PATH] or (uniq and all(p.name.endswith("_state.json") or "intent_propagation" in p.name for p in uniq)):
            # baseline-only: still commit state if possible
            try:
                git_commit_and_push([STATE_PATH], f"bot(intent): baseline state [{today}]")
            except Exception as exc:
                print(f"[{BOT_TYPE}] State commit skipped: {exc}")

    print(f"\n[{BOT_TYPE}] Done. Actions: {len(actions)}")
    for a in actions:
        print(f"  - {a}")
    if not actions and prev_core is not None:
        print(f"[{BOT_TYPE}] No propagation needed.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Mutua intent propagation bot")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Detect and print actions without writing RFCs or state",
    )
    args = parser.parse_args()
    run(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
