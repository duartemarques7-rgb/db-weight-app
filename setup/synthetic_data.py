"""Shared synthetic-data generator for the J&J Packaging Tracker demo.

Used by both setup_lakebase.py and setup_uc_delta.py. Generates a deterministic
fixture set:

  * 18 J&J consumer/pharma products
  * 14 packaging materials (Glass, HDPE, PET, PP, PE film, Paperboard, Aluminum, ...)
  * ~120 packaging entries (Primary/Secondary/Tertiary tiers, mix of regions,
    ~10% intentionally missing weight to exercise the AI-fill flow)

Public functions:
    products()           -> list[dict]
    materials()          -> list[dict]
    packaging_entries()  -> list[dict]
"""
from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone, timedelta

_SEED = 20260427
random.seed(_SEED)


# ---- products ---------------------------------------------------------------

_PRODUCTS_RAW = [
    # (product_name, brand, category, sub_category, sku, unit_size)
    ("Tylenol Extra Strength 500mg",      "Tylenol",    "OTC Pharma",  "Pain Relief",     "TYL-ES-500-100", "100 caplets"),
    ("Tylenol PM Liquid 8oz",             "Tylenol",    "OTC Pharma",  "Pain Relief",     "TYL-PM-LIQ-8",   "8 fl oz"),
    ("Motrin IB 200mg",                   "Motrin",     "OTC Pharma",  "Pain Relief",     "MTR-IB-200-50",  "50 tablets"),
    ("Zyrtec Allergy 10mg",               "Zyrtec",     "OTC Pharma",  "Allergy",         "ZYR-10-30",      "30 tablets"),
    ("Benadryl Ultratabs 25mg",           "Benadryl",   "OTC Pharma",  "Allergy",         "BEN-UT-25-48",   "48 tablets"),
    ("Sudafed Nasal Decongestant",        "Sudafed",    "OTC Pharma",  "Cold & Flu",      "SUD-30-24",      "24 tablets"),
    ("Imodium A-D Caplets",               "Imodium",    "OTC Pharma",  "Digestive",       "IMD-AD-12",      "12 caplets"),
    ("Pepcid AC 20mg",                    "Pepcid",     "OTC Pharma",  "Digestive",       "PEP-AC-20-25",   "25 tablets"),
    ("Visine Original Eye Drops",         "Visine",     "OTC Pharma",  "Eye Care",        "VIS-ORG-15ML",   "15 mL"),
    ("Neutrogena Hydro Boost Gel 1.7oz",  "Neutrogena", "Skin Care",   "Moisturizer",     "NTG-HB-GEL-17",  "1.7 fl oz"),
    ("Neutrogena Rapid Wrinkle 1oz",      "Neutrogena", "Skin Care",   "Anti-Aging",      "NTG-RW-1",       "1 fl oz"),
    ("Aveeno Daily Moisturizing Lotion",  "Aveeno",     "Skin Care",   "Body Lotion",     "AVN-DM-12",      "12 fl oz"),
    ("Aveeno Baby Eczema Therapy",        "Aveeno",     "Baby Care",   "Skin",            "AVN-BB-ECZ-5",   "5 oz"),
    ("Listerine Cool Mint 1L",            "Listerine",  "Oral Care",   "Mouthwash",       "LIS-CM-1L",      "1 L"),
    ("Listerine Total Care 500ml",        "Listerine",  "Oral Care",   "Mouthwash",       "LIS-TC-500",     "500 mL"),
    ("Band-Aid Flexible Fabric 100ct",    "Band-Aid",   "First Aid",   "Bandages",        "BND-FF-100",     "100 ct"),
    ("Stayfree Maxi Pads Regular",        "Stayfree",   "Feminine",    "Pads",            "STF-MX-REG-24",  "24 ct"),
    ("Nicorette Gum 4mg Mint",            "Nicorette",  "OTC Pharma",  "Smoking Cessation","NIC-GUM-4-100", "100 pieces"),
]


