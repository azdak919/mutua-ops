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
LEXICONS = {
    "fr": {
        "mission": "but",
        "missionLegal": "objet / but",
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
        "missionLegal": "objects / purpose",
        "articles": "articles",
        "bylaws": "bylaws",
        "board": "board of directors",
        "shares": "qualifying shares",
        "patronage": "patronage returns",
        "reserve": "indivisible reserve",
        "office": "registered office",
        "meeting": "members’ meeting",
    },
    "es": {
        "mission": "objeto social",
        "missionLegal": "objeto",
        "articles": "estatutos",
        "bylaws": "reglamento interno",
        "board": "consejo de administración",
        "shares": "aportaciones",
        "patronage": "retornos",
        "reserve": "reserva irrepartible",
        "office": "domicilio social",
        "meeting": "asamblea de socios",
    },
    "pt": {
        "mission": "objeto social",
        "missionLegal": "objeto",
        "articles": "estatuto",
        "bylaws": "regimento interno",
        "board": "conselho de administração",
        "shares": "quotas / partes",
        "patronage": "sobras / retornos",
        "reserve": "reserva indivisível",
        "office": "sede",
        "meeting": "assembleia",
    },
    "de": {
        "mission": "Zweck",
        "missionLegal": "Gegenstand",
        "articles": "Satzung",
        "bylaws": "Geschäftsordnung",
        "board": "Vorstand / Aufsichtsrat",
        "shares": "Geschäftsanteile",
        "patronage": "Rückvergütung",
        "reserve": "unteilbare Rücklage",
        "office": "Sitz",
        "meeting": "Generalversammlung",
    },
    "it": {
        "mission": "scopo",
        "missionLegal": "oggetto sociale",
        "articles": "statuto",
        "bylaws": "regolamento",
        "board": "consiglio di amministrazione",
        "shares": "quote",
        "patronage": "ristorni",
        "reserve": "riserva indivisibile",
        "office": "sede",
        "meeting": "assemblea",
    },
    "ja": {
        "mission": "目的",
        "missionLegal": "目的・事業",
        "articles": "定款",
        "bylaws": "規約",
        "board": "理事会",
        "shares": "出資",
        "patronage": "利用分量配当",
        "reserve": "不可分積立金",
        "office": "主たる事務所",
        "meeting": "総会",
    },
    "zh": {
        "mission": "宗旨",
        "missionLegal": "经营范围/目的",
        "articles": "章程",
        "bylaws": "内部规章",
        "board": "理事会",
        "shares": "出资",
        "patronage": "惠顾返还",
        "reserve": "不可分割公积金",
        "office": "住所",
        "meeting": "成员大会",
    },
    "ko": {
        "mission": "목적",
        "missionLegal": "목적·사업",
        "articles": "정관",
        "bylaws": "규약",
        "board": "이사회",
        "shares": "출자",
        "patronage": "이용고배당",
        "reserve": "불가분 적립금",
        "office": "주사무소",
        "meeting": "총회",
    },
    "ar": {
        "mission": "الغرض",
        "missionLegal": "الغرض / النشاط",
        "articles": "النظام الأساسي",
        "bylaws": "اللائحة الداخلية",
        "board": "مجلس الإدارة",
        "shares": "حصص",
        "patronage": "عوائد",
        "reserve": "احتياطي غير قابل للتوزيع",
        "office": "المقر",
        "meeting": "الجمعية العمومية",
    },
    "tr": {
        "mission": "amaç",
        "missionLegal": "amaç / konu",
        "articles": "ana sözleşme",
        "bylaws": "iç yönerge",
        "board": "yönetim kurulu",
        "shares": "ortaklık payları",
        "patronage": "risturn",
        "reserve": "bölünmez yedek akçe",
        "office": "merkez",
        "meeting": "genel kurul",
    },
    "ru": {
        "mission": "цель",
        "missionLegal": "предмет деятельности",
        "articles": "устав",
        "bylaws": "внутренний регламент",
        "board": "правление / совет",
        "shares": "паи",
        "patronage": "кооперативные выплаты",
        "reserve": "неделимый фонд",
        "office": "место нахождения",
        "meeting": "общее собрание",
    },
    "id": {
        "mission": "maksud dan tujuan",
        "missionLegal": "maksud dan tujuan",
        "articles": "anggaran dasar",
        "bylaws": "anggaran rumah tangga",
        "board": "pengurus",
        "shares": "simpanan pokok / wajib",
        "patronage": "SHU",
        "reserve": "cadangan yang tidak dapat dibagi",
        "office": "kedudukan",
        "meeting": "rapat anggota",
    },
}

TYPE_LABELS = {
    "fr": {
        "worker": "de travailleurs",
        "consumer": "de consommateurs",
        "multi_stakeholder": "multi-parties prenantes",
    },
    "en": {
        "worker": "Worker",
        "consumer": "Consumer",
        "multi_stakeholder": "Multi-stakeholder",
    },
    "es": {
        "worker": "de trabajo",
        "consumer": "de consumidores",
        "multi_stakeholder": "integral / mixta",
    },
    "pt": {
        "worker": "de trabalho",
        "consumer": "de consumo",
        "multi_stakeholder": "mista",
    },
    "de": {
        "worker": "Produktiv",
        "consumer": "Konsum",
        "multi_stakeholder": "Mehrparteien",
    },
    "default": {
        "worker": "Worker",
        "consumer": "Consumer",
        "multi_stakeholder": "Multi-stakeholder",
    },
}

