from fastapi import APIRouter
from ..db import query, table

router = APIRouter(prefix="/api/v1/products", tags=["products"])


@router.get("")
def list_products(category: str | None = None, search: str | None = None, limit: int = 200):
    where, params = [], []
    if category:
        where.append("category = ?")
        params.append(category)
    if search:
        where.append("(LOWER(product_name) LIKE ? OR LOWER(brand) LIKE ? OR LOWER(sku) LIKE ?)")
        needle = f"%{search.lower()}%"
        params.extend([needle, needle, needle])
    clause = "WHERE " + " AND ".join(where) if where else ""
    sql = f"SELECT * FROM {table('products')} {clause} ORDER BY created_at DESC LIMIT {int(limit)}"
    return query(sql, params or None)


@router.get("/categories")
def list_categories():
    rows = query(f"SELECT DISTINCT category FROM {table('products')} ORDER BY category")
    return [r["category"] for r in rows]


@router.get("/{product_id}")
def get_product(product_id: str):
    rows = query(f"SELECT * FROM {table('products')} WHERE product_id = ?", [product_id])
    return rows[0] if rows else None
