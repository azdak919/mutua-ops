#!/usr/bin/env python3
"""
generate_g20_runtime.py

Unattended G20 → runtime assets for field use.

Pipeline:
  1. Load G20_REGISTRY.json
  2. Promote planned → scaffold (optional --promote-planned)
  3. Run scaffold for all scaffold leaves
  4. Emit web/assets/jurisdictions/runtime-packs.json  (compiler + generator)
  5. Emit web/assets/jurisdictions/hub-index.json      (homepage)
  6. Emit 03_JURISDICTIONS/RUNTIME_MANIFEST.json      (bots / CI)

Safe defaults: handbooks for non-live leaves are "field draft" quality —
structure + Core safeguards + local law *pointer*, not filing-certified text.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REG_PATH = ROOT / "03_JURISDICTIONS" / "G20_REGISTRY.json"
OUT_DIR = ROOT / "web" / "assets" / "jurisdictions"
TODAY = date.today().isoformat()

# Lexicons by UI language (not legal advice — labels only)
# Neutral handbook labels by language — NOT legal synonyms.
# Legal terms like QC « objet » or ON « objects » are set only in LIVE_OVERRIDES.missionLegalNote.
LEXICONS = {
    "fr": {
        "mission": "but",
        "missionLegal": "but",
        "articles": "statuts",
        "bylaws": "règlement interne",
        "board": "conseil d’administration",
        "shares": "parts",
        "patronage": "ristournes",
        "reserve": "réserve impartageable",
        "office": "siège social",
        "meeting": "assemblée des membres",
    },
    "en": {
        "mission": "purpose",
        "missionLegal": "purpose",
        "articles": "articles",
        "bylaws": "bylaws",
        "board": "board of directors",
        "shares": "shares",
        "patronage": "patronage returns",
        "reserve": "indivisible reserve",
        "office": "registered office",
        "meeting": "members’ meeting",
    },
    "es": {
        "mission": "misión",
        "missionLegal": "misión",
        "articles": "estatutos",
        "bylaws": "reglamento interno",
        "board": "consejo de administración",
        "shares": "aportaciones",
        "patronage": "retornos",
        "reserve": "reserva",
        "office": "domicilio social",
        "meeting": "asamblea de socios",
    },
    "pt": {
        "mission": "missão",
        "missionLegal": "missão",
        "articles": "estatuto",
        "bylaws": "regimento interno",
        "board": "conselho de administração",
        "shares": "quotas",
        "patronage": "sobras",
        "reserve": "reserva",
        "office": "sede",
        "meeting": "assembleia",
    },
    "de": {
        "mission": "Zweck",
        "missionLegal": "Zweck",
        "articles": "Satzung",
        "bylaws": "Geschäftsordnung",
        "board": "Vorstand",
        "shares": "Geschäftsanteile",
        "patronage": "Rückvergütung",
        "reserve": "Rücklage",
        "office": "Sitz",
        "meeting": "Generalversammlung",
    },
    "it": {
        "mission": "scopo",
        "missionLegal": "scopo",
        "articles": "statuto",
        "bylaws": "regolamento",
        "board": "consiglio di amministrazione",
        "shares": "quote",
        "patronage": "ristorni",
        "reserve": "riserva",
        "office": "sede",
        "meeting": "assemblea",
    },
    "ja": {
        "mission": "目的",
        "missionLegal": "目的",
        "articles": "定款",
        "bylaws": "規約",
        "board": "理事会",
        "shares": "出資",
        "patronage": "配当",
        "reserve": "積立金",
        "office": "主たる事務所",
        "meeting": "総会",
    },
    "zh": {
        "mission": "宗旨",
        "missionLegal": "宗旨",
        "articles": "章程",
        "bylaws": "内部规章",
        "board": "理事会",
        "shares": "出资",
        "patronage": "返还",
        "reserve": "公积金",
        "office": "住所",
        "meeting": "成员大会",
    },
    "ko": {
        "mission": "목적",
        "missionLegal": "목적",
        "articles": "정관",
        "bylaws": "규약",
        "board": "이사회",
        "shares": "출자",
        "patronage": "배당",
        "reserve": "적립금",
        "office": "주사무소",
        "meeting": "총회",
    },
    "ar": {
        "mission": "الغرض",
        "missionLegal": "الغرض",
        "articles": "النظام الأساسي",
        "bylaws": "اللائحة الداخلية",
        "board": "مجلس الإدارة",
        "shares": "حصص",
        "patronage": "عوائد",
        "reserve": "احتياطي",
        "office": "المقر",
        "meeting": "الجمعية العمومية",
    },
    "tr": {
        "mission": "amaç",
        "missionLegal": "amaç",
        "articles": "ana sözleşme",
        "bylaws": "iç yönerge",
        "board": "yönetim kurulu",
        "shares": "paylar",
        "patronage": "risturn",
        "reserve": "yedek akçe",
        "office": "merkez",
        "meeting": "genel kurul",
    },
    "ru": {
        "mission": "цель",
        "missionLegal": "цель",
        "articles": "устав",
        "bylaws": "регламент",
        "board": "правление",
        "shares": "паи",
        "patronage": "выплаты",
        "reserve": "фонд",
        "office": "место нахождения",
        "meeting": "общее собрание",
    },
    "id": {
        "mission": "tujuan",
        "missionLegal": "tujuan",
        "articles": "anggaran dasar",
        "bylaws": "anggaran rumah tangga",
        "board": "pengurus",
        "shares": "simpanan",
        "patronage": "SHU",
        "reserve": "cadangan",
        "office": "kedudukan",
        "meeting": "rapat anggota",
    },
}

# IR concept labels for handbook phrasing (not survey option ids)
TYPE_LABELS = {
    "fr": {
        "worker": "de travailleurs",
        "consumer": "de consommateurs",
        "multi_stakeholder": "multi-parties prenantes",
        "producer": "de producteurs",
        "housing": "d’habitation",
        "agricultural": "agricole",
        "purchasing": "d’achat groupé",
        "general": "",
    },
    "en": {
        "worker": "Worker",
        "consumer": "Consumer",
        "multi_stakeholder": "Multi-stakeholder",
        "producer": "Producer",
        "housing": "Housing",
        "agricultural": "Agricultural",
        "purchasing": "Purchasing",
        "general": "Co-operative",
    },
    "es": {
        "worker": "de trabajo",
        "consumer": "de consumidores",
        "multi_stakeholder": "integral / mixta",
        "producer": "de productores",
        "housing": "de vivienda",
        "agricultural": "agropecuaria",
        "purchasing": "de aprovisionamiento",
        "general": "",
    },
    "pt": {
        "worker": "de trabalho",
        "consumer": "de consumo",
        "multi_stakeholder": "mista",
        "producer": "de produção",
        "housing": "habitacional",
        "agricultural": "agropecuária",
        "purchasing": "de compras",
        "general": "",
    },
    "de": {
        "worker": "Produktiv",
        "consumer": "Konsum",
        "multi_stakeholder": "Mehrparteien",
        "producer": "Erzeuger",
        "housing": "Wohnungs",
        "agricultural": "landwirtschaftliche",
        "purchasing": "Einkaufs",
        "general": "",
    },
    "default": {
        "worker": "Worker",
        "consumer": "Consumer",
        "multi_stakeholder": "Multi-stakeholder",
        "producer": "Producer",
        "housing": "Housing",
        "agricultural": "Agricultural",
        "purchasing": "Purchasing",
        "general": "Co-operative",
    },
}

# Survey type options: local law first. Never copy QC’s three statutory types worldwide.
# Each option: id (form value), ir (compiler concept), label, hint, defaultMembers.
def _t(id_, ir, label, hint, members=None):
    return {
        "id": id_,
        "ir": ir,
        "label": label,
        "hint": hint,
        "defaultMembers": members or {"user": False, "worker": False, "support": False},
    }


# Québec C-67.2 statutory types only (do not reuse elsewhere)
TYPES_QC = [
    _t("travailleurs", "worker", "Travailleurs",
       "Les membres travaillent dans l’entreprise (Loi sur les coopératives)",
       {"user": False, "worker": True, "support": False}),
    _t("consommateurs", "consumer", "Consommateurs",
       "Les membres utilisent les biens ou services",
       {"user": True, "worker": False, "support": False}),
    _t("solidarite", "multi_stakeholder", "Solidarité",
       "Au moins deux catégories de membres (C-67.2)",
       {"user": True, "worker": True, "support": False}),
]

# Common-law Canadian provinces — not the QC triad; open forms under local Act
TYPES_CA_EN = [
    _t("worker", "worker", "Worker", "Members work in the co-op",
       {"user": False, "worker": True, "support": False}),
    _t("consumer", "consumer", "Consumer / user", "Members use goods or services",
       {"user": True, "worker": False, "support": False}),
    _t("producer", "producer", "Producer / marketing", "Members market or process what they produce",
       {"user": True, "worker": False, "support": False}),
    _t("housing", "housing", "Housing", "Members occupy or manage housing",
       {"user": True, "worker": False, "support": False}),
    _t("multi_stakeholder", "multi_stakeholder", "Multi-stakeholder", "More than one member class",
       {"user": True, "worker": True, "support": False}),
]

TYPES_FR = [
    _t("scop", "worker", "SCOP", "Société coopérative et participative — salariés associés",
       {"user": False, "worker": True, "support": False}),
    _t("scic", "multi_stakeholder", "SCIC", "Société coopérative d’intérêt collectif — multi-sociétariat",
       {"user": True, "worker": True, "support": True}),
    _t("consommation", "consumer", "Consommation", "Coopérative de consommateurs",
       {"user": True, "worker": False, "support": False}),
    _t("habitation", "housing", "Habitation", "Coopérative d’habitants / HLM coopératif",
       {"user": True, "worker": False, "support": False}),
    _t("agricole", "agricultural", "Agricole", "Coopérative agricole / CUMA (à préciser)",
       {"user": True, "worker": False, "support": False}),
]

TYPES_DE = [
    _t("produktiv", "worker", "Produktivgenossenschaft", "Mitglieder arbeiten im Unternehmen",
       {"user": False, "worker": True, "support": False}),
    _t("konsum", "consumer", "Konsumgenossenschaft", "Mitglieder nutzen Waren oder Dienste",
       {"user": True, "worker": False, "support": False}),
    _t("wohnung", "housing", "Wohnungsgenossenschaft", "Mitglieder wohnen oder verwalten Wohnraum",
       {"user": True, "worker": False, "support": False}),
    _t("landwirtschaft", "agricultural", "Landwirtschaftliche Genossenschaft", "Erzeuger / Agrar",
       {"user": True, "worker": False, "support": False}),
    _t("kredit", "purchasing", "Kredit- / Einkaufsgenossenschaft", "Finanz- oder Einkaufskooperation",
       {"user": True, "worker": False, "support": False}),
]

TYPES_ES = [
    _t("trabajo", "worker", "Trabajo", "Los asociados trabajan en la cooperativa",
       {"user": False, "worker": True, "support": False}),
    _t("consumo", "consumer", "Consumo", "Los asociados usan bienes o servicios",
       {"user": True, "worker": False, "support": False}),
    _t("vivienda", "housing", "Vivienda", "Vivienda o gestión habitacional",
       {"user": True, "worker": False, "support": False}),
    _t("agropecuaria", "agricultural", "Agropecuaria", "Producción o comercialización agropecuaria",
       {"user": True, "worker": False, "support": False}),
    _t("servicios", "multi_stakeholder", "Servicios / mixta", "Varias clases de asociados",
       {"user": True, "worker": True, "support": False}),
]

TYPES_PT = [
    _t("trabalho", "worker", "Trabalho", "Os associados trabalham na cooperativa",
       {"user": False, "worker": True, "support": False}),
    _t("consumo", "consumer", "Consumo", "Os associados usam bens ou serviços",
       {"user": True, "worker": False, "support": False}),
    _t("habitacao", "housing", "Habitacional", "Habitação ou gestão imobiliária",
       {"user": True, "worker": False, "support": False}),
    _t("agropecuaria", "agricultural", "Agropecuária", "Produção ou comercialização rural",
       {"user": True, "worker": False, "support": False}),
    _t("credito", "purchasing", "Crédito", "Cooperativa de crédito / finanças",
       {"user": True, "worker": False, "support": False}),
]

TYPES_US = [
    _t("worker", "worker", "Worker", "Members work in the co-op",
       {"user": False, "worker": True, "support": False}),
    _t("consumer", "consumer", "Consumer", "Members buy goods or services",
       {"user": True, "worker": False, "support": False}),
    _t("producer", "producer", "Producer", "Members market production jointly",
       {"user": True, "worker": False, "support": False}),
    _t("purchasing", "purchasing", "Purchasing / shared services", "Members pool purchasing power",
       {"user": True, "worker": False, "support": False}),
    _t("housing", "housing", "Housing", "Members occupy or manage housing",
       {"user": True, "worker": False, "support": False}),
]

# Australia — Co-operatives National Law (CNL) framing (not CA/ON catalogue copy)
TYPES_AU = [
    _t("worker", "worker", "Worker co-operative",
       "Members work in the co-op (CNL distributing form)",
       {"user": False, "worker": True, "support": False}),
    _t("consumer", "consumer", "Consumer co-operative",
       "Members use goods or services (CNL)",
       {"user": True, "worker": False, "support": False}),
    _t("producer", "producer", "Producer / marketing co-operative",
       "Members jointly market or process produce (CNL)",
       {"user": True, "worker": False, "support": False}),
    _t("housing", "housing", "Housing co-operative",
       "Members occupy or manage housing (CNL)",
       {"user": True, "worker": False, "support": False}),
    _t("non_distributing", "multi_stakeholder", "Non-distributing co-operative",
       "Community / mutual purpose — surplus not distributed to members (CNL)",
       {"user": True, "worker": True, "support": False}),
]

TYPES_GENERIC_EN = list(TYPES_CA_EN)  # 5 common international forms


def resolve_coop_types(key: str, path: str, lang: str, leaf: dict) -> list:
    """Local law catalogue first; leaf.coop_types overrides; never force QC triad."""
    if isinstance(leaf.get("coop_types"), list) and leaf["coop_types"]:
        return leaf["coop_types"]
    if key == "qc":
        return [dict(t) for t in TYPES_QC]
    if key in ("on", "mb", "bc", "ab", "sk", "fed", "ca-fed"):
        return [dict(t) for t in TYPES_CA_EN]
    country = path.split("/")[0].upper()
    # African Union coordination leaf (path "AU" alone) — not Australia CNL
    _nm = (leaf.get("name") or "").lower()
    if path.upper() == "AU" and ("african" in _nm or "africaine" in _nm):
        return [dict(t) for t in TYPES_GENERIC_EN]
    if country == "AU" or key.startswith("au-"):
        return [dict(t) for t in TYPES_AU]
    if country == "FR" or key == "fr":
        return [dict(t) for t in TYPES_FR]
    if country == "DE" or key == "de":
        return [dict(t) for t in TYPES_DE]
    if country in ("AR", "MX", "ES", "CL", "CO") or lang == "es":
        return [dict(t) for t in TYPES_ES]
    if country in ("BR", "PT") or lang == "pt":
        return [dict(t) for t in TYPES_PT]
    if country == "US" or key.startswith("us-"):
        return [dict(t) for t in TYPES_US]
    if country == "CA":
        return [dict(t) for t in TYPES_CA_EN]
    return [dict(t) for t in TYPES_GENERIC_EN]


def type_labels_from_options(options: list, lang: str) -> dict:
    """Handbook type phrases (grammar-safe). Survey labels stay on options[].label."""
    base = dict(TYPE_LABELS.get(lang) or TYPE_LABELS["default"])
    for t in options:
        ir = t.get("ir") or t.get("id")
        if ir and ir not in base and t.get("label"):
            base[ir] = t["label"]
    return base


# Hard-coded live refinements (only these claim deep local floors)
LIVE_OVERRIDES = {
    "qc": {
        "constraints": {
            "solidarityMinClasses": 2,
            "supportBoardMaxThird": True,
            "reserveMinPercent": 10,
            "languageCharter": True,
        },
        # QC only: C-67.2 uses « objet » — never copy this note to other jurisdictions
        "missionLegalNote": (
            "En droit québécois, ce but constitue l’« objet » de la coopérative au sens de "
            "la Loi sur les coopératives (C-67.2)."
        ),
        "registry": "Registraire des entreprises du Québec (REQ)",
        "fieldReady": True,
        "types": TYPES_QC,
        "regionMode": "select",
        "regionLabelFr": "Région administrative",
        "regionLabelEn": "Administrative region",
    },
    "on": {
        "constraints": {
            "solidarityMinClasses": 0,
            "supportBoardMaxThird": False,
            "reserveMinPercent": None,
            "languageCharter": False,
        },
        # Ontario CCA — pack-specific “objects” wording
        "missionLegalNote": (
            "Under the Co-operative Corporations Act (Ontario), the co-operative’s purpose "
            "is commonly expressed as its “objects” in the articles."
        ),
        "registry": "Ontario Business Registry",
        "fieldReady": True,
        "types": TYPES_CA_EN,
    },
    "mb": {
        "constraints": {
            "solidarityMinClasses": 0,
            "supportBoardMaxThird": False,
            "reserveMinPercent": None,
            "languageCharter": False,
        },
        "missionLegalNote": "",
        "registry": "Companies Office (Manitoba)",
        "fieldReady": True,
        "types": TYPES_CA_EN,
    },
    "bc": {
        "constraints": {
            "solidarityMinClasses": 0,
            "supportBoardMaxThird": False,
            "reserveMinPercent": None,
            "languageCharter": False,
        },
        "missionLegalNote": "",
        "registry": "BC Registries",
        "fieldReady": True,
        "types": TYPES_CA_EN,
    },
}


def path_to_key(path: str) -> str:
    """CA/QC → qc; FR → fr; AU/NSW → au-nsw; US/NY → us-ny"""
    parts = path.strip("/").split("/")
    if len(parts) == 2 and parts[0].upper() == "CA":
        return parts[1].lower()
    if len(parts) == 1:
        return parts[0].lower()
    return "-".join(p.lower() for p in parts)


def lang_base(lang: str) -> str:
    return (lang or "en").split("-")[0].lower()


def build_pack(leaf: dict, country_name: str) -> dict:
    path = leaf["path"]
    key = path_to_key(path)
    lang = lang_base(leaf.get("lang", "en"))
    lex = dict(LEXICONS.get(lang) or LEXICONS["en"])
    status = leaf.get("status", "scaffold")
    law_name = leaf.get("law_name", "Local co-operative statute (verify)")
    province_or_region = leaf.get("name", path)
    coop_types = resolve_coop_types(key, path, lang, leaf)
    type_labels = type_labels_from_options(coop_types, lang)

    # country codes for OSM / flags (ISO 3166-1)
    cc = path.split("/")[0].lower()
    if cc == "uk":
        cc = "gb"
    # African Union coordination (path "AU" alone) is not Australia (ISO au).
    # Names may be EN “African Union” or FR “Union africaine”.
    _blob = f"{leaf.get('name') or ''} {country_name or ''}".lower()
    if path.upper() == "AU" and (
        "african" in _blob or "africaine" in _blob or "union africaine" in _blob
    ):
        cc = ""
    # Australia states/territories: path AU/NSW → ISO au
    elif path.upper().startswith("AU/") and cc == "au":
        cc = "au"

    pack = {
        "key": key,
        "id": path.replace("/", "-"),
        "path": path,
        "name": province_or_region,
        "countryName": country_name,
        "status": status,
        "lang": lang if lang in ("fr", "en") else ("fr" if lang == "fr" else "en"),
        "uiLang": lang,
        "langDefault": "fr" if lang == "fr" else "en",
        "law": {
            "name": law_name,
            "registry": leaf.get("registry") or "Local co-operative registry (verify)",
            "source_url": leaf.get("source_url") or "",
        },
        "lexicon": lex,
        "typeLabels": type_labels,
        "constraints": {
            "solidarityMinClasses": 0,
            "supportBoardMaxThird": False,
            "reserveMinPercent": None,
            "languageCharter": False,
        },
        # Empty by default: legal synonym notes only via LIVE_OVERRIDES (verified packs)
        "missionLegalNote": "",
        "fieldReady": status == "live",
        "disclaimerLevel": "standard",
        "province": province_or_region,
        "countryCodes": cc,
        "stateNames": [province_or_region.lower()],
        "regionMode": "text",
        "regionLabelFr": "Région",
        "regionLabelEn": "Region",
        # Local catalogue — number and wording vary by jurisdiction (not always 3)
        "types": coop_types,
        "examples": leaf.get("examples") or None,
        "generatorUrl": f"web/generate.html?jur={key}",
        "notes": leaf.get("notes", ""),
        "legal_system": leaf.get("legal_system", "unknown"),
        "tier": leaf.get("tier_hint"),
        "hierarchy": "local_law_first_then_core",
    }

    if key in LIVE_OVERRIDES:
        ov = LIVE_OVERRIDES[key]
        pack["constraints"] = ov["constraints"]
        pack["missionLegalNote"] = ov["missionLegalNote"]
        pack["law"]["registry"] = ov["registry"]
        pack["fieldReady"] = ov["fieldReady"]
        pack["disclaimerLevel"] = "standard"
        pack["status"] = "live"
        if ov.get("types"):
            pack["types"] = [dict(t) for t in ov["types"]]
            pack["typeLabels"] = type_labels_from_options(pack["types"], lang)
        if ov.get("regionMode"):
            pack["regionMode"] = ov["regionMode"]
        if ov.get("regionLabelFr"):
            pack["regionLabelFr"] = ov["regionLabelFr"]
        if ov.get("regionLabelEn"):
            pack["regionLabelEn"] = ov["regionLabelEn"]

    return pack


def promote_planned(reg: dict) -> int:
    n = 0
    for m in reg.get("members", []):
        for leaf in m.get("leaves", []):
            if leaf.get("status") == "planned":
                leaf["status"] = "scaffold"
                n += 1
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--promote-planned",
        action="store_true",
        help="Set all planned leaves to scaffold before generating",
    )
    ap.add_argument(
        "--skip-scaffold",
        action="store_true",
        help="Do not run scaffold_g20_jurisdictions.py",
    )
    args = ap.parse_args()

    reg = json.loads(REG_PATH.read_text(encoding="utf-8"))
    if args.promote_planned:
        n = promote_planned(reg)
        reg["updated"] = TODAY
        REG_PATH.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[promote] {n} planned → scaffold")

    if not args.skip_scaffold:
        r = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "scaffold_g20_jurisdictions.py")],
            cwd=ROOT,
        )
        if r.returncode != 0:
            print("[warn] scaffold script failed", file=sys.stderr)

    packs: dict[str, dict] = {}
    hub_live: list[dict] = []
    hub_draft: list[dict] = []

    for m in reg.get("members", []):
        cname = m.get("name_local") or m.get("name", "")
        cname_en = m.get("name_en") or m.get("name", "")
        tier = m.get("tier", "")
        for leaf in m.get("leaves", []):
            leaf_name = leaf.get("name_local") or leaf.get("name")
            if leaf.get("status") == "planned":
                hub_draft.append(
                    {
                        "key": path_to_key(leaf["path"]),
                        "path": leaf["path"],
                        "name": leaf_name,
                        "name_en": leaf.get("name_en") or leaf.get("name"),
                        "country": cname,
                        "country_en": cname_en,
                        "status": "planned",
                        "law": leaf.get("law_name", ""),
                        "tier": tier,
                    }
                )
                continue
            # build_pack uses leaf["name"] — prefer local endonym for display
            leaf_for_pack = dict(leaf)
            leaf_for_pack["name"] = leaf_name
            pack = build_pack(leaf_for_pack, cname)
            pack["tier"] = tier
            pack["name_en"] = leaf.get("name_en") or leaf.get("name")
            pack["countryName_en"] = cname_en
            packs[pack["key"]] = pack
            entry = {
                "key": pack["key"],
                "path": pack["path"],
                "id": pack["id"],
                # Original mode: endonym / official local short name
                "name": pack["name"],
                "name_en": pack.get("name_en"),
                "country": cname,
                "country_en": cname_en,
                "status": pack["status"],
                "law": pack["law"]["name"],
                "lang": pack.get("uiLang") or pack["langDefault"],
                "uiLang": pack.get("uiLang") or pack["langDefault"],
                "fieldReady": pack["fieldReady"],
                "generatorUrl": pack["generatorUrl"],
                "tier": tier,
            }
            if pack["fieldReady"]:
                hub_live.append(entry)
            else:
                hub_draft.append(entry)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    runtime = {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generator": "scripts/generate_g20_runtime.py",
        "packs": packs,
    }
    (OUT_DIR / "runtime-packs.json").write_text(
        json.dumps(runtime, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    hub = {
        "schema_version": "1.0",
        "generated_at": runtime["generated_at"],
        "live": sorted(hub_live, key=lambda x: x["key"]),
        "draft": sorted(hub_draft, key=lambda x: x["key"]),
        "counts": {
            "live": len(hub_live),
            "draft": len([d for d in hub_draft if d["status"] != "planned"]),
            "planned": len([d for d in hub_draft if d["status"] == "planned"]),
            "packs": len(packs),
        },
    }
    (OUT_DIR / "hub-index.json").write_text(
        json.dumps(hub, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    manifest = {
        "generated_at": runtime["generated_at"],
        "pack_keys": sorted(packs.keys()),
        "counts": hub["counts"],
        "unattended": {
            "runtime_packs": "web/assets/jurisdictions/runtime-packs.json",
            "hub_index": "web/assets/jurisdictions/hub-index.json",
            "registry": "03_JURISDICTIONS/G20_REGISTRY.json",
            "scaffold": "scripts/scaffold_g20_jurisdictions.py",
            "generate": "scripts/generate_g20_runtime.py",
            "ci": ".github/workflows/g20-runtime.yml",
        },
    }
    (ROOT / "03_JURISDICTIONS" / "RUNTIME_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"[runtime] packs={len(packs)} live={hub['counts']['live']} draft={hub['counts']['draft']}")
    print(f"[runtime] wrote {OUT_DIR / 'runtime-packs.json'}")
    print(f"[runtime] wrote {OUT_DIR / 'hub-index.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
