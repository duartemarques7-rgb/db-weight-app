"""Aggregate stats — split into separate dialect-neutral queries.

Avoids Postgres-only `::int` / `::numeric` casts so the same SQL runs on both
psycopg2 (Lakebase) and the Databricks SQL connector (UC Delta on a SQL warehouse).
"""
from fastapi import APIRouter
from ..db import query, table

router = APIRouter(prefix="/api/v1/stats", tags=["stats"])


def _scalar(rows: list[dict], key: str, default=0):
    if not rows:
        return default
    val = rows[0].get(key)
    return default if val is None else val


@router.get("/summary")
def summary():
    products_n = _scalar(query(f"SELECT COUNT(*) AS n FROM {table('products')}"), "n")
    entries_n = _scalar(query(f"SELECT COUNT(*) AS n FROM {table('packaging_entries')}"), "n")
    missing_n = _scalar(query(
        f"SELECT COUNT(*) AS n FROM {table('packaging_entries')} WHERE weight_grams IS NULL"
    ), "n")
    total_w = _scalar(query(
        f"SELECT ROUND(SUM(weight_grams), 1) AS w FROM {table('packaging_entries')}"
    ), "w")
    total_co2 = _scalar(query(f"""
        SELECT ROUND(SUM(pe.weight_grams * m.co2_per_gram), 2) AS co2
          FROM {table('packaging_entries')} pe
          JOIN {table('materials')} m ON pe.material_id = m.material_id
         WHERE pe.weight_grams IS NOT NULL
    """), "co2")
    ai_filled = _scalar(query(
        f"SELECT COUNT(*) AS n FROM {table('packaging_entries')} WHERE ai_suggested"
    ), "n")
    return {
        "products": int(products_n or 0),
        "entries": int(entries_n or 0),
        "missing_weight": int(missing_n or 0),
        "total_weight_g": float(total_w) if total_w is not None else None,
        "total_co2_kg": float(total_co2) if total_co2 is not None else None,
        "ai_filled": int(ai_filled or 0),
    }


@router.get("/by-category")
def by_category():
    return query(f"""
        SELECT p.category,
               COUNT(pe.entry_id)                                       AS entries,
               ROUND(SUM(pe.weight_grams), 1)                           AS total_weight_g,
               ROUND(AVG(pe.weight_grams), 1)                           AS avg_weight_g,
               SUM(CASE WHEN pe.weight_grams IS NULL THEN 1 ELSE 0 END) AS missing_weight,
               SUM(CASE WHEN m.recyclable THEN 1 ELSE 0 END)            AS recyclable_count
          FROM {table('packaging_entries')} pe
          JOIN {table('products')}  p ON pe.product_id  = p.product_id
          JOIN {table('materials')} m ON pe.material_id = m.material_id
      GROUP BY p.category
      ORDER BY total_weight_g DESC NULLS LAST
    """)


@router.get("/by-material-type")
def by_material_type():
    return query(f"""
        SELECT m.material_type,
               COUNT(pe.entry_id)                                  AS entries,
               ROUND(SUM(pe.weight_grams), 1)                      AS total_weight_g,
               ROUND(AVG(m.co2_per_gram), 4)                       AS avg_co2_per_gram,
               SUM(CASE WHEN m.recyclable THEN 1 ELSE 0 END)       AS recyclable_count
          FROM {table('packaging_entries')} pe
          JOIN {table('materials')} m ON pe.material_id = m.material_id
         WHERE pe.weight_grams IS NOT NULL
      GROUP BY m.material_type
      ORDER BY total_weight_g DESC NULLS LAST
    """)


@router.get("/by-region")
def by_region():
    return query(f"""
        SELECT COALESCE(region, 'UNKNOWN') AS region,
               COUNT(*)                                            AS entries,
               ROUND(SUM(weight_grams), 1)                         AS total_weight_g,
               SUM(CASE WHEN weight_grams IS NULL THEN 1 ELSE 0 END) AS missing_weight
          FROM {table('packaging_entries')}
      GROUP BY COALESCE(region, 'UNKNOWN')
      ORDER BY entries DESC
    """)
