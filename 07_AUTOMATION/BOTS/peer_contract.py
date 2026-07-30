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


# Seules feuilles dont la note juridique de mission a été vérifiée par un
# humain : ca-qc (« objet », C-67.2) et ca-on (« objects », CCA). Partout
# ailleurs la note reste vide — cf. scripts/check_pack_isolation.py.
VERIFIED_MISSION_NOTE_LEAVES = frozenset({"ca-qc", "qc", "ca-on", "on"})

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

# Path head (country) → primary official language for UI + documents
COUNTRY_PRIMARY_LANG: dict[str, str] = {
    "AR": "es", "BO": "es", "CL": "es", "CO": "es", "CR": "es", "CU": "es",
    "DO": "es", "EC": "es", "ES": "es", "GT": "es", "HN": "es", "MX": "es",
    "NI": "es", "PA": "es", "PE": "es", "PY": "es", "SV": "es", "UY": "es",
    "VE": "es",
    "BR": "pt", "PT": "pt", "AO": "pt", "MZ": "pt",
    "FR": "fr", "BE": "fr", "LU": "fr", "MC": "fr", "SN": "fr", "CI": "fr",
    "CM": "fr", "CD": "fr", "MG": "fr", "HT": "ht",
    "DE": "de", "AT": "de", "CH": "de",
    "IT": "it", "NL": "nl", "PL": "pl", "RO": "ro", "SE": "sv", "FI": "fi",
    "UA": "uk", "RU": "ru", "TR": "tr",
    "CN": "zh", "JP": "ja", "KR": "ko", "TH": "th", "VN": "vi", "ID": "id",
    "MY": "ms", "PH": "tl",
    "SA": "ar", "AE": "ar", "EG": "ar", "MA": "ar",
    "IL": "he", "IR": "fa",
    "IN": "en", "AU": "en", "NZ": "en", "GB": "en", "UK": "en", "US": "en",
    "IE": "en", "ZA": "en", "CA": "en",
}

LANG_LABELS: dict[str, str] = {
    "en": "English",
    "fr": "Français",
    "es": "Español",
    "pt": "Português",
    "de": "Deutsch",
    "it": "Italiano",
    "zh": "中文",
    "ja": "日本語",
    "ko": "한국어",
    "ar": "العربية",
    "ru": "Русский",
    "tr": "Türkçe",
    "id": "Bahasa Indonesia",
    "nl": "Nederlands",
    "pl": "Polski",
    "sv": "Svenska",
    "fi": "Suomi",
    "uk": "Українська",
    "ht": "Kreyòl",
    "he": "עברית",
    "fa": "فارسی",
    "vi": "Tiếng Việt",
    "th": "ไทย",
    "ms": "Bahasa Melayu",
    "tl": "Tagalog",
}