# Hard-coded live refinements (only these claim deep local floors)
LIVE_OVERRIDES = {
    "qc": {
        "constraints": {
            "solidarityMinClasses": 2,
            "supportBoardMaxThird": True,
            "reserveMinPercent": 10,
            "languageCharter": True,
        },
        "missionLegalNote": (
            "En droit québécois, ce but constitue l’« objet » de la coopérative au sens de "
            "la Loi sur les coopératives (C-67.2). Le manuel utilise « but » ou « mission » "
            "pour la clarté; le dépôt officiel peut reprendre le mot légal « objet »."
        ),
        "registry": "Registraire des entreprises du Québec (REQ)",
        "fieldReady": True,
    },
    "on": {
        "constraints": {
            "solidarityMinClasses": 0,
            "supportBoardMaxThird": False,
            "reserveMinPercent": None,
            "languageCharter": False,
        },
        "missionLegalNote": (
            "This purpose is the co-operative’s mission under the Co-operative Corporations Act "
            "(often called “objects” in articles). Have counsel review before filing."
        ),
        "registry": "Ontario Business Registry",
        "fieldReady": True,
    },
    "mb": {
        "constraints": {
            "solidarityMinClasses": 0,
            "supportBoardMaxThird": False,
            "reserveMinPercent": None,
            "languageCharter": False,
        },
        "missionLegalNote": (
            "This purpose is the co-operative’s mission under The Cooperatives Act (Manitoba). "
            "Have counsel review before filing."
        ),
        "registry": "Companies Office (Manitoba)",
        "fieldReady": True,
    },
    "bc": {
        "constraints": {
            "solidarityMinClasses": 0,
            "supportBoardMaxThird": False,
            "reserveMinPercent": None,
            "languageCharter": False,
        },
        "missionLegalNote": (
            "This purpose is the co-operative’s mission under the Cooperative Association Act (B.C.). "
            "Have counsel review before filing."
        ),
        "registry": "BC Registries",
        "fieldReady": True,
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
    types = dict(TYPE_LABELS.get(lang) or TYPE_LABELS["default"])
    status = leaf.get("status", "scaffold")
    law_name = leaf.get("law_name", "Local co-operative statute (verify)")
    province_or_region = leaf.get("name", path)

    # country codes for OSM
    cc = path.split("/")[0].lower()
    if cc == "gb":
        cc = "gb"
    if cc == "uk":
        cc = "gb"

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
        "typeLabels": types,
        "constraints": {
            "solidarityMinClasses": 0,
            "supportBoardMaxThird": False,
            "reserveMinPercent": None,
            "languageCharter": False,
        },
        "missionLegalNote": (
            f"This purpose expresses the co-operative’s mission under local law "
            f"({law_name}). This handbook is a structured draft for field use: "
            f"have qualified counsel in {province_or_region} review and adapt before any official filing."
        ),
        "fieldReady": status == "live",
        "disclaimerLevel": "certified_local" if status == "live" else "structured_draft",
        "province": province_or_region,
        "countryCodes": cc,
        "stateNames": [province_or_region.lower()],
        "regionMode": "text",
        "regionLabelFr": "Région",
        "regionLabelEn": "Region",
        "types": [
            {"id": "travailleurs", "label": types["worker"], "hint": "Worker members"},
            {"id": "consommateurs", "label": types["consumer"], "hint": "User / consumer members"},
            {"id": "solidarite", "label": types["multi_stakeholder"], "hint": "More than one member class"},
        ],
        "generatorUrl": f"web/generate.html?jur={key}",
        "notes": leaf.get("notes", ""),
        "legal_system": leaf.get("legal_system", "unknown"),
        "tier": leaf.get("tier_hint"),
    }

    # FR mission note when ui is french
    if lang == "fr" and status != "live":
        pack["missionLegalNote"] = (
            f"Ce but exprime la mission de la coopérative selon le droit local "
            f"({law_name}). Ce manuel est un brouillon structuré pour le terrain : "
            f"faites-le valider par un professionnel compétent à {province_or_region} "
            f"avant tout dépôt officiel."
        )

    if key in LIVE_OVERRIDES:
        ov = LIVE_OVERRIDES[key]
        pack["constraints"] = ov["constraints"]
        pack["missionLegalNote"] = ov["missionLegalNote"]
        pack["law"]["registry"] = ov["registry"]
        pack["fieldReady"] = ov["fieldReady"]
        pack["disclaimerLevel"] = "certified_local"
        pack["status"] = "live"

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
        cname = m.get("name", "")
        tier = m.get("tier", "")
        for leaf in m.get("leaves", []):
            if leaf.get("status") == "planned":
                # still list in hub as planned without pack? skip pack
                hub_draft.append(
                    {
                        "key": path_to_key(leaf["path"]),
                        "path": leaf["path"],
                        "name": leaf.get("name"),
                        "country": cname,
                        "status": "planned",
                        "law": leaf.get("law_name", ""),
                        "tier": tier,
                    }
                )
                continue
            pack = build_pack(leaf, cname)
            pack["tier"] = tier
            packs[pack["key"]] = pack
            entry = {
                "key": pack["key"],
                "path": pack["path"],
                "id": pack["id"],
                "name": pack["name"],
                "country": cname,
                "status": pack["status"],
                "law": pack["law"]["name"],
                "lang": pack["langDefault"],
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
