from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..db import query, table
from ..llm import suggest_weight

router = APIRouter(prefix="/api/v1/suggest", tags=["ai"])


class SuggestReq(BaseModel):
    product_id: str
    packaging_tier: str
    material_id: str


@router.post("/weight")
def suggest(req: SuggestReq):
    prods = query(f"SELECT * FROM {table('products')} WHERE product_id = ?", [req.product_id])
    mats = query(f"SELECT * FROM {table('materials')} WHERE material_id = ?", [req.material_id])
    if not prods or not mats:
        raise HTTPException(404, "product or material not found")
    p, m = prods[0], mats[0]
    try:
        result = suggest_weight(
            product_name=p["product_name"],
            category=p["category"],
            sub_category=p.get("sub_category") or "",
            brand=p.get("brand") or "",
            unit_size=p.get("unit_size") or "",
            packaging_tier=req.packaging_tier,
            material_name=m["material_name"],
            material_type=m["material_type"],
        )
    except Exception as e:
        raise HTTPException(502, f"LLM suggest failed: {e}")
    return result