def _load_registry_jurisdictions() -> list[dict]:
    """MO-D1: load jurisdictions list from registry when multi-repo checkout exists."""
    import json
    import os
    from pathlib import Path

    candidates: list[Path] = []
    env = os.environ.get("MUTUA_JURISDICTIONS_ROOT")
    if env:
        candidates.append(Path(env) / "registry" / "registry.json")
    here = Path(__file__).resolve()
    ops = here.parents[2]
    candidates.append(ops.parent / "mutua-jurisdictions" / "registry" / "registry.json")
    candidates.append((ops / ".." / "mutua-jurisdictions" / "registry" / "registry.json").resolve())

    for path in candidates:
        try:
            reg = json.loads(path.resolve().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            continue
        juris = reg.get("jurisdictions")
        if isinstance(juris, list) and juris:
            return [j for j in juris if isinstance(j, dict)]
    return []


_REGISTRY_JURISDICTIONS = _load_registry_jurisdictions()


def _lang_from_registry_leaf(leaf_name: str) -> str | None:
    """Match leaf path / id exactly — never roll up to country (ui_languages order varies)."""
    if not _REGISTRY_JURISDICTIONS:
        return None
    path = str(leaf_name or "").replace("\\", "/").strip("/")
    if not path:
        return None
    norm = path.lower().replace("_", "-")
    for j in _REGISTRY_JURISDICTIONS:
        jid = str(j.get("id") or "").lower()
        leaf = str(j.get("leaf_path") or "").replace("\\", "/").strip("/").lower()
        if jid in (norm, norm.replace("/", "-")) or leaf == path.lower() or leaf == norm:
            # deposit_languages = langue juridique locale ; ui_languages est
            # souvent FR-first pour le studio, pas la langue du droit local.
            langs = j.get("deposit_languages") or j.get("ui_languages") or []
            if langs:
                return str(langs[0]).split("-")[0].lower()
    return None


def primary_lang_for_leaf(leaf_name: str, existing_ui: dict | None = None) -> str:
    """Official language of the jurisdiction (UI + document)."""
    ui = existing_ui if isinstance(existing_ui, dict) else {}
    raw = str(ui.get("language") or "").strip().lower().split("-")[0]
    if raw:
        return raw
    from_reg = _lang_from_registry_leaf(leaf_name)
    if from_reg:
        return from_reg
    path = str(leaf_name or "").replace("\\", "/").strip("/")
    if path.upper() in ("CA/QC", "CA-QC", "QC"):
        return "fr"
    head = path.split("/")[0].upper() if path else ""
    if head in COUNTRY_PRIMARY_LANG:
        return COUNTRY_PRIMARY_LANG[head]
    # leaf id style ca-qc
    lid = path.lower().replace("_", "-")
    if lid in ("ca-qc", "qc"):
        return "fr"
    if lid.startswith("ca-"):
        return "en"
    return "en"


def language_options_for(lang: str) -> list[dict[str, str]]:
    code = (lang or "en").split("-")[0].lower()
    label = LANG_LABELS.get(code, code.upper())
    opts = [{"value": code, "label": label}]
    if code != "en":
        opts.append({"value": "en", "label": "English"})
    if code != "fr":
        opts.append({"value": "fr", "label": "Français"})
    return opts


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
    ui = dict(fo.get("ui") or {})
    primary = primary_lang_for_leaf(leaf_name, ui)
    ui["language"] = ui.get("language") or primary
    fo["ui"] = ui
    lexicon = dict(fo.get("lexicon") or {})
    for k, v in DEFAULT_LEXICON.items():
        if lexicon.get(k) in (None, ""):
            lexicon[k] = v
    fo["lexicon"] = lexicon
    if not fo.get("language_options"):
        fo["language_options"] = language_options_for(primary)
    fo["cooperative_types"] = ensure_types(fo.get("cooperative_types"))
    # Vide par défaut : un synonyme juridique local ne s'invente pas. Seules les
    # feuilles humainement vérifiées en portent un, via LIVE_OVERRIDES dans
    # scripts/build_pack_projections.py (ca-qc « objet », ca-on « objects »).
    fo.setdefault("mission_legal_note", "")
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
    ui_lang = (pack.get("uiLang") or pack.get("lang") or "").strip().lower()
    fo_ui = (fo.get("ui") or {}).get("language") if isinstance(fo.get("ui"), dict) else None
    if not ui_lang and not fo_ui:
        errs.append(f"{lid}: missing pack uiLang / formOptions.ui.language")
    # Même règle que scripts/check_pack_isolation.py, mais au niveau du
    # générateur : un synonyme juridique non vérifié ne doit pas naître ici.
    if lid not in VERIFIED_MISSION_NOTE_LEAVES:
        note = (pack.get("missionLegalNote") or fo.get("mission_legal_note") or "").strip()
        if note:
            errs.append(
                f"{lid}: unexpected non-empty missionLegalNote (only ca-qc/ca-on verified)"
            )
    return errs
