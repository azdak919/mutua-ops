#!/usr/bin/env python3
"""
peer_contract.py — Shared contract for peer-equal Studio leaves.

Used by sovereign_bot and peer_adapt_bot so local form_options changes
(e.g. CA/QC) keep the same runtime shape as every other territory:
  - cooperative_types[] with id, ir, label, hint, defaultMembers
  - language_options, lexicon
  - IR → member composition (worker-only, user-only, multi)

Studio question-led journey reads packs only — never hardcodes QC.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any


GENERIC_TYPES: list[dict[str, Any]] = [
    {
        "id": "worker",
        "label": "Worker co-operative",
        "label_fr": "Coopérative de travailleurs",
        "ir": "worker",
        "hint": "Members work in the co-operative.",
        "defaultMembers": {"user": False, "worker": True, "support": False},
    },
    {
        "id": "consumer",
        "label": "Consumer / user co-operative",
        "label_fr": "Coopérative de consommateurs",
        "ir": "consumer",
        "hint": "Members use the co-operative's goods or services.",
        "defaultMembers": {"user": True, "worker": False, "support": False},
    },
    {
        "id": "multi",
        "label": "Multi-stakeholder co-operative",
        "label_fr": "Coopérative multi-parties",
        "ir": "multi_stakeholder",
        "hint": "Several member classes share governance.",
        "defaultMembers": {"user": True, "worker": True, "support": False},
    },
    {
        "id": "producer",
        "label": "Producer co-operative",
        "label_fr": "Coopérative de producteurs",
        "ir": "producer",
        "hint": "Members are independent producers using shared services.",
        "defaultMembers": {"user": True, "worker": False, "support": False},
    },
    {
        "id": "other",
        "label": "Other co-operative form",
        "label_fr": "Autre forme coopérative",
        "ir": "other",
        "hint": "Local statute may define additional forms.",
        "defaultMembers": {"user": True, "worker": False, "support": False},
    },
]

DEFAULT_LEXICON = {
    "mission": "mission",
    "missionLegal": "objects",
    "articles": "articles / constitution",
    "bylaws": "bylaws / internal rules",
    "board": "board / directors",
    "shares": "shares / capital",
    "patronage": "patronage / surplus allocation",
    "reserve": "reserve",
    "office": "registered office",
    "meeting": "general meeting",
}

DEFAULT_LANGUAGE_OPTIONS = [
    {"value": "en", "label": "English"},
    {"value": "fr", "label": "Français"},
    {"value": "local", "label": "Local official language"},
]


def normalize_ir(ir: str | None, type_id: str | None = None) -> str:
    raw = str(ir or type_id or "other").strip().lower()
    aliases = {
        "travail": "worker",
        "travailleurs": "worker",
        "travailleurs_actionnaire": "worker_shareholder",
        "worker_shareholder": "worker_shareholder",
        "scop": "worker",
        "consommateurs": "consumer",
        "consumer": "consumer",
        "producteurs": "producer",
        "producer": "producer",
        "solidarite": "multi_stakeholder",
        "solidarité": "multi_stakeholder",
        "multi": "multi_stakeholder",
        "multi_stakeholder": "multi_stakeholder",
        "scic": "multi_stakeholder",
        "user": "consumer",
    }
    return aliases.get(raw, raw)


def default_members_for_ir(ir: str) -> dict[str, bool]:
    """Canonical membership shape for Studio question-led composition."""
    n = normalize_ir(ir)
    if n in ("worker", "worker_shareholder"):
        return {"user": False, "worker": True, "support": False}
    if n in ("consumer", "producer"):
        return {"user": True, "worker": False, "support": False}
    if n in ("multi_stakeholder",):
        return {"user": True, "worker": True, "support": False}
    return {"user": True, "worker": False, "support": False}


def member_mode_for_ir(ir: str) -> str:
    """Studio UI mode: worker_only | user_only | multi | free."""
    n = normalize_ir(ir)
    if n in ("worker", "worker_shareholder"):
        return "worker_only"
    if n in ("consumer", "producer"):
        return "user_only"
    if n in ("multi_stakeholder",):
        return "multi"
    return "free"


def ensure_types(types: list | None) -> list[dict[str, Any]]:
    if not types or not isinstance(types, list):
        return deepcopy(GENERIC_TYPES)
    out: list[dict[str, Any]] = []
    for item in types:
        if not isinstance(item, dict):
            continue
        base = dict(item)
        tid = str(base.get("id") or "other")
        ir = normalize_ir(base.get("ir"), tid)
        base["id"] = tid
        base["ir"] = ir
        if not base.get("label"):
            base["label"] = tid.replace("_", " ").title()
        if not base.get("hint"):
            base["hint"] = f"Local co-operative form: {base['label']}"
        # Align membership to IR (local law types must not invent multi for pure worker forms)
        dm = base.get("defaultMembers")
        canon = default_members_for_ir(ir)
        if not isinstance(dm, dict):
            base["defaultMembers"] = canon
        else:
            # Force worker-only / user-only shapes; keep multi flexible if support was set
            mode = member_mode_for_ir(ir)
            if mode == "worker_only":
                base["defaultMembers"] = {"user": False, "worker": True, "support": False}
            elif mode == "user_only":
                base["defaultMembers"] = {
                    "user": True,
                    "worker": False,
                    "support": bool(dm.get("support")),
                }
            else:
                base["defaultMembers"] = {
                    "user": bool(dm.get("user", True)),
                    "worker": bool(dm.get("worker", True if mode == "multi" else False)),
                    "support": bool(dm.get("support", False)),
                }
                if mode == "multi" and not (
                    base["defaultMembers"]["user"] or base["defaultMembers"]["worker"]
                ):
                    base["defaultMembers"] = canon
        base["memberMode"] = member_mode_for_ir(ir)
        out.append(base)
    return out or deepcopy(GENERIC_TYPES)


def complete_form_options(existing: dict | None, leaf_name: str) -> dict[str, Any]:
    fo = dict(existing or {})
    fo.setdefault("schema_version", "1.0")
    fo.setdefault("jurisdiction", leaf_name)
    lexicon = dict(fo.get("lexicon") or {})
    for k, v in DEFAULT_LEXICON.items():
        if lexicon.get(k) in (None, ""):
            lexicon[k] = v
    fo["lexicon"] = lexicon
    if not fo.get("language_options"):
        fo["language_options"] = list(DEFAULT_LANGUAGE_OPTIONS)
    fo["cooperative_types"] = ensure_types(fo.get("cooperative_types"))
    fo.setdefault(
        "mission_legal_note",
        f"Objects under local co-operative law — {leaf_name}.",
    )
    # Journey contract for Studio (all leaves)
    journey = dict(fo.get("journey") or {})
    journey.setdefault("style", "question_choices")
    journey.setdefault("document_role", "founding_assembly_dossier")
    journey.setdefault(
        "notes",
        "Types and membership come from cooperative_types; UI is single-choice questions with explanations.",
    )
    fo["journey"] = journey
    return fo


def validate_pack_peer_contract(pack: dict) -> list[str]:
    """Return list of contract errors for a Studio pack."""
    errs: list[str] = []
    lid = pack.get("leafId") or pack.get("key") or "?"
    types = pack.get("types") or (pack.get("formOptions") or {}).get("cooperative_types") or []
    if not types:
        errs.append(f"{lid}: missing types/cooperative_types")
        return errs
    for t in types:
        if not isinstance(t, dict):
            errs.append(f"{lid}: type not object")
            continue
        for field in ("id", "ir", "label", "hint"):
            if not t.get(field):
                errs.append(f"{lid}: type {t.get('id')} missing {field}")
        dm = t.get("defaultMembers")
        if not isinstance(dm, dict):
            errs.append(f"{lid}: type {t.get('id')} missing defaultMembers")
        else:
            ir = normalize_ir(t.get("ir"), t.get("id"))
            mode = member_mode_for_ir(ir)
            if mode == "worker_only" and (dm.get("user") or dm.get("support") or not dm.get("worker")):
                errs.append(f"{lid}: type {t.get('id')} worker IR must be workers-only")
    fo = pack.get("formOptions") or {}
    if not fo.get("language_options"):
        errs.append(f"{lid}: missing formOptions.language_options")
    return errs