def products() -> list[dict]:
    base = datetime(2024, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i, (name, brand, cat, sub, sku, size) in enumerate(_PRODUCTS_RAW):
        rows.append({
            "product_id":   f"P{1001 + i}",
            "product_name": name,
            "brand":        brand,
            "category":     cat,
            "sub_category": sub,
            "sku":          sku,
            "unit_size":    size,
            "created_at":   base + timedelta(days=i * 7),
        })
    return rows


# ---- materials --------------------------------------------------------------

_MATERIALS_RAW = [
    # (material_name, material_type, recyclable, co2_per_gram_kg)
    ("Amber Glass",                  "Glass",       True,  0.00085),
    ("Clear Glass",                  "Glass",       True,  0.00080),
    ("HDPE (High-Density)",          "Plastic",     True,  0.00190),
    ("PET",                          "Plastic",     True,  0.00220),
    ("PP (Polypropylene)",           "Plastic",     True,  0.00200),
    ("LDPE Film",                    "Plastic",     False, 0.00210),
    ("PVC Blister",                  "Plastic",     False, 0.00310),
    ("Aluminum Foil Lidding",        "Metal",       True,  0.00930),
    ("Aluminum Tube",                "Metal",       True,  0.00910),
    ("Folding Carton (SBS)",         "Paperboard",  True,  0.00094),
    ("Corrugated Shipper",           "Paperboard",  True,  0.00088),
    ("Paper Insert / Leaflet",       "Paperboard",  True,  0.00075),
    ("PE/PET Multilayer Pouch",      "Multi-layer", False, 0.00280),
    ("Silicone Dropper",             "Plastic",     False, 0.00250),
]


def materials() -> list[dict]:
    rows = []
    for i, (name, mtype, recyclable, co2) in enumerate(_MATERIALS_RAW):
        rows.append({
            "material_id":   f"M{200 + i}",
            "material_name": name,
            "material_type": mtype,
            "recyclable":    recyclable,
            "co2_per_gram":  co2,
        })
    return rows


# ---- packaging_entries ------------------------------------------------------

_TIER_BY_CATEGORY = {
    "OTC Pharma":  ["Primary", "Primary", "Secondary", "Tertiary"],
    "Skin Care":   ["Primary", "Secondary", "Tertiary"],
    "Baby Care":   ["Primary", "Secondary", "Tertiary"],
    "Oral Care":   ["Primary", "Secondary", "Tertiary"],
    "First Aid":   ["Primary", "Secondary"],
    "Feminine":    ["Primary", "Secondary"],
}

_MATERIAL_BY_TIER = {
    "Primary":   ["Amber Glass", "Clear Glass", "HDPE (High-Density)", "PET",
                  "PP (Polypropylene)", "PVC Blister", "Aluminum Foil Lidding",
                  "Aluminum Tube"],
    "Secondary": ["Folding Carton (SBS)", "Paper Insert / Leaflet", "LDPE Film",
                  "PE/PET Multilayer Pouch"],
    "Tertiary":  ["Corrugated Shipper", "LDPE Film"],
}

_TYPICAL_WEIGHT = {
    # (tier, material) -> (low, high) grams
    ("Primary", "Amber Glass"):              (12, 45),
    ("Primary", "Clear Glass"):              (10, 40),
    ("Primary", "HDPE (High-Density)"):      (18, 60),
    ("Primary", "PET"):                      (10, 40),
    ("Primary", "PP (Polypropylene)"):       (15, 35),
    ("Primary", "PVC Blister"):              (3, 12),
    ("Primary", "Aluminum Foil Lidding"):    (1, 5),
    ("Primary", "Aluminum Tube"):            (8, 25),
    ("Secondary", "Folding Carton (SBS)"):   (10, 30),
    ("Secondary", "Paper Insert / Leaflet"): (1, 4),
    ("Secondary", "LDPE Film"):              (3, 10),
    ("Secondary", "PE/PET Multilayer Pouch"):(4, 14),
    ("Tertiary", "Corrugated Shipper"):      (180, 450),
    ("Tertiary", "LDPE Film"):               (8, 30),
}

_REGIONS = ["NA", "EU", "LATAM", "APAC", "EMEA"]
_USERS = ["alice@jnj.com", "bob@jnj.com", "carol@jnj.com", "dan@jnj.com", "ana@jnj.com"]


def packaging_entries() -> list[dict]:
    rng = random.Random(_SEED)
    prods = products()
    mats = materials()
    mat_by_name = {m["material_name"]: m for m in mats}
    rows: list[dict] = []
    base_ts = datetime(2026, 3, 1, tzinfo=timezone.utc)

    for product in prods:
        tiers = _TIER_BY_CATEGORY.get(product["category"], ["Primary", "Secondary", "Tertiary"])
        for tier in tiers:
            mat_options = _MATERIAL_BY_TIER[tier]
            mat_name = rng.choice(mat_options)
            mat = mat_by_name[mat_name]
            lo, hi = _TYPICAL_WEIGHT.get((tier, mat_name), (10, 40))

            # ~10% missing weight to exercise the AI-fill workflow
            missing = rng.random() < 0.10
            weight = None if missing else round(rng.uniform(lo, hi), 1)

            ai_suggested = (not missing) and rng.random() < 0.18
            ai_conf = rng.randint(60, 95) if ai_suggested else None

            rows.append({
                "entry_id":       f"E{uuid.UUID(int=rng.getrandbits(128)).hex[:10].upper()}",
                "product_id":     product["product_id"],
                "packaging_tier": tier,
                "material_id":    mat["material_id"],
                "weight_grams":   weight,
                "units_per_pack": 1 if tier == "Primary" else (rng.randint(6, 24) if tier == "Secondary" else rng.randint(24, 96)),
                "region":         rng.choice(_REGIONS),
                "captured_by":    rng.choice(_USERS),
                "captured_at":    base_ts + timedelta(hours=rng.randint(0, 1200)),
                "notes":          None,
                "ai_suggested":   ai_suggested,
                "ai_confidence":  ai_conf,
            })
    return rows


if __name__ == "__main__":
    print(f"products:           {len(products())}")
    print(f"materials:          {len(materials())}")
    print(f"packaging_entries:  {len(packaging_entries())}")
