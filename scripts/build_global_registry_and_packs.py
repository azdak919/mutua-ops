#!/usr/bin/env python3
"""
Build Mutua Atlas Registry + per-jurisdiction versioned packs (global).

Registry = catalogue only (no legal rules as SSOT).
Packs = derived projections from leaf blueprints + pack projections.

Peer model: every non-deprecated leaf is fully Studio-usable.
Missing form/lexicon/type fields are auto-completed with neutral defaults
so the founder journey is equitable across all territories. Depth review
is not a product grade ladder — bots keep packs complete.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stable_json import CATALOG_VOLATILE_KEYS, unchanged, write_json_stable  # noqa: E402

OPS = Path(os.environ.get("MUTUA_OPS_ROOT", Path(__file__).resolve().parents[1])).resolve()
JUR = Path(os.environ.get("MUTUA_JURISDICTIONS_ROOT", OPS.parent / "mutua-jurisdictions")).resolve()
STUDIO = Path(os.environ.get("MUTUA_STUDIO_ROOT", OPS.parent / "mutua-studio")).resolve()
SPEC = Path(os.environ.get("MUTUA_SPEC_ROOT", OPS.parent / "mutua-spec")).resolve()

RUNTIME_IN = STUDIO / "web" / "assets" / "jurisdictions" / ".runtime-packs.ephemeral.json"
OUT_REG_CANON = JUR / "registry" / "registry.json"
OUT_PUBLIC = STUDIO / "public"
OUT_REG_PUBLIC = OUT_PUBLIC / "registry" / "index.json"
OUT_PACKS = OUT_PUBLIC / "packs"
OUT_ASSETS = STUDIO / "web" / "assets" / "jurisdictions"

# Neutral cooperative types — complete Studio contract fields for every leaf.
GENERIC_TYPES = [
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
        "defaultMembers": {"user": True, "worker": True, "support": True},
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


def path_to_id(path: str) -> str:
    """Align with pack projection keys (CA/QC → ca-qc; AU/NSW → au-nsw; FR → fr)."""
    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) == 1:
        return parts[0].lower()
    return "-".join(p.lower() for p in parts)


def grade_for(key: str, leaf_status: str, leaf_path: Path) -> str:
    """Peer model: no S0–S3 ladder. Deprecated → SX; everything else → peer."""
    if leaf_status in ("deprecated", "sx"):
        return "SX"
    return "peer"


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
    env = os.environ.copy()
    env["MUTUA_OPS_ROOT"] = str(OPS)
    env["MUTUA_JURISDICTIONS_ROOT"] = str(JUR)
    env["MUTUA_STUDIO_ROOT"] = str(STUDIO)
    env["MUTUA_SPEC_ROOT"] = str(SPEC)
    subprocess.run(
        [sys.executable, str(OPS / "scripts" / "build_pack_projections.py"), "--skip-scaffold"],
        cwd=str(OPS),
        env=env,
        check=False,
    )
    if RUNTIME_IN.exists():
        data = json.loads(RUNTIME_IN.read_text(encoding="utf-8"))
        return data.get("packs") or data
    return {}


def ensure_types(types: list) -> list:
    # Prefer shared peer contract (worker-only IR, multi, etc.)
    contract = OPS / "07_AUTOMATION" / "BOTS" / "peer_contract.py"
    if contract.exists():
        import importlib.util

        spec = importlib.util.spec_from_file_location("peer_contract", contract)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return list(mod.ensure_types(types))
    if not types or not isinstance(types, list):
        types = list(GENERIC_TYPES)
    out = []
    for item in types:
        if not isinstance(item, dict):
            continue
        base = {k: v for k, v in item.items()}
        tid = base.get("id") or "other"
        if not base.get("ir"):
            base["ir"] = tid
        if not base.get("label"):
            base["label"] = tid.replace("_", " ").title()
        if not base.get("hint"):
            base["hint"] = f"Local co-operative form: {base['label']}"
        if not isinstance(base.get("defaultMembers"), dict):
            base["defaultMembers"] = {"user": True, "worker": False, "support": False}
        out.append(base)
    return out or list(GENERIC_TYPES)


def complete_pack_runtime(pack: dict) -> dict:
    """Auto-populate any missing runtime contract so every peer leaf is Studio-complete."""
    lexicon = dict(pack.get("lexicon") or {})
    for k, v in DEFAULT_LEXICON.items():
        if lexicon.get(k) in (None, ""):
            lexicon[k] = v
    pack["lexicon"] = lexicon

    form_options = dict(pack.get("formOptions") or {})
    if not form_options.get("language_options"):
        form_options["language_options"] = list(DEFAULT_LANGUAGE_OPTIONS)
    if not form_options.get("lexicon"):
        form_options["lexicon"] = dict(lexicon)
    # Keep cooperative_types aligned with types
    types = ensure_types(pack.get("types") or form_options.get("cooperative_types") or [])
    pack["types"] = types
    form_options["cooperative_types"] = types
    pack["formOptions"] = form_options

    if pack.get("regionMode") == "select" and not form_options.get("regions"):
        # Fall back to free-text region so the form never blocks
        pack["regionMode"] = "text"

    # Peer equality: no depth ladder in product
    if pack.get("grade") != "SX":
        pack["grade"] = "peer"
        pack["fieldReady"] = True
        pack["disclaimerLevel"] = "standard"
        pack["publication"] = {
            "visible_in_atlas": True,
            "visible_in_studio": True,
        }
        pack["usableInStudio"] = True
        pack["runtimeReadiness"] = {"status": "ready", "missing": []}
    return pack


def leaf_publication_override(leaf_fs: Path) -> dict:
    """Lire la décision de publication propre à la feuille (publication.json).

    Le registre est régénéré à chaque exécution : une modification faite à la
    main dans registry.json (ex. masquer l'Union africaine du Studio) était
    écrasée par le bot suivant, qui republiait la juridiction et cassait l'e2e.
    La décision vit donc dans la feuille et le générateur la respecte.
    """
    f = leaf_fs / "publication.json"
    if not f.exists():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


orientation_map: dict = {}


def leaf_orientation(leaf_fs: Path) -> dict:
    """Lire la table du questionnaire d'orientation de la feuille (orientation.json)."""
    f = leaf_fs / "orientation.json"
    if not f.exists():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return {k: data[k] for k in ("questions", "options", "rules", "types", "text", "scope") if k in data}


def jid_for_orientation(path: str, leaf_fs: Path) -> str:
    try:
        return json.loads((leaf_fs / "orientation.json").read_text(encoding="utf-8"))["jurisdiction"]
    except Exception:
        return path.lower().replace("/", "-")


def leaf_languages(leaf_fs: Path, lang: str) -> dict:
    """Lire la table des langues de la feuille (languages.json).

    Langues officielles et langue par défaut, avec leur source officielle.
    Sans table : la langue du texte de loi de la feuille.
    """
    f = leaf_fs / "languages.json"
    data = {}
    if f.exists():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    official = [str(x) for x in (data.get("official") or []) if x] or [lang]
    default = data.get("default") if data.get("default") in official else official[0]
    return {
        "official": official,
        "default": default,
        "choice": data.get("choice") if data.get("choice") in ("fixed", "user") else "fixed",
        "basis": data.get("basis") or "language_of_the_law",
        "source": data.get("source") or {},
    }


def studio_coverage() -> dict:
    """Langues prêtes dans le Studio (dictionnaires d'interface, gabarits de documents)."""
    f = STUDIO / "web" / "assets" / "i18n" / "coverage.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    return {
        "ui": data.get("ui_ready") or ["fr", "en"],
        "doc": data.get("doc_ready") or ["fr", "en"],
        # Exception par territoire : { "ec": ["es"] } rend prêts les documents d'un seul territoire
        # sans basculer toute la langue (les autres territoires hispanophones restent « Bientôt »).
        "doc_by_jur": data.get("doc_ready_by_jurisdiction") or {},
    }


