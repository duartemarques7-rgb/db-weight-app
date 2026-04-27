import uuid
from datetime import datetime, timezone
from fastapi import APIRouter
from pydantic import BaseModel

from ..db import query, execute, table

router = APIRouter(prefix="/api/v1/packaging", tags=["packaging"])


class UpsertEntry(BaseModel):
    entry_id: str | None = None
    product_id: str
    packaging_tier: str
    material_id: str
    weight_grams: float | None = None
    units_per_pack: int = 1
    region: str | None = None
    captured_by: str = "anonymous@jnj.com"
    notes: str | None = None
    ai_suggested: bool = False
    ai_confidence: int | None = None


@router.get("")
def list_entries(product_id: str | None = None, missing_weight: bool = False, limit: int = 300):
    where, params = [], []
    if product_id:
        where.append("pe.product_id = ?")
        params.append(product_id)
    if missing_weight:
        where.append("pe.weight_grams IS NULL")
    clause = "WHERE " + " AND ".join(where) if where else ""
    sql = f"""
      SELECT pe.entry_id, pe.product_id, pe.material_id, pe.packaging_tier,
             pe.weight_grams, pe.units_per_pack, pe.region, pe.captured_by,
             pe.captured_at, pe.notes, pe.ai_suggested, pe.ai_confidence,
             p.product_name, p.category, p.brand, p.sub_category, p.unit_size,
             m.material_name, m.material_type, m.recyclable, m.co2_per_gram
      FROM {table('packaging_entries')} pe
      LEFT JOIN {table('products')}  p ON pe.product_id  = p.product_id
      LEFT JOIN {table('materials')} m ON pe.material_id = m.material_id
      {clause}
      ORDER BY pe.captured_at DESC
      LIMIT {int(limit)}
    """
    return query(sql, params or None)


@router.post("")
def upsert_entry(body: UpsertEntry):
    now = datetime.now(timezone.utc)
    if body.entry_id:
        sql = f"""
          UPDATE {table('packaging_entries')}
             SET product_id=?, packaging_tier=?, material_id=?, weight_grams=?,
                 units_per_pack=?, region=?, captured_by=?, captured_at=?,
                 notes=?, ai_suggested=?, ai_confidence=?
           WHERE entry_id=?
        """
        execute(sql, [body.product_id, body.packaging_tier, body.material_id, body.weight_grams,
                      body.units_per_pack, body.region, body.captured_by, now,
                      body.notes, body.ai_suggested, body.ai_confidence, body.entry_id])
        return {"entry_id": body.entry_id, "updated": True}

    new_id = f"E{uuid.uuid4().hex[:10].upper()}"
    sql = f"""
      INSERT INTO {table('packaging_entries')}
        (entry_id, product_id, packaging_tier, material_id, weight_grams, units_per_pack,
         region, captured_by, captured_at, notes, ai_suggested, ai_confidence)
      VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """
    execute(sql, [new_id, body.product_id, body.packaging_tier, body.material_id, body.weight_grams,
                  body.units_per_pack, body.region, body.captured_by, now,
                  body.notes, body.ai_suggested, body.ai_confidence])
    return {"entry_id": new_id, "created": True}
