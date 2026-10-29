#!/usr/bin/env python3
"""
build_pack_projections.py

Unattended global pack projections for Mutua Studio (from leaf blueprints).

Pipeline:
  1. Discover leaves via REF/BLUEPRINT.json (world coverage, no regional club filter)
  2. Promote planned → scaffold (optional --promote-planned)
  3. Run scaffold for scaffold leaves
  4. Emit ephemeral pack dump for registry build (not a product monolithe)
  5. Emit RUNTIME_MANIFEST.json under jurisdictions root

hub-index.json n'est PAS écrit ici : build_global_registry_and_packs.py en est
la seule autorité et suit systématiquement ce script.

Safe defaults: handbooks for non-live leaves are "field draft" quality —
structure + Core safeguards + local law *pointer*, not filing-certified text.

Every published jurisdiction is discoverable in Atlas. Studio's strict pack
validator decides whether its wizard may open; grade (S0–S3) remains a
separate depth/review signal.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from stable_json import write_json_stable  # noqa: E402


import os as _os
_OPS_ROOT = Path(__file__).resolve().parents[1]

def _req_root(env_name: str, default: Path) -> Path:
    raw = _os.environ.get(env_name)
    path = Path(raw).expanduser().resolve() if raw else default.resolve()
    if not path.is_dir():
        raise SystemExit(f"{env_name} missing or not a directory: {path}")
    return path

ROOT = _req_root("MUTUA_JURISDICTIONS_ROOT", _OPS_ROOT.parent / "mutua-jurisdictions")
STUDIO_ROOT = _req_root("MUTUA_STUDIO_ROOT", _OPS_ROOT.parent / "mutua-studio")
if not (STUDIO_ROOT / "web" / "assets").exists():
    raise SystemExit(f"Studio assets not found under {STUDIO_ROOT}")

OUT_DIR = STUDIO_ROOT / "web" / "assets" / "jurisdictions"
TODAY = date.today().isoformat()
SKIP_TOP = {
    "registry", "releases", "PROMPTS", "TEMPLATE", "LICENSES", ".reuse",
    ".github", "adopters",
}


def discover_leaves_from_blueprints():
    """Return list of (leaf_dict, country_name, country_name_en, tier)."""
    out = []
    for bp_path in sorted(ROOT.rglob("REF/BLUEPRINT.json")):
        if any(part in SKIP_TOP for part in bp_path.parts):
            continue
        if "TEMPLATE" in bp_path.parts:
            continue
        try:
            bp = json.loads(bp_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        rel = bp_path.parent.parent.relative_to(ROOT)
        path = str(rel).replace("\\", "/")
        law_name = ""
        source_url = ""
        law_citation = ""
        for m in bp.get("monitored_laws") or []:
            law_name = m.get("name") or law_name
            source_url = m.get("source_url") or source_url
            law_citation = m.get("citation") or ""
            break
        leaf = {
            "path": path,
            "name": bp.get("name") or path,
            "name_en": bp.get("name_en") or bp.get("name") or path,
            "name_fr": bp.get("name_fr"),
            "name_local": bp.get("name") or path,
            "status": bp.get("status") or "scaffold",
            "lang": bp.get("primary_language") or "en",
            "legal_system": bp.get("legal_system") or "unknown",
            "law_name": law_name or "Local co-operative statute (verify)",
            "source_url": source_url or "",
            "law_citation": law_citation,
            "notes": bp.get("notes") or "",
            "examples": bp.get("examples"),
            "tier_hint": bp.get("tier") or "",
        }
        cname = bp.get("country_name") or path.split("/")[0]
        cname_en = bp.get("country_name_en") or cname
        tier = bp.get("tier") or ""
        out.append((leaf, cname, cname_en, tier))
    return out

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


# ---------------------------------------------------------------------------
# Place examples (cities / regions / sample co-op name) — fully automatic.
# Source of truth for Mutua placeholders; UI must not hardcode Ontario on AU.
# Leaf.examples in LEAF_BLUEPRINTS wins when present.
# ---------------------------------------------------------------------------
PLACE_CATALOG: dict[str, dict] = {
    "ar": {
        "cities": ["Buenos Aires", "Córdoba", "Rosario", "Mendoza"],
        "regions": ["Buenos Aires", "Córdoba", "Santa Fe", "Mendoza", "CABA"],
        "activity": {
            "es": "producción de alimentos y venta local",
            "en": "local food production and sales",
        },
        "name_tpl": {"es": "Cooperativa de Trabajo {place}", "en": "{place} Worker Co-op"},
    },
    "au": {
        "cities": ["Sydney", "Melbourne", "Brisbane", "Perth"],
        "regions": ["NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"],
        "activity": {"en": "local food and community services"},
        "name_tpl": {"en": "{place} Worker Co-op"},
        "sub": {
            "nsw": {"cities": ["Sydney", "Newcastle", "Wollongong"], "regions": ["Greater Sydney", "Hunter", "Illawarra", "Northern Rivers"]},
            "vic": {"cities": ["Melbourne", "Geelong", "Ballarat"], "regions": ["Greater Melbourne", "Barwon", "Gippsland", "Hume"]},
            "qld": {"cities": ["Brisbane", "Cairns", "Townsville"], "regions": ["South East Queensland", "Far North Queensland", "Central Queensland"]},
            "wa": {"cities": ["Perth", "Fremantle", "Bunbury"], "regions": ["Perth metro", "South West", "Pilbara", "Kimberley"]},
            "sa": {"cities": ["Adelaide", "Mount Gambier", "Whyalla"], "regions": ["Adelaide metro", "Barossa", "Eyre Peninsula"]},
            "tas": {"cities": ["Hobart", "Launceston", "Devonport"], "regions": ["Hobart area", "Northern Tasmania", "North West"]},
            "act": {"cities": ["Canberra", "Belconnen", "Tuggeranong"], "regions": ["Canberra Central", "Belconnen", "Woden", "Gungahlin"]},
            "nt": {"cities": ["Darwin", "Alice Springs", "Katherine"], "regions": ["Greater Darwin", "Alice Springs region", "Katherine region", "Barkly", "East Arnhem"]},
        },
    },
    "br": {
        "cities": ["São Paulo", "Porto Alegre", "Recife", "Belo Horizonte"],
        "regions": ["SP", "RS", "MG", "BA", "PR", "RJ"],
        "activity": {"pt": "agricultura familiar e comercialização", "en": "family farming and marketing"},
        "name_tpl": {"pt": "Cooperativa Trabalho {place}", "en": "{place} Worker Co-op"},
    },
    "ca": {
        "cities": ["Montréal", "Toronto", "Winnipeg", "Vancouver"],
        "regions": [],
        "activity": {
            "fr": "culture maraîchère et vente locale",
            "en": "local food production and sales",
        },
        "name_tpl": {"fr": "Coop {place}", "en": "{place} Worker Co-op"},
        "sub": {
            "qc": {"cities": ["Montréal", "Rimouski", "Gatineau", "Québec"], "regions": []},
            "on": {
                "cities": ["Toronto", "Thunder Bay", "Ottawa", "London"],
                "regions": [
                    "Northern Ontario",
                    "Eastern Ontario",
                    "Southwestern Ontario",
                    "Central Ontario",
                    "Greater Toronto Area",
                ],
            },
            "mb": {"cities": ["Winnipeg", "Brandon", "Thompson"], "regions": ["Winnipeg Capital", "Southern Manitoba", "Northern Manitoba"]},
            "bc": {"cities": ["Vancouver", "Victoria", "Prince George"], "regions": ["Lower Mainland", "Vancouver Island", "Interior", "Northern BC"]},
            "ab": {"cities": ["Calgary", "Edmonton", "Lethbridge"], "regions": ["Calgary metro", "Edmonton metro", "Southern Alberta"]},
            "sk": {"cities": ["Saskatoon", "Regina", "Prince Albert"], "regions": ["Saskatoon region", "Regina region", "Northern Saskatchewan"]},
        },
    },
    "de": {
        "cities": ["Berlin", "München", "Hamburg", "Köln"],
        "regions": ["Bayern", "NRW", "Berlin", "Sachsen", "Baden-Württemberg"],
        "activity": {"de": "Wohnraum und Nachbarschaftsdienste", "en": "housing and neighbourhood services"},
        "name_tpl": {"de": "Wohnungsgenossenschaft {place}", "en": "{place} Co-op"},
    },
    "es": {
        "cities": ["Madrid", "Barcelona", "Valencia", "Sevilla"],
        "regions": ["Cataluña", "Andalucía", "Madrid", "País Vasco"],
        "activity": {"es": "servicios locales y comercio justo", "en": "local services and fair trade"},
        "name_tpl": {"es": "Cooperativa de Trabajo {place}", "en": "{place} Worker Co-op"},
    },
    "fr": {
        "cities": ["Lyon", "Nantes", "Toulouse", "Lille"],
        "regions": ["Auvergne-Rhône-Alpes", "Bretagne", "Île-de-France", "Occitanie"],
        "activity": {"fr": "menuiserie et rénovation locale", "en": "local crafts and renovation"},
        "name_tpl": {"fr": "SCOP {place}", "en": "{place} SCOP"},
    },
    "gb": {
        "cities": ["Manchester", "Glasgow", "Cardiff", "Birmingham"],
        "regions": ["England", "Scotland", "Wales"],
        "activity": {"en": "community food and retail"},
        "name_tpl": {"en": "{place} Worker Co-operative"},
        "sub": {
            "ews": {"cities": ["Manchester", "Leeds", "Bristol"], "regions": ["North West", "Yorkshire", "South West"]},
            "sct": {"cities": ["Glasgow", "Edinburgh", "Aberdeen"], "regions": ["Central Belt", "Highlands", "Aberdeenshire"]},
        },
    },
    "jp": {
        "cities": ["東京", "大阪", "札幌", "福岡"],
        "regions": ["東京都", "大阪府", "北海道", "福岡県"],
        "activity": {"en": "local food and services", "ja": "地域の食品とサービス"},
        "name_tpl": {"en": "{place} Co-op", "ja": "{place}協同組合"},
    },
    "it": {
        "cities": ["Milano", "Bologna", "Napoli", "Torino"],
        "regions": ["Lombardia", "Emilia-Romagna", "Lazio", "Sicilia"],
        "activity": {"it": "servizi di quartiere e commercio locale", "en": "neighbourhood services and local trade"},
        "name_tpl": {"it": "Cooperativa di Lavoro {place}", "en": "{place} Worker Co-op"},
    },
    "mx": {
        "cities": ["CDMX", "Guadalajara", "Monterrey", "Oaxaca"],
        "regions": ["CDMX", "Jalisco", "Nuevo León", "Oaxaca"],
        "activity": {"es": "comercio local y servicios", "en": "local trade and services"},
        "name_tpl": {"es": "Cooperativa de Trabajo {place}", "en": "{place} Worker Co-op"},
    },
    "us": {
        "cities": ["Brooklyn", "Oakland", "Austin", "Chicago"],
        "regions": ["New York", "California", "Texas", "Illinois"],
        "activity": {"en": "urban farming and local sales"},
        "name_tpl": {"en": "{place} Worker Cooperative"},
        "sub": {
            "ny": {"cities": ["Brooklyn", "Buffalo", "Albany"], "regions": ["New York City", "Hudson Valley", "Western New York"]},
            "ca": {"cities": ["Oakland", "Los Angeles", "Fresno"], "regions": ["Bay Area", "Southern California", "Central Valley"]},
        },
    },
    "in": {
        "cities": ["Mumbai", "Pune", "Bengaluru", "Ahmedabad"],
        "regions": ["Maharashtra", "Karnataka", "Gujarat", "Tamil Nadu"],
        "activity": {"en": "producer marketing and local services"},
        "name_tpl": {"en": "{place} Co-operative"},
    },
    "cn": {
        "cities": ["上海", "成都", "广州", "杭州"],
        "regions": ["上海", "四川", "广东", "浙江"],
        "activity": {"en": "local services and trade"},
        "name_tpl": {"en": "{place} Co-op"},
    },
    "za": {
        "cities": ["Cape Town", "Johannesburg", "Durban", "Pretoria"],
        "regions": ["Western Cape", "Gauteng", "KwaZulu-Natal", "Eastern Cape"],
        "activity": {"en": "local food and community services"},
        "name_tpl": {"en": "{place} Co-operative"},
    },
    "kr": {
        "cities": ["서울", "부산", "대구", "인천"],
        "regions": ["서울", "부산", "경기도", "제주"],
        "activity": {"en": "local services and trade"},
        "name_tpl": {"en": "{place} Co-op"},
    },
    "tr": {
        "cities": ["İstanbul", "Ankara", "İzmir", "Bursa"],
        "regions": ["Marmara", "İç Anadolu", "Ege", "Akdeniz"],
        "activity": {"en": "local production and sales", "tr": "yerel üretim ve satış"},
        "name_tpl": {"en": "{place} Kooperatifi", "tr": "{place} Kooperatifi"},
    },
    "ru": {
        "cities": ["Москва", "Санкт-Петербург", "Казань", "Новосибирск"],
        "regions": ["Москва", "Санкт-Петербург", "Татарстан", "Новосибирская область"],
        "activity": {"en": "local services", "ru": "местные услуги"},
        "name_tpl": {"en": "{place} Co-op", "ru": "Кооператив {place}"},
    },
    "sa": {
        "cities": ["Riyadh", "Jeddah", "Dammam", "Medina"],
        "regions": ["Riyadh", "Makkah", "Eastern Province", "Madinah"],
        "activity": {"en": "local services and trade"},
        "name_tpl": {"en": "{place} Co-operative"},
    },
    "id": {
        "cities": ["Jakarta", "Surabaya", "Bandung", "Medan"],
        "regions": ["DKI Jakarta", "Jawa Timur", "Jawa Barat", "Sumatera Utara"],
        "activity": {"en": "local food and services", "id": "pangan dan layanan lokal"},
        "name_tpl": {"en": "{place} Cooperative", "id": "Koperasi {place}"},
    },
}


def _pick_lang_map(d: dict, lang: str) -> str:
    if not isinstance(d, dict):
        return str(d or "")
    if lang in d:
        return d[lang]
    if "en" in d:
        return d["en"]
    return next(iter(d.values()), "")


def build_place_examples(
    key: str,
    path: str,
    country_name: str,
    leaf: dict,
    lang: str,
    cc: str,
) -> dict:
    """
    Auto place-holders for Mutua survey fields.
    Priority: leaf.examples (registry) → PLACE_CATALOG sub/country → safe local fallback.
    Never invents foreign places (e.g. Toronto under Australia).
    """
    if isinstance(leaf.get("examples"), dict) and leaf["examples"]:
        return dict(leaf["examples"])

    place = (leaf.get("name") or path.split("/")[-1] or key).strip()
    # African Union coordination — no city catalogue (not a state)
    if path.upper() == "AU" and (
        "african" in place.lower()
        or "africaine" in place.lower()
        or "african" in (country_name or "").lower()
    ):
        return {
            "cities": "Member state capital (e.g. Pretoria, Nairobi)…",
            "regions": ["Member states keep national co-op law"],
            "name": "Pan-African Co-op Network",
            "activity": "coordination and knowledge sharing (not a national registry form)",
        }

    cat = PLACE_CATALOG.get(cc or "") if cc else None
    cities: list[str] = []
    regions: list[str] = []
    if cat:
        sub_key = ""
        parts = path.split("/")
        if len(parts) >= 2:
            sub_key = parts[1].lower()
        # also accept key suffix au-nt → nt
        if not sub_key and "-" in key:
            sub_key = key.split("-", 1)[1].lower()
        sub = (cat.get("sub") or {}).get(sub_key) if sub_key else None
        if sub:
            cities = list(sub.get("cities") or [])
            regions = list(sub.get("regions") or [])
        else:
            cities = list(cat.get("cities") or [])
            regions = list(cat.get("regions") or [])
        activity = _pick_lang_map(cat.get("activity") or {}, lang)
        tpl = _pick_lang_map(cat.get("name_tpl") or {}, lang) or "{place} Co-op"
        short_place = place.split("(")[0].strip()
        # Prefer capital/first city for sample name (full name, not first word only)
        name_seed = cities[0] if cities else short_place
        name = tpl.replace("{place}", name_seed)
    else:
        # Unknown country: stay local to the leaf name only
        cities = [place]
        regions = [place]
        activity = "local services"
        name = f"{place} Co-op"

    cities_s = ", ".join(cities[:3]) + ("…" if cities else "")
    return {
        "cities": cities_s,
        "regions": regions,
        "name": name,
        "activity": activity,
    }


def resolve_coop_types(key: str, path: str, lang: str, leaf: dict) -> list:
    """Local law catalogue first; leaf.coop_types overrides; never force QC triad."""
    if isinstance(leaf.get("coop_types"), list) and leaf["coop_types"]:
        return leaf["coop_types"]
    if key in (
        "ca-on", "ca-mb", "ca-bc", "ca-ab", "ca-sk", "ca-fed",
        # legacy short ids (pre ca-* rename)
        "on", "mb", "bc", "ab", "sk", "fed",
    ):
        return [dict(t) for t in TYPES_CA_EN]
    country = path.split("/")[0].upper()
    # African Union coordination leaf (path "AU" alone) — not Australia CNL
    _nm = (leaf.get("name") or "").lower()
    if path.upper() == "AU" and ("african" in _nm or "africaine" in _nm):
        return [dict(t) for t in TYPES_GENERIC_EN]
    if country in ("AU", "AUS") or key.startswith(("au-", "aus-")) or key == "aus":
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


def projection_wizard_ready(pack: dict) -> bool:
    """Conservative preview of the Studio runtime contract.

    The authoritative result is still produced by Studio's pack loader.  This
    flag exists only so projection metadata never claims that a scaffold is
    usable when its jurisdiction-owned form contract is absent.
    """
    form_options = pack.get("formOptions") or {}
    types = pack.get("types") or []
    if not form_options.get("language_options") or not types:
        return False
    if any(
        not all(t.get(field) not in (None, "") for field in ("id", "ir", "label", "hint", "defaultMembers"))
        for t in types
        if isinstance(t, dict)
    ):
        return False
    if pack.get("regionMode") == "select" and not form_options.get("regions"):
        return False
    return True


# Legacy live refinements. New local facts belong in the leaf form_options.json;
# these remain only for leaves that have not migrated their runtime contract yet.
LIVE_OVERRIDES = {
    "ca-on": {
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
    "ca-mb": {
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
    "ca-bc": {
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
    """Uniform hierarchical ids: CA/QC → ca-qc; AU/NSW → au-nsw; FR → fr.

    Canada no longer has a special short form — same pattern as Australia.
    """
    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) == 1:
        return parts[0].lower()
    return "-".join(p.lower() for p in parts)


def lang_base(lang: str) -> str:
    return (lang or "en").split("-")[0].lower()


# ISO-3166 country / path head → primary official UI language for the leaf.
# Used when form_options.ui.language is absent. Subnational paths inherit the country head.
COUNTRY_PRIMARY_LANG: dict[str, str] = {
    "AR": "es", "BO": "es", "CL": "es", "CO": "es", "CR": "es", "CU": "es",
    "DO": "es", "EC": "es", "ES": "es", "GT": "es", "HN": "es", "MX": "es",
    "NI": "es", "PA": "es", "PE": "es", "PY": "es", "SV": "es", "UY": "es",
    "VE": "es",
    "BR": "pt", "PT": "pt", "AO": "pt", "MZ": "pt",
    "FR": "fr", "BE": "fr", "LU": "fr", "MC": "fr", "SN": "fr", "CI": "fr",
    "CM": "fr", "CD": "fr", "MG": "fr", "HT": "ht",
    "DE": "de", "AT": "de", "CH": "de", "LI": "de",
    "IT": "it", "SM": "it",
    "NL": "nl", "PL": "pl", "RO": "ro", "SE": "sv", "FI": "fi", "GR": "el",
    "UA": "uk", "RU": "ru", "TR": "tr",
    "CN": "zh", "TW": "zh-tw", "JP": "ja", "KR": "ko", "TH": "th",
    "VN": "vi", "ID": "id", "MY": "ms", "PH": "tl",
    "SA": "ar", "AE": "ar", "EG": "ar", "MA": "ar", "DZ": "ar", "TN": "ar",
    "IL": "he", "IR": "fa",
    "IN": "en", "AU": "en", "AUS": "en", "NZ": "en", "GB": "en", "UK": "en", "US": "en",
    "IE": "en", "ZA": "en", "NG": "en", "KE": "en", "GH": "en",
    "CA": "en",  # provinces override via form_options (QC → fr)
}


def infer_territory_lang(path: str, leaf_lang: str, ui_contract: dict) -> str:
    """Official language for this jurisdiction: UI + document default."""
    from_ui = lang_base(ui_contract.get("language") or "")
    if from_ui:
        return from_ui
    # Québec and other explicit leaf.lang
    from_leaf = lang_base(leaf_lang or "")
    if from_leaf and from_leaf != "en":
        return from_leaf
    head = (path or "").split("/")[0].upper()
    # Special cases
    if path.upper() in ("CA/QC", "CA/NB"):
        return "fr" if path.upper() == "CA/QC" else "en"
    if head in COUNTRY_PRIMARY_LANG:
        return lang_base(COUNTRY_PRIMARY_LANG[head])
    return from_leaf or "en"


def load_leaf_form_options(path: str) -> dict:
    """Load jurisdiction-owned UI/legal options without inventing a fallback."""
    source = ROOT / path / "form_options.json"
    if not source.exists():
        return {}
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Invalid form options {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"Invalid form options {source}: expected object")
    return data


def build_pack(leaf: dict, country_name: str) -> dict:
    path = leaf["path"]
    key = path_to_key(path)
    form_options = load_leaf_form_options(path)
    ui_contract = form_options.get("ui") if isinstance(form_options.get("ui"), dict) else {}
    region_contract = ui_contract.get("region") if isinstance(ui_contract.get("region"), dict) else {}
    # Official territory language: UI journey + produced document default
    lang = infer_territory_lang(path, leaf.get("lang", "en"), ui_contract)
    leaf_types = form_options.get("cooperative_types")
    if isinstance(leaf_types, list) and leaf_types:
        leaf = dict(leaf)
        leaf["coop_types"] = leaf_types
    lex = dict(form_options.get("lexicon") or LEXICONS.get(lang) or LEXICONS.get(lang_base(lang)) or LEXICONS["en"])
    status = leaf.get("status", "scaffold")
    law_name = leaf.get("law_name", "Local co-operative statute (verify)")
    province_or_region = leaf.get("name", path)
    coop_types = resolve_coop_types(key, path, lang, leaf)
    type_labels = dict(form_options.get("type_labels") or type_labels_from_options(coop_types, lang))

    # country codes for OSM / flags (ISO 3166-1)
    cc = path.split("/")[0].lower()
    if cc == "uk":
        cc = "gb"
    # Australie : AUS/ (AU/ = Union africaine) → ISO au
    if cc == "aus":
        cc = "au"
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

    # Ensure form_options carries ui.language for Studio / bots
    if form_options is not None:
        if not isinstance(form_options.get("ui"), dict):
            form_options["ui"] = {}
        form_options["ui"].setdefault("language", lang)

    pack = {
        "key": key,
        "id": path.replace("/", "-"),
        "path": path,
        "name": province_or_region,
        "countryName": country_name,
        "status": status,
        # lang / uiLang / langDefault all track the territory official language
        "lang": lang,
        "uiLang": lang,
        "langDefault": lang,
        "law": {
            "name": law_name,
            "registry": leaf.get("registry") or "Local co-operative registry (verify)",
            "source_url": leaf.get("source_url") or "",
            **({"citation": leaf["law_citation"]} if leaf.get("law_citation") else {}),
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
        # Always set: Mutua UI reads pack.examples (bots fill; no hand-edited ON bleed)
        "examples": build_place_examples(key, path, country_name, leaf, lang, cc),
        "generatorUrl": f"web/generate.html?jur={key}",
        "notes": leaf.get("notes", ""),
        "legal_system": leaf.get("legal_system", "unknown"),
        "tier": leaf.get("tier_hint"),
        "hierarchy": "local_law_first_then_core",
        "formOptions": form_options,
    }

    if form_options:
        pack["uiLang"] = lang_base(ui_contract.get("language") or lang)
        pack["lang"] = pack["uiLang"]
        pack["langDefault"] = pack["uiLang"]
        pack["constraints"] = dict(form_options.get("constraints") or pack["constraints"])
        pack["missionLegalNote"] = form_options.get("mission_legal_note") or ""
        pack["law"]["registry"] = form_options.get("registry_label") or pack["law"]["registry"]
        pack["regionMode"] = region_contract.get("mode") or pack["regionMode"]
        pack["regionLabelFr"] = region_contract.get("label") or pack["regionLabelFr"]
        pack["regionLabelEn"] = region_contract.get("label_en") or pack["regionLabelEn"]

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



def promote_planned_blueprints() -> int:
    """Promote planned → scaffold on BLUEPRINT.json files."""
    n = 0
    for bp_path in ROOT.rglob("REF/BLUEPRINT.json"):
        if "TEMPLATE" in bp_path.parts:
            continue
        try:
            bp = json.loads(bp_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if bp.get("status") == "planned":
            bp["status"] = "scaffold"
            bp_path.write_text(json.dumps(bp, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            n += 1
    return n


def main() -> int:
    ap = argparse.ArgumentParser(description="Build global pack projections from jurisdiction leaves")
    ap.add_argument(
        "--promote-planned",
        action="store_true",
        help="Set all planned leaves to scaffold before generating",
    )
    ap.add_argument(
        "--skip-scaffold",
        action="store_true",
        help="Do not run scaffold_jurisdictions.py",
    )
    args = ap.parse_args()

    if args.promote_planned:
        n = promote_planned_blueprints()
        print(f"[promote] {n} planned → scaffold")

    if not args.skip_scaffold:
        r = subprocess.run(
            [sys.executable, str(_OPS_ROOT / "scripts" / "scaffold_jurisdictions.py")],
            cwd=str(_OPS_ROOT),
        )
        if r.returncode != 0:
            print("[warn] scaffold script failed", file=sys.stderr)

    packs: dict[str, dict] = {}
    hub_entries: list[dict] = []

    for leaf, cname, cname_en, tier in discover_leaves_from_blueprints():
        if leaf.get("status") == "planned":
            continue
        leaf_for_pack = dict(leaf)
        leaf_for_pack["name"] = leaf.get("name_local") or leaf.get("name")
        pack = build_pack(leaf_for_pack, cname)
        pack["tier"] = tier
        pack["name_en"] = leaf.get("name_en") or leaf.get("name")
        if leaf.get("name_fr"):
            pack["name_fr"] = leaf["name_fr"]
        pack["countryName_en"] = cname_en
        packs[pack["key"]] = pack
        hub_entries.append(
            {
                "key": pack["key"],
                "path": pack["path"],
                "id": pack["id"],
                "name": pack["name"],
                "name_en": pack.get("name_en"),
                "country": cname,
                "country_en": cname_en,
                "status": pack["status"],
                "law": pack["law"]["name"],
                "lang": pack.get("uiLang") or pack["langDefault"],
                "uiLang": pack.get("uiLang") or pack["langDefault"],
                "fieldReady": pack.get("fieldReady", False),
                "generatorUrl": pack["generatorUrl"],
                "tier": tier,
                "usable_in_studio": projection_wizard_ready(pack),
            }
        )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    runtime = {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generator": "scripts/build_pack_projections.py",
        "packs": packs,
    }
    (OUT_DIR / ".runtime-packs.ephemeral.json").write_text(
        json.dumps(runtime, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    hub = {
        "schema_version": "1.0",
        "generated_at": runtime["generated_at"],
        "jurisdictions": sorted(hub_entries, key=lambda x: x["key"]),
        "live": sorted(
            (entry for entry in hub_entries if entry["usable_in_studio"]),
            key=lambda x: x["key"],
        ),
        "draft": sorted(
            (entry for entry in hub_entries if not entry["usable_in_studio"]),
            key=lambda x: x["key"],
        ),
        "counts": {
            "total": len(hub_entries),
            "packs": len(packs),
            "live": sum(1 for entry in hub_entries if entry["usable_in_studio"]),
            "draft": sum(1 for entry in hub_entries if not entry["usable_in_studio"]),
            "planned": 0,
        },
    }
    # hub-index.json est écrit par build_global_registry_and_packs.py, qui suit
    # systématiquement ce script (global-runtime.yml, sovereign_bot,
    # peer_adapt_bot, founder_guard_bot). Écrire ici aussi ne servait qu'à se
    # faire écraser : les deux objets diffèrent toujours (schema_version "1.0"
    # contre "1", entrées hub_entries contre hub_card), donc aucune des deux
    # écritures ne pouvait court-circuiter et le fichier churnait à chaque
    # exécution sur son seul horodatage. Le dict `hub` reste : counts alimente
    # RUNTIME_MANIFEST.json plus bas.

    manifest = {
        "generated_at": runtime["generated_at"],
        "pack_keys": sorted(packs.keys()),
        "counts": hub["counts"],
        "unattended": {
            "runtime_packs": "deprecated — use registry + packs/<leafId>/",
            "hub_index": "web/assets/jurisdictions/hub-index.json",
            "registry": "registry/registry.json",
            "scaffold": "scripts/scaffold_jurisdictions.py",
            "generate": "scripts/build_pack_projections.py",
            "build": "scripts/build_global_registry_and_packs.py",
            "ci": ".github/workflows/global-runtime.yml",
        },
    }
    (ROOT / "RUNTIME_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"[runtime] packs={len(packs)} jurisdictions={len(hub_entries)}")
    print(f"[runtime] wrote {OUT_DIR / '.runtime-packs.ephemeral.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