def keep_if_unchanged(path: Path, pack_body: dict) -> dict:
    """Rendre le pack déjà sur disque si seule la provenance a bougé.

    Sans cela, chaque exécution des bots réécrit 190 packs et le registre avec
    un simple horodatage neuf, pousse un commit « rebuild packs » sans
    changement réel, et déclenche CI, DCO et déploiement Pages pour rien.
    """
    if not path.exists():
        return pack_body
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return pack_body
    return previous if unchanged(previous, pack_body) else pack_body


def is_filled_intent_map(path: Path) -> bool:
    """True only for an INTENT_MAP a human actually filled in.

    scaffold_jurisdictions écrit un gabarit « generated template » dont chaque
    intention vaut [TODO]. Le compter comme artefact juridique ferait passer la
    feuille en « données locales enrichies » sans qu'aucun droit local n'ait été
    lu — la même invention que la note de mission générique.
    """
    if not path.exists():
        return False
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return False
    if "draft scaffold" in text.lower() or "generated template" in text.lower():
        return False
    return "[TODO" not in text


def depth_signal(pack: dict, leaf_fs: Path) -> dict:
    """Soft transparency: base structure vs locally enriched — not a grade ladder."""
    cov = pack.get("coverage") or {}
    fo = pack.get("formOptions") or {}
    # Enriched if leaf has human legal artifacts beyond auto form scaffold
    enriched = bool(
        cov.get("has_concordance")
        or cov.get("has_statuts")
        or cov.get("has_intent_map")
        or (leaf_fs / "REFERENCE_LEGALE.md").exists()
        or (leaf_fs / "LEXIQUE.md").exists()
    )
    # form_options alone from sovereign is still "base" unless other signals
    if not enriched and (leaf_fs / "form_options.json").exists():
        # Treat as base if only structural completeness
        pass
    label = "enriched" if enriched else "base"
    return {
        "label": label,
        "label_fr": "données locales enrichies" if enriched else "structure de base",
        "label_en": "locally enriched data" if enriched else "base structure",
        "signals": {
            "concordance": bool(cov.get("has_concordance")),
            "statuts": bool(cov.get("has_statuts")),
            "intent_map": bool(cov.get("has_intent_map")),
            "form_options": bool(cov.get("has_form_options") or fo),
        },
    }


def runtime_contract_missing(pack: dict) -> list[str]:
    """Mirror Studio's structural readiness checks for published metadata."""
    missing: list[str] = []
    form_options = pack.get("formOptions") or {}
    lexicon = pack.get("lexicon") or {}
    types = pack.get("types") or []
    for field in (
        "mission", "missionLegal", "articles", "bylaws", "board",
        "shares", "patronage", "reserve", "office", "meeting",
    ):
        if lexicon.get(field) in (None, ""):
            missing.append(f"lexicon.{field}")
    if not form_options:
        missing.append("formOptions")
    if not form_options.get("language_options"):
        missing.append("formOptions.language_options")
    if not types:
        missing.append("types")
    for index, item in enumerate(types):
        if not isinstance(item, dict):
            missing.append(f"types[{index}]")
            continue
        for field in ("id", "ir", "label", "hint", "defaultMembers"):
            if item.get(field) in (None, ""):
                missing.append(f"types[{index}].{field}")
    if pack.get("regionMode") == "select" and not form_options.get("regions"):
        missing.append("formOptions.regions")
    return list(dict.fromkeys(missing))


NAMES_FR = json.loads((Path(__file__).resolve().parent / "names_fr.json").read_text(encoding="utf-8"))


def main() -> int:
    runtime = load_runtime_packs()
    if not runtime:
        print("FAIL: no pack projections (build_pack_projections produced nothing)", file=sys.stderr)
        return 1

    source_commit = git_head(JUR)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today = now[:10]

    jurisdictions = []
    coverage = studio_coverage()
    packs_written = 0

    OUT_PACKS.mkdir(parents=True, exist_ok=True)
    OUT_REG_PUBLIC.parent.mkdir(parents=True, exist_ok=True)
    OUT_REG_CANON.parent.mkdir(parents=True, exist_ok=True)
    OUT_ASSETS.mkdir(parents=True, exist_ok=True)

    # Source: pack projections keyed by leaf id (from blueprints worldwide)
    for key, pack_src in sorted(runtime.items(), key=lambda kv: kv[0]):
        if not isinstance(pack_src, dict):
            continue
        path = pack_src.get("path") or key
        lid = path_to_id(path)
        key = pack_src.get("key") or lid
        leaf_fs = JUR / path
        status_raw = pack_src.get("status") or "scaffold"
        if status_raw == "planned":
            # Not published — no official source identifiable enough for Atlas
            continue

        grade = grade_for(key, status_raw, leaf_fs)
        if grade == "SX":
            status = "deprecated"
        else:
            # Peer equality: published leaves are active for founders
            status = "active" if status_raw not in ("deprecated", "sx") else "deprecated"

        ver = "1.0.0" if grade != "SX" else "0.0.0"
        last_verified = None
        for st in sorted(leaf_fs.glob(".bot_state/*_state.json")):
            try:
                js = json.loads(st.read_text(encoding="utf-8"))
                candidate = js.get("last_verified")
                # Plusieurs bots datent la même feuille. Garder la vérification
                # la plus récente (dates ISO, comparables lexicalement) : sinon
                # la valeur retenue dépend de l'ordre de glob, propre au système
                # de fichiers, et les packs churnent d'une exécution à l'autre.
                if candidate and (last_verified is None or candidate > last_verified):
                    last_verified = candidate
            except Exception:
                pass
        # Relance phase 0 : jamais de date inventée. Sans vérification réelle,
        # la juridiction reste « non vérifiée » (null).

        lang = pack_src.get("lang") or pack_src.get("langDefault") or "en"
        form_options = pack_src.get("formOptions") or {}
        if not form_options and (leaf_fs / "form_options.json").exists():
            try:
                form_options = json.loads((leaf_fs / "form_options.json").read_text(encoding="utf-8"))
            except Exception:
                form_options = {}
        ui_contract = form_options.get("ui") if isinstance(form_options.get("ui"), dict) else {}
        region_contract = ui_contract.get("region") if isinstance(ui_contract.get("region"), dict) else {}

        names = {
            "en": pack_src.get("name_en") or pack_src.get("name") or path,
            lang: pack_src.get("name") or path,
        }
        # Nom français : champ name_fr de la feuille, sinon le catalogue
        # scripts/names_fr.json ; l'anglais ne sert qu'en dernier recours.
        names["fr"] = pack_src.get("name_fr") or NAMES_FR.get(lid) or names.get("fr") or names["en"]

        types = ensure_types(
            form_options.get("cooperative_types") or pack_src.get("types") or []
        )
        type_labels = form_options.get("type_labels") or pack_src.get("typeLabels") or {}
        if not type_labels:
            type_labels = {
                t.get("id"): (t.get("label_fr") if lang == "fr" else t.get("label")) or t.get("id")
                for t in types
                if isinstance(t, dict) and t.get("id")
            }

        law = pack_src.get("law") or {}
        if isinstance(law, str):
            law = {"name": law, "source_url": "", "registry": ""}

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
            "key": key,
            "name": pack_src.get("name") or path,
            "name_en": pack_src.get("name_en") or names["en"],
            "countryName": pack_src.get("countryName") or path.split("/")[0],
            "countryName_en": pack_src.get("countryName_en") or pack_src.get("countryName") or path.split("/")[0],
            "law": {
                "name": law.get("name") or "Local co-operative statute (verify)",
                "source_url": law.get("source_url") or "",
                "registry": law.get("registry") or "",
                **({"citation": law["citation"]} if law.get("citation") else {}),
            },
            "legalSources": [
                {
                    "name": law.get("name") or "",
                    "url": law.get("source_url") or "",
                }
            ],
            "lexicon": form_options.get("lexicon") or pack_src.get("lexicon") or {},
            "constraints": form_options.get("constraints") or pack_src.get("constraints") or {},
            "formOptions": form_options,
            "types": types,
            "typeLabels": type_labels,
            # La projection (LIVE_OVERRIDES) prime : elle porte les seules notes
            # humainement vérifiées. form_options ne sert que de repli, sinon une
            # note générée écrase le libellé vérifié (cas ca-on).
            "missionLegalNote": pack_src.get("missionLegalNote")
            or form_options.get("mission_legal_note")
            or "",
            "examples": pack_src.get("examples") or {},
            "coverage": {
                "has_concordance": (leaf_fs / "CONCORDANCE.md").exists(),
                "has_statuts": (leaf_fs / "STATUTS_TYPE.md").exists(),
                "has_intent_map": is_filled_intent_map(leaf_fs / "INTENT_MAP.md"),
                "has_form_options": (leaf_fs / "form_options.json").exists(),
            },
            "templates": {},
            # Territory language triple: UI + document default share one code
            "lang": (ui_contract.get("language") or pack_src.get("uiLang") or lang),
            "langDefault": (ui_contract.get("language") or pack_src.get("uiLang") or pack_src.get("langDefault") or lang),
            "uiLang": ui_contract.get("language") or pack_src.get("uiLang") or lang,
            "province": pack_src.get("province") or pack_src.get("name") or path,
            # "" = pas de code ISO (ex. AU = Union africaine) : ne pas retomber sur la tête du chemin.
            "countryCodes": pack_src["countryCodes"] if "countryCodes" in pack_src else path.split("/")[0].lower(),
            "stateNames": pack_src.get("stateNames") or [str(pack_src.get("name") or path).lower()],
            "regionMode": region_contract.get("mode") or pack_src.get("regionMode") or "text",
            "regionLabelFr": region_contract.get("label") or pack_src.get("regionLabelFr") or "Région",
            "regionLabelEn": region_contract.get("label_en") or pack_src.get("regionLabelEn") or "Region",
            # Depth and runtime readiness are deliberately separate signals.
            "fieldReady": grade != "SX",
            "disclaimerLevel": "standard",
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
            "generatorUrl": pack_src.get("generatorUrl") or f"web/generate.html?jur={key}",
        }
        # Peer model: complete contract, then mark ready (except deprecated SX)
        if grade != "SX":
            pack_body = complete_pack_runtime(pack_body)
            grade = "peer"
            pack_body["grade"] = "peer"
            pack_body["depthSignal"] = depth_signal(pack_body, leaf_fs)
        else:
            runtime_missing = runtime_contract_missing(pack_body)
            pack_body["runtimeReadiness"] = {
                "status": "ready" if not runtime_missing else "incomplete",
                "missing": runtime_missing,
            }
            pack_body["usableInStudio"] = False
        pack_body["contentHash"] = content_hash(
            {k: v for k, v in pack_body.items() if k != "contentHash"}
        )

        pack_id = pack_body["leafId"]
        pack_dir = OUT_PACKS / pack_id
        pack_dir.mkdir(parents=True, exist_ok=True)
        fname = f"{pack_id}@{ver}.json"
        pack_path = pack_dir / fname
        pack_body = keep_if_unchanged(pack_path, pack_body)
        pack_path.write_text(json.dumps(pack_body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        leaf_manifest = {
            "leafId": pack_id,
            "current": ver,
            "versions": [
                {
                    "version": ver,
                    "file": fname,
                    "contentHash": pack_body["contentHash"],
                    "grade": grade,
                    # Suit le pack : réutiliser son horodatage quand il n'a pas
                    # changé, sinon le manifeste churne à sa place.
                    "generatedAt": pack_body.get("generatedAt", now),
                }
            ],
        }
        (pack_dir / "manifest.json").write_text(
            json.dumps(leaf_manifest, indent=2) + "\n", encoding="utf-8"
        )
        assets_pack = OUT_ASSETS / "packs" / pack_id
        assets_pack.mkdir(parents=True, exist_ok=True)
        (assets_pack / fname).write_text(pack_path.read_text(encoding="utf-8"), encoding="utf-8")
        (assets_pack / "manifest.json").write_text(
            json.dumps(leaf_manifest, indent=2) + "\n", encoding="utf-8"
        )
        packs_written += 1

        # Pays : champ « country » du BLUEPRINT (AUS/* → AU ; AU = Union africaine → XAU), sinon tête du chemin.
        country = path.split("/")[0] if "/" in path else path
        try:
            country = json.loads((leaf_fs / "REF" / "BLUEPRINT.json").read_text(encoding="utf-8")).get("country") or country
        except (OSError, ValueError):
            pass
        subdiv = path.split("/")[1] if "/" in path else None
        pub_override = leaf_publication_override(leaf_fs)
        langs = leaf_languages(leaf_fs, lang)
        orient = leaf_orientation(leaf_fs)
        if orient:
            orientation_map[jid_for_orientation(path, leaf_fs)] = orient
        langs["ui_ready"] = langs["default"] in coverage["ui"]
        langs["doc_ready"] = langs["default"] in coverage["doc"] or langs["default"] in (
            coverage["doc_by_jur"].get(jid_for_orientation(path, leaf_fs)) or []
        )
        langs["fallback"] = "" if langs["ui_ready"] else "en"
        if not langs["doc_ready"]:
            # Documents dans une autre langue officielle déjà prête pour ce territoire
            # (ex. es-ct : catalan pas prêt, documents en espagnol).
            by_jur = coverage["doc_by_jur"].get(jid_for_orientation(path, leaf_fs)) or []
            for c in langs.get("official") or []:
                if c in by_jur:
                    langs["fallback"] = c
                    langs["doc_ready"] = True
                    break
        ui_langs = [langs["default"]]
        for c in langs["official"] + ["en", "fr"]:
            if c not in ui_langs:
                ui_langs.append(c)
        publication = {
            "visible_in_atlas": grade != "SX",
            "visible_in_studio": grade != "SX",
        }
        for flag in ("visible_in_atlas", "visible_in_studio"):
            if pub_override.get(flag) is False:
                publication[flag] = False
        # Couverture partielle (hachuré) : loi seulement sectorielle (agricole, mise en marché, électricité…).
        if pub_override.get("coverage") == "partial":
            publication["coverage"] = "partial"
            if pub_override.get("coverage_reason"):
                publication["coverage_reason"] = pub_override["coverage_reason"]
        entry = {
            "id": pack_id,
            "country": country,
            "subdivision": subdiv,
            "names": names,
            "deposit_languages": langs["official"],
            "languages": langs,
            # Langue du territoire d'abord, puis les langues de repli. Un
            # list(set(...)) rendait l'ordre dépendant du hachage : chaque
            # exécution réécrivait registre et content_hash sans changement
            # réel, et les bots repoussaient 300 fichiers pour rien.
            "ui_languages": ui_langs,
            "status": status,
            "grade": grade,
            "spec_compat": ">=1.0 <2.0",
            "leaf_path": path,
            "current_leaf_version": ver,
            "current_pack_version": ver,
            "last_verified": last_verified,
            "maintainer_status": "maintained" if grade != "SX" else "unknown",
            "law_name": law.get("name") or "",
            "source_url": law.get("source_url") or "",
            "legal_system": pack_src.get("legal_system") or "",
            "publication": publication,
            "pack": {
                "path": f"packs/{pack_id}/{fname}",
                "content_hash": pack_body["contentHash"],
                "source_commit": source_commit,
                "readiness": pack_body["runtimeReadiness"],
                "depth_signal": pack_body.get("depthSignal"),
            },
        }
        if isinstance(pub_override.get("soon_reason"), dict):
            entry["soon_reason"] = pub_override["soon_reason"]
        jurisdictions.append(entry)

    jurisdictions.sort(key=lambda x: x["id"])

    registry = {
        "schema_version": "1",
        "github_owner": "azdak919",
        "generated_at": now,
        "notes": [
            "Registry is a catalogue only — legal expression lives in jurisdiction leaves.",
            "Packs are derived projections built by mutua-ops bots.",
            "Peer model: every non-deprecated leaf is fully Studio-usable.",
            "Soft transparency: depthSignal base|enriched (not a grade ladder).",
            "Missing form/lexicon fields are auto-completed with neutral defaults.",
            "Global coverage — no grade ladder, no regional-club filter.",
        ],
        "counts": {
            "total": len(jurisdictions),
            "peer": sum(1 for j in jurisdictions if j["grade"] == "peer"),
            "SX": sum(1 for j in jurisdictions if j["grade"] == "SX"),
            "ready": sum(
                1
                for j in jurisdictions
                if (j.get("pack") or {}).get("readiness", {}).get("status") == "ready"
            ),
        },
        "jurisdictions": jurisdictions,
    }

    write_json_stable(OUT_REG_CANON, registry, volatile_keys=CATALOG_VOLATILE_KEYS)
    write_json_stable(OUT_REG_PUBLIC, registry, volatile_keys=CATALOG_VOLATILE_KEYS)
    write_json_stable(OUT_ASSETS / "registry.json", registry, volatile_keys=CATALOG_VOLATILE_KEYS)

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
    write_json_stable(
        OUT_PUBLIC / "registry" / "packs-manifest.json",
        global_manifest,
        volatile_keys=CATALOG_VOLATILE_KEYS,
    )
    write_json_stable(
        OUT_ASSETS / "packs-manifest.json",
        global_manifest,
        volatile_keys=CATALOG_VOLATILE_KEYS,
    )

    def hub_card(j):
        return {
            "id": j["id"],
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
            "usable_in_studio": (j.get("pack") or {}).get("readiness", {}).get("status") == "ready",
            "runtime_readiness": (j.get("pack") or {}).get("readiness", {}),
            "lang_default": (j.get("languages") or {}).get("default"),
            "lang_official": (j.get("languages") or {}).get("official"),
        }

    # Atlas lists all published jurisdictions; wizard readiness is explicit.
    all_cards = [hub_card(j) for j in jurisdictions if j["grade"] != "SX"]
    ready_cards = [card for card in all_cards if card["usable_in_studio"]]
    incomplete_cards = [card for card in all_cards if not card["usable_in_studio"]]
    hub_out = {
        "schema_version": "1",
        "generated_at": now,
        "jurisdictions": all_cards,
        "live": ready_cards,
        "in_test": incomplete_cards,
        "counts": registry["counts"],
    }
    write_json_stable(OUT_ASSETS / "hub-index.json", hub_out)

    # Table des langues pour le Studio (chargée avant translate.js, sans requête).
    lang_map = {
        j["id"]: {k: j["languages"][k] for k in ("official", "default", "choice")}
        for j in jurisdictions
    }
    lang_js = (
        "/* Généré par mutua-ops depuis <feuille>/languages.json — ne pas modifier à la main. */\n"
        "window.MutuaJurLanguages = " + json.dumps(lang_map, ensure_ascii=False, sort_keys=True) + ";\n"
    )
    lang_path = OUT_ASSETS / "languages.js"
    if not lang_path.exists() or lang_path.read_text(encoding="utf-8") != lang_js:
        lang_path.write_text(lang_js, encoding="utf-8")

    # Questionnaire d'orientation (tables des feuilles) pour le Studio et la vitrine.
    # Textes mis en commun par langue (identiques d'une feuille à l'autre) ;
    # une feuille qui les adapte garde ses propres textes.
    shared: dict = {}
    shared_rules: dict = {}
    leaves_out: dict = {}

    def merge(dst, src):
        for k, v in src.items():
            if isinstance(v, dict):
                if not merge(dst.setdefault(k, {}), v):
                    return False
            elif dst.setdefault(k, v) != v:
                return False
        return True

    for jid in sorted(orientation_map):
        o = orientation_map[jid]
        entry = {k: o[k] for k in ("questions", "types")}
        if o.get("scope"):
            # Question préalable de champ d'application : propre à la feuille, jamais partagée.
            entry["scope"] = o["scope"]
        # Règles partagées seulement si identiques : une fusion additive donnerait à une feuille
        # des règles qui ne sont pas les siennes (ex. points « worker » ajoutés à CA/QC).
        own_r = {"rules": o.get("rules", {}), "options": o.get("options", {})}
        if not shared_rules:
            shared_rules.update(json.loads(json.dumps(own_r)))
        elif shared_rules != own_r:
            entry["rules"] = o.get("rules", {})
            entry["options"] = o.get("options", {})
        entry["langs"] = sorted(o.get("text", {}))
        own = {}
        for l, t in o.get("text", {}).items():
            trial = json.loads(json.dumps(shared.get(l, {})))
            if merge(trial, t):
                shared[l] = trial
            else:
                own[l] = t
        if own:
            entry["text"] = own
        leaves_out[jid] = entry
    orient_json = json.dumps({"rules": shared_rules.get("rules", {}), "options": shared_rules.get("options", {}), "text": shared, "leaves": leaves_out}, ensure_ascii=False, sort_keys=True)
    orient_js = (
        "/* Généré par mutua-ops depuis <feuille>/orientation.json — ne pas modifier à la main. */\n"
        "window.MutuaOrientation = " + orient_json + ";\n"
    )
    for target, body in ((OUT_ASSETS / "orientation.js", orient_js), (JUR / "registry" / "orientation.json", orient_json + "\n")):
        if not target.exists() or target.read_text(encoding="utf-8") != body:
            target.write_text(body, encoding="utf-8")

    print(f"[registry] jurisdictions={len(jurisdictions)} packs_written={packs_written}")
    print(f"[registry] wrote {OUT_REG_CANON}")
    print(f"[registry] wrote {OUT_REG_PUBLIC}")
    for mono_name in ("runtime-packs.json", ".runtime-packs.ephemeral.json"):
        mono = OUT_ASSETS / mono_name
        if mono.exists():
            mono.unlink()
            print(f"[packs] removed {mono_name}")
    print(f"[packs] dir {OUT_PACKS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
